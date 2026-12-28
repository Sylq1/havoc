# Changelog

All notable changes to Havoc are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- README **Updates** section directly under the header: newest-first list from 1.2.0
  back to 1.0.0 with version, date and one short line per change, linking to
  CHANGELOG.md for full details.
- The same update list in the app: **Settings → UPDATES** and the update dialog show
  the recent updates list (`havoc/update_history.py`); new UI text "Recent updates" in
  all 39 languages.
- Version-specific "What's new" notes on the GitHub Releases page for v1.2.0, v1.1.2,
  v1.1.1, v1.1.0 and v1.0.0 with the same points as the list.
- Tests: README Updates section matches the in-app history, local links/images/anchors
  resolve, Settings and the update dialog show the list, and the new translation exists
  in all 39 languages.

## [1.2.0] - 2026-12-28

### Added

- **Automatic updates in the free edition** (no account, no license, no Pro code):
  Havoc checks the latest release of `Sylq1/havoc` through
  `https://api.github.com/repos/Sylq1/havoc/releases/latest` at startup, every hour in
  the background (re-checks are throttled to once per 6 hours) and when Settings opens.
  A newer release is downloaded over HTTPS from
  `https://github.com/Sylq1/havoc/releases/download/<tag>/<asset>`:
  `Havoc-Setup-<version>.exe` for an installed copy, or
  `Havoc-<version>-portable.zip` for a portable copy (unpacks `Havoc.exe`). The file's
  SHA-256 and size are checked against the release asset `digest` (`sha256:`); the URL
  must be an HTTPS asset of `Sylq1/havoc`, and drafts/pre-releases or assets without a
  digest are skipped. Installation runs through the external helper
  `havoc/update_helper.py` (PowerShell script): silently
  (`/SILENT /SUPPRESSMSGBOXES /NORESTART`) for the installer, or an atomic exe swap for
  portable. The old `Havoc.exe` is backed up; the new version confirms its start with a
  success marker, otherwise the helper restores the backup and restarts the previous
  version. Failures show a clear message in the update dialog, the app keeps running
  and a later check may try again. Settings, packs and hotkeys are kept.
- **Settings → UPDATES** group with the current version (`Havoc 1.2.0 Free`), a
  **Check for updates** button and status text; an update banner and dialog with the
  new version, changelog, download progress and **Later / Download & install**.
- New modules `havoc/updater.py`, `havoc/update_helper.py` and
  `havoc/gui/update_dialog.py`; wiring in `context.py`, `gui/app.py`,
  `gui/main_window.py` and `gui/settings_page.py`. 32 new UI strings in all 39
  languages.
- Tests: new `tests/test_updater.py` and `tests/test_update_ui.py` (79 tests) cover
  version comparison, newer/same/older/prerelease releases, installer vs portable asset,
  HTTPS and `Sylq1/havoc` URL validation, missing/invalid digests, throttling and force,
  network errors with retry, SHA-256 and size mismatches (download, streaming, cached
  installer before install), a zip without `Havoc.exe`, helper success/failure/rollback
  for installer and portable modes, pending/success markers, keeping `settings.json`
  plus pack edits (hotkey, volume trim, cooldown, enabled) across updates, the Settings
  button/version/status texts, automatic install, dialog error + retry, language
  switching and the installer's `onlyifdoesntexist` flags.

### Changed

- Version bump to 1.2.0.
- New dark neon Voicemod-style look shared with the free edition: large microphone
  hero with live waveform, neon soundboard cards, refreshed sidebar/top bar and
  regenerated screenshots, banner and demo GIF.
- Cleaned up leftover Pro references from `havoc/gui/theme.py` and
  `havoc/gui/icon.py` (unused Pro-style tokens and icons removed).
- Installer: existing pack files and the Vosk model are installed with
  `onlyifdoesntexist`, so an update never overwrites the user's `pack.json` edits
  (hotkeys, volume trim, cooldown, enabled) or the speech model; `settings.json` is not
  part of the installer.

### Fixed

