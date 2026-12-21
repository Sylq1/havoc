"""Trigger history, replay/undo and the TriggerController."""

from __future__ import annotations

import numpy as np
import pytest
from conftest import FakeClock, make_clip, make_sound

from havoc.audio.mixer import MixerSettings, SoundMixer
from havoc.controller import TriggerController
from havoc.history import HistoryEntry, TriggerHistory
from havoc.models import SoundPack


class TestHistory:
    def _history(self):
        clock = FakeClock(5000.0)
        return TriggerHistory(max_entries=3, clock=clock), clock

    def test_add_newest_first_with_incrementing_ids(self):
        h, clock = self._history()
        a = h.add("s1", "One", "click", gain_db=1.5, instance_id=7)
        clock.advance(1.0)
        b = h.add("s2", "Two", "hotkey")
        assert (a.entry_id, b.entry_id) == (1, 2)
        assert [e.title for e in h.snapshot()] == ["Two", "One"]
        assert b.timestamp == 5001.0 and a.timestamp == 5000.0
        assert a.gain_db == 1.5 and a.instance_id == 7
        assert len(h) == 2

    def test_ring_buffer_drops_oldest(self):
        h, _ = self._history()
        for i in range(5):
            h.add(f"s{i}", f"S{i}", "click")
        assert [e.entry_id for e in h.snapshot()] == [5, 4, 3]
        assert h.get(2) is None

    def test_snapshot_is_a_copy(self):
        h, _ = self._history()
        h.add("s1", "One", "click")
        snap = h.snapshot()
        snap[0].undone = True
        snap[0].title = "hacked"
        assert h.snapshot()[0].undone is False
        assert h.snapshot()[0].title == "One"

    def test_get_and_mark_undone(self):
        h, _ = self._history()
        a = h.add("s1", "One", "click")
        b = h.add("s2", "Two", "click")
        assert h.get(a.entry_id).title == "One"
        assert h.get(999) is None
        updated = h.mark_undone(a.entry_id)
        assert updated.undone is True
        assert h.get(a.entry_id).undone is True
        assert h.get(b.entry_id).undone is False
        assert h.mark_undone(999) is None

    def test_latest_undoable_skips_undone(self):
        h, _ = self._history()
        a = h.add("s1", "One", "click")
        b = h.add("s2", "Two", "click")
        assert h.latest_undoable().entry_id == b.entry_id
        h.mark_undone(b.entry_id)
        assert h.latest_undoable().entry_id == a.entry_id
        h.mark_undone(a.entry_id)
        assert h.latest_undoable() is None

    def test_clear(self):
        h, _ = self._history()
        h.add("s1", "One", "click")
        h.clear()
        assert len(h) == 0 and h.snapshot() == []
        # Ids keep increasing after clear (no reuse).
        assert h.add("s2", "Two", "click").entry_id == 2

    def test_labels(self):
        clock = FakeClock(0.0)
        h = TriggerHistory(clock=clock)
        e = h.add("s", "T", "hotkey", now=3600.0)
        assert e.source_label == "Hotkey"
        assert e.time_text.count(":") == 2
        for source, label in [("click", "Click"), ("keyword", "Keyword"), ("scream", "Scream"), ("replay", "Replay"), ("manual", "Manual"), ("weird", "Weird"), ("", "Manual")]:
            assert HistoryEntry(1, 0.0, "s", "T", source).source_label == label


class Setup:
    """Controller + mixer + pack with clips, no Qt."""

    def __init__(self, mixer_settings=None):
        self.clock = FakeClock()
        self.settings = mixer_settings or MixerSettings(global_cooldown_s=0.35, loudness_offset_db=6.0)
        self.mixer = SoundMixer(self.settings, clock=self.clock)
        self.history = TriggerHistory(clock=self.clock)
        self.events: list[tuple[str, object]] = []
        self.controller = TriggerController(self.mixer, self.history, clock=self.clock, notify=lambda k, p: self.events.append((k, p)))
        self.sounds = {
            "vine": make_sound("vine", "Vine Boom", triggers=["vine boom"], cooldown_s=1.0, overlap="stack", trigger_on_partial=True),
            "bruh": make_sound("bruh", "Bruh", triggers=["bruh"], cooldown_s=2.0, overlap="ignore", trigger_on_partial=False),
            "scream": make_sound("scream", "Scream", triggers=["scream"], cooldown_s=1.0, overlap="cut", scream=True),
            "off": make_sound("off", "Disabled", triggers=["off"], enabled=False, cooldown_s=0.0, overlap="stack"),
        }
        self.pack = SoundPack(id="test", name="Test", sounds=list(self.sounds.values()))
        self.clips = {sid: make_clip(sid, amp=0.3, dur=0.05, rms_db=-18.0, peak_db=-12.0) for sid in self.sounds}
        self.controller.set_pack(self.pack, self.clips)

    def events_of(self, kind: str):
        return [p for k, p in self.events if k == kind]


