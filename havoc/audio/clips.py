"""Loading normalised pack sounds into memory (cached SoundClips)."""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from ..i18n import tr
from ..normalization import (
    AudioFormatError,
    TARGET_SR,
    decode_file,
    gated_rms_db,
    normalize_for_playback,
    peak_db,
    resample_to,
    to_stereo,
)
from .mixer import SoundClip


class ClipCache:
    """Thread-safe cache of decoded SoundClips keyed by absolute path."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._cache: dict[tuple[str, float, int], SoundClip] = {}

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()

    def load(self, sound_id: str, title: str, path: Path) -> SoundClip:
        path = Path(path)
        if not path.is_file():
            raise AudioFormatError(tr("Sound file is missing: {path}", path=path))
        stat = path.stat()
        key = (str(path.resolve()), float(stat.st_mtime), int(stat.st_size))
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                return SoundClip(
                    id=sound_id,
                    title=title,
                    samples=cached.samples,
                    rms_db=cached.rms_db,
                    peak_db=cached.peak_db,
                    duration_s=cached.duration_s,
                )
        data, sr = decode_file(path)
        x = to_stereo(data)
        if sr != TARGET_SR:
            x = resample_to(x, sr, TARGET_SR)
        # Full-quality playback: the decoded original is only resampled (when
        # needed) and scaled by ONE linear gain. No trimming, fading, soft
        # limiting or re-encoding happens here.
        x = normalize_for_playback(x, TARGET_SR)
        x = np.ascontiguousarray(x, dtype=np.float32)
        clip = SoundClip(
            id=sound_id,
            title=title,
            samples=x,
            rms_db=gated_rms_db(x, TARGET_SR),
            peak_db=peak_db(x),
            duration_s=x.shape[0] / float(TARGET_SR),
        )
        with self._lock:
            self._cache[key] = clip
        return SoundClip(
            id=sound_id,
            title=title,
            samples=clip.samples,
            rms_db=clip.rms_db,
            peak_db=clip.peak_db,
            duration_s=clip.duration_s,
        )

    def load_many(self, items: list[tuple[str, str, Path]]) -> tuple[dict[str, SoundClip], dict[str, str]]:
        """Load several clips; returns ``(clips, errors)``."""
        clips: dict[str, SoundClip] = {}
        errors: dict[str, str] = {}
        for sound_id, title, path in items:
            try:
                clips[sound_id] = self.load(sound_id, title, path)
            except Exception as exc:
                errors[sound_id] = str(exc)
        return clips, errors
