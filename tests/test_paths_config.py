"""Data folder resolution, first-run bootstrap and settings persistence."""

from __future__ import annotations

from dataclasses import replace

import pytest

from havoc.config import Settings, default_vosk_model_path, load_settings, save_settings, settings_path
from havoc.paths import (
    ENV_DATA_DIR,
    SUBDIRS,
    DataDirError,
    appdata_dir,
    bootstrap_data_dir,
    bundle_root,
    bundled_model_dir,
    bundled_packs_dir,
    is_dir_writable,
    is_windows,
    program_files_dir,
    resolve_data_dir,
)

ROOT = __file__.rsplit("/tests/", 1)[0]


def make_bundle(tmp_path):
    bundle = tmp_path / "bundle"
    for pack_id in ("alpha-pack", "beta-pack"):
        d = bundle / "data" / "packs" / pack_id
        (d / "sounds").mkdir(parents=True)
        (d / "pack.json").write_text('{"id": "%s", "name": "%s", "sounds": []}' % (pack_id, pack_id), encoding="utf-8")
        (d / "sounds" / "x.wav").write_bytes(b"RIFF")
    (bundle / "data" / "packs" / "not-a-pack").mkdir(parents=True)  # no pack.json -> ignored
    model = bundle / "data" / "models" / "vosk-model-small-en-us-0.15"
    (model / "conf").mkdir(parents=True)
    (model / "conf" / "mfcc.conf").write_text("x", encoding="utf-8")
    return bundle


class TestDirResolution:
    def test_writable_preferred_is_used(self, tmp_path):
        pref = tmp_path / "ProgramFiles" / "Havoc"
        choice = resolve_data_dir(preferred=pref, fallback=tmp_path / "AppData" / "Havoc")
        assert choice.path == pref and not choice.fallback_used and choice.reason == ""
        assert pref.is_dir()

    def test_unwritable_preferred_falls_back_with_reason(self, tmp_path):
        blocker = tmp_path / "ProgramFiles"
        blocker.write_text("I am a file, not a folder")  # mkdir below this must fail
        pref = blocker / "Havoc"
        fb = tmp_path / "AppData" / "Havoc"
        choice = resolve_data_dir(preferred=pref, fallback=fb)
        assert choice.path == fb and choice.fallback_used is True
        assert "not writable" in choice.reason
        assert str(pref) in choice.reason and str(fb) in choice.reason
        assert fb.is_dir()

    def test_explicit_folder_wins(self, tmp_path):
        explicit = tmp_path / "custom"
        choice = resolve_data_dir(preferred=tmp_path / "pref", fallback=tmp_path / "fb", explicit=explicit)
        assert choice.path == explicit and not choice.fallback_used
        assert explicit.is_dir()

    def test_explicit_cannot_be_created(self, tmp_path):
        blocker = tmp_path / "file"
        blocker.write_text("x")
        with pytest.raises(DataDirError, match="Cannot create data folder"):
            resolve_data_dir(explicit=blocker / "sub")

    def test_env_data_dir_used_as_explicit(self, tmp_path):
        env_dir = tmp_path / "from-env"
        choice = resolve_data_dir(preferred=tmp_path / "pref", env={ENV_DATA_DIR: str(env_dir)})
        assert choice.path == env_dir

    def test_explicit_argument_beats_env(self, tmp_path):
        a, b = tmp_path / "arg", tmp_path / "env"
        choice = resolve_data_dir(explicit=a, env={ENV_DATA_DIR: str(b)})
        assert choice.path == a

    def test_both_unwritable_raises(self, tmp_path):
        f1, f2 = tmp_path / "f1", tmp_path / "f2"
        f1.write_text("x")
        f2.write_text("y")
        with pytest.raises(DataDirError):
            resolve_data_dir(preferred=f1 / "sub", fallback=f2 / "sub")

    def test_platform_paths(self, tmp_path, monkeypatch):
        assert isinstance(is_windows(), bool)
        if not is_windows():
            assert program_files_dir({"HAVOC_PROGRAM_FILES": "/srv/apps"}) == __import__("pathlib").Path("/srv/apps/havoc")
            assert appdata_dir({"XDG_DATA_HOME": "/data/home"}) == __import__("pathlib").Path("/data/home/Havoc")

    def test_is_dir_writable(self, tmp_path):
        good = tmp_path / "good"
        assert is_dir_writable(good) is True
        assert list(good.iterdir()) == []  # probe file removed
        bad = tmp_path / "file"
        bad.write_text("x")
        assert is_dir_writable(bad) is False

    def test_bundle_dirs(self, tmp_path):
        assert bundled_packs_dir() == bundle_root() / "data" / "packs"
        assert bundled_model_dir(tmp_path) == tmp_path / "data" / "models" / "vosk-model-small-en-us-0.15"


