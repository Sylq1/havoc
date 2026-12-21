"""HavocContext integration: wiring of packs, hotkeys, triggers, audio and settings."""

from __future__ import annotations

import json
import os
import time
from dataclasses import replace

import numpy as np
import pytest
import soundfile as sf
from conftest import FakeClock, make_normalized, make_samples

from havoc.config import Settings, load_settings, settings_path
from havoc.context import HavocContext
from havoc.hotkeys import ERROR_HOTKEY_ALREADY_REGISTERED
from havoc.packs import PackStore


def drain(ctx):
    return ctx.drain_events()


def kinds(ctx):
    return [e.kind for e in ctx.drain_events()]


def wait_until(cond, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


class TestStartup:
    def test_loads_pack_clips_and_hotkeys(self, ctx, fake_hotkeys):
        assert ctx.active_pack is not None and ctx.active_pack.id == "test-pack"
        assert set(ctx.clips) == {"vine-boom", "bruh", "scream"}
        assert ctx.missing_audio == {}
        result = ctx.hotkey_result
        assert result is not None
        assert result.registered == {0: "Ctrl+Alt+M", 1: "Ctrl+Alt+1", 2: "Ctrl+Alt+2", 3: "Ctrl+Alt+3"}
        assert ctx._hotkey_bindings == {1: "vine-boom", 2: "bruh", 3: "scream"}
        bindings = fake_hotkeys.start_calls[-1]
        assert bindings[0][0] == "Ctrl+Alt+M" and bindings[1][0] == "Ctrl+Alt+1"
        assert settings_path(ctx.data_dir).is_file()
        assert ctx.audio_error is None and ctx.vosk is None and ctx.vosk_state == "off"
        assert ctx.fallback_notice == ""
        events = drain(ctx)
        assert "pack_changed" in [e.kind for e in events]

    def test_empty_data_dir_gets_starter_pack(self, tmp_path, fake_hotkeys):
        data_dir = tmp_path / "fresh"
        context = HavocContext(data_dir, Settings(vosk_enabled=False), hotkey_backend=fake_hotkeys)
        try:
            assert context.active_pack is not None
            assert context.active_pack.name == "My Sounds"
            assert context.active_pack.sounds == []
        finally:
            context.shutdown()

    def test_fallback_notice_is_stored(self, tmp_path, fake_hotkeys):
        context = HavocContext(tmp_path / "d", Settings(vosk_enabled=False), fallback_notice="Program Files is not writable", hotkey_backend=fake_hotkeys)
        try:
            assert context.fallback_notice == "Program Files is not writable"
        finally:
            context.shutdown()

    def test_missing_audio_is_reported_but_pack_loads(self, tmp_path, fake_hotkeys):
        data_dir = tmp_path / "d"
        store = PackStore(data_dir / "packs")
        pack = store.create_pack("Broken", pack_id="broken")
        store.add_sound_from_audio(pack, make_normalized(), title="Gone")
        store.remove_sound(pack, pack.sounds[0].id)  # removes from list; add again and delete file behind its back
        store.add_sound_from_audio(pack, make_normalized(), title="Ghost")
        (store.pack_dir("broken") / "sounds" / "ghost.wav").unlink()
        settings = Settings(active_pack="broken", vosk_enabled=False)
        context = HavocContext(data_dir, settings, hotkey_backend=fake_hotkeys)
        try:
            assert context.active_pack.id == "broken"
            assert "ghost" in context.missing_audio
            decision = context.trigger_sound("ghost", "click")
            assert not decision.accepted and decision.reason == "missing_audio"
        finally:
            context.shutdown()


class TestHotkeys:
    def test_pressing_sound_hotkey_triggers_sound(self, ctx, fake_hotkeys):
        fake_hotkeys.press(1)
        entries = ctx.history.snapshot()
        assert len(entries) == 1
        assert (entries[0].sound_id, entries[0].source) == ("vine-boom", "hotkey")
        assert ctx.mixer.is_playing("vine-boom")

    def test_panic_hotkey_toggles_panic(self, ctx, fake_hotkeys):
        fake_hotkeys.press(0)
        assert ctx.panic_active() is True
        assert ctx.trigger_sound("bruh", "click").reason == "panic"
        fake_hotkeys.press(0)
        assert ctx.panic_active() is False
        assert ctx.trigger_sound("bruh", "click").accepted

    def test_taken_hotkey_is_remembered_in_settings(self, ctx, fake_hotkeys):
        fake_hotkeys.taken_reasons[1] = ERROR_HOTKEY_ALREADY_REGISTERED
        result = ctx.apply_hotkeys()
        assert result.failed == {"Ctrl+Alt+1": "taken"}
        assert result.registered == {0: "Ctrl+Alt+M", 2: "Ctrl+Alt+2", 3: "Ctrl+Alt+3"}
        assert ctx.hotkey_memory.is_taken("Ctrl+Alt+1")
        saved = json.loads(settings_path(ctx.data_dir).read_text(encoding="utf-8"))
        assert "Ctrl+Alt+1" in saved["taken_hotkeys"]
        assert saved["taken_hotkeys"]["Ctrl+Alt+1"]["reason"]
        # A later successful registration clears the memory entry.
        fake_hotkeys.taken_reasons.clear()
        result2 = ctx.apply_hotkeys()
        assert result2.failed == {}
        assert json.loads(settings_path(ctx.data_dir).read_text(encoding="utf-8"))["taken_hotkeys"] == {}
        # Pressing binding 1 (not registered before) now works.
        fake_hotkeys.press(1)
        assert ctx.history.snapshot()[0].sound_id == "vine-boom"

    def test_hotkey_action_for_unknown_binding_is_ignored(self, ctx):
        ctx._on_hotkey_action(999)  # must not raise
        assert len(ctx.history) == 0

    def test_panic_hotkey_excluded_from_new_sounds(self, ctx):
        src = ctx.data_dir / "new.wav"
        sf.write(str(src), make_samples(0.3, 440.0, 0.3, sr=44100, channels=1), 44100)
        sound = ctx.add_sound_from_file(src)
        assert sound is not None and sound.hotkey not in ("Ctrl+Alt+M", "Ctrl+Alt+1", "Ctrl+Alt+2", "Ctrl+Alt+3")

    def test_disabled_sound_has_no_hotkey_binding(self, ctx, fake_hotkeys):
        ctx.active_pack.sound_by_id("bruh").enabled = False
        result = ctx.apply_hotkeys()
        # Binding ids are allocated in order to enabled sounds: vine-boom=1, scream=2.
        assert result.registered == {0: "Ctrl+Alt+M", 1: "Ctrl+Alt+1", 2: "Ctrl+Alt+3"}
        assert ctx._hotkey_bindings == {1: "vine-boom", 2: "scream"}


class TestPacks:
    def test_switch_pack_updates_settings_and_hotkeys(self, ctx, fake_hotkeys):
        pack = ctx.store.create_pack("Second Pack", pack_id="second")
        ctx.store.add_sound_from_audio(pack, make_normalized(freq=500.0), title="Hello There", hotkey="Ctrl+Shift+H")
        drain(ctx)
        assert ctx.switch_pack("second") is True
        assert ctx.active_pack.id == "second"
        assert ctx.settings.active_pack == "second"
        assert load_settings(ctx.data_dir).active_pack == "second"
        assert ctx._hotkey_bindings == {1: "hello-there"}
        assert fake_hotkeys.start_calls[-1][1][0] == "Ctrl+Shift+H"
        assert "hello-there" in ctx.clips
        events = drain(ctx)
        assert any(e.kind == "pack_changed" and e.payload == "second" for e in events)

    def test_switch_to_unknown_pack_fails(self, ctx):
        assert ctx.switch_pack("missing") is False
        assert ctx.active_pack.id == "test-pack"
        events = drain(ctx)
        assert any(e.kind == "error" for e in events)

    def test_add_sound_from_file(self, ctx):
        src = ctx.data_dir / "Air Horn.mp3"
        sf.write(str(src), make_samples(0.3, 330.0, 0.4, sr=44100, channels=1), 44100, format="MP3")
        drain(ctx)
        sound = ctx.add_sound_from_file(src)
        assert sound is not None
        assert sound.title == "Air Horn"
        assert sound.triggers[0] == "air horn"
        assert sound.hotkey
        assert ctx.active_pack.sound_by_id(sound.id) is not None
        assert sound.id in ctx.clips
        assert ctx.store.sound_path(ctx.active_pack, sound).is_file()
        messages = [e.payload for e in drain(ctx) if e.kind == "info"]
        assert any("Added 'Air Horn'" in m for m in messages)
        # New hotkey is live.
        binding_id = next(bid for bid, sid in ctx._hotkey_bindings.items() if sid == sound.id)
        ctx.hotkeys.on_action(binding_id)
        assert ctx.history.snapshot()[0].sound_id == sound.id

    def test_add_sound_from_file_error(self, ctx):
        bad = ctx.data_dir / "junk.txt"
        bad.write_text("not audio")
        drain(ctx)
        assert ctx.add_sound_from_file(bad) is None
        events = drain(ctx)
        assert any(e.kind == "error" and "junk.txt" in e.payload for e in events)
        assert len(ctx.active_pack.sounds) == 3

    def test_remove_sound(self, ctx):
        sound = ctx.active_pack.sound_by_id("bruh")
        path = ctx.store.sound_path(ctx.active_pack, sound)
        assert ctx.remove_sound("bruh") is True
        assert not path.exists()
        assert ctx.active_pack.sound_by_id("bruh") is None
        assert "bruh" not in ctx.clips
        assert ctx.remove_sound("bruh") is False
        result = ctx.hotkey_result
        assert 2 not in result.registered or result.registered.get(2) != "Ctrl+Alt+2"

    def test_sound_edited_persists_and_updates_runtime(self, ctx, fake_hotkeys):
        sound = ctx.active_pack.sound_by_id("bruh")
        sound.title = "Tuesday"
        sound.triggers = ["tuesday"]
        sound.hotkey = "Ctrl+Shift+T"
        sound.volume_trim_db = 3.0
        drain(ctx)
        ctx.sound_edited("bruh")
        reloaded = ctx.store.load("test-pack").sound_by_id("bruh")
        assert reloaded.title == "Tuesday" and reloaded.triggers == ["tuesday"]
        assert reloaded.hotkey == "Ctrl+Shift+T" and reloaded.volume_trim_db == 3.0
        assert ctx._hotkey_bindings[2] == "bruh"
        assert fake_hotkeys.start_calls[-1][2][0] == "Ctrl+Shift+T"
        assert ctx.controller.handle_transcript("tuesday", final=True)[0].accepted
        assert ctx.history.snapshot()[0].sound_id == "bruh"
        assert ctx.history.snapshot()[0].source == "keyword"
        assert "hotkeys" in kinds(ctx)
        assert ctx.clips["bruh"].title == "Tuesday"

    def test_export_and_import_pack(self, ctx, tmp_path):
        drain(ctx)
        zip_path = ctx.export_pack("test-pack", tmp_path / "out" / "test-pack.zip")
        assert zip_path is not None and zip_path.is_file()
        assert any("exported" in str(e.payload).lower() for e in drain(ctx) if e.kind == "info")
        imported = ctx.import_pack(zip_path)
        assert imported is not None and imported.id == "test-pack-2"
        assert len(imported.sounds) == 3
        events = drain(ctx)
        assert any(e.kind == "packs_changed" for e in events)
        assert any(e.kind == "info" and "Imported pack" in str(e.payload) for e in events)

    def test_export_and_import_errors(self, ctx, tmp_path):
        bad = tmp_path / "bad.zip"
        bad.write_text("nope")
        assert ctx.import_pack(bad) is None
        assert any(e.kind == "error" and "Import failed" in str(e.payload) for e in drain(ctx))
        # export_pack of a missing pack reports an error event
        assert ctx.export_pack("missing", tmp_path / "x.zip") is None
        assert any("Export failed" in str(e.payload) for e in drain(ctx) if e.kind == "error")


class TestTriggers:
    def test_keyword_partial_triggers_and_transcript_state(self, ctx):
        ctx._vosk_partial("oh vine boom")
        partial, lines = ctx.transcript.snapshot()
        assert partial == "oh vine boom" and lines == []
        entry = ctx.history.snapshot()[0]
        assert (entry.sound_id, entry.source, entry.matched_text) == ("vine-boom", "keyword", "vine boom")

    def test_final_only_keyword(self, ctx):
        ctx._vosk_partial("bruh")
        assert len(ctx.history) == 0
        assert ctx.transcript.snapshot() == ("bruh", [])
        ctx._vosk_final("bruh")
        entry = ctx.history.snapshot()[0]
        assert (entry.sound_id, entry.source) == ("bruh", "keyword")
        assert ctx.transcript.snapshot() == ("", ["bruh"])

    def test_rejected_keyword_emits_rejected_event(self, ctx):
        ctx._vosk_partial("vine boom")
        ctx.transcript.set_partial("")
        drain(ctx)
        ctx._vosk_partial("vine boom")
        events = drain(ctx)
        rejected = [e.payload for e in events if e.kind == "rejected"]
        assert rejected == [("vine-boom", "global_cooldown")]

    def test_scream_spike_triggers_scream_sound(self, ctx):
        ctx.engine.configure(replace(ctx.settings, scream_enabled=True, scream_threshold_db=-20.0, scream_hold_ms=20.0, scream_cooldown_s=5.0))
        io = ctx.start_virtual_audio()
        for i in range(12):
            io.feed(np.full(240, 0.5, dtype=np.float32), now=1000.0 + i * 0.005)
        entries = ctx.history.snapshot()
        assert len(entries) == 1
        assert (entries[0].sound_id, entries[0].source, entries[0].matched_text) == ("scream", "scream", "loud voice")
        assert ctx.mixer.is_playing("scream")

    def test_replay_and_undo_via_context(self, ctx):
        ctx.trigger_sound("vine-boom", "click")
        entry = ctx.history.snapshot()[0]
        time.sleep(0.4)  # global cooldown is 0.35 s
        replay = ctx.replay(entry.entry_id)
        assert replay.accepted
        assert ctx.history.snapshot()[0].source == "replay"
        undone = ctx.undo()  # newest undoable = the replay
        assert undone is not None and undone.source == "replay"
        assert len(ctx.mixer.active_sounds()) == 1  # the original instance still plays
        older = ctx.undo()  # next undoable = the original click
        assert older is not None and older.source == "click"
        assert ctx.mixer.active_sounds() == []
        assert ctx.undo() is None
        drain(ctx)


class TestAudioAndSettings:
    def test_virtual_audio_start_feed_and_stop(self, ctx):
        drain(ctx)
        io = ctx.start_virtual_audio(monitor_enabled=True, monitor_volume=0.5)
        assert ctx.engine.running and ctx.engine.io is io
        events = drain(ctx)
        assert any(e.kind == "audio_started" and e.payload == "Virtual CABLE Input" for e in events)
        ctx.trigger_sound("vine-boom", "click")
        io.feed(np.full(240, 0.1, dtype=np.float32), now=1000.0)
        assert len(io.primary_blocks) == 1
        assert np.allclose(io.monitor_blocks[0], io.primary_blocks[0] * 0.5, atol=1e-5)
        ctx.stop_audio()
        assert not ctx.engine.running
        assert any(e.kind == "audio_stopped" for e in drain(ctx))

    def test_start_audio_failure_sets_error_and_event(self, ctx):
        class BadIO:
            warning = ""

            def start(self):
                raise RuntimeError("VB-Cable was not found. Install VB-Cable.")

            def stop(self):
                pass

        drain(ctx)
        assert ctx.start_audio(BadIO()) is False
        assert "VB-Cable" in ctx.audio_error
        assert not ctx.engine.running
        events = drain(ctx)
        assert any(e.kind == "audio_error" and "VB-Cable" in e.payload for e in events)

    @pytest.mark.skipif(os.name != "nt" and not os.environ.get("HAVOC_PORTAUDIO_LIB"), reason="real PortAudio not available")
    def test_start_audio_without_vb_cable_reports_help(self, ctx):
        from havoc.audio.devices import AudioDeviceError

        try:
            ok = ctx.start_audio()
        except AudioDeviceError as exc:
            pytest.skip(f"PortAudio cannot open devices here: {exc}")
        if ok:
            pytest.skip("A device named CABLE Input exists in this environment")
        assert "VB-Cable was not found" in (ctx.audio_error or "")
        events = drain(ctx)
        assert any(e.kind == "audio_error" for e in events)

    def test_apply_settings_hot_updates(self, ctx):
        io = ctx.start_virtual_audio(monitor_enabled=True, monitor_volume=0.8)
        old_processor = ctx.processor
        calls = []
        ctx.start_vosk = lambda: calls.append("vosk")  # type: ignore[method-assign]
        new = replace(ctx.settings, monitor_volume=0.33, global_cooldown_s=1.25, denoise_enabled=False, vosk_enabled=True)
        drain(ctx)
        ctx.apply_settings(new)
        assert ctx.settings is new
        assert io.monitor_volume == 0.33
        assert ctx.engine.io is io  # no audio restart
        assert ctx.mixer.settings.global_cooldown_s == 1.25
        assert ctx.processor is not old_processor
        assert ctx.engine.processor is ctx.processor
        assert ctx.processor.denoiser is None
        assert ctx.engine.processor.highpass is not None  # settings copied into the new chain
        assert calls == ["vosk"]
        saved = load_settings(ctx.data_dir)
        assert saved.monitor_volume == 0.33 and saved.global_cooldown_s == 1.25
        event_kinds = kinds(ctx)
        assert "settings" in event_kinds and "hotkeys" in event_kinds

    def test_apply_settings_without_restart_keeps_io(self, ctx):
        io = ctx.start_virtual_audio(monitor_enabled=True, monitor_volume=0.8)
        new = replace(ctx.settings, input_device="Some Microphone", blocksize=480)
        ctx.apply_settings(new, restart_audio=False)
        assert ctx.engine.io is io  # restart suppressed
        assert ctx.processor.blocksize == 480
        assert ctx.engine.blocksize == 480
        assert ctx.mixer.settings.output_ceiling_db == new.output_ceiling_db

    def test_apply_settings_preserves_taken_hotkeys(self, ctx, fake_hotkeys):
        fake_hotkeys.taken_reasons[1] = ERROR_HOTKEY_ALREADY_REGISTERED
        ctx.apply_hotkeys()
        new = replace(ctx.settings, taken_hotkeys={})
        ctx.apply_settings(new)
        assert "Ctrl+Alt+1" in ctx.settings.taken_hotkeys
        assert load_settings(ctx.data_dir).taken_hotkeys.keys() == {"Ctrl+Alt+1"}

    def test_apply_settings_starts_vosk_when_enabled_without_worker(self, ctx):
        calls = []
        ctx.start_vosk = lambda: calls.append("started")  # type: ignore[method-assign]
        ctx.vosk = None
        ctx.apply_settings(replace(ctx.settings, vosk_enabled=True))
        assert calls == ["started"]

    def test_stop_audio_is_silent_when_not_running(self, ctx):
        drain(ctx)
        ctx.stop_audio()
        assert not any(e.kind == "audio_stopped" for e in ctx.drain_events())

    def test_start_vosk_disabled_emits_off(self, ctx):
        drain(ctx)
        ctx.start_vosk()
        assert ctx.vosk is None and ctx.vosk_state == "off"
        assert any(e.kind == "vosk_state" and e.payload == "off" for e in ctx.drain_events())

    def test_voice_pcm_only_fed_when_vosk_enabled(self, ctx):
        fed = []

        class FakeWorker:
            def feed(self, pcm):
                fed.append(len(pcm))

            def stop(self):
                pass

        ctx.vosk = FakeWorker()  # type: ignore[assignment]
        ctx.settings.vosk_enabled = False
        ctx._on_voice_pcm(b"123")
        ctx.settings.vosk_enabled = True
        ctx._on_voice_pcm(b"1234")
        assert fed == [4]


class TestLifecycle:
    def test_context_uses_custom_clock(self, tmp_path, fake_hotkeys):
        clock = FakeClock()
        data_dir = tmp_path / "d"
        store = PackStore(data_dir / "packs")
        store.create_pack("P", pack_id="p")
        pack = store.load("p")
        store.add_sound_from_audio(pack, make_normalized(), title="Bruh", hotkey="Ctrl+Alt+9", cooldown_s=2.0, overlap="stack")
        context = HavocContext(data_dir, Settings(active_pack="p", vosk_enabled=False, global_cooldown_s=0.0), hotkey_backend=fake_hotkeys, clock=clock)
        try:
            assert context.trigger_sound("bruh", "click").accepted
            clock.advance(1.0)
            assert context.trigger_sound("bruh", "click").reason == "cooldown"
            clock.advance(1.1)
            assert context.trigger_sound("bruh", "click").accepted
        finally:
            context.shutdown()

    def test_shutdown_is_idempotent(self, ctx):
        ctx.shutdown()
        ctx.shutdown()

    def test_drain_events_clears_queue(self, ctx):
        ctx.emit("info", "hello")
        events = ctx.drain_events()
        assert any(e.kind == "info" and e.payload == "hello" for e in events)
        assert ctx.drain_events() == []

    def test_transcript_state(self, ctx):
        ctx.transcript.set_partial("hello wor")
        assert ctx.transcript.snapshot() == ("hello wor", [])
        ctx.transcript.add_final("hello world")
        assert ctx.transcript.snapshot() == ("", ["hello world"])
        ctx.transcript.add_final("")
        assert ctx.transcript.snapshot() == ("", ["hello world"])
        ctx.transcript.clear()
        assert ctx.transcript.snapshot() == ("", [])
