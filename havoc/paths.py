"""Filesystem locations and first-run bootstrapping for Havoc.

Havoc keeps its data in ``C:\\Program Files\\Havoc``.  When that folder cannot
be created or written (the normal situation for a non-elevated process), the
app falls back to ``%APPDATA%\\Havoc`` and reports that clearly to the user.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .i18n import tr

APP_NAME = "Havoc"
DEFAULT_PORT = "CABLE Input"
ENV_DATA_DIR = "HAVOC_DATA_DIR"

SUBDIRS = ("packs", "models", "logs", "cache")


class DataDirError(RuntimeError):
    """Raised when no writable data directory can be found."""


def _env(env: dict | None) -> dict:
    return os.environ if env is None else env


def is_windows() -> bool:
    return os.name == "nt" or sys.platform.startswith("win")


def program_files_dir(env: dict | None = None) -> Path:
    """Return the preferred data folder inside Program Files."""
    e = _env(env)
    if is_windows():
        base = e.get("ProgramFiles") or r"C:\Program Files"
        return Path(base) / APP_NAME
    # Non-Windows (development): use an equivalent per-machine location.
    base = e.get("HAVOC_PROGRAM_FILES", "/opt")
    return Path(base) / APP_NAME.lower()


def appdata_dir(env: dict | None = None) -> Path:
    """Return the per-user fallback folder."""
    e = _env(env)
    if is_windows():
        base = e.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_NAME
    base = e.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


def is_dir_writable(path: Path) -> bool:
    """Return True when *path* exists (or can be created) and accepts a file."""
    path = Path(path)
    created = not path.exists()
    probe: str | None = None
    try:
        path.mkdir(parents=True, exist_ok=True)
        fd, probe = tempfile.mkstemp(prefix=".havoc_write_test_", dir=str(path))
        os.close(fd)
        os.unlink(probe)
        probe = None
        return True
    except OSError:
        if probe:
            try:
                os.unlink(probe)
            except OSError:
                pass
        # Never remove a directory that already existed before the check.
        if created and path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass
        return False


@dataclass
class DataDirChoice:
    path: Path
    fallback_used: bool = False
    reason: str = ""


def resolve_data_dir(
    preferred: Path | None = None,
    fallback: Path | None = None,
    env: dict | None = None,
    explicit: Path | str | None = None,
) -> DataDirChoice:
    """Pick the writable data directory.

    Order of preference:
      1. Explicit override (``--data-dir``) or ``HAVOC_DATA_DIR``.
      2. ``C:\\Program Files\\Havoc`` when writable.
      3. ``%APPDATA%\\Havoc`` with ``fallback_used=True`` and a readable reason.
    """
    e = _env(env)
    raw_explicit = explicit if explicit is not None else e.get(ENV_DATA_DIR)
    if raw_explicit:
        path = Path(raw_explicit)
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise DataDirError(tr("Cannot create data folder {path}: {error}", path=path, error=exc)) from exc
        if not is_dir_writable(path):
            raise DataDirError(tr("Data folder is not writable: {path}", path=path))
        return DataDirChoice(path=path, fallback_used=False, reason="explicit")

    pref = Path(preferred) if preferred is not None else program_files_dir(e)
    if is_dir_writable(pref):
        return DataDirChoice(path=pref, fallback_used=False)

    fb = Path(fallback) if fallback is not None else appdata_dir(e)
    try:
        fb.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise DataDirError(
            tr(
                "Cannot write to {preferred} and cannot create the fallback folder {fallback}: {error}",
                preferred=pref,
                fallback=fb,
                error=exc,
            )
        ) from exc
    if not is_dir_writable(fb):
        raise DataDirError(
            tr(
                "Cannot write to {preferred} or to the fallback folder {fallback}.",
                preferred=pref,
                fallback=fb,
            )
        )
    reason = tr(
        "{preferred} is not writable (no permission). Havoc stores settings, sounds and logs in {fallback} instead.",
        preferred=pref,
        fallback=fb,
    )
    return DataDirChoice(path=fb, fallback_used=True, reason=reason)


def bundle_root() -> Path:
    """Folder that holds bundled read-only data (packs, Vosk model)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def bundled_packs_dir(bundle: Path | None = None) -> Path:
    root = Path(bundle) if bundle is not None else bundle_root()
    return root / "data" / "packs"


