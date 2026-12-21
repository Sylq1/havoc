"""Allow starting Havoc as a Python module."""

from .gui.app import main

if __name__ == "__main__":
    raise SystemExit(main())
