"""Automatic update tests for Havoc Free: GitHub releases, SHA-256, helper and data safety."""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import time
import zipfile
from pathlib import Path

import pytest

from conftest import FakeClock
from havoc import __version__, update_helper
from havoc.config import Settings, load_settings, save_settings
from havoc.models import Sound, SoundPack
from havoc.packs import PackStore
from havoc.update_helper import (
    WINDOWS_HELPER_SCRIPT,
    clean_restart_env,
    default_config,
    launch_target,
    read_json,
    run_helper,
)
from havoc.updater import (
    APP_PATH_UNKNOWN,
    CANNOT_UPDATE,
    CHECKSUM_FAILED,
    FILE_INCOMPLETE,
    INCOMPLETE_RESPONSE,
    REACH_FAILED,
    UPDATE_API_URL,
    WRONG_SOURCE,
    UpdateError,
    UpdateInfo,
    UpdateManager,
    detect_install_mode,
    is_newer,
    parse_version,
    restart_args_from_argv,
    update_asset_name,
)

REPO = Path(__file__).resolve().parent.parent


def _portable_zip(exe_bytes: bytes = b"MZ-" + b"portable-new-exe" * 48) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Havoc.exe", exe_bytes)
        zf.writestr("README.md", b"readme")
    return buf.getvalue()


def make_release(
    version: str = "1.2.4",
    *,
    mode: str = "installer",
    payload: bytes | None = None,
    tag: str | None = None,
    digest: str | None = None,
    omit_digest: bool = False,
    url: str | None = None,
    assets: object = None,
    body: str = "• Faster soundboard\n• Bug fixes",
    published_at: str = "2026-12-28T10:00:00Z",
    draft: bool = False,
    prerelease: bool = False,
) -> tuple[dict, bytes]:
    tag = f"v{version}" if tag is None else tag
    if payload is None:
        payload = (b"MZ-" + b"installer-payload" * 48) if mode == "installer" else _portable_zip()
    asset_name = update_asset_name(version, mode)
    if digest is None:
        digest = "sha256:" + hashlib.sha256(payload).hexdigest()
    asset = {
        "name": asset_name,
        "size": len(payload),
        "browser_download_url": url
        if url is not None
        else f"https://github.com/Sylq1/havoc/releases/download/{tag}/{asset_name}",
    }
    if not omit_digest:
        asset["digest"] = digest
    data = {
        "tag_name": tag,
        "name": f"Havoc {version}",
        "body": body,
        "published_at": published_at,
        "draft": draft,
        "prerelease": prerelease,
        "assets": [asset] if assets is None else assets,
    }
    return data, payload


class FakeGitHub:
    def __init__(self) -> None:
        self.body: bytes = b"{}"
        self.error: Exception | None = None
        self.requests: list[tuple[str, dict[str, str]]] = []

    def transport(self, url, headers=None):
        self.requests.append((url, dict(headers or {})))
        if self.error is not None:
            raise self.error
        return self.body


def serve(github: FakeGitHub, data: dict) -> None:
    github.body = json.dumps(data).encode("utf-8")


