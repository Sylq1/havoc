# Brain append — Havoc notes

Append-only notes for Dirk's AI knowledge vault. The vault path
(`C:\Users\Yesse\Documents\AI knowledge\AI knowledge\Dirk\Index.md`) is not
reachable from the cloud VM, so this file keeps the Havoc notes in the public
repository instead.

## 2026-12-22 — Free edition v1.1.1: 39 UI languages

- **Scope:** public free Havoc (`Sylq1/havoc`, MIT) now ships the same 39 UI
  languages as the paid app: EN, NL, FR, DE, ES, IT, PT, PT-BR, PL, CS, SK, HU,
  RO, BG, EL, HR, SR, SL, SV, DA, NO, FI, ET, LV, LT, UK, RU, TR, AR, HE, HI,
  ID, MS, TH, VI, JA, KO, ZH-Hans, ZH-Hant. The free catalogue contains **305
  keys per language** (224 shared keys reused from the existing translation
  tables + 81 free-edition-specific keys); no Pro-only screens (licences,
  auto-update, profiles, soundboard) are included.
- **Vault check:** `C:\Users\Yesse\Documents\AI knowledge\AI knowledge\Dirk\Index.md`
  cannot be read from the cloud VM, and the Google Drive search for a matching
  "Dirk"/"AI knowledge"/"Havoc" file returned nothing. Work continued with the
  repository docs (README, CHANGELOG, THIRD-PARTY) and this note.
- **App i18n:**
  - `havoc/i18n.py`: pure-Python `tr()`, `set_language()`,
    `resolve_language()`, `detect_system_language()`, `is_rtl()`,
    `font_families_for_language()`, `reverse_lookup()`. Missing, empty or
    whitespace-only values fall back to the English source text.
  - `havoc/i18n_qt.py`: Qt helpers (`trw`, `apply_language_ui`,
    `retranslate_root`) with live retranslation and RTL layout direction.
  - `havoc/i18n_data.py`: 39 × 305-key catalogues (English is the source).
  - Language follows Windows by default (`Settings.ui_language = "auto"`);
    Settings → General → Interface language offers Automatic + all 39
    languages. The choice is saved in `settings.json` and applies live via the
    context `language` event.
  - All UI text is translated: menus, buttons, tooltips, Settings, dialogs,
    tray menu, hotkey/trigger screens, dashboard, sound and pack editors and
    error messages. The Vosk model language name ("English") is translated;
    the offline Vosk model stays US-English (English trigger words).
  - RTL: Arabic and Hebrew switch layout direction. Windows font fallback:
    Segoe UI, Nirmala UI (Devanagari), Leelawadee UI (Thai), Yu Gothic UI
    (Japanese), Malgun Gothic (Korean), Microsoft YaHei UI (Simplified
    Chinese), Microsoft JhengHei UI (Traditional Chinese), Tahoma/Arial
    (Arabic, Hebrew, Cyrillic, Greek). No fonts are bundled.
- **Installer:** 39 languages, automatic Windows language selection
  (`WizardStyle=modern dynamic`, `ShowLanguageDialog=auto`), 4 translated
  custom messages per language (uninstall shortcut, VB-Cable task, audio
  device group, write-permissions status). Inno Setup `.isl` files are
  unmodified copies from `jrsoftware/issrc` (37 files plus a minimal
  `Hindi.isl`); Hindi uses `compiler:Default.isl` + `Languages\Hindi.isl`
  (English wizard messages + Hindi option labels). `NOTICE.txt` keeps the
  Inno Setup licence notice.
- **Tests:** added `tests/test_i18n.py` covering 39 languages, equal key
  counts, no missing/empty values, placeholder consistency, code-key
  coverage, English fallback, locale/Windows LANGID detection, RTL, font
  fallback, Settings persistence, live language switching and the installer
  language files. Full suite in the Linux sandbox: **531 passed, 3 skipped**
  (skips need the downloaded Vosk model or a real PortAudio device).
- **Public repository hygiene:** no private-repo URL, no Stripe code or
  licence keys; MIT stays unchanged. Release v1.1.1 uses the same asset
  names as v1.1.0: `Havoc-Setup-1.1.1.exe`, `Havoc-1.1.1-portable.zip`,
  `havoc-licenses.zip`, `havoc-data-packs.zip`, `havoc-icons.zip`,
  `vosk-model-small-en-us-0.15.zip`.
