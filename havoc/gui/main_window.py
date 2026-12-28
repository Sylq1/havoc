"""Main Havoc window: top bar, sidebar navigation, banners and live updates."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..audio.devices import VB_CABLE_HELP
from ..i18n import tr
from .dashboard_page import DashboardPage
from .icon import make_icon, make_logo_pixmap
from ..i18n_qt import apply_language_ui, retranslate_root, trw
from . import theme
from .packs_page import PacksPage
from .settings_page import SettingsPage
from .soundboard_page import SoundboardPage
from .sounds_page import SoundsPage
from .widgets import WrapLabel, fmt_db

PAGE_SOUNDBOARD = 0
PAGE_SOUNDS = 1
PAGE_PACKS = 2
PAGE_DASHBOARD = 3
PAGE_SETTINGS = 4

NAV_ITEMS = [
    ("soundboard", "Soundboard", PAGE_SOUNDBOARD),
    ("sounds", "Sounds", PAGE_SOUNDS),
    ("packs", "Packs", PAGE_PACKS),
    ("dashboard", "Live Dashboard", PAGE_DASHBOARD),
    ("settings", "Settings", PAGE_SETTINGS),
]


def _clean_badge(text: str) -> str:
    """Drop pictographs that the UI font cannot draw, keep every word."""
    out = []
    for ch in str(text):
        cp = ord(ch)
        if cp in (0xFE0F, 0x200D):
            continue
        if 0x1F000 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF or cp in (0x2328, 0x23F8, 0x23F9):
            continue
        out.append(ch)
    return " ".join("".join(out).split())

REJECT_TEXT = {
    "cooldown": "on cooldown",
    "global_cooldown": "global cooldown is active",
    "overlap_ignore": "ignored while another sound is playing",
    "panic": "panic mute is on",
    "missing_audio": "the audio file is missing",
    "disabled": "the sound is disabled",
    "not_found": "sound not found",
}


class MainWindow(QMainWindow):
    def __init__(self, ctx, *, tray=None, start_hidden: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self.tray = tray
        self._force_quit = False
        self._tray_hint_shown = False
        self._user_started_audio = False
        self._notice_token = 0
        self._last_reject_text = ""
        self._last_reject_time = 0.0
        self.update_dialog = None
        self._update_banner_info = None

        trw(self, "Havoc — Live Meme Soundboard", prop="windowTitle")
        self.resize(theme.WINDOW_WIDTH, theme.WINDOW_HEIGHT)
        self.setMinimumSize(theme.MIN_WINDOW_WIDTH, theme.MIN_WINDOW_HEIGHT)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ============================================================ sidebar
        self.sidebar = sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(228)
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(14, 18, 14, 14)
        sb.setSpacing(6)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(make_logo_pixmap(44))
        logo.setFixedSize(44, 44)
        brand.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        app_title = QLabel(tr("HAVOC"))
        app_title.setObjectName("AppTitle")
        tagline = WrapLabel(tr("LIVE MEME MIXER"))
        tagline.setObjectName("AppTagline")
        brand_text.addWidget(app_title)
        brand_text.addWidget(tagline)
        brand.addLayout(brand_text)
        sb.addLayout(brand)
        sb.addSpacing(theme.SPACE_5)

        self.nav_buttons: dict[int, QPushButton] = {}
        self._nav_icons: dict[int, str] = {}
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        for icon, label, index in NAV_ITEMS:
            btn = QPushButton(self._nav_label_text(label))
            btn.setObjectName("NavButton")
            btn.setIcon(make_icon(icon, theme.MUTED, 20))
            btn.setIconSize(QSize(20, 20))
            self._nav_icons[index] = icon
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=index: self.go_to(i))
            self._nav_group.addButton(btn, index)
            self.nav_buttons[index] = btn
            sb.addWidget(btn)
        sb.addStretch(1)
        self.sidebar_status = WrapLabel("")
        self.sidebar_status.setObjectName("Hint")
        sb.addWidget(self.sidebar_status)
        self.sidebar_panic = WrapLabel("")
        theme.set_tone(self.sidebar_panic, "error")
        sb.addWidget(self.sidebar_panic)
        self.version_label = QLabel(tr("v{version} · offline · local", version=__version__))
        self.version_label.setObjectName("Hint")
        sb.addWidget(self.version_label)
        outer.addWidget(sidebar)

        # ============================================================ main col
        main_col = QWidget()
        mc = QVBoxLayout(main_col)
        mc.setContentsMargins(0, 0, 0, 0)
        mc.setSpacing(0)
        outer.addWidget(main_col, 1)

        topbar = QWidget()
        topbar.setObjectName("TopBar")
        tb = QHBoxLayout(topbar)
        tb.setContentsMargins(theme.SPACE_5, theme.SPACE_2, theme.SPACE_5, theme.SPACE_2)
        tb.setSpacing(theme.SPACE_2)
        badge_row = QHBoxLayout()
        badge_row.setSpacing(6)
        self.badge_audio = QLabel("")
        self.badge_monitor = QLabel("")
        self.badge_speech = QLabel("")
        self.badge_hotkeys = QLabel("")
        for badge in (self.badge_audio, self.badge_monitor, self.badge_speech, self.badge_hotkeys):
            badge.setObjectName("Badge")
            badge.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
            badge_row.addWidget(badge)
        tb.addLayout(badge_row)
        tb.addStretch(1)
        self.audio_toggle_btn = QPushButton(tr("▶ Start audio"))
        self.audio_toggle_btn.setObjectName("GhostButton")
        self.audio_toggle_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.audio_toggle_btn.setToolTip(tr("Start or stop the microphone / virtual cable / monitor audio engine"))
        self.audio_toggle_btn.clicked.connect(self._toggle_audio)
        tb.addWidget(self.audio_toggle_btn)
        self.panic_btn = QPushButton(tr("⛔ PANIC MUTE"))
        self.panic_btn.setObjectName("PanicButton")
        self.panic_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.panic_btn.setCheckable(True)
        self.panic_btn.setCursor(Qt.PointingHandCursor)
        self.panic_btn.setToolTip(tr("Instantly silence your microphone output and stop all sounds"))
        self.panic_btn.clicked.connect(self._on_panic_clicked)
        tb.addWidget(self.panic_btn)
        mc.addWidget(topbar)

        # ---- banners -----------------------------------------------------
        self.banner_host = QWidget()
        bl = QVBoxLayout(self.banner_host)
        bl.setContentsMargins(18, 10, 18, 0)
        bl.setSpacing(6)
        self._banners_layout = bl
        self.fallback_banner, self.fallback_label, _ = self._make_banner()
        bl.addWidget(self.fallback_banner)
        if self.ctx.fallback_notice:
            self.fallback_label.setText(
                tr("⚠ Program Files is not writable — {notice}", notice=self.ctx.fallback_notice)
            )
            self._style_banner(self.fallback_label, "warn")
        else:
            self.fallback_banner.setVisible(False)

        self.audio_banner, self.audio_label, audio_actions = self._make_banner()
        retry_btn = QPushButton(tr("Retry audio"))
        retry_btn.setObjectName("GhostButton")
        retry_btn.clicked.connect(self.start_audio_auto)
        audio_actions.addWidget(retry_btn)
        settings_btn = QPushButton(tr("Audio settings"))
        settings_btn.setObjectName("GhostButton")
        settings_btn.clicked.connect(lambda: self.go_to(PAGE_SETTINGS))
        audio_actions.addWidget(settings_btn)
        self.audio_banner.setVisible(False)
        bl.addWidget(self.audio_banner)

        self.vosk_banner, self.vosk_label, vosk_actions = self._make_banner()
        vbtn = QPushButton(tr("Speech settings"))
        vbtn.setObjectName("GhostButton")
        vbtn.clicked.connect(lambda: self.go_to(PAGE_SETTINGS))
        vosk_actions.addWidget(vbtn)
        self.vosk_banner.setVisible(False)
        bl.addWidget(self.vosk_banner)

        self.update_banner, self.update_label, update_actions = self._make_banner()
        self.update_install_btn = QPushButton()
        trw(self.update_install_btn, "Download & install")
        self.update_install_btn.setObjectName("GhostButton")
        self.update_install_btn.clicked.connect(lambda: self.open_update_dialog())
        update_actions.addWidget(self.update_install_btn)
        self.update_later_btn = QPushButton()
        trw(self.update_later_btn, "Later")
        self.update_later_btn.setObjectName("GhostButton")
        self.update_later_btn.clicked.connect(lambda: self.update_banner.setVisible(False))
        update_actions.addWidget(self.update_later_btn)
        self.update_banner.setVisible(False)
        bl.addWidget(self.update_banner)

        self.notice_banner, self.notice_label, self.notice_actions = self._make_banner()
        self.notice_banner.setVisible(False)
        bl.addWidget(self.notice_banner)
        self.banner_host.setVisible(True)
        mc.addWidget(self.banner_host)

        # ---- pages --------------------------------------------------------
        self.stack = QStackedWidget()
        self.soundboard_page = SoundboardPage(ctx)
        self.sounds_page = SoundsPage(ctx)
        self.packs_page = PacksPage(ctx)
        self.dashboard_page = DashboardPage(ctx)
        self.settings_page = SettingsPage(ctx)
        for page in (
            self.soundboard_page, self.sounds_page, self.packs_page,
            self.dashboard_page, self.settings_page,
        ):
            self.stack.addWidget(page)
        mc.addWidget(self.stack, 1)

        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage(tr("Havoc ready."), 3000)

        # ---- signals ------------------------------------------------------
        self.soundboard_page.edit_requested.connect(self.open_sound_editor)
        self.soundboard_page.board_changed.connect(self.refresh_all)
        self.soundboard_page.mic_toggle_requested.connect(self._toggle_audio)
        self.sounds_page.changed.connect(self.refresh_all)
        self.sounds_page.status_message.connect(lambda m: self.statusBar().showMessage(m, 4000))
        self.packs_page.packs_changed.connect(self.refresh_all)
        self.packs_page.status_message.connect(lambda m: self.statusBar().showMessage(m, 4000))
        self.settings_page.status_message.connect(lambda m: self.statusBar().showMessage(m, 4000))
        self.settings_page.saved.connect(self._on_settings_saved)

        # In-app shortcuts (only when the window itself has focus).
        QShortcut(QKeySequence("Ctrl+1"), self, activated=lambda: self.go_to(PAGE_SOUNDBOARD))
        QShortcut(QKeySequence("Ctrl+2"), self, activated=lambda: self.go_to(PAGE_SOUNDS))
        QShortcut(QKeySequence("Ctrl+3"), self, activated=lambda: self.go_to(PAGE_PACKS))
        QShortcut(QKeySequence("Ctrl+4"), self, activated=lambda: self.go_to(PAGE_DASHBOARD))
        QShortcut(QKeySequence("Ctrl+5"), self, activated=lambda: self.go_to(PAGE_SETTINGS))

        self.go_to(PAGE_SOUNDBOARD)
        self._tick()
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        # Background update check every hour (the manager throttles to 6 h).
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(3600 * 1000)
        self._update_timer.timeout.connect(self._auto_update_tick)
        self._update_timer.start()
        if start_hidden:
            self.hide()

    @staticmethod
    def _nav_label_text(label: str) -> str:
        return tr(label).replace("&", "&&")

    # ---------------------------------------------------------------- banners
    def _make_banner(self):
        frame = QFrame()
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        label = WrapLabel("")
        label.setObjectName("Banner")
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(label, 1)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        lay.addLayout(actions)
        return frame, label, actions

    @staticmethod
    def _style_banner(label: QLabel, level: str) -> None:
        label.setProperty("level", level)
        label.style().unpolish(label)
        label.style().polish(label)

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def show_notice(self, level: str, text: str, actions: list[tuple[str, object]] | None = None, timeout_ms: int = 9000) -> None:
        self._notice_token += 1
        token = self._notice_token
        self._clear_layout(self.notice_actions)
        for label, callback in actions or []:
            btn = QPushButton(label)
            btn.setObjectName("GhostButton")
            btn.clicked.connect(callback)
            self.notice_actions.addWidget(btn)
        self.notice_label.setText(text)
        self._style_banner(self.notice_label, level)
        self.notice_banner.setVisible(True)
        if timeout_ms > 0:
            QTimer.singleShot(timeout_ms, lambda t=token: self._hide_notice(t))

    def _hide_notice(self, token: int) -> None:
        if token == self._notice_token:
            self.notice_banner.setVisible(False)

    def _show_audio_error(self, text: str) -> None:
        self.audio_label.setText("⚠ " + text)
        self._style_banner(self.audio_label, "error")
        self.audio_banner.setVisible(True)

    def _hide_audio_error(self) -> None:
        self.audio_banner.setVisible(False)

    def _show_vosk_error(self, text: str) -> None:
        self.vosk_label.setText("⚠ " + text)
        self._style_banner(self.vosk_label, "warn")
        self.vosk_banner.setVisible(True)

    def _hide_vosk_error(self) -> None:
        self.vosk_banner.setVisible(False)

    # ------------------------------------------------------------- navigation
    def go_to(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        btn = self.nav_buttons.get(index)
        if btn is not None and not btn.isChecked():
            btn.setChecked(True)
        for i, nav_btn in self.nav_buttons.items():
            checked = i == index
            icon_name = self._nav_icons.get(i)
            if icon_name:
                nav_btn.setIcon(make_icon(icon_name, theme.TEXT if checked else theme.MUTED, 20))
        if index == PAGE_SETTINGS:
            self.settings_page._update_panic_status()
            self.settings_page._update_taken_list()
            self._auto_update_tick()

    def open_sound_editor(self, sound_id: str) -> None:
        self.go_to(PAGE_SOUNDS)
        self.sounds_page.select_sound(sound_id)

    def refresh_all(self) -> None:
        self.soundboard_page.refresh_board()
        self.sounds_page.refresh_list()
        self.packs_page.refresh()

    # ---------------------------------------------------------------- updates
    def _auto_update_tick(self) -> None:
        try:
            self.ctx.startup_update_check()
        except Exception:
            pass

    def open_update_dialog(self, info=None):
        """Show version + changelog and install after the user clicks."""
        if info is None:
            info = self._update_banner_info
        if info is None or not getattr(info, "available", False):
            current = getattr(self.ctx, "update_info", None)
            info = current if current is not None and current.available else None
        if info is None:
            return None
        from .update_dialog import UpdateDialog

        if self.update_dialog is not None:
            try:
                self.update_dialog.close()
            except Exception:
                pass
        dlg = UpdateDialog(self.ctx, info, self)
        self.update_dialog = dlg
        dlg.installed.connect(self._on_update_installed)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def _on_update_info(self, info) -> None:
        self.settings_page.set_update_status(info)
        if info is None or not getattr(info, "available", False):
            self._update_banner_info = None
            self.update_banner.setVisible(False)
            return
        self._update_banner_info = info
        self.update_label.setText(tr("Update available: v{version}", version=info.version))
        self._style_banner(self.update_label, "warn")
        self.update_banner.setVisible(True)
        dlg = self.open_update_dialog(info)
        if getattr(info, "automatic", False) and dlg is not None:
            # A newer release was found automatically: download, verify, install
            # with the helper and restart without waiting for a click.
            dlg.start_install()

    def _on_update_installed(self, path: str) -> None:
        self.show_notice(
            "info",
            tr("Update downloaded and verified. Havoc will close now, install the update and restart automatically."),
            timeout_ms=0,
        )
        if self.ctx.update_manager.uses_rollback_helper:
            # Give the helper time to take over, then exit so the exe is unlocked.
            QTimer.singleShot(700, self.force_quit)

    def _on_settings_saved(self) -> None:
        self.retranslate()
        self.settings_page._populate_device_combos(
            {"input": self.settings_page.input_combo.currentData() or "",
             "primary": self.settings_page.primary_combo.currentText().strip(),
             "monitor": self.settings_page.monitor_combo.currentData() or ""}
        )
        self.refresh_all()

    def retranslate(self) -> None:
        """Re-apply the active UI language to every visible text."""
        if self._update_banner_info is not None:
            self.update_label.setText(tr("Update available: v{version}", version=self._update_banner_info.version))
        if self.update_dialog is not None:
            self.update_dialog.retranslate()
        app = QApplication.instance()
        if app is not None:
            apply_language_ui(app, self)
        retranslate_root(self)
        for icon, label, index in NAV_ITEMS:
            btn = self.nav_buttons.get(index)
            if btn is not None:
                btn.setText(self._nav_label_text(label))
                btn.setIcon(make_icon(icon, theme.TEXT if btn.isChecked() else theme.MUTED, 20))
        self.version_label.setText(tr("v{version} · offline · local", version=__version__))
        for page in (
            self.soundboard_page, self.sounds_page, self.packs_page,
            self.dashboard_page, self.settings_page,
        ):
            method = getattr(page, "retranslate", None)
            if callable(method):
                method()
        if self.tray is not None:
            method = getattr(self.tray, "retranslate", None)
            if callable(method):
                method()
        rtl = self.layoutDirection() == Qt.RightToLeft
        self.sidebar.setProperty("rtl", "true" if rtl else "false")
        self.sidebar.style().unpolish(self.sidebar)
        self.sidebar.style().polish(self.sidebar)
        for lst in self.findChildren(QListWidget):
            lst.setProperty("rtl", "true" if rtl else "false")
            lst.style().unpolish(lst)
            lst.style().polish(lst)
        self._refresh_badges(self.ctx.engine.metrics())
        self._last_reject_time = 0.0

    # ------------------------------------------------------------- audio/panic
    def start_audio_auto(self) -> bool:
        self._user_started_audio = False
        ok = self.ctx.start_audio()
        if not ok:
            self._handle_audio_error(self.ctx.audio_error or tr("Audio could not be started."), user_initiated=False)
        return ok

    def _toggle_audio(self) -> None:
        if self.ctx.engine.running or self.ctx.engine.io is not None:
            self.ctx.stop_audio()
            self.statusBar().showMessage(tr("Audio stopped."), 3000)
            return
        self._user_started_audio = True
        if not self.ctx.start_audio():
            self._handle_audio_error(self.ctx.audio_error or tr("Audio could not be started."), user_initiated=True)

    def _handle_audio_error(self, text: str, *, user_initiated: bool) -> None:
        if "VB-Cable" in text or "CABLE Input" in text:
            text = tr(VB_CABLE_HELP) if "VB-Cable was not found" in text else text
        self._show_audio_error(text)
        if self.tray is not None:
            self.tray.notify(tr("Havoc: audio problem"), text, 7000)
        if user_initiated:
            QMessageBox.warning(self, tr("Havoc could not start the audio"), text)

    def _on_panic_clicked(self, checked: bool) -> None:
        self.ctx.set_panic(checked)

    def _process_events(self) -> None:
        for event in self.ctx.drain_events():
            kind, payload = event.kind, event.payload
            if kind == "audio_error":
                self._handle_audio_error(str(payload), user_initiated=self._user_started_audio)
                self._user_started_audio = False
                self.settings_page.save_label.setText("⚠ " + str(payload))
            elif kind == "audio_started":
                self._hide_audio_error()
                name = payload or tr("audio device")
                self.statusBar().showMessage(tr("Audio live → {name}", name=name), 4000)
            elif kind == "audio_stopped":
                pass
            elif kind == "warning":
                self.show_notice("warn", "⚠ " + str(payload))
                if self.tray is not None:
                    self.tray.notify(tr("Havoc"), str(payload), 5000)
            elif kind == "error":
                self.show_notice("error", "⚠ " + str(payload), timeout_ms=12000)
                if self.tray is not None:
                    self.tray.notify(tr("Havoc: error"), str(payload), 6000)
            elif kind == "info":
                self.statusBar().showMessage(str(payload), 5000)
            elif kind == "log":
                self.statusBar().showMessage(str(payload), 2500)
            elif kind == "vosk_error":
                self._show_vosk_error(str(payload))
            elif kind == "vosk_state":
                state = str(payload)
                if state in ("listening", "loading", "stopped", "off"):
                    self._hide_vosk_error()
            elif kind == "update":
                self._on_update_info(payload)
            elif kind == "pack_changed":
                self.refresh_all()
            elif kind == "settings":
                if self.ctx.settings.panic_hotkey != self.settings_page.panic_edit.hotkey():
                    self.settings_page._load_from_settings(self.ctx.settings)
            elif kind == "hotkeys":
                self.settings_page._update_panic_status()
                self.settings_page._update_taken_list()
            elif kind == "panic":
                active = bool(payload)
                self.statusBar().showMessage(
                    tr("PANIC MUTE ON — output silenced.") if active else tr("Panic mute off — live again."),
                    3000,
                )
                self.soundboard_page.refresh_board()
            elif kind == "language":
                self.retranslate()
            elif kind == "rejected":
                sound_id, reason = payload  # type: ignore[misc]
                # Rate-limit status feedback so Vosk partials do not spam it.
                import time as _time

                now = _time.monotonic()
                if reason in ("overlap_ignore", "panic", "cooldown", "global_cooldown", "missing_audio") and now - self._last_reject_time > 1.2:
                    pack = self.ctx.active_pack
                    sound = pack.sound_by_id(sound_id) if pack else None
                    title = sound.title if sound else sound_id
                    self.statusBar().showMessage(f"{title}: {tr(REJECT_TEXT.get(reason, reason))}", 2200)
                    self._last_reject_time = now
            elif kind == "undo":
                entry = payload
                self.statusBar().showMessage(
                    tr("Undone: {title} (sound stopped)", title=getattr(entry, "title", "")), 2500
                )

    # -------------------------------------------------------------- live tick
    def _tick(self) -> None:
        try:
            self._process_events()
            metrics = self.ctx.engine.metrics()
            self.dashboard_page.update_live(metrics)
            active = {a.sound_id for a in self.ctx.mixer.active_sounds()}
            self.soundboard_page.set_playing_ids(active)
            self.soundboard_page.set_audio_state(metrics)
            self._refresh_badges(metrics)
            self._sync_panic_button()
        except Exception as exc:  # never let a UI tick crash the app
            self.statusBar().showMessage(tr("UI error: {error}", error=exc), 3000)

    def _set_badge(self, label: QLabel, text: str, state: str) -> None:
        label.setText(text)
        label.setProperty("state", state)
        label.style().unpolish(label)
        label.style().polish(label)

    def _refresh_badges(self, metrics) -> None:
        if metrics.running:
            self._set_badge(self.badge_audio, tr("● AUDIO LIVE"), "ok")
        elif self.ctx.audio_error:
            self._set_badge(self.badge_audio, tr("⚠ AUDIO ERROR"), "error")
        else:
            self._set_badge(self.badge_audio, tr("○ AUDIO OFF"), "warn")
        if metrics.running and metrics.monitor_active:
            pct = int(round(self.ctx.settings.monitor_volume * 100))
            self._set_badge(self.badge_monitor, _clean_badge(tr("🎧 MONITOR ON · {pct}%", pct=pct)), "ok")
        else:
            self._set_badge(self.badge_monitor, _clean_badge(tr("🎧 MONITOR OFF")), "")
        state = self.ctx.vosk_state
        if state == "listening":
            self._set_badge(self.badge_speech, _clean_badge(tr("🎙 SPEECH ON")), "ok")
        elif state == "loading":
            self._set_badge(self.badge_speech, _clean_badge(tr("🎙 SPEECH LOADING…")), "warn")
        elif state == "error":
            self._set_badge(self.badge_speech, _clean_badge(tr("⚠ SPEECH ERROR")), "error")
        else:
            self._set_badge(self.badge_speech, _clean_badge(tr("🎙 SPEECH OFF")), "")
        res = self.ctx.hotkey_result
        if res is None:
            self._set_badge(self.badge_hotkeys, _clean_badge(tr("⌨ HOTKEYS —")), "")
        else:
            taken = sum(1 for code in res.failed.values() if code == "taken")
            unavailable = res.failed and all(code == "unavailable" for code in res.failed.values())
            if unavailable:
                self._set_badge(self.badge_hotkeys, _clean_badge(tr("⌨ HOTKEYS: WINDOWS ONLY")), "")
            elif taken:
                self._set_badge(
                    self.badge_hotkeys,
                    _clean_badge(tr("⌨ {n} HOTKEYS · {t} TAKEN", n=len(res.registered), t=taken)),
                    "warn",
                )
            else:
                self._set_badge(
                    self.badge_hotkeys,
                    _clean_badge(tr("⌨ {n} HOTKEYS LIVE", n=len(res.registered))),
                    "ok",
                )
        self.audio_toggle_btn.setText(tr("■ Stop audio") if metrics.running else tr("▶ Start audio"))
        self.sidebar_status.setText(
            tr("Latency ≈ {ms:.0f} ms\nOut: {out}", ms=metrics.latency_ms, out=metrics.primary_name or "—")
            if metrics.running else tr("Audio engine is stopped.")
        )
        hk = self.ctx.settings.panic_hotkey or tr("no hotkey")
        if metrics.panic:
            self.panic_btn.setText(tr("⛔ MUTED · PRESS {hk} TO RESUME", hk=hk))
            self.sidebar_panic.setText(tr("PANIC MUTE ACTIVE — output silenced"))
        else:
            self.panic_btn.setText(tr("⛔ PANIC MUTE  ·  {hk}", hk=hk))
            self.sidebar_panic.setText("")

    def _sync_panic_button(self) -> None:
        active = self.ctx.panic_active()
        if self.panic_btn.isChecked() != active:
            self.panic_btn.blockSignals(True)
            self.panic_btn.setChecked(active)
            self.panic_btn.blockSignals(False)
        if self.tray is not None:
            self.tray.sync_panic(active)

    # -------------------------------------------------------------- window mgmt
    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def force_quit(self) -> None:
        self._force_quit = True
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._force_quit and self.tray is not None and self.ctx.settings.minimize_to_tray:
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                hk = self.ctx.settings.panic_hotkey or tr("the panic button")
                self.tray.notify(
                    tr("Havoc is still running"),
                    tr("Minimised to the tray. Panic mute: {hk}. Right-click the tray icon to quit.", hk=hk),
                    4000,
                )
            return
        self._timer.stop()
        self._update_timer.stop()
        event.accept()
        app = QApplication.instance()
        if app is not None:
            app.quit()
