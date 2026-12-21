"""Pack Manager page: create, edit, switch, import and export sound packs."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..packs import PackError


class PacksPage(QWidget):
    packs_changed = Signal()
    status_message = Signal(str)

    def __init__(self, ctx, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._current_id: str | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 14)
        root.setSpacing(12)
        title = QLabel("PACK MANAGER")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        hint = QLabel("Exactly one pack is active at a time. Create your own packs, edit them, or share them as .zip files.")
        hint.setObjectName("Hint")
        root.addWidget(hint)

        body = QHBoxLayout()
        body.setSpacing(14)

        # ----------------------------------------------------- left: list
        left = QVBoxLayout()
        left.setSpacing(8)
        self.list = QListWidget()
        self.list.setMinimumWidth(260)
        self.list.currentItemChanged.connect(self._on_selected)
        left.addWidget(self.list, 1)
        self.set_active_btn = QPushButton("Set as active pack")
        self.set_active_btn.setObjectName("PrimaryButton")
        self.set_active_btn.clicked.connect(self._set_active)
        left.addWidget(self.set_active_btn)
        imp_btn = QPushButton("Import pack (.zip)…")
        imp_btn.setObjectName("GhostButton")
        imp_btn.clicked.connect(self._import_pack)
        left.addWidget(imp_btn)
        body.addLayout(left, 0)

        # ----------------------------------------------------- right: editor
        right = QVBoxLayout()
        right.setSpacing(12)
        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(9)
        self.card_title = QLabel("Pack details")
        self.card_title.setObjectName("SectionTitle")
        cl.addWidget(self.card_title)
        form = QFormLayout()
        form.setSpacing(9)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(60)
        form.addRow("Name", self.name_edit)
        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setMaximumHeight(70)
        self.desc_edit.setPlaceholderText("Short description shown on the soundboard")
        form.addRow("Description", self.desc_edit)
        color_row = QHBoxLayout()
        color_row.setSpacing(8)
        self.color_edit = QLineEdit()
        self.color_edit.setMaxLength(7)
        self.color_edit.setFixedWidth(96)
        self.color_edit.setPlaceholderText("#22d3ee")
        color_row.addWidget(self.color_edit)
        self.color_swatch = QLabel()
        self.color_swatch.setFixedSize(26, 26)
        color_row.addWidget(self.color_swatch)
        pick_btn = QPushButton("Pick colour…")
        pick_btn.setObjectName("GhostButton")
        pick_btn.clicked.connect(self._pick_color)
        color_row.addWidget(pick_btn)
        color_row.addStretch(1)
        form.addRow("Accent colour", color_row)
        self.stats_label = QLabel("")
        self.stats_label.setObjectName("Hint")
        self.stats_label.setWordWrap(True)
        form.addRow("Details", self.stats_label)
        cl.addLayout(form)
        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #fbbf24;")
        self.error_label.setWordWrap(True)
        cl.addWidget(self.error_label)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.save_btn = QPushButton("Save details")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self._save_details)
        btn_row.addWidget(self.save_btn)
        self.export_btn = QPushButton("Export .zip…")
        self.export_btn.setObjectName("GhostButton")
        self.export_btn.clicked.connect(self._export_pack)
        btn_row.addWidget(self.export_btn)
        btn_row.addStretch(1)
        self.delete_btn = QPushButton("Delete pack")
        self.delete_btn.setObjectName("DangerButton")
        self.delete_btn.clicked.connect(self._delete_pack)
        btn_row.addWidget(self.delete_btn)
        cl.addLayout(btn_row)
        right.addWidget(card)

        create_card = QFrame()
        create_card.setObjectName("Card")
        ccl = QVBoxLayout(create_card)
        ccl.setContentsMargins(16, 14, 16, 14)
        ccl.setSpacing(8)
        ct = QLabel("Create a new pack")
        ct.setObjectName("SectionTitle")
        ccl.addWidget(ct)
        crow = QHBoxLayout()
        crow.setSpacing(8)
        self.new_name = QLineEdit()
        self.new_name.setPlaceholderText("Pack name, e.g. “Party Night”")
        self.new_name.setMaxLength(60)
        crow.addWidget(self.new_name, 2)
        self.new_desc = QLineEdit()
        self.new_desc.setPlaceholderText("Short description (optional)")
        self.new_desc.setMaxLength(140)
        crow.addWidget(self.new_desc, 3)
        self.new_color = QLineEdit("#8b5cf6")
        self.new_color.setFixedWidth(90)
        self.new_color.setMaxLength(7)
        crow.addWidget(self.new_color)
        create_btn = QPushButton("＋ Create pack")
        create_btn.setObjectName("PrimaryButton")
        create_btn.clicked.connect(self._create_pack)
        crow.addWidget(create_btn)
        ccl.addLayout(crow)
        self.create_status = QLabel("")
        self.create_status.setObjectName("Hint")
        ccl.addWidget(self.create_status)
        right.addWidget(create_card)
        right.addStretch(1)
        body.addLayout(right, 1)
        root.addLayout(body, 1)

        self.refresh()

    # ------------------------------------------------------------------- data
    def refresh(self, select_id: str | None = None) -> None:
        keep = select_id or self._current_id or (self.ctx.active_pack.id if self.ctx.active_pack else None)
        self.list.blockSignals(True)
        self.list.clear()
        active_id = self.ctx.active_pack.id if self.ctx.active_pack else ""
        for pack in self.ctx.store.list_packs():
            item = QListWidgetItem()
            tag = "  ● ACTIVE" if pack.id == active_id else ""
            item.setText(f"{pack.name}{tag}\n   {len(pack.sounds)} sounds · {pack.id}")
            item.setData(Qt.UserRole, pack.id)
            self.list.addItem(item)
        self.list.blockSignals(False)
        target = None
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == keep:
                target = self.list.item(i)
                break
        if target is None and self.list.count():
            target = self.list.item(0)
        if target is not None:
            self.list.setCurrentItem(target)
            self._load(target.data(Qt.UserRole))
        else:
            self._current_id = None
            self._set_editor_enabled(False)

    def _set_editor_enabled(self, enabled: bool) -> None:
        for w in (self.name_edit, self.desc_edit, self.color_edit, self.save_btn, self.export_btn, self.delete_btn, self.set_active_btn):
            w.setEnabled(enabled)

    def _on_selected(self, current: QListWidgetItem | None, previous=None) -> None:
        if current is None:
            return
        self._load(current.data(Qt.UserRole))

    def _load(self, pack_id: str) -> None:
        try:
            pack = self.ctx.store.load(pack_id)
        except PackError as exc:
            self.error_label.setText(str(exc))
            return
        self._current_id = pack.id
        self._set_editor_enabled(True)
        self.name_edit.setText(pack.name)
        self.desc_edit.setPlainText(pack.description)
        self.color_edit.setText(pack.color)
        self._update_swatch(pack.color)
        is_active = self.ctx.active_pack is not None and self.ctx.active_pack.id == pack.id
        self.stats_label.setText(
            f"ID: {pack.id}\n{len(pack.sounds)} sounds · {sum(1 for s in pack.sounds if s.enabled)} enabled\n"
            f"Created: {pack.created_at or '—'}\nUpdated: {pack.updated_at or '—'}"
        )
        self.card_title.setText(f"Pack details — {pack.name}")
        self.set_active_btn.setEnabled(not is_active)
        self.set_active_btn.setText("✓ Active pack" if is_active else "Set as active pack")
        can_delete = len(self.ctx.store.list_pack_ids()) > 1
        self.delete_btn.setEnabled(can_delete)
        self.delete_btn.setToolTip("" if can_delete else "The last remaining pack cannot be deleted.")
        self.error_label.setText("")

    def _update_swatch(self, color: str) -> None:
        c = QColor(color)
        if c.isValid():
            self.color_swatch.setStyleSheet(f"background: {c.name()}; border-radius: 6px; border: 1px solid #ffffff44;")
        else:
            self.color_swatch.setStyleSheet("background: transparent; border: 1px dashed #fbbf24; border-radius: 6px;")

    def _pick_color(self) -> None:
        c = QColorDialog.getColor(QColor(self.color_edit.text() or "#22d3ee"), self, "Pack accent colour")
        if c.isValid():
            self.color_edit.setText(c.name())
            self._update_swatch(c.name())

    # ---------------------------------------------------------------- actions
    def _save_details(self) -> None:
        if not self._current_id:
            return
        try:
            pack = self.ctx.store.load(self._current_id)
            self.ctx.store.update_pack(
                pack,
                name=self.name_edit.text(),
                description=self.desc_edit.toPlainText(),
                color=self.color_edit.text().strip(),
            )
        except PackError as exc:
            self.error_label.setText(f"⚠ {exc}")
            return
        if self.ctx.active_pack is not None and self.ctx.active_pack.id == pack.id:
            self.ctx.load_active_pack(pack.id)
        self.refresh(pack.id)
        self.status_message.emit(f"Pack '{pack.name}' updated.")
        self.packs_changed.emit()

    def _create_pack(self) -> None:
        name = self.new_name.text().strip()
        if not name:
            self.create_status.setText("⚠ Enter a name for the new pack.")
            return
        color = self.new_color.text().strip() or "#8b5cf6"
        if not (len(color) == 7 and color.startswith("#")):
            color = "#8b5cf6"
        try:
            pack = self.ctx.store.create_pack(name, self.new_desc.text().strip(), color)
        except PackError as exc:
            self.create_status.setText(f"⚠ {exc}")
            return
        self.new_name.clear()
        self.new_desc.clear()
        self.create_status.setText(f"✓ Created '{pack.name}'. Select it and press “Set as active pack” to use it.")
        self.refresh(pack.id)
        self.packs_changed.emit()

    def _set_active(self) -> None:
        if not self._current_id:
            return
        if self.ctx.switch_pack(self._current_id):
            self.refresh(self._current_id)
            self.status_message.emit(f"Active pack: {self.ctx.active_pack.name if self.ctx.active_pack else ''}")
            self.packs_changed.emit()

    def _export_pack(self) -> None:
        if not self._current_id:
            return
        pack = self.ctx.store.load(self._current_id)
        default = str(Path.home() / f"havoc-{pack.id}.zip")
        dest, _ = QFileDialog.getSaveFileName(self, "Export pack", default, "Havoc pack (*.zip)")
        if not dest:
            return
        path = self.ctx.export_pack(pack.id, Path(dest))
        if path is not None:
            self.status_message.emit(f"Exported pack to {path}")

    def _import_pack(self) -> None:
        src, _ = QFileDialog.getOpenFileName(
            self, "Import Havoc pack", str(Path.home()), "Havoc packs (*.zip *.json);;All files (*)"
        )
        if not src:
            return
        pack = self.ctx.import_pack(Path(src))
        if pack is not None:
            self.refresh(pack.id)
            self.status_message.emit(f"Imported '{pack.name}'.")
            self.packs_changed.emit()

    def _delete_pack(self) -> None:
        if not self._current_id:
            return
        try:
            pack = self.ctx.store.load(self._current_id)
        except PackError:
            return
        answer = QMessageBox.question(
            self,
            "Delete pack",
            f"Delete the pack '{pack.name}' with {len(pack.sounds)} sounds?\nThis removes its folder and audio files. This cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        was_active = self.ctx.active_pack is not None and self.ctx.active_pack.id == pack.id
        try:
            self.ctx.store.delete_pack(pack.id)
        except PackError as exc:
            self.error_label.setText(f"⚠ {exc}")
            return
        if was_active:
            self.ctx.load_active_pack()
            self.ctx.apply_hotkeys()
        self._current_id = None
        self.refresh()
        self.status_message.emit(f"Deleted pack '{pack.name}'.")
        self.packs_changed.emit()
