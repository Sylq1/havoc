"""Persistent application settings (``settings.json`` inside the data dir)."""

from __future__ import annotations

import json
import math
import os
import shutil
import tempfile
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from .i18n import _code as _language_code

SETTINGS_FILENAME = "settings.json"


@dataclass
class Settings:
    # --- packs -----------------------------------------------------------
    active_pack: str = "arcade-classics"

    # --- audio devices / mix ---------------------------------------------
    input_device: str = ""                 # "" = default microphone
    primary_output_device: str = "CABLE Input"  # VB-Cable playback endpoint
    monitor_output_device: str = ""        # "" = default headphones/speakers
    monitor_enabled: bool = True
    monitor_volume: float = 0.8            # linear 0.0 .. 1.5
    sample_rate: int = 48000
    blocksize: int = 240                   # frames; 240 @ 48 kHz = 5 ms
    voice_gain_db: float = 0.0
    output_ceiling_db: float = -1.0

    # --- noise processing ------------------------------------------------
    highpass_enabled: bool = True
    highpass_hz: float = 80.0
    denoise_enabled: bool = True
    denoise_strength_db: float = 12.0      # maximum attenuation of the noise reducer
    noise_gate_enabled: bool = True
    gate_threshold_db: float = -45.0
    gate_attack_ms: float = 5.0
    gate_release_ms: float = 150.0
    gate_floor_db: float = -40.0

    # --- triggers ---------------------------------------------------------
    vosk_enabled: bool = True
    vosk_model_path: str = ""              # "" = <data_dir>/models/<default model>
    scream_enabled: bool = True
    scream_threshold_db: float = -6.0
    scream_hold_ms: float = 120.0
    scream_cooldown_s: float = 2.5
    loudness_match_enabled: bool = True
    loudness_offset_db: float = 6.0        # sound level relative to the voice (sensitivity)
    loudness_voice_floor_db: float = -35.0
    loudness_max_boost_db: float = 15.0
    global_cooldown_s: float = 0.35

    # --- hotkeys ------------------------------------------------------------
    panic_hotkey: str = "Ctrl+Alt+M"

    # --- interface ------------------------------------------------------------
    ui_language: str = "auto"             # "auto" = follow Windows; else a UI language code
    minimize_to_tray: bool = True
    start_minimized: bool = False
    show_notifications: bool = True

    # --- memory of hotkeys that other apps/games refused --------------------
    taken_hotkeys: dict[str, dict[str, Any]] = field(default_factory=dict)

    # ------------------------------------------------------------------ API
    def to_dict(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Settings":
        out = cls()
        if not isinstance(data, dict):
            return out
        for f in fields(cls):
            if f.name not in data:
                continue
            value = data[f.name]
            default = getattr(out, f.name)
            try:
                if isinstance(default, bool):
                    if isinstance(value, str):
                        value = value.strip().lower() in ("1", "true", "yes", "on")
                    else:
                        value = bool(value)
                elif isinstance(default, int):
                    value = int(round(float(value)))
                elif isinstance(default, float):
                    value = float(value)
                elif isinstance(default, dict):
                    value = value if isinstance(value, dict) else {}
                elif isinstance(default, str):
                    value = "" if value is None else str(value)
            except (TypeError, ValueError, OverflowError):
                continue
            setattr(out, f.name, value)
        out.clamp()
        return out

    def clamp(self) -> None:
        """Keep values in sane ranges (settings may be edited by hand)."""
        self.monitor_volume = _clamp(self.monitor_volume, 0.0, 1.5)
        self.blocksize = int(_clamp(self.blocksize, 96, 960))
        if self.sample_rate != 48000:
            self.sample_rate = 48000
        self.voice_gain_db = _clamp(self.voice_gain_db, -12.0, 12.0)
        self.output_ceiling_db = _clamp(self.output_ceiling_db, -6.0, 0.0)
        self.highpass_hz = _clamp(self.highpass_hz, 20.0, 300.0)
        self.denoise_strength_db = _clamp(self.denoise_strength_db, 0.0, 24.0)
        self.gate_threshold_db = _clamp(self.gate_threshold_db, -80.0, -10.0)
        self.gate_attack_ms = _clamp(self.gate_attack_ms, 1.0, 100.0)
        self.gate_release_ms = _clamp(self.gate_release_ms, 10.0, 2000.0)
        self.gate_floor_db = _clamp(self.gate_floor_db, -80.0, 0.0)
        self.scream_threshold_db = _clamp(self.scream_threshold_db, -30.0, 0.0)
        self.scream_hold_ms = _clamp(self.scream_hold_ms, 20.0, 2000.0)
        self.scream_cooldown_s = _clamp(self.scream_cooldown_s, 0.0, 30.0)
        self.loudness_offset_db = _clamp(self.loudness_offset_db, -12.0, 18.0)
        self.loudness_voice_floor_db = _clamp(self.loudness_voice_floor_db, -60.0, -10.0)
        self.loudness_max_boost_db = _clamp(self.loudness_max_boost_db, 0.0, 30.0)
        self.global_cooldown_s = _clamp(self.global_cooldown_s, 0.0, 10.0)
        if not isinstance(self.taken_hotkeys, dict):
            self.taken_hotkeys = {}
        raw_language = str(self.ui_language or "").strip().lower()
        if raw_language in ("", "auto", "system", "default"):
            self.ui_language = "auto"
        else:
            self.ui_language = _language_code(raw_language) or "auto"


def _clamp(value: float, lo: float, hi: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return float(lo)
    if math.isnan(number) or number == -math.inf:
        return float(lo)
    if number == math.inf:
        return float(hi)
    return max(float(lo), min(float(hi), number))


def settings_path(data_dir: Path) -> Path:
    return Path(data_dir) / SETTINGS_FILENAME


def load_settings(data_dir: Path) -> Settings:
    """Load settings; a corrupt file is backed up and defaults are used."""
    path = settings_path(data_dir)
    if not path.is_file():
        return Settings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return Settings.from_dict(raw)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        try:
            backup = path.with_suffix(".json.corrupt")
            shutil.copyfile(path, backup)
        except OSError:
            pass
        return Settings()


def save_settings(data_dir: Path, settings: Settings) -> None:
    """Atomically write ``settings.json``."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    path = settings_path(data_dir)
    payload = json.dumps(settings.to_dict(), indent=2, sort_keys=False)
    fd, tmp = tempfile.mkstemp(prefix=".settings_", suffix=".tmp", dir=str(data_dir))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def default_vosk_model_path(data_dir: Path, settings: Settings) -> Path:
    if settings.vosk_model_path:
        return Path(settings.vosk_model_path)
    return Path(data_dir) / "models" / "vosk-model-small-en-us-0.15"
