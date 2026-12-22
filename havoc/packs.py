"""Pack storage for the built-in Havoc sound packs.

The free edition ships with four read-only default packs.  ``PackStore`` loads
them from ``packs_dir`` and stores edits to the sound settings that the free
edition allows (hotkey, volume trim, cooldown and enabled state).
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path

from .i18n import tr
from .models import Sound, SoundPack, slugify, utc_now_iso


class PackError(RuntimeError):
    """Pack storage related failure with a user-readable message."""


class PackNotFoundError(PackError):
    pass


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".pack_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


class PackStore:
    """Manages pack folders below ``packs_dir``."""

    def __init__(self, packs_dir: Path) -> None:
        self.packs_dir = Path(packs_dir)
        self.packs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    # ----------------------------------------------------------- locations
    def pack_dir(self, pack_id: str) -> Path:
        pid = slugify(pack_id, "pack")
        path = self.packs_dir / pid
        return path

    def pack_json(self, pack_id: str) -> Path:
        return self.pack_dir(pack_id) / "pack.json"

    def sound_path(self, pack: SoundPack, sound: Sound) -> Path:
        base = self.pack_dir(pack.id).resolve()
        candidate = (base / sound.file).resolve()
        if base != candidate and base not in candidate.parents:
            raise PackError(tr("Sound path escapes the pack folder: {file}", file=sound.file))
        return candidate

    # -------------------------------------------------------------- listing
    def list_pack_ids(self) -> list[str]:
        if not self.packs_dir.is_dir():
            return []
        ids: list[str] = []
        for entry in sorted(self.packs_dir.iterdir()):
            if entry.is_dir() and (entry / "pack.json").is_file():
                ids.append(entry.name)
        return ids

    def list_packs(self) -> list[SoundPack]:
        packs: list[SoundPack] = []
        for pid in self.list_pack_ids():
            try:
                packs.append(self.load(pid))
            except PackError:
                continue
        packs.sort(key=lambda p: p.name.lower())
        return packs

    def exists(self, pack_id: str) -> bool:
        return self.pack_json(pack_id).is_file()

    def load(self, pack_id: str) -> SoundPack:
        path = self.pack_json(pack_id)
        if not path.is_file():
            raise PackNotFoundError(tr("Sound pack '{id}' does not exist.", id=pack_id))
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PackError(tr("Could not read pack '{v0}': {v1}", v0=pack_id, v1=exc)) from exc
        try:
            pack = SoundPack.from_dict(data)
        except (ValueError, TypeError) as exc:
            raise PackError(tr("Pack '{v0}' is invalid: {v1}", v0=pack_id, v1=exc)) from exc
        # The folder name is the source of truth for the pack id.
        pack.id = slugify(pack_id, "pack")
        return pack

    def save(self, pack: SoundPack) -> SoundPack:
        with self._lock:
            pack.updated_at = utc_now_iso()
            pack._ensure_unique_ids()
            _atomic_write_json(self.pack_json(pack.id), pack.to_dict())
            return pack

    # ------------------------------------------------------------- selection
    def resolve_active(self, preferred: str | None) -> str | None:
        ids = self.list_pack_ids()
        if not ids:
            return None
        if preferred and preferred in ids:
            return preferred
        packs = self.list_packs()
        if packs:
            return packs[0].id
        return ids[0]
