"""Cooldowns, overlap rules, panic mute and replay/stop handling."""

from __future__ import annotations

import numpy as np
from conftest import make_clip, make_sound

from havoc.audio.mixer import MixerSettings, SoundMixer


def _mix_n(mixer: SoundMixer, frames: int, blocks: int = 1):
    outs = []
    for _ in range(blocks):
        outs.append(mixer.mix(frames))
    return np.concatenate(outs, axis=0)


class TestCooldowns:
    def test_per_sound_cooldown_blocks_retrigger(self, mixer, fake_clock):
        clip = make_clip("s", dur=0.05, rms_db=-18.0)
        sound = make_sound("s", cooldown_s=1.5, overlap="stack")
        first = mixer.trigger(sound, clip, now=1000.0)
        assert first.accepted
        fake_clock.advance(0.5)
        blocked = mixer.trigger(sound, clip, now=1000.5)
        assert not blocked.accepted and blocked.reason == "cooldown"
        fake_clock.advance(1.0)  # 1.5 s since first
        again = mixer.trigger(sound, clip, now=1001.5)
        assert again.accepted

    def test_cooldown_does_not_use_clock_for_explicit_now(self, mixer):
        clip = make_clip("s", dur=0.05, rms_db=-18.0)
        sound = make_sound("s", cooldown_s=2.0, overlap="stack")
        assert mixer.trigger(sound, clip, now=50.0).accepted
        assert mixer.trigger(sound, clip, now=51.9).reason == "cooldown"
        assert mixer.trigger(sound, clip, now=52.0).accepted

    def test_zero_cooldown_allows_retrigger(self, mixer):
        clip = make_clip("s", dur=0.05, rms_db=-18.0)
        sound = make_sound("s", cooldown_s=0.0, overlap="stack")
        m = SoundMixer(MixerSettings(global_cooldown_s=0.0), clock=mixer._clock)
        assert m.trigger(sound, clip, now=10.0).accepted
        assert m.trigger(sound, clip, now=10.0).accepted

    def test_global_cooldown_blocks_other_sounds(self, mixer):
        clip_a = make_clip("a", dur=0.05, rms_db=-18.0)
        clip_b = make_clip("b", dur=0.05, rms_db=-18.0)
        a = make_sound("a", cooldown_s=0.0, overlap="stack")
        b = make_sound("b", cooldown_s=0.0, overlap="stack")
        assert mixer.trigger(a, clip_a, now=100.0).accepted
        assert mixer.trigger(b, clip_b, now=100.2).reason == "global_cooldown"
        assert mixer.trigger(b, clip_b, now=100.35).accepted

    def test_rejected_triggers_do_not_consume_cooldown(self, mixer):
        clip = make_clip("s", dur=0.05, rms_db=-18.0)
        blocker = make_sound("blocker", cooldown_s=5.0, overlap="stack")
        waiting = make_sound("s", cooldown_s=1.0, overlap="ignore")
        mixer.trigger(blocker, make_clip("blocker", dur=0.2), now=10.0)
        # s is ignored because blocker is still playing; it must not be stamped.
        rejected = mixer.trigger(waiting, clip, now=10.5)
        assert rejected.reason == "overlap_ignore"
        assert mixer.last_trigger_time("s") is None
        # Once the blocker finished, s can start immediately (only global cooldown matters).
        _mix_n(mixer, 48000, 1)  # drain the blocker completely (1 s)
        ok = mixer.trigger(waiting, clip, now=11.5)
        assert ok.accepted

    def test_global_cooldown_rejection_does_not_stamp(self, mixer):
        clip = make_clip("s", dur=0.05, rms_db=-18.0)
        a = make_sound("a", cooldown_s=0.0, overlap="stack")
        b = make_sound("b", cooldown_s=0.0, overlap="stack")
        mixer.trigger(a, clip, now=20.0)
        assert mixer.trigger(b, clip, now=20.1).reason == "global_cooldown"
        assert mixer.last_trigger_time("b") is None
        assert mixer.trigger(b, clip, now=20.4).accepted

    def test_panic_rejection_does_not_stamp(self, mixer):
        clip = make_clip("s", dur=0.05, rms_db=-18.0)
        sound = make_sound("s", cooldown_s=5.0, overlap="stack")
        mixer.set_panic(True)
        assert mixer.trigger(sound, clip, now=30.0).reason == "panic"
        mixer.set_panic(False)
        assert mixer.trigger(sound, clip, now=30.1).accepted

    def test_replay_bypasses_cooldowns(self, mixer):
        clip = make_clip("s", dur=0.05, rms_db=-18.0)
        sound = make_sound("s", cooldown_s=10.0, overlap="stack")
        assert mixer.trigger(sound, clip, now=40.0).accepted
        replay = mixer.trigger(sound, clip, now=40.1, source="replay", bypass_cooldown=True)
        assert replay.accepted
        assert len(mixer.active_sounds()) == 2


