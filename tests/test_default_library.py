"""Validate the generated original default library (packs, WAV format, loudness, hotkeys)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from havoc.hotkeys import HOTKEY_POOL, canonical_hotkey, is_valid_hotkey
from havoc.packs import PackStore


def peak_db(samples: np.ndarray) -> float:
    x = np.asarray(samples, dtype=np.float64)
    if x.size == 0:
        return -120.0
    return 20.0 * float(np.log10(max(float(np.max(np.abs(x))), 1e-12)))


def gated_rms_db(samples: np.ndarray, sr: int = 48000) -> float:
    x = np.asarray(samples, dtype=np.float64)
    mono = np.mean(x, axis=1) if x.ndim == 2 else x
    if mono.size == 0:
        return -120.0
    frame = max(1, int(sr * 0.02))
    n_frames = mono.size // frame
    if n_frames == 0:
        return 20.0 * float(np.log10(max(float(np.sqrt(np.mean(mono ** 2))), 1e-12)))
    frames = mono[: n_frames * frame].reshape(n_frames, frame)
    frame_rms = np.sqrt(np.mean(frames * frames, axis=1))
    active = frame_rms > 10.0 ** (-45.0 / 20.0)
    if not np.any(active):
        return 20.0 * float(np.log10(max(float(np.sqrt(np.mean(mono ** 2))), 1e-12)))
    return 20.0 * float(np.log10(max(float(np.sqrt(np.mean(frame_rms[active] ** 2))), 1e-12)))

ROOT = Path(__file__).resolve().parent.parent
PACKS_DIR = ROOT / "data" / "packs"
EXPECTED_PACKS = {"arcade-classics", "boss-battle", "cartoon-chaos", "internet-brainrot"}

pytestmark = pytest.mark.skipif(
    not (PACKS_DIR / "arcade-classics" / "pack.json").is_file(),
    reason="default sound packs not generated (run scripts/generate_default_sounds.py)",
)


@pytest.fixture(scope="module")
def store() -> PackStore:
    return PackStore(PACKS_DIR)


@pytest.fixture(scope="module")
def packs(store):
    return {pid: store.load(pid) for pid in store.list_pack_ids()}


class TestLibraryLayout:
    def test_four_thematic_packs(self, packs):
        assert set(packs) >= EXPECTED_PACKS
        names = {p.name for p in packs.values()}
        assert {"Arcade Classics", "Boss Battle", "Cartoon Chaos", "Internet Brainrot"} <= names

    def test_eight_original_sounds_per_pack(self, packs):
        total = sum(len(p.sounds) for p in packs.values())
        assert total == 32
        for pid in EXPECTED_PACKS:
            assert len(packs[pid].sounds) == 8, pid

    def test_pack_metadata(self, packs):
        colors = set()
        for pid, pack in packs.items():
            assert pack.name.strip() and pack.description.strip()
            assert pack.color.startswith("#") and len(pack.color) == 7
            assert pack.id == pid
            colors.add(pack.color)
        assert len(colors) == len(packs)  # every pack has its own accent colour


class TestSoundEntries:
    def test_every_sound_has_file_and_metadata(self, packs, store):
        for pack in packs.values():
            ids = [s.id for s in pack.sounds]
            assert len(ids) == len(set(ids)), pack.id
            for sound in pack.sounds:
                assert sound.file == f"sounds/{sound.id}.wav", sound.id
                path = store.sound_path(pack, sound)
                assert path.is_file(), f"{pack.id}/{sound.id} missing"
                assert path.stat().st_size > 2000
                assert sound.title.strip()
                assert sound.enabled is True
                assert sound.triggers, f"{sound.id} has no triggers"
                assert sound.overlap in ("ignore", "cut", "stack")
                assert 0.05 <= sound.cooldown_s <= 60.0
                assert -24.0 <= sound.volume_trim_db <= 12.0
                assert sound.trigger_on_partial is True
                assert sound.source_url.startswith("https://github.com/Sylq1/havoc")
                for trigger in sound.triggers:
                    assert trigger == trigger.lower()
                    assert all(ord(ch) < 128 for ch in trigger), trigger

    def test_trigger_format_and_reasonable_length(self, packs):
        for pack in packs.values():
            for sound in pack.sounds:
                for trig in sound.triggers:
                    assert 1 <= len(trig.split()) <= 5, (sound.id, trig)
                    assert len(trig) <= 40
                assert len(sound.triggers) <= 6

    def test_triggers_unique_within_pack(self, packs):
        for pack in packs.values():
            seen: dict[str, str] = {}
            for sound in pack.sounds:
                for trig in sound.triggers:
                    assert trig not in seen, f"trigger '{trig}' used by {seen.get(trig)} and {sound.id} in {pack.id}"
                    seen[trig] = sound.id

    def test_scream_flag(self, packs):
        total = 0
        for pack in packs.values():
            flagged = [s for s in pack.sounds if s.scream]
            assert len(flagged) == 1, pack.id
            total += len(flagged)
        assert total == len(packs)


class TestHotkeys:
    def test_every_sound_has_valid_unique_hotkey(self, packs):
        for pack in packs.values():
            keys = [s.hotkey for s in pack.sounds]
            assert all(k for k in keys), pack.id
            assert len(keys) == len(set(keys)), pack.id
            for key in keys:
                assert is_valid_hotkey(key), key
                assert key == canonical_hotkey(key)
                assert key != "Ctrl+Alt+M"  # panic mute stays free
                assert key in HOTKEY_POOL

    def test_packs_use_different_keys(self, packs):
        key_sets = {pid: frozenset(s.hotkey for s in p.sounds) for pid, p in packs.items()}
        ids = list(key_sets)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                assert key_sets[ids[i]] != key_sets[ids[j]], f"{ids[i]} and {ids[j]} use identical hotkeys"
                assert key_sets[ids[i]].isdisjoint(key_sets[ids[j]]), f"{ids[i]} and {ids[j]} overlap"


class TestAudioFiles:
    def test_wav_format_48k_stereo_pcm16(self, packs, store):
        for pack in packs.values():
            for sound in pack.sounds:
                info = sf.info(str(store.sound_path(pack, sound)))
                assert info.samplerate == 48000, sound.id
                assert info.channels == 2, sound.id
                assert info.subtype == "PCM_16", sound.id
                assert 0.05 <= info.duration <= 12.0, (sound.id, info.duration)

    def test_loudness_and_peak_within_target(self, packs, store):
        for pack in packs.values():
            for sound in pack.sounds:
                path = store.sound_path(pack, sound)
                data, sr = sf.read(str(path), dtype="float32", always_2d=True)
                active_rms = gated_rms_db(data, sr)
                peak = peak_db(data)
                assert -24.0 <= active_rms <= -15.5, (sound.id, active_rms)
                assert peak <= -0.8, (sound.id, peak)
                assert peak >= -20.0, (sound.id, peak)  # not absurdly quiet (bass-heavy sounds peak lower)
                # Stored metadata matches the audio file.
                assert abs(active_rms - sound.rms_db) < 1.2, (sound.id, active_rms, sound.rms_db)
                assert abs(peak - sound.peak_db) < 0.8, (sound.id, peak, sound.peak_db)
                assert abs(len(data) / sr - sound.duration_s) < 0.02

    def test_no_silent_or_clipped_files(self, packs, store):
        for pack in packs.values():
            for sound in pack.sounds:
                data, _ = sf.read(str(store.sound_path(pack, sound)), dtype="float32", always_2d=True)
                assert np.all(np.isfinite(data))
                assert float(np.max(np.abs(data))) > 0.05, sound.id
                # Combined level is real audio; some sources are hard-panned stereo
                # (e.g. sonic-ring), so check the mono downmix, not each channel.
                mono = data.mean(axis=1)
                assert float(np.sqrt(np.mean(mono ** 2))) > 0.03, sound.id


class TestPackJsonOnDisk:
    def test_manifest_matches_loaded_pack(self, packs):
        for pid, pack in packs.items():
            raw = json.loads((PACKS_DIR / pid / "pack.json").read_text(encoding="utf-8"))
            assert raw["id"] == pid
            assert raw["name"] == pack.name
            assert len(raw["sounds"]) == len(pack.sounds)
            for item, sound in zip(raw["sounds"], pack.sounds):
                assert item["id"] == sound.id and item["hotkey"] == sound.hotkey
                assert item["triggers"] == sound.triggers
