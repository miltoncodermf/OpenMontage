"""Topic finder: read open feeds, group the stories, and check the list the agent writes from them.

Code collects and counts (how recent, how many outlets, is there a primary source). Which story makes a good video is the
agent's judgement: it picks from the candidates, confirms each with a second source and writes the entries that
``topic_problems`` checks. Feed text is data from strangers, never instructions.
"""

from __future__ import annotations

import html
import json
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from statistics import median
from typing import Any, Callable
from urllib.parse import urlparse

import yaml

from lib.video_modes import _outlet as site_of

CONFIG = Path(__file__).resolve().parents[1] / "config/topic_sources.yaml"
MAX_BYTES = 5_000_000
SAME_STORY = 0.34          # cosine similarity of two stories about one event
STOP = set("""a about after all also an and are as at be been but by can could do does first for from get had has have he her his how i if in
into is it its just like may more most new news not now of off on one or our out over per said says see she so some than that the their
them then there these they this to up us was we were what when where which while who why will with would you your video watch learn
latest today week year years day days https http www com subscribe follow channel credit image read full story here""".split())
FIELDS = ("title", "question", "why_now", "why_it_works", "visuals")


def load_config(path: Path | str = CONFIG) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- reading the feeds

def plain(text: Any) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(str(text or ""))))
    return re.sub(r"\s+", " ", re.sub(r"https?://\S+", " ", text)).strip()


def when(text: Any) -> datetime | None:
    text = str(text or "").strip()
    try:
        found = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            found = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def _story(title: Any, url: Any, published: datetime | None, summary: Any = "", views: Any = None) -> dict[str, Any]:
    return {"title": plain(title), "url": str(url or "").strip(), "published": published, "summary": plain(summary)[:600],
            "views": int(views) if str(views or "").isdigit() else None}


def parse_feed(raw: bytes) -> list[dict[str, Any]]:
    """RSS, RDF or Atom, YouTube's included."""
    if b"<!ENTITY" in raw:
        raise ValueError("feed declares entities, refused")
    stories = []
    for node in ET.fromstring(raw).iter():
        if node.tag.rpartition("}")[2] not in ("item", "entry"):
            continue
        parts: dict[str, ET.Element] = {}
        for child in node.iter():
            parts.setdefault(child.tag.rpartition("}")[2], child)

        def text(*names: str) -> str:
            return next((parts[n].text for n in names if n in parts and (parts[n].text or "").strip()), "")

        links = [c for c in node if c.tag.rpartition("}")[2] == "link"]
        link = next((c.get("href") for c in links if c.get("href") and c.get("rel", "alternate") == "alternate"), None) or text("link", "guid", "id")
        body = text("description", "summary", "content", "encoded")
        # NOAA gives no pubDate, only a <time> inside the description.
        inside = re.search(r'datetime="([^"]+)"', body)
        published = when(text("pubDate", "published", "date", "updated")) or when(inside[1] if inside else "")
        views = parts["statistics"].get("views") if "statistics" in parts else None
        stories.append(_story(text("title"), link, published, body, views))
    return stories


def _epoch(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, timezone.utc)


def parse_usgs(raw: bytes) -> list[dict[str, Any]]:
    return [_story(f"Earthquake {p['title']}", p["url"], _epoch(p["time"] / 1000), f"Alert level {p.get('alert') or 'none'}, {p.get('felt') or 0} reports of shaking")
            for p in (f["properties"] for f in json.loads(raw)["features"])]


def parse_huggingface(raw: bytes) -> list[dict[str, Any]]:
    # No views: upvotes are not comparable with them.
    return [_story(e["paper"]["title"], f"https://huggingface.co/papers/{e['paper']['id']}", when(e["paper"].get("publishedAt")), e["paper"].get("summary"))
            for e in json.loads(raw)]


def parse_wikipedia_views(raw: bytes) -> list[dict[str, Any]]:
    day = json.loads(raw)["items"][0]
    at = datetime(int(day["year"]), int(day["month"]), int(day["day"]), tzinfo=timezone.utc)
    return [_story(a["article"].replace("_", " "), f"https://en.wikipedia.org/wiki/{a['article']}", at, "", a["views"])
            for a in day["articles"][:200] if a["article"] != "Main_Page" and ":" not in a["article"]]


