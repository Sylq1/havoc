"""Audio decoding, trimming and loudness normalisation."""

from __future__ import annotations

import numpy as np
import pytest
import soundfile as sf
from conftest import make_samples

from havoc.normalization import (
    PEAK_CEILING_DB,
    TARGET_SR,
    AudioFormatError,
    db_to_lin,
    decode_file,
    fade_edges,
    gated_rms_db,
    lin_to_db,
    normalize_array,
    normalize_file,
    normalize_file_to_wav,
    normalize_loudness,
    peak_db,
    resample_to,
    rms_db,
    soft_ceiling,
    to_stereo,
    trim_silence,
    write_wav_48k_stereo16,
)


def tone(freq=440.0, amp=0.3, dur=1.0, sr=TARGET_SR, channels=2):
    return make_samples(amp, freq, dur, sr=sr, channels=channels)


def rms_of(x):
    return float(np.sqrt(np.mean(np.asarray(x, dtype=np.float64) ** 2)))


class TestHelpers:
    def test_db_helpers(self):
        assert lin_to_db(1.0) == 0.0
        assert lin_to_db(0.0) == pytest.approx(-240.0)
        assert db_to_lin(0.0) == 1.0
        assert db_to_lin(-20.0) == pytest.approx(0.1)
        assert rms_db(np.zeros(10)) == pytest.approx(-240.0)
        assert peak_db(np.zeros(10)) == pytest.approx(-240.0)
        assert rms_db(tone(amp=0.2, dur=0.5)) == pytest.approx(-16.99, abs=0.05)

    def test_to_stereo(self):
        mono = np.zeros(100, dtype=np.float32)
        stereo = to_stereo(mono)
        assert stereo.shape == (100, 2)
        column = to_stereo(np.ones((100, 1), dtype=np.float32))
        assert column.shape == (100, 2) and np.all(column == 1.0)
        quad = to_stereo(np.ones((100, 4), dtype=np.float32))
        assert quad.shape == (100, 2)
        with pytest.raises(AudioFormatError):
            to_stereo(np.zeros((2, 2, 2)))

    def test_resample_length_and_passthrough(self):
        x = tone(440.0, 0.3, 1.0, sr=44100)
        y = resample_to(x, 44100, 48000)
        assert y.shape == (48000, 2)
        assert y.dtype == np.float32
        same = resample_to(y, 48000, 48000)
        assert same is y
        with pytest.raises(AudioFormatError):
            resample_to(x, 0, 48000)

    def test_resample_preserves_frequency(self):
        x = tone(1000.0, 0.5, 0.5, sr=22050, channels=2)
        y = resample_to(x, 22050, 48000)
        assert len(y) == 24000
        seg = y[2000:-2000, 0]
        crossings = int(np.sum(np.diff(np.sign(seg)) != 0))
        assert abs(crossings - 2 * 1000 * len(seg) / 48000) <= 4  # 1 kHz throughout