class TestControllerTriggers:
    def test_manual_trigger_records_history(self):
        s = Setup()
        d = s.controller.trigger_sound("vine", "click")
        # No voice level yet (-90 dB): clamped to the voice floor -35 -> -35 + 6 + 18 = -11 dB.
        assert d.accepted and d.gain_db == pytest.approx(-35.0 + 6.0 + 18.0, abs=0.1)
        entry = s.history.snapshot()[0]
        assert (entry.sound_id, entry.title, entry.source, entry.instance_id) == ("vine", "Vine Boom", "click", d.instance_id)
        assert entry.gain_db == pytest.approx(d.gain_db)
        assert len(s.events_of("trigger")) == 1
        assert s.mixer.is_playing("vine")

    def test_unknown_sound(self):
        s = Setup()
        d = s.controller.trigger_sound("nope", "click")
        assert not d.accepted and d.reason == "not_found"
        assert len(s.history) == 0

    def test_missing_audio(self):
        s = Setup()
        s.controller.set_clips({"vine": s.clips["vine"]})
        d = s.controller.trigger_sound("bruh", "click")
        assert not d.accepted and d.reason == "missing_audio"
        assert len(s.history) == 0

    def test_disabled_sound_plays_on_click_but_not_on_keyword(self):
        s = Setup()
        assert s.controller.trigger_sound("off", "click").accepted
        s.clock.advance(5.0)
        assert s.controller.trigger_sound("off", "keyword").reason == "disabled"
        assert s.controller.trigger_sound("off", "scream").reason == "disabled"

    def test_rejected_triggers_emit_events_without_history(self):
        s = Setup()
        assert s.controller.trigger_sound("vine", "click").accepted
        d = s.controller.trigger_sound("vine", "click")
        # An immediate retrigger hits the global cooldown before the per-sound one.
        assert not d.accepted and d.reason == "global_cooldown"
        assert len(s.history) == 1
        assert s.events_of("rejected") == [("vine", "global_cooldown")]

    def test_cooldown_blocks_then_allows_after_time(self):
        s = Setup()
        assert s.controller.trigger_sound("vine", "click").accepted
        s.clock.advance(0.9)
        assert s.controller.trigger_sound("vine", "click").reason == "cooldown"
        s.clock.advance(0.2)
        assert s.controller.trigger_sound("vine", "click").accepted

    def test_hotkey_source(self):
        s = Setup()
        s.controller.handle_hotkey("vine")
        assert s.history.snapshot()[0].source == "hotkey"

    def test_replay_bypasses_cooldowns(self):
        s = Setup()
        first = s.controller.trigger_sound("vine", "click")
        entry = s.history.snapshot()[0]
        d = s.controller.replay(entry.entry_id)
        assert d.accepted and d.gain_db == pytest.approx(first.gain_db)
        replay_entry = s.history.snapshot()[0]
        assert replay_entry.source == "replay"
        assert len(s.mixer.active_sounds()) == 2

    def test_replay_unknown_entry(self):
        s = Setup()
        d = s.controller.replay(12345)
        assert not d.accepted and d.reason == "not_found"

    def test_replay_from_previous_pack_fails_gracefully(self):
        s = Setup()
        s.controller.trigger_sound("vine", "click")
        entry = s.history.snapshot()[0]
        other = SoundPack(id="other", name="Other", sounds=[make_sound("x")])
        s.controller.set_pack(other, {"x": make_clip("x")})
        d = s.controller.replay(entry.entry_id)
        assert not d.accepted and d.reason == "not_found"


