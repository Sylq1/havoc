"""Update dialog: shows the new version and changelog and installs after a click."""

from __future__ import annotations

import queue
import threading
from pathlib import Path

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr
from ..i18n_qt import retranslate_root, trw
from ..update_history import update_history_text
from ..updater import UpdateError, UpdateInfo


class UpdateDialog(QDialog):
    """Shows version + changelog; downloads, verifies and launches the helper."""

    installed = Signal(str)

    def __init__(self, ctx, info: UpdateInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self.info = info
        self._queue: queue.Queue = queue.Queue()
        self._busy = False
        self._installed_path = ""
        trw(self, "Havoc update available", prop="windowTitle")
        self.resize(620, 640)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(10)
        self.heading = QLabel()
        self.heading.setObjectName("SectionTitle")
        self.heading.setWordWrap(True)
        trw(
            self.heading,
            "Version {version} is available (you have {current}).",
            version=info.version,
            current=info.current_version,
        )
        root.addWidget(self.heading)

        details: list[str] = []
        if info.size_bytes:
            details.append(f"{info.size_bytes / 1048576:.1f} MB")
        if info.published_at:
            details.append(info.published_at[:10])
        if details:
            meta = QLabel(" · ".join(details))
            meta.setObjectName("Hint")
            root.addWidget(meta)

        whats_new = QLabel()
        trw(whats_new, "What's new")
        whats_new.setObjectName("Hint")
        root.addWidget(whats_new)
        self.changelog = QPlainTextEdit()
        self.changelog.setReadOnly(True)
        self.changelog.setPlainText(info.changelog or "—")
        root.addWidget(self.changelog, 1)

        history_title = QLabel()
        trw(history_title, "Recent updates")
        history_title.setObjectName("Hint")
        root.addWidget(history_title)
        self.history_view = QPlainTextEdit()
        self.history_view.setReadOnly(True)
        self.history_view.setPlainText(update_history_text())
        self.history_view.setMaximumHeight(150)
        root.addWidget(self.history_view)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setVisible(False)
        root.addWidget(self.progress)
        self.status_label = QLabel("")
        self.status_label.setObjectName("Hint")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        self.later_btn = QPushButton()
        trw(self.later_btn, "Later")
        self.later_btn.setObjectName("GhostButton")
        self.later_btn.clicked.connect(self.reject)
        buttons.addWidget(self.later_btn)
        self.install_btn = QPushButton()
        trw(self.install_btn, "Download & install")
        self.install_btn.setObjectName("PrimaryButton")
        self.install_btn.setDefault(True)
        self.install_btn.clicked.connect(self.start_install)
        buttons.addWidget(self.install_btn)
        root.addLayout(buttons)

        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._poll)

    # --------------------------------------------------------------- install
    def start_install(self) -> bool:
        if self._busy:
            return False
        self._busy = True
        self.install_btn.setEnabled(False)
        self.later_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.status_label.setText(tr("Downloading… {pct}%", pct=0))
        manager = self.ctx.update_manager
        info = self.info

        def work() -> None:
            try:
                path = manager.download(
                    info, progress_cb=lambda done, total: self._queue.put(("progress", done, total))
                )
                if getattr(manager, "mode", "installer") == "portable":
                    path = manager.prepare_replacement(path, info)
                self._queue.put(("done", str(path), ""))
            except UpdateError as exc:
                self._queue.put(("error", "", exc.message or str(exc)))
            except Exception as exc:  # pragma: no cover - defensive
                self._queue.put(("error", "", str(exc)))

        threading.Thread(target=work, name="HavocUpdateDownload", daemon=True).start()
        self._timer.start()
        return True

    def _poll(self) -> None:
        try:
            while True:
                kind, a, b = self._queue.get_nowait()
                if kind == "progress":
                    done, total = int(a), int(b)
                    if total > 0:
                        pct = max(0, min(100, int(done * 100 / total)))
                    else:
                        size = max(1, int(self.info.size_bytes or 0))
                        pct = max(0, min(99, int(done * 100 / size)))
                    self.progress.setValue(pct)
                    self.status_label.setText(tr("Downloading… {pct}%", pct=pct))
                elif kind == "done":
                    self._timer.stop()
                    self.progress.setValue(100)
                    self.status_label.setText(
                        tr("✓ Download verified. Installing the update and restarting Havoc…")
                    )
                    path = str(a)
                    self._installed_path = path
                    try:
                        self.ctx.update_manager.install_with_rollback(Path(path), self.info)
                    except UpdateError as exc:
                        self._busy = False
                        self.install_btn.setEnabled(True)
                        self.later_btn.setEnabled(True)
                        self.status_label.setText(
                            tr("⚠ {message}", message=tr(exc.message or str(exc)))
                        )
                        return
                    self.installed.emit(path)
                elif kind == "error":
                    self._timer.stop()
                    self._busy = False
                    self.progress.setVisible(False)
                    self.install_btn.setEnabled(True)
                    self.later_btn.setEnabled(True)
                    self.status_label.setText(tr("⚠ {message}", message=tr(str(b))))
        except queue.Empty:
            pass

    def closeEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().closeEvent(event)

    def retranslate(self) -> None:
        retranslate_root(self)


__all__ = ["UpdateDialog"]
