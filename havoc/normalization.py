"""Audio decoding, WAV output, loudness normalisation and playback gain helpers.

Default pack sounds keep their original file format (the 32 owner-supplied
MP3s); playback loads them at native rate/channels, resamples to 48 kHz only
when needed and applies one transparent linear gain (`normalize_for_playback`).
"""

from __future__ import annotations

import math
import os
import tempfile
from dataclasses import dataclass
from math import gcd
from pathlib import Path

from .i18n import tr

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

TARGET_SR = 48000
TARGET_RMS_DB = -18.0
PEAK_CEILING_DB = -1.0
SILENCE_THRESHOLD_DB = -50.0
GATED_FRAME_MS = 20.0
GATED_FLOOR_DB = -45.0
MAX_DURATION_S = 12.0


class AudioFormatError(RuntimeError):
    """Raised when a file cannot be decoded or is not usable audio."""


@dataclass
class NormalizedAudio:
    samples: np.ndarray        # float32, shape (n, 2), 48 kHz
    sample_rate: int
    rms_db: float
    peak_db: float
    duration_s: float
    source_sample_rate: int


# --------------------------------------------------------------------- helpers
def lin_to_db(value: float) -> float:
    return 20.0 * math.log10(max(float(value), 1e-12))


def db_to_lin(db: float) -> float:
    return 10.0 ** (float(db) / 20.0)


def rms_db(samples: np.ndarray) -> float:
    x = np.asarray(samples, dtype=np.float64)
    if x.size == 0:
        return -120.0
    return lin_to_db(math.sqrt(float(np.mean(x * x))))


def peak_db(samples: np.ndarray) -> float:
    x = np.asarray(samples, dtype=np.float64)
    if x.size == 0:
        return -120.0
    return lin_to_db(float(np.max(np.abs(x))))


def to_stereo(samples: np.ndarray) -> np.ndarray:
    """Return float32 stereo (n, 2)."""
    x = np.asarray(samples, dtype=np.float32)
    if x.ndim == 1:
        return np.stack([x, x], axis=1)
    if x.ndim == 2:
        if x.shape[1] == 1:
            return np.repeat(x, 2, axis=1)
        if x.shape[1] == 2:
            return x
        return np.mean(x[:, :2], axis=1, keepdims=True).repeat(2, axis=1) if x.shape[1] > 2 else x
    raise AudioFormatError(tr("Unsupported audio array shape."))


