# Changelog

All notable changes to Havoc are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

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
