# Contributing to Havoc

Thanks for helping! Bug reports, docs fixes, translations and small focused features are
welcome.

## Ground rules

- Be respectful. This project is for people of all ages and regions; keep content and
  examples friendly.
- **No copyrighted audio or third-party clips** in pull requests, tests or demo packs.
  Keep the default library as the 32 owner-supplied original MP3s in `data/owner_sounds/`
  (copied by `scripts/generate_default_sounds.py`), or use your own recordings that you
  license under MIT/CC0.
- Do not add scrapers or downloaders for third-party sound sites (see
  [THIRD-PARTY.md](THIRD-PARTY.md) for the reasons). The free edition ships only the
  owner-supplied original sound library.
- Do not add telemetry, analytics, accounts, ads or hidden network calls. Havoc stays
  100% local.
- Never commit personal data: real names, email addresses, Windows user paths, tokens,
  Discord/user names, or screenshots with them. See [SECURITY.md](SECURITY.md).
- By contributing you agree that your work is released under the project's MIT license.

## Development setup

Requirements: 64-bit Python 3.10+ on Windows 10/11 for audio, or any OS for UI/DSP tests.

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe scripts\generate_default_sounds.py
.venv\Scripts\python.exe scripts\download_model.py
.venv\Scripts\python.exe -m pytest tests -q
.venv\Scripts\python.exe run_havoc.py
```

`build_exe.bat` does all of the above and builds `dist\Havoc.exe`.

On Linux, Qt can run headless with `QT_QPA_PLATFORM=offscreen`; the GUI tests need the
usual Qt system libraries and may be skipped automatically when PySide6 is missing.

## What to work on

- Check open issues first, or open one to describe the problem before a big change.
- Keep pull requests small and focused. One topic per PR.
- Add or update tests for logic you change. Run `pytest tests -q` before opening the PR.
- Follow the existing style: plain Python dataclasses, type hints where already used,
  120-column lines, no new runtime dependencies without a strong reason.
- Screenshots in the README are rendered by `scripts/make_showcase.py`; run it after UI
  changes if you can and include updated PNGs.

## Commit messages

Short imperative subject, for example `Fix hotkey capture for F13 keys`. Explain why in
the body when it is not obvious.

## Do not touch

- `.github/` workflows and the release process are maintained separately; ask before
  changing them.
- Do not rewrite published history or force-push `main`.
