#!/usr/bin/env python3
"""Build the default Havoc sound library (owner-supplied original MP3s).

Usage (from the repository root):
    python scripts/generate_default_sounds.py               # build missing packs
    python scripts/generate_default_sounds.py --force       # rebuild every pack
    python scripts/generate_default_sounds.py --only-pack arcade-classics
    python scripts/generate_default_sounds.py --out data/packs

All 32 default sounds are owner-supplied MP3s provided for Havoc with the app
owner's permission. The originals are kept in ``data/owner_sounds/<id>.mp3``.
They are copied byte-for-byte into the pack folders: no synthesis, resampling,
trimming, fading, normalisation, limiting or re-encoding is applied at build
time. The original files are decoded only to measure duration/RMS/peak metadata
for ``pack.json``. Playback resamples to 48 kHz only when needed and applies one
transparent linear volume gain.

No third-party samples, recordings, loops or websites are used. The old
NumPy/SciPy synthesis recipes stay in this file for history under the MIT
license but are no longer used for the default packs; no default WAV sounds
remain. Each pack gets eight unique hotkeys from its own slice of the 140-key
pool.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from havoc.hotkeys import allocate_hotkey, canonical_hotkey  # noqa: E402
from havoc.models import Sound, SoundPack, utc_now_iso  # noqa: E402
from havoc.normalization import (  # noqa: E402
    NormalizedAudio,
    decode_file,
    gated_rms_db,
    normalize_array,
    peak_db,
    to_stereo,
    write_wav_48k_stereo16,
)

SR = 48000
PANIC_DEFAULT = "Ctrl+Alt+M"
SOURCE_URL = "https://github.com/Sylq1/havoc"

# Sounds supplied by the app owner (Dirk), mapped to their default id.
OWNER_SOUNDS_DIR = ROOT / "data" / "owner_sounds"
OWNER_SOUND_IDS = frozenset({
    "deep-boom", "coin-pickup", "jump-blip", "laser-zap", "power-up", "game-over",
    "extra-life", "sword-slash", "shield-block", "magic-charge", "explosion",
    "victory-fanfare", "war-horn", "boing", "slide-up", "slide-down", "bonk",
    "cymbal-crash", "pop", "cartoon-scream", "honk-horn", "wah-wah", "drum-fill",
    "sub-drop", "vinyl-scratch", "mystery-sting", "sad-brass", "brainrot-alarm",
    "air-horn", "alarm-siren", "fight-bell", "rimshot",
})
LEGACY_SYNTH_IDS = frozenset()

# Harmonic recipes (ratio, amplitude) give band-limited synth timbres.
SAW = [(k, 1.0 / k) for k in range(1, 9)]
SQUARE = [(k, 1.0 / k) for k in range(1, 10, 2)]
TRIANGLE = [(k, ((-1) ** ((k - 1) // 2)) / (k * k)) for k in range(1, 10, 2)]
BRASS = [(1, 1.0), (2, 0.62), (3, 0.44), (4, 0.3), (5, 0.2), (6, 0.14), (7, 0.1)]
HOLLOW = [(1, 1.0), (3, 0.28), (5, 0.12)]
ORGAN = [(1, 1.0), (2, 0.45), (3, 0.22), (4, 0.12)]


# --------------------------------------------------------------------- helpers
def _add(out: np.ndarray, sig: np.ndarray, start: float = 0.0, gain: float = 1.0, pan: float = 0.0) -> None:
    """Mix *sig* (mono or stereo) into *out* starting at *start* seconds."""
    start_i = int(round(start * SR))
    if start_i >= out.shape[0]:
        return
    sig = np.asarray(sig, dtype=np.float32)
    if sig.ndim == 1:
        left = np.sqrt(0.5 * (1.0 - pan)) if pan else np.sqrt(0.5)
        right = np.sqrt(0.5 * (1.0 + pan)) if pan else np.sqrt(0.5)
        stereo = np.stack([sig * left, sig * right], axis=1)
    else:
        stereo = sig
    end_i = min(out.shape[0], start_i + stereo.shape[0])
    out[start_i:end_i] += stereo[: end_i - start_i] * gain


def _freq_curve(dur: float, f0: float, f1: float | None = None) -> np.ndarray:
    n = max(1, int(round(dur * SR)))
    if f1 is None or f1 == f0:
        return np.full(n, float(f0))
    return f0 * (f1 / f0) ** np.linspace(0.0, 1.0, n)


def _phase(freq: np.ndarray) -> np.ndarray:
    return 2.0 * np.pi * np.cumsum(freq) / SR


def _harm(phase: np.ndarray, recipe: list[tuple[int, float]]) -> np.ndarray:
    out = np.zeros_like(phase, dtype=np.float64)
    for ratio, amp in recipe:
        out += amp * np.sin(ratio * phase)
    return out


def _env(n: int, attack: float = 0.005, decay: float | None = None, release: float = 0.02) -> np.ndarray:
    env = np.ones(n, dtype=np.float64)
    a = min(n, max(1, int(round(attack * SR))))
    env[:a] = np.linspace(0.0, 1.0, a)
    r = min(n, max(1, int(round(release * SR))))
    env[-r:] *= np.linspace(1.0, 0.0, r)
    if decay is not None:
        env *= np.exp(-np.arange(n, dtype=np.float64) / (decay * SR))
    return env


def _sine(dur: float, f0: float, f1: float | None = None, *, attack: float = 0.005, decay: float | None = None,
          release: float = 0.03, vibrato_hz: float = 0.0, vibrato_cents: float = 0.0) -> np.ndarray:
    freq = _freq_curve(dur, f0, f1)
    if vibrato_hz and vibrato_cents:
        t = np.arange(freq.size) / SR
        freq = freq * (2.0 ** ((vibrato_cents / 1200.0) * np.sin(2.0 * np.pi * vibrato_hz * t)))
    sig = np.sin(_phase(freq))
    return (sig * _env(freq.size, attack, decay, release)).astype(np.float32)


def _tone(dur: float, f0: float, f1: float | None = None, *, recipe: list[tuple[int, float]] | None = None,
          attack: float = 0.005, decay: float | None = None, release: float = 0.03,
          vibrato_hz: float = 0.0, vibrato_cents: float = 0.0) -> np.ndarray:
    freq = _freq_curve(dur, f0, f1)
    if vibrato_hz and vibrato_cents:
        t = np.arange(freq.size) / SR
        freq = freq * (2.0 ** ((vibrato_cents / 1200.0) * np.sin(2.0 * np.pi * vibrato_hz * t)))
    sig = _harm(_phase(freq), recipe or SAW)
    sig = sig / max(1e-9, float(np.max(np.abs(sig))))
    return (sig * _env(freq.size, attack, decay, release)).astype(np.float32)


def _filtered_noise(dur: float, cutoff: float, *, highpass: bool = False, order: int = 2, seed: int = 1) -> np.ndarray:
    n = max(1, int(round(dur * SR)))
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(n)
    nyq = SR / 2.0
    wn = min(0.99, max(0.001, float(cutoff) / nyq))
    sos = butter(order, wn, btype="highpass" if highpass else "lowpass", output="sos")
    y = sosfilt(sos, noise)
    peak = float(np.max(np.abs(y))) or 1.0
    return (y / peak).astype(np.float32)


def _click(dur: float = 0.035, cutoff: float = 1800.0, seed: int = 9) -> np.ndarray:
    return _filtered_noise(dur, cutoff, highpass=True, seed=seed) * _env(round(round(dur * SR)), 0.001, 0.01, 0.008).astype(np.float32)


def _bell(f0: float, dur: float, *, decay: float, amp: float = 1.0) -> np.ndarray:
    n = int(round(dur * SR))
    t = np.arange(n) / SR
    partials = [(1.0, 1.0), (2.76, 0.55), (5.40, 0.32), (8.93, 0.2), (13.34, 0.12)]
    y = np.zeros(n)
    for ratio, a in partials:
        if f0 * ratio < SR * 0.45:
            y += a * np.sin(2.0 * np.pi * f0 * ratio * t) * np.exp(-t / (decay / (0.6 + 0.4 * ratio)))
    y = y / max(1e-9, float(np.max(np.abs(y))))
    return (y * amp * _env(n, 0.002, None, 0.05)).astype(np.float32)


# ------------------------------------------------------------- sound recipes
def s_deep_boom() -> np.ndarray:
    out = np.zeros((int(1.25 * SR), 2), dtype=np.float32)
    _add(out, _sine(1.1, 95, 36, attack=0.004, decay=0.36, release=0.12), 0.0, 1.0)
    _add(out, _filtered_noise(0.55, 180, seed=11) * _env(round(0.55 * SR), 0.002, 0.17, 0.05), 0.0, 0.42, -0.15)
    _add(out, _filtered_noise(0.55, 210, seed=12) * _env(round(0.55 * SR), 0.002, 0.17, 0.05), 0.0, 0.42, 0.15)
    _add(out, _click(0.04, 2200, seed=13), 0.0, 0.35)
    return out


def s_coin_pickup() -> np.ndarray:
    out = np.zeros((int(0.42 * SR), 2), dtype=np.float32)
    _add(out, _tone(0.085, 987.77, recipe=SQUARE, attack=0.002, decay=0.12, release=0.02), 0.0, 0.7)
    _add(out, _tone(0.26, 1318.51, recipe=SQUARE, attack=0.002, decay=0.09, release=0.04), 0.085, 0.8)
    _add(out, _sine(0.22, 2637.0, decay=0.07, release=0.04), 0.085, 0.22)
    return out


def s_jump_blip() -> np.ndarray:
    out = np.zeros((int(0.30 * SR), 2), dtype=np.float32)
    _add(out, _tone(0.22, 260, 760, recipe=SQUARE, attack=0.003, decay=0.11, release=0.03), 0.0, 0.8)
    return out


def s_laser_zap() -> np.ndarray:
    out = np.zeros((int(0.42 * SR), 2), dtype=np.float32)
    _add(out, _tone(0.36, 2200, 190, recipe=SAW, attack=0.002, decay=0.14, release=0.04), 0.0, 0.85)
    _add(out, _sine(0.36, 3300, 280, decay=0.08, release=0.04), 0.0, 0.25)
    return out


def s_power_up() -> np.ndarray:
    out = np.zeros((int(0.62 * SR), 2), dtype=np.float32)
    notes = [523.25, 659.25, 783.99, 1046.50, 1318.51]
    for i, freq in enumerate(notes):
        _add(out, _tone(0.09, freq, recipe=TRIANGLE, attack=0.002, decay=0.1, release=0.02), i * 0.075, 0.65, pan=-0.3 + 0.15 * i)
    _add(out, _sine(0.3, 1318.51, decay=0.12, release=0.06, vibrato_hz=14, vibrato_cents=35), 0.375, 0.45)
    _add(out, _sine(0.3, 1975.53, decay=0.1, release=0.06, vibrato_hz=14, vibrato_cents=35), 0.375, 0.25)
    return out


def s_game_over() -> np.ndarray:
    out = np.zeros((int(1.35 * SR), 2), dtype=np.float32)
    notes = [(392.00, 0.2), (329.63, 0.2), (261.63, 0.22), (196.00, 0.5)]
    t0 = 0.0
    for freq, dur in notes:
        _add(out, _tone(dur, freq, recipe=TRIANGLE, attack=0.004, decay=0.22, release=0.05, vibrato_hz=5.5, vibrato_cents=18), t0, 0.75)
        _add(out, _tone(dur, freq * 0.5, recipe=SQUARE, attack=0.004, decay=0.2, release=0.05), t0, 0.16)
        t0 += dur - 0.02
    return out


def s_extra_life() -> np.ndarray:
    out = np.zeros((int(0.72 * SR), 2), dtype=np.float32)
    notes = [659.25, 783.99, 987.77, 1318.51]
    for i, freq in enumerate(notes):
        _add(out, _tone(0.1, freq, recipe=ORGAN, attack=0.002, decay=0.12, release=0.02), i * 0.085, 0.62, pan=-0.25 + 0.17 * i)
    _add(out, _tone(0.3, 1318.51, recipe=ORGAN, attack=0.003, decay=0.13, release=0.06, vibrato_hz=12, vibrato_cents=25), 0.34, 0.55)
    return out


def s_air_horn() -> np.ndarray:
    out = np.zeros((int(1.25 * SR), 2), dtype=np.float32)
    for start, dur, gain in ((0.0, 0.17, 0.7), (0.22, 0.17, 0.7), (0.44, 0.62, 0.95)):
        for freq, pan, g in ((311.13, -0.25, 0.5), (369.99, 0.0, 0.5), (466.16, 0.25, 0.5)):
            sig = _tone(dur, freq * 0.995, freq * 1.01, recipe=BRASS, attack=0.008, decay=0.5, release=0.05,
                        vibrato_hz=6.5, vibrato_cents=12)
            _add(out, sig, start, gain * g, pan)
        _add(out, _filtered_noise(dur, 2600, highpass=True, seed=21) * _env(round(dur * SR), 0.01, 0.4, 0.05), start, gain * 0.08)
    return out


def s_alarm_siren() -> np.ndarray:
    out = np.zeros((int(1.6 * SR), 2), dtype=np.float32)
    for i in range(4):
        f0, f1 = (720.0, 980.0) if i % 2 == 0 else (980.0, 720.0)
        _add(out, _tone(0.34, f0, f1, recipe=SAW, attack=0.02, decay=0.6, release=0.04, vibrato_hz=7, vibrato_cents=20), i * 0.36, 0.55, pan=-0.34 + 0.22 * i)
    return out


def s_fight_bell() -> np.ndarray:
    out = np.zeros((int(1.55 * SR), 2), dtype=np.float32)
    _add(out, _bell(659.25, 1.5, decay=0.8), 0.0, 0.85, -0.1)
    _add(out, _bell(1318.51, 1.2, decay=0.45), 0.0, 0.22, 0.15)
    return out


def s_sword_slash() -> np.ndarray:
    out = np.zeros((int(0.42 * SR), 2), dtype=np.float32)
    swipe = _filtered_noise(0.3, 3200, highpass=True, seed=31)
    sweep_env = np.sin(np.linspace(0.0, np.pi, swipe.size)) ** 2
    _add(out, swipe * sweep_env.astype(np.float32), 0.0, 0.75, -0.2)
    _add(out, _filtered_noise(0.3, 2400, highpass=True, seed=32) * sweep_env.astype(np.float32), 0.03, 0.6, 0.2)
    _add(out, _sine(0.32, 3900, 2900, attack=0.002, decay=0.1, release=0.05), 0.03, 0.2)
    return out


def s_shield_block() -> np.ndarray:
    out = np.zeros((int(0.38 * SR), 2), dtype=np.float32)
    _add(out, _sine(0.2, 190, 92, attack=0.002, decay=0.07, release=0.03), 0.0, 0.8)
    for freq, amp, pan in ((1180, 0.35, -0.2), (1760, 0.26, 0.2), (2730, 0.16, 0.0)):
        _add(out, _sine(0.28, freq, freq * 0.985, attack=0.001, decay=0.065, release=0.04), 0.008, amp, pan)
    _add(out, _click(0.03, 3000, seed=33), 0.0, 0.3)
    return out


def s_magic_charge() -> np.ndarray:
    out = np.zeros((int(1.15 * SR), 2), dtype=np.float32)
    n = int(1.0 * SR)
    t = np.arange(n) / SR
    freq = 210.0 * (6.4 ** (t / 1.0))
    phase = _phase(freq)
    trem = 0.72 + 0.28 * np.sin(2.0 * np.pi * (8.0 + 10.0 * t) * t)
    env = np.linspace(0.15, 1.0, n) * _env(n, 0.03, None, 0.12)
    sig = (np.sin(phase) + 0.35 * np.sin(2.01 * phase) + 0.2 * np.sin(3.0 * phase)) * trem * env
    _add(out, sig.astype(np.float32), 0.0, 0.55, -0.15)
    _add(out, _sine(1.0, 420, 2680, attack=0.05, release=0.12, vibrato_hz=11, vibrato_cents=25), 0.0, 0.28, 0.2)
    _add(out, _sine(0.25, 1980, 2960, attack=0.004, decay=0.1, release=0.08), 0.95, 0.35)
    return out


def s_explosion() -> np.ndarray:
    out = np.zeros((int(1.25 * SR), 2), dtype=np.float32)
    _add(out, _sine(0.9, 72, 34, attack=0.003, decay=0.3, release=0.15), 0.0, 0.95)
    for seed, pan in ((41, -0.25), (42, 0.25)):
        noise = _filtered_noise(1.0, 620, seed=seed) * _env(round(1.0 * SR), 0.004, 0.24, 0.2)
        _add(out, noise, 0.0, 0.85, pan)
    _add(out, _filtered_noise(0.2, 2500, highpass=True, seed=43) * _env(round(0.2 * SR), 0.002, 0.05, 0.04), 0.0, 0.35)
    return out


def s_victory_fanfare() -> np.ndarray:
    out = np.zeros((int(1.35 * SR), 2), dtype=np.float32)
    for i, freq in enumerate((523.25, 659.25, 783.99)):
        _add(out, _tone(0.16, freq, recipe=BRASS, attack=0.006, decay=0.5, release=0.03), i * 0.14, 0.55, pan=-0.2 + 0.2 * i)
    for freq, pan in ((1046.50, -0.25), (1318.51, 0.0), (1567.98, 0.25)):
        _add(out, _tone(0.72, freq, recipe=BRASS, attack=0.008, decay=0.55, release=0.08, vibrato_hz=6, vibrato_cents=18), 0.42, 0.47, pan)
    _add(out, _sine(0.55, 2093.0, attack=0.004, decay=0.25, release=0.08), 0.42, 0.14)
    return out


def s_war_horn() -> np.ndarray:
    out = np.zeros((int(1.85 * SR), 2), dtype=np.float32)
    n = int(1.7 * SR)
    swell = np.sin(np.linspace(0.0, np.pi, n)) ** 0.7
    for freq, pan, recipe in ((98.0, -0.32, BRASS), (146.83, 0.32, SAW), (196.0, 0.0, HOLLOW)):
        t = np.arange(n) / SR
        vib = 2.0 ** ((10.0 / 1200.0) * np.sin(2.0 * np.pi * 4.2 * t))
        phase = 2.0 * np.pi * np.cumsum(freq * vib) / SR
        sig = _harm(phase, recipe)
        sig = sig / max(1e-9, float(np.max(np.abs(sig)))) * swell
        _add(out, sig.astype(np.float32), 0.05, 0.55, pan)
    _add(out, _filtered_noise(1.7, 320, seed=51) * swell.astype(np.float32), 0.05, 0.09)
    return out


def s_boing() -> np.ndarray:
    out = np.zeros((int(1.0 * SR), 2), dtype=np.float32)
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    freq = 420.0 * np.exp(-t * 1.3) + 150.0 + 38.0 * np.sin(2.0 * np.pi * 11.0 * t) * np.exp(-t * 1.6)
    phase = _phase(freq)
    spring = (np.sin(phase) + 0.3 * np.sin(2.0 * phase) + 0.12 * np.sin(3.0 * phase))
    spring *= (0.6 + 0.4 * np.sin(2.0 * np.pi * 13.0 * t)) * _env(n, 0.004, 0.42, 0.1)
    _add(out, spring.astype(np.float32), 0.0, 0.85)
    return out


def s_slide_up() -> np.ndarray:
    out = np.zeros((int(0.68 * SR), 2), dtype=np.float32)
    _add(out, _sine(0.58, 430, 1850, attack=0.015, release=0.06, vibrato_hz=6.5, vibrato_cents=28), 0.0, 0.8, -0.1)
    _add(out, _filtered_noise(0.58, 3200, highpass=True, seed=61) * _env(round(0.58 * SR), 0.05, 0.5, 0.08), 0.0, 0.035)
    return out


def s_slide_down() -> np.ndarray:
    out = np.zeros((int(0.78 * SR), 2), dtype=np.float32)
    _add(out, _sine(0.66, 1800, 330, attack=0.012, release=0.08, vibrato_hz=6.5, vibrato_cents=28), 0.0, 0.8, 0.1)
    _add(out, _filtered_noise(0.66, 3200, highpass=True, seed=62) * _env(round(0.66 * SR), 0.05, 0.5, 0.08), 0.0, 0.035)
    return out


def s_bonk() -> np.ndarray:
    out = np.zeros((int(0.32 * SR), 2), dtype=np.float32)
    _add(out, _sine(0.22, 230, 88, attack=0.001, decay=0.055, release=0.04, vibrato_hz=45, vibrato_cents=160), 0.0, 0.9)
    _add(out, _click(0.025, 1500, seed=71), 0.0, 0.55)
    _add(out, _sine(0.075, 780, 520, attack=0.001, decay=0.018, release=0.02), 0.0, 0.3)
    return out


def s_cymbal_crash() -> np.ndarray:
    out = np.zeros((int(1.45 * SR), 2), dtype=np.float32)
    for seed, pan in ((81, -0.3), (82, 0.3)):
        noise = _filtered_noise(1.35, 4200, highpass=True, seed=seed) * _env(round(1.35 * SR), 0.002, 0.34, 0.15)
        _add(out, noise, 0.0, 0.7, pan)
    for freq, amp, pan in ((3150, 0.14, -0.25), (4620, 0.1, 0.25), (5890, 0.08, 0.0)):
        _add(out, _sine(1.1, freq, attack=0.002, decay=0.24, release=0.1), 0.0, amp, pan)
    return out


def s_rimshot() -> np.ndarray:
    out = np.zeros((int(0.95 * SR), 2), dtype=np.float32)
    for start, freq in ((0.0, 230.0), (0.13, 185.0)):
        _add(out, _sine(0.13, freq, freq * 0.65, attack=0.001, decay=0.04, release=0.02), start, 0.6)
        _add(out, _filtered_noise(0.12, 2400, highpass=True, seed=91) * _env(round(0.12 * SR), 0.001, 0.03, 0.02), start, 0.45)
    crash = _filtered_noise(0.6, 3800, highpass=True, seed=93) * _env(round(0.6 * SR), 0.001, 0.16, 0.08)
    _add(out, crash, 0.27, 0.55, 0.15)
    _add(out, _sine(0.5, 5200, attack=0.001, decay=0.12, release=0.08), 0.27, 0.12)
    return out


def s_pop() -> np.ndarray:
    out = np.zeros((int(0.22 * SR), 2), dtype=np.float32)
    _add(out, _sine(0.11, 760, 210, attack=0.0008, decay=0.022, release=0.02), 0.0, 0.9)
    _add(out, _click(0.02, 2600, seed=101), 0.0, 0.5)
    _add(out, _filtered_noise(0.08, 1900, seed=102) * _env(round(0.08 * SR), 0.001, 0.018, 0.015), 0.005, 0.3)
    return out


def s_cartoon_scream() -> np.ndarray:
    out = np.zeros((int(1.45 * SR), 2), dtype=np.float32)
    n = int(1.3 * SR)
    t = np.arange(n) / SR
    freq = 330.0 + 520.0 * np.sin(np.linspace(0.0, np.pi, n)) ** 1.4
    freq = freq * (2.0 ** ((55.0 / 1200.0) * np.sin(2.0 * np.pi * 9.0 * t) * (0.4 + t)))
    phase = _phase(freq)
    wobble = 0.75 + 0.25 * np.sin(2.0 * np.pi * 9.0 * t + 0.7)
    sig = _harm(phase, SAW) + 0.25 * _harm(phase * 1.5, HOLLOW)
    sig = sig / max(1e-9, float(np.max(np.abs(sig)))) * wobble * _env(n, 0.03, None, 0.16)
    _add(out, sig.astype(np.float32), 0.03, 0.8, -0.1)
    _add(out, _filtered_noise(1.3, 2800, highpass=True, seed=111) * _env(n, 0.05, None, 0.2) * 0.25, 0.03, 0.18, 0.1)
    return out


def s_honk_horn() -> np.ndarray:
    out = np.zeros((int(0.72 * SR), 2), dtype=np.float32)
    for start, dur in ((0.0, 0.2), (0.27, 0.34)):
        for freq, pan in ((277.18, -0.2), (415.30, 0.2)):
            _add(out, _tone(dur, freq, recipe=ORGAN, attack=0.008, decay=0.4, release=0.04), start, 0.62, pan)
    return out


def s_wah_wah() -> np.ndarray:
    out = np.zeros((int(1.45 * SR), 2), dtype=np.float32)
    for i, freq in enumerate((392.0, 369.99, 349.23, 311.13)):
        dur = 0.5 if i == 3 else 0.25
        sig = _tone(dur, freq, recipe=BRASS, attack=0.015, decay=0.45, release=0.07, vibrato_hz=6.0, vibrato_cents=30)
        _add(out, sig, i * 0.27, 0.7, -0.1 + 0.07 * i)
        _add(out, _tone(dur, freq * 0.5, recipe=HOLLOW, attack=0.02, decay=0.4, release=0.07), i * 0.27, 0.22)
    return out


def s_drum_fill() -> np.ndarray:
    out = np.zeros((int(1.15 * SR), 2), dtype=np.float32)
    for i in range(9):
        start = i * 0.055
        amp = 0.35 + 0.06 * i
        _add(out, _filtered_noise(0.08, 2200, highpass=True, seed=120 + i) * _env(round(0.08 * SR), 0.001, 0.02, 0.015), start, amp, -0.2 + 0.05 * i)
        _add(out, _sine(0.07, 210, 130, attack=0.001, decay=0.02, release=0.015), start, amp * 0.65)
    _add(out, _filtered_noise(0.5, 4000, highpass=True, seed=131) * _env(round(0.5 * SR), 0.002, 0.13, 0.08), 0.5, 0.65, 0.2)
    _add(out, _sine(0.45, 180, 90, attack=0.002, decay=0.1, release=0.05), 0.5, 0.6)
    return out


def s_sub_drop() -> np.ndarray:
    out = np.zeros((int(1.3 * SR), 2), dtype=np.float32)
    dur = 1.15
    freq = _freq_curve(dur, 150, 31)
    phase = _phase(freq)
    sig = np.sin(phase) + 0.35 * np.sin(2.0 * phase) + 0.18 * np.sin(3.0 * phase)
    sig = np.tanh(sig * 1.4) * _env(freq.size, 0.004, 0.55, 0.2)
    _add(out, sig.astype(np.float32), 0.0, 0.9)
    _add(out, _filtered_noise(0.4, 400, seed=141) * _env(round(0.4 * SR), 0.002, 0.12, 0.06), 0.0, 0.25)
    return out


def s_vinyl_scratch() -> np.ndarray:
    out = np.zeros((int(0.5 * SR), 2), dtype=np.float32)
    n = int(0.4 * SR)
    t = np.arange(n) / SR
    freq = 900.0 + 2400.0 * np.sin(2.0 * np.pi * 5.5 * t + 0.4) * np.exp(-t * 2.2)
    phase = _phase(freq)
    scratch = np.sin(phase + 2.2 * np.sin(2.0 * np.pi * 31.0 * t))
    scratch = scratch * (0.55 + 0.45 * np.sin(2.0 * np.pi * 17.0 * t)) * _env(n, 0.004, 0.2, 0.05)
    _add(out, scratch.astype(np.float32), 0.0, 0.5, -0.15)
    _add(out, _filtered_noise(0.4, 2600, highpass=True, seed=151) * _env(n, 0.004, 0.15, 0.05), 0.0, 0.4, 0.15)
    return out


def s_mystery_sting() -> np.ndarray:
    out = np.zeros((int(1.45 * SR), 2), dtype=np.float32)
    for i, freq in enumerate((220.0, 207.65, 185.0)):
        dur = 0.75 if i == 2 else 0.28
        sig = _tone(dur, freq, freq * 0.995, recipe=BRASS, attack=0.01, decay=0.5, release=0.12, vibrato_hz=5, vibrato_cents=18)
        _add(out, sig, i * 0.3, 0.7, -0.2 + 0.2 * i)
        _add(out, _tone(dur, freq * 1.5, recipe=HOLLOW, attack=0.012, decay=0.4, release=0.12), i * 0.3, 0.25, 0.2 - 0.1 * i)
    return out


def s_sad_brass() -> np.ndarray:
    out = np.zeros((int(1.55 * SR), 2), dtype=np.float32)
    for i, freq in enumerate((349.23, 329.63, 311.13, 277.18)):
        dur = 0.62 if i == 3 else 0.3
        sig = _tone(dur, freq, freq * (0.94 if i == 3 else 0.985), recipe=BRASS, attack=0.02, decay=0.55, release=0.1,
                    vibrato_hz=5.5, vibrato_cents=35)
        _add(out, sig, i * 0.33, 0.72, -0.12 + 0.08 * i)
        _add(out, _tone(dur, freq * 0.5, recipe=HOLLOW, attack=0.02, decay=0.5, release=0.1), i * 0.33, 0.18)
    return out


def s_brainrot_alarm() -> np.ndarray:
    out = np.zeros((int(1.35 * SR), 2), dtype=np.float32)
    n = int(1.2 * SR)
    t = np.arange(n) / SR
    freq = 240.0 + 360.0 * (t / 1.2) + 90.0 * np.sin(2.0 * np.pi * 13.0 * t)
    phase = _phase(freq)
    gate = (np.sin(2.0 * np.pi * 6.5 * t) > -0.15).astype(np.float64)
    gate = np.convolve(gate, np.ones(180) / 180.0, mode="same")
    sig = _harm(phase, SQUARE) + 0.45 * _harm(phase * 1.498, SAW)
    sig = sig / max(1e-9, float(np.max(np.abs(sig)))) * gate * _env(n, 0.01, None, 0.08)
    _add(out, sig.astype(np.float32), 0.03, 0.8, -0.12)
    _add(out, np.roll(sig, 140).astype(np.float32), 0.03, 0.45, 0.25)
    return out


# -------------------------------------------------------- owner sound import

def process_owner_sound(src: Path, dest: Path) -> NormalizedAudio:
    """Copy an owner-supplied MP3 to its pack byte-for-byte and measure metadata.

    The 32 owner files are high-quality originals. They are shipped unchanged:
    no decode/re-encode, resample, trim, fade, DC removal or limiter is applied
    at install or build time. Playback resamples only when the original rate
    differs from the 48 kHz mixer rate and applies one linear volume gain, so
    the waveform stays intact. This function decodes the original only to
    validate it and to fill duration_s / rms_db / peak_db in pack.json.
    """
    src = Path(src)
    dest = Path(dest)
    if not src.is_file():
        raise FileNotFoundError(f"Owner-supplied sound source is missing: {src}")
    data, source_sr = decode_file(src)
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".owner_", suffix=".mp3", dir=str(dest.parent))
    os.close(fd)
    try:
        shutil.copyfile(src, tmp_name)
        if hashlib.sha256(Path(tmp_name).read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Owner sound copy verification failed for {dest.name}")
        os.replace(tmp_name, dest)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    x = to_stereo(data)
    return NormalizedAudio(
        samples=x,
        sample_rate=int(source_sr),
        rms_db=gated_rms_db(x, source_sr),
        peak_db=peak_db(x),
        duration_s=x.shape[0] / float(source_sr),
        source_sample_rate=int(source_sr),
    )


# ------------------------------------------------------------------- catalogue
PACKS: list[dict] = [
    {
        "id": "arcade-classics",
        "name": "Arcade Classics",
        "description": "Retro arcade blips, booms and power-ups.",
        "color": "#ffb020",
        "hotkey_offset": 0,
        "sounds": [
            {"id": "deep-boom", "title": "Deep Boom", "triggers": ["boom", "deep boom"], "tags": ["boom", "impact"], "make": s_deep_boom, "overlap": "stack", "cooldown_s": 0.6},
            {"id": "coin-pickup", "title": "Coin Pickup", "triggers": ["coin", "coin pickup"], "tags": ["coin", "retro"], "make": s_coin_pickup, "overlap": "ignore", "cooldown_s": 0.4},
            {"id": "jump-blip", "title": "Jump Blip", "triggers": ["jump", "jump blip"], "tags": ["jump", "retro"], "make": s_jump_blip, "overlap": "ignore", "cooldown_s": 0.3},
            {"id": "laser-zap", "title": "Laser Zap", "triggers": ["laser", "laser zap"], "tags": ["laser", "retro"], "make": s_laser_zap, "overlap": "cut", "cooldown_s": 0.4},
            {"id": "power-up", "title": "Power Up", "triggers": ["power up", "powerup"], "tags": ["power", "retro"], "make": s_power_up, "overlap": "ignore", "cooldown_s": 1.0},
            {"id": "game-over", "title": "Game Over", "triggers": ["game over"], "tags": ["game over", "retro"], "make": s_game_over, "overlap": "cut", "cooldown_s": 2.0},
            {"id": "extra-life", "title": "Extra Life", "triggers": ["extra life", "one up"], "tags": ["life", "retro"], "make": s_extra_life, "overlap": "ignore", "cooldown_s": 1.5},
            {"id": "air-horn", "title": "Air Horn", "triggers": ["air horn", "horn"], "tags": ["horn", "loud"], "make": s_air_horn, "overlap": "cut", "cooldown_s": 1.5, "scream": True, "partial": True},
        ],
    },
    {
        "id": "boss-battle",
        "name": "Boss Battle",
        "description": "Alarm, blades, magic and war-horn sounds for tense fights.",
        "color": "#ff4d6d",
        "hotkey_offset": 36,
        "sounds": [
            {"id": "alarm-siren", "title": "Alarm Siren", "triggers": ["siren", "alarm"], "tags": ["alarm", "alert"], "make": s_alarm_siren, "overlap": "cut", "cooldown_s": 2.0},
            {"id": "fight-bell", "title": "Fight Bell", "triggers": ["bell", "fight bell"], "tags": ["bell", "round"], "make": s_fight_bell, "overlap": "ignore", "cooldown_s": 1.0},
            {"id": "sword-slash", "title": "Sword Slash", "triggers": ["slash", "sword slash"], "tags": ["sword", "slash"], "make": s_sword_slash, "overlap": "stack", "cooldown_s": 0.3},
            {"id": "shield-block", "title": "Shield Block", "triggers": ["block", "shield block"], "tags": ["shield", "block"], "make": s_shield_block, "overlap": "ignore", "cooldown_s": 0.4},
            {"id": "magic-charge", "title": "Magic Charge", "triggers": ["charge", "magic charge"], "tags": ["magic", "charge"], "make": s_magic_charge, "overlap": "cut", "cooldown_s": 1.5},
            {"id": "explosion", "title": "Explosion", "triggers": ["explosion", "explode"], "tags": ["explosion", "impact"], "make": s_explosion, "overlap": "stack", "cooldown_s": 0.8},
            {"id": "victory-fanfare", "title": "Victory Fanfare", "triggers": ["victory", "fanfare"], "tags": ["victory", "win"], "make": s_victory_fanfare, "overlap": "cut", "cooldown_s": 2.0},
            {"id": "war-horn", "title": "War Horn", "triggers": ["war horn", "battle horn"], "tags": ["horn", "battle"], "make": s_war_horn, "overlap": "cut", "cooldown_s": 2.5, "scream": True, "partial": True},
        ],
    },
    {
        "id": "cartoon-chaos",
        "name": "Cartoon Chaos",
        "description": "Springs, slide whistles, bonks and crashes in a classic cartoon style.",
        "color": "#22d3ee",
        "hotkey_offset": 72,
        "sounds": [
            {"id": "boing", "title": "Boing", "triggers": ["boing", "spring"], "tags": ["spring", "funny"], "make": s_boing, "overlap": "stack", "cooldown_s": 0.5},
            {"id": "slide-up", "title": "Slide Whistle Up", "triggers": ["whistle up", "slide up"], "tags": ["whistle", "up"], "make": s_slide_up, "overlap": "stack", "cooldown_s": 0.4},
            {"id": "slide-down", "title": "Slide Whistle Down", "triggers": ["whistle down", "slide down"], "tags": ["whistle", "down"], "make": s_slide_down, "overlap": "stack", "cooldown_s": 0.4},
            {"id": "bonk", "title": "Bonk", "triggers": ["bonk"], "tags": ["bonk", "hit"], "make": s_bonk, "overlap": "stack", "cooldown_s": 0.3},
            {"id": "cymbal-crash", "title": "Cymbal Crash", "triggers": ["cymbal", "crash"], "tags": ["cymbal", "crash"], "make": s_cymbal_crash, "overlap": "cut", "cooldown_s": 0.8},
            {"id": "rimshot", "title": "Rimshot", "triggers": ["rimshot", "badum tss"], "tags": ["joke", "drum"], "make": s_rimshot, "overlap": "ignore", "cooldown_s": 1.0},
            {"id": "pop", "title": "Pop", "triggers": ["pop"], "tags": ["pop", "cork"], "make": s_pop, "overlap": "stack", "cooldown_s": 0.2},
            {"id": "cartoon-scream", "title": "Cartoon Scream", "triggers": ["yell", "cartoon scream"], "tags": ["scream", "cartoon"], "make": s_cartoon_scream, "overlap": "cut", "cooldown_s": 2.0, "scream": True, "partial": True},
        ],
    },
    {
        "id": "internet-brainrot",
        "name": "Internet Brainrot",
        "description": "Honks, drops, stings and wobbles for chaotic online moments.",
        "color": "#a855f7",
        "hotkey_offset": 108,
        "sounds": [
            {"id": "honk-horn", "title": "Honk Horn", "triggers": ["honk", "honk horn"], "tags": ["honk", "horn"], "make": s_honk_horn, "overlap": "ignore", "cooldown_s": 0.8},
            {"id": "wah-wah", "title": "Wah Wah", "triggers": ["wah wah", "womp womp"], "tags": ["sad", "brass"], "make": s_wah_wah, "overlap": "cut", "cooldown_s": 1.5},
            {"id": "drum-fill", "title": "Drum Fill", "triggers": ["drum fill", "drum roll"], "tags": ["drum", "fill"], "make": s_drum_fill, "overlap": "cut", "cooldown_s": 1.0},
            {"id": "sub-drop", "title": "Sub Drop", "triggers": ["sub drop", "drop"], "tags": ["bass", "drop"], "make": s_sub_drop, "overlap": "stack", "cooldown_s": 1.0},
            {"id": "vinyl-scratch", "title": "Vinyl Scratch", "triggers": ["scratch", "record scratch"], "tags": ["scratch", "record"], "make": s_vinyl_scratch, "overlap": "cut", "cooldown_s": 0.6},
            {"id": "mystery-sting", "title": "Mystery Sting", "triggers": ["mystery", "sting"], "tags": ["dramatic", "sting"], "make": s_mystery_sting, "overlap": "cut", "cooldown_s": 1.5},
            {"id": "sad-brass", "title": "Sad Brass", "triggers": ["sad brass", "fail"], "tags": ["sad", "fail"], "make": s_sad_brass, "overlap": "cut", "cooldown_s": 1.5},
            {"id": "brainrot-alarm", "title": "Brainrot Alarm", "triggers": ["brainrot", "alarm"], "tags": ["alarm", "chaos"], "make": s_brainrot_alarm, "overlap": "cut", "cooldown_s": 2.0, "scream": True, "partial": True},
        ],
    },
]


# ------------------------------------------------------------------ generation
def build_pack(pack_def: dict, out_dir: Path, *, force: bool = False, quiet: bool = False) -> dict:
    pack_id = pack_def["id"]
    pack_dir = out_dir / pack_id
    sounds_dir = pack_dir / "sounds"
    sounds_dir.mkdir(parents=True, exist_ok=True)
    entries = pack_def["sounds"]
    pack_json = pack_dir / "pack.json"

    unexpected = set(OWNER_SOUND_IDS) & set(LEGACY_SYNTH_IDS)
    if unexpected:
        raise ValueError(f"sound ids cannot be both owner-supplied and legacy: {sorted(unexpected)}")
    catalog_ids = {e["id"] for p in PACKS for e in p["sounds"]}
    if catalog_ids != (OWNER_SOUND_IDS | LEGACY_SYNTH_IDS):
        raise ValueError("the default sound catalog does not match the owner/legacy split")

    if not force and pack_json.is_file() and all(
        (sounds_dir / f"{e['id']}{'.mp3' if e['id'] in OWNER_SOUND_IDS else '.wav'}").is_file()
        for e in entries
    ):
        if not quiet:
            print(f"[{pack_def['name']}] already present ({len(entries)} sounds)")
        return {"pack": pack_id, "sounds": len(entries)}

    used_hotkeys: set[str] = set()
    sounds: list[Sound] = []
    offset = int(pack_def.get("hotkey_offset", 0))
    exclude = [canonical_hotkey(PANIC_DEFAULT)]
    for entry in entries:
        is_owner = entry["id"] in OWNER_SOUND_IDS
        if is_owner:
            sound_path = sounds_dir / f"{entry['id']}.mp3"
            owner_src = OWNER_SOUNDS_DIR / f"{entry['id']}.mp3"
            if not owner_src.is_file():
                raise FileNotFoundError(
                    f"Owner-supplied sound source is missing: {owner_src.relative_to(ROOT)}"
                )
            normalized = process_owner_sound(owner_src, sound_path)
        else:
            raw = entry["make"]()
            normalized = normalize_array(raw, SR)
            sound_path = sounds_dir / f"{entry['id']}.wav"
            write_wav_48k_stereo16(sound_path, normalized.samples)
        hotkey = allocate_hotkey(used_hotkeys, offset=offset, exclude=exclude)
        used_hotkeys.add(hotkey)
        sound = Sound(
            id=entry["id"],
            title=entry["title"],
            file=f"sounds/{entry['id']}{'.mp3' if is_owner else '.wav'}",
            hotkey=hotkey,
            triggers=list(entry.get("triggers") or [entry["title"]]),
            tags=list(entry.get("tags") or []),
            cooldown_s=float(entry.get("cooldown_s", 1.0)),
            overlap=str(entry.get("overlap", "stack")),
            trigger_on_partial=bool(entry.get("partial", True)),
            scream=bool(entry.get("scream", False)),
            source_url=SOURCE_URL,
            duration_s=round(normalized.duration_s, 3),
            rms_db=round(normalized.rms_db, 2),
            peak_db=round(normalized.peak_db, 2),
            added_at=utc_now_iso(),
        )
        sound.normalize()
        sounds.append(sound)
        if not quiet:
            print(f"  ok {sound.title:<20} {sound.duration_s:4.2f}s  {sound.rms_db:6.1f} dB  {sound.hotkey}")

    pack = SoundPack(
        id=pack_id,
        name=pack_def["name"],
        description=pack_def.get("description", ""),
        color=pack_def.get("color", "#22d3ee"),
        sounds=sounds,
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    pack_json.write_text(json.dumps(pack.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not quiet:
        print(f"[{pack_def['name']}] generated {len(sounds)} default sounds")
    return {"pack": pack_id, "sounds": len(sounds)}


def generate_all(out_dir: Path | None = None, *, only_pack: str | None = None, force: bool = False, quiet: bool = False) -> dict:
    out_dir = Path(out_dir) if out_dir else ROOT / "data" / "packs"
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict = {"packs": [], "total_sounds": 0}
    for pack_def in PACKS:
        if only_pack and pack_def["id"] != only_pack:
            continue
        info = build_pack(pack_def, out_dir, force=force, quiet=quiet)
        summary["packs"].append(info)
        summary["total_sounds"] += info["sounds"]
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Havoc's original default sound packs.")
    parser.add_argument("--out", type=Path, default=None, help="Output packs folder (default: data/packs)")
    parser.add_argument("--only-pack", default=None, help="Only build this pack id")
    parser.add_argument("--force", action="store_true", help="Rebuild even if the pack already exists")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    summary = generate_all(args.out, only_pack=args.only_pack, force=args.force, quiet=args.quiet)
    print(f"\nTotal: {summary['total_sounds']} default sounds in {len(summary['packs'])} packs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
