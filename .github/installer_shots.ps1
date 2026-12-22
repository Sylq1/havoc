param([string]$Version = "1.1.1", [string]$Languages = "")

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
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdcBlt, uint nFlags);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool GetGUIThreadInfo(uint idThread, ref GUITHREADINFO lpgui);
    [DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
    public struct RECT { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)]
    public struct GUITHREADINFO {
        public int cbSize; public uint flags; public IntPtr hwndActive, hwndFocus, hwndCapture, hwndMenuOwner, hwndMoveSize, hwndCaret; public RECT rcCaret;
    }
}
"@

function Get-Text($h) {
    $sb = [System.Text.StringBuilder]::new(512)
    [Win32]::GetWindowText($h, $sb, 512) | Out-Null
    return $sb.ToString()
}

function Find-InstallerWindow([int]$procId, [string]$exePath) {
    $exeBase = [System.IO.Path]::GetFileNameWithoutExtension($exePath)
    foreach ($p in Get-Process -ErrorAction SilentlyContinue) {
        $match = $false
        try {
            if ($p.Id -eq $procId -or $p.ProcessName -like "$exeBase*") { $match = $true }
            if (-not $match -and $p.Path -and ($p.Path -ieq $exePath)) { $match = $true }
        } catch {}
        if ($match) {
            try {
                $p.Refresh()
                if ($p.MainWindowHandle -ne [IntPtr]::Zero -and $p.MainWindowTitle.Length -gt 0) { return $p.MainWindowHandle }
            } catch {}
        }
    }
    $script:foundHwnd = [IntPtr]::Zero
    $cb = [Win32+EnumWindowsProc]{
        param($h, $l)
        if ([Win32]::IsWindowVisible($h)) {
            $t = Get-Text $h
            if ($t -match 'Havoc|Setup') { $script:foundHwnd = $h; return $false }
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
    return ($items -join ' | ')
}

function Has-VisibleProgress($hwnd) {
    $script:foundProgress = $false
    $cb = [Win32+EnumWindowsProc]{
        param($h, $l)
        if ([Win32]::IsWindowVisible($h)) {
            $cls = [System.Text.StringBuilder]::new(128)
            [Win32]::GetClassName($h, $cls, 128) | Out-Null
            if ($cls.ToString() -match 'Progress') { $script:foundProgress = $true; return $false }
        }
        return $true
    }
    [Win32]::EnumChildWindows($hwnd, $cb, [IntPtr]::Zero) | Out-Null
    return $script:foundProgress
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
    if ($w -le 0 -or $h -le 0) { return $false }
    $bmp = [System.Drawing.Bitmap]::new($w, $h)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    $ok = [Win32]::PrintWindow($hwnd, $hdc, 2)
    $g.ReleaseHdc($hdc)
    if (-not $ok) { $g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bmp.Size) }
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
    [Win32]::SetWindowPos($hwnd, [IntPtr](-2), 0, 0, 0, 0, 0x0003) | Out-Null
    return $true
}

function Send-Enter($hwnd) {
    [uint32]$wpid = 0
    $tid = [Win32]::GetWindowThreadProcessId($hwnd, [ref]$wpid)
    $gti = [Win32+GUITHREADINFO]::new()
    $gti.cbSize = [System.Runtime.InteropServices.Marshal]::SizeOf([type][Win32+GUITHREADINFO])
    [Win32]::GetGUIThreadInfo([uint32]$tid, [ref]$gti) | Out-Null
    $target = $hwnd
    if ($gti.hwndFocus -ne [IntPtr]::Zero) { $target = $gti.hwndFocus }
    [Win32]::PostMessage($target, 0x0100, [IntPtr]0x0D, [IntPtr]0x001C0001) | Out-Null
    Start-Sleep -Milliseconds 60
    [Win32]::PostMessage($target, 0x0101, [IntPtr]0x0D, [IntPtr]0xC01C0001) | Out-Null
}

$root = (Get-Location).Path
$outDir = Join-Path $root "installer-shots"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$log = Join-Path $outDir "log.txt"
"installer wizard screenshots version $Version" | Set-Content -Encoding UTF8 $log

$exe = Join-Path $env:TEMP "Havoc-Setup-$Version.exe"
$url = "https://github.com/Sylq1/havoc/releases/download/v$Version/Havoc-Setup-$Version.exe"
Invoke-WebRequest -Uri $url -OutFile $exe
Unblock-File -Path $exe -ErrorAction SilentlyContinue
$exeBase = [System.IO.Path]::GetFileNameWithoutExtension($exe)

if ($Languages.Trim().Length -gt 0) {
    $languageList = @($Languages.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne '' })
} else {
    $languageList = @("nl", "fr", "de", "es", "pl", "tr", "ru", "el", "ar", "he", "hi", "th", "ja", "ko", "zh_hans", "zh_hant")
}

