"""Soundboard page: pack selector, big microphone hero and rounded sound tiles."""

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
from ..i18n_qt import trw
from . import theme
from .mic_hero import MicHero
from .widgets import SoundboardGrid, WrapLabel


class SoundboardPage(QWidget):
    edit_requested = Signal(str)
    board_changed = Signal()
    mic_toggle_requested = Signal()

    def __init__(self, ctx, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._loading_combo = False
        root = QVBoxLayout(self)
        root.setContentsMargins(theme.SPACE_5, theme.SPACE_4, theme.SPACE_5, theme.SPACE_3)
        root.setSpacing(theme.SPACE_4)

        # ---- header: title + compact pack selector --------------------------
        header = QHBoxLayout()
        header.setSpacing(theme.SPACE_3)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        self.title_label = QLabel()
        trw(self.title_label, "SOUNDBOARD")
        self.title_label.setObjectName("PageTitle")
        self.subtitle_label = QLabel()
        trw(self.subtitle_label, "Click a sound or press its hotkey. Switch packs with the selector.")
        self.subtitle_label.setObjectName("Hint")
        self.subtitle_label.setWordWrap(True)
        # Keep the main screen light on text, like Voicemod's tile board.
        self.subtitle_label.setVisible(False)
        titles.addWidget(self.title_label)
        titles.addWidget(self.subtitle_label)
        header.addLayout(titles, 1)

        self.pack_combo = QComboBox()
        self.pack_combo.setMinimumWidth(190)
        self.pack_combo.setMaximumWidth(280)
        self.pack_combo.setToolTip(tr("Active sound pack (one pack is active at a time)"))
        self.pack_combo.currentIndexChanged.connect(self._on_pack_selected)
        header.addWidget(self.pack_combo, 0, Qt.AlignBottom)
        root.addLayout(header)

        # ---- golden-ratio body: mic stage (382) | sound tiles (618) ---------
        body = QHBoxLayout()
        body.setSpacing(theme.SPACE_5)

        left = QVBoxLayout()
        left.setSpacing(theme.SPACE_3)
        self.mic_hero = MicHero()
        self.mic_hero.button.clicked.connect(self.mic_toggle_requested.emit)
        left.addWidget(self.mic_hero, 1)
        body.addLayout(left, 382)

        right = QVBoxLayout()
        right.setSpacing(theme.SPACE_3)

        # ---- pack header card ----------------------------------------------
        self.pack_card = QFrame()
        self.pack_card.setObjectName("PackHeader")
        pc = QHBoxLayout(self.pack_card)
        pc.setContentsMargins(theme.SPACE_4, theme.SPACE_3, theme.SPACE_4, theme.SPACE_3)
        pc.setSpacing(theme.SPACE_3)
        self.pack_color_bar = QFrame()
        self.pack_color_bar.setFixedWidth(8)
        self.pack_color_bar.setMinimumHeight(38)
        pc.addWidget(self.pack_color_bar)
        info = QVBoxLayout()
        info.setSpacing(1)
        self.pack_name = QLabel("—")
        self.pack_name.setObjectName("SectionTitle")
        self.pack_desc = WrapLabel("")
        self.pack_desc.setObjectName("Hint")
        info.addWidget(self.pack_name)
        info.addWidget(self.pack_desc)
        pc.addLayout(info, 1)
        self.pack_badges = QLabel("")
        self.pack_badges.setObjectName("Badge")
        self.pack_badges.setProperty("state", "ok")
        pc.addWidget(self.pack_badges, 0, Qt.AlignTop)
        right.addWidget(self.pack_card)

        # ---- board ----------------------------------------------------------
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.board_container = QWidget()
        bl = QVBoxLayout(self.board_container)
        bl.setContentsMargins(0, 0, theme.SPACE_2, theme.SPACE_2)
        bl.setSpacing(theme.SPACE_3)
        self.grid = SoundboardGrid()
        self.grid.play_requested.connect(self._on_play)
        self.grid.edit_requested.connect(self.edit_requested)
        bl.addWidget(self.grid)
        self.empty_label = WrapLabel(tr("This pack has no sounds."))
        self.empty_label.setObjectName("Hint")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setMinimumHeight(140)
        bl.addWidget(self.empty_label)
        bl.addStretch(1)
        self.scroll.setWidget(self.board_container)
        right.addWidget(self.scroll, 1)
        body.addLayout(right, 618)
        root.addLayout(body, 1)

        self.refresh_packs()
        self.refresh_board()
        self.set_audio_state(ctx.engine.metrics())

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
        self.pack_color_bar.setStyleSheet(f"background: {pack.color}; border-radius: 6px;")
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

    def set_audio_state(self, metrics) -> None:
        """Update the big mic button, waveform ring and hero labels."""
        self.mic_hero.set_audio_state(metrics)

    def set_reduce_motion(self, reduced: bool) -> None:
        self.mic_hero.set_reduce_motion(reduced)

    def retranslate(self) -> None:
        trw(self.title_label, "SOUNDBOARD")
        trw(self.subtitle_label, "Click a sound or press its hotkey. Switch packs with the selector.")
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
