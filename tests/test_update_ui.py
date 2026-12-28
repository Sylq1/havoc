"""Offscreen Qt + context tests for the Havoc Free update UI and i18n strings."""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

import pytest

from conftest import FakeClock

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QGroupBox, QLabel  # noqa: E402

from havoc import __version__  # noqa: E402
from havoc.context import ContextEvent  # noqa: E402
from havoc.gui import main_window as mw  # noqa: E402
from havoc.i18n import LANGUAGES, set_language, tr  # noqa: E402
from havoc.i18n_data import TRANSLATIONS  # noqa: E402
from havoc.update_helper import RESULT_ROLLED_BACK, write_json_atomic  # noqa: E402
from havoc.update_history import UPDATE_HISTORY, update_history_text  # noqa: E402
from havoc.updater import UpdateInfo, UpdateManager  # noqa: E402

REPO = Path(__file__).resolve().parent.parent

UPDATE_KEYS = [
    "UPDATES",
    "Current version",
    "Havoc {version} Free",
    "Check for updates",
    "Update status",
    "Checking for updates…",
    "Update available: v{version}",
    "You are up to date (v{version}).",
    "Update check failed: {message}",
    "Havoc update available",
    "Version {version} is available (you have {current}).",
    "What's new",
    "Recent updates",
    "Later",
    "Download & install",
    "Downloading… {pct}%",
    "✓ Download verified. Installing the update and restarting Havoc…",
    "Update downloaded and verified. Havoc will close now, install the update and restart automatically.",
    "⚠ {message}",
    "The update server returned an incomplete response.",
    "The update file does not come from Sylq1/havoc.",
    "This release cannot be updated automatically. Download it from GitHub.",
    "The downloaded update failed the SHA-256 check.",
    "The update file is incomplete. Try again later.",
    "There is no update to download.",
    "The update could not be downloaded: {error}",
    "The update could not be saved. Check free disk space and folder permissions, then try again.",
    "The current version could not be backed up before installing the update.",
    "The update could not be started: {error}",
    "Automatic installation is only available on Windows.",
    "The update was rolled back to the previous version.",
    "Could not reach GitHub. Check your internet connection and try again.",
    "The running app path could not be determined for a safe update.",
]


def pump(qapp, cond=lambda: True, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        qapp.processEvents()
        if cond():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.01)


def pump_window(qapp, window, cond=lambda: True, timeout: float = 4.0) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        qapp.processEvents()
        window._tick()
        if cond():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.01)


@pytest.fixture
def window(ctx, qapp):
    win = mw.MainWindow(ctx)
    win.show()
    qapp.processEvents()
    yield win
    win._timer.stop()
    win._update_timer.stop()
    win._force_quit = True
    if win.update_dialog is not None:
        win.update_dialog.close()
    win.close()
    win.deleteLater()
    qapp.processEvents()


class FakeGitHub:
    def __init__(self) -> None:
        self.body: bytes = b"{}"
        self.error: Exception | None = None
        self.requests: list[str] = []

    def transport(self, url, headers=None):
        self.requests.append(url)
        if self.error is not None:
            raise self.error
        return self.body


def make_payload(tag: str = "new") -> bytes:
    return b"MZ-" + tag.encode() * 64


def serve_release(github: FakeGitHub, version: str = "1.2.4", payload: bytes | None = None) -> bytes:
    payload = make_payload() if payload is None else payload
    name = f"Havoc-Setup-{version}.exe"
    data = {
        "tag_name": f"v{version}",
        "name": f"Havoc {version}",
        "body": "• Faster soundboard\n• Bug fixes",
        "published_at": "2026-12-28T10:00:00Z",
        "draft": False,
        "prerelease": False,
        "assets": [
            {
                "name": name,
                "size": len(payload),
                "browser_download_url": f"https://github.com/Sylq1/havoc/releases/download/v{version}/{name}",
                "digest": "sha256:" + hashlib.sha256(payload).hexdigest(),
            }
        ],
    }
    github.body = json.dumps(data).encode("utf-8")
    return payload


def manager_for(
    tmp_path,
    github: FakeGitHub,
    payload: bytes | None = None,
    *,
    downloader=None,
    launcher=None,
    current: str = "1.2.0",
    clock=None,
    auto: bool = False,
    mode: str = "installer",
) -> UpdateManager:
    if downloader is None and payload is not None:
        data = payload

        def downloader(url, progress_cb=None):  # type: ignore[misc]
            if progress_cb is not None:
                progress_cb(len(data), len(data))
            return data

    return UpdateManager(
        tmp_path / "data",
        transport=github.transport,
        downloader=downloader,
        clock=clock or FakeClock(),
        current_version=current,
        mode=mode,
        auto_checks_enabled=auto,
        launcher=launcher,
    )


