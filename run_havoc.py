#!/usr/bin/env python3
"""Start Havoc from a source checkout: ``python run_havoc.py``."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from havoc.gui.app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
