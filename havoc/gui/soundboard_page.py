"""Soundboard page: pack selector + responsive grid of sound buttons."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr
from .widgets import SoundboardGrid


class SoundboardPage(QWidget):
    edit_requested = Signal(str)
    board_changed = Signal()

    def __init__(self, ctx, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._loading_combo = False
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 14)
        root.setSpacing(12)

        # ---- header row -------------------------------------------------
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel(tr("SOUNDBOARD"))
        title.setObjectName("PageTitle")
        subtitle = QLabel(tr("Click a sound or press its hotkey. Switch packs with the selector."))
        subtitle.setObjectName("Hint")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)

        self.pack_combo = QComboBox()
        self.pack_combo.setMinimumWidth(230)
        self.pack_combo.setToolTip(tr("Active sound pack (one pack is active at a time)"))
        self.pack_combo.currentIndexChanged.connect(self._on_pack_selected)
        header.addWidget(self.pack_combo)
        root.addLayout(header)

        # ---- pack header card ---------------------------------------------
        self.pack_card = QFrame()
        self.pack_card.setObjectName("PackHeader")
        pc = QHBoxLayout(self.pack_card)
        pc.setContentsMargins(16, 12, 16, 12)
        pc.setSpacing(14)
        self.pack_color_bar = QFrame()
        self.pack_color_bar.setFixedWidth(6)
        self.pack_color_bar.setMinimumHeight(42)
        pc.addWidget(self.pack_color_bar)
        info = QVBoxLayout()
        info.setSpacing(2)
        self.pack_name = QLabel("—")
        self.pack_name.setObjectName("SectionTitle")
        self.pack_desc = QLabel("")
        self.pack_desc.setObjectName("Hint")
        self.pack_desc.setWordWrap(True)
        info.addWidget(self.pack_name)
        info.addWidget(self.pack_desc)
        pc.addLayout(info, 1)
        self.pack_badges = QLabel("")
        self.pack_badges.setObjectName("Badge")
        self.pack_badges.setProperty("state", "ok")
        pc.addWidget(self.pack_badges, 0, Qt.AlignTop)
        root.addWidget(self.pack_card)

        # ---- board ----------------------------------------------------------
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.board_container = QWidget()
        bl = QVBoxLayout(self.board_container)
        bl.setContentsMargins(0, 0, 6, 6)
        bl.setSpacing(10)
        self.grid = SoundboardGrid()
        self.grid.play_requested.connect(self._on_play)
        self.grid.edit_requested.connect(self.edit_requested)
        bl.addWidget(self.grid)
        self.empty_label = QLabel(tr("This pack has no sounds."))
        self.empty_label.setObjectName("Hint")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setMinimumHeight(140)
        bl.addWidget(self.empty_label)
        bl.addStretch(1)
        self.scroll.setWidget(self.board_container)
        root.addWidget(self.scroll, 1)

        self.refresh_packs()
        self.refresh_board()

    # ------------------------------------------------------------------ data
    def refresh_packs(self) -> None:
        self._loading_combo = True
        try:
            self.pack_combo.clear()
            packs = self.ctx.store.list_packs()
            active_id = self.ctx.active_pack.id if self.ctx.active_pack else ""
            current = 0
            for i, pack in enumerate(packs):
                self.pack_combo.addItem(f"{pack.name}  ·  {len(pack.sounds)}", pack.id)
                if pack.id == active_id:
                    current = i
            if packs:
                self.pack_combo.setCurrentIndex(current)
        finally:
            self._loading_combo = False

    def refresh_board(self) -> None:
        pack = self.ctx.active_pack
        self.refresh_packs()
        if pack is None:
            self.pack_name.setText(tr("No pack loaded"))
            self.pack_desc.setText("")
            self.grid.set_sounds([])
            self.empty_label.setVisible(True)
            return
        self.pack_name.setText(pack.name)
        self.pack_desc.setText(pack.description or tr("No description"))
        self.pack_color_bar.setStyleSheet(f"background: {pack.color}; border-radius: 3px;")
        enabled = sum(1 for s in pack.sounds if s.enabled)
        self.pack_badges.setText(
            f"{tr('● ACTIVE')}   ·   "
            + tr("{total} sounds ({enabled} on)", total=len(pack.sounds), enabled=enabled)
        )
        taken = set(self.ctx.hotkey_memory.taken())
        self.grid.set_sounds(pack.sounds, missing_ids=set(self.ctx.missing_audio), taken_hotkeys=taken)
        self.empty_label.setVisible(len(pack.sounds) == 0)
        self.grid.setVisible(len(pack.sounds) > 0)

    def set_playing_ids(self, ids: set[str]) -> None:
        self.grid.set_playing_ids(ids)

    def retranslate(self) -> None:
        self.refresh_packs()
        self.refresh_board()

    # --------------------------------------------------------------- actions
    def _on_pack_selected(self, index: int) -> None:
        if self._loading_combo or index < 0:
            return
        pack_id = self.pack_combo.itemData(index)
        if pack_id and (self.ctx.active_pack is None or pack_id != self.ctx.active_pack.id):
            if self.ctx.switch_pack(pack_id):
                self.refresh_board()
                self.board_changed.emit()

    def _on_play(self, sound_id: str) -> None:
        self.ctx.trigger_sound(sound_id, "click")
