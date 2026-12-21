"""Streaming voice DSP: high-pass, gate, spectral denoiser, chain, downsampler."""

from __future__ import annotations

import numpy as np
import pytest

from havoc.audio.dsp import (
    Downsampler,
    HighPassFilter,
    NoiseGate,
    SpectralDenoiser,
    VoiceLevelTracker,
    VoiceProcessor,
    block_peak_db,
    block_rms_db,
    db_to_lin,
    lin_to_db,
)

SR = 48000
BLOCK = 240


def rms_db(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=np.float64)
    return 20.0 * np.log10(max(float(np.sqrt(np.mean(x * x))), 1e-12))


def tone(freq: float, amp: float, dur: float, sr: int = SR, phase: float = 0.0) -> np.ndarray:
    t = np.arange(int(sr * dur), dtype=np.float64) / sr
    return (amp * np.sin(2 * np.pi * freq * t + phase)).astype(np.float32)


def noise(n: int, rms_amp: float, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(n)
    return (x / np.sqrt(np.mean(x * x)) * rms_amp).astype(np.float32)


def stream(proc, x: np.ndarray, block: int = BLOCK) -> np.ndarray:
    outs = []
    for i in range(0, len(x), block):
        chunk = x[i : i + block]
        if len(chunk) == 0:
            continue
        outs.append(proc(chunk))
    return np.concatenate(outs) if outs else np.zeros(0, dtype=np.float32)


class TestHelpers:
    def test_db_conversions(self):
        assert lin_to_db(1.0) == pytest.approx(0.0)
        assert lin_to_db(0.5) == pytest.approx(-6.0206, abs=1e-3)
        assert lin_to_db(0.0) == pytest.approx(-240.0)
        assert db_to_lin(-6.0206) == pytest.approx(0.5, rel=1e-3)

    def test_block_levels(self):
        block = np.full(240, 0.5, dtype=np.float32)
        assert block_rms_db(block) == pytest.approx(-6.02, abs=0.01)
        assert block_peak_db(block) == pytest.approx(-6.02, abs=0.01)
        assert block_rms_db(np.zeros(0)) == -120.0
        assert block_peak_db(np.zeros(0)) == -120.0
        sine = tone(1000.0, 0.2, 0.1)
        assert block_peak_db(sine) == pytest.approx(-13.98, abs=0.1)
        assert block_rms_db(sine) == pytest.approx(-16.99, abs=0.1)


class TestHighPass:
    def test_attenuates_low_frequencies(self):
        hp = HighPassFilter(80.0, SR)
        low = stream(hp.process, tone(30.0, 0.2, 1.0))
        assert rms_db(low[SR // 2 :]) < rms_db(tone(30.0, 0.2, 0.5)) - 15.0

    def test_passes_speech_frequencies(self):
        hp = HighPassFilter(80.0, SR)
        x = tone(1000.0, 0.2, 1.0)
        y = stream(hp.process, x)
        assert abs(rms_db(y[SR // 2 :]) - rms_db(x[SR // 2 :])) < 0.3

    def test_state_is_continuous_across_blocks(self):
        hp = HighPassFilter(80.0, SR)
        x = tone(440.0, 0.3, 0.2)
        whole = hp.process(x)
        hp.reset()
        blocks = np.concatenate([hp.process(x[i : i + 240]) for i in range(0, len(x), 240)])
        np.testing.assert_allclose(whole, blocks, atol=1e-5)

    def test_empty_block(self):
        assert HighPassFilter().process(np.zeros(0, dtype=np.float32)).size == 0


class TestNoiseGate:
    def _gate(self, **kw):
        params = dict(sr=SR, threshold_db=-30.0, attack_ms=5.0, release_ms=20.0, floor_db=-40.0, hysteresis_db=6.0)
        params.update(kw)
        return NoiseGate(**params)

    def test_opens_on_loud_block(self):
        gate = self._gate()
        assert not gate.is_open
        gate.process(np.full(240, 0.1, dtype=np.float32))  # -20 dB
        assert gate.is_open

    def test_stays_closed_on_quiet_blocks(self):
        gate = self._gate()
        quiet = np.full(240, 0.01, dtype=np.float32)  # -40 dB
        for _ in range(10):
            gate.process(quiet)
        assert not gate.is_open
        assert gate.gain <= db_to_lin(-40.0) + 1e-3

    def test_attenuates_quiet_signal_towards_floor(self):
        gate = self._gate(release_ms=5.0)
        quiet = np.full(240, 0.01, dtype=np.float32)
        out = gate.process(quiet)
        assert rms_db(out) < -75.0  # -40 dB input, ~ -40 dB floor

    def test_attack_fades_in(self):
        gate = self._gate(attack_ms=10.0)
        loud = np.full(240, 0.2, dtype=np.float32)
        outs = [gate.process(loud) for _ in range(8)]
        # Gain starts near the closed floor and rises every attack block.
        assert 0.010 < float(outs[0][0]) < float(outs[1][0]) < float(outs[2][0]) < 0.2
        assert float(outs[-1][0]) == pytest.approx(0.2, abs=0.02)  # settled at ~1.0

    def test_hysteresis_keeps_gate_open_in_dip(self):
        gate = self._gate(threshold_db=-30.0, hysteresis_db=6.0, release_ms=200.0)
        gate.process(np.full(240, 0.2, dtype=np.float32))  # opens
        assert gate.is_open
        gate.process(np.full(240, 0.035, dtype=np.float32))  # -29 dB? no: -29.1 -> above threshold
        assert gate.is_open
        gate.process(np.full(240, 0.03, dtype=np.float32))  # about -30.5 dB: below threshold, above -36
        assert gate.is_open
        gate.process(np.full(240, 0.005, dtype=np.float32))  # -46 dB: below threshold - hysteresis
        assert not gate.is_open

    def test_release_closes_and_reset(self):
        gate = self._gate(release_ms=2.0)
        gate.process(np.full(240, 0.2, dtype=np.float32))
        quiet = np.full(240, 0.0001, dtype=np.float32)
        for _ in range(40):
            gate.process(quiet)
        assert not gate.is_open
        assert gate.gain == pytest.approx(db_to_lin(-40.0), rel=0.02)
        gate.reset()
        assert gate.gain == pytest.approx(db_to_lin(-40.0))

    def test_empty_block(self):
        gate = self._gate()
        assert gate.process(np.zeros(0, dtype=np.float32)).size == 0


class TestSpectralDenoiser:
    def test_latency_is_one_hop(self):
        den = SpectralDenoiser(SR, hop_size=BLOCK)
        assert den.latency_samples == BLOCK
        x = np.zeros(SR // 2, dtype=np.float32)
        x[1200] = 0.9  # block 5
        y = stream(den.process, x)
        assert len(y) == len(x)
        np.testing.assert_allclose(y[:1440], 0.0, atol=1e-7)
        assert abs(float(y[1440])) > 0.05  # impulse appears one hop (240 samples) later

    def test_latency_scales_with_block_size(self):
        assert SpectralDenoiser(SR, hop_size=480).latency_samples == 480
        assert SpectralDenoiser(SR, hop_size=960).latency_samples == 960

    def test_reduces_stationary_noise(self):
        den = SpectralDenoiser(SR, hop_size=BLOCK, strength_db=12.0)
        n = noise(SR * 2, db_to_lin(-42.0))
        y = stream(den.process, n)
        out_db = rms_db(y[-SR // 2 :])
        in_db = rms_db(n[-SR // 2 :])
        assert in_db == pytest.approx(-42.0, abs=0.5)
        assert out_db < in_db - 8.0
        assert out_db > -90.0  # floor, not digital silence

    def test_preserves_speech_band_tone(self):
        den = SpectralDenoiser(SR, hop_size=BLOCK, strength_db=12.0)
        # First second: room noise only, so the denoiser learns the noise floor.
        stream(den.process, noise(SR, db_to_lin(-42.0), seed=3))
        background = noise(SR * 2, db_to_lin(-42.0), seed=4)
        voice = tone(1000.0, db_to_lin(-20.0) * np.sqrt(2.0), 2.0)  # -20 dBFS RMS
        x = (background + voice).astype(np.float32)
        y = stream(den.process, x)
        # Compare the 1 kHz spectral peak of input and output in steady state.
        seg_in = x[-SR:]
        seg_out = y[-SR:]
        win = np.hanning(len(seg_in))
        spec_in = np.abs(np.fft.rfft(seg_in * win))
        spec_out = np.abs(np.fft.rfft(seg_out * win))
        k = int(round(1000.0 * len(seg_in) / SR))
        a_in = float(spec_in[k - 2 : k + 3].max())
        a_out = float(spec_out[k - 2 : k + 3].max())
        gain_db = 20.0 * np.log10(a_out / a_in)
        assert abs(gain_db) < 1.0  # 1 kHz tone changed < 1 dB

    def test_stream_alignment_arbitrary_block_sizes(self):
        den = SpectralDenoiser(SR, hop_size=BLOCK)
        rng = np.random.default_rng(1)
        x = rng.standard_normal(5000).astype(np.float32) * 0.01
        outs = [den.process(x[i : i + 100]) for i in range(0, len(x), 100)]
        y = np.concatenate(outs)
        assert len(y) == len(x)
        assert all(len(o) == len(x[i : i + 100]) for i, o in zip(range(0, len(x), 100), outs))

    def test_reset_and_flush(self):
        den = SpectralDenoiser(SR, hop_size=BLOCK)
        x = noise(SR, 0.01)
        y = stream(den.process, x)
        tail = den.flush()
        assert len(tail) == BLOCK
        # The flushed hop carries the newest audio, not silence.
        assert rms_db(tail) > -60.0
        assert len(y) == len(x)
        assert den._noise_psd is None
        assert den.flush().size == 0
        assert den.process(np.zeros(0, dtype=np.float32)).size == 0


class TestVoiceProcessor:
    def _processor(self, **kw):
        params = dict(sr=SR, blocksize=BLOCK)
        params.update(kw)
        return VoiceProcessor(**params)

    def test_default_latency_under_20ms(self):
        vp = self._processor()
        assert vp.latency_samples == 240
        assert vp.latency_ms == pytest.approx(5.0)
        assert vp.latency_ms < 20.0

    def test_chain_reduces_noise(self):
        vp = self._processor()
        n = noise(SR * 2, db_to_lin(-42.0))
        y = stream(vp.process, n)
        assert rms_db(y[-SR // 2 :]) < -50.0

    def test_chain_passes_speech_level(self):
        vp = self._processor()
        # Ambient noise lets the denoiser learn the room before the voice starts.
        bg = noise(SR * 2, db_to_lin(-42.0), seed=5)
        voice = tone(440.0, db_to_lin(-18.0) * np.sqrt(2.0), 2.0)  # -18 dBFS RMS
        stream(vp.process, bg)  # learn the room noise first
        y_voice = stream(vp.process, (bg + voice).astype(np.float32))
        # Skip the first 100 ms (gate attack / denoiser adaptation).
        assert abs(rms_db(y_voice[4800:]) - (-18.0)) < 1.2

    def test_can_disable_every_stage(self):
        vp = self._processor(highpass_enabled=False, denoise_enabled=False, gate_enabled=False)
        assert vp.latency_samples == 0 and vp.latency_ms == 0.0
        x = tone(50.0, 0.2, 0.1)
        np.testing.assert_allclose(stream(vp.process, x), x, atol=1e-6)

    def test_from_settings(self):
        from havoc.config import Settings

        s = Settings(blocksize=480, highpass_enabled=False, denoise_strength_db=6.0, noise_gate_enabled=False, gate_threshold_db=-40.0)
        vp = VoiceProcessor.from_settings(s)
        assert vp.blocksize == 480
        assert vp.highpass is None and vp.gate is None
        assert vp.denoiser is not None and vp.denoiser.hop == 480 and vp.denoiser.strength_db == 6.0
        assert vp.latency_ms == pytest.approx(10.0)

    def test_empty_block_and_reset(self):
        vp = self._processor()
        assert vp.process(np.zeros(0, dtype=np.float32)).size == 0
        vp.process(noise(4800, 0.01))
        vp.reset()
        assert vp.denoiser._noise_psd is None


class TestDownsampler:
    def test_output_length_and_rate(self):
        ds = Downsampler(SR, 16000)
        x = tone(1000.0, 0.5, 0.5)
        y = np.concatenate([ds.process(x[i : i + 240]) for i in range(0, len(x), 240)])
        assert len(y) == 8000  # 0.5 s at 16 kHz
        assert y.dtype == np.int16
        # 1000 Hz over the measured 7600 samples -> 950 zero crossings.
        seg = y[200:-200]
        crossings = int(np.sum(np.diff(np.sign(seg)) != 0))
        assert abs(crossings - 2 * 1000 * len(seg) / 16000) <= 4
        assert 13000 < int(np.max(np.abs(y))) < 17500  # ~0.5 * 32767

    def test_rejects_aliasing_above_8khz(self):
        ds = Downsampler(SR, 16000)
        x = tone(12000.0, 0.5, 0.5)
        y = np.concatenate([ds.process(x[i : i + 240]) for i in range(0, len(x), 240)])
        rms = float(np.sqrt(np.mean(y[200:-200].astype(np.float64) ** 2))) / 32767.0
        assert 20 * np.log10(max(rms, 1e-9)) < -45.0

    def test_non_multiple_block_sizes_keep_alignment(self):
        ds = Downsampler(SR, 16000)
        x = tone(440.0, 0.3, 0.3)
        outs = [ds.process(x[i : i + 100]) for i in range(0, len(x), 100)]
        assert sum(len(o) for o in outs) == 0.3 * 16000

    def test_pcm16_bytes(self):
        ds = Downsampler(SR, 16000)
        pcm = ds.process(tone(440.0, 0.2, 0.05))
        raw = Downsampler.to_pcm16_bytes(pcm)
        assert len(raw) == 2 * len(pcm)
        assert np.frombuffer(raw, dtype=np.int16).tolist() == pcm.tolist()

    def test_invalid_ratio(self):
        with pytest.raises(ValueError):
            Downsampler(44100, 16000)

    def test_empty(self):
        assert Downsampler().process(np.zeros(0)).size == 0


class TestVoiceLevelTracker:
    def test_empty_level_is_floor(self):
        tr = VoiceLevelTracker(0.25)
        assert tr.level() == (-120.0, -120.0)

    def test_windowed_level(self):
        tr = VoiceLevelTracker(window_s=0.25)
        t = 0.0
        for _ in range(60):  # 0.3 s of 0.2 amplitude blocks
            t += 0.005
            tr.add(np.full(240, 0.2), t)
        rms, peak = tr.level()
        assert rms == pytest.approx(-13.98, abs=0.1)
        assert peak == pytest.approx(-13.98, abs=0.1)

    def test_old_blocks_expire(self):
        tr = VoiceLevelTracker(window_s=0.25)
        t = 0.0
        for _ in range(50):  # 0.25 s loud
            t += 0.005
            tr.add(np.full(240, 0.5), t)
        for _ in range(60):  # 0.3 s silence -> everything loud expired
            t += 0.005
            rms, peak = tr.add(np.zeros(240, dtype=np.float32), t)
        assert rms == -120.0 and peak == -120.0

    def test_reset(self):
        tr = VoiceLevelTracker()
        tr.add(np.full(240, 0.2), 1.0)
        tr.reset()
        assert tr.level() == (-120.0, -120.0)

    def test_empty_block_ignored(self):
        tr = VoiceLevelTracker()
        assert tr.add(np.zeros(0), 1.0) == (-120.0, -120.0)
