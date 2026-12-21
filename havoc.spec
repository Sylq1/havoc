# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Havoc — one-file windowed Windows executable.

Build with:  .venv\\Scripts\\python.exe -m PyInstaller --noconfirm --clean havoc.spec
Output:      dist\\Havoc.exe

The default sound packs (data/packs) and the Vosk English model
(data/models/vosk-model-small-en-us-0.15) are embedded when they exist at
build time. On first launch Havoc copies them into its data folder
(C:\\Program Files\\Havoc, or %APPDATA%\\Havoc when that is not writable).
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve()

datas = []
binaries = []
hiddenimports = []

# sounddevice ships the PortAudio DLL, soundfile ships libsndfile, vosk ships
# libvosk + its native dependencies. Collect the complete packages.
for package in ("sounddevice", "soundfile", "vosk"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# Bundled read-only data (copied to the data folder on first run).
packs_dir = ROOT / "data" / "packs"
if packs_dir.is_dir():
    datas.append((str(packs_dir), "data/packs"))

model_dir = ROOT / "data" / "models" / "vosk-model-small-en-us-0.15"
if model_dir.is_dir():
    datas.append((str(model_dir), "data/models/vosk-model-small-en-us-0.15"))

assets_dir = ROOT / "assets"
if assets_dir.is_dir():
    datas.append((str(assets_dir), "assets"))

icon_path = ROOT / "assets" / "havoc.ico"

a = Analysis(
    ["run_havoc.py"],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest", "IPython", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Havoc",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_path) if icon_path.is_file() else None,
)
