#!/usr/bin/env python3
"""Windows check: auto language, live switching, restart persistence, unknown fallback."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def build_app(data_dir: Path):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from havoc.context import HavocContext
    from havoc.gui.main_window import MainWindow
    from havoc.gui.theme import apply_theme
    from havoc.hotkeys import HotkeyBackend

    class DummyHotkeys(HotkeyBackend):
        def start(self, bindings, on_result):
            self.bindings = dict(bindings)
            for bid in bindings:
                on_result(bid, True, 0)

        def stop(self):
            pass

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Havoc")
    apply_theme(app)
    ctx = HavocContext(data_dir, hotkey_backend=DummyHotkeys())
    win = MainWindow(ctx)
    win.show()
    QTest.qWait(400)
    app.processEvents()
    return app, ctx, win


def close_app(app, ctx, win):
    from PySide6.QtTest import QTest

    try:
        win._timer.stop()
    except Exception:
        pass
    try:
        win._force_quit = True
        win.close()
        win.deleteLater()
    except Exception:
        pass
    QTest.qWait(100)
    app.processEvents()
    ctx.shutdown()


def phase_auto(data_dir: Path) -> None:
    import ctypes

    from havoc.config import Settings, save_settings
    from havoc.i18n import LANGUAGES, detect_system_language, get_language, resolve_language, tr

    kernel32 = ctypes.windll.kernel32
    langid = int(kernel32.GetUserDefaultUILanguage())
    buf = ctypes.create_unicode_buffer(85)
    kernel32.GetUserDefaultLocaleName(buf, 85)
    detected = detect_system_language()
    print(f"Windows GetUserDefaultUILanguage=0x{langid:04X} locale={buf.value!r}")
    print(f"detect_system_language()={detected!r}")
    assert detected in LANGUAGES, detected
    assert resolve_language("auto") == detected
    assert Settings().ui_language == "auto"
    save_settings(data_dir, Settings(vosk_enabled=False))
    app, ctx, win = build_app(data_dir)
    try:
        assert ctx.settings.ui_language == "auto"
        assert get_language() == detected, (get_language(), detected)
        expected_title = tr("Havoc — Live Meme Soundboard")
        assert win.windowTitle() == expected_title
        print(f"PASS auto: fresh settings ui_language=auto -> app language {get_language()!r}, title={win.windowTitle()!r}")
    finally:
        close_app(app, ctx, win)


def phase_live(data_dir: Path) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from havoc.config import load_settings
    from havoc.i18n import get_language, tr

    app, ctx, win = build_app(data_dir)
    try:
        combo = win.settings_page.language_combo
        idx = combo.findData("nl")
        assert idx >= 0
        combo.setCurrentIndex(idx)
        win.settings_page.save_btn.click()
        QTest.qWait(350)
        app.processEvents()
        nl_title = tr("Havoc — Live Meme Soundboard")
        assert get_language() == "nl", get_language()
        assert win.windowTitle() == nl_title, win.windowTitle()
        assert load_settings(data_dir).ui_language == "nl"
        print(f"PASS live nl: language={get_language()!r}, title={win.windowTitle()!r}, saved={load_settings(data_dir).ui_language!r}")

        idx = combo.findData("ar")
        assert idx >= 0
        combo.setCurrentIndex(idx)
        win.settings_page.save_btn.click()
        QTest.qWait(350)
        app.processEvents()
        assert get_language() == "ar", get_language()
        assert win.layoutDirection() == Qt.RightToLeft
        assert win.windowTitle() == tr("Havoc — Live Meme Soundboard")
        assert load_settings(data_dir).ui_language == "ar"
        print(f"PASS live ar (RTL): language={get_language()!r}, direction=RightToLeft, title={win.windowTitle()!r}")

        # Leave Dutch persisted for the restart check.
        combo = win.settings_page.language_combo
        idx = combo.findData("nl")
        combo.setCurrentIndex(idx)
        win.settings_page.save_btn.click()
        QTest.qWait(350)
        app.processEvents()
        assert get_language() == "nl"
        assert win.windowTitle() == tr("Havoc — Live Meme Soundboard")
        assert load_settings(data_dir).ui_language == "nl"
        print(f"PASS live back nl: title={win.windowTitle()!r}, saved={load_settings(data_dir).ui_language!r}")
    finally:
        close_app(app, ctx, win)


def phase_restart(data_dir: Path) -> None:
    from havoc.config import load_settings
    from havoc.i18n import get_language, tr

    app, ctx, win = build_app(data_dir)
    try:
        saved = load_settings(data_dir)
        assert saved.ui_language == "nl", saved.ui_language
        assert get_language() == "nl", get_language()
        nl_title = tr("Havoc — Live Meme Soundboard")
        assert win.windowTitle() == nl_title, win.windowTitle()
        assert win.settings_page.language_combo.currentData() == "nl"
        print(f"PASS restart persistence: settings.json ui_language={saved.ui_language!r}, language={get_language()!r}, title={win.windowTitle()!r}")
    finally:
        close_app(app, ctx, win)


def phase_unknown(data_dir: Path) -> None:
    from havoc.config import load_settings, save_settings
    from havoc.i18n import detect_system_language, get_language, resolve_language, set_language, tr

    s = load_settings(data_dir)
    s.ui_language = "xx"
    save_settings(data_dir, s)
    raw = json.loads((data_dir / "settings.json").read_text(encoding="utf-8"))
    print(f"settings.json ui_language before restart={raw.get('ui_language')!r}")
    assert resolve_language("auto", system="xx_YY") in ("en", detect_system_language())
    assert detect_system_language({"LANG": "xx_YY.UTF-8"}) == "en"
    assert set_language("xx") == "en"
    assert tr("Settings") == "Settings"
    app, ctx, win = build_app(data_dir)
    try:
        assert ctx.settings.ui_language == "auto", ctx.settings.ui_language
        assert get_language() == detect_system_language(), get_language()
        if detect_system_language() == "en":
            assert get_language() == "en"
            assert tr("Settings") == "Settings"
            print("PASS unknown: unsupported ui_language 'xx' normalised to auto -> Windows language 'en'; direct set_language('xx') -> 'en'")
        else:
            print(f"PASS unknown: unsupported ui_language 'xx' normalised to auto -> Windows language {get_language()!r}; direct set_language('xx') -> 'en'")
    finally:
        close_app(app, ctx, win)


def run_phase(phase: str, data_dir: Path) -> int:
    if phase == "auto":
        phase_auto(data_dir)
    elif phase == "live":
        phase_live(data_dir)
    elif phase == "restart":
        phase_restart(data_dir)
    elif phase == "unknown":
        phase_unknown(data_dir)
    else:
        raise SystemExit(f"unknown phase {phase}")
    return 0


def driver(data_dir: Path, output: Path) -> int:
    data_dir.mkdir(parents=True, exist_ok=True)
    lines = ["Windows language behaviour check (GitHub windows-latest)", ""]
    failed = False
    for phase in ("auto", "live", "restart", "unknown"):
        lines.append(f"--- phase: {phase} (separate python process) ---")
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--phase", phase, "--data-dir", str(data_dir)],
            capture_output=True,
            text=True,
            timeout=240,
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        lines.extend(out.rstrip().splitlines())
        lines.append(f"exit_code={proc.returncode}")
        lines.append("")
        print(out, end="")
        if proc.returncode != 0:
            failed = True
            break
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", default="driver")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    data_dir = Path(args.data_dir)
    if args.phase == "driver":
        return driver(data_dir, Path(args.output or "functional-check/windows-check.txt"))
    return run_phase(args.phase, data_dir)


if __name__ == "__main__":
    raise SystemExit(main())
