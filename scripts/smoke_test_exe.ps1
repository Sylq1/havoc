# Smoke test for Havoc.exe (used by GitHub Actions on windows-latest).
#
# 1. Runs "Havoc.exe --version" and checks the exit code (the exe is windowed,
#    so there is no console output).
# 2. Starts Havoc with --no-audio, waits for the startup log line, then checks
#    that 4 packs with 32 original MP3 files (0 WAV) and the Vosk model are present in the data
#    folder and that the process is still running.
param(
    [Parameter(Mandatory = $true)][string]$ExePath,
    [string]$DataDir = "",
    [switch]$UseDefaultDataDir,
    [int]$TimeoutSeconds = 150
)

$ErrorActionPreference = "Stop"
$exe = (Resolve-Path $ExePath).Path
Write-Host "Smoke test: $exe"

$versionProc = Start-Process -FilePath $exe -ArgumentList "--version" -PassThru -Wait
if ($versionProc.ExitCode -ne 0) {
    throw "Havoc.exe --version exited with code $($versionProc.ExitCode)"
}
Write-Host "--version: exit code 0"

if ([string]::IsNullOrWhiteSpace($DataDir)) {
    $DataDir = Join-Path $env:RUNNER_TEMP ("havoc-smoke-" + [guid]::NewGuid().ToString("N"))
}
if ($UseDefaultDataDir) {
    $log = Join-Path $DataDir "logs\havoc.log"
    if (Test-Path $log) { Remove-Item -Force $log }
    $argString = "--no-audio"
} else {
    if (Test-Path $DataDir) { Remove-Item -Recurse -Force $DataDir }
    New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
    $log = Join-Path $DataDir "logs\havoc.log"
    $argString = '--no-audio --data-dir "' + $DataDir + '"'
}

$proc = Start-Process -FilePath $exe -ArgumentList $argString -PassThru
try {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    $started = $false
    while ((Get-Date) -lt $deadline) {
        if ($proc.HasExited) {
            throw "Havoc.exe exited early with code $($proc.ExitCode)"
        }
        if (Test-Path $log) {
            $text = Get-Content -Path $log -Raw -ErrorAction SilentlyContinue
            if ($text -and $text -match "starting") {
                $started = $true
                break
            }
        }
        Start-Sleep -Milliseconds 500
    }
    if (-not $started) {
        throw "Havoc.exe did not write its startup log within $TimeoutSeconds seconds"
    }

    $logText = Get-Content -Path $log -Raw
    Write-Host "--- havoc.log ---"
    Write-Host $logText
    Write-Host "-----------------"
    if ($logText -notmatch "Havoc \d+\.\d+\.\d+ starting") {
        throw "Startup log line is missing from havoc.log"
    }
    if ($UseDefaultDataDir -and ($logText -notmatch [regex]::Escape($DataDir))) {
        throw "Havoc did not use the installed data folder $DataDir"
    }

    $packsDir = Join-Path $DataDir "packs"
    $packs = @(Get-ChildItem -Path $packsDir -Directory -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName "pack.json") })
    $wavs = @(Get-ChildItem -Path $packsDir -Recurse -Filter *.wav -ErrorAction SilentlyContinue)
    $mp3s = @(Get-ChildItem -Path $packsDir -Recurse -Filter *.mp3 -ErrorAction SilentlyContinue)
    $model = Join-Path $DataDir "models\vosk-model-small-en-us-0.15\conf\model.conf"
    Write-Host "Packs: $($packs.Count), WAV files: $($wavs.Count), MP3 files: $($mp3s.Count), Vosk model: $(Test-Path $model)"
    if ($packs.Count -ne 4) { throw "Expected 4 packs in the data folder, found $($packs.Count)" }
    if ($wavs.Count -ne 0 -or $mp3s.Count -ne 32) { throw "Expected 32 MP3 sound files and no WAVs in the data folder, found $($wavs.Count) WAV + $($mp3s.Count) MP3" }
    if (-not (Test-Path $model)) { throw "The Vosk model was not installed in the data folder" }

    Start-Sleep -Seconds 3
    if ($proc.HasExited) {
        throw "Havoc.exe exited unexpectedly with code $($proc.ExitCode)"
    }
    Write-Host "Smoke test OK."
}
finally {
    if ($proc -and -not $proc.HasExited) {
        & taskkill.exe /PID $proc.Id /T /F 2>$null | Out-Null
    }
    Get-Process -Name "Havoc" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
}
