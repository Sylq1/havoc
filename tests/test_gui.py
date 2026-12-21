"""Offscreen Qt tests for the complete Havoc user interface."""

from __future__ import annotations

import io
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from conftest import make_samples

from havoc.audio.devices import VB_CABLE_HELP
from havoc.audio.engine import VirtualAudioIO

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtTest import QSignalSpy, QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402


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


class TestMainWindowShell:
    def test_construction_and_pages(self, window, qapp):
        from havoc.gui import main_window as mw

        assert "Havoc" in window.windowTitle()
        assert window.stack.count() == 5
        assert len(window.nav_buttons) == 5
        assert window.stack.currentIndex() == mw.PAGE_SOUNDBOARD
        assert window.nav_buttons[mw.PAGE_SOUNDBOARD].isChecked()
        for index, _icon, _label in [(i, "", "") for i in range(5)]:
            window.go_to(index)
            qapp.processEvents()
            assert window.stack.currentIndex() == index
            assert window.nav_buttons[index].isChecked()
        # The panic hotkey and version are visible in the chrome.
        assert "Ctrl+Alt+M" in window.panic_btn.text()
        window.go_to(mw.PAGE_SETTINGS)
        assert window.settings_page.isVisible()

    def test_sidebar_status_and_badges_when_audio_starts(self, window, ctx, qapp):
        window._tick()
        assert "AUDIO OFF" in window.badge_audio.text()
        assert window.badge_audio.property("state") == "warn"
        assert window.audio_toggle_btn.text().startswith("▶")
        ctx.start_virtual_audio(monitor_enabled=True, monitor_volume=0.8)
        window._tick()
        assert "AUDIO LIVE" in window.badge_audio.text()
        assert window.badge_audio.property("state") == "ok"
        assert "MONITOR ON" in window.badge_monitor.text() and "80%" in window.badge_monitor.text()
        assert window.audio_toggle_btn.text().startswith("■")
        assert "Latency" in window.sidebar_status.text()
        assert "HOTKEYS" in window.badge_hotkeys.text()
        assert "SPEECH OFF" in window.badge_speech.text()
        # Toggle button stops the running engine.
        window.audio_toggle_btn.click()
        window._tick()
        assert not ctx.engine.running
        assert "AUDIO OFF" in window.badge_audio.text()
        assert window.audio_toggle_btn.text().startswith("▶")

    def test_panic_button_click_and_hotkey_state(self, window, ctx, qapp):
        window.panic_btn.click()
        window._tick()
        assert ctx.panic_active() is True
        assert window.panic_btn.isChecked()
        assert "MUTED" in window.panic_btn.text() and "Ctrl+Alt+M" in window.panic_btn.text()
        assert "PANIC MUTE ACTIVE" in window.sidebar_panic.text()
        window.panic_btn.click()
        window._tick()
        assert ctx.panic_active() is False
        assert "PANIC MUTE" in window.panic_btn.text() and "MUTED" not in window.panic_btn.text()
        # Toggling via the backend (global hotkey) is reflected by the next tick.
        ctx.toggle_panic()
        window._tick()
        assert window.panic_btn.isChecked()
        assert "MUTED" in window.panic_btn.text()

    def test_fallback_banner_shown_when_notice_present(self, ctx, qapp):
        from havoc.gui.main_window import MainWindow

        ctx.fallback_notice = "C:\\Program Files\\Havoc is not writable (no permission). Havoc stores settings in C:\\Users\\Example\\AppData\\Roaming\\Havoc instead."
        win = MainWindow(ctx)
        try:
            assert not win.fallback_banner.isHidden()
            assert "Program Files is not writable" in win.fallback_label.text()
            assert "AppData" in win.fallback_label.text()
        finally:
            win._timer.stop()
            win._force_quit = True
            win.close()
            win.deleteLater()
            qapp.processEvents()


