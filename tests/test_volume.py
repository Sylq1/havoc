"""Dynamic volume matching (voice RMS -> sound gain)."""

from __future__ import annotations

import numpy as np
import pytest
from conftest import make_clip, make_sound, tone_rms_db

from havoc.audio.mixer import MixerSettings, SoundMixer, compute_volume_gain_db


class TestComputeVolumeGain:
    def test_louder_voice_gives_louder_sound(self):
        quiet = compute_volume_gain_db(-30.0, sound_rms_db=-18.0)
        normal = compute_volume_gain_db(-18.0, sound_rms_db=-18.0)
        loud = compute_volume_gain_db(-10.0, sound_rms_db=-18.0)
        assert quiet < normal < loud

    def test_formula_offset(self):
        # voice -20 dB, sensitivity +6 dB, sound base -18 dB -> gain = -20+6-(-18) = +4 dB
        assert compute_volume_gain_db(-20.0, sound_rms_db=-18.0, loudness_offset_db=6.0) == pytest.approx(4.0)

    def test_sensitivity_changes_level(self):
        low = compute_volume_gain_db(-20.0, sound_rms_db=-18.0, loudness_offset_db=0.0)
        high = compute_volume_gain_db(-20.0, sound_rms_db=-18.0, loudness_offset_db=9.0)
        assert high - low == pytest.approx(9.0)

    def test_voice_floor_used_when_silent_or_quiet(self):
        silent = compute_volume_gain_db(-120.0, sound_rms_db=-18.0, loudness_offset_db=6.0, voice_floor_db=-35.0)
        quiet = compute_volume_gain_db(-50.0, sound_rms_db=-18.0, loudness_offset_db=6.0, voice_floor_db=-35.0)
        assert silent == pytest.approx(-35.0 + 6.0 + 18.0)
        assert quiet == pytest.approx(silent)

    def test_still_audible_in_silence(self):
        gain = compute_volume_gain_db(-120.0, sound_rms_db=-18.0, loudness_offset_db=6.0, voice_floor_db=-35.0)
        assert -15.0 < gain < -5.0  # around -11 dB -> sound lands at -29 dBFS, clearly audible

    def test_max_boost_clamped(self):
        gain = compute_volume_gain_db(-5.0, sound_rms_db=-25.0, loudness_offset_db=6.0, max_boost_db=10.0)
        assert gain == pytest.approx(10.0)

    def test_minimum_auto_gain_clamped(self):
        gain = compute_volume_gain_db(-35.0, sound_rms_db=-10.0, loudness_offset_db=0.0, voice_floor_db=-35.0, min_gain_db=-24.0)
        assert gain == pytest.approx(-24.0)

    def test_trim_added_on_top(self):
        base = compute_volume_gain_db(-20.0, sound_rms_db=-18.0, loudness_offset_db=6.0)
        trimmed = compute_volume_gain_db(-20.0, sound_rms_db=-18.0, loudness_offset_db=6.0, trim_db=3.0)
        assert trimmed - base == pytest.approx(3.0)
        negative = compute_volume_gain_db(-20.0, sound_rms_db=-18.0, loudness_offset_db=6.0, trim_db=-6.0)
        assert negative - base == pytest.approx(-6.0)

    def test_trim_clamped(self):
        base = compute_volume_gain_db(-20.0, sound_rms_db=-18.0, matching_enabled=False)
        assert base == 0.0
        assert compute_volume_gain_db(-20.0, sound_rms_db=-18.0, trim_db=99.0, matching_enabled=False) == pytest.approx(12.0)
        assert compute_volume_gain_db(-20.0, sound_rms_db=-18.0, trim_db=-99.0, matching_enabled=False) == pytest.approx(-24.0)

    def test_matching_disabled_uses_trim_only(self):
        assert compute_volume_gain_db(-10.0, sound_rms_db=-18.0, trim_db=2.5, matching_enabled=False) == pytest.approx(2.5)

    def test_higher_base_rms_needs_less_gain(self):
        loud_asset = compute_volume_gain_db(-20.0, sound_rms_db=-12.0)
        quiet_asset = compute_volume_gain_db(-20.0, sound_rms_db=-24.0)
        assert loud_asset < quiet_asset


