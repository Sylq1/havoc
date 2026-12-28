"""Automatic updates for Havoc Free from the public GitHub releases.

The app asks the public GitHub API for the newest release of ``Sylq1/havoc``
(HTTPS only).  When its tag is newer than the running version, the matching
release asset is downloaded: ``Havoc-Setup-<version>.exe`` for an installed
copy or ``Havoc-<version>-portable.zip`` for the portable EXE.  The SHA-256
digest from the release asset (``sha256:...``) is checked before anything is
installed.  The update is installed silently by the external helper, Havoc
restarts, and the helper rolls back to the previous EXE when the installer or
the new version fails.

No account, license, machine id or telemetry is involved.  The only network
requests are the GitHub release check and the asset download.
"""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from . import __version__
from .i18n import tr
from .paths import program_files_dir
from .update_helper import (
    DEFAULT_TIMEOUT_S as UPDATE_HELPER_TIMEOUT_S,
    WINDOWS_HELPER_SCRIPT,
    default_config as _helper_config,
    read_json as _read_helper_json,
    write_json_atomic as _write_helper_json,
)

log = logging.getLogger("havoc.updater")

UPDATE_REPO_OWNER = "Sylq1"
UPDATE_REPO_NAME = "havoc"
UPDATE_API_URL = f"https://api.github.com/repos/{UPDATE_REPO_OWNER}/{UPDATE_REPO_NAME}/releases/latest"
UPDATE_CHECK_INTERVAL_S = 6 * 3600
UPDATE_STATE_FILENAME = "update_state.json"
USER_AGENT = f"Havoc/{__version__} (+https://github.com/{UPDATE_REPO_OWNER}/{UPDATE_REPO_NAME})"
CHECK_TIMEOUT_S = 20.0
DOWNLOAD_TIMEOUT_S = 120.0
MAX_RELEASE_JSON_BYTES = 2 * 1024 * 1024
MAX_UPDATE_BYTES = 512 * 1024 * 1024
MAX_PORTABLE_EXE_BYTES = 256 * 1024 * 1024
DOWNLOAD_HOSTS = frozenset(
    {
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
    }
)
API_HOST = "api.github.com"
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_RELEASE_PATH_PREFIX = f"/{UPDATE_REPO_OWNER}/{UPDATE_REPO_NAME}/releases/download/".lower()

INCOMPLETE_RESPONSE = "The update server returned an incomplete response."
WRONG_SOURCE = "The update file does not come from Sylq1/havoc."
CANNOT_UPDATE = "This release cannot be updated automatically. Download it from GitHub."
CHECKSUM_FAILED = "The downloaded update failed the SHA-256 check."
FILE_INCOMPLETE = "The update file is incomplete. Try again later."
NO_UPDATE = "There is no update to download."
DOWNLOAD_FAILED = "The update could not be downloaded: {error}"
SAVE_FAILED = "The update could not be saved. Check free disk space and folder permissions, then try again."
BACKUP_FAILED = "The current version could not be backed up before installing the update."
APP_PATH_UNKNOWN = "The running app path could not be determined for a safe update."
LAUNCH_FAILED = "The update could not be started: {error}"
WINDOWS_ONLY = "Automatic installation is only available on Windows."
REACH_FAILED = "Could not reach GitHub. Check your internet connection and try again."


class UpdateError(RuntimeError):
    """Update check, download or installation failed."""

    def __init__(self, code: str, message: str = "") -> None:
        self.code = code
        self.message = message or code
        super().__init__(self.message)


def restart_args_from_argv(argv: Sequence[str]) -> list[str]:
    """Keep safe startup flags when the update helper restarts the app.

    ``--no-audio`` and an explicit ``--data-dir`` must survive an update so the
    restarted app uses the same data folder (important for tests, portable
    setups and custom data folders).
    """
    result: list[str] = []
    args = list(argv[1:])
    index = 0
    while index < len(args):
        arg = str(args[index])
        if arg == "--no-audio":
            result.append(arg)
        elif arg == "--data-dir" and index + 1 < len(args):
            result.extend([arg, str(args[index + 1])])
            index += 1
        elif arg.startswith("--data-dir=") and len(arg) > len("--data-dir="):
            result.append(arg)
        index += 1
    return result


@dataclass
class UpdateInfo:
    available: bool = False
    version: str = ""
    tag: str = ""
    changelog: str = ""
    url: str = ""
    sha256: str = ""
    size_bytes: int = 0
    published_at: str = ""
    asset_name: str = ""
    current_version: str = __version__
    reason: str = ""            # update_available | up_to_date | throttled | error
    message: str = ""
    checked_at: float = 0.0
    automatic: bool = False

    def __bool__(self) -> bool:
        return bool(self.available)