class TestGatedRmsAndSilence:
    def test_gated_rms_ignores_silence(self):
        silence = np.zeros((TARGET_SR // 2, 2), dtype=np.float32)
        sine = tone(amp=0.2, dur=0.5)
        both = np.concatenate([silence, sine, silence])
        assert gated_rms_db(both) == pytest.approx(-16.99, abs=0.3)
        assert gated_rms_db(both) > rms_db(both) + 2.0

    def test_gated_rms_all_silence(self):
        assert gated_rms_db(np.zeros((TARGET_SR, 2), dtype=np.float32)) < -100.0
        assert gated_rms_db(np.zeros((0, 2), dtype=np.float32)) == -120.0

    def test_gated_rms_short_signal(self):
        x = tone(amp=0.5, dur=0.005)
        assert gated_rms_db(x) == pytest.approx(rms_db(x), abs=0.2)

    def test_trim_silence(self):
        x = np.concatenate([
            np.zeros((TARGET_SR // 2, 2), dtype=np.float32),
            tone(amp=0.4, dur=0.25),
            np.zeros((TARGET_SR // 2, 2), dtype=np.float32),
        ])
        trimmed = trim_silence(x)
        # 0.25 s of tone plus 12 ms pad on both sides.
        assert trimmed.shape[0] == pytest.approx(0.25 * TARGET_SR + 2 * 0.012 * TARGET_SR, abs=4)
        assert rms_of(trimmed) > 0.2

    def test_trim_silence_all_silent_unchanged(self):
        x = np.zeros((1000, 2), dtype=np.float32)
        assert trim_silence(x).shape == x.shape

    def test_trim_silence_mono_and_empty(self):
        x = np.concatenate([np.zeros(5000, dtype=np.float32), np.full(1000, 0.2, dtype=np.float32), np.zeros(5000, dtype=np.float32)])
        y = trim_silence(x)
        assert y.ndim == 1
        assert len(y) == pytest.approx(1000 + 2 * 0.012 * TARGET_SR, abs=4)
        assert len(trim_silence(np.zeros(0, dtype=np.float32))) == 0

    def test_fade_edges(self):
        x = np.ones((TARGET_SR, 2), dtype=np.float32)
        y = fade_edges(x, ms=6.0)
        assert float(y[0, 0]) == pytest.approx(0.0, abs=1e-4)
        assert float(y[-1, 0]) == pytest.approx(0.0, abs=1e-4)
        assert float(y[TARGET_SR // 2, 0]) == 1.0
        assert fade_edges(np.zeros((0, 2), dtype=np.float32)).shape[0] == 0


class TestLoudness:
    def test_normalize_reaches_target(self):
        x = tone(amp=0.05, dur=1.0)
        y = normalize_loudness(x)
        assert gated_rms_db(y) == pytest.approx(-18.0, abs=0.15)
        assert peak_db(y) <= PEAK_CEILING_DB + 0.05

    def test_normalize_quieter_source_is_reduced(self):
        x = tone(amp=0.8, dur=1.0)  # -1.9 dBFS RMS -> louder than target
        y = normalize_loudness(x)
        assert rms_of(y) < rms_of(x)
        assert gated_rms_db(y) == pytest.approx(-18.0, abs=0.15)

    def test_peak_ceiling_never_exceeded_for_spiky_audio(self):
        rng = np.random.default_rng(0)
        x = np.zeros((TARGET_SR, 2), dtype=np.float32)
        x[rng.integers(0, TARGET_SR, 40)] = 0.95  # sparse huge clicks
        x += (0.0004 * rng.standard_normal((TARGET_SR, 2))).astype(np.float32)
        y = normalize_loudness(x)
        ceiling = db_to_lin(PEAK_CEILING_DB)
        assert peak_db(y) <= PEAK_CEILING_DB + 0.05
        assert float(np.max(np.abs(y))) <= ceiling + 1e-4
        assert gated_rms_db(y) > -32.0  # soft limiter keeps clicks from crushing the level

    def test_silence_unchanged(self):
        y = normalize_loudness(np.zeros((1000, 2), dtype=np.float32))
        assert float(np.max(np.abs(y))) == 0.0

    def test_soft_ceiling_transparent_under_knee(self):
        x = tone(amp=0.3, dur=0.2)
        np.testing.assert_allclose(soft_ceiling(x, -1.0), x, atol=1e-7)

    def test_soft_ceiling_limits(self):
        y = soft_ceiling(np.full((100, 2), 5.0, dtype=np.float32), -1.0)
        assert float(np.max(np.abs(y))) <= db_to_lin(-1.0) + 1e-6


class TestNormalizeArray:
    def test_full_pipeline_from_44k_mono(self):
        x = tone(440.0, 0.05, 0.5, sr=44100, channels=1)
        result = normalize_array(x, 44100)
        assert result.sample_rate == TARGET_SR
        assert result.samples.shape == (24000, 2)
        assert result.samples.dtype == np.float32
        assert result.rms_db == pytest.approx(-18.0, abs=0.4)
        assert result.peak_db <= -0.8
        assert result.duration_s == pytest.approx(0.5, abs=0.01)
        assert result.source_sample_rate == 44100

    def test_long_audio_is_truncated(self):
        x = tone(440.0, 0.1, 13.0, sr=8000, channels=1)
        result = normalize_array(x, 8000)
        assert result.duration_s == pytest.approx(12.0, abs=0.02)

    def test_leading_trailing_silence_removed(self):
        sr = TARGET_SR
        x = np.concatenate([np.zeros(sr, dtype=np.float32), tone(440.0, 0.1, 0.2, channels=1), np.zeros(sr, dtype=np.float32)])
        result = normalize_array(x, sr)
        assert result.duration_s == pytest.approx(0.2, abs=0.05)

    def test_empty_rejected(self):
        with pytest.raises(AudioFormatError):
            normalize_array(np.zeros(0, dtype=np.float32), TARGET_SR)
        with pytest.raises(AudioFormatError):
            normalize_array(None, TARGET_SR)

    def test_too_short_rejected(self):
        with pytest.raises(AudioFormatError):
            normalize_array(tone(440.0, 0.2, 0.01, channels=1), TARGET_SR)

    def test_dc_offset_removed(self):
        x = tone(440.0, 0.1, 0.5, channels=1) + 0.3
        result = normalize_array(x, TARGET_SR)
        assert abs(float(np.mean(result.samples[:, 0]))) < 1e-3

    def test_output_clipped_to_valid_range(self):
        result = normalize_array(tone(440.0, 0.1, 0.3, channels=1), TARGET_SR)
        assert float(np.max(np.abs(result.samples))) <= 1.0


class TestFileIO:
    def test_decode_wav(self, tmp_path):
        src = tmp_path / "tone.wav"
        sf.write(str(src), tone(440.0, 0.3, 0.2, sr=44100, channels=1), 44100)
        data, sr = decode_file(src)
        assert sr == 44100 and data.shape == (8820, 1) and data.dtype == np.float32

    def test_decode_errors(self, tmp_path):
        with pytest.raises(AudioFormatError, match="not found"):
            decode_file(tmp_path / "missing.wav")
        bad = tmp_path / "note.txt"
        bad.write_text("x")
        with pytest.raises(AudioFormatError, match="Unsupported"):
            decode_file(bad)
        corrupt = tmp_path / "corrupt.mp3"
        corrupt.write_bytes(b"not audio at all")
        with pytest.raises(AudioFormatError):
            decode_file(corrupt)
        empty = tmp_path / "empty.wav"
        sf.write(str(empty), np.zeros(0, dtype=np.float32), 48000)
        with pytest.raises(AudioFormatError):
            decode_file(empty)

    def test_write_wav_48k_stereo16(self, tmp_path):
        dest = tmp_path / "sub" / "out.wav"
        x = tone(440.0, 0.3, 0.1)
        write_wav_48k_stereo16(dest, x)
        info = sf.info(str(dest))
        assert (info.samplerate, info.channels, info.subtype) == (48000, 2, "PCM_16")
        back, sr = sf.read(str(dest), dtype="float32")
        assert sr == 48000 and back.shape == x.shape
        np.testing.assert_allclose(back, x, atol=1.0 / 32768.0)

    @pytest.mark.parametrize("ext", [".wav", ".ogg", ".flac", ".mp3"])
    def test_normalize_file_to_wav_formats(self, tmp_path, ext):
        src = tmp_path / f"src{ext}"
        sf.write(str(src), tone(440.0, 0.3, 0.4, sr=22050, channels=1), 22050)
        dest = tmp_path / "out" / "sound.wav"
        result = normalize_file_to_wav(src, dest)
        assert dest.is_file()
        info = sf.info(str(dest))
        assert (info.samplerate, info.channels, info.subtype) == (48000, 2, "PCM_16")
        assert result.rms_db == pytest.approx(-18.0, abs=0.5)
        assert result.duration_s == pytest.approx(0.4, abs=0.05)

    def test_normalize_file_keeps_source(self, tmp_path):
        src = tmp_path / "src.wav"
        sf.write(str(src), tone(440.0, 0.3, 0.3, channels=1), TARGET_SR)
        before = src.read_bytes()
        normalize_file(src)
        assert src.read_bytes() == before