def info_only(version: str = "1.2.4", current: str = "1.2.0") -> UpdateInfo:
    return UpdateInfo(
        available=True,
        reason="update_available",
        version=version,
        tag=f"v{version}",
        current_version=current,
        asset_name=f"Havoc-Setup-{version}.exe",
        url=f"https://github.com/Sylq1/havoc/releases/download/v{version}/Havoc-Setup-{version}.exe",
        sha256="a" * 64,
        size_bytes=10,
        changelog="• Faster soundboard",
    )


class TestUpdateSettingsPage:
    def test_settings_page_shows_version_and_check_button(self, window):
        page = window.settings_page
        assert page.version_info_label.text() == f"Havoc {__version__} Free"
        assert page.check_update_btn.text() == "Check for updates"
        titles = [box.title() for box in page.findChildren(QGroupBox)]
        assert "UPDATES" in titles
        labels = [lbl.text() for lbl in page.findChildren(QLabel)]
        assert "Current version" in labels
        assert "Update status" in labels
        assert "Recent updates" in labels
        assert page.update_history_view.text() == update_history_text()
        assert page.update_history_view.text().splitlines()[0] == "1.2.0 — 2026-12-28"
        assert "1.0.0 — 2026-12-21" in page.update_history_view.text()

    def test_update_status_texts(self, window):
        page = window.settings_page
        page.set_update_status(info_only())
        assert page.update_status.text() == "Update available: v1.2.4"
        page.set_update_status(
            UpdateInfo(available=False, reason="up_to_date", version="1.2.0", current_version="1.2.0")
        )
        assert page.update_status.text() == "You are up to date (v1.2.0)."
        page.set_update_status(
            UpdateInfo(available=False, reason="error", message="boom", current_version="1.2.0")
        )
        assert page.update_status.text() == "Update check failed: boom"
        previous = page.update_status.text()
        page.set_update_status(UpdateInfo(available=False, reason="throttled", current_version="1.2.0"))
        assert page.update_status.text() == previous
        page.set_update_status(None)
        assert page.update_status.text() == "Checking for updates…"

    def test_manual_check_offers_update_and_waits_for_a_click(self, window, ctx, qapp, tmp_path):
        github = FakeGitHub()
        payload = serve_release(github, "1.2.4")
        launched: list[str] = []
        downloads: list[str] = []

        def downloader(url, progress_cb=None):
            downloads.append(url)
            return payload

        ctx.update_manager = manager_for(tmp_path, github, downloader=downloader, launcher=launched.append)
        window.go_to(mw.PAGE_SETTINGS)
        page = window.settings_page
        page.check_update_btn.click()
        assert page.update_status.text() == "Checking for updates…"
        assert pump_window(
            qapp, window, lambda: window.update_dialog is not None and window.update_banner.isVisible()
        )
        assert window.update_label.text() == "Update available: v1.2.4"
        assert page.update_status.text() == "Update available: v1.2.4"
        dlg = window.update_dialog
        assert dlg is not None and dlg.isVisible()
        assert dlg.heading.text() == "Version 1.2.4 is available (you have 1.2.0)."
        assert "Faster soundboard" in dlg.changelog.toPlainText()
        assert dlg.install_btn.text() == "Download & install"
        assert dlg.later_btn.text() == "Later"
        assert dlg.history_view.toPlainText() == update_history_text()
        assert dlg.history_view.toPlainText() == window.settings_page.update_history_view.text()
        assert "Recent updates" in [lbl.text() for lbl in dlg.findChildren(QLabel)]
        assert dlg.install_btn.isEnabled()
        # A manual check only offers the update; nothing is downloaded before a click.
        assert dlg._busy is False
        assert downloads == [] and launched == []
        dlg.later_btn.click()
        pump(qapp)
        assert not dlg.isVisible()

    def test_manual_check_up_to_date_hides_banner(self, window, ctx, qapp, tmp_path):
        github = FakeGitHub()
        serve_release(github, "1.2.0", make_payload("same"))
        ctx.update_manager = manager_for(tmp_path, github, payload=make_payload("same"), current="1.2.0")
        window.go_to(mw.PAGE_SETTINGS)
        window.settings_page.check_update_btn.click()
        assert pump_window(
            qapp, window, lambda: window.settings_page.update_status.text().startswith("You are up to date")
        )
        assert window.settings_page.update_status.text() == "You are up to date (v1.2.0)."
        assert not window.update_banner.isVisible()
        assert window.update_dialog is None

    def test_manual_check_error_is_shown_and_app_keeps_working(self, window, ctx, qapp, tmp_path):
        github = FakeGitHub()
        github.error = OSError("offline")
        ctx.update_manager = manager_for(tmp_path, github)
        window.go_to(mw.PAGE_SETTINGS)
        window.settings_page.check_update_btn.click()
        assert pump_window(
            qapp, window, lambda: window.settings_page.update_status.text().startswith("Update check failed:")
        )
        assert "Could not reach GitHub" in window.settings_page.update_status.text()
        assert not window.update_banner.isVisible()
        assert window.update_dialog is None
        window.go_to(mw.PAGE_SOUNDBOARD)
        pump(qapp)
        assert window.stack.currentIndex() == mw.PAGE_SOUNDBOARD
        assert window.isVisible()


