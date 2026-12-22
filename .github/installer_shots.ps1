param([string]$Version = "1.1.1")

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public class Win32 {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr hWndParent, EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);
    [DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
    public struct RECT { public int Left, Top, Right, Bottom; }
}
"@

function Get-Text($h) {
    $sb = [System.Text.StringBuilder]::new(512)
    [Win32]::GetWindowText($h, $sb, 512) | Out-Null
    return $sb.ToString()
}

function Find-MainWindow([int]$procId) {
    $script:foundHwnd = [IntPtr]::Zero
    $cb = [Win32+EnumWindowsProc]{
        param($h, $l)
        [uint32]$wpid = 0
        [Win32]::GetWindowThreadProcessId($h, [ref]$wpid) | Out-Null
        if ($wpid -eq $procId -and [Win32]::IsWindowVisible($h)) {
            $title = Get-Text $h
            if ($title.Length -gt 0) {
                $script:foundHwnd = $h
                return $false
            }
        }
        return $true
    }
    [Win32]::EnumWindows($cb, [IntPtr]::Zero) | Out-Null
    return $script:foundHwnd
}

function Get-ChildSummary($hwnd) {
    $items = [System.Collections.Generic.List[string]]::new()
    $cb = [Win32+EnumWindowsProc]{
        param($h, $l)
        if ([Win32]::IsWindowVisible($h)) {
            $cls = [System.Text.StringBuilder]::new(128)
            [Win32]::GetClassName($h, $cls, 128) | Out-Null
            $t = Get-Text $h
            if ($t.Length -gt 0) { $items.Add("$cls::$t") }
        }
        return $true
    }
    [Win32]::EnumChildWindows($hwnd, $cb, [IntPtr]::Zero) | Out-Null
    return ($items -join " | ")
}

function Activate-Window($hwnd) {
    [Win32]::ShowWindow($hwnd, 9) | Out-Null
    [Win32]::SetWindowPos($hwnd, [IntPtr](-1), 0, 0, 0, 0, 0x0003) | Out-Null
    [Win32]::SetForegroundWindow($hwnd) | Out-Null
    Start-Sleep -Milliseconds 300
}

function Save-Shot($hwnd, [string]$path) {
    Activate-Window $hwnd
    $r = [Win32+RECT]::new()
    [Win32]::GetWindowRect($hwnd, [ref]$r) | Out-Null
    $w = $r.Right - $r.Left
    $h = $r.Bottom - $r.Top
    $bmp = [System.Drawing.Bitmap]::new($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size)
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
    [Win32]::SetWindowPos($hwnd, [IntPtr](-2), 0, 0, 0, 0, 0x0003) | Out-Null
}

function Send-Enter($hwnd) {
    Activate-Window $hwnd
    [Win32]::keybd_event(0x0D, 0, 0, [UIntPtr]::Zero)
    [Win32]::keybd_event(0x0D, 0, 2, [UIntPtr]::Zero)
}

$root = (Get-Location).Path
$outDir = Join-Path $root "installer-shots"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$log = Join-Path $outDir "log.txt"
"installer wizard screenshots version $Version" | Set-Content -Encoding UTF8 $log

$exe = Join-Path $env:TEMP "Havoc-Setup-$Version.exe"
$url = "https://github.com/Sylq1/havoc/releases/download/v$Version/Havoc-Setup-$Version.exe"
Invoke-WebRequest -Uri $url -OutFile $exe

$languages = @("nl", "fr", "de", "es", "pl", "tr", "ru", "el", "ar", "he", "hi", "th", "ja", "ko", "zh_hans", "zh_hant")
foreach ($lang in $languages) {
    $langDir = Join-Path $outDir $lang
    New-Item -ItemType Directory -Force -Path $langDir | Out-Null
    $installDir = Join-Path $env:TEMP "havoc-install-$lang"
    Remove-Item -Recurse -Force $installDir -ErrorAction SilentlyContinue
    try {
        $proc = Start-Process -FilePath $exe -ArgumentList "/LANG=$lang", "/SP-", '/TASKS="!vbcable"', "/DIR=$installDir", "/NOICONS" -PassThru
        $hwnd = [IntPtr]::Zero
        for ($i = 0; $i -lt 60 -and $hwnd -eq [IntPtr]::Zero; $i++) {
            Start-Sleep -Milliseconds 500
            $hwnd = Find-MainWindow $proc.Id
        }
        if ($hwnd -eq [IntPtr]::Zero) {
            "$lang ERROR: main window not found" | Add-Content -Encoding UTF8 $log
            continue
        }
        Start-Sleep -Milliseconds 800
        foreach ($step in @("1-welcome", "2-destination", "3-tasks", "4-ready")) {
            "$lang $step title='$(Get-Text $hwnd)' controls='$(Get-ChildSummary $hwnd)'" | Add-Content -Encoding UTF8 $log
            Save-Shot $hwnd (Join-Path $langDir "$step.png")
            Send-Enter $hwnd
            Start-Sleep -Milliseconds 900
            $hwnd = Find-MainWindow $proc.Id
            if ($hwnd -eq [IntPtr]::Zero) { break }
        }
        if ($hwnd -ne [IntPtr]::Zero) {
            $waited = 0
            while (-not (Test-Path (Join-Path $installDir "Havoc.exe")) -and $waited -lt 120 -and -not $proc.HasExited) {
                Start-Sleep -Milliseconds 500
                $waited++
            }
            Start-Sleep -Milliseconds 1500
            $hwnd = Find-MainWindow $proc.Id
            if ($hwnd -ne [IntPtr]::Zero) {
                "$lang 5-finish title='$(Get-Text $hwnd)' controls='$(Get-ChildSummary $hwnd)' installed=$(Test-Path (Join-Path $installDir 'Havoc.exe'))" | Add-Content -Encoding UTF8 $log
                Save-Shot $hwnd (Join-Path $langDir "5-finish.png")
            } else {
                "$lang 5-finish ERROR: window gone installed=$(Test-Path (Join-Path $installDir 'Havoc.exe'))" | Add-Content -Encoding UTF8 $log
            }
        }
        if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
    } catch {
        "$lang ERROR: $_" | Add-Content -Encoding UTF8 $log
    } finally {
        Get-Process -Name "Havoc-Setup-$Version" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 300
        Remove-Item -Recurse -Force $installDir -ErrorAction SilentlyContinue
    }
}

Get-ChildItem -Recurse $outDir -Filter *.png | Select-Object FullName, Length | Format-Table -AutoSize | Out-String | Add-Content -Encoding UTF8 $log
