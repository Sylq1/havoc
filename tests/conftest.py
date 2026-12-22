"""Shared pytest fixtures and helpers for the Havoc test-suite."""

from __future__ import annotations

import ctypes.util
import os
import sys
from pathlib import Path

# Headless Qt by default (no windows popping up during tests).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Development containers without system PortAudio can point HAVOC_PORTAUDIO_LIB
# at a libportaudio.so.2; sounddevice 0.5 looks it up through ctypes.util.
_REAL_FIND_LIBRARY = ctypes.util.find_library


def _dev_find_library(name: str):
    lib = os.environ.get("HAVOC_PORTAUDIO_LIB")
    if name == "portaudio" and lib:
        return lib
    return _REAL_FIND_LIBRARY(name)


ctypes.util.find_library = _dev_find_library

import numpy as np  # noqa: E402
import pytest  # noqa: E402
import soundfile as sf  # noqa: E402

from havoc.audio.mixer import MixerSettings, SoundClip, SoundMixer  # noqa: E402
from havoc.config import Settings  # noqa: E402
from havoc.hotkeys import HotkeyBackend  # noqa: E402
from havoc.models import Sound, SoundPack  # noqa: E402
from havoc.packs import PackStore  # noqa: E402

SR = 48000


# --------------------------------------------------------------------- helpers
def make_samples(amp: float = 0.2, freq: float = 440.0, dur: float = 0.5, sr: int = SR, channels: int = 2) -> np.ndarray:
    """Stereo/mono sine tone with known RMS (amp / sqrt(2))."""
    n = int(round(sr * dur))
    t = np.arange(n, dtype=np.float64) / float(sr)
    x = (amp * np.sin(2.0 * np.pi * freq * t)).astype(np.float32)
    if channels == 2:
        return np.stack([x, x], axis=1)
    return x


def tone_rms_db(amp: float) -> float:
    return 20.0 * float(np.log10(amp / np.sqrt(2.0)))


