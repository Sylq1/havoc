"""Packs page: read-only overview of the built-in packs with one active pack."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr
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
        title = QLabel(tr("SOUND PACKS"))
        title.setObjectName("PageTitle")
        root.addWidget(title)
        hint = QLabel(
            tr(
                "One pack is active at a time. The free edition includes four built-in packs. "
                "Creating and sharing your own packs is planned for Havoc Pro."
            )
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        body = QHBoxLayout()
        body.setSpacing(14)

        # ----------------------------------------------------- left: list
        left = QVBoxLayout()
        left.setSpacing(8)
        self.list = QListWidget()
        self.list.setMinimumWidth(300)
        self.list.currentItemChanged.connect(self._on_selected)
        left.addWidget(self.list, 1)
        self.set_active_btn = QPushButton(tr("Set as active pack"))
        self.set_active_btn.setObjectName("PrimaryButton")
        self.set_active_btn.clicked.connect(self._set_active)
        left.addWidget(self.set_active_btn)
        body.addLayout(left, 0)

        # ----------------------------------------------------- right: details
        right = QVBoxLayout()
        right.setSpacing(12)
        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(9)
        self.card_title = QLabel(tr("Pack details"))
        self.card_title.setObjectName("SectionTitle")
        cl.addWidget(self.card_title)
        self.name_label = QLabel("—")
        self.name_label.setObjectName("Value")
        self.name_label.setWordWrap(True)
        cl.addWidget(self.name_label)
        self.desc_label = QLabel("")
        self.desc_label.setObjectName("Hint")
        self.desc_label.setWordWrap(True)
        cl.addWidget(self.desc_label)
        self.stats_label = QLabel("")
        self.stats_label.setObjectName("Hint")
        self.stats_label.setWordWrap(True)
        self.stats_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        cl.addWidget(self.stats_label)
        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #fbbf24;")
        self.error_label.setWordWrap(True)
        cl.addWidget(self.error_label)
        cl.addStretch(1)
        right.addWidget(card)
        info = QLabel(
            tr("Havoc Pro (coming soon) adds custom packs, your own sounds and pack import/export.")
        )
        info.setObjectName("Hint")
        info.setWordWrap(True)
        right.addWidget(info)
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
            tag = "  " + tr("● ACTIVE") if pack.id == active_id else ""
            item.setText(
                f"{pack.name}{tag}\n   "
                + tr("{sounds} sounds · {id}", sounds=len(pack.sounds), id=pack.id)
            )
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
            self._clear_details()

    def _clear_details(self) -> None:
        self.card_title.setText(tr("Pack details"))
        self.name_label.setText("—")
        self.desc_label.setText("")
        self.stats_label.setText("")
        self.error_label.setText("")
        self.set_active_btn.setEnabled(False)
        self.set_active_btn.setText(tr("Set as active pack"))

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
        self.error_label.setText("")
        self.name_label.setText(pack.name)
        self.desc_label.setText(pack.description or tr("No description"))
        is_active = self.ctx.active_pack is not None and self.ctx.active_pack.id == pack.id
        self.stats_label.setText(
            tr(
                "ID: {id}\n{sounds} sounds · {enabled} enabled\nBuilt-in pack · updated {updated}",
                id=pack.id,
                sounds=len(pack.sounds),
                enabled=sum(1 for s in pack.sounds if s.enabled),
                updated=pack.updated_at or "—",
            )
        )
        self.card_title.setText(tr("Pack details — {name}", name=pack.name))
        self.set_active_btn.setEnabled(not is_active)
        self.set_active_btn.setText(tr("✓ Active pack") if is_active else tr("Set as active pack"))

    # ---------------------------------------------------------------- actions
    def _set_active(self) -> None:
        if not self._current_id:
            return
        if self.ctx.switch_pack(self._current_id):
            self.refresh(self._current_id)
            self.status_message.emit(
                tr("Active pack: {name}", name=self.ctx.active_pack.name if self.ctx.active_pack else "")
            )
            self.packs_changed.emit()

    def retranslate(self) -> None:
        self.refresh(self._current_id)
