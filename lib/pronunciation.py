"""One list of how names and terms are said (config/pronunciation.yaml), applied by every narration tool.

Only the text sent to the voice changes. Captions, word times and speech checks keep the written form.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path
from typing import Any

LIST = Path(__file__).resolve().parent.parent / "config" / "pronunciation.yaml"
FIELDS = {"kokoro": "ipa", "english": "say", "chinese": "zh"}
_LINK = re.compile(r"\[[^\]]+\]\([^)]*\)")  # already marked by hand for Kokoro


@functools.lru_cache(maxsize=1)
def _load() -> dict[str, Any]:
    import yaml

    return yaml.safe_load(LIST.read_text(encoding="utf-8"))


def _entries(field: str, extra: dict[str, str] | None) -> dict[str, tuple[str, str, str]]:
    """{written form: (term, what to send, "ipa" or "letters")}. ``extra`` is a respelling for this script and wins."""
    out = {}
    for term, entry in _load()["terms"].items():
        if entry.get(field):
            out |= {form: (term, entry[field], "ipa" if field == "ipa" else "letters") for form in [term, *entry.get("also", [])]}
    return out | {term: (term, say, "letters") for term, say in (extra or {}).items()}


def _pattern(forms: list[str]) -> re.Pattern[str]:
    parts = []
    for form in sorted(forms, key=len, reverse=True):
        body = re.escape(form).replace(r"\ ", r"\s+")
        body = body if form.isupper() else f"(?i:{body})"
        # Chinese has no spaces, so only Latin letters and digits next to the word mean that it is part of a longer one or of a web address.
        parts.append(rf"(?<![A-Za-z0-9À-ɏ./@]){body}(?![A-Za-z0-9À-ɏ]|\.[a-z])" if re.match(r"[A-Za-zÀ-ɏ]", form) else body)
    return re.compile("(" + "|".join(parts) + ")(['’]s(?![A-Za-z]))?")


def _possessive(ipa: str) -> str:
    return ipa + ("ᵻz" if ipa[-1] in "szʃʒʧʤ" else "s" if ipa[-1] in "ptkfθ" else "z")


def spoken(text: str, voice: str, extra: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    """(text to send to the voice, {term: how it is said}). ``voice`` is "kokoro", "english" or "chinese"."""
    entries = _entries(FIELDS[voice], extra)
    if not entries:
        return text, {}
    lookup = {re.sub(r"\s+", " ", form).casefold(): value for form, value in entries.items()}
    used: dict[str, str] = {}

    def swap(m: re.Match[str]) -> str:
        term, say, kind = lookup[re.sub(r"\s+", " ", m[1]).casefold()]
        used[term] = say
        if kind == "letters":
            return say + (m[2] or "")
        return f"[{m[0]}](/{_possessive(say) if m[2] else say}/)"

    pattern, out, at = _pattern(list(entries)), [], 0
    for link in [*_LINK.finditer(text), None]:
        out.append(pattern.sub(swap, text[at: link.start() if link else len(text)]))
        if link:
            out.append(link[0])
            at = link.end()
    return "".join(out), used


def as_written(heard: str, text: str) -> str:
    """What a recogniser heard, with a listed term it spelled another way put back as ``text`` has it (Noah for NOAA)."""
    for term, entry in _load()["terms"].items():
        if entry.get("heard") and _pattern([term]).search(text):
            heard = _pattern(entry["heard"]).sub(lambda m: term + (m[2] or ""), heard)
    return heard


def kokoro_sounds(text: str, extra: dict[str, str] | None = None) -> str:
    """Sounds for ``kokoro_onnx.Kokoro.create(..., is_phonemes=True)``, the stand-in where kokoro-mlx does not run."""
    marked = spoken(text, "kokoro", extra)[0]
    try:
        from misaki import en, espeak
    except ImportError:  # misaki needs spaCy, which has no build for the newest Python: use the espeak inside kokoro-onnx
        from kokoro_onnx.tokenizer import Tokenizer

        sounds, out, at = Tokenizer().phonemize, [], 0
        for link in [*_LINK.finditer(marked), None]:
            part = marked[at: link.start() if link else len(marked)]
            words = part.strip()
            out.append(part.replace(words, sounds(words, "en-us")) if re.search(r"\w", words) else part)
            if link:
                out.append(link[0].rsplit("(/", 1)[1][:-2])
                at = link.end()
        return "".join(out)
    return en.G2P(unk="", british=False, fallback=espeak.EspeakFallback(british=False))(marked)[0]


def unlisted(text: str, voice: str = "english") -> list[str]:
    """Names in a script that are in neither list. Listen to them once, then add them under ``terms`` or ``checked``."""
    data = _load()  # every English entry was tried on both English voices
    known = [f for t, e in data["terms"].items() if (e.get("zh") if voice == "chinese" else e.get("ipa") or e.get("say")) for f in [t, *e.get("also", [])]] + data["checked"]["chinese" if voice == "chinese" else "english"]
    rest = _pattern(known).sub(" ", text)
    if voice == "chinese":
        rare = [c for c in rest if "\u4e00" <= c <= "\u9fff" and _rare(c)]
        return list(dict.fromkeys(re.findall(r"[A-Za-zÀ-ɏ]{2,}", rest) + rare))
    found = []
    for m in re.finditer(r"[A-Za-zÀ-ɏ][A-Za-zÀ-ɏ'’-]*[A-Za-zÀ-ɏ]", rest):
        word, before = re.sub(r"['’]s$", "", m[0]), rest[: m.start()].rstrip()
        starts_sentence = not before or before[-1] in ".!?:\"“"
        if not word.isascii() or re.search(r".[A-Z]", word) or (word[0].isupper() and not starts_sentence):
            found.append(word)
    return list(dict.fromkeys(found))


def _rare(c: str) -> bool:
    """Outside the 3,755 most used characters (level 1 of GB 2312)."""
    try:
        return c.encode("gb2312")[0] >= 0xD8
    except UnicodeEncodeError:
        return True
