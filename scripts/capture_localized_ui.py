#!/usr/bin/env python3
"""Capture localized UI screenshots and layout diagnostics on Windows.

This is a development/CI helper (used by the UI visual-check workflow and by
the round-2 Windows verification).  It renders the real PySide6 windows for a
list of UI languages, saves PNGs and writes a JSON report of widgets whose
text does not fit, plus any unresolved ``{placeholder}`` left in visible text.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_LANGUAGES = [
    "en", "nl", "de", "ru", "el", "ar", "he", "hi", "th", "ja", "ko",
    "zh_hans", "zh_hant",
]
PLACEHOLDER_RE = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}|%\([A-Za-z_][A-Za-z0-9_]*\)[sd]")


class DemoHotkeyBackend:
    """Pretend every hotkey registers, like on a real Windows desktop."""

    def start(self, bindings, on_result) -> None:
        for bid in bindings:
            on_result(bid, True, 0)

    def stop(self) -> None:
        pass


def _settle(app, seconds: float = 0.2) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def _save_grab(widget, path: Path) -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    pixmap = widget.grab()
    pixmap.save(str(path), "PNG")
    return pixmap.width(), pixmap.height()


def _widget_text(obj) -> str:
    from PySide6.QtWidgets import (
        QAbstractButton,
        QComboBox,
        QGroupBox,
        QLabel,
        QLineEdit,
    )

    if isinstance(obj, QGroupBox):
        return obj.title()
    if isinstance(obj, (QLabel, QAbstractButton)):
        return obj.text()
    if isinstance(obj, QLineEdit):
        return obj.text() or obj.placeholderText()
    if isinstance(obj, QComboBox):
        return obj.currentText()
    return ""


def scan_layout(root, lang: str, screen: str) -> list[dict]:
    """Return overflow/placeholder problems for visible widgets below *root*."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QAbstractButton,
        QComboBox,
        QGroupBox,
        QLabel,
        QLineEdit,
        QListWidget,
        QTableWidget,
        QWidget,
    )

    issues: list[dict] = []
    seen: set[int] = set()

    def add(kind: str, obj, text: str, detail: str) -> None:
        if id(obj) in seen:
            return
        seen.add(id(obj))
        issues.append(
            {
                "lang": lang,
                "screen": screen,
                "kind": kind,
                "widget": type(obj).__name__,
                "objectName": obj.objectName(),
                "text": text[:160],
                "detail": detail,
            }
        )

    widgets = [root] + list(root.findChildren(QWidget))
    for obj in widgets:
        try:
            if not obj.isVisibleTo(root) or obj.width() <= 0 or obj.height() <= 0:
                continue
        except RuntimeError:
            continue
        text = _widget_text(obj)
        if text and PLACEHOLDER_RE.search(text):
            add("placeholder", obj, text, "unresolved placeholder in visible text")
        if isinstance(obj, QLabel):
            if obj.pixmap() is not None and not obj.pixmap().isNull():
                continue
            if not text:
                continue
            fm = obj.fontMetrics()
            width = max(1, obj.contentsRect().width())
            if obj.wordWrap():
                need = obj.heightForWidth(max(1, obj.width()))
                if need > obj.height() + 2:
                    add("label-height", obj, text, f"needs {need}px, has {obj.height()}px")
            else:
                need = fm.horizontalAdvance(text)
                if need > width + 2:
                    add("label-clipped", obj, text, f"needs {need}px, has {width}px")
        elif isinstance(obj, QGroupBox):
            need = obj.fontMetrics().horizontalAdvance(obj.title()) + 26
            if need > obj.width() + 2:
                add("groupbox-title", obj, obj.title(), f"needs {need}px, has {obj.width()}px")
        elif isinstance(obj, (QAbstractButton,)):
            need = obj.sizeHint().width()
            if need > obj.width() + 2:
                add("button-clipped", obj, text, f"sizeHint {need}px, has {obj.width()}px")
        elif isinstance(obj, QComboBox):
            if not obj.isEditable():
                need = obj.fontMetrics().horizontalAdvance(obj.currentText()) + 34
                if need > obj.width() + 2:
                    add("combo-clipped", obj, obj.currentText(), f"needs {need}px, has {obj.width()}px")
            else:
                le = obj.lineEdit()
                if le is not None and le.width() > 0:
                    need = le.fontMetrics().horizontalAdvance(le.text())
                    if need > le.width() - 4:
                        add("combo-edit-clipped", obj, le.text(), f"needs {need}px, has {le.width()}px")
        elif isinstance(obj, QLineEdit):
            fm = obj.fontMetrics()
            width = max(1, obj.width() - 10)
            if obj.text():
                need = fm.horizontalAdvance(obj.text())
                if need > width + 2:
                    add("lineedit-clipped", obj, obj.text(), f"needs {need}px, has {width}px")
            elif obj.placeholderText():
                need = fm.horizontalAdvance(obj.placeholderText())
                if need > width + 2:
                    add("placeholder-clipped", obj, obj.placeholderText(), f"needs {need}px, has {width}px")
        elif isinstance(obj, QTableWidget):
            fm = obj.fontMetrics()
            for col in range(obj.columnCount()):
                item = obj.horizontalHeaderItem(col)
                if item is None:
                    continue
                need = fm.horizontalAdvance(item.text()) + 12
                if need > obj.columnWidth(col) + 2:
                    add("table-header-clipped", obj, item.text(), f"needs {need}px, has {obj.columnWidth(col)}px")
        elif isinstance(obj, QListWidget):
            if obj.wordWrap():
                continue
            fm = obj.fontMetrics()
            vw = max(1, obj.viewport().width() - 12)
            for i in range(min(obj.count(), 12)):
                item = obj.item(i)
                for line in item.text().splitlines():
                    need = fm.horizontalAdvance(line)
                    if need > vw + 2:
                        add("list-item-clipped", obj, line, f"needs {need}px, viewport {vw}px")
                        break
    return issues


