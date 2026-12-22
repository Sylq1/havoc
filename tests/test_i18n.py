"""Tests for the 39-language UI catalogues, language detection, RTL, fonts and installer i18n."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import havoc.i18n as i18n
from havoc.config import Settings
from havoc.i18n import (
    LANGUAGES,
    LANGUAGE_NAMES,
    RTL_LANGUAGES,
    _WIN_LANGIDS,
    detect_system_language,
    font_families_for_language,
    get_language,
    is_rtl,
    previous_language,
    resolve_language,
    reverse_lookup,
    set_language,
    tr,
)
from havoc.i18n_data import TRANSLATIONS

REPO = Path(__file__).resolve().parent.parent
EXPECTED_LANGUAGES = (
    "en", "nl", "fr", "de", "es", "it", "pt", "pt_br", "pl", "cs", "sk",
    "hu", "ro", "bg", "el", "hr", "sr", "sl", "sv", "da", "no", "fi",
    "et", "lv", "lt", "uk", "ru", "tr", "ar", "he", "hi", "id", "ms",
    "th", "vi", "ja", "ko", "zh_hans", "zh_hant",
)
PLACEHOLDER = re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_]*(?::[^}]*)?\}")


@pytest.fixture(autouse=True)
def restore_language():
    before = get_language()
    yield
    set_language(before)


@pytest.fixture
def window(ctx, qapp):
    from havoc.gui.main_window import MainWindow

    win = MainWindow(ctx)
    win.show()
    qapp.processEvents()
    yield win
    win._timer.stop()
    win._force_quit = True
    win.close()
    win.deleteLater()
    qapp.processEvents()


class TestCatalogueShape:
    def test_exactly_39_languages(self):
        assert LANGUAGES == EXPECTED_LANGUAGES
        assert len(LANGUAGES) == 39
        assert tuple(TRANSLATIONS) == EXPECTED_LANGUAGES
        assert set(LANGUAGE_NAMES) == set(LANGUAGES)
        assert all(LANGUAGE_NAMES[code].strip() for code in LANGUAGES)

    def test_all_languages_have_same_key_count(self):
        english = TRANSLATIONS["en"]
        assert len(english) >= 200
        for lang in LANGUAGES:
            assert set(TRANSLATIONS[lang]) == set(english), f"key mismatch in {lang}"
            assert len(TRANSLATIONS[lang]) == len(english)

    def test_no_missing_or_empty_translations(self):
        for lang in LANGUAGES:
            for key, value in TRANSLATIONS[lang].items():
                assert isinstance(value, str), (lang, key)
                assert value.strip(), f"empty translation: {lang} {key!r}"
                assert value.strip() == value or "\n" in value, (lang, key, value)

    def test_placeholders_match_english(self):
        english = TRANSLATIONS["en"]
        for lang in LANGUAGES:
            for key, source in english.items():
                value = TRANSLATIONS[lang][key]
                assert set(PLACEHOLDER.findall(value)) == set(PLACEHOLDER.findall(source)), (
                    lang, key, value
                )

    def test_english_is_source_identity(self):
        assert all(k == v for k, v in TRANSLATIONS["en"].items())
        for lang in LANGUAGES:
            if lang != "en":
                assert any(v != k for k, v in TRANSLATIONS[lang].items()), lang

    def test_every_ui_key_used_in_code_is_in_the_catalogue(self):
        keys = set()
        for path in (REPO / "havoc").rglob("*.py"):
            if path.name in ("i18n.py", "i18n_qt.py", "i18n_data.py"):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                index = 1 if name == "trw" else 0
                if name in ("tr", "T", "trw") and len(node.args) > index:
                    arg = node.args[index]
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        keys.add(arg.value)
        from havoc.audio.devices import VB_CABLE_HELP

        keys.add(VB_CABLE_HELP)
        keys.update([
            "Hotkey", "Click", "Manual", "Keyword", "Scream", "Replay", "English",
            "ignore", "cut", "stack", "taken", "hotkey taken",
            "in use by another app or game", "Automatic (system language)",
            "Soundboard", "Sounds", "Packs", "Live Dashboard", "Settings",
            "on cooldown", "global cooldown is active",
            "ignored while another sound is playing", "panic mute is on",
            "the audio file is missing", "the sound is disabled", "sound not found",
            "No free hotkey left in the pool. Clear another sound's hotkey first.",
            "⚠ Hotkey {hotkey} is already used by “{title}”.",
            "✓ Saved. Hotkey, volume and cooldown are live.",
            "Defaults loaded — press Save settings to apply them.",
            "✓ Settings saved and applied.",
            "Taken-hotkey memory cleared; hotkeys were re-registered.",
            "✓ Speech model installed. Speech recognition started.",
        ])
        missing = sorted(k for k in keys if k not in TRANSLATIONS["en"])
        assert not missing, missing

    def test_russian_and_other_scripts_are_translated(self):
        # Spot-check that common UI strings differ from English in non-Latin scripts.
        for lang in ("ru", "ar", "he", "hi", "th", "ja", "ko", "zh_hans", "zh_hant", "el", "uk"):
            assert TRANSLATIONS[lang]["Settings"] != "Settings"

    def test_brand_names_stay_intact(self):
        for lang in LANGUAGES:
            table = TRANSLATIONS[lang]
            for key in ("Havoc", "Vosk", "VB-Cable"):
                if key in table:
                    assert key in table[key] or table[key] == key


class TestFallback:
    def test_missing_key_returns_english_source(self):
        set_language("nl")
        assert tr("This key does not exist anywhere.") == "This key does not exist anywhere."

    def test_missing_translation_falls_back_to_english(self, monkeypatch):
        set_language("nl")
        monkeypatch.delitem(i18n._TRANSLATIONS["nl"], "Save settings")
        assert tr("Save settings") == "Save settings"

    def test_empty_translation_falls_back_to_english(self, monkeypatch):
        set_language("nl")
        monkeypatch.setitem(i18n._TRANSLATIONS["nl"], "Save settings", "")
        assert tr("Save settings") == "Save settings"

    def test_whitespace_translation_falls_back_to_english(self, monkeypatch):
        set_language("de")
        monkeypatch.setitem(i18n._TRANSLATIONS["de"], "Save settings", "   \t ")
        assert tr("Save settings") == "Save settings"

    def test_format_kwargs_are_applied(self):
        set_language("nl")
        assert "3" in tr("{total} sounds in {pack}", total=3, pack="Demo")
        assert "{total}" not in tr("{total} sounds in {pack}", total=3, pack="Demo")

    def test_unknown_language_table_falls_back(self, monkeypatch):
        set_language("nl")
        monkeypatch.delitem(i18n._TRANSLATIONS, "nl")
        assert tr("Save settings") == "Save settings"


class TestDetectionAndResolution:
    @pytest.mark.parametrize("env,expected", [
        ({"LANG": "nl_BE.UTF-8"}, "nl"),
        ({"LANG": "fr_FR.UTF-8"}, "fr"),
        ({"LANG": "pt_BR.UTF-8"}, "pt_br"),
        ({"LANG": "pt_PT.UTF-8"}, "pt"),
        ({"LANG": "zh_CN.UTF-8"}, "zh_hans"),
        ({"LANG": "zh_TW.UTF-8"}, "zh_hant"),
        ({"LANG": "zh_HK"}, "zh_hant"),
        ({"LANG": "nb_NO.UTF-8"}, "no"),
        ({"LANG": "nn_NO.UTF-8"}, "no"),
        ({"LANG": "sr_RS@latin"}, "sr"),
        ({"LANG": "hi_IN.UTF-8"}, "hi"),
        ({"LANG": "C.UTF-8"}, "en"),
        ({"LANG": "POSIX"}, "en"),
        ({"LANG": "ti_ET.UTF-8"}, "en"),
        ({"LC_ALL": "de_DE.UTF-8", "LANG": "nl_NL.UTF-8"}, "de"),
        ({"LC_MESSAGES": "ja_JP.UTF-8", "LC_ALL": "", "LANG": "ko_KR.UTF-8"}, "ja"),
        ({"LANGUAGE": "es_ES:fr_FR", "LANG": "nl_NL.UTF-8"}, "es"),
        ({}, "en"),
    ])
    def test_detect_system_language_from_env(self, env, expected):
        assert detect_system_language(env) == expected

    def test_windows_langids_cover_supported_languages(self):
        mapped = set(_WIN_LANGIDS.values())
        assert mapped <= set(LANGUAGES)
        assert {"nl", "fr", "de", "es", "ar", "he", "hi", "ja", "ko", "ru"} <= mapped

    def test_auto_follows_system(self):
        assert resolve_language("auto", system="pt_BR") == "pt_br"
        assert resolve_language("", system="zh-TW") == "zh_hant"
        assert resolve_language("system", system="nl_BE") == "nl"

    def test_manual_choice_beats_system(self):
        assert resolve_language("fr", system="nl_BE") == "fr"
        assert resolve_language("PT-br", system="en_US") == "pt_br"
        assert resolve_language("zh-Hant", system="zh_CN") == "zh_hant"

    def test_invalid_manual_choice_falls_back_to_system(self):
        assert resolve_language("xx", system="de_DE") == "de"

    def test_set_language_and_previous(self):
        set_language("en")
        assert get_language() == "en"
        assert set_language("nl") == "nl"
        assert get_language() == "nl"
        assert set_language("ar") == "ar"
        assert previous_language() == "nl"

    def test_reverse_lookup(self):
        set_language("en")
        lookup = reverse_lookup("nl")
        assert lookup[TRANSLATIONS["nl"]["Settings"]] == "Settings"


class TestRtlAndFonts:
    def test_rtl_languages(self):
        assert RTL_LANGUAGES == ("ar", "he")
        assert is_rtl("ar") and is_rtl("he")
        assert not is_rtl("en")
        assert not is_rtl("fr")
        set_language("ar")
        assert is_rtl()
        set_language("nl")
        assert not is_rtl()

    def test_windows_font_fallbacks(self):
        assert "Segoe UI" in font_families_for_language("en")
        assert "Nirmala UI" in font_families_for_language("hi")[:2]
        assert "Leelawadee UI" in font_families_for_language("th")[:2]
        assert "Yu Gothic UI" in font_families_for_language("ja")[:2]
        assert "Malgun Gothic" in font_families_for_language("ko")[:2]
        assert "Microsoft YaHei UI" in font_families_for_language("zh_hans")[:2]
        assert "Microsoft JhengHei UI" in font_families_for_language("zh_hant")[:2]
        for lang in ("ru", "uk", "bg", "sr", "el", "ar", "he"):
            fams = font_families_for_language(lang)
            assert fams and ("Segoe UI" in fams or "Tahoma" in fams or "Arial" in fams)
        for lang in LANGUAGES:
            assert font_families_for_language(lang)


class TestSettingsAndLiveSwitch:
    def test_settings_clamp_ui_language(self):
        s = Settings()
        assert s.ui_language == "auto"
        s.ui_language = "NL"
        s.clamp()
        assert s.ui_language == "nl"
        s.ui_language = "pt-BR"
        s.clamp()
        assert s.ui_language == "pt_br"
        s.ui_language = "zh-Hant"
        s.clamp()
        assert s.ui_language == "zh_hant"
        s.ui_language = "klingon"
        s.clamp()
        assert s.ui_language == "auto"
        s.ui_language = ""
        s.clamp()
        assert s.ui_language == "auto"

    def test_settings_persist_language(self, tmp_path):
        from havoc.config import load_settings, save_settings

        for lang in list(LANGUAGES) + ["auto"]:
            s = Settings(ui_language=lang)
            save_settings(tmp_path, s)
            loaded = load_settings(tmp_path)
            assert loaded.ui_language == lang

    def test_context_emits_language_event_and_switches_live(self, ctx, fake_hotkeys):
        from havoc.config import Settings

        set_language("en")
        ctx.drain_events()
        s = Settings.from_dict(ctx.settings.to_dict())
        s.ui_language = "fr"
        ctx.apply_settings(s)
        assert get_language() == "fr"
        assert ctx.settings.ui_language == "fr"
        events = ctx.drain_events()
        assert any(e.kind == "language" and e.payload == "fr" for e in events)
        # Saving the same language again must not emit a redundant event.
        s2 = Settings.from_dict(ctx.settings.to_dict())
        s2.ui_language = "fr"
        ctx.apply_settings(s2)
        assert not any(e.kind == "language" for e in ctx.drain_events())

    def test_live_window_retranslation_and_rtl(self, window, ctx, fake_hotkeys, qapp):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        from havoc.config import Settings

        set_language("en")
        qapp.processEvents()
        assert window.windowTitle() == "Havoc — Live Meme Soundboard"
        s = Settings.from_dict(ctx.settings.to_dict())
        s.ui_language = "ar"
        ctx.apply_settings(s)
        QTest.qWait(150)
        qapp.processEvents()
        assert get_language() == "ar"
        assert qapp.layoutDirection() == Qt.RightToLeft
        assert window.layoutDirection() == Qt.RightToLeft
        assert window.windowTitle() == tr("Havoc — Live Meme Soundboard")
        assert window.windowTitle() != "Havoc — Live Meme Soundboard"
        assert window.settings_page.language_combo.currentData() == "ar"
        # Switch back to a left-to-right language.
        s2 = Settings.from_dict(ctx.settings.to_dict())
        s2.ui_language = "ja"
        ctx.apply_settings(s2)
        QTest.qWait(150)
        qapp.processEvents()
        assert qapp.layoutDirection() == Qt.LeftToRight
        assert window.windowTitle() == tr("Havoc — Live Meme Soundboard")
        # Vosk language name is translated too.
        assert window.settings_page.model_status_label.text() != ""
        assert tr("English") == TRANSLATIONS["ja"]["English"]

    def test_settings_page_lists_all_languages(self, window, qapp):
        combo = window.settings_page.language_combo
        assert combo.count() == 40  # Automatic + 39 languages
        assert combo.itemData(0) == "auto"
        codes = [combo.itemData(i) for i in range(1, combo.count())]
        assert codes == list(LANGUAGES)
        labels = [combo.itemText(i) for i in range(1, combo.count())]
        assert labels == [LANGUAGE_NAMES[c] for c in LANGUAGES]


class TestLayoutAndTranslationRegression:
    def test_wrap_label_keeps_enough_height(self, qapp):
        from havoc.gui.widgets import WrapLabel

        label = WrapLabel(
            "Klik op een geluid of druk op de sneltoets. Wissel van pakket via de keuzelijst."
        )
        label.resize(190, 20)
        label.show()
        qapp.processEvents()
        assert label.wordWrap()
        first = label.minimumHeight()
        assert first >= label.fontMetrics().height()
        assert first < 1000
        # Repeated resize events must not add the style padding again.
        for _ in range(5):
            label.resize(190, 20)
            qapp.processEvents()
        assert label.minimumHeight() == first
        label.hide()
        label.deleteLater()

    def test_banner_wrap_label_stays_bounded(self, qapp):
        from havoc.gui.widgets import WrapLabel

        label = WrapLabel(
            "⚠ No audio devices found. Connect audio hardware and press Refresh devices."
        )
        label.setObjectName("Banner")
        label.resize(720, 20)
        label.show()
        qapp.processEvents()
        first = label.minimumHeight()
        assert 0 < first < 500
        for w in (720, 400, 720, 360, 720):
            label.resize(w, 20)
            qapp.processEvents()
            assert label.minimumHeight() < 1000
        label.hide()
        label.deleteLater()

    def test_settings_page_wrapped_labels_do_not_inflate(self, window, ctx, fake_hotkeys, qapp):
        from PySide6.QtWidgets import QGroupBox

        from havoc.gui.main_window import PAGE_SETTINGS
        from havoc.gui.widgets import WrapLabel
        from havoc.i18n_qt import apply_language_ui

        set_language("en")
        apply_language_ui(qapp, window)
        window.retranslate()
        window.go_to(PAGE_SETTINGS)
        qapp.processEvents()
        page = window.settings_page
        assert page.taken_list.wordWrap()
        for label in page.findChildren(WrapLabel):
            assert label.minimumHeight() < 2000
        for box in page.findChildren(QGroupBox):
            assert box.height() < 4000

    def test_thai_hotkey_badge_is_translated(self):
        assert TRANSLATIONS["th"]["⌨ {n} HOTKEYS LIVE"] != "⌨ {n} HOTKEYS LIVE"
        assert "{n}" in TRANSLATIONS["th"]["⌨ {n} HOTKEYS LIVE"]

    def test_rtl_spinboxes_keep_ltr_numbers(self, window, ctx, fake_hotkeys, qapp):
        from PySide6.QtCore import Qt

        from havoc.i18n_qt import apply_language_ui

        set_language("ar")
        apply_language_ui(qapp, window)
        window.retranslate()
        qapp.processEvents()
        page = window.sounds_page
        assert page.trim_spin.layoutDirection() == Qt.LeftToRight
        assert page.cooldown_spin.layoutDirection() == Qt.LeftToRight
        assert page.trim_spin.lineEdit().layoutDirection() == Qt.LeftToRight
        assert page.cooldown_spin.lineEdit().layoutDirection() == Qt.LeftToRight

    @pytest.mark.parametrize("lang", ["el", "he", "hi"])
    def test_panic_status_message_is_natural(self, lang):
        # Do not translate "live again" as "come back to life".
        assert TRANSLATIONS[lang]["Panic mute off — live again."] not in (
            "Η σίγαση πανικού απενεργοποιήθηκε — ζήσε ξανά.",
            "השתקת פאניקה כבויה - תחיה שוב.",
            "पैनिक म्यूट बंद करें — फिर से जीना शुरू करें।",
        )

    @pytest.mark.parametrize("lang", ["ru", "el", "hi", "fr", "pl", "de", "ar", "he"])
    def test_sounds_editor_form_fits_scroll_card(self, lang, window, ctx, fake_hotkeys, qapp):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QScrollArea

        from havoc.gui import main_window as mw
        from havoc.i18n_qt import apply_language_ui

        window.resize(1060, 749)
        set_language(lang)
        apply_language_ui(qapp, window)
        window.retranslate()
        window.go_to(mw.PAGE_SOUNDS)
        page = window.sounds_page
        page.select_sound("air-horn")
        qapp.processEvents()
        card = page.editor_card
        scroll = card.findChild(QScrollArea)
        assert scroll is not None
        assert scroll.horizontalScrollBar().maximum() == 0
        spin_pos = page.trim_spin.mapTo(window, QPoint(0, 0))
        card_pos = card.mapTo(window, QPoint(0, 0))
        assert spin_pos.x() >= card_pos.x()
        assert spin_pos.x() + page.trim_spin.width() <= card_pos.x() + card.width()

    def test_group_box_titles_are_translated(self, window, ctx, fake_hotkeys, qapp):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QGroupBox

        from havoc.i18n_qt import apply_language_ui

        set_language("nl")
        apply_language_ui(qapp, window)
        window.retranslate()
        qapp.processEvents()
        titles = {box.title() for box in window.settings_page.findChildren(QGroupBox)}
        assert {"AUDIO-APPARATEN", "SPRAAKHERKENNING", "SNELTOETSEN", "ALGEMEEN"} <= titles
        assert not titles & {"AUDIO DEVICES", "SPEECH RECOGNITION", "HOTKEYS", "GENERAL"}
        for box in window.settings_page.findChildren(QGroupBox):
            assert box.layoutDirection() == Qt.LeftToRight

    def test_rtl_sidebar_property_and_theme_rules(self, window, ctx, fake_hotkeys, qapp):
        from PySide6.QtCore import Qt

        from havoc.gui import theme
        from havoc.i18n_qt import apply_language_ui

        set_language("ar")
        apply_language_ui(qapp, window)
        window.retranslate()
        qapp.processEvents()
        assert window.layoutDirection() == Qt.RightToLeft
        assert window.sidebar.property("rtl") == "true"
        assert '[rtl="true"]' in theme.QSS
        assert "Sidebar[rtl=\"true\"]" in theme.QSS
        # All list widgets follow the mirrored border styling.
        from PySide6.QtWidgets import QListWidget

        for lst in window.findChildren(QListWidget):
            assert lst.property("rtl") == "true"

    def test_new_group_titles_exist_in_all_main_languages(self):
        main = ("nl", "fr", "de", "es", "it", "pt", "pl", "tr", "ru", "ar", "ja", "ko", "zh_hans", "zh_hant")
        for lang in main:
            table = TRANSLATIONS[lang]
            for key in ("AUDIO DEVICES", "SPEECH RECOGNITION"):
                assert table[key] != key, (lang, key)
            for key in ("GENERAL", "HOTKEYS"):
                assert table[key].strip(), (lang, key)

    @pytest.mark.parametrize("lang,key,expected", [
        ("nl", "Use free key", "Vrije toets gebruiken"),
        ("nl", "Gain", "Versterking"),
        ("fr", "Gain", "Gain"),
        ("fr", "Cooldown", "Délai"),
        ("de", "Manual", "Manuell"),
        ("de", "Quit Havoc", "Havoc beenden"),
        ("es", "No trigger words", "Sin palabras de activación"),
        ("es", "Play", "Reproducir"),
        ("it", "Clear", "Cancella"),
        ("it", "Play", "Riproduci"),
        ("it", "⛔ PANIC MUTE", "⛔ MUTE EMERGENZA"),
        ("pt", "Clear", "Limpar"),
        ("pt", "Tray", "Área de notificação"),
        ("pl", "Play", "Odtwórz"),
        ("pl", "Speech", "Mowa"),
        ("tr", "Cooldown", "Bekleme süresi"),
        ("tr", "Soundboard", "Ses panosu"),
        ("ru", "Clear", "Очистить"),
        ("ru", "Play", "Воспроизвести"),
        ("ru", "Tray", "Системный трей"),
        ("ar", "Audio", "الصوت"),
        ("ar", "Speech", "الكلام"),
        ("ar", "Tray", "شريط النظام"),
        ("ja", "Play", "再生"),
        ("ja", "taken", "使用中"),
        ("ja", "on", "オン"),
        ("ko", "Clear", "지우기"),
        ("ko", "Tray", "트레이"),
        ("ko", "Speech", "음성"),
        ("zh_hans", "Speech", "语音"),
        ("zh_hans", "taken", "已占用"),
        ("zh_hans", "Cooldown", "冷却时间"),
        ("zh_hant", "Data folder", "資料夾"),
        ("zh_hant", "Cooldown", "冷卻時間"),
        ("zh_hant", "off", "關閉"),
    ])
    def test_reviewed_translations(self, lang, key, expected):
        assert TRANSLATIONS[lang][key] == expected

    def test_no_machine_literal_regressions_in_main_languages(self):
        bad = {
            ("it", "Clear"): "Chiaro",
            ("pt", "Clear"): "Claro",
            ("pl", "Clear"): "Jasne",
            ("ru", "Clear"): "Прозрачный",
            ("ar", "Clear"): "واضح",
            ("ko", "Clear"): "분명한",
            ("it", "Play"): "Giocare",
            ("pt", "Play"): "Brincadeira",
            ("pl", "Play"): "Grać",
            ("ru", "Play"): "Играть",
            ("ar", "Play"): "يلعب",
            ("ja", "Play"): "遊ぶ",
            ("ko", "Play"): "놀다",
            ("de", "Manual"): "Handbuch",
            ("pl", "Manual"): "Podręcznik",
            ("ru", "Manual"): "Руководство",
            ("ar", "Audio"): "صوتي",
            ("ar", "Cooldown"): "ترطيب",
            ("tr", "Cooldown"): "Sakin ol",
            ("ru", "Re-download model"): "Модель повторной загрузки",
            ("zh_hant", "Data folder"): "資料資料夾",
            ("ja", "taken"): "撮影済み",
            ("ko", "Tray"): "쟁반",
            ("ar", "Tray"): "صينية",
            ("ko", "HAVOC FREE · HAVOC PRO"): "해복 프리 · 해복 프로",
        }
        for (lang, key), wrong in bad.items():
            assert TRANSLATIONS[lang][key] != wrong, (lang, key)


class TestInstaller:
    @pytest.fixture(scope="class")
    def iss(self):
        return (REPO / "installer" / "havoc.iss").read_text(encoding="utf-8")

    def _section(self, iss, name):
        start = iss.index(f"[{name}]\n") + len(f"[{name}]\n")
        end = iss.find("\n[", start)
        return iss[start:] if end < 0 else iss[start:end]

    def test_installer_has_39_languages(self, iss):
        langs = self._section(iss, "Languages")
        entries = re.findall(r'^Name: "([^"]+)"; MessagesFile: "([^"]+)"', langs, re.M)
        codes = [e[0] for e in entries]
        assert len(entries) == 39
        assert set(codes) == set(LANGUAGES)
        assert "ShowLanguageDialog=auto" in iss
        assert "WizardStyle=modern dynamic" in iss

    def test_hindi_uses_english_wizard_with_hindi_options(self, iss):
        langs = self._section(iss, "Languages")
        assert 'Name: "hi"; MessagesFile: "compiler:Default.isl,Languages\\Hindi.isl"' in langs
        hindi = (REPO / "installer" / "Languages" / "Hindi.isl").read_bytes()
        assert b"$0439" in hindi
        assert b"[Messages]" not in hindi
        assert b"compiler:Default.isl" not in hindi

    def test_language_files_present_and_notice(self, iss):
        lang_dir = REPO / "installer" / "Languages"
        files = sorted(p.name for p in lang_dir.glob("*.isl"))
        assert len(files) == 38  # en uses compiler:Default.isl, Hindi.isl is Hindi's extra file
        for lang in LANGUAGES:
            if lang == "en":
                continue
            name = "Hindi.isl" if lang == "hi" else f"{lang}.isl"
            assert (lang_dir / name).is_file(), name
        assert (lang_dir / "NOTICE.txt").is_file()
        notice = (lang_dir / "NOTICE.txt").read_text(encoding="utf-8")
        assert "Inno Setup License" in notice

    def test_rtl_language_files_mark_right_to_left(self):
        for code in RTL_LANGUAGES:
            text = (REPO / "installer" / "Languages" / f"{code}.isl").read_text(encoding="utf-8", errors="replace")
            assert re.search(r"RightToLeft=yes", text), code

    def test_custom_messages_cover_all_languages(self, iss):
        custom = self._section(iss, "CustomMessages")
        lines = [l for l in custom.splitlines() if l.strip() and not l.startswith(";")]
        expected = ["UninstallShortcut", "TaskVBCable", "TaskAudioDevice", "StatusWritePermissions"]
        values = {}
        for line in lines:
            key, _, value = line.partition("=")
            values[key] = value
        for key in expected:
            assert key in values, key
        for lang in LANGUAGES:
            if lang == "en":
                continue
            for key in expected:
                assert f"{lang}.{key}" in values, (lang, key)
                assert values[f"{lang}.{key}"].strip(), (lang, key)
        assert not any("Havoc Pro" in line for line in lines)
        assert "{cm:UninstallShortcut}" in iss
        assert "{cm:TaskVBCable}" in iss
        assert "{cm:TaskAudioDevice}" in iss
        assert "{cm:StatusWritePermissions}" in iss
        assert '{cm:LaunchProgram,Havoc}' in iss

    def test_fixed_main_installer_messages(self, iss):
        assert "nl.UninstallShortcut=Havoc verwijderen" in iss
        assert "de.UninstallShortcut=Havoc deinstallieren" in iss
        assert "ko.UninstallShortcut=Havoc 제거" in iss
        assert "資料資料夾" not in iss

    def test_public_repo_has_no_private_references(self):
        banned = ("havoc-pro-1.2", "HVPRO1-", "stripe.com", "STRIPE_SECRET")
        for path in REPO.rglob("*"):
            if not path.is_file() or any(part in (".venv", ".git", "data", "dist", "build", "__pycache__") for part in path.parts):
                continue
            if path.suffix.lower() in (".png", ".gif", ".ico", ".jpg", ".woff", ".zip", ".wav", ".exe", ".pyc", ".bin", ".fst", ".mdl", ".int"):
                continue
            if path == Path(__file__).resolve():
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for needle in banned:
                assert needle.lower() not in text.lower(), (path, needle)
