"""Regression tests: first-start bootstrap and settings loading must not crash or leak."""

from __future__ import annotations

import shutil

from havoc.config import Settings, load_settings, settings_path
from havoc.paths import bootstrap_data_dir, is_dir_writable


def _make_bundle(tmp_path):
    bundle = tmp_path / "bundle"
    for pack_id in ("alpha-pack", "beta-pack"):
        d = bundle / "data" / "packs" / pack_id
        (d / "sounds").mkdir(parents=True)
        (d / "pack.json").write_text('{"id": "%s", "name": "%s", "sounds": []}' % (pack_id, pack_id), encoding="utf-8")
        (d / "sounds" / "x.wav").write_bytes(b"RIFF")
    model = bundle / "data" / "models" / "vosk-model-small-en-us-0.15"
    (model / "conf").mkdir(parents=True)
    (model / "conf" / "mfcc.conf").write_text("x", encoding="utf-8")
    return bundle


def test_is_dir_writable_cleans_up_folder_after_probe_failure(tmp_path, monkeypatch):
    target = tmp_path / "new-folder"

    def failing_mkstemp(*_args, **_kwargs):
        raise OSError("probe failed")

    monkeypatch.setattr("havoc.paths.tempfile.mkstemp", failing_mkstemp)
    assert is_dir_writable(target) is False
    assert not target.exists()


def test_failed_pack_copy_keeps_other_packs_and_reports_error(tmp_path, monkeypatch):
    bundle = _make_bundle(tmp_path)
    data = tmp_path / "data"
    real_copy = shutil.copytree

    def flaky_copy(src, dst, *args, **kwargs):
        if str(src).endswith("alpha-pack"):
            raise OSError(28, "No space left on device")
        return real_copy(src, dst, *args, **kwargs)

    monkeypatch.setattr("havoc.paths.shutil.copytree", flaky_copy)
    report = bootstrap_data_dir(data, bundle, copy_model=False)
    assert report.copied_packs == ["beta-pack"]
    assert (data / "packs" / "beta-pack" / "pack.json").is_file()
    assert not (data / "packs" / "alpha-pack").exists()
    assert report.errors and "alpha-pack" in report.errors[0]
    leftovers = [p for p in (data / "packs").iterdir() if p.name.startswith(".havoc_copy_")]
    assert leftovers == []


def test_failed_model_copy_leaves_no_partial_dir_and_retries(tmp_path, monkeypatch):
    bundle = _make_bundle(tmp_path)
    data = tmp_path / "data"
    real_copy = shutil.copytree
    state = {"fail": True}

    def flaky_copy(src, dst, *args, **kwargs):
        if state["fail"] and "vosk-model" in str(src):
            raise OSError(28, "No space left on device")
        return real_copy(src, dst, *args, **kwargs)

    monkeypatch.setattr("havoc.paths.shutil.copytree", flaky_copy)
    first = bootstrap_data_dir(data, bundle, copy_packs=False)
    model_dir = data / "models" / "vosk-model-small-en-us-0.15"
    assert first.copied_model is False
    assert not model_dir.exists()
    assert first.errors and "Vosk model" in first.errors[0]
    state["fail"] = False
    second = bootstrap_data_dir(data, bundle, copy_packs=False)
    assert second.copied_model is True
    assert (model_dir / "conf" / "mfcc.conf").is_file()
    assert second.errors == []


def test_incomplete_bundled_model_folder_is_replaced(tmp_path):
    bundle = _make_bundle(tmp_path)
    data = tmp_path / "data"
    partial = data / "models" / "vosk-model-small-en-us-0.15"
    (partial / "half").mkdir(parents=True)
    (partial / "half" / "file.bin").write_bytes(b"x")
    report = bootstrap_data_dir(data, bundle, copy_packs=False)
    assert report.copied_model is True
    assert (partial / "conf" / "mfcc.conf").is_file()
    assert not (partial / "half").exists()


def test_hand_edited_extreme_settings_do_not_crash(tmp_path):
    settings = Settings.from_dict({"blocksize": "1e400", "monitor_volume": "nan", "loudness_offset_db": "inf"})
    assert settings.blocksize == 240
    assert settings.monitor_volume == 0.0
    assert settings.loudness_offset_db == 18.0

    path = settings_path(tmp_path)
    path.write_text('{"blocksize": 1e400, "monitor_volume": NaN}', encoding="utf-8")
    loaded = load_settings(tmp_path)
    assert loaded.blocksize == 240
    assert loaded.monitor_volume == 0.0


def test_deeply_nested_settings_json_gives_defaults(tmp_path):
    path = settings_path(tmp_path)
    path.write_text("[" * 20000 + "]" * 20000, encoding="utf-8")
    assert load_settings(tmp_path) == Settings()
    assert (tmp_path / "settings.json.corrupt").is_file()