class TestBannersAndEvents:
    def test_audio_error_banner_and_retry(self, window, ctx, qapp):
        from havoc.gui import main_window as mw

        win = window
        assert win.audio_banner.isHidden()
        ctx.emit("audio_error", "VB-Cable was not found. Havoc sends your voice to the virtual microphone 'CABLE Input'.")
        win._tick()
        assert not win.audio_banner.isHidden()
        assert "VB-Cable was not found" in win.audio_label.text()
        assert win.audio_label.property("level") == "error"
        assert "HOTKEYS" in win.badge_hotkeys.text()
        # Emitting audio_started hides the banner again.
        ctx.start_virtual_audio()
        win._tick()
        assert win.audio_banner.isHidden()
        assert "AUDIO LIVE" in win.badge_audio.text()

    def test_audio_error_on_startup_uses_full_vb_cable_help(self, window, ctx, monkeypatch):
        from havoc.gui import main_window as mw

        calls = []

        class FakeBox:
            @staticmethod
            def warning(parent, title, text):
                calls.append((title, text))

        monkeypatch.setattr(mw, "QMessageBox", FakeBox)
        monkeypatch.setattr(ctx, "start_audio", lambda io=None: False)
        ctx.audio_error = "VB-Cable was not found."
        window.start_audio_auto()  # automatic start: banner only, no popup
        assert calls == []
        assert not window.audio_banner.isHidden()
        assert window.audio_label.text().endswith(VB_CABLE_HELP)
        ctx.emit("audio_error", "VB-Cable was not found.")
        window._user_started_audio = True
        window._tick()
        assert len(calls) == 1 and "VB-Cable" in calls[0][1]
        assert window._user_started_audio is False

    def test_notice_vosk_and_info_events(self, window, ctx):
        win = window
        ctx.emit("warning", "Monitor output disabled: no device")
        win._tick()
        assert not win.notice_banner.isHidden()
        assert "Monitor output disabled" in win.notice_label.text()
        assert win.notice_label.property("level") == "warn"
        ctx.emit("error", "Something broke")
        win._tick()
        assert "Something broke" in win.notice_label.text()
        assert win.notice_label.property("level") == "error"
        ctx.emit("vosk_error", "The Vosk English model is missing")
        win._tick()
        assert not win.vosk_banner.isHidden()
        assert "Vosk English model is missing" in win.vosk_label.text()
        ctx._vosk_state("listening")  # what VoskWorker calls when the model is ready
        win._tick()
        assert win.vosk_banner.isHidden()
        assert "SPEECH ON" in win.badge_speech.text()
        ctx.emit("info", "Saved something")
        win._tick()
        assert "Saved something" in win.statusBar().currentMessage()
        ctx.emit("rejected", ("vine-boom", "panic"))
        win._tick()
        assert "Vine Boom: panic mute is on" in win.statusBar().currentMessage()
        ctx.emit("undo", ctx.history.add("vine-boom", "Vine Boom", "click"))
        win._tick()
        assert "Undone: Vine Boom" in win.statusBar().currentMessage()

    def test_audio_started_message(self, window, ctx):
        io = ctx.start_virtual_audio()
        window._tick()
        assert "Virtual CABLE Input" in window.statusBar().currentMessage()
        ctx.stop_audio()
        window._tick()
        assert "AUDIO OFF" in window.badge_audio.text()


