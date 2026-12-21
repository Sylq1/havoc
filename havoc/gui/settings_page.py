"""Settings page: audio devices, voice processing, triggers, hotkeys, general."""

from __future__ import annotations

import queue
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..audio.devices import (
    VB_CABLE_HELP,
    AudioDeviceError,
    find_vb_cable,
    input_devices,
    list_devices,
    output_devices,
)
from ..config import Settings, default_vosk_model_path
from ..hotkeys import HotkeyError, canonical_hotkey, parse_hotkey
from ..vosk_worker import MODEL_DIR_NAME, download_model, is_model_present
from .widgets import HotkeyEdit


class SettingsPage(QWidget):
    saved = Signal()
    status_message = Signal(str)

    def __init__(self, ctx, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._devices: list = []
        self._custom_model_path: str = ""
        self._model_queue: queue.Queue = queue.Queue()
        self._model_downloading = False
        self._loading = False

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 14)
        root.setSpacing(10)
        title = QLabel("SETTINGS")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget()
        form_root = QVBoxLayout(host)
        form_root.setContentsMargins(2, 2, 10, 8)
        form_root.setSpacing(12)

        # ================================================== AUDIO DEVICES
        audio_box, audio_form = self._group("AUDIO DEVICES")
        self.input_combo = QComboBox()
        self.input_combo.setToolTip("Physical microphone Havoc listens to")
        audio_form.addRow("Microphone", self.input_combo)
        self.primary_combo = QComboBox()
        self.primary_combo.setEditable(True)
        self.primary_combo.setToolTip(
            "Primary output: the virtual microphone cable. Default 'CABLE Input' is the playback side of VB-Cable;\n"
            "apps such as Discord or games select 'CABLE Output (VB-Audio Virtual Cable)' as their microphone."
        )
        audio_form.addRow("Primary output (virtual mic)", self.primary_combo)
        self.vb_status = QLabel("")
        self.vb_status.setObjectName("Banner")
        self.vb_status.setWordWrap(True)
        self.vb_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        audio_form.addRow("", self.vb_status)
        self.monitor_combo = QComboBox()
        self.monitor_combo.setToolTip("Optional extra output so you hear everything yourself (headphones / speakers)")
        audio_form.addRow("Monitor output (headphones)", self.monitor_combo)
        mon_row = QHBoxLayout()
        mon_row.setSpacing(10)
        self.monitor_check = QCheckBox("Hear everything on the monitor output")
        mon_row.addWidget(self.monitor_check)
        self.monitor_slider = QSlider(Qt.Horizontal)
        self.monitor_slider.setRange(0, 150)
        self.monitor_slider.setMinimumWidth(170)
        self.monitor_slider.valueChanged.connect(self._on_monitor_slider)
        mon_row.addWidget(self.monitor_slider, 1)
        self.monitor_value = QLabel("80%")
        self.monitor_value.setObjectName("Value")
        self.monitor_value.setMinimumWidth(46)
        mon_row.addWidget(self.monitor_value)
        audio_form.addRow("Monitor", mon_row)
        dev_row = QHBoxLayout()
        dev_row.setSpacing(8)
        self.refresh_devices_btn = QPushButton("↻ Refresh devices")
        self.refresh_devices_btn.setObjectName("GhostButton")
        self.refresh_devices_btn.clicked.connect(lambda: self._populate_device_combos())
        dev_row.addWidget(self.refresh_devices_btn)
        self.device_status = QLabel("")
        self.device_status.setObjectName("Hint")
        self.device_status.setWordWrap(True)
        dev_row.addWidget(self.device_status, 1)
        audio_form.addRow("", dev_row)
        audio_hint = QLabel(
            "Latency tip: 48 kHz with 240-frame blocks (5 ms) keeps the voice path under 20 ms in the engine. "
            "Voice pass-through to CABLE Input and the monitor runs continuously; sounds are mixed on top."
        )
        audio_hint.setObjectName("Hint")
        audio_hint.setWordWrap(True)
        audio_form.addRow("", audio_hint)
        form_root.addWidget(audio_box)

        # ================================================ VOICE PROCESSING
        proc_box, proc_form = self._group("VOICE PROCESSING")
        hp_row = QHBoxLayout()
        hp_row.setSpacing(10)
        self.hp_check = QCheckBox("High-pass filter")
        hp_row.addWidget(self.hp_check)
        self.hp_spin = self._dspin(20.0, 300.0, 5.0, " Hz", 0)
        hp_row.addWidget(self.hp_spin)
        hp_row.addWidget(self._hint("cuts rumble below the cutoff"))
        hp_row.addStretch(1)
        proc_form.addRow("Rumble filter", hp_row)
        dn_row = QHBoxLayout()
        dn_row.setSpacing(10)
        self.denoise_check = QCheckBox("Spectral noise reduction")
        dn_row.addWidget(self.denoise_check)
        self.denoise_spin = self._dspin(0.0, 24.0, 1.0, " dB", 0)
        self.denoise_spin.setToolTip("Maximum attenuation of steady background noise")
        dn_row.addWidget(self.denoise_spin)
        dn_row.addWidget(self._hint("max suppression of hiss / fans / keyboard noise"))
        dn_row.addStretch(1)
        proc_form.addRow("Noise reduction", dn_row)
        gate_row = QHBoxLayout()
        gate_row.setSpacing(10)
        self.gate_check = QCheckBox("Noise gate — threshold")
        gate_row.addWidget(self.gate_check)
        self.gate_thr_spin = self._dspin(-80.0, -10.0, 1.0, " dB", 0)
        gate_row.addWidget(self.gate_thr_spin)
        gate_row.addWidget(self._hint("release"))
        self.gate_rel_spin = self._dspin(10.0, 2000.0, 10.0, " ms", 0)
        gate_row.addWidget(self.gate_rel_spin)
        gate_row.addWidget(self._hint("closed floor"))
        self.gate_floor_spin = self._dspin(-80.0, 0.0, 1.0, " dB", 0)
        self.gate_floor_spin.setToolTip("How much quieter the signal gets while the gate is closed")
        gate_row.addWidget(self.gate_floor_spin)
        gate_row.addStretch(1)
        proc_form.addRow("Noise gate", gate_row)
        gain_row = QHBoxLayout()
        gain_row.setSpacing(10)
        self.voice_gain_spin = self._dspin(-12.0, 12.0, 0.5, " dB", 1)
        self.voice_gain_spin.setToolTip("Extra gain on your clean voice before mixing (0 dB recommended)")
        gain_row.addWidget(self.voice_gain_spin)
        gain_row.addWidget(self._hint("voice make-up gain · Audio block size:"))
        self.blocksize_combo = QComboBox()
        self.blocksize_combo.addItem("128 frames (2.7 ms)", 128)
        self.blocksize_combo.addItem("240 frames (5 ms) — recommended", 240)
        self.blocksize_combo.addItem("480 frames (10 ms)", 480)
        self.blocksize_combo.setToolTip("Smaller blocks = lower latency, slightly more CPU. Changing this restarts the audio engine.")
        gain_row.addWidget(self.blocksize_combo)
        gain_row.addStretch(1)
        proc_form.addRow("Voice", gain_row)
        form_root.addWidget(proc_box)

        # ================================================ TRIGGERS & LOUDNESS
        trig_box, trig_form = self._group("TRIGGERS · LOUDNESS · SCREAM")
        lm_row = QHBoxLayout()
        lm_row.setSpacing(10)
        self.loudness_check = QCheckBox("Dynamic volume matching · sensitivity")
        lm_row.addWidget(self.loudness_check)
        self.loudness_sens_spin = self._dspin(-12.0, 18.0, 0.5, " dB", 1)
        self.loudness_sens_spin.setToolTip("How many dB the sound sits above your measured voice level at trigger time")
        lm_row.addWidget(self.loudness_sens_spin)
        lm_row.addWidget(self._hint("over voice · quiet-mic floor"))
        self.loudness_floor_spin = self._dspin(-60.0, -10.0, 1.0, " dB", 0)
        lm_row.addWidget(self.loudness_floor_spin)
        lm_row.addWidget(self._hint("· max boost"))
        self.loudness_boost_spin = self._dspin(0.0, 30.0, 1.0, " dB", 0)
        lm_row.addWidget(self.loudness_boost_spin)
        lm_row.addStretch(1)
        trig_form.addRow("Volume matching", lm_row)
        cd_row = QHBoxLayout()
        cd_row.setSpacing(10)
        cd_row.addWidget(QLabel("Global cooldown between any two triggers"))
        self.global_cd_spin = self._dspin(0.0, 10.0, 0.05, " s", 2)
        cd_row.addWidget(self.global_cd_spin)
        cd_row.addStretch(1)
        trig_form.addRow("Cooldowns", cd_row)
        sc_row = QHBoxLayout()
        sc_row.setSpacing(10)
        self.scream_check = QCheckBox("Scream / loudness spike trigger · threshold")
        sc_row.addWidget(self.scream_check)
        self.scream_thr_spin = self._dspin(-30.0, 0.0, 0.5, " dB", 1)
        self.scream_thr_spin.setToolTip("Mic level (dBFS RMS) that counts as a scream")
        sc_row.addWidget(self.scream_thr_spin)
        sc_row.addWidget(self._hint("hold"))
        self.scream_hold_spin = self._dspin(20.0, 2000.0, 10.0, " ms", 0)
        sc_row.addWidget(self.scream_hold_spin)
        sc_row.addWidget(self._hint("cooldown"))
        self.scream_cd_spin = self._dspin(0.0, 30.0, 0.1, " s", 1)
        sc_row.addWidget(self.scream_cd_spin)
        sc_row.addStretch(1)
        trig_form.addRow("Scream", sc_row)
        sc_hint = QLabel(
            "A sound with “Scream trigger” enabled fires when your mic level stays above the threshold for the hold time. "
            "All other sounds need their trigger words, a hotkey or a click. There is no silence trigger."
        )
        sc_hint.setObjectName("Hint")
        sc_hint.setWordWrap(True)
        trig_form.addRow("", sc_hint)

        vosk_row = QHBoxLayout()
        vosk_row.setSpacing(10)
        self.vosk_check = QCheckBox("Keyword spotting with Vosk (offline English)")
        vosk_row.addWidget(self.vosk_check)
        self.browse_model_btn = QPushButton("Browse model…")
        self.browse_model_btn.setObjectName("GhostButton")
        self.browse_model_btn.clicked.connect(self._browse_model)
        vosk_row.addWidget(self.browse_model_btn)
        self.download_model_btn = QPushButton("Download model")
        self.download_model_btn.setObjectName("GhostButton")
        self.download_model_btn.clicked.connect(self._download_model)
        vosk_row.addWidget(self.download_model_btn)
        vosk_row.addStretch(1)
        trig_form.addRow("Speech recognition", vosk_row)
        self.model_status_label = QLabel("")
        self.model_status_label.setWordWrap(True)
        self.model_status_label.setObjectName("Hint")
        trig_form.addRow("", self.model_status_label)
        self.model_path_label = QLabel("")
        self.model_path_label.setObjectName("Hint")
        self.model_path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.model_path_label.setWordWrap(True)
        trig_form.addRow("Model folder", self.model_path_label)
        self.model_progress = QProgressBar()
        self.model_progress.setRange(0, 100)
        self.model_progress.setVisible(False)
        trig_form.addRow("", self.model_progress)
        self.model_progress_label = QLabel("")
        self.model_progress_label.setObjectName("Hint")
        self.model_progress_label.setVisible(False)
        trig_form.addRow("", self.model_progress_label)
        form_root.addWidget(trig_box)

        # ======================================================= HOTKEYS
        hk_box, hk_form = self._group("HOTKEYS")
        panic_row = QHBoxLayout()
        panic_row.setSpacing(8)
        self.panic_edit = HotkeyEdit()
        self.panic_edit.hotkeyChanged.connect(lambda *_: self._update_panic_status())
        panic_row.addWidget(self.panic_edit)
        clear_panic = QPushButton("Clear")
        clear_panic.setObjectName("GhostButton")
        clear_panic.clicked.connect(lambda: self.panic_edit.setText(""))
        panic_row.addWidget(clear_panic)
        panic_row.addWidget(self._hint("Panic mute silences microphone + sounds everywhere, also in fullscreen games."))
        panic_row.addStretch(1)
        hk_form.addRow("Panic mute hotkey", panic_row)
        self.panic_status = QLabel("")
        self.panic_status.setWordWrap(True)
        self.panic_status.setObjectName("Hint")
        hk_form.addRow("", self.panic_status)
        taken_row = QHBoxLayout()
        taken_row.setSpacing(8)
        self.taken_list = QListWidget()
        self.taken_list.setMaximumHeight(92)
        self.taken_list.setToolTip("Hotkeys that Windows refused because another app or game already owns them")
        taken_row.addWidget(self.taken_list, 1)
        col = QVBoxLayout()
        self.forget_taken_btn = QPushButton("Forget list")
        self.forget_taken_btn.setObjectName("GhostButton")
        self.forget_taken_btn.setToolTip("Clear the memory of taken hotkeys and try to register them again")
        self.forget_taken_btn.clicked.connect(self._forget_taken)
        col.addWidget(self.forget_taken_btn)
        col.addStretch(1)
        taken_row.addLayout(col)
        hk_form.addRow("Taken by other apps / games", taken_row)
        hk_hint = QLabel(
            "Every sound in the active pack has its own hotkey; pick them freely in “Sounds & Triggers”. "
            "If Windows refuses a hotkey (already registered by a game or other app), Havoc remembers it here and shows "
            "a warning + free alternatives in the editor. Hotkeys use Win32 RegisterHotKey, so they also work while a game is focused."
        )
        hk_hint.setObjectName("Hint")
        hk_hint.setWordWrap(True)
        hk_form.addRow("", hk_hint)
        form_root.addWidget(hk_box)

        # ======================================================= GENERAL
        gen_box, gen_form = self._group("GENERAL")
        self.tray_check = QCheckBox("Minimise to the system tray when closing the window")
        gen_form.addRow("Tray", self.tray_check)
        self.start_min_check = QCheckBox("Start minimised to the system tray")
        gen_form.addRow("", self.start_min_check)
        self.notif_check = QCheckBox("Show tray notifications for errors and warnings")
        gen_form.addRow("", self.notif_check)
        data_row = QHBoxLayout()
        data_row.setSpacing(8)
        self.data_dir_label = QLabel(str(self.ctx.data_dir))
        self.data_dir_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.data_dir_label.setWordWrap(True)
        data_row.addWidget(self.data_dir_label, 1)
        open_btn = QPushButton("Open folder")
        open_btn.setObjectName("GhostButton")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.ctx.data_dir))))
        data_row.addWidget(open_btn)
        gen_form.addRow("Data folder", data_row)
        if self.ctx.fallback_notice:
            fb = QLabel("⚠ " + self.ctx.fallback_notice)
            fb.setObjectName("Banner")
            fb.setProperty("level", "warn")
            fb.setWordWrap(True)
            gen_form.addRow("", fb)
        gen_form.addRow("", self._hint(f"Havoc {__version__} · sounds, packs, settings and logs are stored in the data folder above."))
        form_root.addWidget(gen_box)
        form_root.addStretch(1)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)

        # --------------------------------------------------------- footer
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.save_btn = QPushButton("Save settings")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self.save)
        footer.addWidget(self.save_btn)
        revert_btn = QPushButton("Revert")
        revert_btn.setObjectName("GhostButton")
        revert_btn.clicked.connect(lambda: self._load_from_settings(self.ctx.settings))
        footer.addWidget(revert_btn)
        reset_btn = QPushButton("Reset to defaults")
        reset_btn.setObjectName("GhostButton")
        reset_btn.clicked.connect(self._reset_defaults)
        footer.addWidget(reset_btn)
        self.save_label = QLabel("")
        self.save_label.setObjectName("Hint")
        self.save_label.setWordWrap(True)
        footer.addWidget(self.save_label, 1)
        root.addLayout(footer)

        self._model_timer = QTimer(self)
        self._model_timer.setInterval(120)
        self._model_timer.timeout.connect(self._poll_model)
        self._model_timer.start()

        self._load_from_settings(self.ctx.settings)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _hint(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("Hint")
        return lbl

    @staticmethod
    def _dspin(lo: float, hi: float, step: float, suffix: str, decimals: int) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setDecimals(decimals)
        s.setSuffix(suffix)
        s.setMinimumWidth(96)
        return s

    def _group(self, title: str):
        box = QGroupBox(title)
        form = QFormLayout(box)
        form.setSpacing(9)
        form.setContentsMargins(14, 18, 14, 12)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        return box, form

    @staticmethod
    def _set_banner(label: QLabel, text: str, level: str) -> None:
        label.setText(text)
        label.setProperty("level", level)
        label.style().unpolish(label)
        label.style().polish(label)

    # ------------------------------------------------------ device handling
    def _populate_device_combos(self, selection: dict | None = None) -> None:
        if selection is None:
            selection = {
                "input": self.input_combo.currentData() if self.input_combo.count() else self.ctx.settings.input_device,
                "primary": self.primary_combo.currentText().strip() if self.primary_combo.count() else self.ctx.settings.primary_output_device,
                "monitor": self.monitor_combo.currentData() if self.monitor_combo.count() else self.ctx.settings.monitor_output_device,
            }
        sel_in = selection.get("input") or ""
        sel_primary = selection.get("primary") or "CABLE Input"
        sel_mon = selection.get("monitor") or ""
        self.device_status.setText("")
        try:
            self._devices = list_devices()
        except Exception as exc:
            self._devices = []
            self.device_status.setText(f"⚠ {exc}")
        ins = input_devices(self._devices)
        outs = output_devices(self._devices)
        names_in = list(dict.fromkeys(d.name for d in ins))
        names_out = list(dict.fromkeys(d.name for d in outs))

        self.input_combo.blockSignals(True)
        self.input_combo.clear()
        self.input_combo.addItem("System default microphone", "")
        for name in names_in:
            self.input_combo.addItem(name, name)
        idx = self.input_combo.findData(sel_in)
        if idx < 0 and sel_in:
            self.input_combo.addItem(f"{sel_in}  (not connected)", sel_in)
            idx = self.input_combo.count() - 1
        self.input_combo.setCurrentIndex(max(0, idx))
        self.input_combo.blockSignals(False)

        self.primary_combo.blockSignals(True)
        self.primary_combo.clear()
        if "CABLE Input" not in names_out:
            self.primary_combo.addItem("CABLE Input")
        for name in names_out:
            self.primary_combo.addItem(name)
        self.primary_combo.setEditText(sel_primary)
        self.primary_combo.blockSignals(False)

        self.monitor_combo.blockSignals(True)
        self.monitor_combo.clear()
        self.monitor_combo.addItem("System default output (headphones / speakers)", "")
        for name in names_out:
            self.monitor_combo.addItem(name, name)
        idx = self.monitor_combo.findData(sel_mon)
        if idx < 0 and sel_mon:
            self.monitor_combo.addItem(f"{sel_mon}  (not connected)", sel_mon)
            idx = self.monitor_combo.count() - 1
        self.monitor_combo.setCurrentIndex(max(0, idx))
        self.monitor_combo.blockSignals(False)
        self._update_vb_status()

    def _update_vb_status(self) -> None:
        vb = find_vb_cable(self._devices)
        if vb is not None:
            self._set_banner(
                self.vb_status,
                f"✓ VB-Cable detected: “{vb.name}”. In Discord, OBS or a game, choose the microphone "
                "“CABLE Output (VB-Audio Virtual Cable)” to send Havoc's mix as your microphone.",
                "ok",
            )
        elif not self._devices:
            self._set_banner(self.vb_status, "⚠ No audio devices found. Connect audio hardware and press Refresh devices.", "warn")
        else:
            self._set_banner(self.vb_status, "⚠ " + VB_CABLE_HELP, "warn")

    def _update_vosk_paths(self) -> None:
        if self._custom_model_path:
            path = Path(self._custom_model_path)
        else:
            path = self.ctx.data_dir / "models" / MODEL_DIR_NAME
        present = is_model_present(path)
        self.model_path_label.setText(str(path))
        if present:
            self.model_status_label.setText("✓ Vosk model installed — English keyword spotting is ready.")
            self.model_status_label.setStyleSheet("color: #34d399;")
            self.download_model_btn.setText("Re-download model")
        else:
            self.model_status_label.setText(
                "⚠ Vosk model not installed. Click “Download model” (about 40 MB, one-time download), "
                "then Save settings. Without the model, keyword triggers are disabled; hotkeys, clicks and scream triggers still work."
            )
            self.model_status_label.setStyleSheet("color: #fbbf24;")
            self.download_model_btn.setText("Download model")

    # -------------------------------------------------------------- loading
    def _load_from_settings(self, s: Settings) -> None:
        self._loading = True
        try:
            self._populate_device_combos({"input": s.input_device, "primary": s.primary_output_device, "monitor": s.monitor_output_device})
            self.monitor_check.setChecked(s.monitor_enabled)
            self.monitor_slider.setValue(int(round(s.monitor_volume * 100)))
            self.monitor_value.setText(f"{int(round(s.monitor_volume * 100))}%")
            self.hp_check.setChecked(s.highpass_enabled)
            self.hp_spin.setValue(s.highpass_hz)
            self.denoise_check.setChecked(s.denoise_enabled)
            self.denoise_spin.setValue(s.denoise_strength_db)
            self.gate_check.setChecked(s.noise_gate_enabled)
            self.gate_thr_spin.setValue(s.gate_threshold_db)
            self.gate_rel_spin.setValue(s.gate_release_ms)
            self.gate_floor_spin.setValue(s.gate_floor_db)
            self.voice_gain_spin.setValue(s.voice_gain_db)
            idx = self.blocksize_combo.findData(s.blocksize)
            if idx < 0:
                idx = self.blocksize_combo.findData(240)
            self.blocksize_combo.setCurrentIndex(max(0, idx))
            self.loudness_check.setChecked(s.loudness_match_enabled)
            self.loudness_sens_spin.setValue(s.loudness_offset_db)
            self.loudness_floor_spin.setValue(s.loudness_voice_floor_db)
            self.loudness_boost_spin.setValue(s.loudness_max_boost_db)
            self.global_cd_spin.setValue(s.global_cooldown_s)
            self.scream_check.setChecked(s.scream_enabled)
            self.scream_thr_spin.setValue(s.scream_threshold_db)
            self.scream_hold_spin.setValue(s.scream_hold_ms)
            self.scream_cd_spin.setValue(s.scream_cooldown_s)
            self.vosk_check.setChecked(s.vosk_enabled)
            self._custom_model_path = s.vosk_model_path
            self.panic_edit.set_hotkey(s.panic_hotkey)
            self.tray_check.setChecked(s.minimize_to_tray)
            self.start_min_check.setChecked(s.start_minimized)
            self.notif_check.setChecked(s.show_notifications)
            self._update_vosk_paths()
            self._update_panic_status()
            self._update_taken_list()
            self.save_label.setText("")
        finally:
            self._loading = False

    def _reset_defaults(self) -> None:
        s = Settings()
        s.active_pack = self.ctx.settings.active_pack
        s.taken_hotkeys = dict(self.ctx.settings.taken_hotkeys)
        self._load_from_settings(s)
        self.save_label.setText("Defaults loaded — press Save settings to apply them.")

    # ------------------------------------------------------------- collecting
    def _collect_settings(self) -> Settings:
        s = Settings.from_dict(self.ctx.settings.to_dict())
        s.input_device = self.input_combo.currentData() or ""
        s.primary_output_device = self.primary_combo.currentText().strip() or "CABLE Input"
        s.monitor_output_device = self.monitor_combo.currentData() or ""
        s.monitor_enabled = bool(self.monitor_check.isChecked())
        s.monitor_volume = self.monitor_slider.value() / 100.0
        s.highpass_enabled = bool(self.hp_check.isChecked())
        s.highpass_hz = float(self.hp_spin.value())
        s.denoise_enabled = bool(self.denoise_check.isChecked())
        s.denoise_strength_db = float(self.denoise_spin.value())
        s.noise_gate_enabled = bool(self.gate_check.isChecked())
        s.gate_threshold_db = float(self.gate_thr_spin.value())
        s.gate_release_ms = float(self.gate_rel_spin.value())
        s.gate_floor_db = float(self.gate_floor_spin.value())
        s.voice_gain_db = float(self.voice_gain_spin.value())
        s.blocksize = int(self.blocksize_combo.currentData() or 240)
        s.loudness_match_enabled = bool(self.loudness_check.isChecked())
        s.loudness_offset_db = float(self.loudness_sens_spin.value())
        s.loudness_voice_floor_db = float(self.loudness_floor_spin.value())
        s.loudness_max_boost_db = float(self.loudness_boost_spin.value())
        s.global_cooldown_s = float(self.global_cd_spin.value())
        s.scream_enabled = bool(self.scream_check.isChecked())
        s.scream_threshold_db = float(self.scream_thr_spin.value())
        s.scream_hold_ms = float(self.scream_hold_spin.value())
        s.scream_cooldown_s = float(self.scream_cd_spin.value())
        s.vosk_enabled = bool(self.vosk_check.isChecked())
        s.vosk_model_path = self._custom_model_path
        s.panic_hotkey = self.panic_edit.hotkey()
        s.minimize_to_tray = bool(self.tray_check.isChecked())
        s.start_minimized = bool(self.start_min_check.isChecked())
        s.show_notifications = bool(self.notif_check.isChecked())
        s.taken_hotkeys = dict(self.ctx.hotkey_memory.entries)
        return s

    def save(self) -> bool:
        s = self._collect_settings()
        if s.panic_hotkey:
            try:
                s.panic_hotkey = canonical_hotkey(s.panic_hotkey)
            except HotkeyError as exc:
                self.save_label.setText(f"⚠ {exc}")
                return False
        self.ctx.apply_settings(s)
        self._update_vosk_paths()
        self._update_panic_status()
        self._update_taken_list()
        self._update_vb_status()
        self.save_label.setText("✓ Settings saved and applied.")
        self.saved.emit()
        self.status_message.emit("Settings saved.")
        return True

    # ----------------------------------------------------------- small slots
    def _on_monitor_slider(self, value: int) -> None:
        self.monitor_value.setText(f"{value}%")

    def _update_taken_list(self) -> None:
        self.taken_list.clear()
        taken = self.ctx.hotkey_memory.taken()
        for hk in taken:
            entry = self.ctx.hotkey_memory.entries.get(hk, {})
            self.taken_list.addItem(f"{hk} — {entry.get('reason', 'taken')} (seen {int(entry.get('count', 1))}×)")
        if not taken:
            self.taken_list.addItem("None — no hotkey conflicts remembered.")
        self.forget_taken_btn.setEnabled(bool(taken))

    def _forget_taken(self) -> None:
        self.ctx.hotkey_memory.entries.clear()
        self.ctx.apply_hotkeys()
        self._update_taken_list()
        self._update_panic_status()
        self.save_label.setText("Taken-hotkey memory cleared; hotkeys were re-registered.")

    def _update_panic_status(self) -> None:
        if not hasattr(self, "panic_status"):
            return
        hk = self.panic_edit.hotkey()
        res = self.ctx.hotkey_result
        if not hk:
            text, color = "Global panic hotkey is disabled. The PANIC button in the top bar still works.", "#fbbf24"
        else:
            try:
                canon = canonical_hotkey(hk)
            except HotkeyError as exc:
                canon = ""
                text, color = f"⚠ {exc}", "#fbbf24"
            if canon:
                if res is not None and canon in res.registered.values():
                    text, color = f"✓ {canon} is registered system-wide and works in fullscreen games.", "#34d399"
                elif res is not None and canon in res.failed:
                    code = res.failed[canon]
                    if code == "unavailable":
                        text, color = "Global hotkeys need Windows. This hotkey is saved but not active in this session.", "#8b9dbb"
                    elif code == "taken":
                        text, color = f"⚠ {canon} is in use by another app or game. Pick a different combination.", "#fbbf24"
                    else:
                        text, color = f"⚠ {canon} could not be registered ({code}). Pick a different combination.", "#fbbf24"
                elif self.ctx.hotkey_memory.is_taken(canon):
                    text, color = f"⚠ {canon} was taken by another app or game before. Pick a different combination.", "#fbbf24"
                else:
                    text, color = f"{canon} will be registered when you press Save settings.", "#8b9dbb"
        self.panic_status.setText(text)
        self.panic_status.setStyleSheet(f"color: {color};")

    # ------------------------------------------------------- Vosk model mgmt
    def _browse_model(self) -> None:
        start = str(self._custom_model_path or (self.ctx.data_dir / "models"))
        folder = QFileDialog.getExistingDirectory(self, "Select a Vosk model folder (e.g. vosk-model-small-en-us-0.15)", start)
        if not folder:
            return
        if not is_model_present(folder):
            self.save_label.setText("⚠ That folder does not look like an unpacked Vosk model (conf/ or am/ missing).")
            return
        self._custom_model_path = folder
        self._update_vosk_paths()
        self.save_label.setText("Model folder selected — press Save settings to use it.")

    def _download_model(self) -> None:
        if self._model_downloading:
            return
        self._model_downloading = True
        self.download_model_btn.setEnabled(False)
        self.model_progress.setVisible(True)
        self.model_progress.setValue(0)
        self.model_progress_label.setVisible(True)
        self.model_progress_label.setText("Starting download…")
        models_dir = self.ctx.data_dir / "models"

        def work() -> None:
            try:
                path = download_model(models_dir, progress_cb=lambda frac, msg: self._model_queue.put(("progress", frac, msg)))
                self._model_queue.put(("done", str(path), ""))
            except Exception as exc:
                self._model_queue.put(("error", "", str(exc)))

        threading.Thread(target=work, name="HavocModelDownload", daemon=True).start()

    def _poll_model(self) -> None:
        try:
            while True:
                kind, a, b = self._model_queue.get_nowait()
                if kind == "progress":
                    self.model_progress.setValue(int(float(a) * 100))
                    self.model_progress_label.setText(str(b))
                elif kind == "done":
                    self._model_downloading = False
                    self.download_model_btn.setEnabled(True)
                    self.model_progress.setVisible(False)
                    self.model_progress_label.setVisible(False)
                    self._custom_model_path = ""
                    self._update_vosk_paths()
                    self.vosk_check.setChecked(True)
                    self.save()
                    self.save_label.setText("✓ Speech model installed. Speech recognition started.")
                elif kind == "error":
                    self._model_downloading = False
                    self.download_model_btn.setEnabled(True)
                    self.model_progress.setVisible(False)
                    self.model_progress_label.setVisible(True)
                    self.model_progress_label.setText(f"⚠ {b}")
        except queue.Empty:
            pass
