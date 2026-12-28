<div align="center">
  <img src="assets/banner.png" alt="Havoc — live meme soundboard for your microphone" width="100%">
</div>

# Havoc

**A free, local soundboard for Windows that mixes sounds into your microphone.**

[![License: MIT](https://img.shields.io/badge/license-MIT-22d3ee.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg?logo=python&logoColor=white)](requirements.txt)
[![Platform: Windows 10/11](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6.svg?logo=windows&logoColor=white)](#requirements)
[![100% local](https://img.shields.io/badge/privacy-100%25%20local-34d399.svg)](#privacy)
[![Latest release](https://img.shields.io/badge/download-latest%20release-ff3d81.svg)](https://github.com/Sylq1/havoc/releases/latest)

[**⬇ Download the latest release**](https://github.com/Sylq1/havoc/releases/latest) ·
[Report a bug](https://github.com/Sylq1/havoc/issues) ·
[Contributing](CONTRIBUTING.md) ·
[Third-party notices](THIRD-PARTY.md) ·
[Changelog](CHANGELOG.md)

</div>

## Updates

Newest first. Full details per version: [CHANGELOG.md](CHANGELOG.md).

- **1.2.0** — 2026-12-28
  - Automatic updates from GitHub Releases (HTTPS, SHA-256 check, rollback, settings kept).
  - New dark neon look with microphone hero and live waveform.
  - All 32 original MP3s play byte-for-byte at full quality.
  - First start and settings loading no longer crash; Pro leftovers removed.
- **1.1.2** — 2026-12-22
  - Sound editor no longer clips at small sizes or in right-to-left languages.
  - Cleaner translations in 39 languages for visible labels and buttons.
  - Windows layout check: 0 issues across 19 languages x 11 screens.
- **1.1.1** — 2026-12-22
  - 39 UI languages: English, Dutch, French, German, Spanish and 34 more.
  - Complete translated app and installer, with a 39-language setup wizard.
  - Interface language setting, live switching, English fallback and RTL layout.
- **1.1.0** — 2026-12-22
  - Slimmer free edition: own sounds, custom packs and advanced tuning moved to planned Havoc Pro.
  - Sound editor keeps hotkey, volume trim, cooldown and on/off; presets are read-only.
  - Clear Havoc Pro note in the app and docs; one active built-in pack at a time.
- **1.0.0** — 2026-12-21
  - First public release: local Windows soundboard through VB-Cable with headphone monitor.
  - 32 original sounds in 4 packs, voice and scream triggers, hotkeys and volume matching.
  - Live dashboard, panic mute, system tray, one-file EXE and Inno Setup installer.

Havoc sits between your real microphone and a virtual cable. It cleans up your voice,
sends it to the virtual microphone **`CABLE Input`** (VB-Cable), listens offline for
English trigger words, loud screams and global hotkeys, and mixes sounds over your voice
at a matched volume. You can hear everything on your headphones with the monitor output.

This is **Havoc Free 1.2.0**: 32 owner-supplied original sounds in 4 built-in packs, one
active pack at a time, with editable hotkeys, volume trim, cooldown and on/off per sound, in **39 UI
languages**. It runs **fully
locally** and free of charge: Python + PySide6, `sounddevice` + NumPy + SciPy for audio,
and Vosk (small English model) for offline speech recognition. No accounts, no cloud, no
telemetry. Installed copies update themselves automatically from this repository's
GitHub Releases — see [Automatic updates](#automatic-updates).

> **Havoc Pro is coming.** A separate paid Havoc Pro edition is in development. Its
> planned extras are your own sounds (MP3 / WAV / OGG / FLAC, drag-and-drop), custom
> packs (create, edit, import/export), multiple active packs at once, editable trigger
> words and per-sound trigger settings, and full audio and trigger tuning. Havoc Free
> stays free under the MIT license. This public repository contains only the free
> edition — no Pro code, no license keys, no payment code.

![Havoc soundboard](assets/screenshots/soundboard.png)

| Microphone live | Microphone in use |
| --- | --- |
| ![Havoc soundboard with the microphone live and a playing sound](assets/screenshots/soundboard-live.png) | ![Microphone button in use with live waveform](assets/screenshots/microfoon-in-gebruik.png) |

## Highlights

| Live Dashboard | Sounds editor |
| --- | --- |
| ![Dashboard with dB meters, transcript and recent triggers](assets/screenshots/dashboard.png) | ![Sound editor with hotkey, volume trim, cooldown and built-in preset](assets/screenshots/editor.png) |
| **Packs** | **Settings** |
| ![Packs overview with the four built-in packs](assets/screenshots/packs.png) | ![Settings page with audio devices, speech recognition and hotkeys](assets/screenshots/settings.png) |

![Switching packs in the Havoc soundboard](assets/demo.gif)

## Features (free edition)

- **Audio chain**: selectable microphone, built-in voice cleanup with fixed studio presets
  (high-pass filter at 80 Hz, spectral noise reduction, noise gate, 0 dB voice gain).
  Primary output to `CABLE Input` (clean voice + sound) and an optional headphone monitor
  with its own on/off toggle and volume slider.
- **Low latency**: the engine processes 5 ms blocks. Voice pass-through is about 15 ms
  with the denoiser on (10 ms with it off), plus your audio devices' own latency.
- **Volume matching**: measures your voice level at the moment of the trigger and scales
  the sound to it, plus a per-sound volume trim you can edit in the sound editor. A
  transparent output ceiling at -1 dBFS scales a block linearly when needed instead of
  waveshaping it.
- **Built-in playback rules**: every sound has a fixed overlap rule from its pack, a
  per-sound cooldown (editable) and there is a global cooldown of 0.35 s.
- **32 owner-supplied original sounds in 4 packs**: *Arcade Classics*, *Boss Battle*,
  *Cartoon Chaos* and *Internet Brainrot* (8 sounds each). The app owner (Dirk) supplied
  his own high-quality MP3s for Havoc with permission; every pack file is a byte-for-byte
  copy of `data/owner_sounds/<id>.mp3` — no third-party clips, no WAV sounds, MIT
  licensed. **One pack is active at a time**; switch packs in the Soundboard or on the
  Packs page.
- **Triggers**: each built-in sound has fixed English trigger words (shown read-only in
  the editor). Each pack has one sound with the scream / loudness trigger enabled. Both
  run with built-in presets. Hotkeys, clicks and the sound editor work in any language.
- **Hotkeys**: every sound has its own free hotkey per pack (pool of 140 keys, 36 per
  pack). Click the hotkey field in the editor and press a key combination, or press
  *Use free key*. Havoc remembers hotkeys that another app or game has claimed and
  suggests free alternatives.
- **Panic mute**: default `Ctrl+Alt+M`, changeable in Settings. Uses the Windows global
  hotkey API, so it also works in full-screen games. A big panic button in the top bar
  does the same.
- **Sound editor**: pick a sound to edit its hotkey, volume trim, cooldown and
  enabled/disabled state. The fixed trigger preset (trigger words, partial/final
  matching, overlap rule, scream flag) and audio details are shown read-only. Search
  sounds and test-play them.
- **Packs page**: overview of the four built-in packs with details; choose the one active
  pack. Creating, editing, importing and exporting packs is not part of the free edition.
- **Live dashboard**: input, voice and output dB meters, scrolling transcript, and a
  *Recent Triggers* log with Replay (ignores cooldowns) and Undo (stops the sound and
  marks the entry as undone).
- **System tray**: minimising/closing can send Havoc to the tray; the tray menu has Show,
  Panic mute and Quit.
- **Automatic updates**: Havoc checks the latest release of `Sylq1/havoc` on GitHub at
  startup, every few hours and when Settings opens. A newer version is downloaded over
  HTTPS, verified against the release asset's SHA-256 digest, installed silently and
  Havoc restarts automatically; settings, packs and hotkeys are kept. If an update fails,
  Havoc rolls back to the previous version and keeps working. **Settings → UPDATES**
  shows the current version and has a **Check for updates** button. No account, no
  license, no telemetry.
- **39 UI languages, works worldwide**: the whole interface follows Windows or your
  choice in Settings, with right-to-left layout for Arabic and Hebrew, Windows font
  fallback for every script, and English fallback for missing translations. No region
  locks, no account. The only internet use is the automatic update check and optional
  downloads (GitHub releases, Vosk model); speech recognition stays offline.

## Automatic updates

Havoc Free updates itself on every PC where it is installed, the same way for everyone.
No account, license key or Pro component is involved.

- **When it checks:** at startup, every hour in the background (a successful check is
  reused for 6 hours) and when **Settings** opens. The check asks the public GitHub API
  `https://api.github.com/repos/Sylq1/havoc/releases/latest` over HTTPS; no personal
  data, token or identifier is sent. **Settings → UPDATES** shows the current version,
  the recent updates list and a **Check for updates** button that checks immediately.
- **Which file it takes:** for an installed copy the asset `Havoc-Setup-<version>.exe`;
  for a portable copy (`Havoc.exe` without `unins000.exe`) the asset
  `Havoc-<version>-portable.zip`, from which `Havoc.exe` is unpacked. Only HTTPS URLs on
  `github.com/Sylq1/havoc/releases/download/<tag>/` are accepted; drafts and
  pre-releases are ignored, and a release without a `sha256:` digest for the asset is
  not installed automatically.
- **Verification and install:** the downloaded file is hashed with SHA-256 and compared
  with the release asset's digest (and its size). Only then does
  `havoc/update_helper.py` take over: an installed copy runs
  `Havoc-Setup-<version>.exe /SILENT /SUPPRESSMSGBOXES /NORESTART`; a portable copy
  atomically replaces `Havoc.exe` from the unpacked replacement. A backup of the old
  `Havoc.exe` is kept, Havoc restarts, and the new version confirms its start; if the
  installer fails or the new version does not come up, the helper restores the backup
  and starts the previous version again with a clear message.
- **What is kept:** `settings.json` (all settings, panic hotkey, taken-hotkey memory),
  your edits to built-in packs (hotkeys, volume trim, cooldown, enabled state) and the
  installed Vosk model. The installer never overwrites existing pack files or the model
  (`onlyifdoesntexist`) and does not contain `settings.json`.
- **If an update fails:** the update dialog shows the reason (offline, HTTP error,
  SHA-256 mismatch, installer error, missing permissions), the app keeps running and a
  later check may try again. Nothing is half-installed: the old version either never left
  or is restored from the backup.
- **First update from 1.1.2:** version 1.1.2 has no updater yet, so install 1.2.0 once by
  hand from the Releases page. Every later release reaches 1.2.0+ copies automatically.

## Sound fidelity in 1.2.0 (byte-for-byte originals)

Dirk's 32 original MP3s sounded bitcrushed/toy-like in the app. The cause was not the
16 kHz Vosk path or the mixer: the generator decoded, resampled, trimmed, faded,
soft-limited and re-encoded every original with libsndfile. None of the 32 shipped files
was byte-identical to its original; 18 had a lower bitrate, 6 were soft-limited, audible
tails were cut and aligned SNR fell to 14.5 dB (`cymbal-crash`).

- **Fix:** `scripts/generate_default_sounds.py` now copies the owner MP3s from
  `data/owner_sounds/` byte-for-byte (SHA-256 checked) and only measures metadata for
  `pack.json`. Native sample rates (44.1/48 kHz plus 22.05/24/32 kHz files) and
  mono/stereo are preserved; total size is 2,716,656 bytes. Playback in `ClipCache.load`
  resamples to 48 kHz only when needed and applies ONE constant linear gain (RMS target
  -18 dBFS, capped below -1 dBFS peak); the mixer output ceiling is linear block scaling
  instead of tanh waveshaping. Vosk still receives only its own 16 kHz voice downmix.
- **Tests:** new `tests/test_playback_fidelity.py` proves the played data equals the
  decoded original (resampled only when needed) times one scalar gain for all 32 sounds
  through `ClipCache`, the mixer and the engine, with the Vosk 16 kHz feed active.
  `tests/test_default_library.py` checks byte-identical originals, native formats and
  metadata. The UI is unchanged.

## Languages

Havoc Free is translated into **39 UI languages**: English, Nederlands, Français, Deutsch,
Español, Italiano, Português, Português (Brasil), Polski, Čeština, Slovenčina, Magyar,
Română, Български, Ελληνικά, Hrvatski, Српски, Slovenščina, Svenska, Dansk, Norsk, Suomi,
Eesti, Latviešu, Lietuvių, Українська, Русский, Türkçe, العربية, עברית, हिन्दी, Bahasa
Indonesia, Bahasa Melayu, ไทย, Tiếng Việt, 日本語, 한국어, 简体中文 and 繁體中文.

- **Follows Windows, or pick manually.** The default is *Automatic (system language)*. In
  **Settings → General → Interface language** you can choose any of the 39 languages; the
  choice is saved in `settings.json` and applies immediately without restarting.
- **English fallback.** Missing or empty translations always fall back to the English
  source text, never to blank labels or key names.
- **Right-to-left.** Arabic and Hebrew switch the layout direction to right-to-left.
- **Windows font fallback.** No fonts are bundled: Windows fonts (Segoe UI, Nirmala UI,
  Leelawadee UI, Yu Gothic UI, Malgun Gothic, Microsoft YaHei UI, Microsoft JhengHei UI,
  Tahoma/Arial) cover Latin, Cyrillic, Greek, Arabic, Hebrew, Devanagari, Thai, Japanese,
  Korean and Chinese text.
- **What is translated.** Menus, buttons, tooltips, Settings, dialogs, error messages,
  the tray menu, hotkey and trigger screens, the sound and pack editors, the live
  dashboard and the Vosk model language name. The offline Vosk speech model itself stays
  US-English, so spoken trigger words are English in every UI language.
- **Installer in 39 languages.** The Setup wizard picks the Windows language
  automatically and can be changed on the language page. Shortcut, uninstall and
  VB-Cable task labels are translated in all 39 languages; Hindi uses the English wizard
  messages with Hindi option labels.

### Free edition vs. upcoming Havoc Pro

| Free 1.2.0 | Havoc Pro (coming soon, separate paid edition) |
| --- | --- |
| 32 built-in sounds in 4 packs | Add your own MP3 / WAV / OGG / FLAC sounds |
| One active pack at a time | Multiple active packs at once |
| Edit hotkey, volume trim, cooldown and on/off per sound | Edit trigger words, partial/final matching, overlap rules and the scream flag per sound |
| Fixed studio voice and trigger presets | Full audio-chain, volume-matching, cooldown and scream tuning |
| Built-in packs only | Create, edit, import and export your own packs |
| MIT licensed, free | Paid edition with these extras |

## Requirements

- Windows 10 or 11, 64-bit (Windows 10/11 ARM64 may work through x64 emulation, untested).
- [VB-Cable](https://vb-audio.com/Cable/) (free donationware) for the `CABLE Input` /
  `CABLE Output` virtual audio device. Havoc does not bundle it — install it from
  VB-Audio's official site, or let the Havoc installer download and start VB-Audio's
  official setup for you.
- Python 3.10 or newer, 64-bit — only needed to run from source or build the EXE.
- Internet access: downloading Python packages and the Vosk model (~40 MB) when building
  or when you press *Download model*, plus the automatic update check and update
  download from GitHub Releases. Speech recognition and everything else run offline.

## Download and install in 3 steps

1. **Download Havoc** from the [**Releases page**](https://github.com/Sylq1/havoc/releases/latest).
   The recommended download is **`Havoc-Setup-<version>.exe`**; `Havoc-<version>-portable.zip`
   (a single `Havoc.exe`) works without an installer. Neither file is code-signed, so Windows
   SmartScreen may warn you the first time: choose *More info → Run anyway*.
2. **Run the installer (or the portable EXE).** The installer copies `Havoc.exe`, the 4
   original sound packs, the Vosk speech model, the license texts and this README to
   `C:\Program Files\Havoc`, adds a Start Menu shortcut and can start Havoc right away.
   Installing over an existing version keeps `settings.json`, your pack edits and the Vosk
   model; Havoc 1.2.0 and later can also update themselves (see
   [Automatic updates](#automatic-updates)).
   - **VB-Cable** is installed for you when it is missing: the installer asks first, then
     downloads the official, unmodified VB-Cable package from
     [vb-audio.com](https://vb-audio.com/Cable/) (SHA-256 checked) and runs VB-Audio's own
     setup. VB-Cable is **donationware** from VB-Audio Software (origin
     [www.vb-cable.com](https://vb-cable.com/)) — Havoc does not bundle it; if you find it
     useful, please donate or buy a license from VB-Audio. Restart Windows once if the
     wizard asks for it. With the portable EXE or a source run, install VB-Cable yourself
     from <https://vb-audio.com/Cable/>.
3. **Route your audio** — in Havoc open **Settings**, pick your physical microphone and
   `CABLE Input` as primary output, choose your headphones as monitor, press **Save
   settings**, then **▶ Start audio**. In your game, Discord or chat app, select
   **`CABLE Output (VB-Audio Virtual Cable)`** as the microphone. Click a card or say
   *air horn*, *deep boom* or *game over* — and watch the Dashboard.

> Keep the monitor output on while testing so you can hear yourself and the sounds. Use
> headphones to avoid feedback through your speakers.

Each release also carries `Havoc-<version>-portable.zip`, `havoc-licenses.zip`,
`havoc-data-packs.zip` (the 32 byte-identical original MP3s), `vosk-model-small-en-us-0.15.zip` and
`havoc-icons.zip` for offline or manual installs.

## Run from source or build the EXE

### Automatic build on GitHub

Pushing a `v*` tag runs [`.github/workflows/build-release.yml`](.github/workflows/build-release.yml)
on `windows-latest`. It installs Python 3.12 and `requirements-dev.txt`, downloads the Vosk
model, copies the 32 original owner MP3s into the packs, runs the test suite, builds `dist\Havoc.exe`
with PyInstaller, smoke-tests it (`scripts/smoke_test_exe.ps1`), builds
`dist\installer\Havoc-Setup-<version>.exe` from `installer\havoc.iss`, installs it silently on
the runner (including the VB-Cable download from vb-audio.com), checks the installed files,
shortcuts, permissions and licenses, starts the installed app, tests the uninstaller, and
uploads the installer, portable ZIP, license bundle and data archives to the GitHub Release
for that tag. A manual *Run workflow* builds and tests the same way without publishing a
release.

### Local build

**One-click build on Windows:** double-click **`build_exe.bat`**. It finds 64-bit Python
3.10+, creates `.venv`, installs `requirements-dev.txt`, downloads the Vosk English model
into `data\models`, checks the default packs (copying the 32 original owner MP3s into
`data\packs` when missing), runs the test suite, draws the app icon and builds
**`dist\Havoc.exe`** with `havoc.spec` (one file, windowed, with icon).

The default sound packs and the Vosk model are embedded into the EXE when they exist in
`data\` at build time. On first launch they are copied to the data folder
(`C:\Program Files\Havoc`, or `%APPDATA%\Havoc` when that folder is not writable). No
installer is needed: copy `dist\Havoc.exe` anywhere and double-click it.

To build the installer locally, install [Inno Setup](https://jrsoftware.org/isdl.php) 6.3 or
newer and run this from the repository root after `build_exe.bat`:

```bat
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DAppVersion=1.2.0 installer\havoc.iss
```

**Run from source without building an EXE:**

```bat
build_exe.bat          rem once, to create .venv, the model and the default sounds
start_havoc.bat        rem starts Havoc with pythonw, no console window
```

Or manually from the repository root:

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe scripts\download_model.py
.venv\Scripts\python.exe scripts\generate_default_sounds.py
.venv\Scripts\python.exe run_havoc.py
```

`py -m havoc` works too. Command-line options:

| Option | Meaning |
| --- | --- |
| `--version` | Print the Havoc version and exit. |
| `--data-dir PATH` | Use `PATH` for settings, packs, sounds and logs (also `HAVOC_DATA_DIR`). |
| `--no-audio` | Start without opening audio devices (UI/testing). |
| `--minimized` | Start minimised in the system tray. |

## First run on your PC

1. Install VB-Cable from <https://vb-audio.com/Cable/>, then reboot once if Windows asks.
   (The Windows installer already offers to install VB-Cable for you.)
2. Start Havoc. The status badge shows **AUDIO LIVE** when the engine runs. If VB-Cable is
   missing, a red banner explains how to install it and links to the official download.
3. Open **Settings**:
   - **Microphone**: your physical microphone.
   - **Output (virtual microphone)**: `CABLE Input` (default; pick the WASAPI entry if
     there are several).
   - **Monitor (headphones)**: your headset; turn the monitor on and set its volume.
   - **Speech recognition**: on, with the Vosk model; press *Download model* here if the
     model is not installed yet.
   - **Panic hotkey**: default `Ctrl+Alt+M`.
   - **Interface language**: *Automatic* follows Windows, or choose one of the 39 languages.
4. In your game, chat app or Discord, choose **`CABLE Output`** as the microphone.
5. Press **Save settings**.
6. Go to the **Soundboard**, click a card or press its hotkey, and say a trigger word such
   as *air horn*, *boom* or *game over*. Watch the **Dashboard** for meters, transcript and
   recent triggers.

## Data folder

| Path | Content |
| --- | --- |
| `C:\Program Files\Havoc\packs\` | The 4 built-in packs with `pack.json` and `sounds\*.mp3` |
| `C:\Program Files\Havoc\models\vosk-model-small-en-us-0.15\` | Vosk English model |
| `C:\Program Files\Havoc\settings.json` | All settings, including remembered taken hotkeys (never touched by updates) |
| `C:\Program Files\Havoc\cache\update_state.json` | Last update check and last started version (no personal data) |
| `C:\Program Files\Havoc\cache\updates\` | Downloaded update, helper scripts and rollback copy of the previous `Havoc.exe` (auto-cleaned) |
| `C:\Program Files\Havoc\logs\havoc.log` | Rotating log file |
| `%APPDATA%\Havoc\` | Fallback when `C:\Program Files\Havoc` is not writable (shown in the app) |

The installer gives normal users write access to `C:\Program Files\Havoc`, so an installed
Havoc keeps its settings, packs and logs there without admin rights. Without the installer
(portable EXE or source run), writing to `C:\Program Files` normally needs administrator
rights; Havoc then falls back to `%APPDATA%\Havoc` and tells you so in the top banner and in
**Settings → General**. To keep using `C:\Program Files\Havoc` without the installer, create
that folder once as administrator and grant your user write access to it; Havoc then uses it
automatically.

## Packs, triggers and hotkeys

- **4 original default packs** (`arcade-classics`, `boss-battle`, `cartoon-chaos`,
  `internet-brainrot`), 8 sounds each, 32 in total. Every pack has exactly one sound marked
  as the scream sound. The sounds are copied from `data/owner_sounds/` by `scripts/generate_default_sounds.py`;
  the files in `data/packs/` are rebuilt on demand and stay out of Git.
- **One active pack at a time.** Pick it in the Soundboard selector or on the **Packs**
  page. The free edition keeps the four built-in packs read-only; custom packs, custom
  sounds and pack sharing are planned for Havoc Pro.
- Each sound has a hotkey from the pack's key pool. The pools of the four packs do not
  overlap (`Ctrl+Alt+…`, `Alt+Shift+…`, `Ctrl+Alt+Shift+…`, `Ctrl+Shift+…`), so switching
  packs gives you a fresh set of keys. You can type any other free combination in the
  editor or press *Use free key*.
- **Taken hotkeys:** when Windows refuses a hotkey because another app or game owns it
  (error 1409), Havoc remembers it in `settings.json`. The editor and the Settings page
  show these keys with free alternatives. *Forget taken hotkeys* clears the list and tries
  again.
- **Triggers:** each built-in sound has fixed English words or short phrases (shown
  read-only in the editor). Built-in partial/final matching decides whether a sound reacts
  to partial speech results or only to the final phrase. Custom trigger editing is planned
  for Havoc Pro.
- **Scream trigger:** when the input level crosses the preset threshold (-6 dBFS) for the
  hold time, the pack's scream sound plays. Threshold, hold time and cooldown use built-in
  presets in the free edition; tuning is planned for Havoc Pro.
- **Sound editor limits:** you can edit the hotkey, volume trim, cooldown and enabled state
  of the built-in sounds. Trigger words, the overlap rule and the scream flag are fixed
  preset details and are not editable in the free edition.

### Rebuilding the default library

```bat
.venv\Scripts\python.exe scripts\generate_default_sounds.py            rem build missing packs
.venv\Scripts\python.exe scripts\generate_default_sounds.py --force    rem rebuild everything
.venv\Scripts\python.exe scripts\generate_default_sounds.py --only-pack boss-battle
.venv\Scripts\python.exe scripts\download_model.py                     rem Vosk model
```

### Why are there no meme clips in the box?

The default library contains 32 original MP3s supplied by the app owner (Dirk) and
included with his permission; `scripts/generate_default_sounds.py` copies them unchanged
into `data/packs` (the old NumPy/SciPy synthesis recipes remain in that file as
MIT-licensed history but are not used). Meme sounds on sites such as MyInstants are
user-uploaded clips that often belong to movie studios, game companies or original
creators, and their terms do not allow redistributing them in another app. The free
edition ships only this original library; adding your own legally obtained sounds is part
of the upcoming Havoc Pro edition. Details and sources: [THIRD-PARTY.md](THIRD-PARTY.md).

## Privacy

- **Your audio and data stay on your PC.** Havoc has no accounts, no telemetry, no
  analytics and no ads. Audio, transcripts, settings and logs are never uploaded.
- **Automatic updates** contact only GitHub over HTTPS: Havoc requests the latest public
  release of `Sylq1/havoc` (the standard request carries no account, token or personal
  data) and downloads the release asset only when an update is installed. The download
  URL must be an HTTPS release asset of `Sylq1/havoc`, and its SHA-256 digest is checked
  before installation. Havoc never contacts any other update server.
- Speech recognition runs **offline** with the local Vosk model. Nothing is sent to a
  cloud speech service.
- Other network access happens only when you explicitly ask for it: downloading the Vosk
  model from alphacephei.com, opening a link such as vb-audio.com, or installing/updating
  Python packages while building from source.
- To remove Havoc, delete `Havoc.exe` and the data folder (`%APPDATA%\Havoc` or
  `C:\Program Files\Havoc`). No registry keys or services are installed by the one-file
  EXE.

## Terms of use

Havoc Free is free software under the [MIT License](LICENSE). In short:

- Use Havoc for anything legal, including streaming, gaming and work.
- **You are responsible for the audio you play and share.** Do not use Havoc to harass,
  threaten, impersonate or deceive other people, or to break the rules of the game/chat
  platform you are on.
- Havoc is provided **as is**, without warranty. The authors are not liable for content
  you play, for recording/stream rules on other platforms, or for problems caused by
  third-party tools such as VB-Cable.
- VB-Cable is a separate product by VB-Audio with its own donationware license; Havoc does
  not include or relicense it (see [THIRD-PARTY.md](THIRD-PARTY.md)).
- Third-party components keep their own licenses; the full list and texts are in
  [THIRD-PARTY.md](THIRD-PARTY.md) and [`licenses/`](licenses/).

## Worldwide use

Havoc is not limited to any country or region. The interface is translated into **39
languages** and the installer offers the same 39 languages with automatic Windows
language selection. Havoc needs no account or phone number and has no geographic checks.
Voice triggers currently use Vosk's small **US-English** model, so spoken trigger words
are English; hotkeys, clicks, the scream trigger and the editor work in any language.
Any 64-bit Windows 10/11 PC with a microphone and VB-Cable can run it.

## FAQ

**Is Havoc really free?**
Yes — the free edition in this repository is MIT licensed and free to use. A separate paid
**Havoc Pro** edition is in development for people who want their own sounds, custom
packs, multiple active packs, a trigger editor and advanced tuning. Havoc Free stays free
and does not require an account or license key. VB-Cable is separate donationware: it is
free to use, and VB-Audio asks for a donation or license if you find it useful or use it
professionally.

**Does Havoc send my voice or data to the internet?**
No. Everything runs locally. Havoc contacts only GitHub's public releases API over HTTPS
to check whether a newer version of `Sylq1/havoc` exists; no audio, transcripts,
settings, account or personal data are sent. When an update is available it downloads
that release from GitHub, verifies the SHA-256 digest and installs it. The other
optional download is the Vosk model when you press *Download model* (or run the build
script).

**Why does Windows SmartScreen warn me?**
The EXE is not code-signed (certificates cost money). Choose *More info → Run anyway*. You
can also build `Havoc.exe` yourself from this source with `build_exe.bat`.

**Can I use my own memes in the free edition?**
Not in version 1.2.0. The free edition ships the 32 original sounds in 4 built-in packs and
does not import your own audio files. Adding your own sounds and custom packs is planned
for the upcoming paid Havoc Pro edition. Do not replace the built-in pack files by hand;
only the built-in library is supported in the free edition.

**Do I need VB-Cable?**
For games and chat apps to hear Havoc, yes — you need a virtual audio device. Havoc
defaults to VB-Cable's `CABLE Input`, but you can pick any compatible output device in
Settings. The Windows installer can install VB-Cable for you from VB-Audio's official
download (it never bundles the driver); with the portable EXE or source, install it from
<https://vb-audio.com/Cable/>. VB-Cable is separate donationware with its own license.

**A hotkey does nothing.**
Another app or game already owns it. Check **Settings → Taken hotkeys** and the warning in
the sound editor, then pick a free key or press *Use free key*.

**Speech recognition does not react.**
Open Settings → Speech recognition: the Vosk model must be downloaded. On the Dashboard
the Vosk status must say *Listening*, the mic meter must move, and the noise gate must not
cut everything. Trigger words are English only in v1.1.

**Does it work on macOS or Linux?**
Havoc targets Windows 10/11 because of VB-Cable and the Win32 global hotkey API. The core
DSP, trigger logic and Qt UI run on other systems for development (`python run_havoc.py
--no-audio`), but the real hotkey and virtual-cable features are Windows-only.

**Where do I get the latest version?**
From the [Releases page](https://github.com/Sylq1/havoc/releases/latest). Havoc 1.2.0 and
later update themselves automatically (see [Automatic updates](#automatic-updates));
**Settings → Check for updates** forces a check. Copies of 1.1.2 and older have no
updater yet, so install 1.2.0 once by hand; after that updates are automatic. Builds from
source: run `build_exe.bat`.

## Tech stack and project layout

Python 3.10+, PySide6 (Qt 6), sounddevice/PortAudio, NumPy, SciPy, soundfile, Vosk
(offline speech), PyInstaller (Windows build). The UI is translated into 39 languages.

```
havoc/
  __init__.py          version and app name
  paths.py             data folder choice (Program Files -> %APPDATA%), bundled data
  config.py            Settings dataclass, load/save settings.json (incl. ui_language)
  i18n.py              language detection, fallback, RTL and Windows font fallback
  i18n_qt.py           Qt retranslation helpers and live language switching
  i18n_data.py         39-language UI catalogues
  models.py            Sound, SoundPack
  packs.py             PackStore: load/save built-in packs, active pack selection
  triggers.py          text normalisation, trigger matcher, suggestions, scream detector
  hotkeys.py           hotkey parsing, key pool, Win32 RegisterHotKey backend, conflict memory
  normalization.py     audio decoding, playback linear gain, WAV output and loudness helpers
  vosk_worker.py       offline speech thread, model download
  history.py           recent triggers log (replay/undo)
  controller.py        connects triggers/hotkeys/scream to the mixer
  context.py           central wiring of all services + event queue
  updater.py           automatic updates: GitHub release check, SHA-256, download, rollback
  update_helper.py     external helper that installs/replaces Havoc.exe and rolls back
  update_history.py    short release history shared by README and the app update list
  audio/
    dsp.py             high-pass, spectral denoiser, noise gate, downsampler, meters
    mixer.py           sound playback, overlap rules, cooldowns, volume matching, linear ceiling
    clips.py           loads original MP3/WAV files into SoundClip cache (linear playback gain)
    devices.py         audio device discovery, CABLE Input matching
    engine.py          AudioEngine (per-block logic) + VirtualAudioIO (tests/headless)
    sd_io.py           SoundDeviceIO: real microphone, primary and monitor streams
  gui/
    app.py             startup: bootstrap data folder, logging, window, tray, CLI
    theme.py           dark neon theme (Qt style sheet)
    icon.py            neon logo and line icons drawn in code
    mic_hero.py        microphone button, live waveform and level display
    widgets.py         MeterBar, HotkeyEdit, SoundCard, SoundboardGrid, helpers
    main_window.py     top bar, banners, navigation, timer tick, close-to-tray
    soundboard_page.py pack selector, soundboard grid
    sounds_page.py     sound list + editor (hotkey, volume trim, cooldown, enabled)
    packs_page.py      built-in pack overview and set-active button
    dashboard_page.py  meters, transcript, recent triggers (replay/undo/clear)
    settings_page.py   audio devices, speech recognition, hotkeys, general, updates
    update_dialog.py   update dialog: version, changelog, progress, install and retry
    tray.py            system tray icon and menu
scripts/
  generate_default_sounds.py  copies the 32 owner MP3s into data/packs (metadata only)
  download_model.py           downloads the Vosk English model (Apache-2.0)
  make_icon.py                generates assets/havoc.ico and assets/havoc.png
  make_showcase.py            renders README screenshots, banner, social preview and GIF
  smoke_test_exe.ps1          Windows smoke test for Havoc.exe (used by CI)
tests/                 pytest suite (core + offscreen Qt GUI tests)
assets/                banner, social preview, demo GIF, screenshots, app icons
licenses/              full texts of third-party licenses (GPL-3.0, LGPL-3.0, Apache-2.0, BSD-3-Clause, MIT)
installer/havoc.iss    Inno Setup script for Havoc-Setup-<version>.exe (39 languages)
installer/Languages/   37 .isl files + Hindi.isl + NOTICE.txt for the installer languages
.github/workflows/build-release.yml   GitHub Actions: tests, Havoc.exe, installer, release
run_havoc.py           entry point: python run_havoc.py
havoc.spec             PyInstaller spec (one-file, windowed)
build_exe.bat          one-click build on Windows
start_havoc.bat        run from source on Windows with pythonw
```

## Development and tests

```bat
.venv\Scripts\python.exe -m pytest tests -q
```

The suite covers trigger matching, scream detection, volume matching, mixer rules, DSP,
audio decoding and normalisation helpers, device selection, the engine with a virtual I/O
backend, hotkeys (including the Win32 backend with a fake API), built-in pack storage, the
generated default library, automatic updates (version comparison, GitHub release check,
HTTPS and source validation, SHA-256 and size checks, helper install/replace/rollback,
keeping settings and pack edits, the Settings button and update dialog), every GUI page
offscreen, and the 39-language catalogues, fallback, locale detection, RTL/fonts and
installer language files. Last run in the Linux
development sandbox: **678 passed, 3 skipped** (the skipped tests need the downloaded Vosk
model or a real PortAudio device). The real Vosk recognition test runs when the model is downloaded
and fetches the Vosk example WAV from the Vosk GitHub repository once; it is skipped when
offline. The real PortAudio null-device test needs PortAudio and is skipped when it is
unavailable.

GitHub Actions runs the same suite on `windows-latest` for every tag. The workflow also
smoke-tests the built `Havoc.exe`, installs the installer silently (including the VB-Cable
download and silent driver setup), verifies the installed files, shortcuts, permissions,
licenses and log, starts the installed app, tests the uninstaller and builds the portable
ZIP and license bundle. Not covered automatically: the interactive wizard pages, a real
microphone and headphones, real VB-Cable audio routing and hotkeys inside a full-screen
game. Those need a person at a Windows PC with audio hardware.

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, coding guidelines and what not to add
(no copyrighted clips, no scrapers, no telemetry). Security reports: [SECURITY.md](SECURITY.md).

## Troubleshooting

| Problem | What to do |
| --- | --- |
| Red banner: *VB-Cable was not found* | Run the Havoc installer again (it offers to install VB-Cable for you), or install VB-Cable from <https://vb-audio.com/Cable/>, reboot if asked, then pick `CABLE Input` in Settings and press *Start audio*. |
| Installer: VB-Cable could not be installed automatically | Check your internet connection and install VB-Cable from <https://vb-audio.com/Cable/>. The rest of Havoc is already installed. |
| Game or chat hears nothing | Select `CABLE Output (VB-Audio Virtual Cable)` as the microphone in the game or chat app. |
| You hear nothing on your headphones | Turn on the monitor in Settings and pick your headset as monitor device. |
| Vosk model missing | Settings → Speech recognition → *Download model*, or run `scripts\download_model.py`. |
| A hotkey does nothing | Another app or game owns it. Check Settings → Taken hotkeys and the warning in the sound editor; pick a free alternative. |
| Banner: *Program Files is not writable* | Normal on Windows without admin rights. Havoc uses `%APPDATA%\Havoc` (the installer grants write access to `C:\Program Files\Havoc`). See *Data folder*. |
| SmartScreen warning when starting the installer or `Havoc.exe` | Havoc is not code-signed: *More info → Run anyway*. |
| Automatic update did not install | The update dialog shows the reason (offline, SHA-256 check, installer error, permissions). Close it and try again later, or download the latest `Havoc-Setup-<version>.exe` from the [Releases page](https://github.com/Sylq1/havoc/releases/latest) and install it over the old version; `settings.json`, packs and hotkeys are kept. |
| Echo or feedback | Use headphones for the monitor output, or turn the monitor off. |
| Speech recognition hears nothing | Check the Dashboard: the Vosk status must say *Listening*. Make sure the microphone level meter moves and the noise gate is not too high. |

## Credits and license

- Havoc's code, docs and default sound library: **MIT** — see [LICENSE](LICENSE); the 32
  default MP3s are owner-supplied originals included with permission (no third-party clips).
- Built with [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/) (LGPL-3.0),
  [Vosk](https://alphacephei.com/vosk/) (Apache-2.0), [NumPy](https://numpy.org/),
  [SciPy](https://scipy.org/), [sounddevice](https://github.com/spatialaudio/python-sounddevice),
  [soundfile](https://github.com/bastibe/python-soundfile) and
  [PyInstaller](https://pyinstaller.org/).
- Virtual audio cable by [VB-Audio](https://vb-audio.com/Cable/) (separate donationware;
  not bundled).
- All third-party licenses, notices and the research behind the sound-library and
  VB-Cable choices are in [THIRD-PARTY.md](THIRD-PARTY.md).

<div align="center">
  <sub>Made for people who like their voice chat a little louder. If Havoc makes you smile, consider a ⭐ on GitHub.</sub>
</div>
