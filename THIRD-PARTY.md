# Third-party notices and legal research

Havoc's own source code, documentation and default sound library are licensed under the
**MIT License** (see [LICENSE](LICENSE)). All 32 default sounds are owner-supplied
original MP3s provided by the app owner (Dirk) for Havoc with his permission; they ship
byte-for-byte (native sample rate/channels) and contain no third-party material. This
file lists every third-party component Havoc uses, the licenses that apply, and the
research behind the legal choices for the sound library and VB-Cable.

> This document is technical compliance information, not legal advice. License texts are
> collected in [`licenses/`](licenses/).

## 1. Bundled / runtime dependencies

Havoc runs on Python and bundles the following components in the Windows build
(`build_exe.bat` / `havoc.spec`):

| Component | Used for | License | Copyright / notice | Source |
| --- | --- | --- | --- | --- |
| Python runtime (3.10+) | Interpreter inside the EXE | PSF License 2.0 | Python Software Foundation | https://docs.python.org/3/license.html |
| **Qt 6 / PySide6 / Shiboken6** | Desktop GUI | **LGPL-3.0** (also offered under GPL-2.0/GPL-3.0 or a Qt commercial license) | Copyright © The Qt Company Ltd. and other contributors | https://doc.qt.io/qtforpython-6/ · https://www.qt.io/faq/qt-open-source-licensing |
| **Vosk** (`vosk` 0.3.45) | Offline speech recognition | Apache-2.0 | Copyright © Alpha Cephei Inc. | https://github.com/alphacep/vosk-api |
| **Vosk model** `vosk-model-small-en-us-0.15` (downloaded separately, embedded in the EXE when present) | English speech recognition | Apache-2.0 | Copyright © 2020 Alpha Cephei Inc. | https://alphacephei.com/vosk/models |
| NumPy | Audio buffers, resampling and DSP | BSD-3-Clause | Copyright © 2005-2025 NumPy Developers | https://numpy.org/doc/stable/license.html |
| SciPy | Resampling, filters, DSP | BSD-3-Clause | Copyright © 2001-2002 Enthought, Inc.; 2003-, SciPy Developers | https://scipy.org/ |
| sounddevice (with PortAudio) | Microphone / speaker streams | MIT (PortAudio: MIT-style) | Copyright © 2015-2024 Matthias Geier; PortAudio © 1999-2006 Ross Bencina, Phil Burk and others | https://github.com/spatialaudio/python-sounddevice |
| soundfile (with libsndfile) | Reading and writing WAV/MP3/OGG/FLAC | BSD-3-Clause (libsndfile: LGPL-2.1) | Copyright © 2013 Bastian Bechtold; libsndfile © Erik de Castro Lopo | https://github.com/bastibe/python-soundfile |
| cffi | Foreign-function bindings used by soundfile / vosk | MIT | Copyright © Armin Rigo, Maciej Fijalkowski and contributors | https://github.com/python-cffi/cffi |
| Pillow (build/showcase tool) | Icon and showcase image generation | MIT-CMU / HPND | Copyright © Secret Labs AB, Fredrik Lundh, Jeffrey A. Clark and contributors | https://github.com/python-pillow/Pillow/blob/main/LICENSE |
| PyInstaller (build tool) | Builds the one-file EXE | GPL-2.0-or-later with **Bootloader Exception** | Copyright © PyInstaller Development Team | https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt |
| Inno Setup language files (`installer/Languages/*.isl`) | Translated Setup wizard messages for 39 installer languages | Inno Setup License (permissive; notices retained) | Copyright © 1997-2026 Jordan Russell; portions © 2000-2026 Martijn Laan | https://github.com/jrsoftware/issrc · `installer/Languages/NOTICE.txt` |
| pytest (development only) | Test suite | MIT | Copyright © Holger Krekel and pytest-dev team | https://docs.pytest.org/ |

Transitive dependencies inside those wheels (for example Qt's own third-party libraries
listed at https://doc.qt.io/qt-6/licenses-used-in-qt.html, OpenSSL, zlib, freetype and
libsndfile) keep their own licenses; their notices ship in the corresponding wheel
metadata. The files in [`licenses/`](licenses/) contain the full GPL-3.0, LGPL-3.0,
Apache-2.0, BSD-3-Clause and MIT texts that apply to the components above.

### LGPLv3 notice for Qt / PySide6

