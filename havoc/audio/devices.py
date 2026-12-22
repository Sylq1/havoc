"""Audio device discovery and selection (wraps sounddevice/PortAudio)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..i18n import tr

VB_CABLE_HELP = (
    "VB-Cable was not found. Havoc sends your voice to the virtual microphone "
    "'CABLE Input'. Install VB-Cable (free) from https://vb-audio.com/Cable/ , "
    "restart Windows if needed, then choose 'CABLE Input' as the primary output "
    "in Settings > Audio (or pick another output device)."
)


class AudioDeviceError(RuntimeError):
    """Device problem with a message that can be shown directly to the user."""


class VBCableNotFoundError(AudioDeviceError):
    """The primary output 'CABLE Input' does not exist on this PC."""


@dataclass(frozen=True)
class DeviceInfo:
    index: int
    name: str
    hostapi: str
    max_input_channels: int
    max_output_channels: int
    default_samplerate: float = 48000.0
    is_default_input: bool = False
    is_default_output: bool = False


_HOSTAPI_PREFERENCE = ("wasapi", "windows directsound", "wdm-ks", "mme", "core audio", "alsa")


def _hostapi_rank(name: str) -> int:
    low = name.lower()
    for i, pref in enumerate(_HOSTAPI_PREFERENCE):
        if pref in low:
            return i
    return len(_HOSTAPI_PREFERENCE)


def import_sounddevice():
    """Import sounddevice lazily with a clear error message."""
    try:
        import sounddevice as sd  # type: ignore

        return sd
    except Exception as exc:  # OSError when PortAudio is missing
        raise AudioDeviceError(
            tr(
                "The audio library (PortAudio / sounddevice) could not be loaded: {error}. "
                "Reinstall the requirements (pip install -r requirements.txt).",
                error=exc,
            )
        ) from exc


def list_devices(sd_module=None) -> list[DeviceInfo]:
    """Return all PortAudio devices with host API names and default flags."""
    sd = sd_module or import_sounddevice()
    try:
        raw_devices = sd.query_devices()
        hostapis = sd.query_hostapis()
        try:
            default_in, default_out = sd.default.device
        except Exception:
            default_in, default_out = (None, None)
    except Exception as exc:
        raise AudioDeviceError(tr("Could not list audio devices: {error}", error=exc)) from exc
    devices: list[DeviceInfo] = []
    for idx, dev in enumerate(raw_devices):
        try:
            api_index = int(dev.get("hostapi", 0))
            api_name = str(hostapis[api_index]["name"]) if 0 <= api_index < len(hostapis) else "?"
            devices.append(
                DeviceInfo(
                    index=int(idx),
                    name=str(dev.get("name", f"Device {idx}")),
                    hostapi=api_name,
                    max_input_channels=int(dev.get("max_input_channels", 0)),
                    max_output_channels=int(dev.get("max_output_channels", 0)),
                    default_samplerate=float(dev.get("default_samplerate", 48000.0) or 48000.0),
                    is_default_input=(default_in is not None and int(default_in) == idx),
                    is_default_output=(default_out is not None and int(default_out) == idx),
                )
            )
        except Exception:
            continue
    return devices


def _best_match(matches: list[DeviceInfo]) -> DeviceInfo:
    return sorted(matches, key=lambda d: (_hostapi_rank(d.hostapi), d.index))[0]


def input_devices(devices: list[DeviceInfo]) -> list[DeviceInfo]:
    return [d for d in devices if d.max_input_channels > 0]


def output_devices(devices: list[DeviceInfo]) -> list[DeviceInfo]:
    return [d for d in devices if d.max_output_channels > 0]


def default_input(devices: list[DeviceInfo], sd_module=None) -> DeviceInfo | None:
    ins = input_devices(devices)
    if not ins:
        return None
    flagged = [d for d in ins if d.is_default_input]
    if flagged:
        return _best_match(flagged)
    if sd_module is not None:
        try:
            idx = sd_module.default.device[0]
            for d in ins:
                if d.index == idx:
                    return d
        except Exception:
            pass
    preferred = [d for d in ins if "wasapi" in d.hostapi.lower()]
    return _best_match(preferred or ins)


def default_output(devices: list[DeviceInfo], sd_module=None) -> DeviceInfo | None:
    outs = output_devices(devices)
    if not outs:
        return None
    flagged = [d for d in outs if d.is_default_output]
    if flagged:
        return _best_match(flagged)
    if sd_module is not None:
        try:
            idx = sd_module.default.device[1]
            for d in outs:
                if d.index == idx:
                    return d
        except Exception:
            pass
    preferred = [d for d in outs if "wasapi" in d.hostapi.lower()]
    return _best_match(preferred or outs)


def _name_matches(name: str, query: str) -> bool:
    return query.lower() in name.lower()


def resolve_input_device(devices: list[DeviceInfo], query: str = "", sd_module=None) -> int:
    """Resolve the microphone selection to a PortAudio device index."""
    ins = input_devices(devices)
    if not ins:
        raise AudioDeviceError(
            tr("No microphone was found. Connect a microphone and press 'Refresh devices'.")
        )
    query = (query or "").strip()
    if not query:
        dev = default_input(devices, sd_module)
        if dev is None:
            raise AudioDeviceError(tr("No default microphone is available."))
        return dev.index
    matches = [d for d in ins if _name_matches(d.name, query)]
    if not matches:
        matches = [d for d in ins if query.lower() in f"{d.name} {d.hostapi}".lower()]
    if not matches:
        raise AudioDeviceError(
            tr(
                "Microphone '{query}' was not found. Pick a connected microphone in Settings > Audio.",
                query=query,
            )
        )
    return _best_match(matches).index


def resolve_output_device(devices: list[DeviceInfo], query: str = "", sd_module=None) -> int:
    """Resolve an output selection to a PortAudio device index."""
    outs = output_devices(devices)
    query = (query or "").strip()
    if not outs:
        if query and "cable" in query.lower():
            raise VBCableNotFoundError(tr(VB_CABLE_HELP))
        raise AudioDeviceError(tr("No audio output device was found."))
    if not query:
        dev = default_output(devices, sd_module)
        if dev is None:
            raise AudioDeviceError(tr("No default audio output is available."))
        return dev.index
    # Substring match on the name, then host API + name.  Among the matches the
    # most compatible host API wins (WASAPI before WDM-KS/MME); an exact name
    # breaks ties inside the same host API.  This makes "CABLE Input" pick the
    # WASAPI endpoint even though WDM-KS exposes a device with that exact name.
    matches = [d for d in outs if _name_matches(d.name, query)]
    if not matches:
        matches = [d for d in outs if query.lower() in f"{d.name} {d.hostapi}".lower()]
    if not matches:
        if find_vb_cable(devices) is None and "cable" in query.lower():
            raise VBCableNotFoundError(tr(VB_CABLE_HELP))
        raise AudioDeviceError(
            tr(
                "Output device '{query}' was not found. Pick a connected output in Settings > Audio.",
                query=query,
            )
        )
    q = query.lower()
    best = sorted(
        matches,
        key=lambda d: (_hostapi_rank(d.hostapi), 0 if d.name.strip().lower() == q else 1, d.index),
    )[0]
    return best.index


_VB_CABLE_RE = re.compile(r"cable\s*(input|in\b)", re.I)


def find_vb_cable(devices: list[DeviceInfo]) -> DeviceInfo | None:
    """Return the VB-Cable playback endpoint ('CABLE Input') if present."""
    matches = [d for d in output_devices(devices) if _VB_CABLE_RE.search(d.name)]
    if not matches:
        return None
    return _best_match(matches)


def device_label(dev: DeviceInfo) -> str:
    star = " *" if (dev.is_default_input or dev.is_default_output) else ""
    return f"{dev.name} [{dev.hostapi}]{star}"


def mono_blocks_equal(a, b) -> bool:
    """Small helper used by tests/UI to compare device selections."""
    return a == b