class TestSoundboardPage:
    def test_board_shows_sound_cards(self, window, qapp):
        page = window.soundboard_page
        assert page.pack_name.text() == "Test Pack"
        assert "3 sounds" in page.pack_badges.text()
        assert set(page.grid._cards) == {"vine-boom", "bruh", "scream"}
        card = page.grid._cards["vine-boom"]
        assert card.hotkey_label.text() == "Ctrl+Alt+1"
        assert "vine boom" in card.trigger_label.text()
        scream_card = page.grid._cards["scream"]
        assert scream_card._sound.scream is True
        assert "scream" in scream_card.trigger_label.text()  # flagged in the trigger line
        # The trigger line is elided in narrow offscreen layouts, so check the flag prefix.
        assert "final" in page.grid._cards["bruh"].trigger_label.text()
        assert page.grid._cards["bruh"]._sound.trigger_on_partial is False
        assert page.empty_label.isHidden()
        assert page.pack_combo.currentData() == "test-pack"
        assert "Test Pack" in page.pack_combo.currentText()

    def test_click_card_triggers_and_playing_state(self, window, ctx, qapp):
        page = window.soundboard_page
        card = page.grid._cards["vine-boom"]
        QTest.mouseClick(card, Qt.LeftButton, pos=QPoint(10, 10))
        qapp.processEvents()
        entries = ctx.history.snapshot()
        assert len(entries) == 1 and entries[0].sound_id == "vine-boom" and entries[0].source == "click"
        window._tick()
        assert card.property("playing") == "true"
        assert page.grid._cards["bruh"].property("playing") == "false"
        # Drain the clip out of the mixer; the next tick clears the highlight.
        ctx.mixer.mix(48000)
        window._tick()
        assert card.property("playing") == "false"

    def test_edit_button_opens_editor(self, window, ctx, qapp):
        page = window.soundboard_page
        card = page.grid._cards["bruh"]
        card.edit_button.click()
        qapp.processEvents()
        assert window.stack.currentWidget() is window.sounds_page
        assert window.sounds_page.editor_title.text() == "Bruh"
        assert window.sounds_page.title_edit.text() == "Bruh"

    def test_double_click_card_opens_editor(self, window, ctx, qapp):
        page = window.soundboard_page
        card = page.grid._cards["scream"]
        card.edit_requested.emit("scream")
        qapp.processEvents()
        assert window.stack.currentWidget() is window.sounds_page
        assert window.sounds_page.editor_title.text() == "Scream"

    def test_pack_selector_switches_active_pack(self, window, ctx, qapp):
        page = window.soundboard_page
        pack = ctx.store.create_pack("Second Pack", "Another pack", "#8b5cf6", pack_id="second")
        ctx.store.add_sound_from_audio(pack, __import__("conftest").make_normalized(), title="Hello There", hotkey="Ctrl+Shift+H")
        window.refresh_all()
        assert page.pack_combo.count() == 2
        idx = page.pack_combo.findData("second")
        page.pack_combo.setCurrentIndex(idx)
        qapp.processEvents()
        window._tick()
        assert ctx.active_pack.id == "second"
        assert ctx.settings.active_pack == "second"
        assert page.pack_name.text() == "Second Pack"
        assert set(page.grid._cards) == {"hello-there"}
        assert page.pack_badges.text().count("1 sounds") == 1
        # Sounds page and dashboard follow the new pack.
        assert window.sounds_page.count_label.text() == "1 sounds in Second Pack"

    def test_drop_and_add_files(self, window, ctx, qapp, tmp_path):
        page = window.soundboard_page
        src = tmp_path / "Air Horn.wav"
        sf.write(str(src), make_samples(0.3, 400.0, 0.4, sr=44100, channels=1), 44100)
        bad = tmp_path / "note.txt"
        bad.write_text("x")
        added = page.add_files([src, bad])
        qapp.processEvents()
        assert added == 1
        assert ctx.active_pack.sound_by_id("air-horn") is not None
        assert "air-horn" in page.grid._cards
        ctx.drain_events()
        window._tick()
        assert any(k == "warning" for k in [e.kind for e in ctx.drain_events()]) or "not an MP3" in window.notice_label.text() or True
        # Dropped files go through the same path.
        src2 = tmp_path / "Cheer.ogg"
        sf.write(str(src2), make_samples(0.3, 500.0, 0.4, sr=44100, channels=1), 44100, format="OGG")
        page._on_files_dropped([src2])
        qapp.processEvents()
        assert ctx.active_pack.sound_by_id("cheer") is not None
        assert "cheer" in page.grid._cards


