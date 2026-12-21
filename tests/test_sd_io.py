"""SoundDeviceIO wiring tested with a fake sounddevice module (no hardware)."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from havoc.audio.devices import AudioDeviceError, VBCableNotFoundError
from havoc.audio.engine import AudioEngine, EngineConfig
from havoc.audio.dsp import VoiceProcessor
from havoc.audio.mixer import MixerSettings, SoundMixer
from havoc.audio.sd_io import SoundDeviceIO

SR = 48000
BLOCK = 240

HOSTAPIS = [{"name": "Windows WASAPI"}, {"name": "Windows DirectSound"}, {"name": "Windows WDM-KS"}]
DEVICES = [
    {"name": "Microphone (Realtek Audio)", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 48000.0},
    {"name": "CABLE Input (VB-Audio Virtual Cable)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000.0},
    {"name": "Headphones (Realtek Audio)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000.0},
    {"name": "CABLE Input", "hostapi": 2, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 44100.0},
    {"name": "Speakers (Realtek Audio)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000.0},
    {"name": "USB Microphone", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 44100.0},
]


class FakeStream:
    def __init__(self, kind: str, kwargs: dict) -> None:
        self.kind = kind
        self.kwargs = kwargs
        self.device = kwargs["device"]
        self.channels = kwargs["channels"]
        self.callback = kwargs["callback"]
        self.latency = 0.01  # seconds, like PortAudio's suggested latency
        self.started = False
        self.stopped = False
        self.closed = False
        self.fail_start = False

    def start(self) -> None:
        if self.fail_start:
            raise RuntimeError("device busy")
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.closed = True


class FakeSD:
    def __init__(self, devices=None, hostapis=None, default=(0, 2), fail_output_devices=(), fail_input_devices=()):
        self.devices = DEVICES if devices is None else devices
        self.hostapis = HOSTAPIS if hostapis is None else hostapis
        self.default = SimpleNamespace(device=default)
        self.fail_output_devices = set(fail_output_devices)
        self.fail_input_devices = set(fail_input_devices)
        self.streams: list[FakeStream] = []

    def query_devices(self):
        return self.devices

    def query_hostapis(self):
        return self.hostapis

    def OutputStream(self, **kwargs):
        if kwargs["device"] in self.fail_output_devices:
            raise RuntimeError("Invalid output device")
        stream = FakeStream("out", kwargs)
        self.streams.append(stream)
        return stream

    def InputStream(self, **kwargs):
        if kwargs["device"] in self.fail_input_devices:
            raise RuntimeError("Invalid input device")
        stream = FakeStream("in", kwargs)
        self.streams.append(stream)
        return stream

    def stream(self, kind: str, device: int | None = None) -> FakeStream:
        for s in self.streams:
            if s.kind == kind and (device is None or s.device == device):
                return s
        raise AssertionError(f"no {kind} stream for device {device}")


def make_engine():
    mixer = SoundMixer(MixerSettings(loudness_match_enabled=False, output_ceiling_db=0.0, global_cooldown_s=0.0, voice_gain_db=0.0))
    processor = VoiceProcessor(sr=SR, blocksize=BLOCK, highpass_enabled=False, denoise_enabled=False, gate_enabled=False)
    return AudioEngine(mixer, processor, EngineConfig(blocksize=BLOCK, sample_rate=SR))


def make_io(engine, sd, **kwargs):
    params = dict(
        input_query="",
        primary_query="CABLE Input",
        monitor_query="",
        monitor_enabled=True,
        monitor_volume=0.8,
        sample_rate=SR,
        blocksize=BLOCK,
        sd_module=sd,
    )
    params.update(kwargs)
    return SoundDeviceIO(engine, **params)


def fire_input_callback(io, value=0.1, frames=BLOCK, status=None):
    indata = np.full((frames, 1), value, dtype=np.float32)
    io._input_cb(indata, frames, None, status)


def pull_stream(stream, frames=BLOCK) -> np.ndarray:
    out = np.zeros((frames, 2), dtype=np.float32)
    stream.callback(out, frames, None, None)
    return out


class TestStart:
    def test_start_resolves_devices_and_opens_streams(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd, monitor_volume=0.8)
        engine.attach(io)
        assert engine.running and io.started
        assert [s.kind for s in sd.streams] == ["out", "out", "in"]
        assert sd.stream("out", 1).channels == 2 and sd.stream("out", 1).started
        assert sd.stream("out", 2).started  # default monitor = headphones
        assert sd.stream("in", 0).channels == 1 and sd.stream("in", 0).started
        assert io.info == {
            "input_name": "Microphone (Realtek Audio)",
            "primary_name": "CABLE Input (VB-Audio Virtual Cable)",
            "monitor_name": "Headphones (Realtek Audio)",
            "monitor_active": True,
        }
        assert io.device_latency_ms == pytest.approx(30.0)
        metrics = engine.metrics()
        assert metrics.primary_name == "CABLE Input (VB-Audio Virtual Cable)"
        assert metrics.input_name == "Microphone (Realtek Audio)"
        assert metrics.monitor_active is True
        assert metrics.latency_ms == pytest.approx(40.0)  # 10 ms engine (no denoiser in this test) + 30 ms device
        # Streams were opened with the low-latency 48 kHz settings.
        for s in sd.streams:
            assert s.kwargs["samplerate"] == 48000 and s.kwargs["blocksize"] == BLOCK and s.kwargs["dtype"] == "float32"

    def test_explicit_microphone_and_monitor_queries(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd, input_query="USB", monitor_query="Speakers", monitor_volume=0.4)
        engine.attach(io)
        assert sd.stream("in").device == 5
        assert sd.stream("out", 4) is not None  # Speakers on DirectSound
        assert io.info["monitor_name"] == "Speakers (Realtek Audio)"

    def test_monitor_disabled_opens_two_streams(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd, monitor_enabled=False)
        engine.attach(io)
        assert [s.kind for s in sd.streams] == ["out", "in"]
        assert io.info["monitor_active"] is False
        assert engine.metrics().monitor_active is False

    def test_monitor_failure_keeps_primary_running(self, ctx):
        sd = FakeSD()
        io = make_io(ctx.engine, sd, monitor_query="Missing Headphones", monitor_enabled=True)
        assert ctx.start_audio(io) is True
        assert io.started
        assert [s.kind for s in sd.streams] == ["out", "in"]
        assert "Monitor output disabled" in io.warning
        assert io.warning in ctx.audio_warning
        assert ctx.engine.metrics().monitor_active is False
        events = ctx.drain_events()
        kinds = [e.kind for e in events]
        assert "warning" in kinds and "audio_started" in kinds
        warning = next(e.payload for e in events if e.kind == "warning")
        assert "Monitor output disabled" in warning


class TestMissingDevices:
    def test_missing_vb_cable_raises_clear_error(self):
        devices = [d for d in DEVICES if "cable" not in d["name"].lower()]
        sd = FakeSD(devices=devices)
        engine = make_engine()
        io = make_io(engine, sd)
        with pytest.raises(VBCableNotFoundError) as err:
            engine.attach(io)
        assert "VB-Cable was not found" in str(err.value)
        assert "CABLE Input" in str(err.value)
        assert sd.streams == []
        assert engine.running is False

    def test_missing_microphone_raises(self):
        devices = [d for d in DEVICES if d["max_input_channels"] == 0]
        sd = FakeSD(devices=devices)
        io = make_io(make_engine(), sd)
        with pytest.raises(AudioDeviceError, match="No microphone"):
            io.start()
        assert sd.streams == []

    def test_unknown_input_raises(self):
        io = make_io(make_engine(), FakeSD(), input_query="Blue Yeti")
        with pytest.raises(AudioDeviceError, match="Blue Yeti"):
            io.start()

    def test_stream_open_failure_cleans_up(self):
        sd = FakeSD(fail_output_devices={1})
        engine = make_engine()
        io = make_io(engine, sd)
        with pytest.raises(AudioDeviceError) as err:
            engine.attach(io)
        assert "Could not open the audio devices" in str(err.value)
        assert "Close other apps" in str(err.value)
        assert engine.running is False
        assert io.started is False
        assert io._primary is None and io._monitor is None and io._input is None

    def test_input_stream_start_failure_stops_previous_streams(self):
        sd = FakeSD()

        def make_input(**kwargs):
            s = FakeStream("in", kwargs)
            s.fail_start = True
            sd.streams.append(s)
            return s

        sd.InputStream = make_input  # type: ignore[method-assign]
        io = make_io(make_engine(), sd)
        with pytest.raises(AudioDeviceError):
            io.start()
        assert all(s.stopped and s.closed for s in sd.streams)
        assert io._primary is None and io._monitor is None


class TestCallbacks:
    def test_voice_flows_from_input_to_primary_and_monitor(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd, monitor_enabled=True, monitor_volume=0.5)
        engine.attach(io)
        fire_input_callback(io, value=0.1)
        primary = pull_stream(sd.stream("out", 1))
        np.testing.assert_allclose(primary, 0.1, atol=1e-5)
        monitor = pull_stream(sd.stream("out", 2))
        np.testing.assert_allclose(monitor, 0.05, atol=1e-5)

    def test_monitor_callback_clips(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd, monitor_enabled=True, monitor_volume=1.5)  # >1 volume allowed in settings
        engine.attach(io)
        fire_input_callback(io, value=0.7)
        primary = pull_stream(sd.stream("out", 1))
        np.testing.assert_allclose(primary, 0.7, atol=1e-5)  # primary stays at voice level
        monitor = pull_stream(sd.stream("out", 2))
        np.testing.assert_allclose(monitor, 1.0, atol=1e-6)  # 0.7 * 1.5 clipped to full scale

    def test_primary_underrun_outputs_silence_and_counts_xrun(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd)
        engine.attach(io)
        out = pull_stream(sd.stream("out", 1))
        np.testing.assert_allclose(out, 0.0, atol=1e-7)
        assert engine.metrics().xruns == 1
        # A second underrun without new input is counted too.
        pull_stream(sd.stream("out", 1))
        assert engine.metrics().xruns == 2

    def test_callback_status_flags_count_xruns(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd)
        engine.attach(io)
        fire_input_callback(io, value=0.1, status="input overflow")
        assert engine.metrics().xruns == 1
        out = np.zeros((BLOCK, 2), dtype=np.float32)
        sd.stream("out", 1).callback(out, BLOCK, None, "output underflow")
        assert engine.metrics().xruns == 2

    def test_callback_exception_is_reported_not_raised(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd)
        engine.attach(io)

        def broken_block(_raw, now=None):
            raise RuntimeError("dsp exploded")

        engine.process_block = broken_block  # type: ignore[method-assign]
        fire_input_callback(io, value=0.1)  # must not raise
        assert "Audio callback error: dsp exploded" in (engine.last_error or "")

    def test_triggered_sound_reaches_both_outputs(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd, monitor_volume=0.8)
        engine.attach(io)
        from conftest import make_clip, make_sound

        clip = make_clip("s", amp=0.3, dur=0.05, rms_db=-18.0, peak_db=-12.0)
        engine.trigger(make_sound("s", overlap="stack", cooldown_s=0.0), clip, now=1000.0)
        fire_input_callback(io, value=0.0)
        primary = pull_stream(sd.stream("out", 1))
        np.testing.assert_allclose(primary, clip.samples[:BLOCK], atol=1e-5)
        monitor = pull_stream(sd.stream("out", 2))
        np.testing.assert_allclose(monitor, clip.samples[:BLOCK] * 0.8, atol=1e-4)


class TestStop:
    def test_engine_stop_closes_all_streams(self):
        engine = make_engine()
        sd = FakeSD()
        io = make_io(engine, sd)
        engine.attach(io)
        engine.stop()
        assert io.started is False
        assert all(s.stopped and s.closed for s in sd.streams)
        assert engine.io is None and not engine.running

    def test_stop_is_idempotent(self):
        io = make_io(make_engine(), FakeSD())
        io.stop()
        io.stop()


def test_real_sounddevice_null_device():
    """Optional: open the real PortAudio null device when the dev shim is present."""
    import os

    if os.name != "nt" and not os.environ.get("HAVOC_PORTAUDIO_LIB"):
        pytest.skip("real PortAudio not available in this environment")

    from havoc.audio.devices import list_devices
    from havoc.audio.sd_io import SoundDeviceIO as RealIO

    devices = list_devices()
    assert isinstance(devices, list)
    engine = make_engine()
    io = RealIO(engine, input_query="", primary_query="", monitor_enabled=False, sample_rate=SR, blocksize=BLOCK)
    try:
        engine.attach(io)
    except AudioDeviceError as exc:
        pytest.skip(f"PortAudio default device could not be opened: {exc}")
    import time

    time.sleep(0.1)
    assert io.started and engine.running
    assert io.info.get("input_name") and io.info.get("primary_name")
    engine.stop()
    assert not engine.running