foreach ($lang in $languageList) {
    $langDir = Join-Path $outDir $lang
    New-Item -ItemType Directory -Force -Path $langDir | Out-Null
    $installDir = Join-Path $env:TEMP "havoc-install-$lang"
    $setupLog = Join-Path $langDir "setup.log"
    Remove-Item -Recurse -Force $installDir -ErrorAction SilentlyContinue
    Remove-Item -Force $setupLog -ErrorAction SilentlyContinue
    try {
        Get-Process -Name "$exeBase*" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 300
        $proc = Start-Process -FilePath $exe -ArgumentList "/LANG=$lang", "/SP-", '/TASKS="!vbcable"', "/DIR=$installDir", "/NOICONS", "/LOG=$setupLog" -PassThru
        $hwnd = [IntPtr]::Zero
        for ($i = 0; $i -lt 60 -and $hwnd -eq [IntPtr]::Zero; $i++) {
            Start-Sleep -Milliseconds 500
            $hwnd = Find-InstallerWindow $proc.Id $exe
        }
        if ($hwnd -eq [IntPtr]::Zero) {
            $proc.Refresh()
            "$lang ERROR: main window not found exited=$($proc.HasExited) code=$(if ($proc.HasExited) { $proc.ExitCode } else { 'running' })" | Add-Content -Encoding UTF8 $log
            continue
        }
        Start-Sleep -Milliseconds 800
        foreach ($step in @("1-destination", "2-tasks", "3-ready")) {
            $hwnd = Find-InstallerWindow $proc.Id $exe
            if ($hwnd -eq [IntPtr]::Zero) { break }
            "$lang $step title='$(Get-Text $hwnd)' controls='$(Get-ChildSummary $hwnd)'" | Add-Content -Encoding UTF8 $log
            Save-Shot $hwnd (Join-Path $langDir "$step.png") | Out-Null
            Send-Enter $hwnd
            Start-Sleep -Milliseconds 1300
        }
        $proc.Refresh()
        $waited = 0
        while (-not (Test-Path (Join-Path $installDir "Havoc.exe")) -and $waited -lt 90 -and -not $proc.HasExited) {
            Start-Sleep -Milliseconds 500
            $proc.Refresh()
            $waited++
        }
        $settle = 0
        while ($settle -lt 90 -and -not $proc.HasExited) {
            if (Test-Path $setupLog) {
                try {
                    if (Select-String -Path $setupLog -Pattern 'Installation process succeeded' -Quiet -ErrorAction SilentlyContinue) { break }
                } catch {}
            }
            Start-Sleep -Milliseconds 500
            $settle++
        }
        Start-Sleep -Milliseconds 1500
        $hwnd = Find-InstallerWindow $proc.Id $exe
        if ($hwnd -ne [IntPtr]::Zero) {
            "$lang 4-finish title='$(Get-Text $hwnd)' controls='$(Get-ChildSummary $hwnd)' installed=$(Test-Path (Join-Path $installDir 'Havoc.exe'))" | Add-Content -Encoding UTF8 $log
            Save-Shot $hwnd (Join-Path $langDir "4-finish.png") | Out-Null
        } else {
            "$lang 4-finish ERROR: window gone installed=$(Test-Path (Join-Path $installDir 'Havoc.exe'))" | Add-Content -Encoding UTF8 $log
        }
        if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
    } catch {
        "$lang ERROR: $_" | Add-Content -Encoding UTF8 $log
    } finally {
        Get-Process -Name "$exeBase*" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 500
        $uninst = Join-Path $installDir "unins000.exe"
        if (Test-Path $uninst) {
            try {
                Start-Process -FilePath $uninst -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -PassThru -Wait | Out-Null
            } catch {}
            $waitUn = 0
            while ((Test-Path (Join-Path $installDir "Havoc.exe")) -and $waitUn -lt 40) {
                Start-Sleep -Milliseconds 500
                $waitUn++
            }
        }
        Start-Sleep -Milliseconds 300
        Remove-Item -Recurse -Force $installDir -ErrorAction SilentlyContinue
    }
}

Get-ChildItem -Recurse $outDir -Filter *.png | Select-Object FullName, Length | Format-Table -AutoSize | Out-String | Add-Content -Encoding UTF8 $log
