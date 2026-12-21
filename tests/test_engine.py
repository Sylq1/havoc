"""AudioEngine + VirtualAudioIO: the complete live audio chain without hardware."""

from __future__ import annotations

import time

import numpy as np
import pytest
from conftest import FakeClock, make_clip, make_sound

from havoc.audio.dsp import VoiceProcessor
from havoc.audio.engine import AudioEngine, EngineConfig, VirtualAudioIO
from havoc.audio.mixer import MixerSettings, SoundMixer
from havoc.config import Settings

SR = 48000
BLOCK = 240


def make_engine(*, dsp: bool = False, clock=None, on_scream=None, on_voice_pcm=None, mixer_settings=None, blocksize=BLOCK):
    clock = clock or FakeClock()
    mixer = SoundMixer(
        mixer_settings
        or MixerSettings(loudness_match_enabled=False, output_ceiling_db=0.0, global_cooldown_s=0.0, voice_gain_db=0.0),
        clock=clock,
    )
    processor = VoiceProcessor(sr=SR, blocksize=blocksize, highpass_enabled=dsp, denoise_enabled=dsp, gate_enabled=dsp)
    engine = AudioEngine(
        mixer,
        processor,
        EngineConfig(blocksize=blocksize, sample_rate=SR),
        on_scream=on_scream,
        on_voice_pcm=on_voice_pcm,
        clock=clock,
    )
    return engine, mixer, clock


def feed_blocks(io, clock, engine_value, n, *, dt=0.005):
    outs = []
    for _ in range(n):
        clock.advance(dt)
        raw = np.full(BLOCK, engine_value, dtype=np.float32)
        outs.append(io.feed(raw, now=clock()))
    return outs


class TestVoicePassThrough:
    def test_voice_reaches_primary_output(self):
        engine, _mixer, clock = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        out = io.feed(np.full(BLOCK, 0.1, dtype=np.float32), now=1000.0)
        assert out.shape == (BLOCK, 2)
        np.testing.assert_allclose(out, 0.1, atol=1e-5)
        assert len(io.primary_blocks) == 1
        np.testing.assert_allclose(io.primary, 0.1, atol=1e-5)

    def test_latency_budget_under_20ms(self):
        engine, _mixer, _ = make_engine(dsp=True)
        io = VirtualAudioIO(engine)
        engine.attach(io)
        # 5 ms input block + 5 ms denoiser latency + 5 ms output block = 15 ms.
        assert engine.latency_ms() == pytest.approx(15.0)
        assert engine.metrics().latency_ms < 20.0
        assert io.device_latency_ms == 0.0

    def test_latency_without_denoiser_is_ten_ms(self):
        engine, _mixer, _ = make_engine(dsp=False)
        VirtualAudioIO(engine)
        engine.attach(engine.io or VirtualAudioIO(engine))
        assert engine.latency_ms() == pytest.approx(10.0)

    def test_dsp_chain_output_is_clean_and_bounded(self):
        engine, _mixer, clock = make_engine(dsp=True)
        io = VirtualAudioIO(engine)
        engine.attach(io)
        rng = np.random.default_rng(0)
        noise = (rng.standard_normal(BLOCK) * 0.05).astype(np.float32)
        for _ in range(300):
            clock.advance(0.005)
            raw = noise + (0.2 * np.sin(2 * np.pi * 440.0 * clock() * np.ones(BLOCK))).astype(np.float32)
            out = io.feed(raw, now=clock())
            assert np.all(np.isfinite(out))
        assert float(np.max(np.abs(io.primary))) <= 1.0
        assert engine.metrics().latency_ms == pytest.approx(15.0)


