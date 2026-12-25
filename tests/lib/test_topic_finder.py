"""Weekly topic finder: feeds are read, stories grouped and ranked, and a weak list is refused."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest

from lib import topic_finder as tf
from tools.analysis import topic_finder as tool

NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
CONFIG = tf.load_config()
RSS = b"""<rss><channel><item><title>Ocean &amp; ice</title><link>https://a.org/1</link>
<pubDate>Thu, 24 Dec 2026 10:00:00 +0000</pubDate><description>&lt;p&gt;Sea &lt;b&gt;ice&lt;/b&gt;&lt;/p&gt;</description></item>
<item><title>No date but a time tag</title><link>https://a.org/2</link>
<description><![CDATA[<time datetime="2026-12-21T12:00:00Z">x</time>]]></description></item></channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/"><entry><title>Spacewalk</title>
<link rel="self" href="https://b.org/self"/><link rel="alternate" href="https://b.org/w"/><published>2026-12-24T19:30:43+00:00</published>
<media:group><media:description>Pump repair</media:description><media:community><media:statistics views="500"/></media:community></media:group></entry></feed>"""


def story(title, outlet="NASA", kind="primary", days=1.0, url=None, views=None, general=False, summary=""):
    return {"title": title, "url": url or f"https://{outlet.lower()}.org/{abs(hash(title))}", "published": NOW - timedelta(days=days),
            "summary": summary, "views": views, "source": outlet, "outlet": outlet, "type": kind, "general": general}


def topic(**changes):
    return {"subject": "Space station", "title": "Space station loses half its cooling", "question": "q", "why_now": "w", "why_it_works": "w",
            "visuals": "v", "mode": "news", "sources": [
                {"name": "NASA", "url": "https://www.nasa.gov/a", "published": "2026-12-24", "type": "primary"},
                {"name": "PopSci", "url": "https://www.popsci.com/b", "published": "2026-12-22", "type": "news"}], **changes}


def test_feeds_are_read():
    first, second = tf.parse_feed(RSS)
    assert (first["title"], first["summary"], first["published"].day) == ("Ocean & ice", "Sea ice", 24)
    assert second["published"].day == 21
    entry = tf.parse_feed(ATOM)[0]
    assert (entry["url"], entry["views"], entry["summary"]) == ("https://b.org/w", 500, "Pump repair")
    with pytest.raises(ValueError):
        tf.parse_feed(b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>')


def test_json_sources():
    quake = {"features": [{"properties": {"title": "M 6.5 - Chile", "url": "https://q", "time": 1766600000000, "alert": None, "felt": 3}}]}
    assert tf.parse_usgs(json.dumps(quake).encode())[0]["title"] == "Earthquake M 6.5 - Chile"
    views = {"items": [{"year": "2026", "month": "12", "day": "23", "articles": [{"article": "Main_Page", "views": 9}, {"article": "Special:Search", "views": 8},
                                                                                {"article": "Total_eclipse", "views": 7}]}]}
    source = {"name": "W", "outlet": "Wikipedia", "type": "interest", "format": "wikipedia_views", "url": "https://w/{yyyy}/{mm}/{dd}"}
    asked = []
    found = tf.read_source(source, lambda url: asked.append(url) or json.dumps(views).encode(), NOW)
    assert asked == ["https://w/2026/12/23"] and [s["title"] for s in found] == ["Total eclipse"]


def test_one_event_from_two_outlets_is_one_candidate_and_comes_first():
    found = tf.candidates([
        story("Space station cooling pump fails", "NASA"), story("Cooling pump fails on space station", "BBC", "news"),
        story("New whale species found", "NOAA"), story("Moon rocks dated again", "ESA", days=9), story("LIVE: moon launch", "ESA"),
        story("Celebrity wedding in Rome", "AP", "news", general=True), story("Volcano erupts in Iceland", "AP", "news", general=True)], CONFIG, NOW)
    assert found[0]["outlets"] == ["BBC", "NASA"] and found[0]["stories"][0]["type"] == "primary"
    titles = [c["title"] for c in found]
    assert "Volcano erupts in Iceland" in titles and "New whale species found" in titles
    assert not {"Moon rocks dated again", "LIVE: moon launch", "Celebrity wedding in Rome"} & set(titles)


def test_a_long_feed_does_not_bury_the_others():
    names = "alpha beta gamma delta epsilon zeta eta theta iota kappa".split()
    found = tf.candidates([story(f"{n} robot", outlet) for n in names for outlet in ("NASA", "arXiv")], CONFIG, NOW)
    outlets = [o for c in found for o in c["outlets"] if len(c["outlets"]) == 1]
    assert outlets.count("NASA") <= CONFIG["max_from_one_outlet"] and outlets.count("arXiv") <= 2
    alone = tf.candidates([story(f"{n} robot", "arXiv") for n in names], CONFIG, NOW)
    assert len(alone) == 2


def test_what_people_look_up_lifts_a_story():
    looked = {**story("Total eclipse", "Wikipedia", "interest", views=9), "url": "https://en.wikipedia.org/wiki/Total_eclipse"}
    found = tf.candidates([story("Total solar eclipse crosses Spain"), looked], CONFIG, NOW)
    assert len(found) == 1 and found[0]["looked_up"] == ["Total eclipse"]


def test_a_good_list_passes_and_renders():
    assert tf.topic_problems([topic()], now=NOW) == []
    page = tf.render_list([topic(check_first="the date")], date(2026, 12, 25), ["ESA"])
    assert "topics, 25 December 2026" in page and "[NASA](https://www.nasa.gov/a), 2026-12-24 (primary)" in page and "ESA" in page


OLD = [{"name": "NASA", "url": "https://nasa.gov/a", "published": "2026-11-01", "type": "primary"},
       {"name": "BBC", "url": "https://bbc.co.uk/b", "published": "2026-11-01", "type": "news"}]


@pytest.mark.parametrize("changes,words", [
    ({"title": "It lost half its cooling"}, "does not name the subject"),
    ({"why_now": ""}, "missing why_now"),
    ({"mode": "tutorial"}, "mode must be"),
    ({"sources": [{"name": "BBC", "url": "https://bbc.co.uk/b", "published": "2026-12-24", "type": "news"}]}, "no primary source"),
    ({"sources": [{**topic()["sources"][0]}, {**topic()["sources"][0], "url": "https://science.nasa.gov/c"}]}, "two independent"),
    ({"sources": [{"name": "NASA", "url": "javascript:x", "published": "2026-12-24", "type": "primary"}]}, "every source needs"),
    ({"sources": OLD}, "days old"),
])
def test_weak_topics_are_refused(changes, words):
    assert any(words in p for p in tf.topic_problems([topic(**changes)], now=NOW))


def test_old_sources_are_fine_for_a_coming_event_and_repeats_need_news():
    assert tf.topic_problems([topic(sources=OLD, event_date="2027-01-04")], now=NOW) == []
    assert tf.topic_problems([topic()], now=NOW, earlier=["Space Station"])
    assert tf.topic_problems([topic(what_changed="pump replaced")], now=NOW, earlier=["Space Station"]) == []
    assert any("twice" in p for p in tf.topic_problems([topic(), topic()], now=NOW))


def test_tool_reports_silent_feeds_and_reuses_an_earlier_read(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    feed = RSS.replace(b"Thu, 24 Dec 2026 10:00:00 +0000", now.isoformat().encode())
    sources = [{"name": n, "outlet": n, "type": "primary", "url": f"https://{n}"} for n in ("good", "bad")]
    monkeypatch.setattr(tool, "load_config", lambda: {**CONFIG, "sources": sources, "wide_topics_min": 0})
    down = {"https://bad"}

    def fetch(url):
        if url in down:
            raise OSError("no answer")
        return feed

    monkeypatch.setattr(tool, "fetch", fetch)
    first = tool.TopicFinder().execute({"output_dir": str(tmp_path)})
    assert first.success and first.data["not_read"] == {"bad": "no answer"} and first.data["sources_read"] == 1
    down.add("https://good")
    second = tool.TopicFinder().execute({"output_dir": str(tmp_path)})
    assert second.success and second.data["from_earlier_read"] == ["good"]
    fresh = [{**s, "published": now.isoformat()} for s in topic()["sources"]]
    done = tool.TopicFinder().execute({"output_dir": str(tmp_path), "action": "write", "topics": [topic(sources=fresh)]})
    assert done.success and "bad" in open(done.data["list"], encoding="utf-8").read()
    (tmp_path / "topics-2020-01-01.json").write_text(json.dumps({"topics": [{"subject": "Space station"}]}))
    again = tool.TopicFinder().execute({"output_dir": str(tmp_path), "action": "write", "topics": [topic(sources=fresh)]})
    assert not again.success and "already covered" in again.error


def test_wide_topics_need_a_number_of_people_but_no_fresh_source():
    wide = topic(kind="wide", sources=OLD, who_it_touches="2.1 billion people")
    assert tf.topic_problems([wide], now=NOW, wide_min=1) == []
    assert any("how many people" in p for p in tf.topic_problems([{**wide, "who_it_touches": "everyone"}], now=NOW))
    assert any("wide topics" in p for p in tf.topic_problems([topic()], now=NOW, wide_min=1))
    assert "2.1 billion" in tf.render_list([wide], NOW.date())


def test_themes_take_turns():
    assert tf.open_themes(["a", "b", "c"], ["a"]) == ["b", "c"]
    assert tf.open_themes(["a", "b", "c"], ["a", "b", "c"]) == ["a", "b"]


def test_google_trends_and_what_people_look_up():
    raw = b"""<rss xmlns:ht="https://trends.google.com/trending/rss"><channel><item><title>solar storm</title><ht:approx_traffic>2,000+</ht:approx_traffic>
<link>https://trends.google.com/same</link><pubDate>Fri, 25 Dec 2026 10:00:00 +0000</pubDate><ht:news_item><ht:news_item_title>Aurora tonight</ht:news_item_title>
<ht:news_item_url>https://n.org/1</ht:news_item_url></ht:news_item></item></channel></rss>"""
    source = {"name": "Trends", "outlet": "Google Trends", "type": "interest", "format": "google_trends", "url": "https://t"}
    found = tf.read_source(source, lambda url: raw, NOW)
    assert (found[0]["url"], found[0]["views"]) == ("https://n.org/1", 2000)
    assert tf.looked_up(found, NOW) == {"Trends": ["solar storm (Aurora tonight)"]}