Havoc **uses** Qt 6 through PySide6. Qt and PySide6 are Copyright (C) The Qt Company Ltd.
and other contributors, and are used under the **GNU Lesser General Public License v3.0
(LGPLv3)**. Copies of the GNU GPL v3 and GNU LGPL v3 are included in
[`licenses/GPL-3.0.txt`](licenses/GPL-3.0.txt) and
[`licenses/LGPL-3.0.txt`](licenses/LGPL-3.0.txt).

- Havoc's own code is MIT-licensed and is separate from Qt ("work that uses the library").
- The PySide6/Qt shared libraries are bundled **unmodified** as separate DLLs by the
  PyInstaller spec (`havoc.spec`), not statically linked into Havoc's code.
- You may replace those Qt/PySide6 DLLs with a compatible modified version to re-link
  Havoc against it. All build scripts and the PyInstaller spec are in this repository.
- Qt/PySide6 source code is available from https://download.qt.io/ and
  https://code.qt.io/ ; the Python wheels are on https://pypi.org/project/PySide6/ .
- Havoc does not modify Qt or PySide6.

If you distribute a built `Havoc.exe`, ship it together with this file and the
`licenses/` folder so the notices travel with the binary.

## 2. VB-Cable (NOT bundled — separate download from VB-Audio)

Havoc needs a virtual audio cable so games and chat apps can use its output as a
"microphone". The recommended (and only supported) device is **VB-CABLE Virtual Audio
Device** by Vincent Burel / VB-Audio Software.

- Official page: <https://vb-audio.com/Cable/> · <https://vb-cable.com/>
- Official Windows package at the time of writing: `VBCABLE_Driver_Pack46.zip` (version 46,
  November 2026) from <https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip>
- License model: **donationware** — free to use, donations/license purchases expected for
  professional use. See <https://vb-audio.com/Services/licensing.htm> and the webshop terms
  at <https://shop.vb-audio.com/en/content/3-Terms-of-use>.

**What VB-Audio's terms say (checked December 2026):**

1. The EULA inside the VB-CABLE driver package (readme, seen in `VBCABLE_Driver_Pack43.zip`)
   states: *"As the VB-CABLE is a donationware, it is also allowed to copy and diffuse the
   VB-CABLE package AS IS without any modification. It is not allowed to integrate the
   VB-CABLE package in another software installation procedure without Author agreement.
   In case of distribution/diffusion you might mention: 1- The origin of VB-CABLE :
   vb-cable.com. 2- VB-CABLE is a donationware, all participations are welcome."*
2. The official licensing page (<https://vb-audio.com/Services/licensing.htm>, section
   "VB-CABLE Distribution with another product") states: VB-CABLE may be distributed **AS
   IS** together with another application, and may be embedded in an installer with a
   silent install **provided the donationware model remains applicable** — the end user
   must be able to identify VB-CABLE as a VB-Audio application and have the opportunity
   to donate or buy a license. The documentation/installer/website must mention at least
   the origin `www.vb-cable.com` and *"VB-CABLE is a donationware, all participations are
   welcome."* Professional environments where users cannot donate need purchased licenses,
   and **VB-CABLE A+B / C+D (and other VB-CABLE variants) cannot be distributed or bundled
   with another product**.

**Havoc's policy (chosen for this repository):**

