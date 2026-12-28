# Windows CI script for Havoc (called by .github/workflows/build-release.yml).
#
# Copies the 32 owner-supplied original MP3s into the default packs (0 WAVs), downloads the Vosk model,
# runs the tests, builds Havoc.exe and the Inno Setup installer, smoke-tests
# both, tests the silent install/uninstall, creates the portable ZIP and the
# license bundle, and publishes every asset when run for a v* tag.
# See THIRD-PARTY.md: the default sounds are owner-supplied originals copied byte-for-byte; VB-Cable is never bundled.

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

function Invoke-Checked {
    param([string]$What, [scriptblock]$Block)
    & $Block
    if ($LASTEXITCODE -ne 0) { throw "$What failed with exit code $LASTEXITCODE" }
}

$version = (Select-String -Path havoc/__init__.py -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
Write-Host "Havoc version: $version"

# --- 1. Python dependencies ------------------------------------------------
Invoke-Checked "pip install" { python -m pip install --upgrade pip; python -m pip install -r requirements-dev.txt }

# --- 2. Original default sounds, Vosk model, icons -------------------------
New-Item -ItemType Directory -Force -Path dist/release | Out-Null
Invoke-Checked "download_model.py" { python scripts/download_model.py }
Invoke-Checked "generate_default_sounds.py" { python scripts/generate_default_sounds.py --force }
Invoke-Checked "make_icon.py" { python scripts/make_icon.py }

$packs = @(Get-ChildItem data/packs -Directory | Where-Object { Test-Path (Join-Path $_.FullName "pack.json") })
$wavs = @(Get-ChildItem data/packs -Recurse -Filter *.wav)
$mp3s = @(Get-ChildItem data/packs -Recurse -Filter *.mp3)
Write-Host "Data: $($packs.Count) packs, $($wavs.Count) WAV + $($mp3s.Count) MP3 files"
if ($packs.Count -ne 4) { throw "Expected 4 default packs, found $($packs.Count)" }
if ($wavs.Count -ne 0) { throw "Expected no default WAV files, found $($wavs.Count)" }
if ($mp3s.Count -ne 32) { throw "Expected 32 owner-supplied default MP3 files, found $($mp3s.Count)" }
if (-not (Test-Path data/models/vosk-model-small-en-us-0.15/conf/model.conf)) { throw "The Vosk model is missing" }
if (-not (Test-Path assets/havoc.ico)) { throw "assets/havoc.ico is missing" }

$stage = Join-Path $env:RUNNER_TEMP "havoc-data"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
Copy-Item -Recurse -Path data/packs -Destination (Join-Path $stage "packs")
Compress-Archive -Path (Join-Path $stage "packs") -DestinationPath dist/release/havoc-data-packs.zip -Force
Compress-Archive -Path data/models/vosk-model-small-en-us-0.15 -DestinationPath dist/release/vosk-model-small-en-us-0.15.zip -Force
Copy-Item -Path assets/havoc.ico, assets/havoc.png -Destination $stage
Compress-Archive -Path (Join-Path $stage "havoc.ico"), (Join-Path $stage "havoc.png") -DestinationPath dist/release/havoc-icons.zip -Force

# --- 3. Tests, Havoc.exe and its smoke test --------------------------------
Invoke-Checked "pytest" { python -m pytest tests -q }
Invoke-Checked "PyInstaller" { python -m PyInstaller --noconfirm --clean havoc.spec }
if (-not (Test-Path dist/Havoc.exe)) { throw "dist/Havoc.exe was not created" }
./scripts/smoke_test_exe.ps1 -ExePath dist/Havoc.exe

# --- 4. Inno Setup installer, silent install and uninstall test ------------
$iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
if ($iscc) {
    $isccPath = $iscc.Source
} else {
    choco install innosetup -y --no-progress
    $isccPath = (Get-ChildItem "${env:ProgramFiles(x86)}", "$env:ProgramFiles" -Filter "ISCC.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
}
if (-not $isccPath) { throw "ISCC.exe was not found" }
Write-Host "Inno Setup compiler: $isccPath"
& $isccPath "/DAppVersion=$version" "/DStageDir=$($PWD.Path)" "installer\havoc.iss"
if ($LASTEXITCODE -ne 0) { throw "ISCC failed with exit code $LASTEXITCODE" }

$setup = (Resolve-Path "dist/installer/Havoc-Setup-$version.exe").Path
$setupLog = Join-Path $env:RUNNER_TEMP "havoc-setup.log"
$p = Start-Process -FilePath $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=$setupLog" -PassThru -Wait
Write-Host "Installer exit code: $($p.ExitCode)"
if (Test-Path $setupLog) {
    Get-Content $setupLog | Where-Object { $_ -match "VB-Cable|error|Failed" } | Select-Object -Last 30 | ForEach-Object { Write-Host $_ }
}
if ($p.ExitCode -ne 0) { throw "The installer failed with exit code $($p.ExitCode)" }

$app = Join-Path $env:ProgramFiles "Havoc"
$required = @("Havoc.exe", "packs\arcade-classics\pack.json", "models\vosk-model-small-en-us-0.15\conf\model.conf", "assets\havoc.ico", "README.md", "LICENSE", "THIRD-PARTY.md", "licenses\LGPL-3.0.txt", "licenses\GPL-3.0.txt")
foreach ($rel in $required) {
    if (-not (Test-Path (Join-Path $app $rel))) { throw "Installed file missing: $rel" }
}
$installedWavs = @(Get-ChildItem (Join-Path $app "packs") -Recurse -Filter *.wav)
$installedMp3s = @(Get-ChildItem (Join-Path $app "packs") -Recurse -Filter *.mp3)
Write-Host "Installed sound files: $($installedWavs.Count) WAV + $($installedMp3s.Count) MP3"
if ($installedWavs.Count -ne 0 -or $installedMp3s.Count -ne 32) { throw "Expected 32 installed MP3 sound files and no WAVs, found $($installedWavs.Count) WAV + $($installedMp3s.Count) MP3" }

$shortcut = Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs\Havoc\Havoc.lnk"
if (-not (Test-Path $shortcut)) { throw "The Start Menu shortcut is missing: $shortcut" }
$vb = (Test-Path (Join-Path $env:ProgramFiles "VB\CABLE")) -or (Test-Path "HKLM:\SYSTEM\CurrentControlSet\Services\VB-Cable") -or (Test-Path "HKLM:\SOFTWARE\VB-Audio\Cable")
Write-Host "VB-Cable after install: $vb"
if (-not $vb) { throw "VB-Cable was not installed by the installer" }

./scripts/smoke_test_exe.ps1 -ExePath (Join-Path $app "Havoc.exe") -DataDir $app -UseDefaultDataDir

Get-Process -Name "Havoc" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
$uninst = Join-Path $app "unins000.exe"
if (Test-Path $uninst) {
    $ulog = Join-Path $env:RUNNER_TEMP "havoc-uninstall.log"
    $u = Start-Process -FilePath $uninst -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=$ulog" -PassThru -Wait
    Write-Host "Uninstaller exit code: $($u.ExitCode)"
    if ($u.ExitCode -ne 0) { throw "The uninstaller failed with exit code $($u.ExitCode)" }
    $deadline = (Get-Date).AddSeconds(90)
    while ((Test-Path (Join-Path $app "Havoc.exe")) -and ((Get-Date) -lt $deadline)) {
      Start-Sleep -Milliseconds 500
    }
    if (Test-Path (Join-Path $app "Havoc.exe")) {
      if (Test-Path $ulog) { Get-Content $ulog | Select-Object -Last 30 | ForEach-Object { Write-Host $_ } }
      throw "Havoc.exe still exists after the uninstall"
    }
    Write-Host "Uninstall: OK"
}

# --- 5. Portable ZIP and license bundle ------------------------------------
Copy-Item -Path "dist/installer/Havoc-Setup-$version.exe" -Destination "dist/release/Havoc-Setup-$version.exe" -Force
Compress-Archive -Path dist/Havoc.exe, README.md, LICENSE, THIRD-PARTY.md, licenses -DestinationPath "dist/release/Havoc-$version-portable.zip" -Force
Compress-Archive -Path LICENSE, THIRD-PARTY.md, licenses -DestinationPath dist/release/havoc-licenses.zip -Force
Get-ChildItem dist/release | Select-Object Name, Length | Format-Table -AutoSize | Out-String | Write-Host

# --- 6. Publish the GitHub Release for v* tags -----------------------------
if ($env:GITHUB_REF -like "refs/tags/v*") {
    $tag = $env:GITHUB_REF_NAME
    $files = @(
        "dist/release/Havoc-Setup-$version.exe",
        "dist/release/Havoc-$version-portable.zip",
        "dist/release/havoc-licenses.zip",
        "dist/release/havoc-data-packs.zip",
        "dist/release/vosk-model-small-en-us-0.15.zip",
        "dist/release/havoc-icons.zip"
    )
    foreach ($f in $files) { if (-not (Test-Path $f)) { throw "Release asset missing: $f" } }
    gh release view $tag 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        $notes = "Havoc $version for Windows 10/11 (64-bit) - free edition.`n`nDownload Havoc-Setup-$version.exe and follow the wizard. The installer puts Havoc in C:\Program Files\Havoc, includes the 4 original sound packs (32 owner-supplied original MP3s) and the Vosk speech model, offers to install VB-Cable from vb-audio.com when it is missing (donationware by VB-Audio, www.vb-cable.com - not bundled), and can start Havoc right away.`n`nNew in ${version}:`n- Automatic updates: Havoc checks the latest release of Sylq1/havoc on GitHub at startup, every few hours and when Settings opens. A newer release is downloaded from this repository over HTTPS, verified against the release asset SHA-256 digest, installed silently and Havoc restarts automatically. If an update fails, the previous version keeps running and the update is rolled back. Settings, packs and hotkeys are kept. Settings > UPDATES also has a manual Check for updates button and shows the current version. No account, no license, no telemetry.`n- New dark neon Voicemod-style look with the large microphone button, live waveform and soundboard cards.`n- Sound fidelity: all 32 pack MP3s are byte-for-byte originals (no re-encode); playback keeps the original waveform up to one linear volume gain.`n- Cleanup of leftover Pro references and robustness fixes for first start and loading settings.`n`nThis release is the free MIT edition: the 32 built-in sounds in 4 packs stay, with editable hotkeys, volume trim, cooldown and on/off per sound. Your own sounds, custom packs, a trigger editor and advanced tuning are planned for the separate Havoc Pro edition. See README.md and CHANGELOG.md for details.`n`nLicenses: MIT for Havoc; the 32 default sounds are owner-supplied original MP3s included with permission; notices and license texts are in THIRD-PARTY.md and havoc-licenses.zip."
        gh release create $tag --title "Havoc $version" --notes $notes --latest
        if ($LASTEXITCODE -ne 0) { throw "gh release create failed" }
    }
    gh release upload $tag @files --clobber
    if ($LASTEXITCODE -ne 0) { throw "gh release upload failed" }
    gh release view $tag --json 'name,tagName,isDraft,isPrerelease,assets' --jq '{name, tagName, isDraft, isPrerelease, assets: [.assets[] | {name, size}]}'
}
