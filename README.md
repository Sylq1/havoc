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

Havoc sits between your real microphone and a virtual cable. It cleans up your voice,
sends it to the virtual microphone **`CABLE Input`** (VB-Cable), listens offline for
English trigger words, loud screams and global hotkeys, and mixes sounds over your voice
at a matched volume. You can hear everything on your headphones with the monitor output.

It runs **fully locally** and free of charge: Python + PySide6, `sounddevice` + NumPy +
SciPy for audio, and Vosk (small English model) for offline speech recognition. No
accounts, no cloud, no telemetry.

![Havoc soundboard](assets/screenshots/soundboard.png)

## Highlights

| Live Dashboard | Sounds & Triggers editor |
| --- | --- |
| ![Dashboard with dB meters, transcript and recent triggers](assets/screenshots/dashboard.png) | ![Sound editor with triggers, hotkey, cooldown and overlap rules](assets/screenshots/editor.png) |
| **Pack manager** | **Settings** |
| ![Pack manager with four original packs](assets/screenshots/packs.png) | ![Settings page with audio devices, voice processing and speech model](assets/screenshots/settings.png) |

![Switching packs in the Havoc soundboard](assets/demo.gif)

## Features

- **Audio chain**: selectable microphone, high-pass filter (80 Hz), spectral noise
  reduction, noise gate, voice gain. Primary output to `CABLE Input` (clean voice + sound)
  and an optional headphone monitor with its own on/off toggle and volume slider.
- **Low latency**: the engine processes 5 ms blocks. Voice pass-through is about 15 ms
  with the denoiser on (10 ms with it off), plus your audio devices' own latency.
- **Volume matching**: measures your voice level at the moment of the trigger and scales
  the sound to it, plus a per-sound volume trim. A soft limiter at -1 dBFS stops clipping.
- **Overlap rules per sound**: ignore while playing, cut the previous sound, or stack.
  Cooldown per sound and a global cooldown.
- **Triggers**: English trigger words/phrases per sound, editable in the editor. Choose
  partial (fast) or full matches only. Scream/loudness trigger with an adjustable dB
  threshold, hold time and cooldown.
- **32 original sounds in 4 packs**: *Arcade Classics*, *Boss Battle*, *Cartoon Chaos* and
  *Internet Brainrot* (8 sounds each). Every sound is synthesised from scratch by
  `scripts/generate_default_sounds.py` — no third-party clips, MIT licensed. One pack is
  active at a time; switch packs in the main window.
- **Add your own sounds**: click **＋ Add sounds** or drag-and-drop `.mp3`, `.wav`, `.ogg`
  or `.flac` files on the soundboard. Havoc normalises them to 48 kHz stereo WAV and
  suggests trigger words from the file name. Add only audio you own or that is licensed
  for your use.
- **Hotkeys**: every sound has its own free hotkey per pack (pool of 140 keys, 36 per
  pack). Click the hotkey field in the editor and press a key combination. Havoc remembers
  hotkeys that another app or game has claimed and suggests free alternatives.
- **Panic mute**: default `Ctrl+Alt+M`, changeable in Settings. Uses the Windows global
  hotkey API, so it also works in full-screen games. A big panic button in the top bar
  does the same.
- **Sound editor**: title, triggers, hotkey, volume trim, cooldown, overlap rule,
  partial/full match, scream sound flag, enable/disable. Search sounds, test-play, delete.
- **Pack manager**: create, rename, edit, delete, set active, and export/import packs as
  `.zip` files to share your own setup.
- **Live dashboard**: input, voice and output dB meters, scrolling transcript, and a
  *Recent Triggers* log with Replay (ignores cooldowns) and Undo (stops the sound and
  marks the entry as undone).
- **System tray**: minimising/closing can send Havoc to the tray; the tray menu has Show,
  Panic mute and Quit.
- **English UI, works worldwide**: no region locks, no account, no internet needed at
  runtime.

## Requirements