- Havoc does **not** include, mirror or bundle the VB-Cable installer or driver files.
- The app, README and installer should **link to the official VB-Audio download page**
  (<https://vb-audio.com/Cable/>) and let the user run VB-Audio's own Setup as
  administrator. The app's "VB-Cable was not found" message already links there.
- A future Havoc installer may download the **unmodified official package from
  vb-audio.com** and hand over to VB-Audio's setup, but must show the origin and
  donationware notice above, must not bundle the A+B/C+D packages, and must never modify
  or repackage the driver. When in doubt, a plain link to vb-audio.com is the safest
  option.
- VB-Cable is proprietary third-party software with its own EULA; Havoc's MIT license
  does not apply to it.

## 3. Sound library and MyInstants research (why the 119 clips were removed)

The first private version of Havoc downloaded 119 sounds from myinstants.com at build time
and embedded them in `Havoc.exe`. The audio files themselves were never committed to Git
(`data/packs/` is ignored), but the repository contained a pinned catalogue of the 119
MyInstants entries (`scripts/catalog.py`), a bulk downloader
(`scripts/download_sounds.py`) and an in-app MyInstants search/download browser
(`havoc/myinstants.py`, `havoc/gui/download_page.py`).

**Research findings (December 2026):**

- **MyInstants Terms of Use** (<https://www.myinstants.com/en/terms_of_use.html>):
  - The site grants *"a non-transferable, non-exclusive, revocable, limited license to
    access the Site solely for your own personal, noncommercial use."*
  - Restrictions include: *"except as expressly stated herein, no part of the Site may be
    copied, reproduced, distributed, republished, downloaded, displayed, posted or
    transmitted in any form or by any means unless otherwise indicated"*.
  - The acceptable-use policy forbids using *"software or automated agents or scripts to
    produce multiple accounts on the Site, or to generate automated searches, requests, or
    queries to the Site."*
  - Users upload the clips and must not violate third-party intellectual-property rights;
    the terms give no license from MyInstants to redistribute user content. Many popular
    meme clips are excerpts from movies, games, TV shows or music, so the uploader often
    is not the rights holder.
- **MyInstants API Terms of Service**
  (<https://www.myinstants.com/en/api_terms_of_service.html>): the API may not be used
  *"to create a database, directory, or index containing sound buttons, sound effects, or
  audio clips"*.
- **Conclusion:** Redistributing those 119 clips inside a public GitHub repository or a
  public release EXE is copyright-risky, and an automated bulk scraper conflicts with the
  MyInstants terms. Offering a curated 119-entry index of their clips has the same
  database/index problem.

**What Havoc does now:**

- The MyInstants catalogue, bulk downloader and in-app MyInstants browser were **removed**.
  Havoc no longer contacts myinstants.com.
- The default library is now **32 original sounds in 4 packs** (Arcade Classics, Boss
  Battle, Cartoon Chaos, Internet Brainrot), supplied by the app owner (Dirk) and
  included with his permission. The originals are stored in `data/owner_sounds/<id>.mp3`
  and every pack file is a byte-for-byte copy of that original MP3 (native sample
  rate/channels; no WAVs). They contain no third-party samples or melodies. The legacy
  NumPy/SciPy synthesis recipes stay in `scripts/generate_default_sounds.py` as
  MIT-licensed history but are no longer used for the packs.
- The free edition ships only these 32 original sounds in 4 built-in packs. Importing
  your own audio files and creating or sharing custom packs moved out of the free edition
  in v1.1.0 and are planned for the separate Havoc Pro edition. Havoc never downloads
  meme clips for you. Only use or share audio that you own or that is licensed for that
  use.
- No MyInstants audio, catalogue entry or URL exists in this repository or in the default
  build output. If you build an EXE, start from a clean checkout: `data/packs/` from an
  old local copy must not be bundled or released.

## 4. Privacy and worldwide use

- Havoc runs fully locally. It has no accounts, telemetry, analytics, ads or update
  phone-home. It does not send audio, text, settings or logs anywhere.
- Network access happens only when the user (or a build script) explicitly asks for it:
  `pip install`, downloading the optional Vosk model from alphacephei.com, and opening the
  VB-Cable website. Speech recognition runs offline in the Vosk model on the local PC.
- All settings, packs and logs stay in the local data folder (`C:\Program Files\Havoc` or
  `%APPDATA%\Havoc`).
- The UI is available in 39 languages and follows the Windows display language by default,
  or a manual choice in Settings. There are no region locks or geographic restrictions;
  anyone with a 64-bit Windows 10/11 PC can use Havoc. Voice triggers currently use the
  small US-English Vosk model (English trigger words); other Vosk models can be placed in
  the models folder by advanced users.

## 5. License summary

| Part | License |
| --- | --- |
| Havoc source code, docs, scripts | MIT |
| Owner-supplied default sounds (32 original MP3s, included with permission) | Provided for Havoc by the app owner; shipped byte-for-byte (no third-party material) |
| Qt 6 / PySide6 / Shiboken6 | LGPL-3.0 (or GPL / commercial) |
| Vosk library and small English model | Apache-2.0 |
| NumPy, SciPy, soundfile | BSD-3-Clause |
| sounddevice, PortAudio, cffi | MIT |
| Pillow | MIT-CMU (HPND) |
| PyInstaller | GPL-2.0-or-later with bootloader exception |
| VB-Cable | Proprietary donationware by VB-Audio; separate download, not bundled |
| Inno Setup language files (`installer/Languages/`) | Inno Setup License; unmodified copies from `jrsoftware/issrc`; see `installer/Languages/NOTICE.txt` |