class TestBootstrap:
    def test_creates_layout_and_copies_bundled_data(self, tmp_path):
        bundle = make_bundle(tmp_path)
        data = tmp_path / "data"
        report = bootstrap_data_dir(data, bundle)
        assert data.is_dir()
        for name in SUBDIRS:
            assert (data / name).is_dir()
        assert report.created_dirs == list(SUBDIRS)
        assert sorted(report.copied_packs) == ["alpha-pack", "beta-pack"]
        assert (data / "packs" / "alpha-pack" / "sounds" / "x.wav").is_file()
        assert not (data / "packs" / "not-a-pack").exists()
        assert report.copied_model is True
        assert (data / "models" / "vosk-model-small-en-us-0.15" / "conf" / "mfcc.conf").is_file()
        assert any("2 default sound packs" in m for m in report.messages)

    def test_second_run_does_not_overwrite_user_data(self, tmp_path):
        bundle = make_bundle(tmp_path)
        data = tmp_path / "data"
        bootstrap_data_dir(data, bundle)
        # User edits and deletes data.
        (data / "packs" / "alpha-pack" / "pack.json").write_text('{"id": "alpha-pack", "name": "Edited"}', encoding="utf-8")
        import shutil

        shutil.rmtree(data / "packs" / "beta-pack")
        shutil.rmtree(data / "models" / "vosk-model-small-en-us-0.15")
        report = bootstrap_data_dir(data, bundle)
        assert report.copied_packs == []  # left alone because packs exist
        assert report.copied_model is True  # missing model restored
        assert "Edited" in (data / "packs" / "alpha-pack" / "pack.json").read_text(encoding="utf-8")
        assert not (data / "packs" / "beta-pack").exists()

    def test_copy_flags_disable_copying(self, tmp_path):
        bundle = make_bundle(tmp_path)
        data = tmp_path / "data"
        report = bootstrap_data_dir(data, bundle, copy_packs=False, copy_model=False)
        assert report.copied_packs == [] and report.copied_model is False
        assert (data / "packs").is_dir() and list((data / "packs").iterdir()) == []
        assert not (data / "models" / "vosk-model-small-en-us-0.15").exists()

    def test_missing_bundle_is_harmless(self, tmp_path):
        data = tmp_path / "data"
        report = bootstrap_data_dir(data, tmp_path / "no-bundle")
        assert report.copied_packs == [] and report.copied_model is False
        assert all((data / name).is_dir() for name in SUBDIRS)


