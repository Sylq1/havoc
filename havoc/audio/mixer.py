"""Real-time sound mixer: voice pass-through, sound effects, cooldowns, rules.

Everything in this module is deterministic and clock-injectable so the
behaviour can be unit-tested without audio hardware.
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

DEFAULT_SR = 48000


def _db_to_lin(db: float) -> float:
    return 10.0 ** (float(db) / 20.0)


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


@dataclass
class SoundClip:
    """Decoded, normalised audio for one sound (48 kHz stereo float32)."""

    id: str
    title: str
    samples: np.ndarray            # float32, shape (n, 2)
    rms_db: float = -18.0
    peak_db: float = -1.0
    duration_s: float = 0.0

    def __post_init__(self) -> None:
        x = np.asarray(self.samples, dtype=np.float32)
        if x.ndim == 1:
            x = np.stack([x, x], axis=1)
        elif x.ndim == 2 and x.shape[1] == 1:
            x = np.repeat(x, 2, axis=1)
        self.samples = np.ascontiguousarray(x, dtype=np.float32)
        if not self.duration_s and self.samples.shape[0]:
            self.duration_s = self.samples.shape[0] / float(DEFAULT_SR)
        # Use stored measurements when they were not supplied.
        if self.samples.size and (self.rms_db == -18.0 and self.peak_db == -1.0):
            rms = float(np.sqrt(np.mean(self.samples.astype(np.float64) ** 2)))
            peak = float(np.max(np.abs(self.samples)))
            if rms > 0:
                self.rms_db = 20.0 * math.log10(max(rms, 1e-12))
                self.peak_db = 20.0 * math.log10(max(peak, 1e-12))


@dataclass
class MixerSettings:
    loudness_match_enabled: bool = True
    loudness_offset_db: float = 6.0
    loudness_voice_floor_db: float = -35.0
    loudness_max_boost_db: float = 15.0
    global_cooldown_s: float = 0.35
    voice_gain_db: float = 0.0
    output_ceiling_db: float = -1.0


def compute_volume_gain_db(
    voice_rms_db: float,
    *,
    sound_rms_db: float,
    loudness_offset_db: float = 6.0,
    trim_db: float = 0.0,
    voice_floor_db: float = -35.0,
    max_boost_db: float = 15.0,
    matching_enabled: bool = True,
    min_gain_db: float = -24.0,
) -> float:
    """Gain applied to a sound so it sits at a pleasant level over the voice.

    * The sound asset is normalised to ``sound_rms_db`` (about -18 dBFS).
    * With matching enabled the sound is placed ``loudness_offset_db`` above
      the current voice RMS (the "loudness sensitivity").
    * A silent/quiet mic uses ``voice_floor_db`` as reference so hotkeys still
      produce an audible sound.
    * ``trim_db`` (per-sound base volume trim) is added on top.
    * The automatic part is clamped to ``[min_gain_db, max_boost_db]``.
    """
    trim = _clamp(float(trim_db), -24.0, 12.0)
    if not matching_enabled:
        return trim
    voice = float(voice_rms_db)
    reference = voice_floor_db if voice <= -100.0 else max(voice, float(voice_floor_db))
    auto = (reference + float(loudness_offset_db) - float(sound_rms_db))
    auto = _clamp(auto, float(min_gain_db), float(max_boost_db))
    return _clamp(auto + trim, float(min_gain_db) - 12.0, float(max_boost_db) + 12.0)


def soft_limit(samples: np.ndarray, ceiling: float) -> np.ndarray:
    """Transparent output ceiling: scale the block linearly when it exceeds +/- ceiling.

    No tanh or other waveshaping is used: below the ceiling the samples pass
    through bit-exact, and above it the whole block is multiplied by one
    constant factor so relative levels and waveforms stay intact.
    """
    ceiling = float(ceiling)
    x = np.asarray(samples, dtype=np.float32)
    if ceiling <= 0:
        return np.zeros_like(x)
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if peak <= ceiling or peak <= 0.0:
        return x
    return (x * np.float32(ceiling / peak)).astype(np.float32, copy=False)


@dataclass
class ActiveSound:
    instance_id: int
    sound_id: str
    title: str
    samples: np.ndarray
    gain_lin: float
    gain_db: float
    position: int = 0
    source: str = ""
    matched_text: str = ""
    started_at: float = 0.0

    @property
    def finished(self) -> bool:
        return self.position >= self.samples.shape[0]

    @property
    def remaining(self) -> int:
        return max(0, self.samples.shape[0] - self.position)


@dataclass
class PlayDecision:
    accepted: bool
    reason: str
    sound_id: str
    gain_db: float = 0.0
    instance_id: int = 0
    cut_instances: list[int] = field(default_factory=list)


class SoundMixer:
    """Thread-safe mixer driven by the audio thread.

    Rules, checked in this order on every trigger:
      1. panic mute active          -> rejected ("panic")
      2. global cooldown            -> rejected ("global_cooldown")
      3. per-sound cooldown         -> rejected ("cooldown")   (skipped for replay)
      4. overlap rule with playing sounds:
           ignore -> rejected ("overlap_ignore")
           cut    -> playing sounds are stopped, new sound starts
           stack  -> new sound is added on top
      5. accepted: cooldowns are stamped and the sound becomes active.
    Rejected triggers never consume a cooldown.
    """

    def __init__(
        self,
        settings: MixerSettings | None = None,
        sr: int = DEFAULT_SR,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.sr = int(sr)
        self.settings = settings or MixerSettings()
        self._clock = clock
        self._lock = threading.RLock()
        self._active: list[ActiveSound] = []
        self._last_trigger: dict[str, float] = {}
        self._last_global: float | None = None
        self._next_instance = 1
        self._panic = False

    # ----------------------------------------------------------- properties
    @property
    def panic(self) -> bool:
        return self._panic

    def update_settings(self, settings: MixerSettings) -> None:
        with self._lock:
            self.settings = settings

    def last_trigger_time(self, sound_id: str) -> float | None:
        return self._last_trigger.get(sound_id)

    def last_global_time(self) -> float | None:
        return self._last_global

    # --------------------------------------------------------------- trigger
    def trigger(
        self,
        sound,
        clip: SoundClip,
        *,
        source: str = "manual",
        matched_text: str = "",
        voice_rms_db: float = -90.0,
        now: float | None = None,
        bypass_cooldown: bool = False,
    ) -> PlayDecision:
        with self._lock:
            t = self._clock() if now is None else float(now)
            sound_id = str(getattr(sound, "id", clip.id))
            if self._panic:
                return PlayDecision(False, "panic", sound_id)
            if not bypass_cooldown:
                if (
                    self._last_global is not None
                    and (t - self._last_global) < self.settings.global_cooldown_s - 1e-12
                ):
                    return PlayDecision(False, "global_cooldown", sound_id)
                last = self._last_trigger.get(sound_id)
                cooldown = float(getattr(sound, "cooldown_s", 1.5))
                if last is not None and (t - last) < cooldown - 1e-12:
                    return PlayDecision(False, "cooldown", sound_id)
                policy = str(getattr(sound, "overlap", "stack"))
                cut_ids: list[int] = []
                if self._active:
                    if policy == "ignore":
                        return PlayDecision(False, "overlap_ignore", sound_id)
                    if policy == "cut":
                        cut_ids = [a.instance_id for a in self._active]
                        self._active.clear()
                else:
                    cut_ids = []
            else:
                cut_ids = []

            trim = float(getattr(sound, "volume_trim_db", 0.0))
            gain_db = compute_volume_gain_db(
                voice_rms_db,
                sound_rms_db=clip.rms_db,
                loudness_offset_db=self.settings.loudness_offset_db,
                trim_db=trim,
                voice_floor_db=self.settings.loudness_voice_floor_db,
                max_boost_db=self.settings.loudness_max_boost_db,
                matching_enabled=self.settings.loudness_match_enabled,
            )
            instance_id = self._next_instance
            self._next_instance += 1
            self._active.append(
                ActiveSound(
                    instance_id=instance_id,
                    sound_id=sound_id,
                    title=str(getattr(sound, "title", clip.title)),
                    samples=clip.samples,
                    gain_lin=_db_to_lin(gain_db),
                    gain_db=gain_db,
                    source=source,
                    matched_text=matched_text,
                    started_at=t,
                )
            )
            self._last_trigger[sound_id] = t
            self._last_global = t
            return PlayDecision(True, "ok", sound_id, gain_db=gain_db, instance_id=instance_id, cut_instances=cut_ids)

    # ------------------------------------------------------------------- mix
    def mix(self, frames: int, voice_block: np.ndarray | None = None) -> np.ndarray:
        """Mix one block: returns stereo float32 ``(frames, 2)``."""
        with self._lock:
            out = np.zeros((frames, 2), dtype=np.float32)
            if self._panic:
                return out
            if voice_block is not None and len(voice_block) > 0:
                v = np.asarray(voice_block, dtype=np.float32)
                if v.ndim == 2:
                    v = np.mean(v, axis=1)
                n = min(frames, v.size)
                gain = _db_to_lin(self.settings.voice_gain_db)
                out[:n, 0] += v[:n] * gain
                out[:n, 1] += v[:n] * gain
            if self._active:
                still_active: list[ActiveSound] = []
                for act in self._active:
                    pos = act.position
                    chunk = act.samples[pos : pos + frames]
                    m = chunk.shape[0]
                    if m > 0:
                        out[:m] += chunk * act.gain_lin
                        act.position = pos + m
                    if act.position < act.samples.shape[0]:
                        still_active.append(act)
                self._active = still_active
            ceiling = _db_to_lin(self.settings.output_ceiling_db)
            return soft_limit(out, ceiling)

    # ------------------------------------------------------------- management
    def set_panic(self, active: bool) -> None:
        with self._lock:
            self._panic = bool(active)
            if self._panic and self._active:
                self._active.clear()

    def cut_all(self) -> list[ActiveSound]:
        with self._lock:
            stopped = list(self._active)
            self._active.clear()
            return stopped

    def stop_instance(self, instance_id: int) -> bool:
        with self._lock:
            before = len(self._active)
            self._active = [a for a in self._active if a.instance_id != instance_id]
            return len(self._active) < before

    def active_sounds(self) -> list[ActiveSound]:
        with self._lock:
            return [
                ActiveSound(
                    instance_id=a.instance_id,
                    sound_id=a.sound_id,
                    title=a.title,
                    samples=a.samples,
                    gain_lin=a.gain_lin,
                    gain_db=a.gain_db,
                    position=a.position,
                    source=a.source,
                    matched_text=a.matched_text,
                    started_at=a.started_at,
                )
                for a in self._active
            ]

    def is_playing(self, sound_id: str | None = None) -> bool:
        with self._lock:
            if sound_id is None:
                return bool(self._active)
            return any(a.sound_id == sound_id for a in self._active)

    def reset_cooldowns(self) -> None:
        with self._lock:
            self._last_trigger.clear()
            self._last_global = None