def _prepare_packs() -> Path:
    packs_src = ROOT / "data" / "packs"
    if not (packs_src / "arcade-classics" / "pack.json").is_file():
        print("Generating default sound packs ...")
        from scripts.generate_default_sounds import generate_all

        generate_all(packs_src)
    return packs_src


def capture(output: Path, languages: list[str]) -> list[dict]:
    import numpy as np
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication, QMessageBox, QScrollArea

    from havoc.audio.devices import VB_CABLE_HELP
    from havoc.config import Settings
    from havoc.context import HavocContext
    from havoc.gui import main_window as mw
    from havoc.i18n_qt import apply_language_ui
    from havoc.gui.main_window import MainWindow
    from havoc.gui.theme import apply_theme
    from havoc.gui.tray import HavocTray
    from havoc.i18n import tr as _tr
    import havoc.i18n as i18n

    packs_src = _prepare_packs()
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Havoc")
    apply_theme(app)

    all_issues: list[dict] = []
    manifest: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="havoc_ui_shots_") as tmp:
        for lang in languages:
            data_dir = Path(tmp) / lang / "data"
            shutil.copytree(packs_src, data_dir / "packs")
            # A tiny placeholder makes the model look installed for Settings screenshots.
            model_dir = data_dir / "models" / "vosk-model-small-en-us-0.15"
            (model_dir / "conf").mkdir(parents=True, exist_ok=True)
            (model_dir / "conf" / "model.conf").write_text("dummy", encoding="utf-8")

            i18n.set_language(lang)
            i18n._previous = lang  # no heuristic swap while constructing the window
            settings = Settings(
                ui_language=lang,
                active_pack="arcade-classics",
                vosk_enabled=False,
                monitor_enabled=True,
                monitor_volume=0.8,
                start_minimized=False,
            )
            ctx = HavocContext(data_dir, settings, hotkey_backend=DemoHotkeyBackend())
            win = MainWindow(ctx)
            win.resize(1320, 840)
            win.show()
            apply_language_ui(app, win)
            win.retranslate()
            _settle(app, 0.3)

            io = ctx.start_virtual_audio(monitor_enabled=True, monitor_volume=0.85)
            ctx.vosk_state = "listening"

            def feed_tone(blocks: int = 8, amp: float = 0.24) -> None:
                base = 0
                for k in range(blocks):
                    t = (np.arange(240) + (base + k) * 240) / 48000.0
                    io.feed((amp * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32))

            lang_dir = output / lang
            lang_dir.mkdir(parents=True, exist_ok=True)

            def snap(screen: str, widget=None) -> None:
                w = widget or win
                path = lang_dir / f"{screen}.png"
                width, height = _save_grab(w, path)
                manifest.append(
                    {"lang": lang, "screen": screen, "file": str(path.relative_to(output)), "width": width, "height": height}
                )
                all_issues.extend(scan_layout(w, lang, screen))

            # 1. Soundboard (main window)
            feed_tone()
            ctx.trigger_sound("deep-boom", "click")
            win.go_to(mw.PAGE_SOUNDBOARD)
            win._tick()
            feed_tone(2)
            win._tick()
            _settle(app)
            snap("soundboard")

            # 2. Sounds editor (built-in trigger preset)
            win.go_to(mw.PAGE_SOUNDS)
            win.sounds_page.select_sound("air-horn")
            _settle(app, 0.2)
            if lang in ("ar", "he", "en"):
                s = win.sounds_page.trim_spin
                le = s.lineEdit()
                tl = le.mapTo(win, QPoint(0, 0))
                sp = s.mapTo(win, QPoint(0, 0))
                with open(output / "spin-debug.txt", "a", encoding="utf-8") as fh:
                    fh.write(
                        f"[{lang}] spin dir={s.layoutDirection().name} geom={s.geometry().getRect()} pos=({sp.x()},{sp.y()}) "
                        f"le dir={le.layoutDirection().name} geom={le.geometry().getRect()} pos=({tl.x()},{tl.y()}) "
                        f"text={s.text()!r} letext={le.text()!r} align={int(le.alignment().value)} "
                        f"cursor={le.cursorPosition()} sel={le.selectionStart()} locale={s.locale().name()} "
                        f"font={le.font().family()} pt={le.font().pointSize()} appdir={QApplication.layoutDirection().name}\n"
                    )
            snap("sounds")

            # 3. Packs
            win.go_to(mw.PAGE_PACKS)
            win.packs_page.refresh()
            _settle(app, 0.2)
            snap("packs")

            # 4. Live dashboard / trigger debugger
            win.go_to(mw.PAGE_DASHBOARD)
            ctx.transcript.add_final("someone said air horn")
            ctx.transcript.add_final("game over")
            ctx.transcript.set_partial("that was")
            ctx.history.clear()
            ctx.history.add("deep-boom", "Deep Boom", "hotkey", matched_text="Ctrl+Alt+1", gain_db=1.8)
            ctx.history.add("coin-pickup", "Coin Pickup", "click", gain_db=0.9)
            ctx.history.add("air-horn", "Air Horn", "keyword", matched_text="air horn", gain_db=2.6)
            ctx.history.add("game-over", "Game Over", "keyword", matched_text="game over", gain_db=1.4)
            ctx.set_panic(False)
            feed_tone(8, amp=0.3)
            win._tick()
            _settle(app, 0.25)
            snap("dashboard")

            # 5. Settings, top and general/language section
            win.go_to(mw.PAGE_SETTINGS)
            scroll = win.settings_page.findChild(QScrollArea)
            if scroll is not None:
                scroll.verticalScrollBar().setValue(0)
            _settle(app, 0.2)
            snap("settings_top")
            if scroll is not None:
                scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
            _settle(app, 0.2)
            snap("settings_general")

            # 5b. Open interface-language list
            combo = win.settings_page.language_combo
            combo.showPopup()
            _settle(app, 0.25)
            view = combo.view().window()
            snap("language_list", view)
            combo.hidePopup()
            _settle(app, 0.1)

            # 6. Tray menu
            tray = HavocTray(win, ctx)
            menu = tray._menu
            menu.ensurePolished()
            menu.adjustSize()
            menu.popup(QPoint(80, 80))
            _settle(app, 0.2)
            snap("tray_menu", menu)
            menu.hide()
            tray.hide()

            # 7. Audio error banner (window) and actual error dialogs
            win.go_to(mw.PAGE_SOUNDBOARD)
            win._show_audio_error(_tr(VB_CABLE_HELP))
            _settle(app, 0.2)
            snap("error_banner")
            win._hide_audio_error()

            box = QMessageBox(
                QMessageBox.Warning,
                _tr("Havoc could not start the audio"),
                _tr(VB_CABLE_HELP),
                QMessageBox.Ok,
                win,
            )
            box.show()
            _settle(app, 0.2)
            snap("dialog_audio", box)
            box.close()

            box2 = QMessageBox(
                QMessageBox.Critical,
                _tr("Havoc — data folder error"),
                _tr("Data folder is not writable: {path}", path=str(data_dir)),
                QMessageBox.Ok,
                win,
            )
            box2.show()
            _settle(app, 0.2)
            snap("dialog_data_folder", box2)
            box2.close()

            win._timer.stop()
            win._force_quit = True
            win.close()
            ctx.shutdown()
            _settle(app, 0.1)
            print(f"captured {lang}: {len(manifest)} screens total")

    report_path = output / "layout-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(all_issues, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"layout issues: {len(all_issues)} (see {report_path})")
    for issue in all_issues[:60]:
        print(f"  [{issue['lang']}/{issue['screen']}] {issue['kind']}: {issue['widget']} {issue['text']!r} ({issue['detail']})")
    return all_issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(ROOT / "round2-shots"), help="output folder")
    parser.add_argument(
        "--languages",
        default=",".join(DEFAULT_LANGUAGES),
        help="comma-separated UI language codes",
    )
    args = parser.parse_args(argv)
    languages = [c.strip() for c in args.languages.split(",") if c.strip()]
    capture(Path(args.output), languages)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
