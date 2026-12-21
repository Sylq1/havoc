"""Audio device discovery and selection logic with a fake sounddevice module."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from havoc.audio.devices import (
    VB_CABLE_HELP,
    AudioDeviceError,
    DeviceInfo,
    VBCableNotFoundError,
    _hostapi_rank,
    default_input,
    default_output,
    device_label,
    find_vb_cable,
    input_devices,
    list_devices,
    output_devices,
    resolve_input_device,
    resolve_output_device,
)


def make_sd():
    devices = [
        {"name": "Microphone (Realtek Audio)", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 48000.0},
        {"name": "CABLE Input (VB-Audio Virtual Cable)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000.0},
        {"name": "Headphones (Realtek Audio)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000.0},
        {"name": "CABLE Input", "hostapi": 3, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 44100.0},
        {"name": "Speakers (Realtek Audio)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000.0},
        {"name": "Microphone (USB)", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 0, "default_samplerate": 44100.0},
    ]
    hostapis = [{"name": "Windows WASAPI"}, {"name": "Windows DirectSound"}, {"name": "MME"}, {"name": "Windows WDM-KS"}]
    return SimpleNamespace(
        query_devices=lambda: devices,
        query_hostapis=lambda: hostapis,
        default=SimpleNamespace(device=(0, 2)),
    )


@pytest.fixture
def devices():
    return list_devices(make_sd())


class TestListDevices:
    def test_parses_all_fields(self, devices):
        assert len(devices) == 6
        cable = devices[1]
        assert cable == DeviceInfo(
            index=1,
            name="CABLE Input (VB-Audio Virtual Cable)",
            hostapi="Windows WASAPI",
            max_input_channels=0,
            max_output_channels=2,
            default_samplerate=48000.0,
            is_default_input=False,
            is_default_output=False,
        )
        assert devices[0].is_default_input and not devices[0].is_default_output
        assert devices[2].is_default_output
        assert devices[3].hostapi == "Windows WDM-KS"

    def test_grouping(self, devices):
        assert [d.index for d in input_devices(devices)] == [0, 5]
        assert [d.index for d in output_devices(devices)] == [1, 2, 3, 4]

    def test_query_failure_raises(self):
        class Broken:
            def query_devices(self):
                raise RuntimeError("PortAudio error")

        with pytest.raises(AudioDeviceError, match="Could not list"):
            list_devices(Broken())

    def test_missing_default_device_attr(self):
        sd = SimpleNamespace(query_devices=lambda: [], query_hostapis=lambda: [], default=SimpleNamespace(device=(None, None)))
        assert list_devices(sd) == []

    def test_bad_hostapi_index_skipped_entry(self):
        sd = SimpleNamespace(
            query_devices=lambda: [{"name": "X", "hostapi": 99, "max_input_channels": 0, "max_output_channels": 1}],
            query_hostapis=lambda: [],
            default=SimpleNamespace(device=(0, 0)),
        )
        result = list_devices(sd)
        assert len(result) == 1 and result[0].hostapi == "?"

    def test_hostapi_preference_order(self):
        assert _hostapi_rank("Windows WASAPI") < _hostapi_rank("MME") < _hostapi_rank("Unknown API")


class TestResolveInput:
    def test_default_microphone(self, devices):
        assert resolve_input_device(devices, "") == 0
        assert resolve_input_device(devices, None) == 0  # type: ignore[arg-type]

    def test_by_name_substring_case_insensitive(self, devices):
        assert resolve_input_device(devices, "usb") == 5
        assert resolve_input_device(devices, "REALTEK") == 0

    def test_prefers_wasi_among_duplicates(self):
        devs = [
            DeviceInfo(0, "Mic (Realtek)", "MME", 1, 0),
            DeviceInfo(1, "Mic (Realtek)", "Windows WASAPI", 1, 0),
            DeviceInfo(2, "Mic (Realtek)", "Windows DirectSound", 1, 0),
        ]
        assert resolve_input_device(devs, "Mic") == 1

    def test_unknown_microphone_raises(self, devices):
        with pytest.raises(AudioDeviceError, match="was not found"):
            resolve_input_device(devices, "Blue Yeti")

    def test_no_inputs_raises(self):
        devs = [DeviceInfo(0, "Speakers", "Windows WASAPI", 0, 2)]
        with pytest.raises(AudioDeviceError, match="No microphone"):
            resolve_input_device(devs, "")

    def test_fallback_to_default_index_from_sd(self):
        devs = [
            DeviceInfo(0, "Mic A", "MME", 1, 0),
            DeviceInfo(1, "Mic B", "MME", 1, 0),
        ]
        sd = SimpleNamespace(default=SimpleNamespace(device=(1, 0)))
        assert resolve_input_device(devs, "", sd) == 1

    def test_fallback_to_wasi_without_flags(self):
        devs = [
            DeviceInfo(0, "Mic A", "MME", 1, 0),
            DeviceInfo(1, "Mic B", "Windows WASAPI", 1, 0),
        ]
        assert default_input(devs).index == 1
        assert default_input([]) is None


class TestResolveOutput:
    def test_cable_input_selects_wasi_endpoint(self, devices):
        assert resolve_output_device(devices, "CABLE Input") == 1

    def test_exact_match_beats_substring_within_hostapi(self):
        devs = [
            DeviceInfo(0, "CABLE Input (VB-Audio Virtual Cable)", "MME", 0, 2),
            DeviceInfo(1, "CABLE Input", "MME", 0, 2),
            DeviceInfo(2, "Headphones", "Windows WASAPI", 0, 2),
            DeviceInfo(3, "Headphones Pro", "Windows WASAPI", 0, 2),
        ]
        assert resolve_output_device(devs, "CABLE Input") == 1
        assert resolve_output_device(devs, "Headphones") == 2

    def test_default_output(self, devices):
        assert resolve_output_device(devices, "") == 2

    def test_missing_cable_gives_vb_cable_help(self):
        devs = [
            DeviceInfo(0, "Speakers (Realtek)", "Windows WASAPI", 0, 2, is_default_output=True),
            DeviceInfo(1, "Headphones", "Windows WASAPI", 0, 2),
        ]
        with pytest.raises(VBCableNotFoundError) as err:
            resolve_output_device(devs, "CABLE Input")
        assert "VB-Cable was not found" in str(err.value)
        assert "CABLE Input" in str(err.value)
        assert str(err.value) == VB_CABLE_HELP

    def test_other_missing_output_raises_generic_error(self, devices):
        with pytest.raises(AudioDeviceError) as err:
            resolve_output_device(devices, "HDMI TV")
        assert not isinstance(err.value, VBCableNotFoundError)
        assert "was not found" in str(err.value)

    def test_no_outputs_raises(self):
        with pytest.raises(AudioDeviceError, match="No audio output"):
            resolve_output_device([DeviceInfo(0, "Mic", "WASAPI", 1, 0)], "")

    def test_find_vb_cable(self, devices):
        cable = find_vb_cable(devices)
        assert cable is not None and cable.index == 1  # WASAPI preferred over WDM-KS
        assert find_vb_cable([DeviceInfo(0, "CABLE Output (VB-Audio Virtual Cable)", "Windows WASAPI", 1, 0)]) is None
        assert find_vb_cable([DeviceInfo(0, "Speakers", "Windows WASAPI", 0, 2)]) is None

    def test_helper_views(self, devices):
        assert default_output(devices).index == 2
        assert device_label(devices[0]) == "Microphone (Realtek Audio) [Windows WASAPI] *"
        assert device_label(devices[1]) == "CABLE Input (VB-Audio Virtual Cable) [Windows WASAPI]"
        assert "VB-Cable" in VB_CABLE_HELP and "vb-audio.com" in VB_CABLE_HELP