class TestMonitorOutput:
    def test_monitor_copy_scaled_by_volume(self):
        engine, _mixer, _ = make_engine()
        io = VirtualAudioIO(engine, monitor_enabled=True, monitor_volume=0.5)
        engine.attach(io)
        io.feed(np.full(BLOCK, 0.2, dtype=np.float32), now=1000.0)
        np.testing.assert_allclose(io.monitor, 0.1, atol=1e-5)
        metrics = engine.metrics()
        assert metrics.monitor_active and metrics.monitor_name == "Virtual Headphones"

    def test_monitor_disabled_gives_silence(self):
        engine, _mixer, _ = make_engine()
        io = VirtualAudioIO(engine, monitor_enabled=False, monitor_volume=0.9)
        engine.attach(io)
        io.feed(np.full(BLOCK, 0.2, dtype=np.float32), now=1000.0)
        np.testing.assert_allclose(io.monitor, 0.0, atol=1e-6)
        np.testing.assert_allclose(io.primary, 0.2, atol=1e-5)
        assert engine.metrics().monitor_active is False

    def test_live_volume_change(self):
        engine, _mixer, _ = make_engine()
        io = VirtualAudioIO(engine, monitor_enabled=True, monitor_volume=0.25)
        engine.attach(io)
        io.monitor_volume = 0.75
        io.feed(np.full(BLOCK, 0.2, dtype=np.float32), now=1000.0)
        np.testing.assert_allclose(io.monitor, 0.15, atol=1e-5)


class TestTriggerMixing:
    def test_triggered_sound_mixed_into_output(self):
        engine, mixer, clock = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        clip = make_clip("s", amp=0.3, dur=0.05, rms_db=-18.0, peak_db=-12.0)
        sound = make_sound("s", overlap="stack", cooldown_s=0.0)
        decision = engine.trigger(sound, clip, now=1000.0)
        assert decision.accepted and decision.gain_db == 0.0
        out = io.feed(np.zeros(BLOCK, dtype=np.float32), now=1000.0)
        np.testing.assert_allclose(out, clip.samples[:BLOCK], atol=1e-5)
        assert engine.metrics().active_sounds == 1

    def test_voice_and_sound_overlap(self):
        engine, _mixer, _clock = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        clip = make_clip("s", amp=0.2, dur=0.05, rms_db=-18.0, peak_db=-12.0)
        sound = make_sound("s", overlap="stack", cooldown_s=0.0)
        engine.trigger(sound, clip, now=1000.0)
        out = io.feed(np.full(BLOCK, 0.1, dtype=np.float32), now=1000.0)
        np.testing.assert_allclose(out, clip.samples[:BLOCK] + 0.1, atol=1e-5)

    def test_volume_matching_uses_windowed_voice_level(self):
        clock = FakeClock()
        settings = MixerSettings(loudness_match_enabled=True, loudness_offset_db=6.0, output_ceiling_db=0.0, global_cooldown_s=0.0, loudness_max_boost_db=15.0)
        engine, _mixer, _ = make_engine(clock=clock, mixer_settings=settings)
        io = VirtualAudioIO(engine)
        engine.attach(io)
        # Speak at a constant 0.2 amplitude (= -13.98 dBFS RMS) for 0.3 s.
        feed_blocks(io, clock, 0.2, 60)
        level = engine.voice_level_db()
        assert level == pytest.approx(-13.98, abs=0.1)
        clip = make_clip("s", amp=0.1, dur=0.05, rms_db=-18.0, peak_db=-12.0)
        sound = make_sound("s", overlap="stack", cooldown_s=0.0)
        decision = engine.trigger(sound, clip, now=clock())
        assert decision.accepted
        assert decision.gain_db == pytest.approx(level + 6.0 + 18.0, abs=0.1)
        out = io.feed(np.zeros(BLOCK, dtype=np.float32), now=clock())
        peak = float(np.max(np.abs(out)))
        assert peak == pytest.approx(0.1 * 10 ** (decision.gain_db / 20.0), rel=0.02)

    def test_silent_mic_uses_voice_floor(self):
        clock = FakeClock()
        settings = MixerSettings(loudness_match_enabled=True, loudness_offset_db=6.0, loudness_voice_floor_db=-35.0, output_ceiling_db=0.0, global_cooldown_s=0.0)
        engine, _mixer, _ = make_engine(clock=clock, mixer_settings=settings)
        io = VirtualAudioIO(engine)
        engine.attach(io)
        feed_blocks(io, clock, 0.0, 10)
        clip = make_clip("s", amp=0.2, dur=0.05, rms_db=-18.0, peak_db=-12.0)
        sound = make_sound("s", overlap="stack", cooldown_s=0.0)
        decision = engine.trigger(sound, clip, now=clock())
        assert decision.accepted
        assert decision.gain_db == pytest.approx(-35.0 + 6.0 + 18.0)  # -11 dB, audible

    def test_rejected_trigger_when_panic(self):
        engine, mixer, clock = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        mixer.set_panic(True)
        clip = make_clip("s", dur=0.05)
        decision = engine.trigger(make_sound("s"), clip, now=1000.0)
        assert not decision.accepted and decision.reason == "panic"


