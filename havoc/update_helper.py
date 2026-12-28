"""Small standalone update helper: install, wait for the new app, roll back on failure.

The helper runs in its own process so the running Havoc executable is not
locked while the update replaces it.  On Windows frozen builds it is launched
as a hidden PowerShell script (the app exe cannot run Python); from a source
checkout and in tests the same logic runs in Python through this module.

Two modes are supported:

* ``installer`` - run the Inno Setup installer (``Havoc-Setup-<version>.exe``)
  silently.  The installer never touches ``settings.json`` or existing pack
  files, so settings, packs and hotkeys stay intact.
* ``replace`` - copy a fresh ``Havoc.exe`` from the verified portable ZIP over
  the current portable EXE.

Result files are plain JSON so the app can show what happened after a restart.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Sequence

RESULT_RUNNING = "running"
RESULT_SUCCESS = "success"
RESULT_ROLLED_BACK = "rolled_back"

INSTALLER_ARGS = ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
DEFAULT_TIMEOUT_S = 90.0

# The exact script written next to the config on Windows.  It must stay
# dependency-free (Windows PowerShell 5.1) and never show a console window.
WINDOWS_HELPER_SCRIPT = r"""param([Parameter(Mandatory=$true)][string]$ConfigPath)
$ErrorActionPreference = 'Stop'
try {
    $cfg = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
} catch {
    exit 2
}
# Do not leak PyInstaller one-file internals from the old app to the installer
# or the restarted app (stale _PYI_/_MEIPASS paths break a fresh one-file start).
Get-ChildItem Env: | Where-Object { $_.Name -like '_PYI_*' -or $_.Name -like '_MEIPASS*' } | ForEach-Object {
    try { Remove-Item -Path ("Env:" + $_.Name) -ErrorAction SilentlyContinue } catch {}
}
function Write-Result {
    param([hashtable]$Data)
    try {
        $Data | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $cfg.result -Encoding UTF8
    } catch {}
}
function Restore-Backup {
    if ($cfg.backup_exe -and (Test-Path -LiteralPath $cfg.backup_exe)) {
        Copy-Item -LiteralPath $cfg.backup_exe -Destination $cfg.target_exe -Force
    }
}
function Start-Target {
    if ($cfg.restart_exe -and (Test-Path -LiteralPath $cfg.restart_exe)) {
        $argList = @()
        if ($cfg.restart_args) { $argList = @($cfg.restart_args) }
        return Start-Process -FilePath $cfg.restart_exe -ArgumentList $argList -PassThru
    }
    return $null
}
$newProc = $null
try {
    if ([int]$cfg.old_pid -gt 0) {
        try {
            Wait-Process -Id ([int]$cfg.old_pid) -Timeout ([int]$cfg.old_wait_s) -ErrorAction SilentlyContinue
        } catch {}
        # Let PyInstaller's one-file bootloader release the exe and temp files.
        Start-Sleep -Milliseconds 2000
    }
    Write-Result @{ status = 'running'; target_version = [string]$cfg.version }
    $code = 0
    if ([string]$cfg.mode -eq 'replace') {
        $source = [string]$cfg.replacement_exe
        if (-not $source -or -not (Test-Path -LiteralPath $source)) {
            Restore-Backup
            Start-Target | Out-Null
            Write-Result @{ status = 'rolled_back'; installer_exit = -1; reason = 'replacement_missing'; target_version = [string]$cfg.version }
            exit 0
        }
        Copy-Item -LiteralPath $source -Destination ([string]$cfg.target_exe) -Force
    } else {
        $arguments = @($cfg.installer_args)
        $installer = Start-Process -FilePath ([string]$cfg.installer) -ArgumentList $arguments -PassThru -Wait
        $code = [int]$installer.ExitCode
    }
    if ($code -ne 0) {
        Restore-Backup
        Start-Target | Out-Null
        Write-Result @{ status = 'rolled_back'; installer_exit = $code; reason = 'installer_failed'; target_version = [string]$cfg.version }
        exit 0
    }
    $newProc = Start-Target
    $deadline = (Get-Date).AddSeconds([double]$cfg.timeout_s)
    $started = $false
    while ((Get-Date) -lt $deadline) {
        if (Test-Path -LiteralPath $cfg.success_marker) {
            $started = $true
            break
        }
        if ($newProc -ne $null -and $newProc.HasExited -and $newProc.ExitCode -ne 0) {
            break
        }
        Start-Sleep -Milliseconds 250
    }
    if ($started) {
        # Keep the previous executable as a rollback backup (also shown in diagnostics).
        Write-Result @{ status = 'success'; installer_exit = $code; target_version = [string]$cfg.version }
    } else {
        if ($newProc -ne $null -and -not $newProc.HasExited) {
            try { Stop-Process -Id $newProc.Id -Force -ErrorAction SilentlyContinue } catch {}
            try { Wait-Process -Id $newProc.Id -Timeout 5 -ErrorAction SilentlyContinue } catch {}
        }
        Restore-Backup
        Start-Target | Out-Null
        Write-Result @{ status = 'rolled_back'; installer_exit = $code; reason = 'new_version_not_started'; target_version = [string]$cfg.version }
    }
} catch {
    if ($newProc -ne $null -and -not $newProc.HasExited) {
        try { Stop-Process -Id $newProc.Id -Force -ErrorAction SilentlyContinue } catch {}
    }
    try { Restore-Backup } catch {}
    try { Start-Target | Out-Null } catch {}
    $reason = [string]$_.Exception.Message
    if ([string]$cfg.mode -eq 'replace') { $reason = 'replace_failed: ' + $reason }
    Write-Result @{ status = 'rolled_back'; installer_exit = -1; reason = $reason; target_version = [string]$cfg.version }
}
exit 0
"""


class UpdateHelperError(Exception):
    """The helper could not even be started or configured."""


def write_json_atomic(path: Path | str, data: dict[str, Any]) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, target)
    return target


def read_json(path: Path | str) -> dict[str, Any] | None:
    try:
        target = Path(path)
        if target.stat().st_size > 2 * 1024 * 1024:
            return None
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not handle:
                return False
            try:
                code = ctypes.c_ulong(0)
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return False
                return code.value == STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def wait_for_process_exit(pid: int, timeout_s: float, *, sleeper: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> bool:
    if pid <= 0:
        return True
    deadline = clock() + max(0.0, timeout_s)
    while clock() < deadline:
        if not _pid_alive(pid):
            return True
        sleeper(0.05)
    return not _pid_alive(pid)


def restore_backup(config: dict[str, Any]) -> bool:
    backup = Path(str(config.get("backup_exe") or ""))
    target = Path(str(config.get("target_exe") or ""))
    if not backup.is_file() or not str(target):
        return False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".rollback.tmp")
        shutil.copy2(backup, tmp)
        os.replace(tmp, target)
        return True
    except OSError:
        return False


def clean_restart_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """Return an environment without PyInstaller one-file internal variables.

    The helper is started from inside the old frozen app, so it inherits
    ``_PYI_*`` / ``_MEIPASS*`` variables that point at the old temporary
    extraction folder.  A freshly launched one-file executable must not see
    them, otherwise it thinks it is the old child process and never starts
    Python.
    """
    cleaned = dict(os.environ if env is None else env)
    for key in list(cleaned):
        if key.startswith("_PYI_") or key.startswith("_MEIPASS"):
            cleaned.pop(key, None)
    return cleaned


def launch_target(config: dict[str, Any], *, popen: Callable[..., Any] = subprocess.Popen) -> Any:
    restart = str(config.get("restart_exe") or "")
    if not restart or not Path(restart).exists():
        return None
    args = [restart]
    extra = config.get("restart_args") or []
    if isinstance(extra, (list, tuple)):
        args.extend(str(a) for a in extra if str(a))
    try:
        return popen(args, env=clean_restart_env(), close_fds=True)
    except OSError:
        return None


def _terminate(proc: Any) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
    except Exception:
        pass
    try:
        proc.wait(timeout=3)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _replace_executable(source: Path, target: Path) -> None:
    """Atomically copy *source* over *target* (same folder, then rename)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".update.tmp")
    try:
        shutil.copy2(source, tmp)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def run_helper(
    config: dict[str, Any],
    *,
    run_installer: Callable[[str, Sequence[str]], int] | None = None,
    popen: Callable[..., Any] = subprocess.Popen,
    sleeper: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    pid_alive: Callable[[int], bool] | None = None,
) -> dict[str, Any]:
    """Run one install attempt and return the result dictionary.

    ``run_installer`` is injectable for tests; by default the installer is
    started with the standard silent flags and waited for.
    """
    result_path = Path(str(config["result"]))
    marker = Path(str(config["success_marker"]))
    timeout_s = float(config.get("timeout_s") or DEFAULT_TIMEOUT_S)
    args = [str(a) for a in (config.get("installer_args") or INSTALLER_ARGS)]
    mode = str(config.get("mode") or "installer")

    def finish(result: dict[str, Any]) -> dict[str, Any]:
        result = dict(result)
        result.setdefault("target_version", str(config.get("version") or ""))
        result.setdefault("finished_at", time.time())
        try:
            write_json_atomic(result_path, result)
        except OSError:
            pass
        return result

    def rollback(reason: str, code: int, proc: Any = None) -> dict[str, Any]:
        _terminate(proc)
        restored = restore_backup(config)
        launch_target(config, popen=popen)
        return finish(
            {
                "status": RESULT_ROLLED_BACK,
                "reason": reason,
                "installer_exit": int(code),
                "restored": bool(restored),
            }
        )

    write_json_atomic(result_path, {"status": RESULT_RUNNING, "target_version": str(config.get("version") or "")})

    old_pid = int(config.get("old_pid") or 0)
    if old_pid > 0:
        alive = pid_alive or _pid_alive
        deadline = clock() + float(config.get("old_wait_s") or 30.0)
        while clock() < deadline and alive(old_pid):
            sleeper(0.05)
        # PyInstaller's one-file bootloader may need a moment to release the exe.
        sleeper(2.0)

    try:
        if mode == "replace":
            replacement = Path(str(config.get("replacement_exe") or ""))
            target = Path(str(config.get("target_exe") or ""))
            if not replacement.is_file() or not str(target):
                return rollback("replacement_missing", -1)
            try:
                _replace_executable(replacement, target)
            except OSError as exc:
                return rollback(f"replace_failed: {exc}", -1)
            code = 0
        elif run_installer is not None:
            code = int(run_installer(str(config["installer"]), args))
        else:
            proc = subprocess.run([str(config["installer"]), *args], check=False)
            code = int(proc.returncode)
    except Exception as exc:  # installer missing, not executable, ...
        return rollback(f"installer_error: {exc}", -1)

    if code != 0:
        return rollback("installer_failed", code)

    try:
        if marker.exists():
            marker.unlink()
    except OSError:
        pass

    new_proc = launch_target(config, popen=popen)
    deadline = clock() + timeout_s
    started = False
    while clock() < deadline:
        if marker.exists():
            started = True
            break
        if new_proc is not None:
            rc = getattr(new_proc, "poll", lambda: None)()
            if rc is not None and int(rc) != 0:
                break
        sleeper(0.05)

    if started:
        # Keep the backup of the previous version; cleanup_update_cache removes
        # stale backups after a week.
        return finish({"status": RESULT_SUCCESS, "installer_exit": code})

    return rollback("new_version_not_started", code, proc=new_proc)


def default_config(
    *,
    installer: Path | str = "",
    replacement_exe: Path | str = "",
    target_exe: Path | str,
    backup_exe: Path | str,
    restart_exe: Path | str,
    success_marker: Path | str,
    result: Path | str,
    version: str,
    mode: str = "installer",
    old_pid: int = 0,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    old_wait_s: float = 30.0,
    restart_args: Sequence[str] | None = None,
) -> dict[str, Any]:
    return {
        "mode": str(mode),
        "installer": str(installer) if installer else "",
        "replacement_exe": str(replacement_exe) if replacement_exe else "",
        "installer_args": list(INSTALLER_ARGS),
        "target_exe": str(target_exe),
        "backup_exe": str(backup_exe),
        "restart_exe": str(restart_exe),
        "restart_args": list(restart_args or []),
        "success_marker": str(success_marker),
        "result": str(result),
        "version": str(version),
        "old_pid": int(old_pid),
        "old_wait_s": float(old_wait_s),
        "timeout_s": float(timeout_s),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Havoc update helper")
    parser.add_argument("config", help="path to apply_update.json")
    ns = parser.parse_args(argv)
    config = read_json(ns.config)
    if not config:
        return 2
    run_helper(config)
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry
    sys.exit(main())
