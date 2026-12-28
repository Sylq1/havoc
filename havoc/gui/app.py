"""Havoc GUI application entry: bootstrap data folder, services, window, tray."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .. import APP_TITLE, __version__
from ..config import Settings
from ..context import HavocContext
from ..i18n import resolve_language, set_language, tr
from ..paths import (
    BootstrapReport,
    DataDirChoice,
    DataDirError,
    bootstrap_data_dir,
    resolve_data_dir,
)

log = logging.getLogger("havoc")


def setup_logging(data_dir: Path) -> Path:
    """Configure rotating file logging in ``<data>/logs/havoc.log``."""
    log_dir = Path(data_dir) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "havoc.log"
    root = logging.getLogger("havoc")
    root.setLevel(logging.INFO)
    if not any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        handler = RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    return log_file


def bootstrap_runtime(
    explicit_dir: Path | str | None = None,
    *,
    preferred: Path | None = None,
    fallback: Path | None = None,
    copy_packs: bool = True,
    copy_model: bool = True,
) -> tuple[DataDirChoice, BootstrapReport, str]:
    """Resolve the data folder, create the layout and copy bundled data."""
    choice = resolve_data_dir(preferred=preferred, fallback=fallback, explicit=explicit_dir)
    report = bootstrap_data_dir(choice.path, copy_packs=copy_packs, copy_model=copy_model)
    notice = choice.reason if choice.fallback_used else ""
    return choice, report, notice


def build_parser() -> argparse.ArgumentParser:
    set_language(resolve_language("auto"))
    parser = argparse.ArgumentParser(
        prog="havoc", description=tr("Havoc — live meme soundboard for your microphone.")
    )
    parser.add_argument("--version", action="version", version=f"Havoc {__version__}")
    parser.add_argument("--data-dir", default=None, help=tr("Use this folder for settings, packs, sounds and logs"))
    parser.add_argument("--no-audio", action="store_true", help=tr("Start without opening audio devices (UI/testing)"))
    parser.add_argument("--minimized", action="store_true", help=tr("Start minimised to the system tray"))
    return parser


def _ensure_console_streams() -> None:
    """Give a windowed EXE writable stdout/stderr (argparse --version needs it)."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    _ensure_console_streams()
    args = build_parser().parse_args(argv if argv is not None else sys.argv[1:])

    # Import Qt lazily so --version and helpers work without a display.
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

    from .icon import make_app_icon
    from ..i18n_qt import apply_language_ui
    from .main_window import MainWindow
    from .theme import apply_theme
    from .tray import HavocTray

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName(APP_TITLE)
    app.setApplicationDisplayName(APP_TITLE)
    app.setOrganizationName(APP_TITLE)
    app.setWindowIcon(make_app_icon())
    apply_theme(app)

    try:
        choice, report, notice = bootstrap_runtime(args.data_dir)
    except DataDirError as exc:
        QMessageBox.critical(None, tr("Havoc — data folder error"), str(exc))
        return 1

    setup_logging(choice.path)
    log.info("Havoc %s starting; data dir: %s%s", __version__, choice.path, " (fallback)" if choice.fallback_used else "")
    if notice:
        log.warning(notice)
    for message in report.messages:
        log.info(message)

    ctx = HavocContext(choice.path, fallback_notice=notice)
    start_hidden = bool(args.minimized or ctx.settings.start_minimized)
    window = MainWindow(ctx, start_hidden=False)
    apply_language_ui(app, window)
    tray = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = HavocTray(window, ctx)
        window.tray = tray
        tray.show()
        # Refresh close-event behaviour now that a tray exists.
    app.aboutToQuit.connect(ctx.shutdown)

    if not (start_hidden and tray is not None):
        window.show()
    else:
        window.hide()

    def launch_services() -> None:
        # A started update helper waits for this marker before discarding the backup.
        ctx.confirm_update_started()
        try:
            ctx.startup_update_check()
        except Exception as exc:
            log.warning("Update check could not start: %s", exc)
        if not args.no_audio:
            window.start_audio_auto()
        ctx.start_vosk()

    QTimer.singleShot(150, launch_services)
    return app.exec()


def run() -> int:
    return main()