def write_tone(path, *, amp: float = 0.2, freq: float = 440.0, dur: float = 0.4, sr: int = SR, channels: int = 2) -> Path:
    """Write a small test WAV tone and return its path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), make_samples(amp, freq, dur, sr=sr, channels=channels), sr, subtype="PCM_16")
    return path


def make_clip(
    clip_id: str = "clip",
    title: str | None = None,
    *,
    amp: float = 0.25,
    dur: float = 0.5,
    freq: float = 440.0,
    rms_db: float | None = None,
    peak_db: float = -1.0,
    samples: np.ndarray | None = None,
) -> SoundClip:
    s = make_samples(amp, freq, dur) if samples is None else np.asarray(samples, dtype=np.float32)
    return SoundClip(
        id=clip_id,
        title=title or clip_id,
        samples=s,
        rms_db=tone_rms_db(amp) if rms_db is None else rms_db,
        peak_db=peak_db,
        duration_s=s.shape[0] / float(SR),
    )


def make_sound(sound_id: str = "s1", title: str | None = None, *, triggers: list[str] | None = None, **kwargs) -> Sound:
    data = {
        "id": sound_id,
        "title": title or sound_id.title(),
        "file": f"sounds/{sound_id}.wav",
        "triggers": triggers if triggers is not None else [sound_id.replace("-", " ")],
        "cooldown_s": 1.0,
        "overlap": "stack",
        "volume_trim_db": 0.0,
    }
    data.update(kwargs)
    return Sound(**data)


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = float(start)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += float(seconds)
        return self.now


class FakeHotkeyBackend(HotkeyBackend):
    """In-memory backend: records bindings, can simulate taken hotkeys + presses."""

    def __init__(self) -> None:
        self.taken_reasons: dict[int, int] = {}  # binding id -> error code
        self.start_calls: list[dict] = []
        self.callbacks: dict[int, object] = {}
        self.stopped = 0

    def start(self, bindings, on_result) -> None:
        self.start_calls.append(dict(bindings))
        self.callbacks = {bid: cb for bid, (_hk, cb) in bindings.items()}
        for bid in bindings:
            if bid in self.taken_reasons:
                on_result(bid, False, self.taken_reasons[bid])
            else:
                on_result(bid, True, 0)

    def stop(self) -> None:
        self.stopped += 1
        self.callbacks = {}

    def press(self, binding_id: int) -> None:
        cb = self.callbacks.get(binding_id)
        if cb is not None:
            cb()


DEFAULT_TEST_SOUNDS: list[dict] = [
    # id, title, triggers, hotkey, overlap, scream, trigger_on_partial
    {"id": "vine-boom", "title": "Vine Boom", "triggers": ["vine boom"], "hotkey": "Ctrl+Alt+1", "overlap": "stack", "scream": False, "trigger_on_partial": True},
    {"id": "bruh", "title": "Bruh", "triggers": ["bruh"], "hotkey": "Ctrl+Alt+2", "overlap": "ignore", "scream": False, "trigger_on_partial": False},
    {"id": "scream", "title": "Scream", "triggers": ["scream"], "hotkey": "Ctrl+Alt+3", "overlap": "cut", "scream": True, "trigger_on_partial": True},
]


def create_pack_on_disk(
    store: PackStore,
    pack_id: str = "test-pack",
    name: str = "Test Pack",
    *,
    description: str = "Fixture pack",
    color: str = "#22d3ee",
    sound_specs: list[dict] | None = None,
) -> tuple[SoundPack, dict[str, Sound]]:
    """Write a pack folder with tone WAVs and a pack.json through ``store.save``."""
    specs = DEFAULT_TEST_SOUNDS if sound_specs is None else sound_specs
    pack_dir = store.pack_dir(pack_id)
    sounds: list[Sound] = []
    for i, raw in enumerate(specs):
        spec = dict(raw)
        sid = spec.pop("id")
        title = spec.pop("title", sid.title())
        freq = spec.pop("freq", 220.0 * (i + 1))
        dur = spec.pop("dur", 0.4)
        rel = f"sounds/{sid}.wav"
        write_tone(pack_dir / rel, amp=0.2, freq=freq, dur=dur)
        triggers = spec.pop("triggers", [sid.replace("-", " ")])
        spec.setdefault("cooldown_s", 1.0)
        spec.setdefault("hotkey", "")
        sound = Sound(
            id=sid,
            title=title,
            file=rel,
            triggers=triggers,
            duration_s=dur,
            rms_db=round(tone_rms_db(0.2), 2),
            peak_db=-11.0,
            **spec,
        )
        sounds.append(sound)
    pack = SoundPack(id=pack_id, name=name, description=description, color=color, sounds=sounds)
    store.save(pack)
    return pack, {s.id: s for s in pack.sounds}


def make_test_pack(store: PackStore, pack_id: str = "test-pack", name: str = "Test Pack") -> tuple[SoundPack, dict[str, Sound]]:
    """Create a pack with three sounds on disk (tone WAVs)."""
    return create_pack_on_disk(store, pack_id, name)


# -------------------------------------------------------------------- fixtures
@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def mixer(fake_clock) -> SoundMixer:
    return SoundMixer(MixerSettings(global_cooldown_s=0.35, loudness_offset_db=6.0), clock=fake_clock)


@pytest.fixture
def store(tmp_path) -> PackStore:
    return PackStore(tmp_path / "packs")


@pytest.fixture
def test_pack(store):
    return make_test_pack(store)


@pytest.fixture
def fake_hotkeys():
    return FakeHotkeyBackend()


@pytest.fixture(scope="session")
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from havoc.gui.theme import apply_theme

    app = QApplication.instance() or QApplication(sys.argv[:1])
    apply_theme(app)
    return app


@pytest.fixture
def ctx(tmp_path, fake_hotkeys):
    """HavocContext on a temp data folder with the three-sound test pack."""
    from havoc.context import HavocContext

    data_dir = tmp_path / "data"
    store = PackStore(data_dir / "packs")
    make_test_pack(store)
    settings = Settings(active_pack="test-pack", vosk_enabled=False, blocksize=240)
    context = HavocContext(data_dir, settings, hotkey_backend=fake_hotkeys)
    yield context
    context.shutdown()
