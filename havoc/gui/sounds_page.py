"""Sounds page: pick a built-in sound and edit its hotkey, volume, cooldown and on/off state."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..hotkeys import HotkeyError, allocate_hotkey, canonical_hotkey, suggest_alternatives
from .widgets import HotkeyEdit, fmt_db


class SoundsPage(QWidget):
    changed = Signal()
    status_message = Signal(str)

    def __init__(self, ctx, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._current_id: str | None = None
        self._loading = False

        root = QHBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 14)
        root.setSpacing(14)

        # ------------------------------------------------ left: sound list
        left = QVBoxLayout()
        left.setSpacing(8)
        title = QLabel("SOUNDS")
        title.setObjectName("PageTitle")
        left.addWidget(title)
        hint = QLabel("Pick a sound to edit its hotkey, volume trim, cooldown and on/off state.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        left.addWidget(hint)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search sounds…")
        self.search.textChanged.connect(self._apply_filter)
        left.addWidget(self.search)
        self.list = QListWidget()
        self.list.setMinimumWidth(250)
        self.list.currentItemChanged.connect(self._on_item_changed)
        left.addWidget(self.list, 1)
        self.count_label = QLabel("")
        self.count_label.setObjectName("Hint")
        left.addWidget(self.count_label)
        root.addLayout(left, 0)

        # ------------------------------------------------ right: editor
        self.editor_card = QFrame()
        self.editor_card.setObjectName("Card")
        ec = QVBoxLayout(self.editor_card)
        ec.setContentsMargins(16, 14, 16, 14)
        ec.setSpacing(10)
        self.editor_title = QLabel("Select a sound")
        self.editor_title.setObjectName("SectionTitle")
        ec.addWidget(self.editor_title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        form_host = QWidget()
        form = QFormLayout(form_host)
        form.setContentsMargins(2, 2, 8, 2)
        form.setSpacing(9)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        hk_row = QHBoxLayout()
        hk_row.setSpacing(6)
        self.hotkey_edit = HotkeyEdit()
        self.hotkey_edit.hotkeyChanged.connect(self._update_hotkey_warnings)
        hk_row.addWidget(self.hotkey_edit, 1)
        self.clear_hotkey_btn = QPushButton("Clear")
        self.clear_hotkey_btn.setObjectName("GhostButton")
        self.clear_hotkey_btn.clicked.connect(self._clear_hotkey)
        hk_row.addWidget(self.clear_hotkey_btn)
        self.free_hotkey_btn = QPushButton("Use free key")
        self.free_hotkey_btn.setObjectName("GhostButton")
        self.free_hotkey_btn.setToolTip("Assign the first free hotkey that is not used by this pack, panic mute or a game/app")
        self.free_hotkey_btn.clicked.connect(self._use_free_hotkey)
        hk_row.addWidget(self.free_hotkey_btn)
        form.addRow("Hotkey", hk_row)
        self.hotkey_warn = QLabel("")
        self.hotkey_warn.setObjectName("Hint")
        self.hotkey_warn.setWordWrap(True)
        self.hotkey_warn.setStyleSheet("color: #fbbf24;")
        form.addRow("", self.hotkey_warn)

        self.trim_spin = self._spin(-24.0, 12.0, 0.5, " dB", decimals=1)
        self.trim_spin.setToolTip("Base volume trim for this sound, added on top of the automatic volume matching")
        form.addRow("Volume trim", self.trim_spin)

        self.cooldown_spin = self._spin(0.0, 60.0, 0.1, " s", decimals=1)
        self.cooldown_spin.setToolTip("Minimum time between two triggers of this sound")
        form.addRow("Cooldown", self.cooldown_spin)

        self.enabled_check = QCheckBox("Sound is enabled (hotkey, voice and scream triggers)")
        form.addRow("Enabled", self.enabled_check)

        self.fixed_label = QLabel("")
        self.fixed_label.setObjectName("Hint")
        self.fixed_label.setWordWrap(False)
        self.fixed_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Built-in preset", self.fixed_label)

        self.info_label = QLabel("")
        self.info_label.setObjectName("Hint")
        self.info_label.setWordWrap(True)
        self.info_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Audio", self.info_label)

        scroll.setWidget(form_host)
        ec.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.save_btn = QPushButton("Save changes")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self._save)
        buttons.addWidget(self.save_btn)
        self.revert_btn = QPushButton("Revert")
        self.revert_btn.setObjectName("GhostButton")
        self.revert_btn.clicked.connect(lambda: self._load_sound(self._current_id))
        buttons.addWidget(self.revert_btn)
        self.test_btn = QPushButton("▶ Test")
        self.test_btn.setObjectName("GhostButton")
        self.test_btn.clicked.connect(self._test_sound)
        buttons.addWidget(self.test_btn)
        buttons.addStretch(1)
        ec.addLayout(buttons)

        self.save_status = QLabel("")
        self.save_status.setObjectName("Hint")
        ec.addWidget(self.save_status)
        pro_hint = QLabel(
            "The trigger words, overlap rule and scream flag of the built-in sounds are fixed in the free edition. "
            "Custom triggers, your own sounds and custom packs are planned for Havoc Pro."
        )
        pro_hint.setObjectName("Hint")
        pro_hint.setWordWrap(True)
        ec.addWidget(pro_hint)
        self.editor_card.setEnabled(False)
        root.addWidget(self.editor_card, 1)

        self.refresh_list()

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _spin(lo: float, hi: float, step: float, suffix: str, decimals: int = 1) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setDecimals(decimals)
        s.setSuffix(suffix)
        s.setMinimumWidth(120)
        return s

    def _pack(self):
        return self.ctx.active_pack

    def _sound(self, sound_id):
        pack = self._pack()
        return pack.sound_by_id(sound_id) if pack and sound_id else None

    # ------------------------------------------------------------------ list
    def refresh_list(self, select_id: str | None = None) -> None:
        pack = self._pack()
        keep = select_id or self._current_id
        self.list.blockSignals(True)
        self.list.clear()
        if pack is not None:
            for sound in pack.sounds:
                item = QListWidgetItem()
                hk = sound.hotkey or "—"
                flags = ""
                if not sound.enabled:
                    flags = "  (off)"
                if sound.scream:
                    flags += "  🔊"
                if sound.id in self.ctx.missing_audio:
                    flags += "  ⚠"
                item.setText(f"{sound.title}{flags}\n   {hk}")
                item.setData(Qt.UserRole, sound.id)
                item.setToolTip(", ".join(sound.triggers) if sound.triggers else "No trigger words")
                self.list.addItem(item)
        self.list.blockSignals(False)
        self._apply_filter(self.search.text())
        total = len(pack.sounds) if pack else 0
        self.count_label.setText(f"{total} sounds in {pack.name}" if pack else "")
        target = self._find_item(keep)
        if target is not None:
            self.list.setCurrentItem(target)
        elif self.list.count() > 0:
            self.list.setCurrentRow(0)
        else:
            self._current_id = None
            self.editor_card.setEnabled(False)
            self.editor_title.setText("No sounds in this pack")

    def _find_item(self, sound_id: str | None) -> QListWidgetItem | None:
        if not sound_id:
            return None
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.data(Qt.UserRole) == sound_id:
                return item
        return None

    def _apply_filter(self, text: str) -> None:
        needle = (text or "").strip().lower()
        for i in range(self.list.count()):
            item = self.list.item(i)
            sound = self._sound(item.data(Qt.UserRole))
            hay = ""
            if sound is not None:
                hay = " ".join([sound.title, sound.hotkey, " ".join(sound.triggers), " ".join(sound.tags)]).lower()
            item.setHidden(bool(needle) and needle not in hay)

    def select_sound(self, sound_id: str) -> None:
        item = self._find_item(sound_id)
        if item is not None:
            item.setHidden(False)
            self.list.setCurrentItem(item)
            self._load_sound(sound_id)

    def _on_item_changed(self, current: QListWidgetItem | None, previous: QListWidgetItem | None) -> None:
        if current is None:
            return
        self._load_sound(current.data(Qt.UserRole))

    # ---------------------------------------------------------------- editor
    def _load_sound(self, sound_id: str | None) -> None:
        sound = self._sound(sound_id)
        if sound is None:
            self.editor_card.setEnabled(False)
            return
        self._loading = True
        previous_id = self._current_id
        self._current_id = sound.id
        self.editor_card.setEnabled(True)
        self.editor_title.setText(sound.title)
        self.hotkey_edit.set_hotkey(sound.hotkey)
        self.trim_spin.setValue(sound.volume_trim_db)
        self.cooldown_spin.setValue(sound.cooldown_s)
        self.enabled_check.setChecked(sound.enabled)
        triggers = ", ".join(f"“{t}”" for t in sound.triggers) if sound.triggers else "none"
        speech = "partial and final results" if sound.trigger_on_partial else "final results only"
        preset = [
            f"Triggers: {triggers} · Speech matching: {speech}",
            f"Overlap when playing: {sound.overlap} · Scream trigger: {'yes' if sound.scream else 'no'}",
        ]
        self.fixed_label.setText("\n".join(preset))
        clip = self.ctx.clips.get(sound.id)
        missing = self.ctx.missing_audio.get(sound.id)
        if clip is not None:
            info = (
                f"{clip.duration_s:.2f} s · RMS {fmt_db(clip.rms_db)} · peak {fmt_db(clip.peak_db)} · 48 kHz stereo"
            )
        elif missing:
            info = f"⚠ {missing}"
        else:
            info = "No audio loaded."
        self.info_label.setText(info)
        if sound_id != previous_id:
            # Keep the "Saved" confirmation visible when the list refreshes
            # after saving the sound that is already open in the editor.
            self.save_status.setText("")
        self._loading = False
        self._update_hotkey_warnings()

    def _update_hotkey_warnings(self, *_args) -> None:
        if self._loading:
            return
        text = self.hotkey_edit.hotkey()
        warn = ""
        suggestions: list[str] = []
        pack = self._pack()
        used = set(pack.used_hotkeys()) if pack else set()
        if self._current_id and self._sound(self._current_id):
            used.discard(self._sound(self._current_id).hotkey)
        taken = set(self.ctx.hotkey_memory.taken())
        exclude = set(used) | set(taken) | {canonical_hotkey(self.ctx.settings.panic_hotkey)}
        if text:
            try:
                canon = canonical_hotkey(text)
            except HotkeyError as exc:
                warn = f"⚠ {exc}"
            else:
                if canon in taken:
                    warn = f"⚠ {canon} is in use by another app or game (remembered from earlier attempts). Pick a different key."
                    suggestions = suggest_alternatives(canon, exclude, 3)
                else:
                    owner = None
                    if pack:
                        owner = next((s for s in pack.sounds if s.hotkey == canon and s.id != self._current_id), None)
                    if owner is not None:
                        warn = f"⚠ {canon} is already used by “{owner.title}” in this pack."
                        suggestions = suggest_alternatives(canon, exclude, 3)
                    elif canon == canonical_hotkey(self.ctx.settings.panic_hotkey):
                        warn = f"⚠ {canon} is the panic-mute hotkey."
                        suggestions = suggest_alternatives(canon, exclude, 3)
        if suggestions:
            warn += "  Free alternatives: " + ",  ".join(suggestions)
        self.hotkey_warn.setText(warn)

    def _clear_hotkey(self) -> None:
        self.hotkey_edit.setText("")
        self._update_hotkey_warnings()

    def _use_free_hotkey(self) -> None:
        pack = self._pack()
        if pack is None:
            return
        used = set(pack.used_hotkeys())
        sound = self._sound(self._current_id)
        if sound is not None:
            used.discard(sound.hotkey)
        exclude = list(self.ctx.hotkey_memory.taken()) + [self.ctx.settings.panic_hotkey]
        hk = allocate_hotkey(used, offset=len(pack.sounds), exclude=exclude)
        if hk:
            self.hotkey_edit.setText(hk)
        else:
            self.save_status.setText("No free hotkey left in the pool. Clear another sound's hotkey first.")
        self._update_hotkey_warnings()

    def _collect(self):
        sound = self._sound(self._current_id)
        if sound is None:
            return None
        hk_text = self.hotkey_edit.hotkey()
        if hk_text:
            try:
                hk_text = canonical_hotkey(hk_text)
            except HotkeyError as exc:
                self.save_status.setText(f"⚠ {exc}")
                return None
        return {
            "hotkey": hk_text,
            "volume_trim_db": float(self.trim_spin.value()),
            "cooldown_s": float(self.cooldown_spin.value()),
            "enabled": bool(self.enabled_check.isChecked()),
        }

    def _save(self) -> bool:
        sound = self._sound(self._current_id)
        if sound is None:
            return False
        data = self._collect()
        if data is None:
            return False
        pack = self._pack()
        if data["hotkey"] and pack is not None:
            for other in pack.sounds:
                if other.id != sound.id and other.hotkey == data["hotkey"]:
                    self.save_status.setText(f"⚠ Hotkey {data['hotkey']} is already used by “{other.title}”.")
                    return False
        # Preserve the sound's id while applying the edits.
        for key, value in data.items():
            setattr(sound, key, value)
        sound.normalize()
        self.ctx.sound_edited(sound.id)
        self.status_message.emit(f"Saved “{sound.title}”.")
        self._saved_message = "✓ Saved. Hotkey, volume and cooldown are live."
        self.refresh_list(sound.id)
        self.editor_title.setText(sound.title)
        self.save_status.setText(self._saved_message)
        self.changed.emit()
        return True

    def _test_sound(self) -> None:
        if self._current_id:
            self.ctx.trigger_sound(self._current_id, "manual")
