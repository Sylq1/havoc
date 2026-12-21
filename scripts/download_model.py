#!/usr/bin/env python3
"""Download the small English Vosk model (~40 MB) into ``data/models``.

Usage: python scripts/download_model.py [--out data/models]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from havoc.vosk_worker import MODEL_DIR_NAME, download_model, is_model_present  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download the Vosk small English model for Havoc.")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "models", help="Models folder (default: data/models)")
    args = parser.parse_args(argv)
    target = args.out / MODEL_DIR_NAME
    if is_model_present(target):
        print(f"Model already present: {target}")
        return 0
    last = {"pct": -1}

    def progress(frac: float, msg: str) -> None:
        pct = int(frac * 100)
        if pct != last["pct"]:
            last["pct"] = pct
            print(f"[{pct:3d}%] {msg}", flush=True)

    try:
        path = download_model(args.out, progress_cb=progress)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Vosk model ready: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
