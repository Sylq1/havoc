"""Audio engine: microphone -> voice processing -> mixer -> outputs.

``AudioEngine`` contains the platform-independent per-block logic and is
driven either by :class:`VirtualAudioIO` (tests / headless) or by
:class:`havoc.audio.sd_io.SoundDeviceIO` (real sound cards, VB-Cable,
headphones).
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np

from .dsp import (
    Downsampler,
    VoiceLevelTracker,
    VoiceProcessor,
    block_peak_db,
    block_rms_db,
    lin_to_db,
)
from .mixer import MixerSettings, PlayDecision, SoundClip, SoundMixer
from ..triggers import ScreamDetector

DEFAULT_SR = 48000


@dataclass
class EngineConfig:
    input_device: str = ""
    primary_output_device: str = "CABLE Input"
    monitor_output_device: str = ""
    monitor_enabled: bool = True
    monitor_volume: float = 0.8
    sample_rate: int = DEFAULT_SR
    blocksize: int = 240


@dataclass
class EngineMetrics:
    running: bool = False
    input_rms_db: float = -120.0
    input_peak_db: float = -120.0
    voice_rms_db: float = -120.0
    voice_peak_db: float = -120.0
    output_rms_db: float = -120.0
    output_peak_db: float = -120.0
    active_sounds: int = 0
    xruns: int = 0
    panic: bool = False
    latency_ms: float = 0.0
    input_name: str = ""
    primary_name: str = ""
    monitor_name: str = ""
    monitor_active: bool = False


class _Follower:
    """Meter follower with instant attack and configurable dB/s release."""

    def __init__(self, decay_db_per_s: float = 28.0) -> None:
        self.decay = float(decay_db_per_s)
        self.value = -120.0
        self._last: float | None = None

    def reset(self) -> None:
        self.value = -120.0
        self._last = None

    def update(self, db: float, now: float) -> float:
        if self._last is not None and now > self._last:
            self.value = max(-120.0, self.value - self.decay * (now - self._last))
        self._last = now
        if db > self.value:
            self.value = db
        return self.value


class AudioEngine:
    """Per-block audio processing core shared by every audio backend."""

    def __init__(
        self,
        mixer: SoundMixer,
        processor: VoiceProcessor,
        config: EngineConfig | None = None,
        *,
        on_scream: Callable[[], None] | None = None,
        on_voice_pcm: Callable[[bytes], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
        downsampler: Downsampler | None = None,
    ) -> None:
        self.mixer = mixer
        self.processor = processor
        self.config = config or EngineConfig(blocksize=processor.blocksize, sample_rate=processor.sr)
        self.sr = int(processor.sr)
        self.blocksize = int(processor.blocksize)
        self.clock = clock
        self.on_scream = on_scream
        self.on_voice_pcm = on_voice_pcm
        self.scream = ScreamDetector()
        self._downsampler = downsampler or Downsampler(self.sr, 16000)
        self._raw_tracker = VoiceLevelTracker(window_s=0.25)
        self._lock = threading.RLock()
        self._io = None
        self._running = False
        self._xruns = 0
        self._in_meter = _Follower()
        self._out_meter = _Follower()
        self._in_peak = _Follower(decay_db_per_s=18.0)
        self._out_peak = _Follower(decay_db_per_s=18.0)
        self._last_voice_rms_db = -120.0
        self._last_voice_peak_db = -120.0
        self._last_output_rms_db = -120.0
        self._last_output_peak_db = -120.0
        self._input_name = ""
        self._primary_name = ""
        self._monitor_name = ""
        self._monitor_active = False
        self._last_error: str | None = None

    # -------------------------------------------------------------- settings
    def configure(self, settings) -> None:
        """Apply trigger/scream related settings from ``havoc.config.Settings``."""
        with self._lock:
            self.scream.threshold_db = float(settings.scream_threshold_db)
            self.scream.hold_ms = float(settings.scream_hold_ms)
            self.scream.cooldown_s = float(settings.scream_cooldown_s)
            self.scream.enabled = bool(settings.scream_enabled)

    def configure_mixer(self, settings) -> None:
        self.mixer.update_settings(
            MixerSettings(
                loudness_match_enabled=bool(settings.loudness_match_enabled),
                loudness_offset_db=float(settings.loudness_offset_db),
                loudness_voice_floor_db=float(settings.loudness_voice_floor_db),
                loudness_max_boost_db=float(settings.loudness_max_boost_db),
                global_cooldown_s=float(settings.global_cooldown_s),
                voice_gain_db=float(settings.voice_gain_db),
                output_ceiling_db=float(settings.output_ceiling_db),
            )
        )

    # ------------------------------------------------------------------- I/O
    @property
    def running(self) -> bool:
        return self._running

    @property
    def io(self):
        return self._io

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def attach(self, io) -> None:
        """Start an I/O backend (``SoundDeviceIO`` or ``VirtualAudioIO``)."""
        self.stop()
        self._io = io
        io.start()
        self._running = True
        info = getattr(io, "info", None)
        if isinstance(info, dict):
            self._input_name = str(info.get("input_name", ""))
            self._primary_name = str(info.get("primary_name", ""))
            self._monitor_name = str(info.get("monitor_name", ""))
            self._monitor_active = bool(info.get("monitor_active", False))

    def detach(self) -> None:
        self.stop()

    def stop(self) -> None:
        io = self._io
        self._io = None
        self._running = False
        self._monitor_active = False
        if io is not None:
            try:
                io.stop()
            except Exception:
                pass

    def note_xrun(self) -> None:
        with self._lock:
            self._xruns += 1

    def note_error(self, message: str) -> None:
        self._last_error = message

    # ------------------------------------------------------------- core block
    def voice_level_db(self) -> float:
        """Current (windowed) voice RMS in dBFS; used for volume matching."""
        with self._lock:
            return self._last_voice_rms_db

    def process_block(self, raw_block: np.ndarray, now: float | None = None) -> np.ndarray:
        """Process one microphone block; returns the stereo output mix."""
        raw = np.asarray(raw_block, dtype=np.float32)
        if raw.ndim == 2:
            raw = raw[:, 0]
        if raw.size == 0:
            raw = np.zeros(self.blocksize, dtype=np.float32)
        t = self.clock() if now is None else float(now)
        dt = raw.size / float(self.sr)

        # 1) Raw level tracking (pre-gate, so loudness matching and scream
        #    detection see the real microphone signal).
        with self._lock:
            voice_rms_db, voice_peak_db = self._raw_tracker.add(raw, t)
            self._last_voice_rms_db = voice_rms_db
            self._last_voice_peak_db = voice_peak_db
            block_db = block_rms_db(raw)

        # 2) Voice processing chain (high-pass -> denoise -> gate).
        voice = self.processor.process(raw)

        # 3) Scream (loudness spike) detection.
        fired = self.scream.update(block_db, t, dt)
        if fired and self.on_scream is not None:
            try:
                self.on_scream()
            except Exception:
                pass

        # 4) Mix the processed voice with active sounds.
        mix = self.mixer.mix(raw.size, voice)

        # 5) Feed 16 kHz PCM16 (processed voice) to the speech recognizer.
        if self.on_voice_pcm is not None:
            try:
                pcm = self._downsampler.process(voice)
                if pcm.size:
                    self.on_voice_pcm(Downsampler.to_pcm16_bytes(pcm))
            except Exception:
                pass

        # 6) Meters.
        in_db = block_db
        in_peak = block_peak_db(raw)
        out_db = block_rms_db(mix)
        out_peak = block_peak_db(mix)
        with self._lock:
            self._in_meter.update(in_db, t)
            self._in_peak.update(in_peak, t)
            self._out_meter.update(out_db, t)
            self._out_peak.update(out_peak, t)
            self._last_output_rms_db = out_db
            self._last_output_peak_db = out_peak
        self._last_block_metrics = (in_db, in_peak, voice_rms_db, voice_peak_db, out_db, out_peak)
        return mix

    # -------------------------------------------------------------- triggers
    def trigger(
        self,
        sound,
        clip: SoundClip,
        *,
        source: str = "manual",
        matched_text: str = "",
        now: float | None = None,
        bypass_cooldown: bool = False,
    ) -> PlayDecision:
        with self._lock:
            voice_rms = self._last_voice_rms_db
        return self.mixer.trigger(
            sound,
            clip,
            source=source,
            matched_text=matched_text,
            voice_rms_db=voice_rms,
            now=now,
            bypass_cooldown=bypass_cooldown,
        )

    # --------------------------------------------------------------- metrics
    def latency_ms(self) -> float:
        """Estimated processing latency: input block + DSP + output queue."""
        algo = 0.0
        with self._lock:
            algo = (self.blocksize + self.processor.latency_samples + self.blocksize) * 1000.0 / self.sr
        io = self._io
        extra = float(getattr(io, "device_latency_ms", 0.0) or 0.0)
        return algo + extra

    def metrics(self) -> EngineMetrics:
        with self._lock:
            io = self._io
            dev_latency = float(getattr(io, "device_latency_ms", 0.0) or 0.0) if io else 0.0
            return EngineMetrics(
                running=self._running,
                input_rms_db=max(-120.0, self._in_meter.value),
                input_peak_db=max(-120.0, self._in_peak.value),
                voice_rms_db=self._last_voice_rms_db,
                voice_peak_db=self._last_voice_peak_db,
                output_rms_db=max(-120.0, self._out_meter.value),
                output_peak_db=max(-120.0, self._out_peak.value),
                active_sounds=len(self.mixer.active_sounds()),
                xruns=self._xruns,
                panic=self.mixer.panic,
                latency_ms=(self.blocksize + self.processor.latency_samples + self.blocksize) * 1000.0 / self.sr + dev_latency,
                input_name=self._input_name,
                primary_name=self._primary_name,
                monitor_name=self._monitor_name,
                monitor_active=self._monitor_active,
            )

    def reset_meters(self) -> None:
        with self._lock:
            self._in_meter.reset()
            self._out_meter.reset()
            self._in_peak.reset()
            self._out_peak.reset()
            self._raw_tracker.reset()


class VirtualAudioIO:
    """In-memory audio device used by tests and headless operation.

    ``feed(block)`` pushes one microphone block through the engine and records
    what would be sent to the primary output (slow) and the monitor output
    (headphones).  With ``realtime=True`` a background thread does the same at
    the real block rate, optionally pulling microphone audio from
    ``mic_source(block_index, frames) -> np.ndarray``.
    """

    def __init__(
        self,
        engine: AudioEngine,
        *,
        monitor_enabled: bool = True,
        monitor_volume: float = 0.8,
        realtime: bool = False,
        mic_source: Callable[[int, int], np.ndarray] | None = None,
    ) -> None:
        self.engine = engine
        self.monitor_enabled = bool(monitor_enabled)
        self.monitor_volume = float(monitor_volume)
        self.realtime = bool(realtime)
        self.mic_source = mic_source
        self.sr = engine.sr
        self.blocksize = engine.blocksize
        self.primary_blocks: list[np.ndarray] = []
        self.monitor_blocks: list[np.ndarray] = []
        self.input_blocks: list[np.ndarray] = []
        self.started = False
        self.info = {
            "input_name": "Virtual Microphone",
            "primary_name": "Virtual CABLE Input",
            "monitor_name": "Virtual Headphones" if monitor_enabled else "",
            "monitor_active": monitor_enabled,
        }
        self.device_latency_ms = 0.0
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.RLock()

    @property
    def primary(self) -> np.ndarray:
        """All primary-output audio captured so far as one array (n, 2)."""
        with self._lock:
            if not self.primary_blocks:
                return np.zeros((0, 2), dtype=np.float32)
            return np.concatenate(self.primary_blocks, axis=0)

    @property
    def monitor(self) -> np.ndarray:
        with self._lock:
            if not self.monitor_blocks:
                return np.zeros((0, 2), dtype=np.float32)
            return np.concatenate(self.monitor_blocks, axis=0)

    def _record(self, raw: np.ndarray, mix: np.ndarray) -> None:
        with self._lock:
            self.input_blocks.append(np.asarray(raw, dtype=np.float32).copy())
            self.primary_blocks.append(mix.copy())
            if self.monitor_enabled:
                self.monitor_blocks.append((mix * self.monitor_volume).astype(np.float32))
            else:
                self.monitor_blocks.append(np.zeros_like(mix))

    def feed(self, raw_block: np.ndarray, now: float | None = None) -> np.ndarray:
        raw = np.asarray(raw_block, dtype=np.float32).reshape(-1)
        mix = self.engine.process_block(raw, now=now)
        self._record(raw, mix)
        return mix

    def start(self) -> None:
        self.started = True
        if self.realtime and self._thread is None:
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="HavocVirtualAudio", daemon=True)
            self._thread.start()
        self.engine._monitor_active = self.monitor_enabled

    def _run(self) -> None:
        idx = 0
        period = self.blocksize / float(self.sr)
        next_t = time.monotonic()
        while not self._stop.is_set():
            if self.mic_source is not None:
                raw = np.asarray(self.mic_source(idx, self.blocksize), dtype=np.float32).reshape(-1)
            else:
                raw = np.zeros(self.blocksize, dtype=np.float32)
            self.feed(raw)
            idx += 1
            next_t += period
            delay = next_t - time.monotonic()
            if delay > 0:
                self._stop.wait(delay)
            else:
                next_t = time.monotonic()

    def stop(self) -> None:
        self.started = False
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        self._thread = None