class TestTranscriptTriggers:
    def test_partial_match_for_partial_enabled_sound(self):
        s = Setup()
        decisions = s.controller.handle_transcript("oh vine boom", final=False)
        assert len(decisions) == 1 and decisions[0].accepted
        entry = s.history.snapshot()[0]
        assert (entry.sound_id, entry.source, entry.matched_text) == ("vine", "keyword", "vine boom")

    def test_final_only_sound_waits_for_final(self):
        s = Setup()
        assert s.controller.handle_transcript("bruh", final=False) == []
        decisions = s.controller.handle_transcript("bruh", final=True)
        assert len(decisions) == 1 and decisions[0].accepted
        assert s.history.snapshot()[0].source == "keyword"

    def test_partial_sound_fires_again_on_final_but_hits_cooldown(self):
        s = Setup()
        assert s.controller.handle_transcript("vine boom", final=False)[0].accepted
        s.clock.advance(0.5)  # past global cooldown, inside the 1 s per-sound cooldown
        decisions = s.controller.handle_transcript("vine boom", final=True)
        assert decisions[0].reason == "cooldown"
        assert len(s.history) == 1

    def test_repeated_partial_does_not_spam(self):
        s = Setup()
        results = [s.controller.handle_transcript("bruh", final=False) for _ in range(5)]
        assert all(r == [] for r in results)
        assert s.controller.handle_transcript("bruh", final=True)[0].accepted

    def test_empty_transcript_or_no_pack(self):
        s = Setup()
        assert s.controller.handle_transcript("") == []
        s.controller.set_pack(None, {})
        assert s.controller.handle_transcript("vine boom", final=True) == []

    def test_global_cooldown_between_two_keywords(self):
        s = Setup()
        decisions = s.controller.handle_transcript("bruh scream", final=True)
        # bruh (final ok) starts, scream (partial-ok) is 0 ms later -> global cooldown
        assert decisions[0].accepted
        assert decisions[1].reason == "global_cooldown"

    def test_edited_triggers_take_effect(self):
        s = Setup()
        sound = s.sounds["bruh"]
        sound.triggers = ["tuesday"]
        sound.trigger_on_partial = True
        s.controller.update_sound(sound)
        assert s.controller.handle_transcript("bruh", final=True) == []
        assert s.controller.handle_transcript("tuesday", final=False)[0].accepted


class TestScreamAndPanic:
    def test_handle_scream_only_flags_scream_sounds(self):
        s = Setup()
        decisions = s.controller.handle_scream()
        assert len(decisions) == 1 and decisions[0].accepted and decisions[0].sound_id == "scream"
        entry = s.history.snapshot()[0]
        assert entry.source == "scream" and entry.matched_text == "loud voice"

    def test_handle_scream_skips_disabled(self):
        s = Setup()
        s.sounds["scream"].enabled = False
        assert s.controller.handle_scream() == []

    def test_panic_blocks_and_toggles(self):
        s = Setup()
        assert s.controller.panic is False
        assert s.controller.set_panic(True) is True
        assert s.controller.panic and s.mixer.panic
        d = s.controller.trigger_sound("vine", "click")
        assert not d.accepted and d.reason == "panic"
        assert s.events_of("panic") == [True]
        assert s.controller.toggle_panic() is False
        assert s.controller.trigger_sound("vine", "click").accepted
        assert s.events_of("panic") == [True, False]

    def test_panic_stops_active_sounds(self):
        s = Setup()
        s.controller.trigger_sound("vine", "click")
        assert len(s.mixer.active_sounds()) == 1
        s.controller.set_panic(True)
        assert s.mixer.active_sounds() == []


class TestUndoAndPackSwitch:
    def test_undo_stops_newest_instance(self):
        s = Setup()
        s.controller.trigger_sound("vine", "click")
        entry = s.history.snapshot()[0]
        updated = s.controller.undo()
        assert updated.entry_id == entry.entry_id and updated.undone is True
        assert s.mixer.active_sounds() == []
        assert s.events_of("undo") == [updated]
        assert s.controller.undo() is None

    def test_undo_specific_entry(self):
        s = Setup()
        s.controller.trigger_sound("vine", "click")
        s.mixer.mix(4800)  # let the 0.05 s clip finish so the overlap=ignore sound may start
        s.clock.advance(1.0)
        s.controller.trigger_sound("bruh", "click")
        older = s.history.snapshot()[1]
        newer = s.history.snapshot()[0]
        updated = s.controller.undo(older.entry_id)
        assert updated.entry_id == older.entry_id
        assert [a.sound_id for a in s.mixer.active_sounds()] == ["bruh"]
        assert s.controller.undo(older.entry_id) is None  # already undone
        assert s.history.get(newer.entry_id).undone is False

    def test_undo_without_history(self):
        s = Setup()
        assert s.controller.undo() is None

    def test_set_pack_cuts_playing_sounds_and_names(self):
        s = Setup()
        s.controller.trigger_sound("vine", "click")
        new_pack = SoundPack(id="new", name="New", sounds=[make_sound("fresh", "Fresh", triggers=["fresh"])])
        s.controller.set_pack(new_pack, {"fresh": make_clip("fresh")})
        assert s.mixer.active_sounds() == []
        assert s.controller.pack.id == "new"
        s.clock.advance(0.5)  # clear the global cooldown stamped by the previous trigger
        assert s.controller.trigger_sound("fresh", "click").accepted
        assert s.controller.trigger_sound("vine", "click").reason == "not_found"

    def test_notify_exception_is_swallowed(self):
        s = Setup()

        def broken(_kind, _payload):
            raise RuntimeError("listener down")

        s.controller._notify = broken
        assert s.controller.trigger_sound("vine", "click").accepted
        assert s.controller.undo() is not None
        assert s.controller.set_panic(True) is True