def make_manager(
    tmp_path,
    github: FakeGitHub,
    *,
    current: str = "1.2.0",
    mode: str | None = "installer",
    payload: bytes | None = "auto",
    downloader=None,
    launcher=None,
    helper_launcher=None,
    clock=None,
    app_exe=None,
    **kwargs,
) -> UpdateManager:
    if downloader is None and isinstance(payload, (bytes, bytearray)):
        data = bytes(payload)

        def downloader(url, progress_cb=None):  # type: ignore[misc]
            if progress_cb is not None:
                progress_cb(len(data) // 2, len(data))
                progress_cb(len(data), len(data))
            return data

    return UpdateManager(
        tmp_path / "data",
        transport=github.transport,
        downloader=downloader,
        clock=clock or FakeClock(),
        current_version=current,
        mode=mode,
        app_exe=app_exe,
        launcher=launcher,
        helper_launcher=helper_launcher,
        **kwargs,
    )


class _FakeProc:
    def __init__(self, poll_rc=None):
        self._poll_rc = poll_rc
        self.terminated = False

    def poll(self):
        return self._poll_rc

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return self._poll_rc

    def kill(self):
        self.terminated = True


class _FakeHTTPResponse:
    def __init__(self, data: bytes, url: str):
        self._buf = io.BytesIO(data)
        self.headers = {"Content-Length": str(len(data))}
        self._url = url

    def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)

    def geturl(self) -> str:
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _write_app(path: Path, content: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def _write_user_data(app_dir: Path) -> tuple[Path, Path]:
    """Create settings.json and an edited built-in pack.json (hotkey, volume, cooldown)."""
    settings = Settings(
        panic_hotkey="Ctrl+Shift+F9",
        monitor_volume=0.42,
        active_pack="arcade-classics",
        vosk_enabled=False,
    )
    save_settings(app_dir, settings)
    store = PackStore(app_dir / "packs")
    pack = SoundPack(
        id="arcade-classics",
        name="Arcade Classics",
        description="Built-in pack",
        color="#22d3ee",
        sounds=[
            Sound(
                id="deep-boom",
                title="Deep Boom",
                file="sounds/deep-boom.mp3",
                triggers=["boom"],
                hotkey="Ctrl+Alt+B",
                volume_trim_db=-3.0,
                cooldown_s=1.5,
                enabled=False,
            )
        ],
    )
    store.save(pack)
    return app_dir / "settings.json", store.pack_json("arcade-classics")


# --------------------------------------------------------------- version compare
class TestVersionComparison:
    def test_parse_version(self):
        assert parse_version("1.2.1") == (1, 2, 1)
        assert parse_version("v1.2.1") == (1, 2, 1)
        assert parse_version("2.0") == (2, 0)
        assert parse_version("garbage") == (0,)

    @pytest.mark.parametrize(
        "candidate,current,expected",
        [
            ("1.2.1", "1.2.0", True),
            ("1.2.0", "1.2.0", False),
            ("1.2.0", "1.2.1", False),
            ("1.10.0", "1.9.9", True),
            ("1.2.10", "1.2.9", True),
            ("2.0", "1.9.9", True),
            ("1.2", "1.2.0", False),
            ("1.2.0", "1.2", False),
        ],
    )
    def test_is_newer(self, candidate, current, expected):
        assert is_newer(candidate, current) is expected

    def test_asset_names_and_install_mode(self, tmp_path):
        assert update_asset_name("1.2.4", "installer") == "Havoc-Setup-1.2.4.exe"
        assert update_asset_name("1.2.4", "portable") == "Havoc-1.2.4-portable.zip"
        exe = _write_app(tmp_path / "Havoc.exe", b"MZ")
        assert detect_install_mode(exe) == "portable"
        assert detect_install_mode(None) == "portable"
        _write_app(tmp_path / "unins000.exe", b"MZ")
        assert detect_install_mode(exe) == "installer"

    def test_package_version(self):
        assert __version__ == "1.2.0"


# ------------------------------------------------------------------- check logic
class TestUpdateCheck:
    def test_newer_release_is_offered_for_installed_copy(self, tmp_path):
        github = FakeGitHub()
        data, payload = make_release("1.2.4", mode="installer")
        serve(github, data)
        manager = make_manager(tmp_path, github, current="1.2.0", mode="installer")
        info = manager.check()
        assert info.available is True and info.reason == "update_available"
        assert bool(info) is True
        assert info.version == "1.2.4" and info.tag == "v1.2.4"
        assert info.current_version == "1.2.0"
        assert info.asset_name == "Havoc-Setup-1.2.4.exe"
        assert info.sha256 == hashlib.sha256(payload).hexdigest()
        assert info.size_bytes == len(payload)
        assert "Faster soundboard" in info.changelog
        assert info.url == data["assets"][0]["browser_download_url"]
        assert info.published_at == "2026-12-28T10:00:00Z"
        # Only the fixed public GitHub API of Sylq1/havoc is used, without credentials.
        assert len(github.requests) == 1
        url, headers = github.requests[0]
        assert url == UPDATE_API_URL == "https://api.github.com/repos/Sylq1/havoc/releases/latest"
        assert headers["User-Agent"].startswith("Havoc/")
        assert headers["Accept"] == "application/vnd.github+json"
        assert not any(k.lower() in ("authorization", "cookie", "proxy-authorization") for k in headers)
        assert "token" not in url.lower() and "key" not in url.lower()

    def test_portable_copy_gets_the_portable_zip(self, tmp_path):
        github = FakeGitHub()
        data, _payload = make_release("1.2.4", mode="portable")
        serve(github, data)
        manager = make_manager(tmp_path, github, mode="portable")
        info = manager.check()
        assert info.available is True
        assert info.asset_name == "Havoc-1.2.4-portable.zip"
        assert info.url.endswith("/v1.2.4/Havoc-1.2.4-portable.zip")

    @pytest.mark.parametrize("version", ["1.2.0", "1.1.9", "1.0.0"])
    def test_same_or_older_release_is_not_offered(self, tmp_path, version):
        github = FakeGitHub()
        data, _payload = make_release(version, mode="installer")
        serve(github, data)
        manager = make_manager(tmp_path, github, current="1.2.0")
        info = manager.check()
        assert info.available is False and info.reason == "up_to_date"
        assert info.version == version
        assert manager.last_check_at > 0

    def test_prerelease_and_draft_are_ignored(self, tmp_path):
        for flag in ("prerelease", "draft"):
            github = FakeGitHub()
            data, _payload = make_release("9.9.9", **{flag: True})
            serve(github, data)
            manager = make_manager(tmp_path / flag, github)
            info = manager.check()
            assert info.available is False and info.reason == "up_to_date"

    @pytest.mark.parametrize(
        "field,value",
        [("tag_name", "banana"), ("tag_name", ""), ("tag_name", 123), ("body", 5), ("published_at", 5)],
    )
    def test_invalid_release_fields_are_rejected(self, tmp_path, field, value):
        github = FakeGitHub()
        data, _payload = make_release()
        data[field] = value
        serve(github, data)
        info = make_manager(tmp_path, github).check()
        assert info.available is False and info.reason == "error"
        assert info.message == INCOMPLETE_RESPONSE
        assert info.checked_at > 0

    def test_missing_asset_or_digest_refuses_automatic_update(self, tmp_path):
        github = FakeGitHub()
        data, _payload = make_release()
        data["assets"] = [{"name": "SomethingElse.exe", "size": 1, "browser_download_url": "x", "digest": "x"}]
        serve(github, data)
        info = make_manager(tmp_path / "asset", github).check()
        assert info.reason == "error" and info.message == CANNOT_UPDATE

        for index, kwargs in enumerate(
            [
                {"omit_digest": True},
                {"digest": "md5:abc"},
                {"digest": "sha256:xyz"},
                {"digest": "sha256:" + "g" * 64},
            ]
        ):
            github2 = FakeGitHub()
            data2, _p = make_release(**kwargs)
            serve(github2, data2)
            info2 = make_manager(tmp_path / f"digest{index}", github2).check()
            assert info2.available is False and info2.reason == "error", kwargs
            assert info2.message == CANNOT_UPDATE

    @pytest.mark.parametrize(
        "url",
        [
            "",
            "http://github.com/Sylq1/havoc/releases/download/v1.2.4/Havoc-Setup-1.2.4.exe",
            "https://evil.example/Sylq1/havoc/releases/download/v1.2.4/Havoc-Setup-1.2.4.exe",
            "https://github.com.evil.example/Sylq1/havoc/releases/download/v1.2.4/Havoc-Setup-1.2.4.exe",
            "https://github.com/Someone/havoc/releases/download/v1.2.4/Havoc-Setup-1.2.4.exe",
            "https://github.com/Sylq1/other/releases/download/v1.2.4/Havoc-Setup-1.2.4.exe",
            "https://github.com/Sylq1/havoc/releases/download/v9.9.9/Havoc-Setup-1.2.4.exe",
            "https://github.com/Sylq1/havoc/releases/download/v1.2.4/Other.exe",
            "https://github.com/Sylq1/havoc/raw/main/Havoc.exe",
        ],
    )
    def test_only_https_release_assets_of_sylq1_havoc_are_allowed(self, tmp_path, url):
        github = FakeGitHub()
        data, _payload = make_release(url=url)
        serve(github, data)
        info = make_manager(tmp_path, github).check()
        assert info.available is False and info.reason == "error"
        assert info.message == WRONG_SOURCE

    def test_non_json_or_wrong_root_is_rejected(self, tmp_path):
        for index, body in enumerate((b"not json", b"[]", b'"text"')):
            github = FakeGitHub()
            github.body = body
            info = make_manager(tmp_path / str(index), github).check()
            assert info.available is False and info.reason == "error"
            assert info.message == INCOMPLETE_RESPONSE

    def test_check_is_throttled_for_six_hours_and_force_bypasses(self, tmp_path):
        github = FakeGitHub()
        data, _payload = make_release("1.2.4")
        serve(github, data)
        clock = FakeClock()
        manager = make_manager(tmp_path, github, clock=clock)
        assert manager.check().available is True
        assert manager.check().reason == "throttled"
        assert len(github.requests) == 1
        # Another manager on the same data folder respects the saved timestamp.
        other = make_manager(tmp_path, github, clock=clock)
        assert other.check().reason == "throttled"
        assert len(github.requests) == 1
        clock.advance(6 * 3600 - 1)
        assert manager.check().reason == "throttled"
        clock.advance(2)
        assert manager.check().available is True
        assert len(github.requests) == 2
        assert manager.check(force=True).available is True
        assert len(github.requests) == 3

    def test_network_error_is_clear_and_a_later_attempt_can_retry(self, tmp_path):
        github = FakeGitHub()
        github.error = OSError("offline")
        clock = FakeClock()
        manager = make_manager(tmp_path, github, clock=clock)
        info = manager.check()
        assert info.available is False and info.reason == "error"
        assert info.message == REACH_FAILED
        assert manager._state["last_error"] == "network"
        # Automatic retry waits for the interval; a forced check works immediately.
        github.error = None
        data, _payload = make_release("1.2.4")
        serve(github, data)
        assert manager.check().reason == "throttled"
        assert manager.check(force=True).available is True
        assert len(github.requests) == 2
        clock.advance(6 * 3600 + 1)
        assert manager.check().available is True

    def test_auto_check_due_needs_auto_enabled_and_interval(self, tmp_path):
        github = FakeGitHub()
        data, _payload = make_release("1.2.4")
        serve(github, data)
        clock = FakeClock()
        off = make_manager(tmp_path, github, clock=clock, auto_checks_enabled=False)
        assert off.auto_check_due() is False
        on = make_manager(tmp_path, github, clock=clock, auto_checks_enabled=True)
        assert on.auto_check_due() is True
        on.check()
        assert on.auto_check_due() is False
        clock.advance(6 * 3600)
        assert on.auto_check_due() is True


# ------------------------------------------------------------ download/SHA-256
class TestDownloadAndSha256:
    def test_download_verifies_sha256_and_saves_release_asset(self, tmp_path):
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        manager = make_manager(tmp_path, github, payload=payload)
        info = manager.check()
        progress: list[tuple[int, int]] = []
        path = manager.download(info, progress_cb=lambda done, total: progress.append((done, total)))
        assert path == tmp_path / "data" / "cache" / "updates" / "Havoc-Setup-1.2.4.exe"
        assert path.read_bytes() == payload
        assert hashlib.sha256(path.read_bytes()).hexdigest() == info.sha256
        assert progress and progress[-1] == (len(payload), len(payload))

    def test_download_refuses_sha256_mismatch(self, tmp_path):
        github = FakeGitHub()
        data, good = make_release("1.2.4")
        serve(github, data)
        tampered = b"X" * len(good)
        manager = make_manager(tmp_path, github, payload=tampered)
        info = manager.check()
        with pytest.raises(UpdateError) as exc:
            manager.download(info)
        assert exc.value.code == "checksum_mismatch"
        assert exc.value.message == CHECKSUM_FAILED
        updates_dir = tmp_path / "data" / "cache" / "updates"
        assert not list(updates_dir.glob("*")) if updates_dir.is_dir() else True

    def test_download_refuses_size_mismatch(self, tmp_path):
        github = FakeGitHub()
        data, _good = make_release("1.2.4")
        serve(github, data)
        manager = make_manager(tmp_path, github, payload=b"short")
        info = manager.check()
        with pytest.raises(UpdateError) as exc:
            manager.download(info)
        assert exc.value.code == "size_mismatch"
        assert exc.value.message == FILE_INCOMPLETE
        updates_dir = tmp_path / "data" / "cache" / "updates"
        assert not list(updates_dir.glob("*")) if updates_dir.is_dir() else True

    def test_download_requires_an_available_update(self, tmp_path):
        manager = make_manager(tmp_path, FakeGitHub())
        with pytest.raises(UpdateError) as exc:
            manager.download(UpdateInfo())
        assert exc.value.code == "no_update"

    def test_cached_installer_is_reverified_before_install(self, tmp_path):
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        target = _write_app(tmp_path / "app" / "Havoc.exe", b"OLD")
        helper_calls: list[Path] = []
        manager = make_manager(tmp_path, github, payload=payload, app_exe=target, helper_launcher=helper_calls.append)
        info = manager.check()
        path = manager.download(info)
        path.write_bytes(b"Z" * len(payload))
        with pytest.raises(UpdateError) as exc:
            manager.install_with_rollback(path, info)
        assert exc.value.code == "checksum_mismatch"
        assert helper_calls == []
        assert target.read_bytes() == b"OLD"

    def test_streaming_download_hashes_while_writing(self, tmp_path, monkeypatch):
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        manager = make_manager(tmp_path, github, payload=None)
        info = manager.check()
        seen: list[str] = []

        def fake_urlopen(request, timeout=0):
            seen.append(request.full_url)
            return _FakeHTTPResponse(payload, "https://release-assets.githubusercontent.com/asset/1")

        monkeypatch.setattr("havoc.updater.urllib.request.urlopen", fake_urlopen)
        progress: list[tuple[int, int]] = []
        path = manager.download(info, progress_cb=lambda done, total: progress.append((done, total)))
        assert seen == [info.url]
        assert path.read_bytes() == payload
        assert progress and progress[-1] == (len(payload), len(payload))

    def test_streaming_refuses_foreign_redirect_host(self, tmp_path, monkeypatch):
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        manager = make_manager(tmp_path, github, payload=None)
        info = manager.check()
        monkeypatch.setattr(
            "havoc.updater.urllib.request.urlopen",
            lambda request, timeout=0: _FakeHTTPResponse(payload, "https://evil.example/Havoc-Setup-1.2.4.exe"),
        )
        with pytest.raises(UpdateError) as exc:
            manager.download(info)
        assert exc.value.code == "invalid_url" and exc.value.message == WRONG_SOURCE
        updates_dir = tmp_path / "data" / "cache" / "updates"
        assert not list(updates_dir.iterdir()) if updates_dir.is_dir() else True

    def test_streaming_refuses_checksum_mismatch_and_cleans_up(self, tmp_path, monkeypatch):
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        manager = make_manager(tmp_path, github, payload=None)
        info = manager.check()
        bad = b"B" * len(payload)
        monkeypatch.setattr(
            "havoc.updater.urllib.request.urlopen",
            lambda request, timeout=0: _FakeHTTPResponse(bad, "https://objects.githubusercontent.com/asset"),
        )
        with pytest.raises(UpdateError) as exc:
            manager.download(info)
        assert exc.value.code == "checksum_mismatch"
        updates_dir = tmp_path / "data" / "cache" / "updates"
        assert not list(updates_dir.iterdir()) if updates_dir.is_dir() else True


# --------------------------------------------------------- install/helper flow
class TestInstallAndRollback:
    def test_installer_update_keeps_settings_packs_and_hotkeys(self, tmp_path):
        app_dir = tmp_path / "Program Files" / "Havoc"
        target = _write_app(app_dir / "Havoc.exe", b"OLD-1.2.0")
        _write_app(app_dir / "unins000.exe", b"MZ")
        settings_file, pack_file = _write_user_data(app_dir)
        settings_before = settings_file.read_bytes()
        pack_before = pack_file.read_bytes()

        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        configs: list[dict] = []
        launches: list[list[str]] = []
        results: list[dict] = []

        def launch_helper(config_path: Path) -> None:
            cfg = read_json(config_path)
            assert cfg is not None
            configs.append(cfg)
            cfg["old_pid"] = 0
            cfg["timeout_s"] = 0.2

            def fake_installer(installer: str, args):
                assert installer == str(manager.update_dir / "Havoc-Setup-1.2.4.exe")
                assert args == ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
                # The Inno Setup script only replaces Havoc.exe and never touches
                # settings.json or existing pack files (onlyifdoesntexist).
                target.write_bytes(b"NEW-1.2.4")
                return 0

            def fake_popen(cmd, **kwargs):
                launches.append(list(cmd))
                if Path(cmd[0]).read_bytes() == b"NEW-1.2.4":
                    Path(cfg["success_marker"]).write_text('{"version":"1.2.4"}', encoding="utf-8")
                    return _FakeProc(poll_rc=None)
                return _FakeProc(poll_rc=0)

            results.append(run_helper(cfg, run_installer=fake_installer, popen=fake_popen, sleeper=time.sleep))

        manager = make_manager(
            tmp_path,
            github,
            payload=payload,
            mode=None,  # detect "installer" from unins000.exe
            app_exe=target,
            helper_launcher=launch_helper,
        )
        assert manager.mode == "installer"
        info = manager.check()
        assert info.available is True
        installer = manager.download(info)
        manager.install_with_rollback(installer, info)

        assert len(configs) == 1
        cfg = configs[0]
        assert cfg["mode"] == "installer"
        assert cfg["installer"] == str(installer)
        assert cfg["installer_args"] == ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
        assert cfg["target_exe"] == str(target)
        assert cfg["version"] == "1.2.4"
        assert results and results[0]["status"] == update_helper.RESULT_SUCCESS
        # The app exe is replaced, but settings, packs and hotkey edits are intact.
        assert target.read_bytes() == b"NEW-1.2.4"
        assert settings_file.read_bytes() == settings_before
        assert pack_file.read_bytes() == pack_before
        restored = load_settings(app_dir)
        assert restored.panic_hotkey == "Ctrl+Shift+F9"
        assert restored.monitor_volume == pytest.approx(0.42)
        assert restored.active_pack == "arcade-classics"
        pack = PackStore(app_dir / "packs").load("arcade-classics")
        sound = pack.sounds[0]
        assert sound.hotkey == "Ctrl+Alt+B"
        assert sound.volume_trim_db == pytest.approx(-3.0)
        assert sound.cooldown_s == pytest.approx(1.5)
        assert sound.enabled is False
        # The previous version is kept as rollback backup; the new app confirms start.
        backup = manager.rollback_dir / "Havoc-1.2.0.exe"
        assert backup.is_file() and backup.read_bytes() == b"OLD-1.2.0"
        assert launches and launches[0][0] == str(target)
        new_manager = UpdateManager(tmp_path / "data", current_version="1.2.4", app_exe=target)
        pending = new_manager.mark_started()
        assert pending is not None and pending["version"] == "1.2.4"
        assert new_manager.success_marker.is_file()
        assert not new_manager.pending_path.exists()
        assert new_manager._state["last_started_version"] == "1.2.4"
        assert manager.update_result()["status"] == update_helper.RESULT_SUCCESS

    def test_portable_update_replaces_exe_and_preserves_data(self, tmp_path):
        portable = tmp_path / "Portable"
        target = _write_app(portable / "Havoc.exe", b"OLD-PORTABLE-1.2.0")
        settings_file, pack_file = _write_user_data(portable)
        settings_before = settings_file.read_bytes()
        pack_before = pack_file.read_bytes()
        new_exe = b"MZ-" + b"NEW-PORTABLE-EXE" * 64

        github = FakeGitHub()
        data, payload = make_release("1.2.4", mode="portable", payload=_portable_zip(new_exe))
        serve(github, data)
        configs: list[dict] = []
        launches: list[list[str]] = []
        results: list[dict] = []

        def launch_helper(config_path: Path) -> None:
            cfg = read_json(config_path)
            configs.append(cfg)
            cfg["old_pid"] = 0
            cfg["timeout_s"] = 0.2

            def fake_popen(cmd, **kwargs):
                launches.append(list(cmd))
                if Path(cmd[0]).read_bytes() == new_exe:
                    Path(cfg["success_marker"]).write_text('{"version":"1.2.4"}', encoding="utf-8")
                    return _FakeProc(poll_rc=None)
                return _FakeProc(poll_rc=0)

            results.append(run_helper(cfg, popen=fake_popen, sleeper=time.sleep))

        manager = make_manager(
            tmp_path,
            github,
            payload=payload,
            mode=None,  # no unins000.exe -> portable
            app_exe=target,
            helper_launcher=launch_helper,
        )
        assert manager.mode == "portable"
        info = manager.check()
        assert info.asset_name == "Havoc-1.2.4-portable.zip"
        payload_path = manager.install(info)
        assert payload_path.name == "Havoc-1.2.4.exe"
        assert len(configs) == 1
        cfg = configs[0]
        assert cfg["mode"] == "replace"
        assert cfg["replacement_exe"] == str(payload_path)
        assert cfg["backup_exe"] == str(manager.rollback_dir / "Havoc-1.2.0.exe")
        assert results and results[0]["status"] == update_helper.RESULT_SUCCESS
        assert target.read_bytes() == new_exe
        assert launches and launches[0][0] == str(target)
        # Settings, packs and hotkey/volume/cooldown edits survive the exe swap.
        assert settings_file.read_bytes() == settings_before
        assert pack_file.read_bytes() == pack_before
        assert load_settings(portable).panic_hotkey == "Ctrl+Shift+F9"
        sound = PackStore(portable / "packs").load("arcade-classics").sounds[0]
        assert sound.hotkey == "Ctrl+Alt+B" and sound.enabled is False
        assert manager.update_result()["status"] == update_helper.RESULT_SUCCESS

    def test_portable_zip_without_havoc_exe_is_refused(self, tmp_path):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("README.md", b"readme")
        bad_zip = buf.getvalue()
        github = FakeGitHub()
        data, _payload = make_release("1.2.4", mode="portable", payload=bad_zip)
        serve(github, data)
        target = _write_app(tmp_path / "Portable" / "Havoc.exe", b"OLD")
        helper_calls: list[Path] = []
        manager = make_manager(
            tmp_path, github, payload=bad_zip, mode="portable", app_exe=target, helper_launcher=helper_calls.append
        )
        info = manager.check()
        archive = manager.download(info)
        with pytest.raises(UpdateError) as exc:
            manager.prepare_replacement(archive, info)
        assert exc.value.code == "package_incomplete"
        assert exc.value.message == FILE_INCOMPLETE
        assert helper_calls == []
        assert target.read_bytes() == b"OLD"

    def test_installer_failure_rolls_back_and_old_app_reports_it(self, tmp_path):
        target = _write_app(tmp_path / "app" / "Havoc.exe", b"OLD-1.2.0")
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        launches: list[bytes] = []
        results: list[dict] = []

        def launch_helper(config_path: Path) -> None:
            cfg = read_json(config_path)
            cfg["old_pid"] = 0

            def failing_installer(installer: str, args):
                return 5

            def fake_popen(cmd, **kwargs):
                launches.append(Path(cmd[0]).read_bytes())
                return _FakeProc(poll_rc=0)

            results.append(run_helper(cfg, run_installer=failing_installer, popen=fake_popen))

        manager = make_manager(
            tmp_path, github, payload=payload, app_exe=target, helper_launcher=launch_helper
        )
        info = manager.check()
        installer = manager.download(info)
        manager.install_with_rollback(installer, info)
        assert results[0]["status"] == update_helper.RESULT_ROLLED_BACK
        assert results[0]["reason"] == "installer_failed"
        assert results[0]["installer_exit"] == 5
        assert results[0]["restored"] is True
        assert target.read_bytes() == b"OLD-1.2.0"
        assert launches == [b"OLD-1.2.0"]
        # The old app starts again after rollback: no success marker, pending is dropped.
        assert manager.mark_started() is None
        assert not manager.success_marker.exists()
        assert not manager.pending_path.exists()
        assert manager.startup_rolled_back() is True
        assert manager.startup_rolled_back() is False

    def test_new_version_that_does_not_start_rolls_back(self, tmp_path):
        target = _write_app(tmp_path / "app" / "Havoc.exe", b"OLD-1.2.0")
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        launches: list[bytes] = []

        def launch_helper(config_path: Path) -> None:
            cfg = read_json(config_path)
            cfg["old_pid"] = 0
            cfg["timeout_s"] = 0.15

            def broken_installer(installer: str, args):
                target.write_bytes(b"BROKEN-1.2.4")
                return 0

            def fake_popen(cmd, **kwargs):
                content = Path(cmd[0]).read_bytes()
                launches.append(content)
                if content == b"BROKEN-1.2.4":
                    return _FakeProc(poll_rc=1)
                return _FakeProc(poll_rc=0)

            run_helper(cfg, run_installer=broken_installer, popen=fake_popen, sleeper=time.sleep)

        manager = make_manager(
            tmp_path, github, payload=payload, app_exe=target, helper_launcher=launch_helper
        )
        info = manager.check()
        installer = manager.download(info)
        manager.install_with_rollback(installer, info)
        assert target.read_bytes() == b"OLD-1.2.0"
        assert launches == [b"BROKEN-1.2.4", b"OLD-1.2.0"]
        result = manager.update_result()
        assert result["status"] == update_helper.RESULT_ROLLED_BACK
        assert result["reason"] == "new_version_not_started"
        old_manager = UpdateManager(tmp_path / "data", current_version="1.2.0", app_exe=target)
        assert old_manager.mark_started() is None
        assert not old_manager.success_marker.exists()

    def test_portable_replace_failure_rolls_back(self, tmp_path):
        portable = tmp_path / "Portable"
        target = _write_app(portable / "Havoc.exe", b"OLD-1.2.0")
        new_exe = b"MZ-NEW-PORTABLE" * 32
        github = FakeGitHub()
        data, payload = make_release("1.2.4", mode="portable", payload=_portable_zip(new_exe))
        serve(github, data)
        launches: list[bytes] = []
        results: list[dict] = []

        def launch_helper(config_path: Path) -> None:
            cfg = read_json(config_path)
            cfg["old_pid"] = 0
            cfg["timeout_s"] = 0.15

            def fake_popen(cmd, **kwargs):
                content = Path(cmd[0]).read_bytes()
                launches.append(content)
                if content == new_exe:
                    return _FakeProc(poll_rc=1)
                return _FakeProc(poll_rc=0)

            results.append(run_helper(cfg, popen=fake_popen, sleeper=time.sleep))

        manager = make_manager(
            tmp_path, github, payload=payload, mode="portable", app_exe=target, helper_launcher=launch_helper
        )
        info = manager.check()
        manager.install(info)
        assert results[0]["status"] == update_helper.RESULT_ROLLED_BACK
        assert results[0]["reason"] == "new_version_not_started"
        assert target.read_bytes() == b"OLD-1.2.0"
        assert launches == [new_exe, b"OLD-1.2.0"]

    def test_pending_update_is_only_confirmed_by_the_new_version(self, tmp_path):
        target = _write_app(tmp_path / "app" / "Havoc.exe", b"OLD-1.2.0")
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        manager = make_manager(tmp_path, github, payload=payload, app_exe=target, current="1.2.0")
        installer = tmp_path / "Havoc-Setup-1.2.4.exe"
        installer.write_bytes(payload)
        manager.prepare_rollback(installer, "1.2.4", old_pid=0)
        assert manager.pending_path.is_file() and manager.config_path.is_file()
        assert (manager.rollback_dir / "Havoc-1.2.0.exe").is_file()
        # Old app starts after a failed update: no success marker.
        assert manager.mark_started() is None
        assert not manager.success_marker.exists()
        assert not manager.pending_path.exists()
        # New version prepares and confirms.
        manager.prepare_rollback(installer, "1.2.4", old_pid=0)
        new_manager = UpdateManager(tmp_path / "data", current_version="1.2.4", app_exe=target)
        pending = new_manager.mark_started()
        assert pending is not None and pending["version"] == "1.2.4"
        assert new_manager.success_marker.is_file()
        assert not new_manager.pending_path.exists()
        assert new_manager._state["last_started_version"] == "1.2.4"

    def test_prepare_rollback_requires_app_exe_and_update_file(self, tmp_path):
        github = FakeGitHub()
        manager = make_manager(tmp_path, github, app_exe=None)
        installer = tmp_path / "setup.exe"
        installer.write_bytes(b"MZ")
        with pytest.raises(UpdateError) as exc:
            manager.prepare_rollback(installer, "1.2.4", old_pid=0)
        assert exc.value.code == "backup_failed"
        assert exc.value.message == APP_PATH_UNKNOWN
        target = _write_app(tmp_path / "app" / "Havoc.exe", b"OLD")
        manager2 = make_manager(tmp_path, github, app_exe=target)
        with pytest.raises(UpdateError) as exc2:
            manager2.prepare_rollback(tmp_path / "missing.exe", "1.2.4", old_pid=0)
        assert exc2.value.code == "installer_missing"
        assert exc2.value.message == FILE_INCOMPLETE

    def test_helper_launch_failure_is_reported_and_old_app_stays(self, tmp_path):
        target = _write_app(tmp_path / "app" / "Havoc.exe", b"OLD-1.2.0")
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)

        def bad_launcher(config_path: Path) -> None:
            raise OSError("no powershell")

        manager = make_manager(
            tmp_path, github, payload=payload, app_exe=target, helper_launcher=bad_launcher
        )
        info = manager.check()
        installer = manager.download(info)
        with pytest.raises(UpdateError) as exc:
            manager.install_with_rollback(installer, info)
        assert exc.value.code == "launch_failed"
        assert "no powershell" in exc.value.message
        assert target.read_bytes() == b"OLD-1.2.0"

    def test_sha256_mismatch_never_reaches_the_installer(self, tmp_path):
        target = _write_app(tmp_path / "app" / "Havoc.exe", b"OLD-1.2.0")
        github = FakeGitHub()
        data, payload = make_release("1.2.4")
        serve(github, data)
        helper_calls: list[Path] = []
        manager = make_manager(
            tmp_path,
            github,
            payload=b"X" * len(payload),
            app_exe=target,
            helper_launcher=helper_calls.append,
        )
        info = manager.check()
        with pytest.raises(UpdateError) as exc:
            manager.install(info)
        assert exc.value.code == "checksum_mismatch"
        assert helper_calls == []
        assert target.read_bytes() == b"OLD-1.2.0"

    def test_windows_helper_script_covers_install_replace_and_rollback(self):
        for needle in (
            "rolled_back",
            "installer_failed",
            "new_version_not_started",
            "replacement_exe",
            "Restore-Backup",
            "Start-Target",
            "Wait-Process -Id ([int]$cfg.old_pid)",
            "Stop-Process -Id $newProc.Id",
            "ConfigPath",
            "Write-Result",
            "$cfg.mode -eq 'replace'",
        ):
            assert needle in WINDOWS_HELPER_SCRIPT, needle

    def test_restart_args_and_env_helpers(self):
        args = restart_args_from_argv(
            ["Havoc.exe", "--no-audio", "--data-dir", "C:/Data", "--minimized", "--data-dir=D:/Other"]
        )
        assert args == ["--no-audio", "--data-dir", "C:/Data", "--data-dir=D:/Other"]
        cleaned = clean_restart_env({"_PYI_ARCHIVE_FILE": "x", "_MEIPASS2": "y", "PATH": "z"})
        assert cleaned == {"PATH": "z"}

    def test_helper_config_supports_both_modes(self, tmp_path):
        cfg = default_config(
            mode="replace",
            replacement_exe=tmp_path / "Havoc-1.2.4.exe",
            target_exe=tmp_path / "Havoc.exe",
            backup_exe=tmp_path / "Havoc-1.2.0.exe",
            restart_exe=tmp_path / "Havoc.exe",
            success_marker=tmp_path / "started.json",
            result=tmp_path / "result.json",
            version="1.2.4",
        )
        assert cfg["mode"] == "replace"
        assert cfg["replacement_exe"].endswith("Havoc-1.2.4.exe")
        assert cfg["installer"] == ""
        assert cfg["installer_args"] == ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]

    def test_update_cache_cleanup_is_bounded(self, tmp_path):
        target = _write_app(tmp_path / "app" / "Havoc.exe", b"OLD")
        manager = make_manager(tmp_path, FakeGitHub(), app_exe=target)
        updates = manager.update_dir
        updates.mkdir(parents=True, exist_ok=True)
        now = time.time()
        for i, age in enumerate((500, 300, 100)):
            p = updates / f"Havoc-Setup-1.2.{i}.exe"
            p.write_bytes(b"MZ")
            os.utime(p, (now - age, now - age))
        stale_tmp = updates / ".update_old.tmp"
        stale_tmp.write_bytes(b"x")
        os.utime(stale_tmp, (now - 7200, now - 7200))
        manager.rollback_dir.mkdir(parents=True, exist_ok=True)
        old_backup = manager.rollback_dir / "Havoc-1.0.0.exe"
        old_backup.write_bytes(b"old")
        os.utime(old_backup, (now - 8 * 86400, now - 8 * 86400))
        manager.result_path.write_text("{}", encoding="utf-8")
        os.utime(manager.result_path, (now - 31 * 86400, now - 31 * 86400))
        removed = manager.cleanup_update_cache(now=now)
        remaining = sorted(p.name for p in updates.glob("Havoc-Setup-*.exe"))
        assert len(remaining) == 2
        assert "Havoc-Setup-1.2.0.exe" not in remaining
        assert not stale_tmp.exists()
        assert not old_backup.exists()
        assert not manager.result_path.exists()
        assert "Havoc-Setup-1.2.0.exe" in removed
        # A pending update keeps its rollback backup, even when it is old.
        old_backup.write_bytes(b"old")
        os.utime(old_backup, (now - 8 * 86400, now - 8 * 86400))
        manager.pending_path.write_text('{"version":"1.2.4"}', encoding="utf-8")
        manager.cleanup_update_cache(now=now)
        assert old_backup.exists()