class TestOverlapRules:
    def test_ignore_while_playing(self, mixer):
        clip_a = make_clip("a", dur=0.5, rms_db=-18.0)
        clip_b = make_clip("b", dur=0.5, rms_db=-18.0)
        a = make_sound("a", overlap="stack", cooldown_s=0.0)
        b = make_sound("b", overlap="ignore", cooldown_s=0.0)
        mixer.trigger(a, clip_a, now=10.0)
        decision = mixer.trigger(b, clip_b, now=10.5)
        assert not decision.accepted and decision.reason == "overlap_ignore"
        assert not mixer.is_playing("b")
        assert mixer.is_playing("a")

    def test_ignore_allowed_when_nothing_plays(self, mixer):
        clip_a = make_clip("a", dur=0.05, rms_db=-18.0)
        clip_b = make_clip("b", dur=0.05, rms_db=-18.0)
        a = make_sound("a", overlap="ignore", cooldown_s=0.0)
        b = make_sound("b", overlap="ignore", cooldown_s=0.0)
        mixer.trigger(a, clip_a, now=10.0)
        _mix_n(mixer, 4800)  # 0.1 s -> clip a (0.05 s) finished
        assert not mixer.is_playing()
        assert mixer.trigger(b, clip_b, now=10.5).accepted

    def test_cut_stops_previous_sounds(self, mixer):
        clip_a = make_clip("a", amp=0.3, dur=0.5, rms_db=-18.0)
        clip_b = make_clip("b", amp=0.3, dur=0.5, rms_db=-18.0)
        a = make_sound("a", overlap="stack", cooldown_s=0.0)
        b = make_sound("b", overlap="cut", cooldown_s=0.0)
        mixer.trigger(a, clip_a, now=10.0)
        _mix_n(mixer, 2400)  # a has played 0.05 s
        decision = mixer.trigger(b, clip_b, now=10.5)
        assert decision.accepted
        assert len(decision.cut_instances) == 1
        active = mixer.active_sounds()
        assert [x.sound_id for x in active] == ["b"]
        # Only b is audible from now on.
        out = _mix_n(mixer, 2400)
        assert np.max(np.abs(out)) > 0.0
        expected_peak = 0.3 * 10 ** (decision.gain_db / 20.0)
        assert float(np.max(np.abs(out))) == pytest.approx(expected_peak, rel=0.05)

    def test_stack_keeps_both(self, mixer):
        clip_a = make_clip("a", dur=0.5, rms_db=-18.0)
        clip_b = make_clip("b", dur=0.5, rms_db=-18.0)
        a = make_sound("a", overlap="stack", cooldown_s=0.0)
        b = make_sound("b", overlap="stack", cooldown_s=0.0)
        mixer.trigger(a, clip_a, now=10.0)
        _mix_n(mixer, 2400)
        d = mixer.trigger(b, clip_b, now=10.5)
        assert d.accepted and d.cut_instances == []
        assert {x.sound_id for x in mixer.active_sounds()} == {"a", "b"}

    def test_cut_decision_lists_instance_ids(self, mixer):
        clip = make_clip("a", dur=0.5, rms_db=-18.0)
        a = make_sound("a", overlap="stack", cooldown_s=0.0)
        b = make_sound("b", overlap="cut", cooldown_s=0.0)
        first = mixer.trigger(a, clip, now=1.0)
        mixer.trigger(a, clip, now=1.1, bypass_cooldown=True)
        second = mixer.trigger(b, clip, now=1.5)
        assert first.instance_id in second.cut_instances
        assert len(second.cut_instances) == 2


class TestPanicAndStop:
    def test_panic_rejects_and_silences_output(self, mixer, fake_clock):
        clip = make_clip("s", amp=0.4, dur=0.3, rms_db=-18.0)
        sound = make_sound("s", overlap="stack", cooldown_s=0.0)
        mixer.trigger(sound, clip, now=10.0)
        mixer.set_panic(True)
        assert mixer.panic
        assert mixer.active_sounds() == []
        voice = np.full(480, 0.1, dtype=np.float32)
        out = mixer.mix(480, voice)
        assert float(np.max(np.abs(out))) == 0.0
        assert mixer.trigger(sound, clip, now=10.1).reason == "panic"
        mixer.set_panic(False)
        out2 = mixer.mix(480, voice)
        assert float(np.max(np.abs(out2))) > 0.0

    def test_stop_instance_cancels_sound(self, mixer):
        clip = make_clip("s", amp=0.4, dur=0.3, rms_db=-18.0)
        sound = make_sound("s", overlap="stack", cooldown_s=0.0)
        decision = mixer.trigger(sound, clip, now=10.0)
        assert mixer.stop_instance(decision.instance_id) is True
        assert mixer.active_sounds() == []
        out = mixer.mix(480)
        assert float(np.max(np.abs(out))) == 0.0
        assert mixer.stop_instance(decision.instance_id) is False

    def test_cut_all_stops_sounds(self, mixer):
        clip = make_clip("s", amp=0.4, dur=0.3, rms_db=-18.0)
        a = make_sound("a", overlap="stack", cooldown_s=0.0)
        mixer.trigger(a, clip, now=10.0, bypass_cooldown=True)
        mixer.trigger(a, clip, now=10.0, bypass_cooldown=True)
        stopped = mixer.cut_all()
        assert len(stopped) == 2
        assert mixer.active_sounds() == []

    def test_mix_advances_and_removes_finished_sound(self, mixer):
        clip = make_clip("s", amp=0.3, dur=0.05, rms_db=-18.0)  # 2400 frames
        sound = make_sound("s", overlap="stack", cooldown_s=0.0)
        mixer.trigger(sound, clip, now=10.0)
        assert mixer.is_playing("s")
        _mix_n(mixer, 240, 10)  # exactly 2400 frames
        assert not mixer.is_playing("s")
        assert mixer.active_sounds() == []
        tail = mixer.mix(240)
        assert float(np.max(np.abs(tail))) == 0.0


import pytest  # noqa: E402  (used in approx assertions)