class TestAutomaticUpdateFlow:
    def test_automatic_update_downloads_verifies_installs_and_shows_notice(self, window, ctx, qapp, tmp_path):
        github = FakeGitHub()
        payload = serve_release(github, "1.2.4")
        launched: list[str] = []
        ctx.update_manager = manager_for(
            tmp_path, github, payload=payload, launcher=lambda p: launched.append(str(p)), auto=True
        )
        ctx.startup_update_check()
        assert pump_window(qapp, window, lambda: len(launched) == 1)
        expected = str(ctx.update_manager.update_dir / "Havoc-Setup-1.2.4.exe")
        assert launched == [expected]
        assert Path(launched[0]).read_bytes() == payload
        assert hashlib.sha256(Path(launched[0]).read_bytes()).hexdigest() == hashlib.sha256(payload).hexdigest()
        assert window.update_banner.isVisible()
        assert window.update_label.text() == "Update available: v1.2.4"
        assert window.settings_page.update_status.text() == "Update available: v1.2.4"
        dlg = window.update_dialog
        assert dlg is not None
        assert "✓ Download verified" in dlg.status_label.text()
        assert ctx.update_info.automatic is True
        assert window.notice_banner.isVisible()
        assert "Havoc will close now" in window.notice_label.text()
        # With a real helper the window exits shortly after; a test launcher keeps it open.
        assert window.isVisible()

    def test_dialog_error_keeps_app_running_and_retry_succeeds(self, window, ctx, qapp, tmp_path):
        github = FakeGitHub()
        payload = serve_release(github, "1.2.4")
        state = {"fail": True}
        launched: list[str] = []

        def downloader(url, progress_cb=None):
            if state["fail"]:
                raise OSError("boom")
            return payload

        ctx.update_manager = manager_for(
            tmp_path, github, downloader=downloader, launcher=lambda p: launched.append(str(p))
        )
        info = ctx.update_manager.check()
        assert info.available is True
        dlg = window.open_update_dialog(info)
        assert dlg is not None
        pump(qapp)
        assert dlg.start_install() is True
        assert pump_window(qapp, window, lambda: "boom" in dlg.status_label.text())
        assert dlg.status_label.text().startswith("⚠ ")
        assert "The update could not be downloaded: boom" in dlg.status_label.text()
        assert dlg.install_btn.isEnabled() and dlg.later_btn.isEnabled()
        assert not dlg._busy
        assert launched == []
        assert window.isVisible()
        # Retry after the failure works without restarting the app.
        state["fail"] = False
        dlg.install_btn.click()
        assert pump_window(qapp, window, lambda: len(launched) == 1)
        assert Path(launched[0]).read_bytes() == payload
        assert dlg.status_label.text().startswith("✓ ")

    def test_auto_check_respects_enabled_flag_throttle_and_interval(self, window, ctx, qapp, tmp_path):
        github = FakeGitHub()
        serve_release(github, "1.2.4")
        clock = FakeClock()
        disabled = manager_for(tmp_path, github, clock=clock, auto=False)
        ctx.update_manager = disabled
        ctx.startup_update_check()
        pump(qapp)
        assert github.requests == []
        assert ctx._update_thread is None

        enabled = manager_for(tmp_path, github, clock=clock, auto=True)
        ctx.update_manager = enabled
        ctx.startup_update_check()
        assert ctx._update_thread is not None
        ctx._update_thread.join(timeout=2.0)
        assert pump_window(qapp, window, lambda: ctx.update_info is not None)
        assert len(github.requests) == 1
        assert ctx.update_info.automatic is True
        # Within six hours the background timer does nothing.
        ctx.startup_update_check()
        pump(qapp)
        assert len(github.requests) == 1
        clock.advance(6 * 3600)
        ctx.startup_update_check()
        ctx._update_thread.join(timeout=2.0)
        assert pump_window(qapp, window, lambda: len(github.requests) == 2)
        assert len(github.requests) == 2