- **Full-quality playback of the 32 original MP3s (no UI changes)**
  - **Cause:** the 32 owner-supplied MP3s sounded bitcrushed/toy-like because
    `scripts/generate_default_sounds.py` decoded each original, resampled it to
    48 kHz, trimmed silence, removed DC, normalised RMS with a soft-knee limiter,
    added 6 ms fades and re-encoded it with libsndfile (`compression_level=0.3`).
    0 of 32 shipped pack files were byte-identical to the originals; 18 of 32 had
    a lower bitrate, 6 were soft-limited, audible tails were cut (`slide-up`
    5.305 s → 1.510 s; `shield-block` 0.837 s → 0.300 s) and aligned SNR fell to
    14.5 dB (`cymbal-crash`). Playback decoding and the Vosk 16 kHz path were not
    the cause: Vosk only receives the voice downmix, and the mixer was bit-exact
    once it got the degraded pack files.
  - **Fix:** all 32 pack files are now byte-for-byte copies of the owner MP3s in
    `data/owner_sounds/` (SHA-256 checked, 2,716,656 bytes total) with native
    sample rates (44.1/48 kHz plus 22.05/24/32 kHz) and mono/stereo preserved.
    `ClipCache.load` resamples to 48 kHz only when needed and applies ONE constant
    linear gain (`normalize_for_playback`: -18 dBFS RMS target capped below
    -1 dBFS peak); no trim, fade, DC removal, limiter or re-encode. The mixer
    output ceiling is linear block scaling instead of tanh waveshaping; the Vosk
    16 kHz feed remains voice-only.
  - **Tests:** `tests/test_playback_fidelity.py` proves the played data equals
    the decoded original (resampled only when needed) times one scalar gain for
    all 32 sounds through `ClipCache`, mixer and engine, with the Vosk 16 kHz
    callback active. `tests/test_default_library.py` checks byte-identical
    originals, native formats and metadata.
  - **Build/docs:** `scripts/build_release.ps1`, `scripts/smoke_test_exe.ps1` and
    `installer/havoc.iss` check/install 32 MP3s and 0 WAVs; README,
    THIRD-PARTY.md, LICENSE, CONTRIBUTING.md and `docs/BRAIN_APPEND.md` describe
    the originals and the fix.
- **First start and settings loading no longer crash on errors:** `havoc/paths.py`
  and `havoc/config.py` handle missing, unreadable or invalid data folders and
  `settings.json` files without crashing, falling back to defaults and
  `%APPDATA%\Havoc` where needed; covered by `tests/test_bootstrap_robustness.py`.

## [1.1.2] - 2026-12-22

### Fixed

- Sound editor no longer clips at the minimum window width and in long or RTL
  languages on Windows: long form rows wrap, the hotkey controls stack cleanly and the
  enabled toggle wraps its label. A regression test covers Russian, Greek, Hindi,
  French, Polish, German, Arabic and Hebrew at 1060×749.
- Cleaned up machine translations across the 39 UI languages for visible labels such as
  "Use free key", "Soundboard", "Clear", "Save changes", "Revert", "Cooldown",
  "Volume trim" and "Panic mute" (including Greek, Hebrew, Hindi, Portuguese and Thai).
- Windows UI screenshot capture no longer writes debug files; the layout check reports
  0 issues across 19 languages × 11 screens (209 PNG screenshots).

### Changed

- The Windows installer screenshot helper waits for the setup log success line instead
  of polling window classes, so multilingual capture runs finish within the CI timeout.
- Version bump to 1.1.2.

### Verified

- Windows CI functional check: the UI language follows Windows, switches live between
  English, Dutch and Arabic (RTL), stays after a restart and falls back to English for
  unknown languages.
- Release v1.1.2 uses the same six asset names as v1.1.1.

## [1.1.1] - 2026-12-22

### Added

- **39 UI languages** in the free app: English, Nederlands, Français, Deutsch, Español,
  Italiano, Português, Português (Brasil), Polski, Čeština, Slovenčina, Magyar, Română,
  Български, Ελληνικά, Hrvatski, Српски, Slovenščina, Svenska, Dansk, Norsk, Suomi, Eesti,
  Latviešu, Lietuvių, Українська, Русский, Türkçe, العربية, עברית, हिन्दी, Bahasa Indonesia,
  Bahasa Melayu, ไทย, Tiếng Việt, 日本語, 한국어, 简体中文 and 繁體中文.
- Complete translated UI: menus, buttons, tooltips, Settings, dialogs, error messages,
  tray menu, hotkey and trigger screens, dashboard, sound and pack editors, and the Vosk
  model language name. The offline Vosk model stays US-English (English trigger words).
- Interface language setting in **Settings → General → Interface language**: *Automatic
  (system language)* follows Windows, or pick any of the 39 languages. The choice is saved
  in `settings.json` and applies live without restart.
- Missing, empty or whitespace-only translations fall back to the English source text.
- Right-to-left layout for Arabic and Hebrew; Windows font fallback for CJK, Devanagari,
  Thai, Cyrillic, Greek, Arabic, Hebrew and Latin text without bundling fonts.
- **Installer in 39 languages** with automatic Windows language selection
  (`ShowLanguageDialog=auto`), translated shortcut, uninstall and VB-Cable task labels in
  all 39 languages. Hindi uses the English wizard messages with Hindi option labels.
  Inno Setup language files are unmodified copies from `jrsoftware/issrc` (Inno Setup
  license); see `installer/Languages/NOTICE.txt`.
- `tests/test_i18n.py`: checks 39 languages, identical key counts, no missing or empty
  values, placeholder consistency, code-key coverage, English fallback, language
  detection (locale environment and Windows LANGIDs), RTL, font fallback, Settings
  persistence, live language switching and installer language coverage.

### Changed

- Version bump to 1.1.1.
- README, THIRD-PARTY.md and docs/BRAIN_APPEND.md document the language support and
  installer language licences.

## [1.1.0] - 2026-12-22

