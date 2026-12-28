"""Short release history shared by the README Updates section and the app.

The same version numbers, dates and short change lines appear in:
- README.md (section "Updates");
- Settings -> UPDATES (recent updates list);
- the update dialog (recent updates list);
- the notes of each GitHub release.

Keep this list short and scanable. Full details live in CHANGELOG.md.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReleaseEntry:
    version: str
    date: str
    changes: tuple[str, ...]


UPDATE_HISTORY: tuple[ReleaseEntry, ...] = (
    ReleaseEntry(
        version="1.2.0",
        date="2026-12-28",
        changes=(
            "Automatic updates from GitHub Releases (HTTPS, SHA-256 check, rollback, settings kept).",
            "New dark neon look with microphone hero and live waveform.",
            "All 32 original MP3s play byte-for-byte at full quality.",
            "First start and settings loading no longer crash; Pro leftovers removed.",
        ),
    ),
    ReleaseEntry(
        version="1.1.2",
        date="2026-12-22",
        changes=(
            "Sound editor no longer clips at small sizes or in right-to-left languages.",
            "Cleaner translations in 39 languages for visible labels and buttons.",
            "Windows layout check: 0 issues across 19 languages x 11 screens.",
        ),
    ),
    ReleaseEntry(
        version="1.1.1",
        date="2026-12-22",
        changes=(
            "39 UI languages: English, Dutch, French, German, Spanish and 34 more.",
            "Complete translated app and installer, with a 39-language setup wizard.",
            "Interface language setting, live switching, English fallback and RTL layout.",
        ),
    ),
    ReleaseEntry(
        version="1.1.0",
        date="2026-12-22",
        changes=(
            "Slimmer free edition: own sounds, custom packs and advanced tuning moved to planned Havoc Pro.",
            "Sound editor keeps hotkey, volume trim, cooldown and on/off; presets are read-only.",
            "Clear Havoc Pro note in the app and docs; one active built-in pack at a time.",
        ),
    ),
    ReleaseEntry(
        version="1.0.0",
        date="2026-12-21",
        changes=(
            "First public release: local Windows soundboard through VB-Cable with headphone monitor.",
            "32 original sounds in 4 packs, voice and scream triggers, hotkeys and volume matching.",
            "Live dashboard, panic mute, system tray, one-file EXE and Inno Setup installer.",
        ),
    ),
)


def update_history_text() -> str:
    """Compact plain-text list for the Settings page and the update dialog."""
    blocks: list[str] = []
    for entry in UPDATE_HISTORY:
        lines = [f"{entry.version} — {entry.date}"]
        lines.extend(f"• {change}" for change in entry.changes)
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


__all__ = ["ReleaseEntry", "UPDATE_HISTORY", "update_history_text"]
