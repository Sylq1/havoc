"""Trigger controller: glues triggers (voice/keyword, scream, hotkeys, clicks)
to the mixer, the sound clips of the active pack and the trigger history.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from .audio.mixer import PlayDecision, SoundClip, SoundMixer
from .history import HistoryEntry, TriggerHistory
from .models import Sound, SoundPack
from .triggers import TriggerIndex


class TriggerController:
    """Thread-safe coordinator for every sound trigger."""

    def __init__(
        self,
        mixer: SoundMixer,
        history: TriggerHistory,
        *,
        clock: Callable[[], float] = time.monotonic,
        notify: Callable[[str, object], None] | None = None,
    ) -> None:
        self.mixer = mixer
        self.history = history
        self._clock = clock
        self._notify = notify
        self._lock = threading.RLock()
        self.pack: SoundPack | None = None
        self._clips: dict[str, SoundClip] = {}
        self._index = TriggerIndex()
        self._panic = False

    # ------------------------------------------------------------------ pack
    def set_pack(self, pack: SoundPack | None, clips: dict[str, SoundClip] | None = None) -> None:
        with self._lock:
            self.pack = pack
            self._clips = dict(clips or {})
            self._index = TriggerIndex.from_sounds(pack.sounds if pack else [])
            self.mixer.cut_all()

    def set_clips(self, clips: dict[str, SoundClip]) -> None:
        with self._lock:
            self._clips = dict(clips)

    def update_sound(self, sound: Sound) -> None:
        """Rebuild the keyword index after a sound was edited in the UI."""
        with self._lock:
            if self.pack is None:
                return
            self._index = TriggerIndex.from_sounds(self.pack.sounds)

    def _emit(self, kind: str, payload: object) -> None:
        if self._notify is not None:
            try:
                self._notify(kind, payload)
            except Exception:
                pass

    # --------------------------------------------------------------- triggers
    def trigger_sound(
        self,
        sound_id: str,
        source: str = "manual",
        matched_text: str = "",
        *,
        bypass_cooldown: bool = False,
    ) -> PlayDecision:
        with self._lock:
            pack = self.pack
            sound = pack.sound_by_id(sound_id) if pack is not None else None
            if sound is None:
                return PlayDecision(False, "not_found", sound_id)
            if not sound.enabled and source in ("keyword", "scream"):
                return PlayDecision(False, "disabled", sound_id)
            clip = self._clips.get(sound_id)
            if clip is None:
                return PlayDecision(False, "missing_audio", sound_id)
            decision = self.mixer.trigger(
                sound,
                clip,
                source=source,
                matched_text=matched_text,
                now=self._clock(),
                bypass_cooldown=bypass_cooldown,
            )
            if decision.accepted:
                entry = self.history.add(
                    sound.id,
                    sound.title,
                    source,
                    matched_text=matched_text,
                    gain_db=decision.gain_db,
                    instance_id=decision.instance_id,
                )
                self._emit("trigger", entry)
            else:
                self._emit("rejected", (sound_id, decision.reason))
            return decision

    def handle_transcript(self, text: str, final: bool = False) -> list[PlayDecision]:
        """Match a Vosk partial/final transcript against the active pack."""
        with self._lock:
            if self.pack is None or not text:
                return []
            matches = self._index.match(text, is_final=final)
            decisions: list[PlayDecision] = []
            for sound_id, keyword in matches:
                decisions.append(self.trigger_sound(sound_id, "keyword", matched_text=keyword))
            return decisions

    def handle_scream(self) -> list[PlayDecision]:
        """Trigger every enabled sound of the active pack flagged for screams."""
        with self._lock:
            if self.pack is None:
                return []
            out: list[PlayDecision] = []
            for sound in self.pack.sounds:
                if sound.enabled and sound.scream:
                    out.append(self.trigger_sound(sound.id, "scream", matched_text="loud voice"))
            return out

    def handle_hotkey(self, sound_id: str) -> PlayDecision:
        return self.trigger_sound(sound_id, "hotkey")

    # ----------------------------------------------------------- replay / undo
    def replay(self, entry_id: int) -> PlayDecision:
        with self._lock:
            entry = self.history.get(entry_id)
            if entry is None:
                return PlayDecision(False, "not_found", "")
            return self.trigger_sound(entry.sound_id, "replay", matched_text=entry.matched_text, bypass_cooldown=True)

    def undo(self, entry_id: int | None = None) -> HistoryEntry | None:
        """Stop the sound of a recent trigger (default: newest undoable)."""
        with self._lock:
            entry = self.history.get(entry_id) if entry_id is not None else self.history.latest_undoable()
            if entry is None or entry.undone:
                return None
            self.mixer.stop_instance(entry.instance_id)
            updated = self.history.mark_undone(entry.entry_id)
            if updated is not None:
                self._emit("undo", updated)
            return updated

    # ------------------------------------------------------------------ panic
    @property
    def panic(self) -> bool:
        return self._panic

    def set_panic(self, active: bool) -> bool:
        with self._lock:
            self._panic = bool(active)
            self.mixer.set_panic(self._panic)
            self._emit("panic", self._panic)
            return self._panic

    def toggle_panic(self) -> bool:
        return self.set_panic(not self._panic)