Slimmed-down free edition. The built-in library and core soundboard stay; features that
belong in the separate paid Havoc Pro edition were removed from this public repository.
No Pro code, license keys or payment code is included here.

### Removed from the free edition

- **Add your own sounds:** the **＋ Add sounds** button, drag-and-drop of audio files,
  the MP3/WAV/OGG/FLAC import pipeline and the file-normalisation import functions.
- **Custom packs:** creating, editing and deleting packs and importing/exporting `.zip`
  packs. The Packs page is now a read-only overview of the four built-in packs where you
  pick the one active pack. One pack is active at a time.
- **Sound editor extras:** editing display titles, trigger words (add/remove/suggest),
  partial/final speech matching, the overlap rule selector, the per-sound scream flag and
  deleting sounds. The editor keeps hotkey (with free-key helper and conflict warnings),
  volume trim, cooldown and the enabled toggle. The fixed built-in trigger preset is shown
  read-only.
- **Advanced tuning in Settings:** high-pass, noise reduction, noise gate, voice gain and
  block-size controls; dynamic volume matching tuning; global cooldown; scream trigger
  tuning; and choosing a custom Vosk model folder. These run with built-in studio presets.
- Associated code, GUI widgets, theme styles and tests. README, CONTRIBUTING, SECURITY,
  THIRD-PARTY, screenshots, banner and social preview were updated to match the free
  edition.

### Added

- A short note in the app, README and release notes that a separate paid **Havoc Pro**
  edition is in development with your own sounds, custom packs, multiple active packs,
  a full trigger editor and advanced audio/trigger tuning.
- Updated sound editor with read-only built-in preset details.
- Version bump to 1.1.0.

### Kept in the free edition

- 32 original sounds in 4 packs (Arcade Classics, Boss Battle, Cartoon Chaos,
  Internet Brainrot), one active pack at a time.
- Voice triggers, scream/loudness trigger, editable hotkeys with conflict memory, volume
  trim and cooldown per sound, test-play.
- Audio chain with fixed studio presets, monitor output, live dashboard (meters,
  transcript, recent triggers with replay/undo), panic mute, system tray and offline Vosk
  speech recognition.

## [1.0.0] - 2026-12-21

First public release.

### Added

- Local Windows soundboard that mixes sounds into your microphone through VB-Cable's
  `CABLE Input`, with the clean voice mix and an optional headphone monitor.
- Audio chain: microphone picker, high-pass filter, spectral noise reduction, noise gate,
  voice gain, 5 ms processing blocks and a soft limiter at -1 dBFS.
- Triggers: offline English speech recognition with Vosk (partial and full matches),
  adjustable scream/loudness trigger, global hotkeys with conflict memory, click-to-play.
- Dynamic volume matching, per-sound cooldown, global cooldown and overlap rules
  (ignore / cut / stack).
- Soundboard, sounds & triggers editor, pack manager (create, edit, export/import `.zip`),
  live dashboard (dB meters, transcript, recent triggers with replay/undo), settings page
  and system tray.
- 32 original default sounds in 4 packs (Arcade Classics, Boss Battle, Cartoon Chaos,
  Internet Brainrot), synthesised by `scripts/generate_default_sounds.py`.
- Add your own MP3 / WAV / OGG / FLAC files via **Add sounds** or drag-and-drop.
- Panic mute (default `Ctrl+Alt+M`) with a top-bar button and tray action.
- One-file Windows EXE build (`build_exe.bat`, `havoc.spec`) and source launcher
  (`start_havoc.bat`).
- Inno Setup installer (`installer/havoc.iss`) and GitHub Actions workflow
  (`.github/workflows/build-release.yml`) that build, test, smoke-test and publish
  `Havoc.exe`, `Havoc-Setup-<version>.exe`, the portable ZIP, license bundle and data
  archives. The installer offers to download and run the official, unmodified VB-Cable
  package from vb-audio.com when VB-Cable is missing, with the origin and donationware
  notice shown before and after setup; nothing is bundled.
- Documentation: README with real UI screenshots and demo GIF, CONTRIBUTING.md,
  SECURITY.md, CHANGELOG.md, THIRD-PARTY.md including third-party notices and research.
- MIT license for Havoc's own code and the generated default sounds; third-party license
  texts in `licenses/`.

### Changed (legal cleanup before going public)

- Replaced the build-time MyInstants download of 119 clips with an original, code-generated
  default library. The pinned MyInstants catalogue, bulk downloader and in-app MyInstants
  browser were removed because of the MyInstants Terms of Use and the copyright status of
  user-uploaded clips (details in THIRD-PARTY.md).
- VB-Cable is not bundled; users install it from the official vb-audio.com page.
- Screenshots and demo GIF are rendered from the real PySide6 UI by
  `scripts/make_showcase.py`.
- Removed personal paths, usernames and email addresses from files and git history.
- Fixed the latency value shown on the live dashboard (the denoiser delay was counted
  twice: 20 ms instead of the real 15 ms).
- Dark theme now also covers scroll-area viewports and dialogs.
- Settings default active pack is now `arcade-classics`.