def parse_version(raw: str) -> tuple[int, ...]:
    text = str(raw or "").strip().lstrip("vV")
    match = re.match(r"^(\d+(?:\.\d+)*)", text)
    if not match:
        return (0,)
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(candidate: str, current: str) -> bool:
    a = list(parse_version(candidate))
    b = list(parse_version(current))
    width = max(len(a), len(b))
    a += [0] * (width - len(a))
    b += [0] * (width - len(b))
    return tuple(a) > tuple(b)


def update_asset_name(version: str, mode: str) -> str:
    """Release asset that matches the running copy of Havoc."""
    safe_version = re.sub(r"[^0-9A-Za-z._-]+", "-", str(version or "")) or "0.0.0"
    if mode == "portable":
        return f"Havoc-{safe_version}-portable.zip"
    return f"Havoc-Setup-{safe_version}.exe"


def detect_install_mode(app_exe: Path | str | None) -> str:
    """Return ``installer`` for an installed copy and ``portable`` otherwise."""
    if app_exe is None:
        return "portable"
    exe = Path(app_exe)
    try:
        if (exe.parent / "unins000.exe").is_file():
            return "installer"
        if os.path.normcase(str(exe.parent.resolve())) == os.path.normcase(
            str(program_files_dir().resolve())
        ):
            return "installer"
    except OSError:
        pass
    return "portable"


def _validate_release_download_url(url: str, tag: str, asset_name: str) -> str:
    """Allow only HTTPS download links for a release asset of Sylq1/havoc."""
    text = str(url or "").strip()
    parts = urllib.parse.urlsplit(text)
    bad = UpdateError("invalid_url", tr(WRONG_SOURCE))
    if parts.scheme.lower() != "https" or not parts.netloc:
        raise bad
    if (parts.hostname or "").lower() != "github.com":
        raise bad
    path = urllib.parse.unquote(parts.path)
    if not path.lower().startswith(_RELEASE_PATH_PREFIX):
        raise bad
    segments = [segment for segment in path.split("/") if segment]
    if (
        len(segments) != 6
        or segments[0].lower() != UPDATE_REPO_OWNER.lower()
        or segments[1].lower() != UPDATE_REPO_NAME.lower()
        or segments[2] != "releases"
        or segments[3] != "download"
        or segments[4] != str(tag or "")
        or segments[5] != str(asset_name or "")
    ):
        raise bad
    return text


def _validate_final_download_url(url: str) -> str:
    """Redirects must stay on HTTPS hosts owned by GitHub."""
    parts = urllib.parse.urlsplit(str(url or ""))
    host = (parts.hostname or "").lower()
    if parts.scheme.lower() != "https" or not parts.netloc or host not in DOWNLOAD_HOSTS:
        raise UpdateError("invalid_url", tr(WRONG_SOURCE))
    return str(url)


def _validate_api_url(url: str) -> str:
    parts = urllib.parse.urlsplit(str(url or ""))
    if parts.scheme.lower() != "https" or (parts.hostname or "").lower() != API_HOST:
        raise UpdateError("invalid_response", tr(INCOMPLETE_RESPONSE))
    return str(url)


def _default_transport(url: str, headers: dict[str, str] | None = None) -> bytes:
    """Fetch the GitHub release JSON (HTTPS only, size limited)."""
    request_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    request_headers.update(headers or {})
    request = urllib.request.Request(_validate_api_url(url), headers=request_headers)
    with urllib.request.urlopen(request, timeout=CHECK_TIMEOUT_S) as response:
        final_url = str(getattr(response, "geturl", lambda: url)())
        _validate_api_url(final_url)
        data = response.read(MAX_RELEASE_JSON_BYTES + 1)
        if len(data) > MAX_RELEASE_JSON_BYTES:
            raise UpdateError("invalid_response", tr(INCOMPLETE_RESPONSE))
        return data


