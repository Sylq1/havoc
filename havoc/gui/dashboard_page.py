"""Live dashboard: dB meters, Vosk transcript and the recent-trigger log."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..history import SOURCE_ICONS
from ..i18n import tr
from . import theme
from .widgets import MeterBar, WrapLabel, fmt_db


def _short_meter_title(text: str) -> str:
    """Drop a trailing parenthetical so long translated meter titles fit."""
    cleaned = re.sub(r"\s*[\(（].*?[\)）]\s*$", "", text).strip()
    return cleaned or text


class DashboardPage(QWidget):
    def __init__(self, ctx, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._tr_sig = None
        self._hist_sig = None
        self._selected_entry: int | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 14)
        root.setSpacing(12)
        title = QLabel(tr("LIVE DASHBOARD"))
        title.setObjectName("PageTitle")
        root.addWidget(title)

        # ---- meters card ---------------------------------------------------
        meters_card = QFrame()
        meters_card.setObjectName("Card")
        mc = QVBoxLayout(meters_card)
        mc.setContentsMargins(16, 12, 16, 10)
        mc.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(18)
        self.mic_meter = MeterBar(tr("Mic input"))
        self.voice_meter = MeterBar(_short_meter_title(tr("Voice level (volume matching)")))
        self.out_meter = MeterBar(tr("Output to CABLE Input"))
        row.addWidget(self.mic_meter, 1)
        row.addWidget(self.voice_meter, 1)
        row.addWidget(self.out_meter, 1)
        mc.addLayout(row)
        self.status_line = WrapLabel(tr("Audio: stopped"))
        self.status_line.setObjectName("Hint")
        mc.addWidget(self.status_line)
        root.addWidget(meters_card)

        # ---- transcript + history -------------------------------------------
        body = QHBoxLayout()
        body.setSpacing(14)

        tr_card = QFrame()
        tr_card.setObjectName("Card")
        tl = QVBoxLayout(tr_card)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(7)
        tr_title = WrapLabel(tr("SPEECH RECOGNITION  ·  VOSK OFFLINE"))
        tr_title.setObjectName("SectionTitle")
        tl.addWidget(tr_title)
        self.vosk_label = QLabel(tr("Speech: off"))
        self.vosk_label.setObjectName("Hint")
        tl.addWidget(self.vosk_label)
        self.transcript = QPlainTextEdit()
        self.transcript.setObjectName("Transcript")
        self.transcript.setReadOnly(True)
        self.transcript.setMaximumBlockCount(400)
        self.transcript.setPlaceholderText(tr("Spoken trigger words appear here as Vosk hears them…"))
        tl.addWidget(self.transcript, 1)
        body.addWidget(tr_card, 2)

        hist_card = QFrame()
        hist_card.setObjectName("Card")
        hl = QVBoxLayout(hist_card)
        hl.setContentsMargins(14, 12, 14, 12)
        hl.setSpacing(7)
        htitle = QLabel(tr("RECENT TRIGGERS"))
        htitle.setObjectName("SectionTitle")
        hl.addWidget(htitle)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        action_row.addStretch(1)
        self.replay_btn = QPushButton(tr("▶ Replay"))
        self.replay_btn.setObjectName("GhostButton")
        self.replay_btn.setToolTip(tr("Play the selected sound again (ignores cooldowns)"))
        self.replay_btn.clicked.connect(self._replay_selected)
        action_row.addWidget(self.replay_btn)
        self.undo_btn = QPushButton(tr("↶ Undo"))
        self.undo_btn.setObjectName("GhostButton")
        self.undo_btn.setToolTip(tr("Stop the selected trigger's sound and mark it as undone"))
        self.undo_btn.clicked.connect(self._undo_selected)
        action_row.addWidget(self.undo_btn)
        self.clear_btn = QPushButton(tr("Clear"))
        self.clear_btn.setObjectName("GhostButton")
        self.clear_btn.clicked.connect(self._clear_history)
        action_row.addWidget(self.clear_btn)
        hl.addLayout(action_row)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            [tr("Time"), tr("Sound"), tr("Source"), tr("Matched"), tr("Gain")]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        hh = self.table.horizontalHeader()
        hh.setMinimumSectionSize(52)
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.cellDoubleClicked.connect(lambda *_: self._replay_selected())
        hl.addWidget(self.table, 1)
        self.empty_hist = WrapLabel(tr("No triggers yet. Press a hotkey, click a sound or say a trigger word."))
        self.empty_hist.setObjectName("Hint")
        hl.addWidget(self.empty_hist)
        body.addWidget(hist_card, 4)
        root.addLayout(body, 1)

        self._update_buttons()

    # ------------------------------------------------------------ live update
    def update_live(self, metrics) -> None:
        self.mic_meter.set_levels(metrics.input_rms_db, metrics.input_peak_db)
        self.voice_meter.set_levels(metrics.voice_rms_db, metrics.voice_peak_db)
        self.out_meter.set_levels(metrics.output_rms_db, metrics.output_peak_db)
        audio_txt = tr("● LIVE") if metrics.running else tr("○ stopped")
        panic_txt = "   ·   " + tr("⛔ PANIC MUTE ON") if metrics.panic else ""
        monitor_txt = tr("on") if metrics.monitor_active else tr("off")
        self.status_line.setText(
            tr(
                "Audio: {audio}{panic}   ·   Latency ≈ {latency:.0f} ms   ·   Active sounds: {active}   ·   "
                "Buffer warnings: {xruns}   ·   Out: {out}   ·   Monitor: {monitor}",
                audio=audio_txt,
                panic=panic_txt,
                latency=metrics.latency_ms,
                active=metrics.active_sounds,
                xruns=metrics.xruns,
                out=metrics.primary_name or "—",
                monitor=monitor_txt,
            )
        )
        # Vosk state label
        state = self.ctx.vosk_state
        state_txt = {
            "listening": tr("● Listening for English trigger words"),
            "loading": tr("… Loading speech model"),
            "error": tr("⚠ {message}", message=self.ctx.vosk_error or tr("Speech model error")),
            "off": tr("○ Speech recognition is off"),
            "stopped": tr("○ Speech recognition stopped"),
        }.get(state, state)
        self.vosk_label.setText(state_txt)
        self._update_transcript()
        self._update_history()

    def _update_transcript(self) -> None:
        partial, lines = self.ctx.transcript.snapshot()
        sig = (partial, tuple(lines))
        if sig == self._tr_sig:
            return
        self._tr_sig = sig
        chunks = list(reversed(lines))
        text = "\n".join(chunks)
        if partial:
            text = (text + "\n" if text else "") + "▸ " + partial
        self.transcript.setPlainText(text)
        bar = self.transcript.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _update_history(self) -> None:
        entries = self.ctx.history.snapshot()
        sig = tuple((e.entry_id, e.undone) for e in entries)
        if sig == self._hist_sig:
            return
        self._hist_sig = sig
        if self._selected_entry is not None and not any(e.entry_id == self._selected_entry for e in entries):
            self._selected_entry = None
        self.table.blockSignals(True)
        self.table.setRowCount(len(entries))
        grey = QColor(theme.MUTED)
        for row, entry in enumerate(entries):
            icon = SOURCE_ICONS.get(entry.source, "•")
            values = [
                entry.time_text,
                ("✓ " if entry.undone else "") + entry.title,
                f"{icon} {entry.source_label}",
                entry.matched_text or "—",
                fmt_db(entry.gain_db),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 0:
                    item.setData(Qt.UserRole, entry.entry_id)
                if entry.undone:
                    item.setForeground(grey)
                    if col == 1:
                        font = QFont(item.font())
                        font.setStrikeOut(True)
                        item.setFont(font)
                    item.setToolTip(tr("Undone — this trigger was cancelled."))
                self.table.setItem(row, col, item)
            if entry.entry_id == self._selected_entry:
                self.table.selectRow(row)
        self.table.blockSignals(False)
        self.empty_hist.setVisible(len(entries) == 0)
        self.table.setVisible(len(entries) > 0)
        if self._selected_entry is None and entries:
            self.table.selectRow(0)
        self._on_selection()

    def retranslate(self) -> None:
        self.mic_meter.title = tr("Mic input")
        self.voice_meter.title = _short_meter_title(tr("Voice level (volume matching)"))
        self.out_meter.title = tr("Output to CABLE Input")
        self.table.setHorizontalHeaderLabels(
            [tr("Time"), tr("Sound"), tr("Source"), tr("Matched"), tr("Gain")]
        )
        self.transcript.setPlaceholderText(tr("Spoken trigger words appear here as Vosk hears them…"))
        self.empty_hist.setText(tr("No triggers yet. Press a hotkey, click a sound or say a trigger word."))
        self._hist_sig = None
        self.update_live(self.ctx.engine.metrics())
        self.mic_meter.update()
        self.voice_meter.update()
        self.out_meter.update()

    # --------------------------------------------------------------- actions
    def _selected_id(self) -> int | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        return item.data(Qt.UserRole) if item is not None else None

    def _on_selection(self) -> None:
        self._selected_entry = self._selected_id()
        self._update_buttons()

    def _update_buttons(self) -> None:
        has_sel = self._selected_id() is not None
        self.replay_btn.setEnabled(has_sel)
        self.undo_btn.setEnabled(has_sel)

    def _replay_selected(self) -> None:
        eid = self._selected_id()
        if eid is not None:
            self.ctx.replay(eid)

    def _undo_selected(self) -> None:
        eid = self._selected_id()
        if eid is not None:
            self.ctx.undo(eid)

    def _clear_history(self) -> None:
        self.ctx.history.clear()
        self._selected_entry = None
        self._hist_sig = None
        self._update_history()
