"""SoundMixer block mixing: voice pass-through, stereo, limiter, gain staging."""

from __future__ import annotations

import numpy as np
import pytest
from conftest import make_clip, make_samples, make_sound

from havoc.audio.mixer import MixerSettings, SoundClip, SoundMixer, soft_limit


class TestVoicePassThrough:
    def test_voice_is_duplicated_to_both_channels(self, mixer):
        voice = make_samples(amp=0.25, freq=300.0, dur=0.01, channels=1)
        out = mixer.mix(voice.size, voice)
        assert out.shape == (voice.size, 2)
        assert out.dtype == np.float32
        np.testing.assert_allclose(out[:, 0], voice, atol=1e-6)
        np.testing.assert_allclose(out[:, 1], voice, atol=1e-6)

    def test_voice_gain_applied(self, fake_clock):
        m = SoundMixer(MixerSettings(voice_gain_db=-6.0, output_ceiling_db=0.0), clock=fake_clock)
        voice = np.full(240, 0.5, dtype=np.float32)
        out = m.mix(240, voice)
        assert float(out[10, 0]) == pytest.approx(0.5 * 10 ** (-6.0 / 20.0), rel=1e-3)

    def test_silence_without_voice_or_sounds(self, mixer):
        out = mixer.mix(240)
        assert out.shape == (240, 2)
        assert float(np.max(np.abs(out))) == 0.0

    def test_stereo_voice_input_is_downmixed(self, mixer):
        voice = make_samples(amp=0.2, dur=0.01, channels=2)
        out = mixer.mix(voice.shape[0], voice)
        assert out.shape == (voice.shape[0], 2)
        assert float(np.max(np.abs(out))) > 0.05

    def test_short_voice_block_is_padded(self, mixer):
        voice = np.full(100, 0.2, dtype=np.float32)
        out = mixer.mix(240, voice)
        assert out.shape == (240, 2)
        assert float(np.max(np.abs(out[150:]))) == 0.0


class TestSoundMixing:
    def test_sound_added_to_both_channels(self, mixer):
        clip = make_clip("s", amp=0.25, dur=0.01, rms_db=-18.0)
        sound = make_sound("s", overlap="stack", cooldown_s=0.0)
        d = mixer.trigger(sound, clip, now=1.0, bypass_cooldown=True)
        out = mixer.mix(240)
        expected = clip.samples[:240] * 10 ** (d.gain_db / 20.0)
        np.testing.assert_allclose(out, expected, atol=1e-5)

    def test_continuous_playback_across_blocks(self, mixer):
        clip = make_clip("s", amp=0.2, dur=0.02, rms_db=-18.0)  # 960 frames
        sound = make_sound("s", overlap="stack", cooldown_s=0.0)
        d = mixer.trigger(sound, clip, now=1.0, bypass_cooldown=True)
        blocks = [mixer.mix(240) for _ in range(4)]
        out = np.concatenate(blocks, axis=0)
        expected = clip.samples * 10 ** (d.gain_db / 20.0)
        np.testing.assert_allclose(out, expected, atol=1e-5)

    def test_two_stacked_sounds_sum(self, mixer):
        c1 = make_clip("a", amp=0.1, dur=0.01, rms_db=-18.0)
        c2 = make_clip("b", amp=0.1, dur=0.01, rms_db=-18.0)
        s1 = make_sound("a", overlap="stack", cooldown_s=0.0)
        s2 = make_sound("b", overlap="stack", cooldown_s=0.0)
        d1 = mixer.trigger(s1, c1, now=1.0, bypass_cooldown=True)
        d2 = mixer.trigger(s2, c2, now=1.0, bypass_cooldown=True)
        out = mixer.mix(240)
        expected = (c1.samples[:240] * 10 ** (d1.gain_db / 20) + c2.samples[:240] * 10 ** (d2.gain_db / 20))
        np.testing.assert_allclose(out, expected, atol=1e-5)


class TestOutputLimiter:
    def test_soft_limit_never_exceeds_ceiling(self):
        x = np.linspace(-5, 5, 10001, dtype=np.float32)
        y = soft_limit(x, 0.891)
        assert float(np.max(np.abs(y))) <= 0.891 + 1e-6

    def test_soft_limit_transparent_below_ceiling(self):
        x = np.linspace(-0.5, 0.5, 1001, dtype=np.float32)
        y = soft_limit(x, 0.891)
        assert y is x

    def test_soft_limit_is_linear_scaling_not_waveshaping(self):
        x = np.array([-2.0, -1.0, -0.5, 0.5, 1.0, 2.0], dtype=np.float32)
        y = soft_limit(x, 0.5)
        # Every sample is multiplied by the same factor; ratios stay intact.
        np.testing.assert_allclose(y, x * 0.25, atol=1e-7)
        np.testing.assert_allclose(y / y[-1], x / x[-1], rtol=1e-6)

    def test_mixer_output_respects_ceiling(self, fake_clock):
        m = SoundMixer(MixerSettings(output_ceiling_db=-1.0, loudness_match_enabled=False), clock=fake_clock)
        clip = make_clip("s", amp=0.95, dur=0.01, rms_db=-18.0)
        sound = make_sound("s", volume_trim_db=12.0, overlap="stack", cooldown_s=0.0)
        m.trigger(sound, clip, now=1.0, voice_rms_db=-5.0, bypass_cooldown=True)
        out = m.mix(240, np.full(240, 0.8, dtype=np.float32))
        ceiling = 10 ** (-1.0 / 20.0)
        assert float(np.max(np.abs(out))) <= ceiling + 1e-5
        assert float(np.max(np.abs(out))) > 0.8  # loud, not gated to silence

    def test_ceiling_zero_produces_silence(self, fake_clock):
        m = SoundMixer(MixerSettings(output_ceiling_db=0.0))
        m.update_settings(MixerSettings(output_ceiling_db=-120.0))
        out = m.mix(240, np.full(240, 0.5, dtype=np.float32))
        assert float(np.max(np.abs(out))) == pytest.approx(0.0, abs=1e-5)


class TestSoundClip:
    def test_mono_samples_become_stereo(self):
        clip = SoundClip(id="x", title="X", samples=np.zeros(100, dtype=np.float32))
        assert clip.samples.shape == (100, 2)

    def test_rms_and_peak_measured_when_not_given(self):
        s = make_samples(amp=0.5, dur=0.1)
        clip = SoundClip(id="x", title="X", samples=s, rms_db=-18.0, peak_db=-1.0)
        # rms_db=-18.0 & peak_db=-1.0 is the "unknown" sentinel -> measured
        assert clip.rms_db == pytest.approx(20 * np.log10(0.5 / np.sqrt(2)), abs=0.05)
        assert clip.peak_db == pytest.approx(20 * np.log10(0.5), abs=0.05)

    def test_explicit_measurements_kept(self):
        s = make_samples(amp=0.5, dur=0.1)
        clip = SoundClip(id="x", title="X", samples=s, rms_db=-12.3, peak_db=-3.2)
        assert clip.rms_db == -12.3 and clip.peak_db == -3.2
        assert clip.duration_s == pytest.approx(0.1)