class TestPanicAndMeters:
    def test_panic_silences_everything(self):
        engine, mixer, _clock = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        clip = make_clip("s", amp=0.3, dur=0.1, rms_db=-18.0, peak_db=-12.0)
        engine.trigger(make_sound("s", overlap="stack", cooldown_s=0.0), clip, now=1000.0)
        mixer.set_panic(True)
        out = io.feed(np.full(BLOCK, 0.3, dtype=np.float32), now=1001.0)
        assert float(np.max(np.abs(out))) == 0.0
        assert engine.metrics().panic is True
        assert engine.metrics().active_sounds == 0
        mixer.set_panic(False)
        out2 = io.feed(np.full(BLOCK, 0.3, dtype=np.float32), now=1002.0)
        assert float(np.max(np.abs(out2))) == pytest.approx(0.3, abs=1e-5)

    def test_meters_follow_input_and_output(self):
        engine, _mixer, clock = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        feed_blocks(io, clock, 0.25, 5)  # -12.04 dBFS
        m = engine.metrics()
        assert m.input_rms_db == pytest.approx(-12.04, abs=0.1)
        assert m.input_peak_db == pytest.approx(-12.04, abs=0.1)
        assert m.output_rms_db == pytest.approx(-12.04, abs=0.1)
        assert m.voice_rms_db == pytest.approx(-12.04, abs=0.1)
        assert m.running is True

    def test_meter_release_decays_after_silence(self):
        engine, _mixer, clock = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        feed_blocks(io, clock, 0.5, 3)  # -6.02 dBFS
        clock.advance(0.5)
        io.feed(np.zeros(BLOCK, dtype=np.float32), now=clock())
        m = engine.metrics()
        assert m.input_rms_db == pytest.approx(-6.02 - 28.0 * 0.5, abs=0.2)
        assert m.output_rms_db == pytest.approx(-6.02 - 28.0 * 0.5, abs=0.2)

    def test_reset_meters(self):
        engine, _mixer, clock = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        feed_blocks(io, clock, 0.3, 3)
        engine.reset_meters()
        assert engine.metrics().input_rms_db == -120.0
        assert engine.metrics().output_rms_db == -120.0

    def test_xruns_and_error_notes(self):
        engine, _mixer, _ = make_engine()
        engine.note_xrun()
        engine.note_xrun()
        engine.note_error("warning text")
        assert engine.metrics().xruns == 2
        assert engine.last_error == "warning text"


class TestScreamIntegration:
    def _settings(self):
        return Settings(
            scream_enabled=True,
            scream_threshold_db=-20.0,
            scream_hold_ms=20.0,
            scream_cooldown_s=5.0,
            blocksize=BLOCK,
        )

    def test_scream_fires_once_with_cooldown(self):
        events = []
        clock = FakeClock()
        engine, _mixer, _ = make_engine(clock=clock, on_scream=lambda: events.append(clock()))
        engine.configure(self._settings())
        io = VirtualAudioIO(engine)
        engine.attach(io)
        feed_blocks(io, clock, 0.5, 12)  # -6 dBFS, louder than -20 dB threshold
        assert len(events) == 1
        # Quiet, then loud again inside the cooldown: no second scream.
        feed_blocks(io, clock, 0.0, 20)
        feed_blocks(io, clock, 0.5, 12)
        assert len(events) == 1
        # After the cooldown a new scream fires.
        clock.advance(5.0)
        feed_blocks(io, clock, 0.0, 2)
        feed_blocks(io, clock, 0.5, 12)
        assert len(events) == 2

    def test_scream_disabled_in_settings(self):
        events = []
        clock = FakeClock()
        engine, _mixer, _ = make_engine(clock=clock, on_scream=lambda: events.append(1))
        settings = self._settings()
        settings.scream_enabled = False
        engine.configure(settings)
        io = VirtualAudioIO(engine)
        engine.attach(io)
        feed_blocks(io, clock, 0.7, 30)
        assert events == []

    def test_on_scream_exception_is_swallowed(self):
        def boom():
            raise RuntimeError("listener exploded")

        clock = FakeClock()
        engine, _mixer, _ = make_engine(clock=clock, on_scream=boom)
        engine.configure(self._settings())
        io = VirtualAudioIO(engine)
        engine.attach(io)
        feed_blocks(io, clock, 0.5, 10)  # must not raise