# --------------------------------------------------------------- packaging docs
class TestReleasePackaging:
    def test_installer_never_overwrites_user_packs_or_settings(self):
        iss = (REPO / "installer" / "havoc.iss").read_text(encoding="utf-8")
        assert '#define AppVersion "1.2.0"' in iss
        assert (
            'Source: "{#StageDir}\\data\\packs\\*"; DestDir: "{app}\\packs"; '
            "Flags: onlyifdoesntexist recursesubdirs createallsubdirs"
        ) in iss
        assert not any(
            line.strip().startswith("Source:") and "settings.json" in line for line in iss.splitlines()
        )
        assert "Flags: onlyifdoesntexist" in iss  # also protects the installed Vosk model

    def test_build_script_publishes_updates_and_assets(self):
        script = (REPO / "scripts" / "build_release.ps1").read_text(encoding="utf-8")
        assert "Automatic updates" in script
        # PowerShell would read "$version:" as a scoped variable name; use ${version}.
        assert "New in ${version}:" in script
        assert "$version:" not in script
        assert "Havoc-Setup-$version.exe" in script
        assert "Havoc-$version-portable.zip" in script
        workflow = (REPO / ".github" / "workflows" / "build-release.yml").read_text(encoding="utf-8")
        tags = workflow[workflow.index("tags:"):workflow.index("workflow_dispatch:")]
        assert '"v*"' in tags and "windows-latest" in workflow
