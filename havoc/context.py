"""Application context: wires settings, packs, audio, speech, hotkeys and history."""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .audio.clips import ClipCache
from .audio.engine import AudioEngine, EngineConfig, VirtualAudioIO
from .audio.mixer import MixerSettings, PlayDecision, SoundClip, SoundMixer
from .config import Settings, default_vosk_model_path, load_settings, save_settings
from .controller import TriggerController
from .history import HistoryEntry, TriggerHistory
from .hotkeys import (
    ConflictMemory,
    HotkeyApplyResult,
    HotkeyManager,
    Win32HotkeyBackend,
)
from .i18n import get_language, resolve_language, set_language, tr
from .models import SoundPack
from .packs import PackError, PackStore
from .updater import UpdateInfo, UpdateManager
from .vosk_worker import VoskWorker

log = logging.getLogger("havoc.context")

PROCESSING_FIELDS = (
    "highpass_enabled", "highpass_hz", "denoise_enabled", "denoise_strength_db",
    "noise_gate_enabled", "gate_threshold_db", "gate_attack_ms", "gate_release_ms",
    "gate_floor_db", "blocksize",
)
AUDIO_RESTART_FIELDS = (
    "input_device", "primary_output_device", "monitor_output_device",
    "monitor_enabled", "blocksize",
)
VOSK_FIELDS = ("vosk_enabled", "vosk_model_path")
ENGINE_FIELDS = (
    "scream_enabled", "scream_threshold_db", "scream_hold_ms", "scream_cooldown_s",
    "loudness_match_enabled", "loudness_offset_db", "loudness_voice_floor_db",
    "loudness_max_boost_db", "global_cooldown_s", "voice_gain_db", "output_ceiling_db",
)


def _mixer_settings(settings: Settings) -> MixerSettings:
    return MixerSettings(
        loudness_match_enabled=settings.loudness_match_enabled,
        loudness_offset_db=settings.loudness_offset_db,
        loudness_voice_floor_db=settings.loudness_voice_floor_db,
        loudness_max_boost_db=settings.loudness_max_boost_db,
        global_cooldown_s=settings.global_cooldown_s,
        voice_gain_db=settings.voice_gain_db,
        output_ceiling_db=settings.output_ceiling_db,
    )


@dataclass
class ContextEvent:
    kind: str
    payload: Any
    timestamp: float


class TranscriptState:
    """Thread-safe rolling transcript shown in the live dashboard."""

    def __init__(self, max_lines: int = 60) -> None:
        self._lock = threading.Lock()
        self._partial = ""
        self._lines: deque[str] = deque(maxlen=max_lines)

    def set_partial(self, text: str) -> None:
        with self._lock:
            self._partial = (text or "").strip()

    def add_final(self, text: str) -> None:
        text = (text or "").strip()
        with self._lock:
            self._partial = ""
            if text:
                self._lines.appendleft(text)

    def clear(self) -> None:
        with self._lock:
            self._partial = ""
            self._lines.clear()

    def snapshot(self) -> tuple[str, list[str]]:
        with self._lock:
            return self._partial, list(self._lines)