class TestUpdateContextAndLanguage:
    def test_rollback_warning_is_emitted_once(self, window, ctx, qapp, tmp_path):
        before = "en"
        set_language("en")
        try:
            manager = manager_for(tmp_path, FakeGitHub())
            ctx.update_manager = manager
            write_json_atomic(
                manager.result_path,
                {
                    "status": RESULT_ROLLED_BACK,
                    "reason": "installer_failed",
                    "finished_at": "2026-12-28T10:00:00Z",
                },
            )
            ctx.drain_events()
            ctx.confirm_update_started()
            events = [e for e in ctx.drain_events() if e.kind == "warning"]
            assert len(events) == 1
            assert isinstance(events[0], ContextEvent)
            assert events[0].payload == "The update was rolled back to the previous version."
            ctx.confirm_update_started()
            assert [e for e in ctx.drain_events() if e.kind == "warning"] == []
        finally:
            set_language(before)

    def test_confirm_update_started_accepts_new_version(self, window, ctx, tmp_path):
        manager = manager_for(tmp_path, FakeGitHub(), current="1.2.0")
        ctx.update_manager = manager
        manager.pending_path.parent.mkdir(parents=True, exist_ok=True)
        manager.pending_path.write_text('{"version":"1.2.4"}', encoding="utf-8")
        # A new version is not what this manager reports, and it must not claim success.
        ctx.confirm_update_started()
        assert not manager.success_marker.exists()
        assert not manager.pending_path.exists()

    def test_update_texts_follow_language_switch(self, window, ctx, qapp):
        before = "en"
        set_language("en")
        try:
            window.go_to(mw.PAGE_SETTINGS)
            window._on_update_info(info_only())
            dlg = window.update_dialog
            assert dlg is not None
            pump(qapp)
            set_language("nl")
            window.retranslate()
            assert window.update_label.text() != "Update available: v1.2.4"
            assert window.update_label.text() == tr("Update available: v{version}", version="1.2.4")
            assert dlg.install_btn.text() == tr("Download & install")
            assert dlg.install_btn.text() != "Download & install"
            assert dlg.heading.text() == tr(
                "Version {version} is available (you have {current}).", version="1.2.4", current="1.2.0"
            )
            page = window.settings_page
            assert page.version_info_label.text() == tr("Havoc {version} Free", version=__version__)
            assert page.check_update_btn.text() == tr("Check for updates")
            assert page.update_status.text() == tr("Update available: v{version}", version="1.2.4")
            assert tr("Recent updates") == "Recente updates"
            assert any(lbl.text() == "Recente updates" for lbl in page.findChildren(QLabel))
            assert any(lbl.text() == "Recente updates" for lbl in dlg.findChildren(QLabel))
        finally:
            set_language(before)
            window.retranslate()
            if window.update_dialog is not None:
                window.update_dialog.close()
        pump(qapp)


