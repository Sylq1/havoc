"""Real sound-card I/O through sounddevice/PortAudio.

Streams:
  * InputStream  : physical microphone (mono, 48 kHz, float32, small blocks)
  * OutputStream : primary output -> VB-Cable "CABLE Input" (stereo)
  * OutputStream : optional monitor output -> headphones / speakers (stereo)
"""

from __future__ import annotations

import queue
import threading
import time

import numpy as np

from .devices import (
    AudioDeviceError,
    DeviceInfo,
    VBCableNotFoundError,
    _VB_CABLE_RE,
    import_sounddevice,
    list_devices,
    resolve_input_device,
    resolve_output_device,
)
from ..i18n import tr
from .engine import AudioEngine


class SoundDeviceIO:
    """Live audio I/O.  Raises AudioDeviceError with a clear message on failure."""

    def __init__(
        self,
        engine: AudioEngine,
        *,
        input_query: str = "",
        primary_query: str = "CABLE Input",
        monitor_query: str = "",
        monitor_enabled: bool = True,
        monitor_volume: float = 0.8,
        sample_rate: int = 48000,
        blocksize: int = 240,
        sd_module=None,
    ) -> None:
        self.engine = engine
        self.input_query = input_query
        self.primary_query = primary_query
        self.monitor_query = monitor_query
        self.monitor_enabled = bool(monitor_enabled)
        self.monitor_volume = float(monitor_volume)
        self.sample_rate = int(sample_rate)
        self.blocksize = int(blocksize)
        self._sd = sd_module
        self._input = None
        self._primary = None
        self._monitor = None
        self._primary_q: queue.Queue = queue.Queue(maxsize=4)
        self._monitor_q: queue.Queue = queue.Queue(maxsize=4)
        self._lock = threading.RLock()
        self._warned = ""
        self.started = False
        self.info: dict = {}
        self.device_latency_ms = 0.0
        self.warning = ""

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _put_latest(q: queue.Queue, block: np.ndarray) -> None:
        try:
            q.put_nowait(block)
        except queue.Full:
            try:
                q.get_nowait()
            except queue.Empty:
                pass
            try:
                q.put_nowait(block)
            except queue.Full:
                pass

    def _pop_or_zeros(self, q: queue.Queue, frames: int) -> np.ndarray:
        try:
            block = q.get_nowait()
            if block.shape[0] == frames:
                return block
            out = np.zeros((frames, 2), dtype=np.float32)
            n = min(frames, block.shape[0])
            out[:n] = block[:n]
            return out
        except queue.Empty:
            self.engine.note_xrun()
            return np.zeros((frames, 2), dtype=np.float32)

    # ------------------------------------------------------------- callbacks
    def _input_cb(self, indata, frames, time_info, status) -> None:
        try:
            if status:
                self.engine.note_xrun()
            raw = np.asarray(indata[:, 0], dtype=np.float32).copy()
            mix = self.engine.process_block(raw)
            mix = np.ascontiguousarray(mix, dtype=np.float32)
            self._put_latest(self._primary_q, mix)
            if self._monitor is not None:
                self._put_latest(self._monitor_q, mix)
        except Exception as exc:  # keep the audio thread alive
            self.engine.note_error(tr("Audio callback error: {error}", error=exc))

    def _primary_cb(self, outdata, frames, time_info, status) -> None:
        if status:
            self.engine.note_xrun()
        outdata[:] = self._pop_or_zeros(self._primary_q, frames)

    def _monitor_cb(self, outdata, frames, time_info, status) -> None:
        block = self._pop_or_zeros(self._monitor_q, frames) * np.float32(self.monitor_volume)
        np.clip(block, -1.0, 1.0, out=block)
        outdata[:] = block

    # ------------------------------------------------------------- lifecycle
    def start(self) -> None:
        sd = self._sd or import_sounddevice()
        self._sd = sd
        devices = list_devices(sd)
        # Resolve the primary output first: when VB-Cable is missing, its help
        # message is the most useful error even if the PC has no microphone.
        prim_idx = resolve_output_device(devices, self.primary_query, sd)
        in_idx = resolve_input_device(devices, self.input_query, sd)
        by_index = {d.index: d for d in devices}

        # Optional monitor output: if it fails we still deliver the main mix.
        mon_idx = None
        self.warning = ""
        if self.monitor_enabled:
            try:
                mon_idx = resolve_output_device(devices, self.monitor_query, sd)
            except AudioDeviceError as exc:
                self.warning = tr("Monitor output disabled: {error}", error=exc)
                mon_idx = None
        common = dict(samplerate=self.sample_rate, blocksize=self.blocksize, dtype="float32", latency="low")
        try:
            # Outputs first so the first microphone block has somewhere to go.
            self._primary = sd.OutputStream(
                device=prim_idx, channels=2, callback=self._primary_cb, **common
            )
            self._primary.start()
            if mon_idx is not None:
                self._monitor = sd.OutputStream(
                    device=mon_idx, channels=2, callback=self._monitor_cb, **common
                )
                self._monitor.start()
            self._input = sd.InputStream(
                device=in_idx, channels=1, callback=self._input_cb, **common
            )
            self._input.start()
        except Exception as exc:
            self.stop()
            raise AudioDeviceError(
                tr(
                    "Could not open the audio devices ({input} -> {output}): {error}. "
                    "Close other apps that use the device, or pick different devices in Settings > Audio.",
                    input=by_index.get(in_idx).name if in_idx in by_index else in_idx,
                    output=by_index.get(prim_idx).name if prim_idx in by_index else prim_idx,
                    error=exc,
                )
            ) from exc

        self._input_name = by_index[in_idx].name if in_idx in by_index else str(in_idx)
        self._primary_name = by_index[prim_idx].name if prim_idx in by_index else str(prim_idx)
        self._monitor_name = by_index[mon_idx].name if mon_idx is not None and mon_idx in by_index else ""
        latency = 0.0
        for stream in (self._input, self._primary, self._monitor):
            if stream is not None:
                try:
                    lat = stream.latency
                    latency += float(lat) * 1000.0
                except Exception:
                    pass
        self.device_latency_ms = latency
        self.info = {
            "input_name": self._input_name,
            "primary_name": self._primary_name,
            "monitor_name": self._monitor_name,
            "monitor_active": self._monitor is not None,
        }
        self.started = True
        if self.warning:
            self.engine.note_error(self.warning)

    def stop(self) -> None:
        self.started = False
        for stream in (self._input, self._primary, self._monitor):
            if stream is not None:
                try:
                    stream.stop()
                except Exception:
                    pass
                try:
                    stream.close()
                except Exception:
                    pass
        self._input = None
        self._primary = None
        self._monitor = None
        for q in (self._primary_q, self._monitor_q):
            while True:
                try:
                    q.get_nowait()
                except queue.Empty:
                    break