def bundled_model_dir(bundle: Path | None = None) -> Path:
    root = Path(bundle) if bundle is not None else bundle_root()
    return root / "data" / "models" / "vosk-model-small-en-us-0.15"


@dataclass
class BootstrapReport:
    data_dir: Path
    created_dirs: list[str] = field(default_factory=list)
    copied_packs: list[str] = field(default_factory=list)
    copied_model: bool = False
    messages: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _has_any_pack(packs_dir: Path) -> bool:
    if not packs_dir.is_dir():
        return False
    return any(p.is_dir() and (p / "pack.json").is_file() for p in packs_dir.iterdir())


def _has_model(model_dir: Path) -> bool:
    if not model_dir.is_dir():
        return False
    return (model_dir / "conf").is_dir() or (model_dir / "am").is_dir() or (model_dir / "model.conf").is_file()


def _copy_dir_atomic(src: Path, dest: Path, tmp_parent: Path) -> None:
    """Copy *src* into *dest* through a temp folder, so a failed copy leaves no partial data."""
    staged_root = Path(tempfile.mkdtemp(prefix=".havoc_copy_", dir=str(tmp_parent)))
    try:
        staged = staged_root / dest.name
        shutil.copytree(src, staged)
        if dest.exists():
            raise OSError(f"{dest.name} already exists")
        os.replace(staged, dest)
    finally:
        shutil.rmtree(staged_root, ignore_errors=True)


def bootstrap_data_dir(
    data_dir: Path,
    bundle: Path | None = None,
    *,
    copy_packs: bool = True,
    copy_model: bool = True,
) -> BootstrapReport:
    """Create the data folder layout and seed it with bundled packs/model.

    Existing user data is never overwritten.  Missing packs are copied
    individually so a user who deleted one default pack gets it back only if
    the whole packs folder is empty; this keeps deletions permanent.
    """
    data_dir = Path(data_dir)
    report = BootstrapReport(data_dir=data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in SUBDIRS:
        d = data_dir / name
        if not d.exists():
            d.mkdir(parents=True, exist_ok=True)
            report.created_dirs.append(name)

    packs_dir = data_dir / "packs"
    src_packs = bundled_packs_dir(bundle)
    if copy_packs and src_packs.is_dir() and not _has_any_pack(packs_dir):
        for pack in sorted(src_packs.iterdir()):
            if not (pack.is_dir() and (pack / "pack.json").is_file()):
                continue
            try:
                _copy_dir_atomic(pack, packs_dir / pack.name, packs_dir)
            except OSError as exc:
                # A full disk or permission problem must not stop the whole
                # first start; keep the other packs and tell the user later.
                message = f"Could not copy default sound pack '{pack.name}': {exc}"
                report.errors.append(message)
                report.messages.append(message)
                continue
            report.copied_packs.append(pack.name)
        if report.copied_packs:
            report.messages.append(
                f"Installed {len(report.copied_packs)} default sound packs."
            )

    model_dir = data_dir / "models" / "vosk-model-small-en-us-0.15"
    src_model = bundled_model_dir(bundle)
    if copy_model and src_model.is_dir() and not _has_model(model_dir):
        try:
            if model_dir.exists():
                # Clean up an incomplete folder left by an earlier failed copy.
                shutil.rmtree(model_dir)
            _copy_dir_atomic(src_model, model_dir, data_dir / "models")
            report.copied_model = True
            report.messages.append("Installed the bundled Vosk English speech model.")
        except OSError as exc:  # pragma: no cover - disk errors
            message = f"Could not copy the Vosk model: {exc}"
            report.errors.append(message)
            report.messages.append(message)
    return report