class TestSettings:
    def test_defaults(self):
        s = Settings()
        assert s.panic_hotkey == "Ctrl+Alt+M"
        assert s.primary_output_device == "CABLE Input"
        assert s.active_pack == "arcade-classics"
        assert s.vosk_enabled is True and s.scream_enabled is True
        assert s.minimize_to_tray is True
        assert s.taken_hotkeys == {}
        assert s.clamp() is None

    def test_roundtrip(self, tmp_path):
        s = Settings(active_pack="gaming-rage", monitor_volume=0.55, panic_hotkey="Ctrl+Shift+F9", loudness_offset_db=4.5, taken_hotkeys={"Ctrl+Alt+1": {"reason": "taken", "last_seen": 1.0}})
        save_settings(tmp_path, s)
        loaded = load_settings(tmp_path)
        assert loaded == s
        assert settings_path(tmp_path).is_file()
        assert not list(tmp_path.glob(".settings_*"))

    def test_missing_file_gives_defaults(self, tmp_path):
        assert load_settings(tmp_path / "nowhere") == Settings()

    def test_corrupt_file_backed_up(self, tmp_path):
        path = settings_path(tmp_path)
        tmp_path.mkdir(exist_ok=True)
        path.write_text("{broken json", encoding="utf-8")
        loaded = load_settings(tmp_path)
        assert loaded == Settings()
        assert (tmp_path / "settings.json.corrupt").is_file()

    def test_from_dict_coerces_and_ignores_unknown(self):
        s = Settings.from_dict({
            "monitor_volume": "0.3",
            "blocksize": "480",
            "vosk_enabled": "false",
            "minimize_to_tray": "yes",
            "panic_hotkey": None,
            "future_setting": 123,
            "loudness_offset_db": "not-a-number",
            "taken_hotkeys": "garbage",
        })
        assert s.monitor_volume == 0.3
        assert s.blocksize == 480
        assert s.vosk_enabled is False
        assert s.minimize_to_tray is True
        assert s.panic_hotkey == ""
        assert s.loudness_offset_db == 6.0  # invalid value -> default kept
        assert s.taken_hotkeys == {}
        assert not hasattr(s, "future_setting")

    def test_from_non_dict(self):
        assert Settings.from_dict(None) == Settings()
        assert Settings.from_dict([1, 2]) == Settings()

    def test_clamp_ranges(self):
        s = Settings(
            monitor_volume=9.0, blocksize=10, sample_rate=44100, voice_gain_db=99.0,
            output_ceiling_db=5.0, highpass_hz=1.0, denoise_strength_db=100.0,
            gate_threshold_db=0.0, gate_attack_ms=0.0, gate_release_ms=0.0, gate_floor_db=10.0,
            scream_threshold_db=-99.0, scream_hold_ms=1.0, scream_cooldown_s=99.0,
            loudness_offset_db=99.0, loudness_voice_floor_db=0.0, loudness_max_boost_db=99.0,
            global_cooldown_s=-1.0,
        )
        s.taken_hotkeys = "bad"  # type: ignore[assignment]
        s.clamp()
        assert s.monitor_volume == 1.5
        assert s.blocksize == 96
        assert s.sample_rate == 48000
        assert s.voice_gain_db == 12.0
        assert s.output_ceiling_db == 0.0
        assert s.highpass_hz == 20.0
        assert s.denoise_strength_db == 24.0
        assert s.gate_threshold_db == -10.0
        assert s.gate_attack_ms == 1.0
        assert s.gate_release_ms == 10.0
        assert s.gate_floor_db == 0.0
        assert s.scream_threshold_db == -30.0
        assert s.scream_hold_ms == 20.0
        assert s.scream_cooldown_s == 30.0
        assert s.loudness_offset_db == 18.0
        assert s.loudness_voice_floor_db == -10.0
        assert s.loudness_max_boost_db == 30.0
        assert s.global_cooldown_s == 0.0
        assert s.taken_hotkeys == {}
        low = Settings(monitor_volume=-5.0, blocksize=99999, loudness_offset_db=-99.0)
        low.clamp()
        assert low.monitor_volume == 0.0
        assert low.blocksize == 960
        assert low.loudness_offset_db == -12.0
        assert replace(low, blocksize=240).blocksize == 240

    def test_default_vosk_model_path(self, tmp_path):
        s = Settings()
        assert default_vosk_model_path(tmp_path, s) == tmp_path / "models" / "vosk-model-small-en-us-0.15"
        s.vosk_model_path = "/custom/model"
        assert default_vosk_model_path(tmp_path, s) == __import__("pathlib").Path("/custom/model")