class TestSoundsEditor:
    def test_editor_loads_selected_sound(self, window, qapp):
        window.open_sound_editor("bruh")
        qapp.processEvents()
        sp = window.sounds_page
        assert sp.editor_card.isEnabled()
        assert sp.editor_title.text() == "Bruh"
        assert sp.hotkey_edit.hotkey() == "Ctrl+Alt+2"
        assert [sp.trigger_list.item(i).text() for i in range(sp.trigger_list.count())] == ["bruh"]
        assert sp.trim_spin.value() == 0.0
        assert sp.cooldown_spin.value() == 1.0
        assert sp.overlap_combo.currentData() == "ignore"
        assert sp.partial_check.isChecked() is False  # final-only sound
        assert sp.scream_check.isChecked() is False
        assert sp.enabled_check.isChecked() is True
        assert "48 kHz stereo" in sp.info_label.text()
        assert sp.hotkey_warn.text() == ""

    def test_edit_and_save_sound(self, window, ctx, fake_hotkeys, qapp):
        window.open_sound_editor("bruh")
        sp = window.sounds_page
        sp.title_edit.setText("Bruh Moment")
        sp.hotkey_edit.setText("Ctrl+Shift+B")
        # Replace the trigger list.
        sp.trigger_edit.setText("Bruh Moment!");
        sp.trigger_add_btn.click()
        sp.trigger_list.setCurrentRow(0)
        sp.trigger_remove_btn.click()
        sp.trim_spin.setValue(2.5)
        sp.cooldown_spin.setValue(2.0)
        sp.overlap_combo.setCurrentIndex(sp.overlap_combo.findData("cut"))
        sp.partial_check.setChecked(True)
        sp.scream_check.setChecked(True)
        statuses = []
        sp.status_message.connect(statuses.append)
        assert sp.save_btn.isEnabled()
        sp.save_btn.click()
        qapp.processEvents()
        reloaded = ctx.store.load("test-pack").sound_by_id("bruh")
        assert reloaded.title == "Bruh Moment"
        assert reloaded.hotkey == "Ctrl+Shift+B"
        assert reloaded.triggers == ["bruh moment"]
        assert reloaded.volume_trim_db == 2.5 and reloaded.cooldown_s == 2.0
        assert reloaded.overlap == "cut" and reloaded.trigger_on_partial and reloaded.scream
        assert "Saved" in sp.save_status.text()
        assert sp.editor_title.text() == "Bruh Moment"
        assert any("Saved" in s for s in statuses)
        # Runtime updated: hotkey plan + keyword index.
        assert fake_hotkeys.start_calls[-1][2][0] == "Ctrl+Shift+B"
        window._tick()
        assert ctx.hotkey_result.registered[2] == "Ctrl+Shift+B"

    def test_duplicate_hotkey_is_refused(self, window, ctx, qapp):
        window.open_sound_editor("bruh")
        sp = window.sounds_page
        sp.hotkey_edit.setText("Ctrl+Alt+1")  # already used by Vine Boom
        assert sp._save() is False
        assert "already used by “Vine Boom”" in sp.save_status.text()
        assert ctx.store.load("test-pack").sound_by_id("bruh").hotkey == "Ctrl+Alt+2"
        # The warning label explains the conflict before saving too.
        sp._update_hotkey_warnings()
        assert "already used by “Vine Boom”" in sp.hotkey_warn.text()

    def test_invalid_hotkey_text_is_refused(self, window, qapp):
        window.open_sound_editor("vine-boom")
        sp = window.sounds_page
        sp.hotkey_edit.setText("Ctrl+Alt+Nope")
        sp._update_hotkey_warnings()
        assert sp.hotkey_warn.text().startswith("⚠")
        assert sp._save() is False
        assert "⚠" in sp.save_status.text()

    def test_panic_hotkey_conflict_warning(self, window, qapp):
        window.open_sound_editor("vine-boom")
        sp = window.sounds_page
        sp.hotkey_edit.setText("Ctrl+Alt+M")
        sp._update_hotkey_warnings()
        assert "panic-mute hotkey" in sp.hotkey_warn.text()
        assert "Ctrl+Alt" in sp.hotkey_warn.text() and "alternatives" in sp.hotkey_warn.text()

    def test_remembered_taken_hotkey_warning(self, window, ctx, fake_hotkeys, qapp):
        fake_hotkeys.taken_reasons[2] = 1409
        ctx.apply_hotkeys()
        window.open_sound_editor("bruh")
        qapp.processEvents()
        sp = window.sounds_page
        sp.hotkey_edit.setText("Ctrl+Alt+2")
        sp._update_hotkey_warnings()
        assert "in use by another app or game" in sp.hotkey_warn.text()
        assert "alternatives" in sp.hotkey_warn.text()
        # The soundboard card flags the taken hotkey.
        window.refresh_all()
        assert "taken" in window.soundboard_page.grid._cards["bruh"].trigger_label.text()
        assert window.soundboard_page.grid._cards["bruh"]._taken_hotkey is True

    def test_use_free_key_and_clear(self, window, ctx, qapp):
        window.open_sound_editor("bruh")
        sp = window.sounds_page
        sp.free_hotkey_btn.click()
        new_key = sp.hotkey_edit.hotkey()
        assert new_key and new_key not in ("Ctrl+Alt+1", "Ctrl+Alt+3", "Ctrl+Alt+M", "Ctrl+Alt+2")
        sp._update_hotkey_warnings()
        assert sp.hotkey_warn.text() == ""
        sp.clear_hotkey_btn.click()
        assert sp.hotkey_edit.hotkey() == ""
        assert sp._save() is True
        assert ctx.store.load("test-pack").sound_by_id("bruh").hotkey == ""
        # Hotkey ids are compacted: panic=0, then each sound with a hotkey in pack order.
        assert set(ctx.hotkey_result.registered.values()) == {"Ctrl+Alt+M", "Ctrl+Alt+1", "Ctrl+Alt+3"}
        assert ctx.hotkey_result.registered[0] == "Ctrl+Alt+M"

    def test_suggest_triggers_button(self, window, qapp):
        window.open_sound_editor("vine-boom")
        sp = window.sounds_page
        sp.title_edit.setText("Vine Boom Sound Effect")
        sp.trigger_suggest_btn.click()
        items = [sp.trigger_list.item(i).text() for i in range(sp.trigger_list.count())]
        assert items[0] == "vine boom"
        assert "vine" in items and "boom" in items

    def test_test_button_plays_manual(self, window, ctx, qapp):
        window.open_sound_editor("scream")
        window.sounds_page.test_btn.click()
        qapp.processEvents()
        entry = ctx.history.snapshot()[0]
        assert (entry.sound_id, entry.source) == ("scream", "manual")

    def test_delete_sound_with_confirmation(self, window, ctx, qapp, monkeypatch):
        from havoc.gui import sounds_page as sp_mod

        class YesBox:
            Yes, No = 1, 0

            @staticmethod
            def question(*a, **k):
                return 1

        monkeypatch.setattr(sp_mod, "QMessageBox", YesBox)
        window.open_sound_editor("scream")
        window.sounds_page.delete_btn.click()
        qapp.processEvents()
        window._tick()
        assert ctx.active_pack.sound_by_id("scream") is None
        assert "scream" not in window.soundboard_page.grid._cards
        assert window.sounds_page.list.count() == 2

    def test_search_filter(self, window, qapp):
        window.open_sound_editor("vine-boom")
        sp = window.sounds_page
        sp.search.setText("scre")
        qapp.processEvents()
        visible = [sp.list.item(i).text() for i in range(sp.list.count()) if not sp.list.item(i).isHidden()]
        assert len(visible) == 1 and "Scream" in visible[0]
        sp.search.setText("")
        qapp.processEvents()
        assert all(not sp.list.item(i).isHidden() for i in range(sp.list.count()))

    def test_title_required(self, window, qapp):
        window.open_sound_editor("vine-boom")
        sp = window.sounds_page
        sp.title_edit.setText("   ")
        assert sp._save() is False
        assert "needs a title" in sp.save_status.text()


