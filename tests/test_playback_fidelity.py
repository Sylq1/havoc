"""Playback-fidelity tests: the app must play the owner MP3s without quality loss.

The originals live in data/owner_sounds.  During playback the app may
resample a file to the 48 kHz mixer rate when its native rate differs, and it
may apply ONE constant linear volume gain.  It must not trim, fade, soft-limit,
downsample, downmix, re-encode or otherwise change the waveform.  Vosk's
16 kHz speech downsampler must stay on the voice path and never touch sounds.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf
from scipy.signal import resample_poly

from havoc.audio.clips import ClipCache
from havoc.audio.dsp import VoiceProcessor
from havoc.audio.engine import AudioEngine, EngineConfig
from havoc.audio.mixer import MixerSettings, SoundMixer
from havoc.models import Sound
from havoc.normalization import TARGET_SR, gated_rms_db, peak_db

ROOT = Path(__file__).resolve().parent.parent
PACKS_DIR = ROOT / "data" / "packs"
OWNER_DIR = ROOT / "data" / "owner_sounds"
BLOCK = 240

pytestmark = pytest.mark.skipif(
    not (PACKS_DIR / "arcade-classics" / "pack.json").is_file(),
    reason="default sound packs not generated (run scripts/generate_default_sounds.py)",
)


def _pack_sounds() -> list[SimpleNamespace]:
    result: list[SimpleNamespace] = []
    for pj in sorted(PACKS_DIR.glob("*/pack.json")):
        pack = json.loads(pj.read_text(encoding="utf-8"))
        for meta in pack["sounds"]:
            result.append(
                SimpleNamespace(
                    id=meta["id"],
                    title=meta["title"],
                    path=PACKS_DIR / pack["id"] / meta["file"],
                    original=OWNER_DIR / f"{meta['id']}.mp3",
                )
            )
    return result


@pytest.fixture(scope="module")
def sounds() -> list[SimpleNamespace]:
    return _pack_sounds()


@pytest.fixture(scope="module")
def clips(sounds) -> dict[str, object]:
    cache = ClipCache()
    return {s.id: cache.load(s.id, s.title, s.path) for s in sounds}


def _reference_playback(original: Path) -> tuple[np.ndarray, float]:
    """Independent reference: original decode -> stereo -> 48 kHz -> one gain."""
    data, sr = sf.read(str(original), dtype="float32", always_2d=True)
    if data.shape[1] == 1:
        x = np.repeat(data, 2, axis=1)
    elif data.shape[1] == 2:
        x = data
    else:
        x = np.mean(data, axis=1, keepdims=True).repeat(2, axis=1).astype(np.float32)
    if sr != TARGET_SR:
        g = np.gcd(int(sr), TARGET_SR)
        x = resample_poly(x, TARGET_SR // g, sr // g, axis=0).astype(np.float32)
    # Independent target: -18 dBFS active RMS, capped so the peak is <= -1 dBFS.
    mono = x.mean(axis=1).astype(np.float64)
    frame = max(1, int(TARGET_SR * 20 / 1000))
    n_frames = mono.size // frame
    if n_frames:
        frames = mono[: n_frames * frame].reshape(n_frames, frame)
        frame_rms = np.sqrt(np.mean(frames * frames, axis=1))
        active = frame_rms[frame_rms > 10 ** (-45 / 20)]
        if active.size:
            rms_lin = float(np.sqrt(np.mean(active ** 2)))
            active_db = 20.0 * np.log10(max(rms_lin, 1e-12))
            gain = 10 ** ((-18.0 - active_db) / 20.0)
        else:
            gain = 1.0
    else:
        rms_lin = float(np.sqrt(np.mean(mono ** 2))) if mono.size else 0.0
        active_db = 20.0 * np.log10(max(rms_lin, 1e-12))
        gain = 10 ** ((-18.0 - active_db) / 20.0) if active_db > -100.0 else 1.0
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if peak > 0.0:
        gain = min(gain, 10 ** (-1.0 / 20.0) / peak)
    return (x * gain).astype(np.float32), float(gain)


class TestClipLoadingFidelity:
    def test_every_owner_sound_loads_as_original_times_one_gain(self, sounds, clips):
        for sound in sounds:
            expected, gain = _reference_playback(sound.original)
            clip = clips[sound.id]
            assert clip.samples.shape == expected.shape, sound.id
            assert clip.samples.dtype == np.float32, sound.id
            # Direct waveform equality: only resampling (if the native rate is
            # not 48 kHz) and one scalar gain, nothing else.
            np.testing.assert_allclose(
                clip.samples, expected, rtol=0.0, atol=1e-5, err_msg=sound.id
            )
            best = float(
                np.sum(clip.samples.astype(np.float64) * expected.astype(np.float64))
                / max(np.sum(expected.astype(np.float64) ** 2), 1e-20)
            )
            assert best == pytest.approx(1.0, abs=2e-5), sound.id
            residual = clip.samples - expected * best
            rel = float(np.max(np.abs(residual))) / max(float(np.max(np.abs(expected))), 1e-9)
            assert rel < 1e-5, (sound.id, rel)
            assert gain > 0.0, sound.id
            assert peak_db(clip.samples) <= -1.0 + 1e-3, (sound.id, peak_db(clip.samples))
            assert abs(clip.duration_s - expected.shape[0] / TARGET_SR) < 1e-6, sound.id

    def test_no_downsampling_to_16k_or_forced_mono(self, clips):
        assert clips["explosion"].samples.shape[0] == pytest.approx(1.513 * TARGET_SR, abs=240)
        for sid, clip in clips.items():
            assert clip.samples.ndim == 2 and clip.samples.shape[1] == 2, sid
            # 16 kHz would have only 1/3 of the samples of the 48 kHz reference.
            assert clip.samples.shape[0] > 0.05 * TARGET_SR, sid

    def test_stereo_width_of_original_is_kept(self, sounds, clips):
        for sound in sounds:
            original, sr = sf.read(str(sound.original), dtype="float32", always_2d=True)
            if sr == 48000 and original.shape[1] == 2:
                # No resampling: the difference signal must be a pure gain.
                left = clips[sound.id].samples[:, 0]
                right = clips[sound.id].samples[:, 1]
                orig_diff = original[:, 0] - original[:, 1]
                new_diff = left - right
                gain = _reference_playback(sound.original)[1]
                np.testing.assert_allclose(new_diff, orig_diff * gain, atol=2e-6, err_msg=sound.id)
                assert float(np.max(np.abs(left - right))) > 0.0, sound.id


def _make_engine(*, on_voice_pcm=None, blocksize: int = BLOCK):
    settings = MixerSettings(
        loudness_match_enabled=False,
        output_ceiling_db=-1.0,
        global_cooldown_s=0.0,
        voice_gain_db=0.0,
    )
    mixer = SoundMixer(settings, sr=TARGET_SR, clock=lambda: 1.0)
    processor = VoiceProcessor(
        sr=TARGET_SR,
        blocksize=blocksize,
        highpass_enabled=False,
        denoise_enabled=False,
        gate_enabled=False,
    )
    engine = AudioEngine(
        mixer,
        processor,
        EngineConfig(blocksize=blocksize, sample_rate=TARGET_SR),
        on_voice_pcm=on_voice_pcm,
        clock=lambda: 1.0,
    )
    return engine, mixer


class TestPlaybackChainFidelity:
    def test_engine_output_equals_clip_for_all_32_sounds(self, sounds, clips):
        engine, mixer = _make_engine(blocksize=1_000_000)
        for sound in sounds:
            clip = clips[sound.id]
            model = Sound(
                id=sound.id,
                title=sound.title,
                file=f"sounds/{sound.id}.mp3",
                cooldown_s=0.0,
                overlap="stack",
                volume_trim_db=0.0,
            )
            decision = engine.trigger(model, clip, now=1.0, bypass_cooldown=True)
            assert decision.accepted and decision.gain_db == 0.0, sound.id
            out = engine.process_block(np.zeros(clip.samples.shape[0], dtype=np.float32), now=1.0)
            assert out.shape == clip.samples.shape, sound.id
            # At -1 dBFS ceiling the clip already fits, so the engine output is
            # exactly the loaded (resampled original x one gain) waveform.
            np.testing.assert_array_equal(out, clip.samples, err_msg=sound.id)
            engine.mixer.set_panic(True)
            engine.mixer.set_panic(False)
            assert mixer.active_sounds() == []

    def test_output_ceiling_is_linear_not_waveshaping(self):
        mixer = SoundMixer(
            MixerSettings(loudness_match_enabled=False, output_ceiling_db=-6.0, voice_gain_db=0.0),
            sr=TARGET_SR,
            clock=lambda: 1.0,
        )
        source = np.linspace(-1.0, 1.0, 480, dtype=np.float32).reshape(-1, 1).repeat(2, axis=1)
        out = mixer.mix(source.shape[0], source[:, 0])
        ceiling = 10 ** (-6.0 / 20.0)
        expected = source * np.float32(ceiling)
        np.testing.assert_allclose(out, expected, atol=1e-6)
        # The ratio between samples stays the same (no tanh compression).
        idx = np.array([0, 120, 240, 360, 479])
        np.testing.assert_allclose(out[idx, 0], source[idx, 0] * ceiling, rtol=1e-5, atol=1e-7)

    def test_48k_stereo_sound_passes_through_unchanged(self, clips):
        clip = clips["explosion"]  # 48 kHz original
        engine, _mixer = _make_engine(blocksize=BLOCK)
        model = Sound(
            id="explosion", title="Explosion", file="sounds/explosion.mp3",
            cooldown_s=0.0, overlap="cut", volume_trim_db=0.0,
        )
        decision = engine.trigger(model, clip, now=1.0, bypass_cooldown=True)
        assert decision.accepted
        blocks = []
        remaining = clip.samples.shape[0]
        while remaining > 0:
            n = min(BLOCK, remaining)
            raw = np.zeros(n, dtype=np.float32)
            blocks.append(engine.process_block(raw, now=1.0))
            remaining -= n
        out = np.concatenate(blocks, axis=0)
        np.testing.assert_array_equal(out, clip.samples)
        # And the clip is the decoded 48 kHz original times one linear gain.
        original, sr = sf.read(str(OWNER_DIR / "explosion.mp3"), dtype="float32", always_2d=True)
        assert sr == TARGET_SR
        ratios = clip.samples / np.where(np.abs(original) > 1e-3, original, np.nan)
        finite = ratios[np.isfinite(ratios)]
        assert float(np.std(finite)) < 1e-7
        assert float(np.median(finite)) != 0.0


class TestVoskIsolation:
    def test_16k_voice_feed_does_not_alter_sound_output(self, clips):
        clip = clips["laser-zap"]
        chunks: list[bytes] = []
        engine_with_vosk, _ = _make_engine(on_voice_pcm=chunks.append)
        engine_no_vosk, _ = _make_engine()
        model = Sound(
            id="laser-zap", title="Laser Zap", file="sounds/laser-zap.mp3",
            cooldown_s=0.0, overlap="stack", volume_trim_db=0.0,
        )
        for engine in (engine_with_vosk, engine_no_vosk):
            assert engine.trigger(model, clip, now=1.0, bypass_cooldown=True).accepted
        rng = np.random.default_rng(7)
        outs_a: list[np.ndarray] = []
        outs_b: list[np.ndarray] = []
        for i in range(20):
            raw = (0.05 * rng.standard_normal(BLOCK)).astype(np.float32)
            outs_a.append(engine_with_vosk.process_block(raw, now=1.0 + i * 0.005))
            outs_b.append(engine_no_vosk.process_block(raw, now=1.0 + i * 0.005))
        np.testing.assert_array_equal(np.concatenate(outs_a), np.concatenate(outs_b))
        # Vosk gets 16 kHz PCM16 (80 samples per 240-sample 48 kHz block) and
        # the playback path remains at 48 kHz stereo.
        assert len(chunks) == 20
        assert all(len(c) == 80 * 2 for c in chunks), [len(c) for c in chunks]
        assert engine_with_vosk.sr == 48000
        # Playback stayed at 48 kHz stereo: each 240-frame output block is stereo.
        assert outs_a[0].shape == (BLOCK, 2)
        assert engine_with_vosk.mixer.sr == 48000