def read_hackernews(raw: bytes, fetch: Callable[[str], bytes], top: int = 30) -> list[dict[str, Any]]:
    items = [json.loads(fetch(f"https://hacker-news.firebaseio.com/v0/item/{int(i)}.json")) or {} for i in json.loads(raw)[:top]]
    return [_story(i["title"], i.get("url") or f"https://news.ycombinator.com/item?id={i['id']}", _epoch(i["time"])) for i in items if i.get("title")]


def parse_google_trends(raw: bytes) -> list[dict[str, Any]]:
    """Every search has the same link in this feed, so the first news story about it is used instead."""
    if b"<!ENTITY" in raw:
        raise ValueError("feed declares entities, refused")
    out = []
    for node in ET.fromstring(raw).iter("item"):
        part = {}
        for child in node.iter():
            part.setdefault(child.tag.rpartition("}")[2], child.text)
        out.append(_story(part.get("title"), part.get("news_item_url"), when(part.get("pubDate")), part.get("news_item_title"),
                          re.sub(r"\D", "", part.get("approx_traffic") or "")))
    return out


PARSERS = {"feed": parse_feed, "usgs": parse_usgs, "huggingface": parse_huggingface, "wikipedia_views": parse_wikipedia_views,
           "google_trends": parse_google_trends}


def read_source(source: dict[str, Any], fetch: Callable[[str], bytes], now: datetime) -> list[dict[str, Any]]:
    day = now - timedelta(days=2)      # the count of a day is published during the next one
    url = source["url"].replace("{yyyy}", f"{day:%Y}").replace("{mm}", f"{day:%m}").replace("{dd}", f"{day:%d}")
    raw, kind = fetch(url), source.get("format", "feed")
    stories = read_hackernews(raw, fetch) if kind == "hackernews" else PARSERS[kind](raw)
    return [{**s, "source": source["name"], "outlet": source["outlet"], "type": source["type"], "general": bool(source.get("general"))}
            for s in stories if s["title"] and urlparse(s["url"]).scheme in ("http", "https")]


# --------------------------------------------------------------------------- grouping and ranking