class TestSpeechFeed:
    def test_processed_voice_fed_as_16k_pcm16(self):
        chunks = []
        engine, _mixer, clock = make_engine(on_voice_pcm=chunks.append)
        io = VirtualAudioIO(engine)
        engine.attach(io)
        feed_blocks(io, clock, 0.1, 6)
        assert len(chunks) == 6
        assert all(isinstance(c, bytes) and len(c) == 160 for c in chunks)  # 80 samples * 2 bytes
        samples = np.frombuffer(b"".join(chunks), dtype=np.int16)
        assert len(samples) == 480
        assert 2000 < int(np.max(np.abs(samples))) < 4000  # ~0.1 * 32767

    def test_pcm_callback_errors_do_not_break_audio(self):
        def bad_cb(_pcm):
            raise RuntimeError("vosk exploded")

        engine, _mixer, clock = make_engine(on_voice_pcm=bad_cb)
        io = VirtualAudioIO(engine)
        engine.attach(io)
        outs = feed_blocks(io, clock, 0.1, 3)
        assert all(np.all(np.isfinite(o)) for o in outs)

    def test_configure_mixer_copies_settings(self):
        engine, mixer, _ = make_engine()
        s = Settings(loudness_offset_db=9.0, global_cooldown_s=0.8, voice_gain_db=-3.0, output_ceiling_db=-2.0, loudness_max_boost_db=12.0, loudness_voice_floor_db=-40.0, loudness_match_enabled=True)
        engine.configure_mixer(s)
        assert mixer.settings.loudness_offset_db == 9.0
        assert mixer.settings.global_cooldown_s == 0.8
        assert mixer.settings.voice_gain_db == -3.0
        assert mixer.settings.output_ceiling_db == -2.0
        assert mixer.settings.loudness_max_boost_db == 12.0
        assert mixer.settings.loudness_voice_floor_db == -40.0
        assert mixer.settings.loudness_match_enabled is True


class TestAttachDetach:
    def test_attach_sets_running_and_metadata(self):
        engine, _mixer, _ = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        assert engine.running and io.started and engine.io is io
        m = engine.metrics()
        assert m.input_name == "Virtual Microphone"
        assert m.primary_name == "Virtual CABLE Input"
        engine.stop()
        assert not engine.running and engine.io is None and not io.started
        assert engine.metrics().running is False

    def test_attach_failure_propagates(self):
        engine, _mixer, _ = make_engine()

        class BrokenIO:
            def start(self):
                raise RuntimeError("no device")

            def stop(self):
                pass

        with pytest.raises(RuntimeError, match="no device"):
            engine.attach(BrokenIO())
        assert engine.running is False

    def test_detach_alias(self):
        engine, _mixer, _ = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        engine.detach()
        assert not engine.running and not io.started

    def test_virtual_io_realtime_thread(self):
        engine, _mixer, _ = make_engine()
        io = VirtualAudioIO(engine, realtime=True, mic_source=lambda idx, frames: np.full(frames, 0.05, dtype=np.float32))
        engine.attach(io)
        deadline = time.monotonic() + 2.0
        while len(io.primary_blocks) < 4 and time.monotonic() < deadline:
            time.sleep(0.005)
        engine.stop()
        assert len(io.primary_blocks) >= 4
        data = io.primary
        np.testing.assert_allclose(data, 0.05, atol=1e-5)


class TestNoVoiceBuffer:
    def test_short_or_empty_block_is_padded(self):
        engine, _mixer, _ = make_engine()
        io = VirtualAudioIO(engine)
        engine.attach(io)
        out = io.feed(np.zeros(100, dtype=np.float32), now=1000.0)
        assert out.shape == (100, 2)  # mixer output follows the input block size
        out_empty = engine.process_block(np.zeros(0, dtype=np.float32), now=1001.0)
        assert out_empty.shape == (BLOCK, 2)