- Windows 10 or 11, 64-bit (Windows 10/11 ARM64 may work through x64 emulation, untested).
- [VB-Cable](https://vb-audio.com/Cable/) (free donationware) for the `CABLE Input` /
  `CABLE Output` virtual audio device. Havoc does not bundle it — install it from
  VB-Audio's official site, or let the Havoc installer download and start VB-Audio's
  official setup for you.
- Python 3.10 or newer, 64-bit — only needed to run from source or build the EXE.
- Internet access only for setup: downloading Python packages and the Vosk model
  (~40 MB). After that Havoc works offline.

## Download and install in 3 steps

1. **Download Havoc** from the [**Releases page**](https://github.com/Sylq1/havoc/releases/latest).
   The recommended download is **`Havoc-Setup-<version>.exe`**; `Havoc-<version>-portable.zip`
   (a single `Havoc.exe`) works without an installer. Neither file is code-signed, so Windows
   SmartScreen may warn you the first time: choose *More info → Run anyway*.
2. **Run the installer (or the portable EXE).** The installer copies `Havoc.exe`, the 4
   original sound packs, the Vosk speech model, the license texts and this README to
   `C:\Program Files\Havoc`, adds a Start Menu shortcut and can start Havoc right away.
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
`havoc-data-packs.zip` (the 32 original sounds), `vosk-model-small-en-us-0.15.zip` and
`havoc-icons.zip` for offline or manual installs.

## Run from source or build the EXE

### Automatic build on GitHub

Pushing a `v*` tag runs [`.github/workflows/build-release.yml`](.github/workflows/build-release.yml)
on `windows-latest`. It installs Python 3.12 and `requirements-dev.txt`, downloads the Vosk
model, generates the 32 original default sounds, runs the test suite, builds `dist\Havoc.exe`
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
into `data\models`, checks the default packs (generating the 32 original sounds into
`data\packs` when missing), runs the test suite, draws the app icon and builds
**`dist\Havoc.exe`** with `havoc.spec` (one file, windowed, with icon).

The default sound packs and the Vosk model are embedded into the EXE when they exist in
`data\` at build time. On first launch they are copied to the data folder
(`C:\Program Files\Havoc`, or `%APPDATA%\Havoc` when that folder is not writable). No
installer is needed: copy `dist\Havoc.exe` anywhere and double-click it.

To build the installer locally, install [Inno Setup](https://jrsoftware.org/isdl.php) 6.3 or
newer and run this from the repository root after `build_exe.bat`:

```bat
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DAppVersion=1.0.0 installer\havoc.iss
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
4. In your game, chat app or Discord, choose **`CABLE Output`** as the microphone.
5. Press **Save settings**.
6. Go to the **Soundboard**, click a card or press its hotkey, and say a trigger word such
   as *air horn*, *boom* or *game over*. Watch the **Dashboard** for meters, transcript and
   recent triggers.

## Data folder

| Path | Content |
| --- | --- |
| `C:\Program Files\Havoc\packs\` | Packs with `pack.json` and `sounds\*.wav` |
| `C:\Program Files\Havoc\models\vosk-model-small-en-us-0.15\` | Vosk English model |
| `C:\Program Files\Havoc\settings.json` | All settings, including remembered taken hotkeys |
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
  `internet-brainrot`), 8 sounds each. Every pack has exactly one sound marked as the
  scream sound. The sounds are generated by `scripts/generate_default_sounds.py`; the
  files in `data/packs/` are rebuilt on demand and stay out of Git.
- Each sound has a hotkey from the pack's key pool. The pools of the four packs do not
  overlap (`Ctrl+Alt+…`, `Alt+Shift+…`, `Ctrl+Alt+Shift+…`, `Ctrl+Shift+…`), so switching
  packs gives you a fresh set of keys. You can type any other free combination in the
  editor or press *Use free key*.
- **Taken hotkeys:** when Windows refuses a hotkey because another app or game owns it
  (error 1409), Havoc remembers it in `settings.json`. The editor and the Settings page
  show these keys with free alternatives. *Forget taken hotkeys* clears the list and tries
  again.
- **Triggers:** English words or short phrases per sound, editable in the editor; *Suggest
  from title* builds a list from the title. Turn *Match partial words* off to react only
  when Vosk finishes the phrase.
- **Scream trigger:** when the input level crosses the threshold (default -6 dBFS) for the
  hold time, the pack's scream sound plays. Threshold, hold time and cooldown are in
  Settings.
- **Export / import:** **Packs → Export .zip…** writes a `.zip` with `pack.json` and all
  audio files. **Import pack (.zip)…** adds it as a new pack (existing packs are never
  overwritten). Only share packs with audio you are allowed to share.
- **Add your own sounds:** click **＋ Add sounds** or drop `.mp3`, `.wav`, `.ogg` or
  `.flac` files on the soundboard. Havoc normalises them to 48 kHz, 16-bit stereo WAV
  (about -18 dBFS RMS, -1 dBFS ceiling) and suggests triggers.

### Rebuilding the default library

```bat
.venv\Scripts\python.exe scripts\generate_default_sounds.py            rem build missing packs
.venv\Scripts\python.exe scripts\generate_default_sounds.py --force    rem rebuild everything
.venv\Scripts\python.exe scripts\generate_default_sounds.py --only-pack boss-battle
.venv\Scripts\python.exe scripts\download_model.py                     rem Vosk model
```

### Why are there no meme clips in the box?

The default library is original and synthesised in code so that Havoc can ship a complete,
fun app under one clean license (MIT). Meme sounds on sites such as MyInstants are
user-uploaded clips that often belong to movie studios, game companies or original
creators, and their terms do not allow redistributing them in another app. Add your own
legally obtained files to make it personal. Details and sources: [THIRD-PARTY.md](THIRD-PARTY.md).

## Privacy

- **Everything stays on your PC.** Havoc has no accounts, no telemetry, no analytics, no
  ads and no auto-update check. Audio, transcripts, settings and logs are never uploaded.
- Speech recognition runs **offline** with the local Vosk model. Nothing is sent to a
  cloud speech service.
- Network access happens only when you explicitly ask for it: downloading the Vosk model
  from alphacephei.com, opening a link such as vb-audio.com, or installing/updating
  Python packages while building from source.
- To remove Havoc, delete `Havoc.exe` and the data folder (`%APPDATA%\Havoc` or
  `C:\Program Files\Havoc`). No registry keys or services are installed by the one-file
  EXE.

## Terms of use

Havoc is free software under the [MIT License](LICENSE). In short:

- Use Havoc for anything legal, including streaming, gaming and work.
- **You are responsible for the audio you add and share.** Only use sounds you own or
  have permission to use. Do not use Havoc to harass, threaten, impersonate or deceive
  other people, or to break the rules of the game/chat platform you are on.
- Havoc is provided **as is**, without warranty. The authors are not liable for content
  you play, for recording/stream rules on other platforms, or for problems caused by
  third-party tools such as VB-Cable.
- VB-Cable is a separate product by VB-Audio with its own donationware license; Havoc does
  not include or relicense it (see [THIRD-PARTY.md](THIRD-PARTY.md)).
- Third-party components keep their own licenses; the full list and texts are in
  [THIRD-PARTY.md](THIRD-PARTY.md) and [`licenses/`](licenses/).

## Worldwide use

Havoc is not limited to any country or region. The interface is in English, needs no
account or phone number, and has no geographic checks. Voice triggers currently use
Vosk's small **US-English** model, so spoken trigger words are English; hotkeys, clicks,
the scream trigger and the editor work in any language. Any 64-bit Windows 10/11 PC with
a microphone and VB-Cable can run it.

## FAQ

**Is Havoc really free?**
Yes — MIT license, no paid tier. VB-Cable is separate donationware: it is free to use,
and VB-Audio asks for a donation or license if you find it useful or use it
professionally.

**Does Havoc send my voice or data to the internet?**
No. Everything runs locally. The only download is the optional Vosk model when you press
*Download model* (or run the build script).

**Why does Windows SmartScreen warn me?**
The EXE is not code-signed (certificates cost money). Choose *More info → Run anyway*. You
can also build `Havoc.exe` yourself from this source with `build_exe.bat`.

**Can I use my own memes?**
Yes. Click **＋ Add sounds** or drag `.mp3`, `.wav`, `.ogg`, `.flac` files onto the
soundboard. You can also drop files into a pack folder in the data folder. Only use clips
you own or are licensed to use; Havoc does not download meme clips for you.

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
cut everything. Trigger words are English only in v1.0.

**Does it work on macOS or Linux?**
Havoc targets Windows 10/11 because of VB-Cable and the Win32 global hotkey API. The core
DSP, trigger logic and Qt UI run on other systems for development (`python run_havoc.py
--no-audio`), but the real hotkey and virtual-cable features are Windows-only.

**Where do I get the latest version?**
From the [Releases page](https://github.com/Sylq1/havoc/releases/latest). Builds from
source: run `build_exe.bat`.

## Tech stack and project layout

Python 3.10+, PySide6 (Qt 6), sounddevice/PortAudio, NumPy, SciPy, soundfile, Vosk
(offline speech), PyInstaller (Windows build). The UI is fully English.

```
havoc/
  __init__.py          version and app name
  paths.py             data folder choice (Program Files -> %APPDATA%), bundled data
  config.py            Settings dataclass, load/save settings.json
  models.py            Sound, SoundPack
  packs.py             PackStore: load/save, add/remove sounds, export/import zip
  triggers.py          text normalisation, trigger matcher, suggestions, scream detector
  hotkeys.py           hotkey parsing, key pool, Win32 RegisterHotKey backend, conflict memory
  normalization.py     decode/trim/normalise audio to 48 kHz stereo 16-bit WAV
  vosk_worker.py       offline speech thread, model download
  history.py           recent triggers log (replay/undo)
  controller.py        connects triggers/hotkeys/scream to the mixer
  context.py           central wiring of all services + event queue
  audio/
    dsp.py             high-pass, spectral denoiser, noise gate, downsampler, meters
    mixer.py           sound playback, overlap rules, cooldowns, volume matching, limiter
    clips.py           loads WAV files into SoundClip cache
    devices.py         audio device discovery, CABLE Input matching
    engine.py          AudioEngine (per-block logic) + VirtualAudioIO (tests/headless)
    sd_io.py           SoundDeviceIO: real microphone, primary and monitor streams
  gui/
    app.py             startup: bootstrap data folder, logging, window, tray, CLI
    theme.py           dark gaming theme (Qt style sheet)
    icon.py            logo and app icon drawn in code
    widgets.py         MeterBar, HotkeyEdit, SoundCard, SoundboardGrid, helpers
    main_window.py     top bar, banners, navigation, timer tick, close-to-tray
    soundboard_page.py pack selector, soundboard grid, drag and drop
    sounds_page.py     sound list + editor (triggers, hotkey, trim, cooldown, overlap)
    packs_page.py      pack manager (create, edit, activate, export, import, delete)
    dashboard_page.py  meters, transcript, recent triggers (replay/undo/clear)
    settings_page.py   all settings, device pickers, Vosk model download, taken hotkeys
    tray.py            system tray icon and menu
scripts/
  generate_default_sounds.py  synthesises the 32 original default sounds into data/packs
  download_model.py           downloads the Vosk English model (Apache-2.0)
  make_icon.py                generates assets/havoc.ico and assets/havoc.png
  make_showcase.py            renders README screenshots, banner, social preview and GIF
  smoke_test_exe.ps1          Windows smoke test for Havoc.exe (used by CI)
tests/                 pytest suite (core + offscreen Qt GUI tests)
assets/                banner, social preview, demo GIF, screenshots, app icons
licenses/              full texts of third-party licenses (GPL-3.0, LGPL-3.0, Apache-2.0, BSD-3-Clause, MIT)
installer/havoc.iss    Inno Setup script for Havoc-Setup-<version>.exe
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
audio normalisation, device selection, the engine with a virtual I/O backend, hotkeys
(including the Win32 backend with a fake API), pack storage and zip import/export, the
generated default library, and every GUI page offscreen. Last run in the Linux development
sandbox: **530 passed, 1 skipped** (the skipped test needs the downloaded Vosk model). The
real Vosk recognition test runs when the model is downloaded and fetches the Vosk example
WAV from the Vosk GitHub repository once; it is skipped when offline. The real PortAudio
null-device test needs PortAudio and is skipped when it is unavailable.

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
| Echo or feedback | Use headphones for the monitor output, or turn the monitor off. |
| Speech recognition hears nothing | Check the Dashboard: the Vosk status must say *Listening*. Make sure the microphone level meter moves and the noise gate is not too high. |

## Credits and license

- Havoc's code, docs and generated default sounds: **MIT** — see [LICENSE](LICENSE).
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