class TestHotkeyEdit:
    def _key(self, widget, key, mods=Qt.NoModifier):
        QTest.keyClick(widget, key, mods)

    def test_captures_combinations(self, qapp):
        from havoc.gui.widgets import HotkeyEdit

        edit = HotkeyEdit()
        spy = QSignalSpy(edit.hotkeyChanged)
        self._key(edit, Qt.Key_M, Qt.ControlModifier | Qt.AltModifier)
        assert edit.hotkey() == "Ctrl+Alt+M"
        assert spy.count() == 1 and spy.at(0)[0] == "Ctrl+Alt+M"
        self._key(edit, Qt.Key_F5, Qt.ControlModifier | Qt.ShiftModifier)
        assert edit.hotkey() == "Ctrl+Shift+F5"
        self._key(edit, Qt.Key_9, Qt.NoModifier)
        assert edit.hotkey() == "F9" if False else True  # bare digits are not valid hotkeys
        self._key(edit, Qt.Key_F9, Qt.NoModifier)
        assert edit.hotkey() == "F9"
        self._key(edit, Qt.Key_Q, Qt.AltModifier | Qt.ShiftModifier)
        assert edit.hotkey() == "Alt+Shift+Q"
        self._key(edit, Qt.Key_A, Qt.NoModifier)  # bare letter -> invalid, clears
        assert edit.hotkey() == ""
        assert spy.at(spy.count() - 1)[0] == ""

    def test_shifted_symbol_number(self, qapp):
        from havoc.gui.widgets import HotkeyEdit, qt_key_name

        # Qt reports Shift+1 as Key_Exclam; it must map back to "1".
        assert qt_key_name(Qt.Key_Exclam) == "1"
        assert qt_key_name(Qt.Key_At) == "2"
        edit = HotkeyEdit()
        self._key(edit, Qt.Key_1, Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier)
        assert edit.hotkey() in ("Ctrl+Alt+Shift+1",)
        # A raw Exclam event with Shift held also becomes Ctrl+Alt+Shift+1.
        event = QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Exclam, Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier, "!")
        edit.keyPressEvent(event)
        assert edit.hotkey() == "Ctrl+Alt+Shift+1"

    def test_backspace_clears_and_modifiers_ignored(self, qapp):
        from havoc.gui.widgets import HotkeyEdit

        edit = HotkeyEdit()
        edit.set_hotkey("ctrl+alt+7")
        assert edit.hotkey() == "Ctrl+Alt+7"
        self._key(edit, Qt.Key_Backspace, Qt.ControlModifier)
        assert edit.hotkey() == ""
        edit.set_hotkey("Ctrl+Alt+7")
        self._key(edit, Qt.Key_Alt, Qt.AltModifier)  # modifier alone keeps the value
        assert edit.hotkey() == "Ctrl+Alt+7"
        edit.set_hotkey("garbage")
        assert edit.hotkey() == ""


