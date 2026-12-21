"""Pack storage: load/save packs, import/export, add/remove sounds."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path

from .hotkeys import allocate_hotkey
from .models import Sound, SoundPack, slugify, utc_now_iso
from .normalization import (
    AudioFormatError,
    NormalizedAudio,
    normalize_file_to_wav,
    SUPPORTED_EXTENSIONS,
    write_wav_48k_stereo16,
)
from .triggers import suggest_triggers


class PackError(RuntimeError):
    """Pack storage related failure with a user-readable message."""


class PackNotFoundError(PackError):
    pass


class PackImportError(PackError):
    pass


MAX_IMPORT_FILE_BYTES = 64 * 1024 * 1024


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


def _title_from_filename(path: Path) -> str:
    stem = re.sub(r"[-_]+", " ", path.stem)
    stem = re.sub(r"\s+", " ", stem).strip()
    return stem.title() if stem else "Sound"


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
            raise PackError(f"Sound path escapes the pack folder: {sound.file}")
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
            raise PackNotFoundError(f"Sound pack '{pack_id}' does not exist.")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PackError(f"Could not read pack '{pack_id}': {exc}") from exc
        try:
            pack = SoundPack.from_dict(data)
        except (ValueError, TypeError) as exc:
            raise PackError(f"Pack '{pack_id}' is invalid: {exc}") from exc
        # The folder name is the source of truth for the pack id.
        pack.id = slugify(pack_id, "pack")
        return pack

    def save(self, pack: SoundPack) -> SoundPack:
        with self._lock:
            pack.updated_at = utc_now_iso()
            pack._ensure_unique_ids()
            _atomic_write_json(self.pack_json(pack.id), pack.to_dict())
            return pack

    # ------------------------------------------------------------- lifecycle
    def create_pack(
        self,
        name: str,
        description: str = "",
        color: str = "#22d3ee",
        pack_id: str | None = None,
    ) -> SoundPack:
        name = (name or "").strip()
        if not name:
            raise PackError("A pack needs a name.")
        with self._lock:
            base_id = slugify(pack_id or name, "pack")
            pid = base_id
            n = 2
            while self.exists(pid):
                pid = f"{base_id}-{n}"
                n += 1
            pack = SoundPack(id=pid, name=name, description=description.strip(), color=color)
            (self.packs_dir / pid / "sounds").mkdir(parents=True, exist_ok=True)
            self.save(pack)
            return pack

    def update_pack(self, pack: SoundPack, *, name: str | None = None, description: str | None = None, color: str | None = None) -> SoundPack:
        if name is not None:
            name = name.strip()
            if not name:
                raise PackError("A pack needs a name.")
            pack.name = name
        if description is not None:
            pack.description = description.strip()
        if color is not None:
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                raise PackError("Colour must look like #22d3ee.")
            pack.color = color
        return self.save(pack)

    def delete_pack(self, pack_id: str) -> None:
        with self._lock:
            if not self.exists(pack_id):
                raise PackNotFoundError(f"Sound pack '{pack_id}' does not exist.")
            if len(self.list_pack_ids()) <= 1:
                raise PackError("You cannot delete the last remaining pack.")
            shutil.rmtree(self.pack_dir(pack_id))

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

    # -------------------------------------------------------- export / import
    def export_pack(self, pack_id: str, dest_zip: Path) -> Path:
        pack = self.load(pack_id)
        dest_zip = Path(dest_zip)
        if dest_zip.suffix.lower() != ".zip":
            dest_zip = dest_zip.with_suffix(".zip")
        dest_zip.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".havoc_export_", suffix=".zip", dir=str(dest_zip.parent))
        os.close(fd)
        try:
            with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("pack.json", json.dumps(pack.to_dict(), indent=2, ensure_ascii=False))
                for sound in pack.sounds:
                    if not sound.file:
                        continue
                    src = self.sound_path(pack, sound)
                    if src.is_file():
                        zf.write(src, sound.file)
            os.replace(tmp, dest_zip)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return dest_zip

    def _unique_pack_id(self, base: str) -> str:
        base = slugify(base, "pack")
        pid = base
        n = 2
        while self.exists(pid):
            pid = f"{base}-{n}"
            n += 1
        return pid

    def import_pack(self, src_path: Path) -> SoundPack:
        """Import an exported ``.zip`` (or a bare ``pack.json`` folder)."""
        src = Path(src_path)
        if not src.is_file():
            raise PackImportError(f"Import file not found: {src}")
        suffix = src.suffix.lower()
        if suffix == ".zip":
            pack, files = self._read_zip_pack(src)
        elif suffix == ".json":
            pack, files = self._read_json_pack(src)
        else:
            raise PackImportError("Import a .zip pack export or a pack.json file.")

        with self._lock:
            new_id = self._unique_pack_id(pack.id or pack.name)
            pack.id = new_id
            dest_dir = self.pack_dir(new_id)
            dest_dir.mkdir(parents=True, exist_ok=True)
            kept: list[Sound] = []
            for sound in pack.sounds:
                rel = sound.file.replace("\\", "/")
                if not rel or rel.startswith("/") or ".." in rel.split("/") or ":" in rel:
                    continue
                data = files.get(rel)
                if data is None:
                    continue
                target = (dest_dir / rel).resolve()
                if dest_dir.resolve() not in target.parents:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                sound.file = rel
                kept.append(sound)
            if not kept:
                shutil.rmtree(dest_dir, ignore_errors=True)
                raise PackImportError("The imported pack has no sounds with audio files.")
            dropped = len(pack.sounds) - len(kept)
            pack.sounds = kept
            if dropped:
                pack.description = (pack.description + f" ({dropped} sounds without audio were skipped)").strip()
            pack.created_at = utc_now_iso()
            self.save(pack)
            return pack

    def _read_zip_pack(self, src: Path) -> tuple[SoundPack, dict[str, bytes]]:
        try:
            zf = zipfile.ZipFile(src)
        except (zipfile.BadZipFile, OSError) as exc:
            raise PackImportError(f"'{src.name}' is not a valid zip file: {exc}") from exc
        with zf:
            names = [n for n in zf.namelist() if not n.endswith("/")]
            manifests = [n for n in names if n == "pack.json" or (n.endswith("/pack.json") and n.count("/") == 1)]
            if not manifests:
                raise PackImportError("The zip does not contain a pack.json at its root.")
            manifest = min(manifests, key=len)
            prefix = manifest[: -len("pack.json")]
            try:
                data = json.loads(zf.read(manifest).decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                raise PackImportError(f"pack.json in the zip is not valid JSON: {exc}") from exc
            try:
                pack = SoundPack.from_dict(data)
            except (ValueError, TypeError) as exc:
                raise PackImportError(f"pack.json in the zip is invalid: {exc}") from exc
            files: dict[str, bytes] = {}
            for name in names:
                if name == manifest:
                    continue
                rel = name[len(prefix):] if prefix and name.startswith(prefix) else name
                rel = rel.replace("\\", "/")
                if not rel or rel.startswith("/") or ".." in rel.split("/") or ":" in rel:
                    continue
                info = zf.getinfo(name)
                if info.file_size > MAX_IMPORT_FILE_BYTES:
                    continue
                files[rel] = zf.read(name)
            return pack, files

    def _read_json_pack(self, src: Path) -> tuple[SoundPack, dict[str, bytes]]:
        try:
            data = json.loads(src.read_text(encoding="utf-8"))
            pack = SoundPack.from_dict(data)
        except (OSError, ValueError, TypeError) as exc:
            raise PackImportError(f"Could not read pack file: {exc}") from exc
        base = src.parent
        files: dict[str, bytes] = {}
        for sound in pack.sounds:
            rel = sound.file.replace("\\", "/")
            if not rel or rel.startswith("/") or ".." in rel.split("/") or ":" in rel:
                continue
            candidate = (base / rel).resolve()
            if base.resolve() in candidate.parents and candidate.is_file():
                files[rel] = candidate.read_bytes()
        if pack.sounds and not files:
            raise PackImportError(
                "This pack.json points to audio files that are not next to it. "
                "Export/import packs as .zip files instead."
            )
        return pack, files

    # ------------------------------------------------------------- sound CRUD
    def _unique_sound_id(self, pack: SoundPack, base: str) -> str:
        base = slugify(base, "sound")
        existing = {s.id for s in pack.sounds}
        candidate = base
        n = 2
        while candidate in existing:
            candidate = f"{base}-{n}"
            n += 1
        return candidate

    def add_sound_from_audio(
        self,
        pack: SoundPack,
        normalized: NormalizedAudio,
        *,
        title: str,
        sound_id: str | None = None,
        triggers: list[str] | None = None,
        tags: list[str] | None = None,
        hotkey: str | None = None,
        volume_trim_db: float = 0.0,
        cooldown_s: float = 1.5,
        overlap: str = "ignore",
        trigger_on_partial: bool = True,
        scream: bool = False,
        source_url: str = "",
        exclude_hotkeys: tuple[str, ...] | list[str] = (),
        save: bool = True,
    ) -> Sound:
        with self._lock:
            title = (title or "Sound").strip() or "Sound"
            sid = self._unique_sound_id(pack, sound_id or title)
            rel = f"sounds/{sid}.wav"
            dest = self.pack_dir(pack.id) / rel
            try:
                write_wav_48k_stereo16(dest, normalized.samples)
            except OSError as exc:
                raise PackError(f"Could not save the sound file: {exc}") from exc
            trig = list(triggers) if triggers else suggest_triggers(title, tags or [])
            if not trig:
                trig = [title.lower()]
            hk = hotkey
            if hk is None:
                hk = allocate_hotkey(pack.used_hotkeys(), offset=len(pack.sounds), exclude=exclude_hotkeys)
            sound = Sound(
                id=sid,
                title=title,
                file=rel,
                hotkey=hk or "",
                triggers=trig,
                volume_trim_db=volume_trim_db,
                cooldown_s=cooldown_s,
                overlap=overlap,
                trigger_on_partial=trigger_on_partial,
                scream=scream,
                enabled=True,
                tags=[t for t in (tags or []) if t],
                source_url=source_url,
                duration_s=round(normalized.duration_s, 3),
                rms_db=round(normalized.rms_db, 2),
                peak_db=round(normalized.peak_db, 2),
                added_at=utc_now_iso(),
            )
            pack.sounds.append(sound)
            if save:
                self.save(pack)
            return sound

    def add_sound_from_file(
        self,
        pack: SoundPack,
        src_path: Path,
        *,
        title: str | None = None,
        triggers: list[str] | None = None,
        tags: list[str] | None = None,
        hotkey: str | None = None,
        volume_trim_db: float = 0.0,
        cooldown_s: float = 1.5,
        overlap: str = "ignore",
        trigger_on_partial: bool = True,
        scream: bool = False,
        exclude_hotkeys: tuple[str, ...] | list[str] = (),
        save: bool = True,
    ) -> Sound:
        """Normalise an MP3/WAV/OGG/FLAC file and add it to *pack*."""
        src = Path(src_path)
        if src.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise PackError(
                f"Unsupported file type '{src.suffix}'. Drop MP3, WAV, OGG or FLAC files."
            )
        clean_title = (title or _title_from_filename(src)).strip() or "Sound"
        sid = slugify(clean_title, "sound")
        with self._lock:
            sid = self._unique_sound_id(pack, sid)
            rel = f"sounds/{sid}.wav"
            dest = self.pack_dir(pack.id) / rel
            try:
                normalized = normalize_file_to_wav(src, dest)
            except AudioFormatError as exc:
                raise PackError(str(exc)) from exc
            except OSError as exc:
                raise PackError(f"Could not save the sound file: {exc}") from exc
            trig = list(triggers) if triggers else suggest_triggers(clean_title, tags or [])
            hk = hotkey
            if hk is None:
                hk = allocate_hotkey(pack.used_hotkeys(), offset=len(pack.sounds), exclude=exclude_hotkeys)
            sound = Sound(
                id=sid,
                title=clean_title,
                file=rel,
                hotkey=hk or "",
                triggers=trig or [clean_title.lower()],
                volume_trim_db=volume_trim_db,
                cooldown_s=cooldown_s,
                overlap=overlap,
                trigger_on_partial=trigger_on_partial,
                scream=scream,
                enabled=True,
                tags=[t for t in (tags or []) if t],
                source_url="",
                duration_s=round(normalized.duration_s, 3),
                rms_db=round(normalized.rms_db, 2),
                peak_db=round(normalized.peak_db, 2),
                added_at=utc_now_iso(),
            )
            pack.sounds.append(sound)
            if save:
                self.save(pack)
            return sound

    def remove_sound(self, pack: SoundPack, sound_id: str, *, delete_file: bool = True, save: bool = True) -> bool:
        with self._lock:
            sound = pack.sound_by_id(sound_id)
            if sound is None:
                return False
            path: Path | None = None
            if sound.file:
                try:
                    path = self.sound_path(pack, sound)
                except PackError:
                    path = None
            pack.sounds = [s for s in pack.sounds if s.id != sound_id]
            if delete_file and path is not None and path.is_file():
                try:
                    path.unlink()
                except OSError:
                    pass
            if save:
                self.save(pack)
            return True