class TestGainInMixerOutput:
    def _mix_after_trigger(self, mixer: SoundMixer, clip, sound, voice_rms_db: float):
        mixer.trigger(sound, clip, voice_rms_db=voice_rms_db)
        return mixer.mix(clip.samples.shape[0], np.zeros(clip.samples.shape[0], dtype=np.float32))

    def test_mixer_applies_computed_gain(self, mixer, fake_clock):
        amp = 0.2
        # peak_db differs from the "unknown" sentinel so rms_db=-18.0 is kept as given.
        clip = make_clip("s1", amp=amp, dur=0.2, rms_db=-18.0, peak_db=-12.0)
        sound = make_sound("s1", trigger_on_partial=True)
        out = self._mix_after_trigger(mixer, clip, sound, -20.0)
        expected_gain_db = -20.0 + 6.0 - (-18.0)  # +4 dB
        expected_peak = amp * 10 ** (expected_gain_db / 20.0)
        peak = float(np.max(np.abs(out)))
        assert peak == pytest.approx(expected_peak, rel=0.02)

    def test_louder_voice_produces_louder_output(self, mixer, fake_clock):
        clip = make_clip("s1", amp=0.2, dur=0.1, rms_db=-18.0)
        sound = make_sound("s1", cooldown_s=0.0)
        quiet = float(np.max(np.abs(self._mix_after_trigger(mixer, clip, sound, -30.0))))
        fake_clock.advance(1.0)
        mixer.set_panic(False)
        loud = float(np.max(np.abs(self._mix_after_trigger(mixer, clip, sound, -12.0))))
        assert loud > quiet * 3

    def test_matching_disabled_uses_trim(self, fake_clock):
        m = SoundMixer(MixerSettings(loudness_match_enabled=False, output_ceiling_db=0.0), clock=fake_clock)
        clip = make_clip("s1", amp=0.2, dur=0.1, rms_db=-18.0)
        sound = make_sound("s1", volume_trim_db=6.0)
        out = self._mix_after_trigger(m, clip, sound, -10.0)
        assert float(np.max(np.abs(out))) == pytest.approx(0.2 * 10 ** (6.0 / 20.0), rel=0.02)

    def test_trim_raises_output(self, fake_clock):
        clip = make_clip("s1", amp=0.2, dur=0.1, rms_db=-18.0)
        outs = []
        for trim in (-6.0, 0.0, 6.0):
            m = SoundMixer(MixerSettings(output_ceiling_db=0.0), clock=fake_clock)
            sound = make_sound("s1", volume_trim_db=trim)
            outs.append(float(np.max(np.abs(self._mix_after_trigger(m, clip, sound, -18.0)))))
        assert outs[0] < outs[1] < outs[2]

    def test_sound_relative_to_voice_when_voice_present(self, fake_clock):
        # Full mix: voice sine at -20 dBFS RMS + sound triggered with sensitivity +3 dB.
        m = SoundMixer(MixerSettings(loudness_offset_db=3.0, loudness_match_enabled=True, voice_gain_db=0.0, output_ceiling_db=0.0), clock=fake_clock)
        voice = make_clip("v", amp=0.2, dur=0.5).samples
        clip = make_clip("s", amp=0.3, dur=0.5, rms_db=-18.0)
        sound = make_sound("s", volume_trim_db=0.0)
        m.trigger(sound, clip, voice_rms_db=-17.0, now=1000.0)
        out = m.mix(voice.shape[0], voice[:, 0])
        sound_part = out - voice
        voice_rms = float(np.sqrt(np.mean(voice[:, 0] ** 2)))
        sound_rms = float(np.sqrt(np.mean(sound_part[:, 0] ** 2)))
        ratio_db = 20 * np.log10(sound_rms / voice_rms)
        assert ratio_db == pytest.approx(3.0, abs=0.3)
        assert tone_rms_db(0.2) == pytest.approx(-16.99, abs=0.01)
