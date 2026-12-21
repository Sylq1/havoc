@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Havoc

rem Run Havoc straight from source, without building the EXE.
rem Run build_exe.bat once first (it creates .venv, downloads the model and generates the default sounds).

if not exist ".venv\Scripts\python.exe" (
  echo Havoc's virtual environment was not found.
  echo Run build_exe.bat once, or create one manually:
  echo   py -3 -m venv .venv
  echo   .venv\Scripts\python.exe -m pip install -r requirements-dev.txt
  pause
  exit /b 1
)

if not exist "data\models\vosk-model-small-en-us-0.15\conf" (
  echo Downloading the Vosk English speech model ...
  ".venv\Scripts\python.exe" scripts\download_model.py
)

if not exist "data\packs\arcade-classics\pack.json" (
  echo Generating the original default sound packs ...
  ".venv\Scripts\python.exe" scripts\generate_default_sounds.py
)

start "" ".venv\Scripts\pythonw.exe" run_havoc.py %*
exit /b 0
