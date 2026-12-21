"""System tray icon with Show / Panic Mute / Quit."""

from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .icon import make_app_icon


class HavocTray(QSystemTrayIcon):
    def __init__(self, window, ctx) -> None:
        super().__init__(make_app_icon(), window)
        self.window_ref = window
        self.ctx = ctx
        self.setToolTip("Havoc — live meme soundboard")
        menu = QMenu()
        self.show_action = QAction("Open Havoc", menu)
        self.show_action.triggered.connect(self._restore)
        menu.addAction(self.show_action)
        menu.addSeparator()
        self.panic_action = QAction("Panic mute (silence output)", menu)
        self.panic_action.setCheckable(True)
        self.panic_action.triggered.connect(self._toggle_panic)
        menu.addAction(self.panic_action)
        menu.addSeparator()
        quit_action = QAction("Quit Havoc", menu)
        quit_action.triggered.connect(self._quit)
        menu.addAction(quit_action)
        self.setContextMenu(menu)
        self._menu = menu  # keep a Python reference alive
        self.activated.connect(self._on_activated)

    def _restore(self) -> None:
        self.window_ref.show_window()

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._restore()

    def _toggle_panic(self, checked: bool) -> None:
        self.ctx.set_panic(bool(checked))

    def _quit(self) -> None:
        self.window_ref.force_quit()

    def sync_panic(self, active: bool) -> None:
        if self.panic_action.isChecked() != bool(active):
            self.panic_action.blockSignals(True)
            self.panic_action.setChecked(bool(active))
            self.panic_action.blockSignals(False)

    def notify(self, title: str, text: str, msecs: int = 5000) -> None:
        if not self.ctx.settings.show_notifications:
            return
        try:
            self.showMessage(title, text, make_app_icon(), msecs)
        except Exception:
            pass