class HavocContext:
    """Owns all runtime services.  Thread-safe for audio + speech threads."""

    def __init__(
        self,
        data_dir: Path | str,
        settings: Settings | None = None,
        *,
        fallback_notice: str = "",
        hotkey_backend: Any = "auto",
        clock=time.monotonic,
        update_manager: UpdateManager | None = None,
        update_transport: Any = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "packs").mkdir(exist_ok=True)
        (self.data_dir / "logs").mkdir(exist_ok=True)
        self.fallback_notice = fallback_notice
        self.settings: Settings = settings or load_settings(self.data_dir)
        set_language(resolve_language(self.settings.ui_language))
        # --- automatic updates from the public GitHub releases (no license) --
        if update_manager is None:
            update_manager = UpdateManager(self.data_dir, transport=update_transport)
        self.update_manager = update_manager
        self.update_info: UpdateInfo | None = None
        self._update_thread: threading.Thread | None = None

        self.store = PackStore(self.data_dir / "packs")
        self.clip_cache = ClipCache()
        self.history = TriggerHistory()
        self.transcript = TranscriptState()
        self._events: deque[ContextEvent] = deque(maxlen=600)
        self._events_lock = threading.Lock()
        self._state_lock = threading.RLock()
        self._clock = clock

        self.mixer = SoundMixer(_mixer_settings(self.settings))
        self.processor = self._build_processor(self.settings)
        cfg = EngineConfig(
            input_device=self.settings.input_device,
            primary_output_device=self.settings.primary_output_device,
            monitor_output_device=self.settings.monitor_output_device,
            monitor_enabled=self.settings.monitor_enabled,
            monitor_volume=self.settings.monitor_volume,
            sample_rate=48000,
            blocksize=self.settings.blocksize,
        )
        self.engine = AudioEngine(
            self.mixer,
            self.processor,
            cfg,
            on_scream=self._on_scream,
            on_voice_pcm=self._on_voice_pcm,
            clock=clock,
        )
        self.engine.configure(self.settings)
        self.engine.configure_mixer(self.settings)
        self.controller = TriggerController(self.mixer, self.history, clock=clock, notify=self._on_controller_event)

        self.hotkey_memory = ConflictMemory.from_settings(self.settings.taken_hotkeys)
        if hotkey_backend == "auto":
            backend = Win32HotkeyBackend() if os.name == "nt" else None
        else:
            backend = hotkey_backend
        self.hotkeys = HotkeyManager(
            backend=backend,
            memory=self.hotkey_memory,
            on_action=self._on_hotkey_action,
        )
        self.hotkey_result: HotkeyApplyResult | None = None
        self._hotkey_bindings: dict[int, str] = {}

        self.vosk: VoskWorker | None = None
        self.vosk_state = "off"
        self.vosk_error: str | None = None
        self.audio_error: str | None = None
        self.audio_warning = ""
        self.active_pack: SoundPack | None = None
        self.clips: dict[str, SoundClip] = {}
        self.missing_audio: dict[str, str] = {}
        self._closed = False

        self.load_active_pack()
        self.apply_hotkeys()
        self.emit("log", "Havoc context ready")

    # ----------------------------------------------------------- processors
    @staticmethod
    def _build_processor(settings: Settings):
        from .audio.dsp import VoiceProcessor

        return VoiceProcessor.from_settings(settings, blocksize=settings.blocksize, sr=48000)

    # ---------------------------------------------------------------- events
    def emit(self, kind: str, payload: Any = None) -> None:
        with self._events_lock:
            self._events.append(ContextEvent(kind, payload, time.time()))

    def drain_events(self) -> list[ContextEvent]:
        with self._events_lock:
            items = list(self._events)
            self._events.clear()
        return items

    def _on_controller_event(self, kind: str, payload: Any) -> None:
        if kind == "rejected":
            sound_id, reason = payload  # type: ignore[misc]
            self.emit("rejected", (sound_id, reason))
        elif kind in ("panic", "undo"):
            self.emit(kind, payload)

    # ------------------------------------------------------------------ pack
    def load_active_pack(self, pack_id: str | None = None, *, switch: bool = False) -> SoundPack | None:
        """Load the active pack (or *pack_id* when given) plus its audio clips."""
        with self._state_lock:
            store = self.store
            if not store.list_pack_ids():
                self.active_pack = None
                self.clips = {}
                self.missing_audio = {}
                self.controller.set_pack(None, {})
                self.emit("error", tr("No sound packs found. Reinstall Havoc to restore the default packs."))
                return None
            chosen = pack_id if pack_id else store.resolve_active(self.settings.active_pack)
            try:
                self.active_pack = store.load(chosen) if chosen else None
            except PackError as exc:
                self.emit("error", tr("Could not load pack: {error}", error=exc))
                self.active_pack = None
            pack = self.active_pack
            if pack is None:
                return None
            items: list[tuple[str, str, Path]] = []
            for sound in pack.sounds:
                if not sound.file:
                    continue
                try:
                    items.append((sound.id, sound.title, store.sound_path(pack, sound)))
                except PackError:
                    continue
            clips, errors = self.clip_cache.load_many(items)
            self.clips = clips
            self.missing_audio = {}
            for sound in pack.sounds:
                if sound.id not in clips:
                    self.missing_audio[sound.id] = errors.get(sound.id, tr("Audio file missing."))
            self.controller.set_pack(pack, clips)
            if self.settings.active_pack != pack.id:
                self.settings.active_pack = pack.id
                self._save_settings()
            self.emit("pack_changed", pack.id)
            return pack

    def switch_pack(self, pack_id: str) -> bool:
        if not self.store.exists(pack_id):
            self.emit("error", tr("Sound pack '{id}' does not exist.", id=pack_id))
            return False
        pack = self.load_active_pack(pack_id)
        if pack is None:
            return False
        self.apply_hotkeys()
        self.emit("info", tr("Active pack: {name}", name=pack.name))
        return True

    def sound_edited(self, sound_id: str, *, hotkeys_changed: bool = False) -> None:
        """Persist edits made by the sound editor and refresh the runtime."""
        if self.active_pack is None:
            return
        sound = self.active_pack.sound_by_id(sound_id)
        try:
            self.store.save(self.active_pack)
        except (PackError, OSError) as exc:
            self.emit("error", tr("Could not save the pack: {error}", error=exc))
            return
        # Refresh clip titles (the audio itself is cached by path/mtime).
        for s in self.active_pack.sounds:
            clip = self.clips.get(s.id)
            if clip is not None:
                clip.title = s.title
        if sound is not None:
            self.controller.update_sound(sound)
        # Hotkeys may have changed or been removed: re-apply so duplicate and
        # stale bindings stay consistent.
        self.apply_hotkeys()

    # -------------------------------------------------------------- hotkeys
    def _hotkey_plan(self) -> tuple[str | None, dict[int, str]]:
        sound_bindings: dict[int, str] = {}
        self._hotkey_bindings = {}
        panic = self.settings.panic_hotkey or None
        bind_id = 1
        if self.active_pack is not None:
            for sound in self.active_pack.sounds:
                if not sound.hotkey or not sound.enabled:
                    continue
                sound_bindings[bind_id] = sound.hotkey
                self._hotkey_bindings[bind_id] = sound.id
                bind_id += 1
        return panic, sound_bindings

    def apply_hotkeys(self) -> HotkeyApplyResult:
        with self._state_lock:
            panic, sound_bindings = self._hotkey_plan()
            result = self.hotkeys.apply(panic, sound_bindings)
            self.hotkey_result = result
            self.settings.taken_hotkeys = dict(self.hotkey_memory.entries)
            self._save_settings()
        self.emit("hotkeys", result)
        return result

    def _on_hotkey_action(self, action_id: int) -> None:
        if action_id == HotkeyManager.PANIC_ID:
            self.controller.toggle_panic()
            return
        with self._state_lock:
            sound_id = self._hotkey_bindings.get(action_id)
        if sound_id:
            self.controller.handle_hotkey(sound_id)

    def set_panic(self, active: bool) -> bool:
        return self.controller.set_panic(bool(active))

    def toggle_panic(self) -> bool:
        return self.controller.toggle_panic()

    def panic_active(self) -> bool:
        return self.mixer.panic

    # -------------------------------------------------------------- triggers
    def trigger_sound(self, sound_id: str, source: str = "click") -> PlayDecision:
        return self.controller.trigger_sound(sound_id, source)

    def replay(self, entry_id: int) -> PlayDecision:
        return self.controller.replay(entry_id)

    def undo(self, entry_id: int | None = None) -> HistoryEntry | None:
        return self.controller.undo(entry_id)

    def _on_scream(self) -> None:
        self.controller.handle_scream()

    def _on_voice_pcm(self, pcm: bytes) -> None:
        worker = self.vosk
        if worker is not None and self.settings.vosk_enabled:
            worker.feed(pcm)

    # ------------------------------------------------------------------ vosk
    def _vosk_partial(self, text: str) -> None:
        self.transcript.set_partial(text)
        self.controller.handle_transcript(text, final=False)

    def _vosk_final(self, text: str) -> None:
        self.transcript.add_final(text)
        self.controller.handle_transcript(text, final=True)

    def _vosk_error(self, message: str) -> None:
        self.vosk_error = message
        self.emit("vosk_error", message)

    def _vosk_state(self, state: str) -> None:
        self.vosk_state = state
        self.emit("vosk_state", state)

    def vosk_model_path(self) -> Path:
        return default_vosk_model_path(self.data_dir, self.settings)

    def start_vosk(self) -> None:
        self.stop_vosk()
        self.vosk_error = None
        if not self.settings.vosk_enabled:
            self.vosk_state = "off"
            self.emit("vosk_state", "off")
            return
        path = self.vosk_model_path()
        worker = VoskWorker(
            path,
            on_partial=self._vosk_partial,
            on_final=self._vosk_final,
            on_error=self._vosk_error,
            on_state=self._vosk_state,
        )
        self.vosk = worker
        self.vosk_state = "loading"
        worker.start()

    def stop_vosk(self) -> None:
        worker = self.vosk
        self.vosk = None
        if worker is not None:
            try:
                worker.stop()
            except Exception:
                pass

    # ----------------------------------------------------------------- audio
    def start_audio(self, io=None) -> bool:
        """Start audio on *io* or on the real devices from settings."""
        self.stop_audio()
        self.audio_error = None
        self.audio_warning = ""
        if io is None:
            from .audio.sd_io import SoundDeviceIO

            io = SoundDeviceIO(
                self.engine,
                input_query=self.settings.input_device,
                primary_query=self.settings.primary_output_device,
                monitor_query=self.settings.monitor_output_device,
                monitor_enabled=self.settings.monitor_enabled,
                monitor_volume=self.settings.monitor_volume,
                sample_rate=48000,
                blocksize=self.settings.blocksize,
            )
        try:
            self.engine.attach(io)
        except Exception as exc:
            message = str(exc) or tr("Audio could not be started.")
            self.audio_error = message
            self.emit("audio_error", message)
            return False
        warning = getattr(io, "warning", "") or ""
        if warning:
            self.audio_warning = warning
            self.emit("warning", warning)
        self.emit("audio_started", self.engine.metrics().primary_name)
        return True

    def stop_audio(self) -> None:
        was_running = self.engine.running or self.engine.io is not None
        self.engine.detach()
        if was_running:
            self.emit("audio_stopped", None)

    def start_virtual_audio(self, **kwargs) -> VirtualAudioIO:
        """Start the in-memory audio device (headless mode, tests, demos)."""
        io = VirtualAudioIO(self.engine, **kwargs)
        self.start_audio(io)
        return io

    # -------------------------------------------------------------- settings
    def _save_settings(self) -> None:
        try:
            save_settings(self.data_dir, self.settings)
        except OSError as exc:
            log.warning("Could not save settings: %s", exc)

    def apply_settings(self, new_settings: Settings, *, restart_audio: bool = True) -> None:
        """Apply and persist a settings object, restarting what is needed."""
        with self._state_lock:
            old = self.settings
            old_language = get_language()
            new_settings.clamp()
            processing_changed = any(getattr(old, f) != getattr(new_settings, f) for f in PROCESSING_FIELDS)
            audio_restart = any(getattr(old, f) != getattr(new_settings, f) for f in AUDIO_RESTART_FIELDS)
            vosk_changed = any(getattr(old, f) != getattr(new_settings, f) for f in VOSK_FIELDS)
            monitor_volume_changed = old.monitor_volume != new_settings.monitor_volume
            # Keep runtime memory of taken hotkeys in sync.
            new_settings.taken_hotkeys = dict(self.hotkey_memory.entries)
            self.settings = new_settings
            self._save_settings()
            resolved_language = set_language(resolve_language(new_settings.ui_language))
            language_changed = resolved_language != old_language

            if processing_changed or audio_restart:
                self.processor = self._build_processor(new_settings)
                self.engine.processor = self.processor
                self.engine.blocksize = new_settings.blocksize
            self.engine.configure(new_settings)
            self.engine.configure_mixer(new_settings)
            self.engine.config = EngineConfig(
                input_device=new_settings.input_device,
                primary_output_device=new_settings.primary_output_device,
                monitor_output_device=new_settings.monitor_output_device,
                monitor_enabled=new_settings.monitor_enabled,
                monitor_volume=new_settings.monitor_volume,
                sample_rate=48000,
                blocksize=new_settings.blocksize,
            )

            io = self.engine.io
            running = self.engine.running
            if audio_restart and running:
                if restart_audio:
                    self.start_audio()
            elif monitor_volume_changed and io is not None:
                try:
                    io.monitor_volume = float(new_settings.monitor_volume)
                except Exception:
                    pass
            if vosk_changed or (new_settings.vosk_enabled and self.vosk is None):
                self.start_vosk()
            self.apply_hotkeys()
            self.emit("settings", None)
            if language_changed:
                self.emit("language", resolved_language)

    # --------------------------------------------------------------- updates
    def confirm_update_started(self) -> None:
        """Tell a pending update helper that this version is up and running."""
        try:
            self.update_manager.mark_started()
        except Exception as exc:
            log.warning("Could not confirm started update: %s", exc)
        try:
            if self.update_manager.startup_rolled_back():
                self.emit("warning", tr("The update was rolled back to the previous version."))
        except Exception as exc:
            log.warning("Could not read update result: %s", exc)

    def check_for_update(self, *, force: bool = False, automatic: bool = False) -> UpdateInfo:
        info = self.update_manager.check(force=force)
        info.automatic = bool(automatic)
        self.update_info = info
        return info

    def startup_update_check(self) -> None:
        """Background check at start, every few hours and when Settings opens."""
        if not self.update_manager.auto_check_due():
            return
        self.check_for_update_async(force=False, automatic=True)

    def check_for_update_async(self, *, force: bool = False, automatic: bool = False) -> None:
        if self._update_thread is not None and self._update_thread.is_alive():
            return

        def work() -> None:
            try:
                info = self.update_manager.check(force=force)
            except Exception as exc:  # pragma: no cover - defensive
                log.warning("Update check failed: %s", exc)
                info = UpdateInfo(
                    available=False,
                    reason="error",
                    message=str(exc),
                    current_version=self.update_manager.current_version,
                )
            if info.reason == "throttled":
                return
            info.automatic = bool(automatic)
            self.update_info = info
            self.emit("update", info)

        self._update_thread = threading.Thread(target=work, name="HavocUpdateCheck", daemon=True)
        self._update_thread.start()

    # ---------------------------------------------------------------- shutdown
    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.stop_audio()
        except Exception:
            pass
        try:
            self.stop_vosk()
        except Exception:
            pass
        try:
            self.hotkeys.stop()
        except Exception:
            pass
        try:
            self._save_settings()
        except Exception:
            pass
