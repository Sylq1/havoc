"""Streaming voice processing: high-pass, spectral noise reduction, gate.

All processors work on mono float32 blocks at 48 kHz and keep their state
between blocks so the live voice path stays click-free.
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np
from scipy.signal import butter, sosfilt

DEFAULT_SR = 48000


def lin_to_db(value: float) -> float:
    return 20.0 * math.log10(max(float(value), 1e-12))


def db_to_lin(db: float) -> float:
    return 10.0 ** (float(db) / 20.0)


def block_rms_db(block: np.ndarray) -> float:
    x = np.asarray(block, dtype=np.float64)
    if x.size == 0:
        return -120.0
    return lin_to_db(math.sqrt(float(np.mean(x * x))))


def block_peak_db(block: np.ndarray) -> float:
    x = np.asarray(block, dtype=np.float64)
    if x.size == 0:
        return -120.0
    return lin_to_db(float(np.max(np.abs(x))))


class HighPassFilter:
    """2nd-order Butterworth high-pass (default 80 Hz) with carried state."""

    def __init__(self, cutoff_hz: float = 80.0, sr: int = DEFAULT_SR, order: int = 2) -> None:
        self.sr = int(sr)
        self.cutoff_hz = float(cutoff_hz)
        self.order = int(order)
        self._sos = butter(self.order, self.cutoff_hz, btype="highpass", fs=self.sr, output="sos")
        self._zi = np.zeros((self._sos.shape[0], 2), dtype=np.float64)

    def reset(self) -> None:
        self._zi[:] = 0.0

    def process(self, block: np.ndarray) -> np.ndarray:
        x = np.asarray(block, dtype=np.float64)
        if x.size == 0:
            return np.zeros(0, dtype=np.float32)
        y, self._zi = sosfilt(self._sos, x, zi=self._zi)
        return y.astype(np.float32)


class NoiseGate:
    """Envelope gate with attack/release smoothing and hysteresis.

    The gate opens when a block reaches ``threshold_db`` and closes again when
    the level falls ``hysteresis_db`` below it.  A closed gate applies
    ``floor_db`` attenuation instead of hard muting, which sounds natural.
    """

    def __init__(
        self,
        sr: int = DEFAULT_SR,
        threshold_db: float = -45.0,
        attack_ms: float = 5.0,
        release_ms: float = 150.0,
        floor_db: float = -40.0,
        hysteresis_db: float = 3.0,
    ) -> None:
        self.sr = int(sr)
        self.threshold_db = float(threshold_db)
        self.attack_ms = float(attack_ms)
        self.release_ms = float(release_ms)
        self.floor_db = float(floor_db)
        self.hysteresis_db = float(hysteresis_db)
        self._floor_lin = db_to_lin(self.floor_db)
        self._gain = self._floor_lin
        self._open = False

    def reset(self) -> None:
        self._gain = self._floor_lin
        self._open = False

    @property
    def is_open(self) -> bool:
        return self._open

    @property
    def gain(self) -> float:
        return self._gain

    def process(self, block: np.ndarray) -> np.ndarray:
        x = np.asarray(block, dtype=np.float32)
        if x.size == 0:
            return x
        level = block_rms_db(x)
        if self._open:
            if level < self.threshold_db - self.hysteresis_db:
                self._open = False
        elif level >= self.threshold_db:
            self._open = True
        target = 1.0 if self._open else self._floor_lin
        dur = x.size / float(self.sr)
        tau = (self.attack_ms if target > self._gain else self.release_ms) / 1000.0
        tau = max(tau, 1e-4)
        coef = math.exp(-dur / tau)
        self._gain = target + (self._gain - target) * coef
        return (x * self._gain).astype(np.float32)


class SpectralDenoiser:
    """Lightweight streaming spectral noise reducer (WOLA, 50 % overlap).

    Frame size is ``2 * hop`` and hops line up with the engine block size, so
    the algorithmic latency is exactly one hop (5 ms at the default 240-frame
    blocks).  A per-bin noise floor is learned continuously from frames whose
    energy is close to the current floor; speech bins pass, noise bins are
    attenuated down to ``-strength_db``.
    """

    OVER_SUBTRACTION = 1.7
    EPS = 1e-12

    def __init__(self, sr: int = DEFAULT_SR, hop_size: int = 240, strength_db: float = 12.0) -> None:
        self.sr = int(sr)
        self.hop = max(32, int(hop_size))
        self.n = self.hop * 2
        self.strength_db = max(0.0, float(strength_db))
        self._floor_gain = db_to_lin(-self.strength_db)
        win = np.sqrt(np.hanning(self.n + 1)[:-1]).astype(np.float64)  # periodic sqrt-Hann
        self._window = win
        self._in_buf = np.zeros(0, dtype=np.float64)
        self._out_fifo = np.zeros(self.hop, dtype=np.float64)  # priming = latency
        self._tail = np.zeros(self.hop, dtype=np.float64)
        self._noise_psd: np.ndarray | None = None
        self._warmup: list[np.ndarray] = []
        self._warmup_frames = 24  # ~120 ms of frames before the noise floor is fixed
        self._prev_gain: np.ndarray | None = None
        self._kernel = np.array([0.25, 0.5, 0.25])
        self._fed_samples = 0

    @property
    def latency_samples(self) -> int:
        return self.hop

    def reset(self) -> None:
        self._in_buf = np.zeros(0, dtype=np.float64)
        self._out_fifo = np.zeros(self.hop, dtype=np.float64)
        self._tail = np.zeros(self.hop, dtype=np.float64)
        self._noise_psd = None
        self._warmup = []
        self._prev_gain = None
        self._fed_samples = 0

    def _update_noise(self, power: np.ndarray, frame_power: float) -> None:
        if self._noise_psd is None:
            # Warm-up: per-bin minimum over the first frames is a robust noise
            # floor that ignores short speech onsets.
            self._warmup.append(power)
            if len(self._warmup) >= self._warmup_frames:
                self._noise_psd = np.median(np.stack(self._warmup, axis=0), axis=0) + self.EPS
                self._warmup = []
            return
        noise_power = float(np.sum(self._noise_psd)) + self.EPS
        if frame_power < 2.0 * noise_power:
            # Quiet frame: adapt quickly to the current background noise.
            self._noise_psd = 0.80 * self._noise_psd + 0.20 * power
        else:
            # Speech-like frame: only a slow upward creep for bins that are
            # quieter than the estimate and a tiny drift for the rest.
            creep = self._noise_psd * 1.002
            self._noise_psd = np.where(power < self._noise_psd, 0.90 * self._noise_psd + 0.10 * power, creep)

    def _process_frame(self, frame: np.ndarray) -> np.ndarray:
        spec = np.fft.rfft(frame * self._window)
        power = (spec.real ** 2 + spec.imag ** 2).astype(np.float64)
        self._update_noise(power, float(np.sum(power)) + self.EPS)
        if self._noise_psd is None:
            # Still warming up: pass the frame through unchanged.
            gain = np.ones_like(power)
        else:
            snr = power / (self._noise_psd + self.EPS)
            gain = np.sqrt(np.clip(1.0 - self.OVER_SUBTRACTION / np.maximum(snr, 1e-6), 0.0, 1.0))
            gain = np.convolve(gain, self._kernel, mode="same")
            gain = np.maximum(gain, self._floor_gain)
        if self._prev_gain is None:
            self._prev_gain = gain
        else:
            rising = gain > self._prev_gain
            self._prev_gain = np.where(
                rising,
                0.35 * self._prev_gain + 0.65 * gain,
                0.80 * self._prev_gain + 0.20 * gain,
            )
        y = np.fft.irfft(spec * self._prev_gain, n=self.n) * self._window
        out = y[: self.hop] + self._tail
        self._tail = y[self.hop:]
        return out

    def process(self, block: np.ndarray) -> np.ndarray:
        x = np.asarray(block, dtype=np.float64)
        want = x.size
        if want == 0:
            return np.zeros(0, dtype=np.float32)
        self._fed_samples += want
        buf = np.concatenate([self._in_buf, x]) if self._in_buf.size else x.copy()
        produced: list[np.ndarray] = []
        while buf.size >= self.n:
            produced.append(self._process_frame(buf[: self.n]))
            buf = buf[self.hop:]
        self._in_buf = buf
        if produced:
            self._out_fifo = np.concatenate([self._out_fifo] + produced)
        if self._out_fifo.size >= want:
            out = self._out_fifo[:want].copy()
            self._out_fifo = self._out_fifo[want:]
        else:
            # Only possible if callers push blocks that are not multiples of
            # the hop; keep the stream aligned by emitting silence first.
            pad = want - self._out_fifo.size
            out = np.concatenate([np.zeros(pad), self._out_fifo])
            self._out_fifo = np.zeros(0, dtype=np.float64)
        return out.astype(np.float32)

    def flush(self) -> np.ndarray:
        """Emit the last buffered hop and reset the denoiser.

        With hop-aligned blocks the newest hop is still held back (latency).
        Feeding one hop of silence pushes it through the overlap-add stage so
        no audio is lost when the stream stops.
        """
        if self._fed_samples == 0:
            self.reset()
            return np.zeros(0, dtype=np.float32)
        if self._in_buf.size:
            tail = self.process(np.zeros(self.hop, dtype=np.float32))
        else:
            tail = self._out_fifo[: self.hop].copy()
        self.reset()
        return np.asarray(tail, dtype=np.float32)


class VoiceProcessor:
    """Complete voice chain: high-pass -> spectral denoise -> noise gate."""

    def __init__(
        self,
        sr: int = DEFAULT_SR,
        blocksize: int = 240,
        *,
        highpass_enabled: bool = True,
        highpass_hz: float = 80.0,
        denoise_enabled: bool = True,
        denoise_strength_db: float = 12.0,
        gate_enabled: bool = True,
        gate_threshold_db: float = -45.0,
        gate_attack_ms: float = 5.0,
        gate_release_ms: float = 150.0,
        gate_floor_db: float = -40.0,
    ) -> None:
        self.sr = int(sr)
        self.blocksize = int(blocksize)
        self.highpass: HighPassFilter | None = (
            HighPassFilter(highpass_hz, self.sr) if highpass_enabled else None
        )
        self.denoiser: SpectralDenoiser | None = (
            SpectralDenoiser(self.sr, self.blocksize, denoise_strength_db) if denoise_enabled else None
        )
        self.gate: NoiseGate | None = (
            NoiseGate(
                self.sr,
                threshold_db=gate_threshold_db,
                attack_ms=gate_attack_ms,
                release_ms=gate_release_ms,
                floor_db=gate_floor_db,
            )
            if gate_enabled
            else None
        )

    @classmethod
    def from_settings(cls, settings, blocksize: int | None = None, sr: int = DEFAULT_SR) -> "VoiceProcessor":
        return cls(
            sr=sr,
            blocksize=int(blocksize if blocksize is not None else settings.blocksize),
            highpass_enabled=settings.highpass_enabled,
            highpass_hz=settings.highpass_hz,
            denoise_enabled=settings.denoise_enabled,
            denoise_strength_db=settings.denoise_strength_db,
            gate_enabled=settings.noise_gate_enabled,
            gate_threshold_db=settings.gate_threshold_db,
            gate_attack_ms=settings.gate_attack_ms,
            gate_release_ms=settings.gate_release_ms,
            gate_floor_db=settings.gate_floor_db,
        )

    @property
    def latency_samples(self) -> int:
        return self.denoiser.latency_samples if self.denoiser is not None else 0

    @property
    def latency_ms(self) -> float:
        return 1000.0 * self.latency_samples / float(self.sr)

    def reset(self) -> None:
        if self.highpass is not None:
            self.highpass.reset()
        if self.denoiser is not None:
            self.denoiser.reset()
        if self.gate is not None:
            self.gate.reset()

    def process(self, block: np.ndarray) -> np.ndarray:
        x = np.asarray(block, dtype=np.float32)
        if x.size == 0:
            return x
        if self.highpass is not None:
            x = self.highpass.process(x)
        if self.denoiser is not None:
            x = self.denoiser.process(x)
        if self.gate is not None:
            x = self.gate.process(x)
        return x.astype(np.float32, copy=False)


class VoiceLevelTracker:
    """Windowed RMS/peak tracker for the microphone voice level."""

    def __init__(self, window_s: float = 0.25) -> None:
        self.window_s = float(window_s)
        self._samples: deque[tuple[float, float, int, float]] = deque()  # (now, sum_sq, n, peak)

    def reset(self) -> None:
        self._samples.clear()

    def add(self, raw_block: np.ndarray, now: float) -> tuple[float, float]:
        """Add a block; returns windowed ``(rms_db, peak_db)``."""
        x = np.asarray(raw_block, dtype=np.float64)
        if x.size == 0:
            return self.level()
        sum_sq = float(np.sum(x * x))
        peak = float(np.max(np.abs(x)))
        self._samples.append((now, sum_sq, x.size, peak))
        cutoff = now - self.window_s
        while self._samples and self._samples[0][0] < cutoff:
            self._samples.popleft()
        return self.level()

    def level(self) -> tuple[float, float]:
        if not self._samples:
            return -120.0, -120.0
        total_sq = sum(item[1] for item in self._samples)
        total_n = sum(item[2] for item in self._samples)
        peak = max(item[3] for item in self._samples)
        if total_n == 0 or total_sq <= 0.0:
            return -120.0, max(-120.0, lin_to_db(peak))
        rms = math.sqrt(total_sq / total_n)
        return lin_to_db(rms), max(-120.0, lin_to_db(peak))


class Downsampler:
    """Streaming 48 kHz -> 16 kHz downsampler for Vosk (PCM16 bytes)."""

    def __init__(self, sr: int = DEFAULT_SR, target_sr: int = 16000) -> None:
        if sr % target_sr != 0:
            raise ValueError("Sample rate must be a multiple of the target rate.")
        self.factor = sr // target_sr
        # Steep anti-alias low-pass (~6.7 kHz corner) so 48 kHz content above
        # 8 kHz cannot fold back into the speech band Vosk listens to.
        self._sos = butter(6, 0.42 * target_sr, btype="lowpass", fs=sr, output="sos")
        self._zi = np.zeros((self._sos.shape[0], 2), dtype=np.float64)
        self._leftover = np.zeros(0, dtype=np.float64)

    def reset(self) -> None:
        self._zi[:] = 0.0
        self._leftover = np.zeros(0, dtype=np.float64)

    def process(self, block: np.ndarray) -> np.ndarray:
        x = np.asarray(block, dtype=np.float64)
        if x.size == 0:
            return np.zeros(0, dtype=np.int16)
        y, self._zi = sosfilt(self._sos, x, zi=self._zi)
        buf = np.concatenate([self._leftover, y]) if self._leftover.size else y
        n_out = buf.size // self.factor
        out = buf[: n_out * self.factor : self.factor]
        self._leftover = buf[n_out * self.factor :].copy()
        return np.clip(out * 32767.0, -32768, 32767).astype(np.int16)

    @staticmethod
    def to_pcm16_bytes(samples: np.ndarray) -> bytes:
        return np.asarray(samples, dtype=np.int16).tobytes()
