"""Settings page (free edition): audio devices, speech recognition, hotkeys and general."""

from __future__ import annotations

import queue
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..audio.devices import (
    VB_CABLE_HELP,
    find_vb_cable,
    input_devices,
    list_devices,
    output_devices,
)
from ..config import Settings
from ..hotkeys import HotkeyError, canonical_hotkey
from ..i18n import AUTO_LANGUAGE, LANGUAGE_NAMES, LANGUAGES, tr
from ..vosk_worker import MODEL_DIR_NAME, download_model, is_model_present
from ..update_history import update_history_text
from ..i18n_qt import trw
from .widgets import HotkeyEdit, WrapLabel


class SettingsPage(QWidget):
    saved = Signal()
    status_message = Signal(str)

    def __init__(self, ctx, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._devices: list = []
        self._model_queue: queue.Queue = queue.Queue()
        self._model_downloading = False
        self._loading = False
        self._save_key: tuple[str, dict] | None = None
        self._update_info = None

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 14)
        root.setSpacing(10)
        title = QLabel(tr("SETTINGS"))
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
        self.input_combo.setMinimumWidth(240)
        self.input_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.input_combo.setToolTip(tr("Physical microphone Havoc listens to"))
        audio_form.addRow(tr("Microphone"), self.input_combo)
        self.primary_combo = QComboBox()
        self.primary_combo.setMinimumWidth(240)
        self.primary_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.primary_combo.setEditable(True)
        self.primary_combo.setToolTip(
            tr(
                "Primary output: the virtual microphone cable. Default 'CABLE Input' is the playback side of VB-Cable;\n"
                "apps such as Discord or games select 'CABLE Output (VB-Audio Virtual Cable)' as their microphone."
            )
        )
        audio_form.addRow(tr("Primary output (virtual mic)"), self.primary_combo)
        self.vb_status = WrapLabel("")
        self.vb_status.setObjectName("Banner")
        self.vb_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        audio_form.addRow(self.vb_status)
        self.monitor_combo = QComboBox()
        self.monitor_combo.setMinimumWidth(240)
        self.monitor_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.monitor_combo.setToolTip(
            tr("Optional extra output so you hear everything yourself (headphones / speakers)")
        )
        audio_form.addRow(tr("Monitor output (headphones)"), self.monitor_combo)
        mon_row = QHBoxLayout()
        mon_row.setSpacing(10)
        self.monitor_check = QCheckBox(tr("Hear everything on the monitor output"))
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
        audio_form.addRow(tr("Monitor"), mon_row)
        dev_row = QHBoxLayout()
        dev_row.setSpacing(8)
        self.refresh_devices_btn = QPushButton(tr("↻ Refresh devices"))
        self.refresh_devices_btn.setObjectName("GhostButton")
        self.refresh_devices_btn.clicked.connect(lambda: self._populate_device_combos())
        dev_row.addWidget(self.refresh_devices_btn)
        self.device_status = WrapLabel("")
        self.device_status.setObjectName("Hint")
        dev_row.addWidget(self.device_status, 1)
        audio_form.addRow(dev_row)
        audio_hint = WrapLabel(
            tr(
                "Latency tip: 48 kHz with 240-frame blocks (5 ms) keeps the voice path under 20 ms in the engine. "
                "Voice pass-through to CABLE Input and the monitor runs continuously; sounds are mixed on top."
            )
        )
        audio_hint.setObjectName("Hint")
        audio_form.addRow(audio_hint)
        form_root.addWidget(audio_box)

        # ================================================ SPEECH RECOGNITION
        speech_box, speech_form = self._group("SPEECH RECOGNITION")
        vosk_row = QHBoxLayout()
        vosk_row.setSpacing(10)
        self.vosk_check = QCheckBox(tr("Keyword spotting with Vosk (offline English)"))
        vosk_row.addWidget(self.vosk_check)
        self.download_model_btn = QPushButton(tr("Download model"))
        self.download_model_btn.setObjectName("GhostButton")
        self.download_model_btn.clicked.connect(self._download_model)
        vosk_row.addWidget(self.download_model_btn)
        vosk_row.addStretch(1)
        speech_form.addRow(tr("Speech"), vosk_row)
        self.model_status_label = WrapLabel("")
        self.model_status_label.setObjectName("Hint")
        speech_form.addRow(self.model_status_label)
        self.model_path_label = QLabel("")
        self.model_path_label.setObjectName("Hint")
        self.model_path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.model_path_label.setWordWrap(False)
        speech_form.addRow(tr("Model folder"), self.model_path_label)
        self.model_progress = QProgressBar()
        self.model_progress.setRange(0, 100)
        self.model_progress.setVisible(False)
        speech_form.addRow("", self.model_progress)
        self.model_progress_label = QLabel("")
        self.model_progress_label.setObjectName("Hint")
        self.model_progress_label.setVisible(False)
        speech_form.addRow("", self.model_progress_label)
        speech_hint = WrapLabel(
            tr(
                "The free edition includes the built-in scream trigger, dynamic volume matching and the voice cleanup chain "
                "with fixed studio presets. Havoc Pro (coming soon) adds full audio and trigger tuning."
            )
        )
        speech_hint.setObjectName("Hint")
        speech_form.addRow(speech_hint)
        form_root.addWidget(speech_box)

        # ======================================================= HOTKEYS
        hk_box, hk_form = self._group("HOTKEYS")
        panic_row = QHBoxLayout()
        panic_row.setSpacing(8)
        self.panic_edit = HotkeyEdit()
        self.panic_edit.hotkeyChanged.connect(lambda *_: self._update_panic_status())
        panic_row.addWidget(self.panic_edit)
        clear_panic = QPushButton(tr("Clear"))
        clear_panic.setObjectName("GhostButton")
        clear_panic.clicked.connect(lambda: self.panic_edit.setText(""))
        panic_row.addWidget(clear_panic)
        panic_row.addStretch(1)
        hk_form.addRow(tr("Panic mute hotkey"), panic_row)
        hk_form.addRow(
            self._hint(tr("Panic mute silences microphone + sounds everywhere, also in fullscreen games."))
        )
        self.panic_status = WrapLabel("")
        self.panic_status.setObjectName("Hint")
        hk_form.addRow(self.panic_status)
        taken_row = QHBoxLayout()
        taken_row.setSpacing(8)
        self.taken_list = QListWidget()
        self.taken_list.setMaximumHeight(92)
        self.taken_list.setWordWrap(True)
        self.taken_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.taken_list.setToolTip(
            tr("Hotkeys that Windows refused because another app or game already owns them")
        )
        taken_row.addWidget(self.taken_list, 1)
        col = QVBoxLayout()
        self.forget_taken_btn = QPushButton(tr("Forget list"))
        self.forget_taken_btn.setObjectName("GhostButton")
        self.forget_taken_btn.setToolTip(
            tr("Clear the memory of taken hotkeys and try to register them again")
        )
        self.forget_taken_btn.clicked.connect(self._forget_taken)
        col.addWidget(self.forget_taken_btn)
        col.addStretch(1)
        taken_row.addLayout(col)
        hk_form.addRow(tr("Taken by other apps / games"), taken_row)
        hk_hint = WrapLabel(
            tr(
                "Every sound in the active pack has its own hotkey; pick them freely in “Sounds”. "
                "If Windows refuses a hotkey (already registered by a game or other app), Havoc remembers it here and shows "
                "a warning + free alternatives in the editor. Hotkeys use Win32 RegisterHotKey, so they also work while a game is focused."
            )
        )
        hk_hint.setObjectName("Hint")
        hk_form.addRow(hk_hint)
        form_root.addWidget(hk_box)

        # ======================================================= GENERAL
        gen_box, gen_form = self._group("GENERAL")
        lang_row = QHBoxLayout()
        lang_row.setSpacing(8)
        self.language_combo = QComboBox()
        self.language_combo.setMinimumWidth(200)
        self.language_combo.setToolTip(
            tr("Interface language — Automatic follows your Windows display language")
        )
        self.language_combo.addItem(tr("Automatic (system language)"), AUTO_LANGUAGE)
        for code in LANGUAGES:
            self.language_combo.addItem(LANGUAGE_NAMES[code], code)
        lang_row.addWidget(self.language_combo)
        lang_row.addStretch(1)
        gen_form.addRow(tr("Interface language"), lang_row)
        self.tray_check = QCheckBox(tr("Minimise to the system tray when closing the window"))
        gen_form.addRow(tr("Tray"), self.tray_check)
        self.start_min_check = QCheckBox(tr("Start minimised to the system tray"))
        gen_form.addRow("", self.start_min_check)
        self.notif_check = QCheckBox(tr("Show tray notifications for errors and warnings"))
        gen_form.addRow("", self.notif_check)
        data_row = QHBoxLayout()
        data_row.setSpacing(8)
        self.data_dir_label = WrapLabel(str(self.ctx.data_dir))
        self.data_dir_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        data_row.addWidget(self.data_dir_label, 1)
        open_btn = QPushButton(tr("Open folder"))
        open_btn.setObjectName("GhostButton")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.ctx.data_dir))))
        data_row.addWidget(open_btn)
        gen_form.addRow(tr("Data folder"), data_row)
        if self.ctx.fallback_notice:
            fb = WrapLabel("⚠ " + self.ctx.fallback_notice)
            fb.setObjectName("Banner")
            fb.setProperty("level", "warn")
            gen_form.addRow(fb)
        gen_form.addRow(
            self._hint(
                tr(
                    "Havoc {version} Free · sounds, packs, settings and logs are stored in the data folder above.",
                    version=__version__,
                )
            ),
        )
        form_root.addWidget(gen_box)

        # ======================================================= UPDATES
        upd_box, upd_form = self._group("UPDATES")
        self.version_info_label = QLabel()
        trw(self.version_info_label, "Havoc {version} Free", version=__version__)
        upd_form.addRow(trw(QLabel(), "Current version"), self.version_info_label)
        upd_row = QHBoxLayout()
        upd_row.setSpacing(8)
        self.check_update_btn = QPushButton()
        trw(self.check_update_btn, "Check for updates")
        self.check_update_btn.setObjectName("GhostButton")
        self.check_update_btn.clicked.connect(self._check_updates)
        upd_row.addWidget(self.check_update_btn)
        self.update_status = WrapLabel("")
        self.update_status.setObjectName("Hint")
        self.update_status.setWordWrap(True)
        upd_row.addWidget(self.update_status, 1)
        upd_form.addRow(trw(QLabel(), "Update status"), upd_row)
        self.update_history_view = WrapLabel()
        self.update_history_view.setObjectName("Hint")
        self.update_history_view.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.update_history_view.setText(update_history_text())
        upd_form.addRow(trw(QLabel(), "Recent updates"), self.update_history_view)
        form_root.addWidget(upd_box)

        # ======================================================= FREE / PRO
        pro_box = QGroupBox()
        trw(pro_box, "HAVOC FREE · HAVOC PRO", prop="title")
        pro_layout = QVBoxLayout(pro_box)
        pro_layout.setContentsMargins(14, 18, 14, 12)
        pro_layout.setSpacing(6)
        free_label = WrapLabel(
            tr(
                "Included in this free edition: 32 original sounds in 4 packs (one active pack at a time), "
                "voice and scream triggers, editable hotkeys, volume trim and cooldown per sound, live dashboard, "
                "panic mute and offline speech recognition."
            )
        )
        free_label.setObjectName("Hint")
        pro_layout.addWidget(free_label)
        pro_label = WrapLabel(
            tr(
                "Havoc Pro (coming soon): your own sounds, custom packs, multiple active packs at once, "
                "a full trigger editor and advanced audio and trigger tuning."
            )
        )
        pro_label.setObjectName("Hint")
        pro_layout.addWidget(pro_label)
        form_root.addWidget(pro_box)
        form_root.addStretch(1)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)

        # --------------------------------------------------------- footer
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.save_btn = QPushButton(tr("Save settings"))
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self.save)
        footer.addWidget(self.save_btn)
        revert_btn = QPushButton(tr("Revert"))
        revert_btn.setObjectName("GhostButton")
        revert_btn.clicked.connect(lambda: self._load_from_settings(self.ctx.settings))
        footer.addWidget(revert_btn)
        reset_btn = QPushButton(tr("Reset to defaults"))
        reset_btn.setObjectName("GhostButton")
        reset_btn.clicked.connect(self._reset_defaults)
        footer.addWidget(reset_btn)
        self.save_label = WrapLabel("")
        self.save_label.setObjectName("Hint")
        footer.addWidget(self.save_label, 1)
        root.addLayout(footer)

        self._model_timer = QTimer(self)
        self._model_timer.setInterval(120)
        self._model_timer.timeout.connect(self._poll_model)
        self._model_timer.start()

        self._load_from_settings(self.ctx.settings)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _hint(text: str) -> WrapLabel:
        lbl = WrapLabel(text)
        lbl.setObjectName("Hint")
        return lbl

    def _group(self, title: str):
        box = QGroupBox()
        trw(box, title, prop="title")
        form = QFormLayout(box)
        form.setSpacing(9)
        form.setContentsMargins(14, 18, 14, 12)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        return box, form

    @staticmethod
    def _set_banner(label: QLabel, text: str, level: str) -> None:
        label.setText(text)
        label.setProperty("level", level)
        label.style().unpolish(label)
        label.style().polish(label)

    def _set_save_label(self, key: str | None, **kwargs) -> None:
        self._save_key = (key, kwargs) if key else None
        self.save_label.setText(tr(key, **kwargs) if key else "")

    # ------------------------------------------------------ device handling
    def _populate_device_combos(self, selection: dict | None = None, *, keep_selection: bool = False) -> None:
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
            self.device_status.setText("⚠ " + tr(str(exc)))
        ins = input_devices(self._devices)
        outs = output_devices(self._devices)
        names_in = list(dict.fromkeys(d.name for d in ins))
        names_out = list(dict.fromkeys(d.name for d in outs))

        self.input_combo.blockSignals(True)
        self.input_combo.clear()
        self.input_combo.addItem(tr("System default microphone"), "")
        for name in names_in:
            self.input_combo.addItem(name, name)
        idx = self.input_combo.findData(sel_in)
        if idx < 0 and sel_in:
            self.input_combo.addItem(
                tr("{device}  (not connected)", device=sel_in), sel_in
            )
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
        self.monitor_combo.addItem(tr("System default output (headphones / speakers)"), "")
        for name in names_out:
            self.monitor_combo.addItem(name, name)
        idx = self.monitor_combo.findData(sel_mon)
        if idx < 0 and sel_mon:
            self.monitor_combo.addItem(
                tr("{device}  (not connected)", device=sel_mon), sel_mon
            )
            idx = self.monitor_combo.count() - 1
        self.monitor_combo.setCurrentIndex(max(0, idx))
        self.monitor_combo.blockSignals(False)
        self._update_vb_status()

    def _update_vb_status(self) -> None:
        vb = find_vb_cable(self._devices)
        if vb is not None:
            self._set_banner(
                self.vb_status,
                tr(
                    "✓ VB-Cable detected: “{device}”. In Discord, OBS or a game, choose the microphone "
                    "“CABLE Output (VB-Audio Virtual Cable)” to send Havoc's mix as your microphone.",
                    device=vb.name,
                ),
                "ok",
            )
        elif not self._devices:
            self._set_banner(
                self.vb_status,
                tr("⚠ No audio devices found. Connect audio hardware and press Refresh devices."),
                "warn",
            )
        else:
            self._set_banner(self.vb_status, "⚠ " + tr(VB_CABLE_HELP), "warn")

    def _update_vosk_paths(self) -> None:
        path = self.ctx.vosk_model_path()
        present = is_model_present(path)
        self.model_path_label.setText(str(path))
        self.model_path_label.setToolTip(str(path))
        label = tr("English")
        if present:
            self.model_status_label.setText(
                tr("✓ {label} Vosk model installed — keyword spotting is ready.", label=label)
            )
            self.model_status_label.setStyleSheet("color: #34d399;")
            self.download_model_btn.setText(tr("Re-download model"))
        else:
            self.model_status_label.setText(
                tr(
                    "⚠ {label} Vosk model not installed. Click “Download model” (about 40 MB, one-time download), "
                    "then Save settings. Without the model, keyword triggers are disabled; hotkeys, clicks and scream triggers still work.",
                    label=label,
                )
            )
            self.model_status_label.setStyleSheet("color: #fbbf24;")
            self.download_model_btn.setText(tr("Download model"))

    # -------------------------------------------------------------- loading
    def _load_from_settings(self, s: Settings) -> None:
        self._loading = True
        try:
            self._populate_device_combos({"input": s.input_device, "primary": s.primary_output_device, "monitor": s.monitor_output_device})
            self.monitor_check.setChecked(s.monitor_enabled)
            self.monitor_slider.setValue(int(round(s.monitor_volume * 100)))
            self.monitor_value.setText(f"{int(round(s.monitor_volume * 100))}%")
            self.vosk_check.setChecked(s.vosk_enabled)
            self.panic_edit.set_hotkey(s.panic_hotkey)
            self.tray_check.setChecked(s.minimize_to_tray)
            self.start_min_check.setChecked(s.start_minimized)
            self.notif_check.setChecked(s.show_notifications)
            lang_idx = self.language_combo.findData(s.ui_language)
            self.language_combo.setCurrentIndex(max(0, lang_idx))
            self._update_vosk_paths()
            self._update_panic_status()
            self._update_taken_list()
            self._set_save_label(None)
        finally:
            self._loading = False

    def _reset_defaults(self) -> None:
        s = Settings()
        s.active_pack = self.ctx.settings.active_pack
        s.taken_hotkeys = dict(self.ctx.settings.taken_hotkeys)
        self._load_from_settings(s)
        self._set_save_label("Defaults loaded — press Save settings to apply them.")

    # ------------------------------------------------------------- collecting
    def _collect_settings(self) -> Settings:
        s = Settings.from_dict(self.ctx.settings.to_dict())
        s.input_device = self.input_combo.currentData() or ""
        s.primary_output_device = self.primary_combo.currentText().strip() or "CABLE Input"
        s.monitor_output_device = self.monitor_combo.currentData() or ""
        s.monitor_enabled = bool(self.monitor_check.isChecked())
        s.monitor_volume = self.monitor_slider.value() / 100.0
        s.vosk_enabled = bool(self.vosk_check.isChecked())
        s.panic_hotkey = self.panic_edit.hotkey()
        s.minimize_to_tray = bool(self.tray_check.isChecked())
        s.start_minimized = bool(self.start_min_check.isChecked())
        s.show_notifications = bool(self.notif_check.isChecked())
        s.ui_language = self.language_combo.currentData() or AUTO_LANGUAGE
        s.taken_hotkeys = dict(self.ctx.hotkey_memory.entries)
        return s

    def save(self) -> bool:
        s = self._collect_settings()
        if s.panic_hotkey:
            try:
                s.panic_hotkey = canonical_hotkey(s.panic_hotkey)
            except HotkeyError as exc:
                self.save_label.setText("⚠ " + tr(str(exc)))
                self._save_key = None
                return False
        self.ctx.apply_settings(s)
        self._update_vosk_paths()
        self._update_panic_status()
        self._update_taken_list()
        self._update_vb_status()
        self._set_save_label("✓ Settings saved and applied.")
        self.saved.emit()
        self.status_message.emit(tr("Settings saved."))
        return True

    # ----------------------------------------------------------- small slots
    def _on_monitor_slider(self, value: int) -> None:
        self.monitor_value.setText(f"{value}%")

    def _update_taken_list(self) -> None:
        self.taken_list.clear()
        taken = self.ctx.hotkey_memory.taken()
        for hk in taken:
            entry = self.ctx.hotkey_memory.entries.get(hk, {})
            reason = tr(entry.get("reason", "taken"))
            self.taken_list.addItem(
                tr(
                    "{hotkey} — {reason} (seen {count}×)",
                    hotkey=hk,
                    reason=reason,
                    count=int(entry.get("count", 1)),
                )
            )
        if not taken:
            self.taken_list.addItem(tr("None — no hotkey conflicts remembered."))
        self.forget_taken_btn.setEnabled(bool(taken))

    def _forget_taken(self) -> None:
        self.ctx.hotkey_memory.entries.clear()
        self.ctx.apply_hotkeys()
        self._update_taken_list()
        self._update_panic_status()
        self._set_save_label("Taken-hotkey memory cleared; hotkeys were re-registered.")

    # --------------------------------------------------------------- updates
    def _check_updates(self) -> None:
        self.update_status.setText(tr("Checking for updates…"))
        self._update_info = None
        self.ctx.check_for_update_async(force=True)

    def set_update_status(self, info) -> None:
        self._update_info = info
        if info is None:
            self.update_status.setText(tr("Checking for updates…"))
            return
        if info.available:
            text = tr("Update available: v{version}", version=info.version)
        elif info.reason == "up_to_date":
            text = tr("You are up to date (v{version}).", version=info.current_version)
        elif info.reason == "throttled":
            return
        elif info.reason == "error":
            text = tr("Update check failed: {message}", message=info.message)
        else:
            text = ""
        self.update_status.setText(text)

    def _update_panic_status(self) -> None:
        if not hasattr(self, "panic_status"):
            return
        hk = self.panic_edit.hotkey()
        res = self.ctx.hotkey_result
        if not hk:
            text, color = tr(
                "Global panic hotkey is disabled. The PANIC button in the top bar still works."
            ), "#fbbf24"
        else:
            try:
                canon = canonical_hotkey(hk)
            except HotkeyError as exc:
                canon = ""
                text, color = "⚠ " + tr(str(exc)), "#fbbf24"
            if canon:
                if res is not None and canon in res.registered.values():
                    text, color = (
                        tr("✓ {hotkey} is registered system-wide and works in fullscreen games.", hotkey=canon),
                        "#34d399",
                    )
                elif res is not None and canon in res.failed:
                    code = res.failed[canon]
                    if code == "unavailable":
                        text, color = tr(
                            "Global hotkeys need Windows. This hotkey is saved but not active in this session."
                        ), "#8b9dbb"
                    elif code == "taken":
                        text, color = (
                            tr(
                                "⚠ {hotkey} is in use by another app or game. Pick a different combination.",
                                hotkey=canon,
                            ),
                            "#fbbf24",
                        )
                    else:
                        text, color = (
                            tr(
                                "⚠ {hotkey} could not be registered ({code}). Pick a different combination.",
                                hotkey=canon,
                                code=code,
                            ),
                            "#fbbf24",
                        )
                elif self.ctx.hotkey_memory.is_taken(canon):
                    text, color = (
                        tr(
                            "⚠ {hotkey} was taken by another app or game before. Pick a different combination.",
                            hotkey=canon,
                        ),
                        "#fbbf24",
                    )
                else:
                    text, color = (
                        tr("{hotkey} will be registered when you press Save settings.", hotkey=canon),
                        "#8b9dbb",
                    )
        self.panic_status.setText(text)
        self.panic_status.setStyleSheet(f"color: {color};")

    # ------------------------------------------------------- Vosk model mgmt
    def _download_model(self) -> None:
        if self._model_downloading:
            return
        self._model_downloading = True
        self.download_model_btn.setEnabled(False)
        self.model_progress.setVisible(True)
        self.model_progress.setValue(0)
        self.model_progress_label.setVisible(True)
        self.model_progress_label.setText(tr("Starting download…"))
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
                    self.ctx.settings.vosk_model_path = ""
                    self._update_vosk_paths()
                    self.vosk_check.setChecked(True)
                    self.save()
                    self._set_save_label("✓ Speech model installed. Speech recognition started.")
                elif kind == "error":
                    self._model_downloading = False
                    self.download_model_btn.setEnabled(True)
                    self.model_progress.setVisible(False)
                    self.model_progress_label.setVisible(True)
                    self.model_progress_label.setText("⚠ " + str(b))
        except queue.Empty:
            pass

    # -------------------------------------------------------------- language
    def retranslate(self) -> None:
        self.language_combo.setItemText(0, tr("Automatic (system language)"))
        self.language_combo.setToolTip(
            tr("Interface language — Automatic follows your Windows display language")
        )
        lang_idx = self.language_combo.findData(self.ctx.settings.ui_language)
        self.language_combo.blockSignals(True)
        self.language_combo.setCurrentIndex(max(0, lang_idx))
        self.language_combo.blockSignals(False)
        self._populate_device_combos(keep_selection=True)
        self._update_vosk_paths()
        self._update_panic_status()
        self._update_taken_list()
        if self._update_info is not None:
            self.set_update_status(self._update_info)
        if self._save_key is not None:
            key, kwargs = self._save_key
            self.save_label.setText(tr(key, **kwargs))
