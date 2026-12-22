"""Data model for sound packs (``pack.json``)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from typing import Any

from .hotkeys import HotkeyError, canonical_hotkey
from .i18n import tr

OVERLAP_POLICIES = ("ignore", "cut", "stack")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slugify(text: str, fallback: str = "sound") -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    text = re.sub(r"-{2,}", "-", text)
    return text[:64] or fallback


def clean_trigger(text: str) -> str:
    """Lower-case, strip accents and punctuation, collapse whitespace."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    text = text.replace("'", "").replace("\u2019", "")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


@dataclass
class Sound:
    id: str
    title: str
    file: str = ""
    hotkey: str = ""
    triggers: list[str] = field(default_factory=list)
    volume_trim_db: float = 0.0
    cooldown_s: float = 1.5
    overlap: str = "ignore"
    trigger_on_partial: bool = True
    scream: bool = False
    enabled: bool = True
    tags: list[str] = field(default_factory=list)
    source_url: str = ""
    duration_s: float = 0.0
    rms_db: float = 0.0
    peak_db: float = 0.0
    added_at: str = ""

    def __post_init__(self) -> None:
        self.normalize()

    def normalize(self) -> None:
        self.id = slugify(self.id, "sound")
        self.title = str(self.title or self.id).strip() or self.id
        self.file = str(self.file or "").replace("\\", "/").strip().lstrip("/")
        if ".." in self.file.split("/"):
            self.file = ""
        self.hotkey = self._clean_hotkey(self.hotkey)
        cleaned: list[str] = []
        for trig in self.triggers or []:
            c = clean_trigger(trig)
            if c and c not in cleaned:
                cleaned.append(c)
        self.triggers = cleaned
        self.volume_trim_db = _clamp(float(self.volume_trim_db), -24.0, 12.0)
        self.cooldown_s = _clamp(float(self.cooldown_s), 0.0, 60.0)
        self.overlap = self.overlap if self.overlap in OVERLAP_POLICIES else "ignore"
        self.trigger_on_partial = bool(self.trigger_on_partial)
        self.scream = bool(self.scream)
        self.enabled = bool(self.enabled)
        self.tags = [str(t).strip().lower() for t in (self.tags or []) if str(t).strip()]
        self.duration_s = max(0.0, float(self.duration_s or 0.0))
        self.rms_db = float(self.rms_db or 0.0)
        self.peak_db = float(self.peak_db or 0.0)

    @staticmethod
    def _clean_hotkey(value: Any) -> str:
        if not value:
            return ""
        try:
            return canonical_hotkey(str(value))
        except HotkeyError:
            return ""

    def to_dict(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Sound":
        if not isinstance(data, dict):
            raise ValueError(tr("A sound entry must be a JSON object."))
        known = {f.name for f in fields(cls)}
        payload = {k: v for k, v in data.items() if k in known}
        if "id" not in payload or "title" not in payload:
            raise ValueError(tr("Sound needs at least an id and a title."))
        return cls(**payload)


@dataclass
class SoundPack:
    id: str
    name: str
    description: str = ""
    color: str = "#22d3ee"
    sounds: list[Sound] = field(default_factory=list)
    version: int = 1
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.id = slugify(self.id, "pack")
        self.name = str(self.name or self.id).strip() or self.id
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(self.color or "")):
            self.color = "#22d3ee"
        if not self.created_at:
            self.created_at = utc_now_iso()
        if not self.updated_at:
            self.updated_at = self.created_at
        self._ensure_unique_ids()

    def _ensure_unique_ids(self) -> None:
        seen: set[str] = set()
        for sound in self.sounds:
            base = sound.id
            candidate = base
            n = 2
            while candidate in seen:
                candidate = f"{base}-{n}"
                n += 1
            sound.id = candidate
            seen.add(candidate)

    def sound_by_id(self, sound_id: str) -> Sound | None:
        for sound in self.sounds:
            if sound.id == sound_id:
                return sound
        return None

    def used_hotkeys(self) -> set[str]:
        return {s.hotkey for s in self.sounds if s.hotkey}

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "color": self.color,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "sounds": [s.to_dict() for s in self.sounds],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SoundPack":
        if not isinstance(data, dict):
            raise ValueError(tr("pack.json must contain a JSON object."))
        if not data.get("id") and not data.get("name"):
            raise ValueError(tr("pack.json needs an id or a name."))
        sounds: list[Sound] = []
        bad = 0
        for item in data.get("sounds", []) or []:
            try:
                sounds.append(Sound.from_dict(item))
            except (ValueError, TypeError, KeyError):
                bad += 1
        pack = cls(
            id=str(data.get("id") or slugify(str(data.get("name")))),
            name=str(data.get("name") or data.get("id")),
            description=str(data.get("description", "") or ""),
            color=str(data.get("color", "#22d3ee") or "#22d3ee"),
            sounds=sounds,
            version=int(data.get("version", 1) or 1),
            created_at=str(data.get("created_at", "") or ""),
            updated_at=str(data.get("updated_at", "") or ""),
        )
        if bad:
            pack.description = (pack.description + " " + tr("({count} invalid sound entries skipped)", count=bad)).strip()
        return pack