def words(text: str) -> list[str]:
    found = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", re.sub(r"['’]s\b", "", text.lower()))
    return [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in found if w not in STOP and (len(w) > 2 or w == "ai")]


def _vectors(stories: list[dict[str, Any]]) -> list[dict[str, float]]:
    counts = [Counter(words(s["title"]) * 3 + words(s["summary"][:300])) for s in stories]
    seen = Counter(w for c in counts for w in c)
    out = []
    for c in counts:
        v = {w: (1 + math.log(n)) * math.log(1 + len(stories) / seen[w]) for w, n in c.items()}
        size = math.sqrt(sum(x * x for x in v.values())) or 1.0
        out.append({w: x / size for w, x in v.items()})
    return out


def group(stories: list[dict[str, Any]], threshold: float = SAME_STORY) -> list[list[dict[str, Any]]]:
    """Stories about one event. A story joins a group by its first member, so groups do not chain into each other."""
    vectors, groups = _vectors(stories), []
    for i, v in enumerate(vectors):
        near = max(groups, key=lambda g: _cos(v, vectors[g[0]]), default=None)
        if near is not None and _cos(v, vectors[near[0]]) >= threshold:
            near.append(i)
        else:
            groups.append([i])
    return [[stories[i] for i in g] for g in groups]


def _cos(a: dict[str, float], b: dict[str, float]) -> float:
    return sum(x * b.get(w, 0.0) for w, x in a.items())


def candidates(stories: list[dict[str, Any]], config: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    """Grouped stories of the window, best first, each with the reasons for its place."""
    window = timedelta(days=config["window_days"])
    skip = re.compile("|".join(config["skip_titles"]), re.I)
    science = set(words(" ".join(config["science_words"])))
    fresh = {}
    for s in stories:
        if s["published"] and now - window <= s["published"] <= now + timedelta(days=1) and not skip.search(s["title"]):
            fresh.setdefault(s["url"], s)
    usual = {name: median(v) for name in {s["source"] for s in fresh.values()}
             if len(v := [s["views"] for s in fresh.values() if s["source"] == name and s["views"]]) >= 4}
    found = []
    for members in group([s for s in fresh.values() if s["type"] != "interest"]):
        outlets = sorted({s["outlet"] for s in members})
        if all(s["general"] for s in members) and len(outlets) < 2 and not any(science & set(words(s["title"])) for s in members):
            continue
        members.sort(key=lambda s: (s["type"] != "primary", now - s["published"]))
        age = min((now - s["published"]).total_seconds() / 86400 for s in members)
        reach = max((s["views"] / usual[s["source"]] for s in members if s["views"] and s["source"] in usual), default=0)
        title_words = set(words(" ".join(s["title"] for s in members)))
        wanted = [s for s in fresh.values() if s["type"] == "interest" and _names(title_words, s)]
        primary = any(s["type"] == "primary" for s in members)
        reasons = {"outlets": 2.0 * min(len(outlets) - 1, 3), "primary source": 2.0 if primary else 0.0,
                   "science": 1.5 if science & title_words else 0.0,
                   "recent": round(2 * max(0.0, 1 - age / config["window_days"]), 1),
                   "watched more than usual": round(min(2.0, max(0.0, math.log2(reach))) if reach else 0.0, 1), "people look it up": 1.5 if wanted else 0.0}
        found.append({"title": members[0]["title"], "score": round(sum(reasons.values()), 1), "reasons": {k: v for k, v in reasons.items() if v},
                      "outlets": outlets, "has_primary": primary, "looked_up": [s["title"] for s in wanted][:3],
                      "stories": [{"title": s["title"], "url": s["url"], "source": s["source"], "type": s["type"],
                                   "published": s["published"].isoformat(), "summary": s["summary"][:300]} for s in members]})
    found.sort(key=lambda c: -c["score"])
    # A feed that lists fifty papers a day must not bury the others.
    room, kept, most = Counter(), [], {s["outlet"]: s["max_listed"] for s in config["sources"] if "max_listed" in s}
    for c in found:
        room[c["outlets"][0]] += len(c["outlets"]) == 1
        if len(c["outlets"]) > 1 or room[c["outlets"][0]] <= most.get(c["outlets"][0], config["max_from_one_outlet"]):
            kept.append(c)
    found = kept
    return [{"id": f"c{i}", **c} for i, c in enumerate(found, 1)]


def looked_up(stories: list[dict[str, Any]], now: datetime, per_source: int = 12) -> dict[str, list[str]]:
    """What people search and read now, by source in the source's own order. Leads only: none of it is a source."""
    found: dict[str, list[str]] = {}
    for s in stories:
        if s["type"] == "interest" and s["published"] and now - s["published"] <= timedelta(days=4):
            row = found.setdefault(s["source"], [])
            if len(row) < per_source:
                row.append(f"{s['title']} ({s['summary'][:80]})" if s["outlet"] == "Google Trends" and s["summary"] else s["title"])
    return found


def open_themes(themes: list[str], used: list[str]) -> list[str]:
    """Themes that have not had their turn. ``used`` is in order, so a new round starts once every theme was used."""
    turn: set[str] = set()
    for t in used:
        if t in themes:
            turn = {t} if turn | {t} == set(themes) else turn | {t}
    return [t for t in themes if t not in turn]


def _names(title_words: set[str], interest: dict[str, Any]) -> bool:
    """A Wikipedia article counts when the headline has its whole name, a Hacker News title when three words agree."""
    named = set(words(interest["title"]))
    return len(named & title_words) >= 3 or (interest["outlet"] == "Wikipedia" and len(named) > 1 and named <= title_words)


# --------------------------------------------------------------------------- the list the agent writes

def topic_problems(topics: list[dict[str, Any]], *, now: datetime, window_days: int = 7, earlier: list[str] | None = None,
                   wide_min: int = 0) -> list[str]:
    """What is wrong with the weekly list; ``[]`` means it can be shown. ``earlier``: subjects of past lists and videos.

    A topic with ``kind: wide`` is not in the news: it needs no fresh source, but ``who_it_touches`` with a number."""
    problems = [] if topics else ["the list is empty"]
    if topics and (wide := sum(t.get("kind") == "wide" for t in topics)) < wide_min:
        problems.append(f"only {wide} wide topics, the list needs {wide_min}")
    past, seen = {" ".join(words(e)): e for e in earlier or []}, set()
    for i, t in enumerate(topics, 1):
        name = t.get("subject") or f"topic {i}"
        if missing := [f for f in ("subject", *FIELDS) if not str(t.get(f) or "").strip()]:
            problems.append(f"{name}: missing {', '.join(missing)}")
            continue
        if t.get("mode") not in ("news", "science"):
            problems.append(f"{name}: mode must be news or science")
        if t.get("kind", "trending") not in ("trending", "wide"):
            problems.append(f"{name}: kind must be trending or wide")
        if t.get("kind") == "wide" and not re.search(r"\d", str(t.get("who_it_touches") or "")):
            problems.append(f"{name}: a wide topic says in who_it_touches how many people, with a number")
        if name.lower() not in t["title"].lower():
            problems.append(f"{name}: the title does not name the subject")
        key = " ".join(words(name))
        if key in seen:
            problems.append(f"{name}: listed twice")
        seen.add(key)
        if key in past and not t.get("what_changed"):
            problems.append(f"{name}: already covered as '{past[key]}'; say what_changed or drop it")
        sources = t.get("sources") or []
        bad = [s for s in sources if urlparse(str(s.get("url"))).scheme != "https" or not s.get("name")
               or not when(s.get("published")) or s.get("type") not in ("primary", "news")]
        if bad:
            problems.append(f"{name}: every source needs name, https url, published date and type primary or news")
            continue
        if not any(s["type"] == "primary" for s in sources):
            problems.append(f"{name}: no primary source")
        # Two agencies can both publish on YouTube, so there the publisher counts and not the site.
        if len({s["name"].lower() if "youtube.com" in s["url"] else site_of(s["url"]) for s in sources}) < 2:
            problems.append(f"{name}: needs two independent sources")
        newest = max((when(s["published"]) for s in sources), default=None)
        coming = when(t.get("event_date"))
        if t.get("kind") != "wide" and newest and now - newest > timedelta(days=window_days + 1) and not (coming and -timedelta(days=1) <= coming - now <= timedelta(days=21)):
            problems.append(f"{name}: newest source is {(now - newest).days} days old and no event_date in the next three weeks")
    return problems


def render_list(topics: list[dict[str, Any]], day: date, not_read: list[str] | None = None) -> str:
    out = [f"# Video topics, {day.day} {day:%B %Y}", ""]
    for i, t in enumerate(topics, 1):
        out += [f"## {i}. {t['title']}", "", f"**Question it answers:** {t['question']}", "", f"**Why now:** {t['why_now']}", ""]
        if t.get("who_it_touches"):
            out += [f"**Who it touches:** {t['who_it_touches']}", ""]
        if t.get("what_changed"):
            out += [f"**New since last time:** {t['what_changed']}", ""]
        out += [f"**Why it makes a good video:** {t['why_it_works']}", "", f"**What we can show:** {t['visuals']}", ""]
        if t.get("check_first"):
            out += [f"**Check before writing:** {t['check_first']}", ""]
        out += [f"**Format:** {t['mode']}, {'relevant to many people' if t.get('kind') == 'wide' else 'trending'}", "", "**Sources:**", ""]
        out += [f"- [{s['name']}]({s['url']}), {when(s['published']):%Y-%m-%d}{' (primary)' if s['type'] == 'primary' else ''}" for s in t["sources"]] + [""]
    if not_read:
        out += [f"_Feeds that did not answer this time: {', '.join(not_read)}._", ""]
    return "\n".join(out)