def _default_downloader(url: str, progress_cb: Callable[[int, int], None] | None = None) -> bytes:
    """Download the release asset into memory (used by tests/custom downloads)."""
    parts = urllib.parse.urlsplit(str(url or ""))
    if parts.scheme.lower() != "https" or (parts.hostname or "").lower() not in DOWNLOAD_HOSTS:
        raise UpdateError("invalid_url", tr(WRONG_SOURCE))
    request = urllib.request.Request(
        str(url), headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream"}
    )
    chunks: list[bytes] = []
    total = 0
    with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_S) as response:
        final_url = str(getattr(response, "geturl", lambda: url)())
        _validate_final_download_url(final_url)
        try:
            length = int(response.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            length = 0
        while True:
            chunk = response.read(262144)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > MAX_UPDATE_BYTES:
                raise UpdateError("too_large", tr(CANNOT_UPDATE))
            if progress_cb is not None:
                progress_cb(total, length)
    return b"".join(chunks)


def _is_disk_full(exc: OSError) -> bool:
    return getattr(exc, "errno", None) == errno.ENOSPC or getattr(exc, "winerror", None) in (39, 112)


def _save_error(exc: OSError) -> UpdateError:
    log.warning("Could not save update: %s", exc)
    return UpdateError("save_failed", tr(SAVE_FAILED))


def _unlink_quiet(path: Path | str) -> None:
    try:
        Path(path).unlink()
    except OSError:
        pass


def _sha256_file(path: Path, *, max_bytes: int = MAX_UPDATE_BYTES) -> tuple[str, int]:
    hasher = hashlib.sha256()
    size = 0
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(262144)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise UpdateError("too_large", tr(CANNOT_UPDATE))
            hasher.update(chunk)
    return hasher.hexdigest().lower(), size


class UpdateManager:
    """Checks GitHub releases, verifies and downloads updates, then launches the helper."""

    def __init__(
        self,
        data_dir: Path | str,
        *,
        transport: Callable[[str, dict[str, str] | None], bytes] | None = None,
        downloader: Callable[[str, Callable[[int, int], None] | None], bytes] | None = None,
        clock: Callable[[], float] = time.time,
        launcher: Callable[[Path], Any] | None = None,
        current_version: str = __version__,
        interval_s: float = UPDATE_CHECK_INTERVAL_S,
        state_path: Path | str | None = None,
        app_exe: Path | str | None = None,
        helper_launcher: Callable[[Path], Any] | None = None,
        mode: str | None = None,
        auto_checks_enabled: bool | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._transport = transport or _default_transport
        self._downloader = downloader or _default_downloader
        self._launcher = launcher
        self._clock = clock
        self.current_version = str(current_version)
        self.interval_s = float(interval_s)
        self.state_path = Path(state_path) if state_path else self.data_dir / "cache" / UPDATE_STATE_FILENAME
        self._lock = threading.RLock()
        self._state = self._load_state()
        if app_exe is not None:
            self.app_exe: Path | None = Path(app_exe)
        elif getattr(sys, "frozen", False):
            self.app_exe = Path(sys.executable)
        else:
            self.app_exe = None
        if mode in ("installer", "portable"):
            self.mode = str(mode)
        else:
            self.mode = detect_install_mode(self.app_exe)
        if auto_checks_enabled is None:
            auto_checks_enabled = bool(getattr(sys, "frozen", False))
        self.auto_checks_enabled = bool(auto_checks_enabled)
        self._helper_launcher = helper_launcher
        self.update_dir = self.data_dir / "cache" / "updates"
        self.result_path = self.update_dir / "update_result.json"
        self.success_marker = self.update_dir / "update_started.json"
        self.config_path = self.update_dir / "apply_update.json"
        self.pending_path = self.update_dir / "pending_update.json"
        self.rollback_dir = self.update_dir / "rollback"

    # ------------------------------------------------------------------ state
    def _load_state(self) -> dict[str, Any]:
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (OSError, ValueError, TypeError, RecursionError):
            return {}

    def _save_state(self) -> None:
        with self._lock:
            tmp: str | None = None
            try:
                self.state_path.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp = tempfile.mkstemp(
                    prefix=".update_state_", suffix=".tmp", dir=str(self.state_path.parent)
                )
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(json.dumps(self._state, indent=2))
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, self.state_path)
                tmp = None
            except OSError as exc:
                log.warning("Could not save update state: %s", exc)
            finally:
                if tmp:
                    _unlink_quiet(tmp)

    @property
    def last_check_at(self) -> float:
        try:
            return float(self._state.get("last_check_at") or 0.0)
        except (TypeError, ValueError):
            return 0.0

    def seconds_until_next_check(self) -> float:
        last = self.last_check_at
        if not last:
            return 0.0
        return max(0.0, self.interval_s - (float(self._clock()) - last))

    def auto_check_due(self) -> bool:
        """True when background checks are allowed and the interval has passed."""
        return bool(self.auto_checks_enabled and self.seconds_until_next_check() <= 0.0)

    # ------------------------------------------------------------------ check
    def check(self, *, force: bool = False) -> UpdateInfo:
        with self._lock:
            now = float(self._clock())
            current = self.current_version
            if (
                not force
                and self.last_check_at
                and (now - self.last_check_at) < self.interval_s
                and now >= self.last_check_at
            ):
                return UpdateInfo(
                    available=False,
                    reason="throttled",
                    current_version=current,
                    checked_at=self.last_check_at,
                )

            def fail(reason: str, message: str, code: str = "") -> UpdateInfo:
                self._state["last_check_at"] = now
                self._state["last_error"] = code or reason
                self._save_state()
                return UpdateInfo(
                    available=False,
                    reason=reason,
                    message=message,
                    current_version=current,
                    checked_at=now,
                )

            def up_to_date(version: str = "") -> UpdateInfo:
                self._state["last_check_at"] = now
                self._state["last_error"] = ""
                if version:
                    self._state["last_version"] = version
                self._save_state()
                return UpdateInfo(
                    available=False,
                    reason="up_to_date",
                    version=version,
                    current_version=current,
                    checked_at=now,
                )

            try:
                headers = {
                    "User-Agent": USER_AGENT,
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                }
                raw = self._transport(UPDATE_API_URL, headers)
            except UpdateError as exc:
                log.warning("Update check failed: %s", exc.message)
                return fail("error", exc.message or tr(REACH_FAILED), exc.code)
            except Exception as exc:
                log.warning("Update check failed: %s", exc)
                return fail("error", tr(REACH_FAILED), "network")
            try:
                text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
                data = json.loads(text)
            except (ValueError, UnicodeDecodeError, TypeError, RecursionError):
                return fail("error", tr(INCOMPLETE_RESPONSE), "invalid_response")
            if not isinstance(data, dict):
                return fail("error", tr(INCOMPLETE_RESPONSE), "invalid_response")
            if data.get("draft") is True or data.get("prerelease") is True:
                return up_to_date()
            raw_tag = data.get("tag_name")
            if not isinstance(raw_tag, str) or not raw_tag.strip():
                return fail("error", tr(INCOMPLETE_RESPONSE), "invalid_response")
            tag = raw_tag.strip()
            version = tag[1:] if tag[:1] in ("v", "V") else tag
            if not _VERSION_RE.fullmatch(version):
                return fail("error", tr(INCOMPLETE_RESPONSE), "invalid_response")
            body = data.get("body")
            if body is not None and not isinstance(body, str):
                return fail("error", tr(INCOMPLETE_RESPONSE), "invalid_response")
            published_at = data.get("published_at")
            if published_at is not None and not isinstance(published_at, str):
                return fail("error", tr(INCOMPLETE_RESPONSE), "invalid_response")
            if not is_newer(version, current):
                return up_to_date(version)

            asset_name = update_asset_name(version, self.mode)
            assets = data.get("assets")
            asset = None
            if isinstance(assets, list):
                asset = next(
                    (item for item in assets if isinstance(item, dict) and item.get("name") == asset_name),
                    None,
                )
            if asset is None:
                return fail("error", tr(CANNOT_UPDATE), "missing_asset")
            url = asset.get("browser_download_url")
            size = asset.get("size")
            digest = asset.get("digest")
            if not isinstance(url, str) or isinstance(size, bool) or not isinstance(size, int) or size < 0:
                return fail("error", tr(INCOMPLETE_RESPONSE), "invalid_response")
            if size > MAX_UPDATE_BYTES:
                return fail("error", tr(CANNOT_UPDATE), "too_large")
            if not isinstance(digest, str):
                return fail("error", tr(CANNOT_UPDATE), "missing_digest")
            digest = digest.strip().lower()
            if not digest.startswith("sha256:") or not _SHA256_RE.fullmatch(digest[7:]):
                return fail("error", tr(CANNOT_UPDATE), "missing_digest")
            sha256 = digest[7:]
            try:
                url = _validate_release_download_url(url, tag, asset_name)
            except UpdateError as exc:
                return fail("error", exc.message, exc.code)
            info = UpdateInfo(
                available=True,
                version=version,
                tag=tag,
                changelog=(body or "").strip(),
                url=url,
                sha256=sha256,
                size_bytes=size,
                published_at=published_at or "",
                asset_name=asset_name,
                current_version=current,
                reason="update_available",
                checked_at=now,
            )
            self._state["last_check_at"] = now
            self._state["last_error"] = ""
            self._state["last_version"] = version
            self._save_state()
            return info

    # --------------------------------------------------------------- download
    @staticmethod
    def _ensure_free_space(dest_dir: Path, needed_bytes: int) -> None:
        if not needed_bytes or needed_bytes <= 0:
            return
        try:
            free = shutil.disk_usage(str(dest_dir)).free
        except OSError:
            return
        if free < needed_bytes:
            raise UpdateError("disk_full", tr(SAVE_FAILED))

    def _download_streaming(self, info: UpdateInfo, dest_path: Path, progress_cb: Callable[[int, int], None] | None) -> None:
        """Stream the default download straight to disk while hashing (no full copy in RAM)."""
        url = _validate_release_download_url(info.url, info.tag, info.asset_name)
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream"}
        )
        hasher = hashlib.sha256()
        done = 0
        try:
            response_cm = urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_S)
        except UpdateError:
            raise
        except Exception as exc:
            raise UpdateError(
                "download_failed", tr(DOWNLOAD_FAILED, error=exc)
            ) from exc
        try:
            with response_cm as response:
                final_url = str(getattr(response, "geturl", lambda: url)())
                _validate_final_download_url(final_url)
                try:
                    length = int(response.headers.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    length = 0
                if length > MAX_UPDATE_BYTES or (info.size_bytes > 0 and length > info.size_bytes):
                    raise UpdateError("size_mismatch", tr(FILE_INCOMPLETE))
                try:
                    handle = open(dest_path, "wb")
                except OSError as exc:
                    raise _save_error(exc) from exc
                try:
                    while True:
                        try:
                            chunk = response.read(262144)
                        except Exception as exc:
                            raise UpdateError(
                                "download_failed", tr(DOWNLOAD_FAILED, error=exc)
                            ) from exc
                        if not chunk:
                            break
                        done += len(chunk)
                        if done > MAX_UPDATE_BYTES or (info.size_bytes > 0 and done > info.size_bytes):
                            raise UpdateError("size_mismatch", tr(FILE_INCOMPLETE))
                        hasher.update(chunk)
                        try:
                            handle.write(chunk)
                        except OSError as exc:
                            raise _save_error(exc) from exc
                        if progress_cb is not None:
                            progress_cb(done, length or info.size_bytes or 0)
                    try:
                        handle.flush()
                        os.fsync(handle.fileno())
                    except OSError as exc:
                        raise _save_error(exc) from exc
                finally:
                    try:
                        handle.close()
                    except OSError:
                        pass
        except UpdateError:
            raise
        except OSError as exc:
            raise _save_error(exc) from exc
        except Exception as exc:
            raise UpdateError("download_failed", tr(DOWNLOAD_FAILED, error=exc)) from exc
        if info.size_bytes > 0 and done != info.size_bytes:
            raise UpdateError("size_mismatch", tr(FILE_INCOMPLETE))
        if hasher.hexdigest().lower() != info.sha256.lower():
            raise UpdateError("checksum_mismatch", tr(CHECKSUM_FAILED))

    def download(self, info: UpdateInfo, *, progress_cb: Callable[[int, int], None] | None = None) -> Path:
        if not info.available or not info.url or not info.sha256:
            raise UpdateError("no_update", tr(NO_UPDATE))
        safe_version = re.sub(r"[^0-9A-Za-z._-]+", "-", info.version) or "update"
        asset_name = info.asset_name or update_asset_name(safe_version, self.mode)
        if not re.fullmatch(r"[0-9A-Za-z._-]+", asset_name):
            raise UpdateError("invalid_response", tr(INCOMPLETE_RESPONSE))
        tag = info.tag or f"v{safe_version}"
        _validate_release_download_url(info.url, tag, asset_name)
        dest_dir = self.update_dir

        if self._downloader is _default_downloader:
            tmp = ""
            try:
                dest_dir.mkdir(parents=True, exist_ok=True)
                self._ensure_free_space(dest_dir, info.size_bytes)
                dest = dest_dir / asset_name
                fd, tmp = tempfile.mkstemp(prefix=".update_", suffix=".tmp", dir=str(dest_dir))
                os.close(fd)
            except UpdateError:
                raise
            except OSError as exc:
                raise _save_error(exc) from exc
            try:
                self._download_streaming(info, Path(tmp), progress_cb)
                try:
                    os.replace(tmp, dest)
                    tmp = ""
                except OSError as exc:
                    raise _save_error(exc) from exc
            finally:
                if tmp:
                    _unlink_quiet(tmp)
        else:
            try:
                data = self._downloader(info.url, progress_cb)
            except UpdateError:
                raise
            except Exception as exc:
                raise UpdateError("download_failed", tr(DOWNLOAD_FAILED, error=exc)) from exc
            if not isinstance(data, (bytes, bytearray)):
                raise UpdateError("download_failed", tr(FILE_INCOMPLETE))
            data = bytes(data)
            if len(data) > MAX_UPDATE_BYTES:
                raise UpdateError("too_large", tr(CANNOT_UPDATE))
            if info.size_bytes > 0 and len(data) != info.size_bytes:
                raise UpdateError("size_mismatch", tr(FILE_INCOMPLETE))
            if hashlib.sha256(data).hexdigest().lower() != info.sha256.lower():
                raise UpdateError("checksum_mismatch", tr(CHECKSUM_FAILED))
            tmp = ""
            try:
                dest_dir.mkdir(parents=True, exist_ok=True)
                self._ensure_free_space(dest_dir, len(data))
                dest = dest_dir / asset_name
                fd, tmp = tempfile.mkstemp(prefix=".update_", suffix=".tmp", dir=str(dest_dir))
            except UpdateError:
                raise
            except OSError as exc:
                raise _save_error(exc) from exc
            try:
                try:
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(data)
                        handle.flush()
                        os.fsync(handle.fileno())
                except OSError as exc:
                    raise _save_error(exc) from exc
                try:
                    os.replace(tmp, dest)
                    tmp = ""
                except OSError as exc:
                    raise _save_error(exc) from exc
            finally:
                if tmp:
                    _unlink_quiet(tmp)
        self._state["last_downloaded"] = str(dest)
        self._save_state()
        return dest

    def prepare_replacement(self, archive_path: Path, info: UpdateInfo) -> Path:
        """Unpack ``Havoc.exe`` from the verified portable ZIP."""
        archive = Path(archive_path)
        if not archive.is_file():
            raise UpdateError("package_incomplete", tr(FILE_INCOMPLETE))
        if info.sha256:
            try:
                digest, _size = _sha256_file(archive)
            except OSError as exc:
                raise UpdateError("package_incomplete", tr(FILE_INCOMPLETE)) from exc
            if digest != info.sha256.lower():
                raise UpdateError("checksum_mismatch", tr(CHECKSUM_FAILED))
        safe_version = re.sub(r"[^0-9A-Za-z._-]+", "-", info.version) or "update"
        dest = self.update_dir / f"Havoc-{safe_version}.exe"
        tmp = dest.with_name(dest.name + ".tmp")
        try:
            self.update_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive) as zf:
                member = next(
                    (
                        item
                        for item in zf.infolist()
                        if not item.is_dir() and item.filename.replace("\\", "/").lower() == "havoc.exe"
                    ),
                    None,
                )
                if member is None or member.file_size <= 0 or member.file_size > MAX_PORTABLE_EXE_BYTES:
                    raise UpdateError("package_incomplete", tr(FILE_INCOMPLETE))
                with zf.open(member) as src, open(tmp, "wb") as out:
                    shutil.copyfileobj(src, out, 262144)
                    out.flush()
                    os.fsync(out.fileno())
            os.replace(tmp, dest)
        except UpdateError:
            _unlink_quiet(tmp)
            raise
        except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, RuntimeError, ValueError) as exc:
            _unlink_quiet(tmp)
            raise UpdateError("package_incomplete", tr(FILE_INCOMPLETE)) from exc
        return dest

    # ---------------------------------------------------------------- install
    def _default_launcher(self, path: Path) -> None:
        if os.name == "nt":
            subprocess.Popen([str(path), *UPDATE_HELPER_ARGS], close_fds=True)
            return
        raise UpdateError("unsupported_os", tr(WINDOWS_ONLY))

    def install_downloaded(self, path: Path) -> None:
        launcher = self._launcher or self._default_launcher
        try:
            launcher(Path(path))
        except UpdateError:
            raise
        except Exception as exc:
            raise UpdateError("launch_failed", tr(LAUNCH_FAILED, error=exc)) from exc

    @property
    def uses_rollback_helper(self) -> bool:
        """True when an update is applied by the external helper (real installs)."""
        if self._launcher is not None:
            return False
        if self._helper_launcher is not None:
            return True
        return bool(self.app_exe is not None and (os.name == "nt" or getattr(sys, "frozen", False)))

    def _default_helper_launcher(self, config_path: Path) -> None:
        if os.name != "nt":
            raise UpdateError("unsupported_os", tr(WINDOWS_ONLY))
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            script_path = self.update_dir / "apply_update.ps1"
            self.update_dir.mkdir(parents=True, exist_ok=True)
            if not script_path.is_file() or script_path.read_text(encoding="utf-8") != WINDOWS_HELPER_SCRIPT:
                script_path.write_text(WINDOWS_HELPER_SCRIPT, encoding="utf-8")
            subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-WindowStyle",
                    "Hidden",
                    "-File",
                    str(script_path),
                    "-ConfigPath",
                    str(config_path),
                ],
                close_fds=True,
                creationflags=creation_flags,
            )
        except UpdateError:
            raise
        except Exception as exc:
            raise UpdateError("launch_failed", tr(LAUNCH_FAILED, error=exc)) from exc

    def prepare_rollback(self, path: Path, version: str, *, old_pid: int | None = None) -> dict[str, Any]:
        """Back up the running exe and write the helper config (no install yet)."""
        payload = Path(path)
        if not payload.is_file():
            raise UpdateError("installer_missing", tr(FILE_INCOMPLETE))
        target = self.app_exe
        if target is None or not target.is_file():
            raise UpdateError("backup_failed", tr(APP_PATH_UNKNOWN))
        try:
            self.update_dir.mkdir(parents=True, exist_ok=True)
            self.rollback_dir.mkdir(parents=True, exist_ok=True)
            needed = payload.stat().st_size + target.stat().st_size + 1024 * 1024
            self._ensure_free_space(self.update_dir, needed)
            safe_current = re.sub(r"[^0-9A-Za-z._-]+", "-", self.current_version) or "old"
            backup = self.rollback_dir / f"Havoc-{safe_current}.exe"
            tmp = backup.with_name(backup.name + ".tmp")
            shutil.copy2(target, tmp)
            os.replace(tmp, backup)
        except UpdateError:
            raise
        except OSError as exc:
            log.warning("Could not back up the running app for an update: %s", exc)
            raise UpdateError("backup_failed", tr(BACKUP_FAILED)) from exc
        # Only the newest backup is useful; remove older rollback copies.
        try:
            for old in self.rollback_dir.glob("Havoc-*.exe"):
                if old != backup and old.is_file():
                    old.unlink()
        except OSError:
            pass
        for stale in (self.success_marker, self.result_path):
            try:
                if stale.exists():
                    stale.unlink()
            except OSError:
                pass
        config = _helper_config(
            # The helper calls the portable exe swap "replace"; keep "portable" in the UI.
            mode="replace" if self.mode == "portable" else self.mode,
            installer=payload if self.mode == "installer" else "",
            replacement_exe=payload if self.mode == "portable" else "",
            target_exe=target,
            backup_exe=backup,
            restart_exe=target,
            success_marker=self.success_marker,
            result=self.result_path,
            version=str(version),
            old_pid=os.getpid() if old_pid is None else int(old_pid),
            timeout_s=UPDATE_HELPER_TIMEOUT_S,
            restart_args=restart_args_from_argv(sys.argv),
        )
        _write_helper_json(self.config_path, config)
        _write_helper_json(
            self.pending_path,
            {
                "version": str(version),
                "mode": self.mode,
                "path": str(payload),
                "backup": str(backup),
                "success_marker": str(self.success_marker),
                "prepared_at": time.time(),
            },
        )
        return config

    def install_with_rollback(self, path: Path, info: UpdateInfo | None = None) -> None:
        """Install a downloaded update with backup, restart and rollback support.

        With a custom ``launcher`` (tests/legacy) the old launch-only contract is
        kept.  Real installs use the external helper so the exe is unlocked.
        """
        if self._launcher is not None:
            self.install_downloaded(path)
            return
        if not self.uses_rollback_helper:
            if os.name != "nt":
                raise UpdateError("unsupported_os", tr(WINDOWS_ONLY))
        payload = Path(path)
        if not payload.is_file():
            raise UpdateError("installer_missing", tr(FILE_INCOMPLETE))
        if isinstance(info, UpdateInfo) and info.sha256 and self.mode == "installer":
            # Re-verify the installer right before installation: a file in the
            # cache could have been swapped after download.
            try:
                hasher = hashlib.sha256()
                size = 0
                with open(payload, "rb") as handle:
                    while True:
                        chunk = handle.read(262144)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > MAX_UPDATE_BYTES:
                            raise UpdateError("too_large", tr(CANNOT_UPDATE))
                        hasher.update(chunk)
            except UpdateError:
                raise
            except OSError as exc:
                raise UpdateError("installer_missing", tr(FILE_INCOMPLETE)) from exc
            if info.size_bytes > 0 and size != info.size_bytes:
                raise UpdateError("size_mismatch", tr(FILE_INCOMPLETE))
            if hasher.hexdigest().lower() != info.sha256.lower():
                raise UpdateError("checksum_mismatch", tr(CHECKSUM_FAILED))
        version = info.version if isinstance(info, UpdateInfo) and info.version else self.current_version
        self.prepare_rollback(payload, version)
        config_path = self.config_path
        try:
            if self._helper_launcher is not None:
                self._helper_launcher(config_path)
            elif os.name == "nt":
                self._default_helper_launcher(config_path)
            else:
                raise UpdateError("unsupported_os", tr(WINDOWS_ONLY))
        except UpdateError:
            raise
        except Exception as exc:
            raise UpdateError("launch_failed", tr(LAUNCH_FAILED, error=exc)) from exc

    def install(self, info: UpdateInfo, *, progress_cb: Callable[[int, int], None] | None = None) -> Path:
        path = self.download(info, progress_cb=progress_cb)
        if self.mode == "portable" and self._launcher is None:
            payload = self.prepare_replacement(path, info)
        else:
            payload = path
        if self._launcher is not None:
            self.install_downloaded(payload)
        else:
            self.install_with_rollback(payload, info)
        return payload

    # ------------------------------------------------------- startup / result
    def update_result(self) -> dict[str, Any] | None:
        """Result written by the helper (success / rolled_back), if any."""
        return _read_helper_json(self.result_path)

    def mark_started(self) -> dict[str, Any] | None:
        """Call once at app start; tells the helper the new version is running.

        When the version does not match the pending update, this is the rolled
        back old app starting again: it must NOT signal success.
        """
        pending = _read_helper_json(self.pending_path)
        if pending:
            pending_version = str(pending.get("version") or "")
            if pending_version and pending_version != str(self.current_version):
                log.warning(
                    "Update to %s did not start; running %s again after rollback.",
                    pending_version,
                    self.current_version,
                )
                for stale in (self.pending_path, self.config_path):
                    _unlink_quiet(stale)
                self.cleanup_update_cache()
                return None
            _write_helper_json(
                self.success_marker,
                {"version": self.current_version, "started_at": time.time()},
            )
            for stale in (self.pending_path, self.config_path):
                _unlink_quiet(stale)
            self._state["last_started_version"] = self.current_version
            self._save_state()
        self.cleanup_update_cache()
        return pending

    def startup_rolled_back(self) -> bool:
        """True once after a helper reported a rollback, so the UI can explain it."""
        result = self.update_result()
        if not isinstance(result, dict) or result.get("status") != "rolled_back":
            return False
        stamp = str(result.get("finished_at") or "1")
        if self._state.get("last_rolled_back_result") == stamp:
            return False
        self._state["last_rolled_back_result"] = stamp
        self._save_state()
        return True

    def cleanup_update_cache(self, *, now: float | None = None) -> list[str]:
        """Remove stale downloads/backups; bounded disk use over many updates."""
        removed: list[str] = []
        if not self.update_dir.is_dir():
            return removed
        now = time.time() if now is None else float(now)
        pending = _read_helper_json(self.pending_path)
        keep_name = Path(str(self._state.get("last_downloaded") or "")).name
        try:
            for tmp in self.update_dir.glob("*.tmp"):
                try:
                    if now - tmp.stat().st_mtime > 3600:
                        tmp.unlink()
                        removed.append(tmp.name)
                except OSError:
                    pass
            downloads: list[Path] = []
            for pattern in ("Havoc-Setup-*.exe", "Havoc-*-portable.zip", "Havoc-*.exe"):
                downloads.extend(p for p in self.update_dir.glob(pattern) if p.is_file())
            unique = sorted(set(downloads), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in unique[2:]:
                if old.name == keep_name:
                    continue
                try:
                    old.unlink()
                    removed.append(old.name)
                except OSError:
                    pass
            if pending is None:
                backups = list(self.rollback_dir.glob("Havoc-*.exe")) if self.rollback_dir.is_dir() else []
                for old in backups:
                    try:
                        if now - old.stat().st_mtime > 7 * 24 * 3600:
                            old.unlink()
                            removed.append(old.name)
                    except OSError:
                        pass
            if self.result_path.is_file() and now - self.result_path.stat().st_mtime > 30 * 24 * 3600:
                self.result_path.unlink()
                removed.append(self.result_path.name)
            if self.success_marker.is_file() and now - self.success_marker.stat().st_mtime > 7 * 24 * 3600:
                self.success_marker.unlink()
                removed.append(self.success_marker.name)
        except OSError:
            pass
        return removed


UPDATE_HELPER_ARGS = ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]

__all__ = [
    "INCOMPLETE_RESPONSE",
    "UPDATE_API_URL",
    "UPDATE_CHECK_INTERVAL_S",
    "UpdateError",
    "UpdateInfo",
    "UpdateManager",
    "detect_install_mode",
    "is_newer",
    "parse_version",
    "restart_args_from_argv",
    "update_asset_name",
]
