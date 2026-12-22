"""Offline English speech recognition with Vosk (streaming partial results)."""

from __future__ import annotations

import json
import queue
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

from .i18n import tr

MODEL_DIR_NAME = "vosk-model-small-en-us-0.15"
MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"


class VoskModelError(RuntimeError):
    """The Vosk model is missing or could not be loaded."""


class ModelDownloadError(RuntimeError):
    """Downloading the Vosk model failed."""


def is_model_present(path: str | Path) -> bool:
    """True when *path* looks like an unpacked Vosk model directory."""
    p = Path(path)
    if not p.is_dir():
        return False
    return (p / "conf").is_dir() or (p / "am").is_dir() or (p / "model.conf").is_file()


def download_model(
    models_dir: str | Path,
    *,
    progress_cb: Callable[[float, str], None] | None = None,
    url: str = MODEL_URL,
    timeout: float = 30.0,
) -> Path:
    """Download and unpack the small English Vosk model (~40 MB).

    Returns the model directory.  Existing models are reused.
    """
    models_dir = Path(models_dir)
    model_path = models_dir / MODEL_DIR_NAME
    if is_model_present(model_path):
        if progress_cb:
            progress_cb(1.0, tr("Model already installed."))
        return model_path
    models_dir.mkdir(parents=True, exist_ok=True)
    tmp_zip = models_dir / f".{MODEL_DIR_NAME}.download.zip"
    try:
        if progress_cb:
            progress_cb(0.0, tr("Connecting to alphacephei.com..."))
        req = urllib.request.Request(url, headers={"User-Agent": "Havoc/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp_zip, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if progress_cb and total > 0:
                    progress_cb(
                        min(1.0, done / total),
                        tr(
                            "Downloading {label} speech model... {done} / {total} MB",
                            label=tr("English"),
                            done=done // 1048576,
                            total=total // 1048576,
                        ),
                    )
        if progress_cb:
            progress_cb(1.0, tr("Extracting speech model..."))
        with zipfile.ZipFile(tmp_zip) as zf:
            names = zf.namelist()
            if not any(n.rstrip("/") == MODEL_DIR_NAME for n in names):
                # Some archives nest the model below a top-level folder.
                pass
            tmp_extract = Path(tempfile.mkdtemp(prefix=".vosk_extract_", dir=str(models_dir)))
            try:
                zf.extractall(tmp_extract)
                candidates = [p for p in tmp_extract.iterdir() if p.is_dir() and is_model_present(p)]
                if not candidates:
                    raise ModelDownloadError(tr("The downloaded archive does not contain a Vosk model."))
                source = candidates[0]
                if model_path.exists():
                    shutil.rmtree(model_path, ignore_errors=True)
                shutil.move(str(source), str(model_path))
            finally:
                shutil.rmtree(tmp_extract, ignore_errors=True)
        return model_path
    except ModelDownloadError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError, zipfile.BadZipFile) as exc:
        raise ModelDownloadError(
            tr(
                "Could not download the Vosk speech model: {error}. Check your internet connection "
                "or download it manually from https://alphacephei.com/vosk/models and unpack it "
                "to {path}.",
                error=exc,
                path=model_path,
            )
        ) from exc
    finally:
        try:
            if tmp_zip.exists():
                tmp_zip.unlink()
        except OSError:
            pass


def _default_recognizer_factory(model_path: str):
    try:
        import vosk  # type: ignore
    except Exception as exc:
        raise VoskModelError(tr("The Vosk speech library is not available: {error}", error=exc)) from exc
    if not is_model_present(model_path):
        raise VoskModelError(
            tr(
                "The Vosk English model is missing at {path}. "
                "Use 'Download model' in Settings > Speech or run scripts/download_model.py.",
                path=model_path,
            )
        )
    try:
        vosk.SetLogLevel(-1)
    except Exception:
        pass
    try:
        model = vosk.Model(model_path)
    except Exception as exc:
        raise VoskModelError(tr("The Vosk model at {path} could not be loaded: {error}", path=model_path, error=exc)) from exc
    return vosk.KaldiRecognizer(model, 16000)


class VoskWorker:
    """Runs Vosk in a background thread and turns PCM16 chunks into text.

    ``feed(pcm_bytes)`` is called from the audio thread and never blocks: when
    the queue is full, chunks are dropped.  Partial and final results are
    delivered through callbacks from the worker thread.
    """

    def __init__(
        self,
        model_path: str | Path,
        *,
        on_partial: Callable[[str], None] | None = None,
        on_final: Callable[[str], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        on_state: Callable[[str], None] | None = None,
        recognizer_factory: Callable[[str], Any] | None = None,
        max_queue: int = 400,
        silence_flush_s: float = 0.7,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.model_path = Path(model_path)
        self.on_partial = on_partial
        self.on_final = on_final
        self.on_error = on_error
        self.on_state = on_state
        self._factory = recognizer_factory or _default_recognizer_factory
        self._queue: queue.Queue = queue.Queue(maxsize=max_queue)
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._clock = clock
        self.silence_flush_s = float(silence_flush_s)
        self._lock = threading.Lock()
        self.state = "stopped"
        self.error: str | None = None
        self.last_partial = ""
        self.last_final = ""
        self.dropped_chunks = 0
        self.processed_chunks = 0

    # -------------------------------------------------------------- lifecycle
    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _set_state(self, state: str) -> None:
        if state == self.state:
            return
        self.state = state
        if self.on_state:
            try:
                self.on_state(state)
            except Exception:
                pass

    def start(self) -> None:
        if self.running:
            return
        self._stop_evt.clear()
        self.error = None
        self.last_partial = ""
        self._drain()
        self._thread = threading.Thread(target=self._run, name="HavocVosk", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop_evt.set()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)
        self._thread = None
        self._set_state("stopped")

    def _drain(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def feed(self, pcm_bytes: bytes) -> None:
        """Queue PCM16 mono 16 kHz audio; drops data instead of blocking."""
        if not pcm_bytes or not self.running:
            return
        try:
            self._queue.put_nowait(pcm_bytes)
        except queue.Full:
            with self._lock:
                self.dropped_chunks += 1

    # ------------------------------------------------------------------ worker
    def _emit_partial(self, text: str) -> None:
        self.last_partial = text
        if self.on_partial:
            try:
                self.on_partial(text)
            except Exception:
                pass

    def _emit_final(self, text: str) -> None:
        self.last_final = text
        self.last_partial = ""
        if self.on_final:
            try:
                self.on_final(text)
            except Exception:
                pass

    def _run(self) -> None:
        self._set_state("loading")
        try:
            recognizer = self._factory(str(self.model_path))
        except Exception as exc:
            message = str(exc) or tr("The Vosk model could not be loaded.")
            self.error = message
            self._set_state("error")
            if self.on_error:
                try:
                    self.on_error(message)
                except Exception:
                    pass
            return
        self._set_state("listening")
        last_partial = ""
        last_audio_at = self._clock()
        while not self._stop_evt.is_set():
            try:
                chunk = self._queue.get(timeout=0.04)
            except queue.Empty:
                chunk = b""
            if chunk is None:
                break
            if chunk:
                last_audio_at = self._clock()
                with self._lock:
                    self.processed_chunks += 1
                try:
                    accepted = bool(recognizer.AcceptWaveform(chunk))
                    raw = recognizer.Result() if accepted else recognizer.PartialResult()
                except Exception as exc:
                    message = tr("Speech recognition error: {error}", error=exc)
                    self.error = message
                    self._set_state("error")
                    if self.on_error:
                        try:
                            self.on_error(message)
                        except Exception:
                            pass
                    return
                try:
                    payload = json.loads(raw) if raw else {}
                except ValueError:
                    payload = {}
                if accepted:
                    final = str(payload.get("text", "")).strip()
                    if final:
                        last_partial = ""
                        self._emit_final(final)
                else:
                    partial = str(payload.get("partial", "")).strip()
                    if partial != last_partial:
                        last_partial = partial
                        if partial:
                            self._emit_partial(partial)
                        else:
                            self.last_partial = ""
                continue
            # Queue is empty: flush a dangling partial after a short silence so
            # "final only" triggers fire quickly.
            if last_partial and (self._clock() - last_audio_at) >= self.silence_flush_s:
                try:
                    raw = recognizer.FinalResult()
                    payload = json.loads(raw) if raw else {}
                    final = str(payload.get("text", "")).strip() or last_partial
                except Exception:
                    final = last_partial
                last_partial = ""
                last_audio_at = self._clock()
                self._emit_final(final)
        self._set_state("stopped")
