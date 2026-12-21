@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Havoc - build one-file EXE

echo ============================================================
echo  Havoc - build the one-file Windows executable
echo ============================================================
echo.

rem --- 1. Find a 64-bit Python 3.10+ -----------------------------
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :no_python
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" || goto :old_python
%PY% -c "import struct, sys; sys.exit(0 if struct.calcsize('P') == 8 else 1)" || goto :python32

rem --- 2. Virtual environment ------------------------------------
if not exist ".venv\Scripts\python.exe" (
  echo [1/6] Creating virtual environment in .venv ...
  %PY% -m venv .venv || goto :fail
) else (
  echo [1/6] Using existing virtual environment .venv
)
set "VPY=.venv\Scripts\python.exe"

rem --- 3. Dependencies -------------------------------------------
echo [2/6] Installing dependencies ...
"%VPY%" -m pip install --disable-pip-version-check --quiet --upgrade pip || goto :fail
"%VPY%" -m pip install --disable-pip-version-check -r requirements-dev.txt || goto :fail

rem --- 4. Bundled data: model + default sound packs ----------------
echo [3/6] Checking the Vosk speech model and the default sound packs ...
if not exist "data\models\vosk-model-small-en-us-0.15\conf" (
  echo       Downloading the Vosk English model, about 40 MB ...
  "%VPY%" scripts\download_model.py || goto :download_fail
)
if not exist "data\packs\arcade-classics\pack.json" (
  echo       Generating the original default sound packs ...
  "%VPY%" scripts\generate_default_sounds.py || goto :download_fail
)

rem --- 5. Tests ---------------------------------------------------
echo [4/6] Running the test suite ...
"%VPY%" -m pytest tests -q
if errorlevel 1 (
  echo.
  echo [ERROR] Tests failed - the EXE was not built.
  exit /b 1
)

rem --- 6. Build ---------------------------------------------------
if not exist "assets\havoc.ico" (
  echo       Drawing the Havoc icon ...
  "%VPY%" scripts\make_icon.py || goto :fail
)
echo [5/6] Building dist\Havoc.exe with PyInstaller ...
"%VPY%" -m PyInstaller --noconfirm --clean havoc.spec || goto :fail
if not exist "dist\Havoc.exe" (
  echo [ERROR] dist\Havoc.exe was not created.
  exit /b 1
)

echo [6/6] Done.
echo.
echo   EXE:  %CD%\dist\Havoc.exe
echo   Data: C:\Program Files\Havoc  (or %%APPDATA%%\Havoc when that folder is not writable)
echo.
echo Copy dist\Havoc.exe anywhere you like and double-click it.
echo First run: install VB-Cable if you have not already, then pick your microphone
echo in Settings and set the output to "CABLE Input".
echo.
exit /b 0

:no_python
echo [ERROR] Python 3 was not found. Install 64-bit Python 3.10 or newer from https://www.python.org/downloads/
exit /b 1

:old_python
echo [ERROR] Python 3.10 or newer is required.
exit /b 1

:python32
echo [ERROR] 64-bit Python is required. The Vosk speech engine only ships 64-bit Windows wheels.
exit /b 1

:download_fail
echo.
echo [ERROR] Could not download the speech model or generate the default sounds.
echo         Check your internet connection and run build_exe.bat again.
echo         The build bundles whatever is present in data\models and data\packs. You can also add
         your own MP3 / WAV / OGG / FLAC files in the app with the "Add sounds" button.
exit /b 1

:fail
echo.
echo [ERROR] Build failed. Read the messages above for the cause.
exit /b 1
