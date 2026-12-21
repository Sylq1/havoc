"""Vosk worker: real model (when available) and deterministic fake-recognizer tests."""

from __future__ import annotations

import json
import time
import urllib.request
import zipfile
from pathlib import Path

import pytest

from havoc.vosk_worker import (
    MODEL_DIR_NAME,
    ModelDownloadError,
    VoskModelError,
    VoskWorker,
    download_model,
    is_model_present,
)

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "data" / "models" / MODEL_DIR_NAME
FIXTURE_WAV = ROOT / "tests" / "fixtures" / "vosk_test.wav"
# Spoken digits ("one zero zero zero one ...") from the Vosk example set.
FIXTURE_URL = "https://raw.githubusercontent.com/alphacep/vosk-api/master/python/example/test.wav"


def ensure_fixture_wav() -> bool:
    """Return True when the sample WAV is present, downloading it once if needed."""
    if FIXTURE_WAV.is_file():
        return True
    try:
        FIXTURE_WAV.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(FIXTURE_URL, headers={"User-Agent": "Havoc-tests/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read()
        if len(data) < 10_000 or data[:4] != b"RIFF":
            return False
        FIXTURE_WAV.write_bytes(data)
        return True
    except Exception:
        return False


def wait_until(cond, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeRecognizer:
    """Deterministic recognizer: text chunks act as commands."""

    def __init__(self) -> None:
        self.partial = ""
        self.final = ""

    def AcceptWaveform(self, chunk: bytes) -> bool:
        command = chunk.decode("utf-8")
        if command == "raise":
            raise RuntimeError("recognizer exploded")
        if command.startswith("final:"):
            self.final = command.split(":", 1)[1]
            self.partial = ""
            return True
        if command.startswith("partial:"):
            self.partial = command.split(":", 1)[1]
            return False
        if command == "clear":
            self.partial = ""
            return False
        return False

    def Result(self) -> str:
        return json.dumps({"text": self.final})

    def PartialResult(self) -> str:
        return json.dumps({"partial": self.partial})

    def FinalResult(self) -> str:
        text, self.partial = self.partial, ""
        return json.dumps({"text": text})


class Harness:
    def __init__(self, *, factory=None, clock=None, **kwargs):
        self.partials: list[str] = []
        self.finals: list[str] = []
        self.errors: list[str] = []
        self.states: list[str] = []
        self.factory_calls: list[str] = []
        self.clock = clock or FakeClock()
        self.recognizer = FakeRecognizer()

        def default_factory(path: str):
            self.factory_calls.append(path)
            return self.recognizer

        self.worker = VoskWorker(
            "fake-model-path",
            on_partial=self.partials.append,
            on_final=self.finals.append,
            on_error=self.errors.append,
            on_state=self.states.append,
            recognizer_factory=factory or default_factory,
            clock=self.clock,
            **kwargs,
        )

    def start(self):
        self.worker.start()
        assert wait_until(lambda: "listening" in self.states)
        return self.worker

    def send(self, text: str):
        self.worker.feed(text.encode("utf-8"))

    def stop(self):
        self.worker.stop()


class TestVoskWorkerWithFakeRecognizer:
    def test_partial_results_deduplicated(self):
        h = Harness()
        h.start()
        assert h.states == ["loading", "listening"]
        assert h.factory_calls == ["fake-model-path"]
        h.send("partial:hello")
        h.send("partial:hello")
        h.send("partial:hello world")
        assert wait_until(lambda: h.partials == ["hello", "hello world"])
        time.sleep(0.05)
        assert h.partials == ["hello", "hello world"]

    def test_empty_partial_is_not_emitted_and_resets(self):
        h = Harness()
        h.start()
        h.send("partial:hi")
        assert wait_until(lambda: h.partials == ["hi"])
        h.send("clear")
        assert wait_until(lambda: h.worker.last_partial == "")
        h.send("partial:hi")
        assert wait_until(lambda: h.partials == ["hi", "hi"])

    def test_final_result_emitted(self):
        h = Harness()
        h.start()
        h.send("partial:bruh")
        assert wait_until(lambda: h.partials == ["bruh"])
        h.send("final:bruh moment")
        assert wait_until(lambda: h.finals == ["bruh moment"])
        assert h.worker.last_final == "bruh moment"
        assert h.worker.last_partial == ""

    def test_empty_final_not_emitted(self):
        h = Harness()
        h.start()
        h.send("final:")
        h.send("partial:hey")
        assert wait_until(lambda: h.partials == ["hey"])
        assert h.finals == []

    def test_silence_flushes_dangling_partial(self):
        clock = FakeClock()
        h = Harness(clock=clock, silence_flush_s=0.7)
        h.start()
        h.send("partial:vine boom")
        assert wait_until(lambda: h.partials == ["vine boom"])
        time.sleep(0.08)  # worker is now polling an empty queue
        clock.now += 1.0
        assert wait_until(lambda: h.finals == ["vine boom"])
        assert h.worker.last_partial == ""

    def test_no_flush_without_partial(self):
        clock = FakeClock()
        h = Harness(clock=clock, silence_flush_s=0.1)
        h.start()
        clock.now += 5.0
        time.sleep(0.12)
        assert h.finals == []

    def test_factory_failure_reports_error_state(self):
        def bad_factory(_path):
            raise VoskModelError("model is missing")

        h = Harness(factory=bad_factory)
        h.worker.start()
        assert wait_until(lambda: h.errors == ["model is missing"])
        assert h.states == ["loading", "error"]
        assert h.worker.state == "error"
        assert h.worker.error == "model is missing"
        assert not h.worker.running

    def test_recognizer_exception_reports_error(self):
        h = Harness()
        h.start()
        h.send("raise")
        assert wait_until(lambda: h.errors and "Speech recognition error" in h.errors[0])
        assert "recognizer exploded" in h.errors[0]
        assert wait_until(lambda: not h.worker.running)
        assert h.states[-1] == "error"

    def test_feed_ignored_when_not_running(self):
        h = Harness()
        h.worker.feed(b"partial:hello")  # not started
        time.sleep(0.05)
        assert h.partials == []
        h.start()
        h.stop()
        h.worker.feed(b"partial:hello")
        time.sleep(0.05)
        assert h.partials == []
        assert h.states[-1] == "stopped"

    def test_stop_reports_stopped_state(self):
        h = Harness()
        w = h.start()
        w.stop()
        assert not w.running
        assert h.states == ["loading", "listening", "stopped"]
        assert w.processed_chunks == 0

    def test_callback_exceptions_do_not_kill_worker(self):
        def bad_partial(_text):
            raise RuntimeError("ui crashed")

        worker = VoskWorker(
            "fake",
            on_partial=bad_partial,
            on_state=lambda s: None,
            recognizer_factory=lambda p: FakeRecognizer(),
        )
        worker.start()
        assert wait_until(lambda: worker.state == "listening")
        worker.feed(b"partial:hello")
        worker.feed(b"final:done")
        assert wait_until(lambda: worker.last_final == "done")
        worker.stop()

    def test_queue_full_drops_instead_of_blocking(self):
        gate = {"open": False}

        def slow_factory(_path):
            rec = FakeRecognizer()
            orig = rec.AcceptWaveform

            def slow(chunk):
                while not gate["open"]:
                    time.sleep(0.005)
                return orig(chunk)

            rec.AcceptWaveform = slow  # type: ignore[method-assign]
            return rec

        h = Harness(factory=slow_factory, max_queue=2)
        h.worker.start()
        assert wait_until(lambda: h.worker.state == "listening")
        h.send("partial:one")
        assert wait_until(lambda: h.worker.processed_chunks == 0 and h.worker._queue.qsize() == 1)
        # Worker is blocked on the first chunk; the next two overflow the queue.
        h.send("partial:two")
        h.send("partial:three")
        assert h.worker.dropped_chunks >= 1
        gate["open"] = True
        h.worker.stop()

    def test_processed_chunks_counter(self):
        h = Harness()
        h.start()
        h.send("partial:a")
        h.send("final:b")
        assert wait_until(lambda: h.finals == ["b"])
        # The final shows after both chunks were processed (plus possibly the stop sentinel).
        assert h.worker.processed_chunks == 2


class TestModelDetectionAndDownload:
    def test_is_model_present(self, tmp_path):
        assert not is_model_present(tmp_path / "nope")
        empty = tmp_path / "empty"
        empty.mkdir()
        assert not is_model_present(empty)
        conf = tmp_path / "m1" / "conf"
        conf.mkdir(parents=True)
        assert is_model_present(tmp_path / "m1")
        am = tmp_path / "m2" / "am"
        am.mkdir(parents=True)
        assert is_model_present(tmp_path / "m2")
        mc = tmp_path / "m3"
        mc.mkdir()
        (mc / "model.conf").write_text("x")
        assert is_model_present(mc)

    def test_download_reuses_existing_model(self, tmp_path):
        model = tmp_path / MODEL_DIR_NAME
        (model / "conf").mkdir(parents=True)
        progress = []
        result = download_model(tmp_path, progress_cb=lambda f, m: progress.append((f, m)), url="https://invalid.invalid/x.zip")
        assert result == model
        assert progress == [(1.0, "Model already installed.")]

    def test_download_from_local_zip_url(self, tmp_path):
        # Build a small fake model archive and serve it via a file:// URL.
        src_zip = tmp_path / "model.zip"
        with zipfile.ZipFile(src_zip, "w") as zf:
            zf.writestr(f"{MODEL_DIR_NAME}/conf/mfcc.conf", "--sample-frequency=16000\n")
            zf.writestr(f"{MODEL_DIR_NAME}/am/final.mdl", b"fake model")
            zf.writestr(f"{MODEL_DIR_NAME}/README", "test model")
        models_dir = tmp_path / "models"
        progress = []
        result = download_model(models_dir, progress_cb=lambda f, m: progress.append((round(f, 2), m)), url=src_zip.as_uri())
        assert result == models_dir / MODEL_DIR_NAME
        assert is_model_present(result)
        assert (result / "am" / "final.mdl").read_bytes() == b"fake model"
        assert any(m.startswith("Downloading") for _, m in progress)
        assert not (models_dir / f".{MODEL_DIR_NAME}.download.zip").exists()
        assert not list(models_dir.glob(".vosk_extract_*"))

    def test_download_single_nested_folder_layout(self, tmp_path):
        # Archive with a differently named top-level folder still lands in MODEL_DIR_NAME.
        src_zip = tmp_path / "model.zip"
        with zipfile.ZipFile(src_zip, "w") as zf:
            zf.writestr("vosk-model-small-en-us-0.15/conf/model.conf", "x")
        models_dir = tmp_path / "models"
        result = download_model(models_dir, url=src_zip.as_uri())
        assert result == models_dir / MODEL_DIR_NAME
        assert (result / "conf" / "model.conf").is_file()

    def test_download_archive_without_model_fails(self, tmp_path):
        src_zip = tmp_path / "junk.zip"
        with zipfile.ZipFile(src_zip, "w") as zf:
            zf.writestr("readme.txt", "nothing here")
        with pytest.raises(ModelDownloadError, match="does not contain a Vosk model"):
            download_model(tmp_path / "models", url=src_zip.as_uri())

    def test_download_bad_zip_fails_with_helpful_message(self, tmp_path):
        bad = tmp_path / "bad.zip"
        bad.write_bytes(b"this is not a zip archive")
        with pytest.raises(ModelDownloadError) as err:
            download_model(tmp_path / "models", url=bad.as_uri())
        assert "alphacephei.com" in str(err.value)

    def test_download_missing_url_fails(self, tmp_path):
        with pytest.raises(ModelDownloadError):
            download_model(tmp_path / "models", url=(tmp_path / "missing.zip").as_uri())


@pytest.mark.skipif(not is_model_present(MODEL_DIR), reason="Vosk model not downloaded in this checkout")
@pytest.mark.skipif(not ensure_fixture_wav(), reason="Vosk test WAV not available (offline and not cached)")
class TestRealVoskModel:
    def test_real_model_partials_and_final_text(self):
        import wave

        with wave.open(str(FIXTURE_WAV), "rb") as wf:
            assert wf.getframerate() == 16000 and wf.getnchannels() == 1 and wf.getsampwidth() == 2
            pcm = wf.readframes(wf.getnframes())

        partials: list[str] = []
        finals: list[str] = []
        errors: list[str] = []
        states: list[str] = []
        worker = VoskWorker(
            MODEL_DIR,
            on_partial=partials.append,
            on_final=finals.append,
            on_error=errors.append,
            on_state=states.append,
        )
        worker.start()
        assert wait_until(lambda: "listening" in states, timeout=20.0), (states, errors)
        chunk = 3200  # 0.1 s PCM16 at 16 kHz
        for i in range(0, len(pcm), chunk):
            worker.feed(pcm[i : i + chunk])
        # Streaming partials grow word by word; the whole phrase eventually
        # shows up in a partial and/or in the flushed final result.
        assert wait_until(lambda: any("one zero zero zero one" in t for t in partials + finals), timeout=30.0), (partials, finals)
        assert len(partials) >= 3
        assert "one" in partials[0]
        worker.stop()
        assert errors == []
        assert worker.processed_chunks > 0
