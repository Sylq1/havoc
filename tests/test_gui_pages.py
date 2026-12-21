"""Offscreen Qt tests for the Settings, tray and hotkey-driven UI."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
import soundfile as sf
from conftest import make_samples

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QSignalSpy  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402


def pump(qapp, cond=lambda: True, timeout: float = 3.0) -> bool:
    """Process Qt events until *cond* is true or the timeout expires."""
    deadline = time.monotonic() + timeout
    while True:
        qapp.processEvents()
        if cond():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.01)


@pytest.fixture
def window(ctx, qapp):
    from havoc.gui.main_window import MainWindow

    win = MainWindow(ctx)
    win.show()
    qapp.processEvents()
    yield win
    win._timer.stop()
    win._force_quit = True
    win.close()
    win.deleteLater()
    qapp.processEvents()


class TestSettingsPage:
    def test_loads_current_settings(self, window, qapp):
        sp = window.settings_page
        assert sp.panic_edit.hotkey() == "Ctrl+Alt+M"
        assert sp.monitor_check.isChecked() is True
        assert sp.monitor_slider.value() == 80
        assert sp.monitor_value.text() == "80%"
        assert sp.hp_check.isChecked() and sp.hp_spin.value() == 80.0
        assert sp.denoise_check.isChecked() and sp.denoise_spin.value() == 12.0
        assert sp.gate_check.isChecked() and sp.gate_thr_spin.value() == -45.0
        assert sp.gate_rel_spin.value() == 150.0 and sp.gate_floor_spin.value() == -40.0
        assert sp.voice_gain_spin.value() == 0.0
        assert sp.blocksize_combo.currentData() == 240
        assert sp.loudness_check.isChecked() and sp.loudness_sens_spin.value() == 6.0
        assert sp.loudness_floor_spin.value() == -35.0 and sp.loudness_boost_spin.value() == 15.0
        assert sp.global_cd_spin.value() == pytest.approx(0.35)
        assert sp.scream_check.isChecked() and sp.scream_thr_spin.value() == -6.0
        assert sp.scream_hold_spin.value() == 120.0 and sp.scream_cd_spin.value() == 2.5
        assert sp.vosk_check.isChecked() is False  # ctx fixture disables Vosk
        assert sp.tray_check.isChecked() and sp.start_min_check.isChecked() is False
        assert sp.notif_check.isChecked() is True
        assert sp.data_dir_label.text() == str(window.ctx.data_dir)
        # Device combos are populated (or show a PortAudio error in the status label).
        assert sp.input_combo.count() >= 1 and sp.monitor_combo.count() >= 1
        assert sp.primary_combo.currentText() == "CABLE Input"
        assert "not installed" in sp.model_status_label.text()
        assert str(sp.model_path_label.text()).endswith("vosk-model-small-en-us-0.15")
        # Vosk disabled -> speech still loaded from ctx settings.
        assert sp.panic_status.text() != ""

    def test_save_applies_settings(self, window, ctx, fake_hotkeys, qapp):
        sp = window.settings_page
        sp.monitor_slider.setValue(50)
        assert sp.monitor_value.text() == "50%"
        sp.loudness_sens_spin.setValue(4.0)
        sp.global_cd_spin.setValue(0.5)
        sp.gate_check.setChecked(False)
        sp.scream_thr_spin.setValue(-9.5)
        sp.blocksize_combo.setCurrentIndex(sp.blocksize_combo.findData(480))
        sp.panic_edit.set_hotkey("Ctrl+Shift+P")
        sp.tray_check.setChecked(False)
        spy = QSignalSpy(sp.saved)
        sp.save_btn.click()
        qapp.processEvents()
        assert sp.save_label.text().startswith("✓ Settings saved")
        assert spy.count() == 1
        s = ctx.settings
        assert s.monitor_volume == pytest.approx(0.5)
        assert s.loudness_offset_db == 4.0
        assert s.global_cooldown_s == 0.5
        assert s.noise_gate_enabled is False
        assert s.scream_threshold_db == -9.5
        assert s.blocksize == 480
        assert s.panic_hotkey == "Ctrl+Shift+P"
        assert s.minimize_to_tray is False
        assert ctx.processor.gate is None and ctx.processor.blocksize == 480
        assert ctx.mixer.settings.global_cooldown_s == 0.5
        assert ctx.mixer.settings.loudness_offset_db == 4.0
        assert fake_hotkeys.start_calls[-1][0][0] == "Ctrl+Shift+P"
        from havoc.config import load_settings

        saved = load_settings(ctx.data_dir)
        assert saved.panic_hotkey == "Ctrl+Shift+P" and saved.blocksize == 480
        window._tick()
        assert "Ctrl+Shift+P" in window.panic_btn.text()
        res = ctx.hotkey_result
        assert res.registered[0] == "Ctrl+Shift+P"

    def test_invalid_panic_hotkey_refused(self, window, qapp):
        sp = window.settings_page
        sp.panic_edit.setText("Ctrl+Alt+Nope")
        assert sp.save() is False
        assert sp.save_label.text().startswith("⚠")
        assert window.ctx.settings.panic_hotkey == "Ctrl+Alt+M"

    def test_taken_hotkey_memory_and_forget(self, window, ctx, fake_hotkeys, qapp):
        fake_hotkeys.taken_reasons[0] = 1409
        ctx.apply_hotkeys()
        window._tick()
        sp = window.settings_page
        assert sp.taken_list.count() == 1
        assert "Ctrl+Alt+M" in sp.taken_list.item(0).text()
        assert "in use by another app or game" in sp.panic_status.text()
        assert sp.forget_taken_btn.isEnabled()
        assert "TAKEN" in window.badge_hotkeys.text()
        # The other app has released the key; forgetting re-registers it successfully.
        fake_hotkeys.taken_reasons.clear()
        sp.forget_taken_btn.click()
        qapp.processEvents()
        window._tick()
        assert ctx.hotkey_memory.taken() == []
        assert "None" in sp.taken_list.item(0).text()
        assert not sp.forget_taken_btn.isEnabled()
        assert "registered system-wide" in sp.panic_status.text()
        assert "TAKEN" not in window.badge_hotkeys.text()

    def test_download_model_button_with_fake_progress(self, window, ctx, qapp, monkeypatch):
        from havoc.gui import settings_page as sp_mod

        events = []

        def fake_download(models_dir, progress_cb=None):
            events.append(Path(models_dir))
            if progress_cb:
                progress_cb(0.5, "Downloading speech model... 20 / 40 MB")
                progress_cb(1.0, "Extracting speech model...")
            model_dir = Path(models_dir) / "vosk-model-small-en-us-0.15"
            (model_dir / "conf").mkdir(parents=True, exist_ok=True)
            return model_dir

        monkeypatch.setattr(sp_mod, "download_model", fake_download)
        sp = window.settings_page
        calls = []
        sp.save = lambda: calls.append(1) or True  # type: ignore[method-assign]
        sp.download_model_btn.click()
        assert pump(qapp, lambda: sp.model_status_label.text().startswith("✓"), timeout=3.0)
        assert events == [ctx.data_dir / "models"]
        assert sp.vosk_check.isChecked() is True
        assert calls == [1]
        assert sp.download_model_btn.isEnabled()
        assert sp.model_progress.isHidden()

    def test_download_model_error(self, window, qapp, monkeypatch):
        from havoc.gui import settings_page as sp_mod

        def failing(models_dir, progress_cb=None):
            raise RuntimeError("no internet")

        monkeypatch.setattr(sp_mod, "download_model", failing)
        sp = window.settings_page
        sp.download_model_btn.click()
        assert pump(qapp, lambda: "no internet" in sp.model_progress_label.text())
        assert sp.download_model_btn.isEnabled()

    def test_fallback_notice_visible_in_settings_and_window(self, ctx, qapp):
        from havoc.gui.main_window import MainWindow

        ctx.fallback_notice = "C:\\Program Files\\Havoc is not writable (no permission). Havoc stores settings in C:\\Users\\Example\\AppData\\Roaming\\Havoc instead."
        win = MainWindow(ctx)
        try:
            labels = [w.text() for w in win.settings_page.findChildren(__import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel)]
            assert any("is not writable" in t and "AppData" in t for t in labels)
            assert not win.fallback_banner.isHidden()
        finally:
            win._timer.stop()
            win._force_quit = True
            win.close()
            win.deleteLater()
            qapp.processEvents()

    def test_reset_defaults_loads_but_requires_save(self, window, ctx, qapp):
        sp = window.settings_page
        sp.global_cd_spin.setValue(2.0)
        sp._reset_defaults()
        assert sp.global_cd_spin.value() == pytest.approx(0.35)
        assert sp.save_label.text().startswith("Defaults loaded")
        assert ctx.settings.global_cooldown_s == pytest.approx(0.35)


class TestHotkeyDrivenUiAndTray:
    def test_global_hotkey_press_updates_ui(self, window, ctx, fake_hotkeys, qapp):
        fake_hotkeys.press(1)
        window._tick()
        assert window.dashboard_page.table.rowCount() == 1
        assert "Hotkey" in window.dashboard_page.table.item(0, 2).text()
        assert window.soundboard_page.grid._cards["vine-boom"].property("playing") == "true"
        fake_hotkeys.press(0)  # panic hotkey
        window._tick()
        assert ctx.panic_active() and window.panic_btn.isChecked()

    def test_tray_menu_actions(self, window, ctx, qapp, monkeypatch):
        from havoc.gui.tray import HavocTray

        notes = []
        tray = HavocTray(window, ctx)
        tray.notify = lambda title, text, msecs=5000: notes.append((title, text))  # type: ignore[method-assign]
        window.tray = tray
        window.hide()
        tray.show_action.trigger()
        qapp.processEvents()
        assert window.isVisible()
        tray.panic_action.trigger()
        window._tick()
        assert ctx.panic_active() is True
        assert tray.panic_action.isChecked()
        ctx.set_panic(False)
        window._tick()
        assert tray.panic_action.isChecked() is False
        tray.notify("Title", "Text")
        assert notes == [("Title", "Text")]
        ctx.settings.show_notifications = False
        tray.showMessage = lambda *a, **k: notes.append(("shown", a))  # type: ignore[method-assign]
        HavocTray.notify(tray, "x", "y")
        assert len(notes) == 1  # suppressed when notifications are disabled
        window.tray = None

    def test_close_minimises_to_tray_then_force_quit(self, ctx, qapp):
        from havoc.gui.main_window import MainWindow
        from havoc.gui.tray import HavocTray

        win = MainWindow(ctx)
        tray = HavocTray(win, ctx)
        notes = []
        tray.notify = lambda title, text, msecs=5000: notes.append((title, text))  # type: ignore[method-assign]
        win.tray = tray
        win.show()
        qapp.processEvents()
        win.close()  # window close -> hide to tray
        qapp.processEvents()
        assert win.isHidden()
        assert len(notes) == 1 and "Minimised to the tray" in notes[0][1]
        win.show()
        win.close()  # second close does not repeat the notification
        assert len(notes) == 1
        win.force_quit()
        qapp.processEvents()
        assert win._force_quit is True

    def test_close_without_tray_closes_window(self, window, qapp):
        window._force_quit = False
        window.close()
        qapp.processEvents()
        assert not window.isVisible()