class TestUpdateTranslations:
    def test_all_39_languages_have_every_update_string(self):
        assert len(LANGUAGES) == 39
        assert set(TRANSLATIONS) == set(LANGUAGES)
        english = TRANSLATIONS["en"]
        for key in UPDATE_KEYS:
            assert english[key] == key, key
        for lang in LANGUAGES:
            table = TRANSLATIONS[lang]
            for key in UPDATE_KEYS:
                assert key in table, f"missing in {lang}: {key}"
                value = table[key]
                assert isinstance(value, str) and value.strip(), f"empty in {lang}: {key}"
                en_placeholders = sorted(re.findall(r"\{[a-z]+\}", key))
                lang_placeholders = sorted(re.findall(r"\{[a-z]+\}", value))
                assert lang_placeholders == en_placeholders, f"placeholder mismatch in {lang}: {key}"
        translated = sum(
            1 for lang in LANGUAGES if TRANSLATIONS[lang]["Check for updates"] != "Check for updates"
        )
        assert translated >= 30
        assert TRANSLATIONS["nl"]["Check for updates"] == "Controleren op updates"
        assert TRANSLATIONS["de"]["Check for updates"] != "Check for updates"
        assert TRANSLATIONS["en"]["UPDATES"] == "UPDATES"
        assert TRANSLATIONS["en"]["Recent updates"] == "Recent updates"
        translated_recent = sum(
            1 for lang in LANGUAGES if TRANSLATIONS[lang]["Recent updates"] != "Recent updates"
        )
        assert translated_recent >= 30
        assert TRANSLATIONS["nl"]["Recent updates"] == "Recente updates"


class TestUpdateHistoryAndReadme:
    def test_history_has_versions_newest_first_with_short_single_lines(self):
        assert [entry.version for entry in UPDATE_HISTORY] == [
            "1.2.0", "1.1.2", "1.1.1", "1.1.0", "1.0.0"
        ]
        assert [entry.date for entry in UPDATE_HISTORY] == [
            "2026-12-28", "2026-12-22", "2026-12-22", "2026-12-22", "2026-12-21"
        ]
        for entry in UPDATE_HISTORY:
            assert entry.changes, entry.version
            for change in entry.changes:
                assert change and change.strip() == change and "\n" not in change
        text = update_history_text()
        positions = [text.index(f"{entry.version} — {entry.date}") for entry in UPDATE_HISTORY]
        assert positions == sorted(positions)
        for entry in UPDATE_HISTORY:
            for change in entry.changes:
                assert f"• {change}" in text

    def test_readme_updates_section_is_below_header_and_matches_app_list(self):
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        marker = "[**⬇ Download the latest release**](https://github.com/Sylq1/havoc/releases/latest)"
        assert marker in readme
        start = readme.index("## Updates\n")
        assert readme.index(marker) < start < readme.index("Havoc sits between")
        section = readme[start:].split("\n## ", 1)[0]
        assert "[CHANGELOG.md](CHANGELOG.md)" in section
        assert "Newest first" in section
        version_lines = re.findall(r"^- \*\*(\d+\.\d+\.\d+)\*\* — (\d{4}-\d{2}-\d{2})$", section, re.M)
        assert version_lines == [(entry.version, entry.date) for entry in UPDATE_HISTORY]
        change_lines = [line[4:] for line in section.splitlines() if line.startswith("  - ")]
        assert change_lines == [change for entry in UPDATE_HISTORY for change in entry.changes]
        # Every short line is complete on one source line (no wrapped or cut text).
        for line in section.splitlines():
            assert not line.rstrip().endswith(("…", "...")), line

    def test_readme_local_links_images_and_anchors_resolve(self):
        readme = (REPO / "README.md").read_text(encoding="utf-8")

        def slug(heading: str) -> str:
            text = heading.strip().lower()
            text = re.sub(r"[^\w\s-]", "", text)
            return re.sub(r"\s+", "-", text)

        headings = {slug(h) for h in re.findall(r"^#{1,6}\s+(.+?)\s*$", readme, re.M)}
        targets = re.findall(r"\]\(([^)\s]+)\)", readme)
        assert targets
        for target in targets:
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            if target.startswith("#"):
                assert target[1:] in headings, target
                continue
            path, _, anchor = target.partition("#")
            assert (REPO / path).exists(), target
            if anchor and path.endswith(".md"):
                other = (REPO / path).read_text(encoding="utf-8")
                other_headings = {
                    slug(h) for h in re.findall(r"^#{1,6}\s+(.+?)\s*$", other, re.M)
                }
                assert anchor in other_headings, target

    def test_tr_uses_active_language_for_update_strings(self):
        before = "en"
        set_language("en")
        try:
            assert tr("Check for updates") == "Check for updates"
            set_language("nl")
            assert tr("Check for updates") == "Controleren op updates"
            assert tr("Update available: v{version}", version="1.2.4") == TRANSLATIONS["nl"][
                "Update available: v{version}"
            ].format(version="1.2.4")
            assert tr("Havoc {version} Free", version="1.2.0") == TRANSLATIONS["nl"]["Havoc {version} Free"].format(
                version="1.2.0"
            )
        finally:
            set_language(before)
