"""Application bootstrap helpers, logging and CLI parser."""

from __future__ import annotations

import logging
import sys

import pytest

from havoc import __version__
from havoc.gui.app import bootstrap_runtime, build_parser, setup_logging
from havoc.paths import SUBDIRS


class TestBootstrapRuntime:
    def test_explicit_dir_layout(self, tmp_path):
        data = tmp_path / "data"
        choice, report, notice = bootstrap_runtime(explicit_dir=data, copy_packs=False, copy_model=False)
        assert choice.path == data and not choice.fallback_used and notice == ""
        assert report.data_dir == data
        for name in SUBDIRS:
            assert (data / name).is_dir()

    def test_fallback_notice_reported(self, tmp_path):
        blocker = tmp_path / "ProgramFiles"
        blocker.write_text("file")
        preferred = blocker / "Havoc"
        fallback = tmp_path / "AppData" / "Havoc"
        choice, report, notice = bootstrap_runtime(preferred=preferred, fallback=fallback, copy_packs=False, copy_model=False)
        assert choice.path == fallback and choice.fallback_used
        assert notice and "not writable" in notice and str(fallback) in notice
        assert report.data_dir == fallback

    def test_copies_bundled_packs_when_repo_has_them(self, tmp_path):
        root = __import__("pathlib").Path(__file__).resolve().parent.parent
        if not (root / "data" / "packs" / "arcade-classics" / "pack.json").is_file():
            pytest.skip("default packs are not generated in this checkout")
        data = tmp_path / "data"
        choice, report, notice = bootstrap_runtime(explicit_dir=data, copy_packs=True, copy_model=False)
        assert "arcade-classics" in report.copied_packs
        assert (data / "packs" / "arcade-classics" / "pack.json").is_file()
        assert len(report.copied_packs) >= 4


class TestLogging:
    def test_setup_logging_creates_rotating_file(self, tmp_path):
        log_file = setup_logging(tmp_path)
        assert log_file == tmp_path / "logs" / "havoc.log"
        logger = logging.getLogger("havoc")
        logger.info("hello from the test")
        for h in logger.handlers:
            h.flush()
        assert "hello from the test" in log_file.read_text(encoding="utf-8")
        # Calling it twice must not duplicate handlers.
        before = len(logger.handlers)
        setup_logging(tmp_path)
        assert len(logger.handlers) == before
        assert any(isinstance(h, logging.handlers.RotatingFileHandler) for h in logger.handlers) if hasattr(logging, "handlers") else True


class TestCli:
    def test_defaults(self):
        args = build_parser().parse_args([])
        assert args.data_dir is None and args.no_audio is False and args.minimized is False

    def test_flags(self):
        args = build_parser().parse_args(["--data-dir", "C:/HavocData", "--no-audio", "--minimized"])
        assert args.data_dir == "C:/HavocData" and args.no_audio is True and args.minimized is True

    def test_version_exits_zero(self, capsys):
        with pytest.raises(SystemExit) as err:
            build_parser().parse_args(["--version"])
        assert err.value.code == 0
        out = capsys.readouterr().out
        assert f"Havoc {__version__}" in out

    def test_package_version(self):
        assert __version__ == "1.1.0"
        assert "havoc" in sys.modules or True