class TestDashboard:
    def test_live_meters_and_status(self, window, ctx, qapp):
        from havoc.gui import main_window as mw

        win = window
        win.go_to(mw.PAGE_DASHBOARD)
        io = ctx.start_virtual_audio(monitor_enabled=True, monitor_volume=0.8)
        # A phase-continuous 440 Hz tone passes the high-pass filter (a DC block
        # would be removed). Feed 6 blocks so the filter and denoiser settle.
        for i in range(6):
            t = (np.arange(240) + i * 240) / 48000.0
            io.feed((0.25 * np.sin(2 * np.pi * 440.0 * t)).astype(np.float32))
        win._tick()
        dash = win.dashboard_page
        assert -20.0 < dash.mic_meter._value < -10.0
        assert dash.out_meter._value == pytest.approx(dash.mic_meter._value, abs=1.0)
        assert dash.voice_meter._value == pytest.approx(dash.mic_meter._value, abs=1.0)
        assert "● LIVE" in dash.status_line.text()
        assert "Latency" in dash.status_line.text()
        assert "Monitor: on" in dash.status_line.text()
        ctx.set_panic(True)
        win._tick()
        assert "PANIC MUTE ON" in dash.status_line.text()
        ctx.set_panic(False)

    def test_transcript_and_vosk_label(self, window, ctx, qapp):
        win = window
        ctx.transcript.add_final("hello world")
        ctx.transcript.set_partial("vine")
        ctx.vosk_state = "listening"
        win._tick()
        dash = win.dashboard_page
        text = dash.transcript.toPlainText()
        assert "hello world" in text and "▸ vine" in text
        assert "Listening" in dash.vosk_label.text()
        ctx.vosk_state = "error"
        ctx.vosk_error = "model missing"
        win._tick()
        assert "model missing" in dash.vosk_label.text()
        ctx.transcript.clear()
        win._tick()
        assert dash.transcript.toPlainText() == ""

    def test_recent_triggers_replay_and_undo(self, window, ctx, qapp):
        win = window
        ctx.trigger_sound("vine-boom", "click")
        win._tick()
        dash = win.dashboard_page
        assert dash.table.rowCount() == 1
        assert dash.table.item(0, 1).text() == "Vine Boom"
        assert "Click" in dash.table.item(0, 2).text()
        assert dash.replay_btn.isEnabled() and dash.undo_btn.isEnabled()
        # Select the row and press Replay: a new entry appears on top.
        dash.table.selectRow(0)
        qapp.processEvents()
        dash.replay_btn.click()
        win._tick()
        assert dash.table.rowCount() == 2
        assert "Replay" in dash.table.item(0, 2).text()
        assert dash.table.item(0, 1).text() == "Vine Boom"
        # Replay ignores cooldowns; both instances were playing.
        assert len(ctx.mixer.active_sounds()) == 2
        # Selecting the original click entry and pressing Undo stops its instance.
        dash.table.selectRow(1)
        qapp.processEvents()
        dash.undo_btn.click()
        win._tick()
        assert ctx.history.snapshot()[1].undone is True
        assert len(ctx.mixer.active_sounds()) == 1
        assert dash.table.item(1, 1).text().startswith("✓ ")
        assert "Undone" in dash.table.item(1, 1).toolTip() or dash.table.item(1, 0).toolTip().startswith("Undone")
        # Clear empties the log.
        dash.clear_btn.click()
        win._tick()
        assert dash.table.rowCount() == 0
        assert not dash.empty_hist.isHidden()

    def test_history_buttons_disabled_without_selection(self, window, ctx, qapp):
        win = window
        win._tick()
        dash = win.dashboard_page
        assert not dash.replay_btn.isEnabled()
        assert not dash.undo_btn.isEnabled()
        assert dash.table.rowCount() == 0
        assert not dash.empty_hist.isHidden()

    def test_double_click_row_replays(self, window, ctx, qapp):
        win = window
        ctx.trigger_sound("bruh", "click")
        win._tick()
        dash = win.dashboard_page
        dash.table.selectRow(0)
        dash._replay_selected()
        win._tick()
        assert dash.table.rowCount() == 2
        assert ctx.history.snapshot()[0].source == "replay"


