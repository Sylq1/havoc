"""Recent-trigger history with replay and undo support."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, replace
from typing import Callable

from .i18n import tr


@dataclass
class HistoryEntry:
    entry_id: int
    timestamp: float
    sound_id: str
    title: str
    source: str
    matched_text: str = ""
    gain_db: float = 0.0
    instance_id: int = 0
    undone: bool = False

    @property
    def time_text(self) -> str:
        return time.strftime("%H:%M:%S", time.localtime(self.timestamp))

    @property
    def source_label(self) -> str:
        label = {
            "hotkey": "Hotkey",
            "click": "Click",
            "manual": "Manual",
            "keyword": "Keyword",
            "scream": "Scream",
            "replay": "Replay",
        }.get(self.source, self.source.title() or "Manual")
        return tr(label)


SOURCE_ICONS = {
    "hotkey": "⌨",
    "click": "🖱",
    "manual": "▶",
    "keyword": "🎙",
    "scream": "🔊",
    "replay": "↻",
}


class TriggerHistory:
    """Thread-safe ring buffer of accepted triggers (newest first)."""

    def __init__(self, max_entries: int = 60, clock: Callable[[], float] = time.time) -> None:
        self.max_entries = int(max_entries)
        self._clock = clock
        self._entries: deque[HistoryEntry] = deque(maxlen=self.max_entries)
        self._next_id = 1
        self._lock = threading.RLock()

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def add(
        self,
        sound_id: str,
        title: str,
        source: str,
        matched_text: str = "",
        gain_db: float = 0.0,
        instance_id: int = 0,
        now: float | None = None,
    ) -> HistoryEntry:
        with self._lock:
            entry = HistoryEntry(
                entry_id=self._next_id,
                timestamp=self._clock() if now is None else float(now),
                sound_id=sound_id,
                title=title,
                source=source,
                matched_text=matched_text,
                gain_db=float(gain_db),
                instance_id=instance_id,
            )
            self._next_id += 1
            self._entries.appendleft(entry)
            return entry

    def snapshot(self) -> list[HistoryEntry]:
        with self._lock:
            return [replace(e) for e in self._entries]

    def get(self, entry_id: int) -> HistoryEntry | None:
        with self._lock:
            for entry in self._entries:
                if entry.entry_id == entry_id:
                    return entry
            return None

    def mark_undone(self, entry_id: int) -> HistoryEntry | None:
        with self._lock:
            for entry in self._entries:
                if entry.entry_id == entry_id:
                    entry.undone = True
                    return replace(entry)
            return None

    def latest_undoable(self) -> HistoryEntry | None:
        with self._lock:
            for entry in self._entries:
                if not entry.undone:
                    return entry
            return None

    def __len__(self) -> int:
        return len(self._entries)
