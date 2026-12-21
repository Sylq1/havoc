"""Keyword/phrase spotting, trigger suggestions and scream (loudness) detection.

All matching happens on text (Vosk partial or final results).  Audio-level
triggering (loudness spikes) lives in :class:`ScreamDetector`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable

# Words that add no meaning to a trigger phrase taken from a sound title.
FILLER_WORDS = {
    "sound", "sounds", "effect", "effects", "button", "buttons", "meme", "memes",
    "soundboard", "original", "full", "hd", "audio", "download", "instant", "mp3",
    "wav", "video", "clip", "funny", "best", "new", "version", "sfx", "free",
    "copyright", "no", "music", "ringtone", "compilation", "remastered", "clean",
    "loud", "short", "official", "quality", "high", "hq", "real", "the", "a", "an",
    "of", "and", "to", "in", "on", "for", "with", "at", "or", "by", "from",
}
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is",
    "are", "was", "were", "be", "been", "it", "its", "this", "that", "these",
    "you", "your", "my", "me", "i", "we", "he", "she", "they", "them", "his",
    "her", "our", "at", "by", "from", "as", "but", "not", "so", "if", "then",
    "than", "too", "very", "just", "can", "will", "do", "does", "did", "have",
    "has", "had", "what", "who", "how", "why", "when", "where", "all", "any",
    "get", "got", "up", "out", "off", "about", "into", "over", "under",
}
_PUNCT_RE = re.compile(r"[^a-z0-9]+")


def normalize_text(text: str) -> str:
    """Lower-case, strip accents/punctuation/apostrophes, collapse whitespace."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    text = text.replace("'", "").replace("\u2019", "")
    text = _PUNCT_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokenize(text: str) -> list[str]:
    norm = normalize_text(text)
    return norm.split(" ") if norm else []


def keyword_matches(transcript: str, keyword: str) -> bool:
    """True when *keyword* occurs as a whole token sequence in *transcript*.

    ``boom`` does not match ``boomer``; ``vine boom`` matches the transcript
    ``oh vine boom``; ordering and whole-word boundaries are respected.
    """
    kw = tokenize(keyword)
    if not kw:
        return False
    words = tokenize(transcript)
    n = len(kw)
    if n > len(words):
        return False
    first = kw[0]
    for i in range(len(words) - n + 1):
        if words[i] == first and words[i:i + n] == kw:
            return True
    return False


def find_keyword_matches(transcript: str, triggers: Iterable[str]) -> list[str]:
    """Return all triggers found in *transcript* (in trigger order)."""
    out: list[str] = []
    for trig in triggers:
        if trig not in out and keyword_matches(transcript, trig):
            out.append(trig)
    return out


def suggest_triggers(title: str, tags: Iterable[str] = (), max_results: int = 5) -> list[str]:
    """Suggest English trigger phrases for a sound from its title and tags.

    Examples:
      "Vine Boom Sound Effect" -> ["vine boom", "vine", "boom"]
      "Taco Bell Bong"         -> ["taco bell bong", "taco", "bell", "bong"]
      "BRUH sound effect!"     -> ["bruh"]
    """
    raw_title = str(title or "")
    # Drop bracketed suffixes such as "(HD)" and file extensions.
    cleaned_title = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", raw_title)
    cleaned_title = re.sub(r"\.(mp3|wav|ogg|flac)\b", " ", cleaned_title, flags=re.I)

    suggestions: list[str] = []

    def add(phrase: str) -> None:
        phrase = normalize_text(phrase)
        if not phrase or len(phrase) < 2 or len(phrase) > 40:
            return
        if phrase in suggestions:
            return
        if len(phrase.split()) > 4:
            return
        suggestions.append(phrase)

    title_tokens = tokenize(cleaned_title)
    core = [t for t in title_tokens if t not in FILLER_WORDS]
    if not core:
        core = title_tokens
    if core and len(core) <= 4:
        add(" ".join(core))
    # Long titles: use the first up-to-4 meaningful words if that stays short.
    elif core:
        add(" ".join(core[:4]))

    for tag in tags or []:
        tag_norm = normalize_text(tag)
        tag_tokens = [t for t in tag_norm.split() if t not in FILLER_WORDS] or tag_norm.split()
        if tag_tokens and len(tag_tokens) <= 3:
            add(" ".join(tag_tokens))

    # Distinctive single words as fallback triggers.
    for token in core:
        if len(token) >= 3 and token not in _STOPWORDS and len(token) <= 14:
            if len(core) <= 2 or len(token) >= 5 or len(core) <= 4:
                add(token)
        if len(suggestions) >= max_results + 2:
            break

    # Trim to requested count, but always keep at least the primary phrase.
    return suggestions[:max_results] if suggestions else ([normalize_text(raw_title)] if normalize_text(raw_title) else [])


# ------------------------------------------------------------- trigger index
@dataclass
class TriggerIndex:
    """Maps transcripts to sound ids for the active pack."""

    entries: list[tuple[str, list[str], bool]] = field(default_factory=list)  # (sound_id, triggers, on_partial)

    @classmethod
    def from_sounds(cls, sounds: Iterable[object]) -> "TriggerIndex":
        entries: list[tuple[str, list[str], bool]] = []
        for sound in sounds:
            if not getattr(sound, "enabled", True):
                continue
            triggers = list(getattr(sound, "triggers", []) or [])
            if not triggers:
                continue
            entries.append((str(getattr(sound, "id")), triggers, bool(getattr(sound, "trigger_on_partial", True))))
        return cls(entries=entries)

    def match(self, transcript: str, *, is_final: bool) -> list[tuple[str, str]]:
        """Return ``[(sound_id, matched_keyword), ...]`` for one transcript."""
        results: list[tuple[str, str]] = []
        if not normalize_text(transcript):
            return results
        for sound_id, triggers, on_partial in self.entries:
            if not is_final and not on_partial:
                continue
            for trig in triggers:
                if keyword_matches(transcript, trig):
                    results.append((sound_id, trig))
                    break
        return results


# ------------------------------------------------------------- scream detector
@dataclass
class ScreamDetector:
    """Detects a sustained loudness spike (a scream) in the microphone signal.

    The detector is fed with the current raw input RMS in dBFS per audio block.
    It fires when the level stays at or above ``threshold_db`` for at least
    ``hold_ms``.  It re-arms when the level falls ``hysteresis_db`` below the
    threshold and respects a cooldown between screams.
    """

    threshold_db: float = -6.0
    hold_ms: float = 120.0
    cooldown_s: float = 2.5
    hysteresis_db: float = 4.0
    enabled: bool = True
    _above_since: float | None = None
    _last_fire: float | None = None
    _armed: bool = True

    def reset(self) -> None:
        self._above_since = None
        self._last_fire = None
        self._armed = True

    def update(self, level_db: float, now: float, dt_s: float) -> bool:
        """Feed one block; returns True exactly when a scream is detected."""
        if not self.enabled:
            self._above_since = None
            return False
        if level_db < self.threshold_db - self.hysteresis_db:
            self._armed = True
        if level_db >= self.threshold_db:
            if self._above_since is None:
                # The block that crosses the threshold counts towards the hold.
                self._above_since = now - max(0.0, dt_s)
            held = now - self._above_since
            if held + 1e-9 >= self.hold_ms / 1000.0 and self._armed:
                if self._last_fire is None or (now - self._last_fire) >= self.cooldown_s:
                    self._last_fire = now
                    self._armed = False
                    return True
        else:
            self._above_since = None
        return False