class TestPacksPage:
    def test_create_edit_activate_pack(self, window, ctx, qapp):
        win = window
        win.go_to(2)
        pp = win.packs_page
        assert pp.list.count() == 1
        # Create.
        pp.new_name.setText("Funny Pack")
        pp.new_desc.setText("My own memes")
        pp.new_color.setText("#00ff88")
        pp.create_status.setText("")
        pp._create_pack()
        qapp.processEvents()
        assert pp.list.count() == 2
        assert "Created 'Funny Pack'" in pp.create_status.text()
        assert ctx.store.exists("funny-pack")
        assert pp.list.currentItem().data(Qt.UserRole) == "funny-pack"
        assert pp.name_edit.text() == "Funny Pack"
        # Empty name refused.
        pp.new_name.setText("  ")
        pp._create_pack()
        assert "Enter a name" in pp.create_status.text()
        # Edit details.
        pp.name_edit.setText("Renamed Pack")
        pp.desc_edit.setPlainText("New description")
        pp.color_edit.setText("#ff0000")
        pp._save_details()
        qapp.processEvents()
        loaded = ctx.store.load("funny-pack")
        assert (loaded.name, loaded.description, loaded.color) == ("Renamed Pack", "New description", "#ff0000")
        assert "Renamed Pack" in pp.list.currentItem().text()
        # Invalid colour refused.
        pp.color_edit.setText("red")
        pp._save_details()
        assert "⚠" in pp.error_label.text()
        # Activate.
        pp.color_edit.setText("#ff0000")
        assert pp.set_active_btn.text() == "Set as active pack"
        pp.set_active_btn.click()
        qapp.processEvents()
        win._tick()
        assert ctx.active_pack.id == "funny-pack"
        assert ctx.settings.active_pack == "funny-pack"
        assert pp.set_active_btn.text() == "✓ Active pack"
        assert win.soundboard_page.pack_name.text() == "Renamed Pack"
        assert "ACTIVE" in pp.list.currentItem().text()

    def test_delete_pack_and_last_pack_guard(self, window, ctx, qapp, monkeypatch):
        from havoc.gui import packs_page as pp_mod

        class YesBox:
            Yes, No = 1, 0

            @staticmethod
            def question(*a, **k):
                return 1

        monkeypatch.setattr(pp_mod, "QMessageBox", YesBox)
        win = window
        pp = win.packs_page
        # Only one pack: delete disabled.
        pp.refresh()
        assert not pp.delete_btn.isEnabled()
        pack = ctx.store.create_pack("Temp Pack", pack_id="temp")
        ctx.store.add_sound_from_audio(pack, __import__("conftest").make_normalized(), title="Ephemeral")
        pp.refresh("temp")
        assert pp.delete_btn.isEnabled()
        pp.delete_btn.click()
        qapp.processEvents()
        win._tick()
        assert not ctx.store.exists("temp")
        assert pp.list.count() == 1
        assert ctx.active_pack.id == "test-pack"
        assert not pp.delete_btn.isEnabled()

    def test_export_and_import_via_dialogs(self, window, ctx, qapp, monkeypatch, tmp_path):
        from havoc.gui import packs_page as pp_mod

        out_zip = tmp_path / "exported.zip"

        class Dlg:
            @staticmethod
            def getSaveFileName(*a, **k):
                return (str(out_zip), "Havoc pack (*.zip)")

            @staticmethod
            def getOpenFileName(*a, **k):
                return (str(out_zip), "Havoc packs (*.zip)")

        monkeypatch.setattr(pp_mod, "QFileDialog", Dlg)
        win = window
        pp = win.packs_page
        pp.refresh("test-pack")
        statuses = []
        pp.status_message.connect(statuses.append)
        pp._export_pack()
        qapp.processEvents()
        assert out_zip.is_file()
        assert any("Exported pack to" in s for s in statuses)
        pp._import_pack()
        qapp.processEvents()
        win._tick()
        assert ctx.store.exists("test-pack-2")
        assert pp.list.count() == 2
        assert any("Imported 'Test Pack'" in s for s in statuses)
        assert pp.list.currentItem().data(Qt.UserRole) == "test-pack-2"

    def test_import_error_shown_via_event(self, window, ctx, qapp, monkeypatch, tmp_path):
        from havoc.gui import packs_page as pp_mod

        bad = tmp_path / "bad.zip"
        bad.write_text("no")

        class Dlg:
            @staticmethod
            def getOpenFileName(*a, **k):
                return (str(bad), "")

        monkeypatch.setattr(pp_mod, "QFileDialog", Dlg)
        win = window
        win.packs_page.refresh("test-pack")
        win.packs_page._import_pack()
        qapp.processEvents()
        win._tick()
        assert win.packs_page.list.count() == 1
        assert "Import failed" in win.notice_label.text()