def resample_to(samples: np.ndarray, sr_in: int, sr_out: int = TARGET_SR) -> np.ndarray:
    """Resample along axis 0 (high quality polyphase)."""
    x = np.asarray(samples, dtype=np.float32)
    if sr_in == sr_out or x.shape[0] == 0:
        return x
    if sr_in <= 0 or sr_out <= 0:
        raise AudioFormatError(tr("Invalid sample rate."))
    g = gcd(int(sr_in), int(sr_out))
    up, down = int(sr_out // g), int(sr_in // g)
    y = resample_poly(x, up, down, axis=0)
    return y.astype(np.float32, copy=False)


def gated_rms_db(samples: np.ndarray, sr: int = TARGET_SR) -> float:
    """RMS of the active (non-silent) part of a sound, in dBFS."""
    x = np.asarray(samples, dtype=np.float64)
    if x.ndim == 2:
        mono = np.mean(x, axis=1)
    else:
        mono = x
    if mono.size == 0:
        return -120.0
    frame = max(1, int(sr * GATED_FRAME_MS / 1000.0))
    n_frames = mono.size // frame
    floor = db_to_lin(GATED_FLOOR_DB)
    if n_frames == 0:
        return rms_db(mono)
    frames = mono[: n_frames * frame].reshape(n_frames, frame)
    frame_rms = np.sqrt(np.mean(frames * frames, axis=1))
    active = frame_rms > floor
    if not np.any(active):
        return rms_db(mono)
    return lin_to_db(math.sqrt(float(np.mean(frame_rms[active] ** 2))))


def trim_silence(
    samples: np.ndarray,
    sr: int = TARGET_SR,
    threshold_db: float = SILENCE_THRESHOLD_DB,
    pad_ms: float = 12.0,
) -> np.ndarray:
    """Cut leading/trailing near-silence, keep a short pad."""
    x = np.asarray(samples)
    if x.shape[0] == 0:
        return x
    mono_abs = np.max(np.abs(x), axis=1) if x.ndim == 2 else np.abs(x)
    threshold = db_to_lin(threshold_db)
    loud = np.flatnonzero(mono_abs > threshold)
    if loud.size == 0:
        return x
    pad = int(sr * pad_ms / 1000.0)
    start = max(0, int(loud[0]) - pad)
    end = min(int(x.shape[0]), int(loud[-1]) + 1 + pad)
    return x[start:end]


def fade_edges(samples: np.ndarray, sr: int = TARGET_SR, ms: float = 6.0) -> np.ndarray:
    """Apply short fade-in/fade-out to avoid clicks."""
    x = np.array(samples, dtype=np.float32, copy=True)
    n = x.shape[0]
    if n == 0:
        return x
    f = min(int(sr * ms / 1000.0), n // 2)
    if f <= 0:
        return x
    ramp = np.linspace(0.0, 1.0, f, dtype=np.float32)
    if x.ndim == 2:
        x[:f] *= ramp[:, None]
        x[-f:] *= ramp[::-1][:, None]
    else:
        x[:f] *= ramp
        x[-f:] *= ramp[::-1]
    return x


def soft_ceiling(samples: np.ndarray, ceiling_db: float = PEAK_CEILING_DB, knee_ratio: float = 0.7) -> np.ndarray:
    """Soft-knee limiter: tames rare peaks instead of lowering the whole sound.

    Sounds with a high crest factor (hiss, clicks, impacts) would otherwise end
    up far quieter than the rest of the pack after peak-safe normalisation.
    """
    x = np.asarray(samples, dtype=np.float32)
    ceiling = db_to_lin(ceiling_db)
    knee = ceiling * float(knee_ratio)
    span = ceiling - knee
    mag = np.abs(x)
    over = mag > knee
    if not np.any(over):
        return x
    y = x.copy()
    y[over] = np.sign(x[over]) * (knee + span * np.tanh((mag[over] - knee) / span))
    return y.astype(np.float32, copy=False)


PLAYBACK_TARGET_RMS_DB = TARGET_RMS_DB
PLAYBACK_PEAK_CEILING_DB = PEAK_CEILING_DB


def playback_gain(
    samples: np.ndarray,
    sr: int = TARGET_SR,
    target_rms_db: float = PLAYBACK_TARGET_RMS_DB,
    ceiling_db: float = PLAYBACK_PEAK_CEILING_DB,
) -> float:
    """Return one constant linear gain for transparent playback volume matching.

    The gain targets ``target_rms_db`` active RMS but is capped at the linear
    level that keeps the decoded peak at ``ceiling_db``. It never waveshapes,
    limits, trims, fades, resamples or re-encodes; the whole waveform is scaled
    by the same factor (or left alone for silence).
    """
    x = np.asarray(samples, dtype=np.float64)
    if x.size == 0:
        return 1.0
    active = gated_rms_db(x, sr)
    if active <= -100.0:
        return 1.0
    gain = db_to_lin(target_rms_db - active)
    peak = float(np.max(np.abs(x)))
    if peak > 0.0:
        cap = db_to_lin(ceiling_db) / peak
        # Keep a tiny safety margin when the gain is peak-capped so float32
        # rounding cannot push a sample 1 ULP above the ceiling.
        if gain > cap * (1.0 - 1e-5):
            gain = cap * (1.0 - 1e-6)
    return float(gain)


def normalize_for_playback(
    samples: np.ndarray,
    sr: int = TARGET_SR,
    target_rms_db: float = PLAYBACK_TARGET_RMS_DB,
    ceiling_db: float = PLAYBACK_PEAK_CEILING_DB,
) -> np.ndarray:
    """Apply only the single linear volume gain from :func:`playback_gain`."""
    x = np.asarray(samples, dtype=np.float32)
    if x.size == 0:
        return x
    gain = playback_gain(x, sr, target_rms_db=target_rms_db, ceiling_db=ceiling_db)
    return (x * gain).astype(np.float32, copy=False)


def normalize_loudness(
    samples: np.ndarray,
    sr: int = TARGET_SR,
    target_rms_db: float = TARGET_RMS_DB,
    ceiling_db: float = PEAK_CEILING_DB,
) -> np.ndarray:
    """Scale to the target active RMS and keep peaks below the ceiling.

    A soft-knee limiter handles short transients so quiet-sounding sources
    still reach a clear, consistent loudness.
    """
    x = np.asarray(samples, dtype=np.float32)
    active = gated_rms_db(x, sr)
    if active <= -100.0:
        return x
    gain = db_to_lin(target_rms_db - active)
    y = x * gain
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    ceiling = db_to_lin(ceiling_db)
    if peak > ceiling and peak > 0:
        y = soft_ceiling(y, ceiling_db)
    return y.astype(np.float32, copy=False)


def normalize_array(samples: np.ndarray, sr_in: int) -> NormalizedAudio:
    """Full pipeline: stereo, resample to 48 kHz, trim, fade, loudness-match."""
    if samples is None or np.asarray(samples).size == 0:
        raise AudioFormatError(tr("The audio file is empty."))
    x = to_stereo(samples)
    x = resample_to(x, sr_in, TARGET_SR)
    # Remove DC offset before anything else.
    x = x - np.mean(x, axis=0, keepdims=True)
    x = trim_silence(x, TARGET_SR)
    max_len = int(MAX_DURATION_S * TARGET_SR)
    if x.shape[0] > max_len:
        x = x[:max_len]
    x = normalize_loudness(x, TARGET_SR)
    x = fade_edges(x, TARGET_SR)
    x = np.clip(x, -1.0, 1.0).astype(np.float32)
    if x.shape[0] < int(0.03 * TARGET_SR):
        raise AudioFormatError(tr("The audio file is too short to use as a sound."))
    return NormalizedAudio(
        samples=x,
        sample_rate=TARGET_SR,
        rms_db=gated_rms_db(x, TARGET_SR),
        peak_db=peak_db(x),
        duration_s=x.shape[0] / float(TARGET_SR),
        source_sample_rate=int(sr_in),
    )


def decode_file(path: Path) -> tuple[np.ndarray, int]:
    """Decode a pack WAV file to a float32 array (n, channels)."""
    path = Path(path)
    if not path.is_file():
        raise AudioFormatError(tr("Audio file not found: {path}", path=path))
    try:
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    except Exception as exc:  # soundfile raises various errors
        raise AudioFormatError(
            tr("Could not decode audio file {name}: {error}", name=path.name, error=exc)
        ) from exc
    if data.size == 0:
        raise AudioFormatError(
            tr("Audio file {name} contains no samples.", name=path.name)
        )
    return data, int(sr)


def write_wav_48k_stereo16(path: Path, samples: np.ndarray) -> None:
    """Write float samples as 16-bit stereo WAV at 48 kHz (atomically)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    x = np.clip(to_stereo(samples), -1.0, 1.0)
    fd, tmp = tempfile.mkstemp(prefix=".havoc_audio_", suffix=".wav", dir=str(path.parent))
    os.close(fd)
    try:
        sf.write(tmp, x, TARGET_SR, subtype="PCM_16", format="WAV")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass

