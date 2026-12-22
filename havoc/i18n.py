"""Interface translations for Havoc.

The source language is English: ``tr("Save settings")`` returns the English
text when the active language is English and the translation otherwise.
Missing, empty or whitespace-only translations always fall back to the English
source text (never to an empty string or a key name).

The language follows the system locale by default ("auto") or the choice
saved in ``Settings.ui_language``.  This module has no Qt dependency so the
resolution logic and catalogs are unit-testable.
"""

from __future__ import annotations

import os
import threading

from .i18n_data import TRANSLATIONS as _TRANSLATIONS

# UI languages (English is the source language; the other 38 are translated in
# havoc/i18n_data.py).  Speech-recognition (Vosk) languages are separate.
LANGUAGES: tuple[str, ...] = (
    "en", "nl", "fr", "de", "es", "it", "pt", "pt_br", "pl", "cs", "sk",
    "hu", "ro", "bg", "el", "hr", "sr", "sl", "sv", "da", "no", "fi",
    "et", "lv", "lt", "uk", "ru", "tr", "ar", "he", "hi", "id", "ms",
    "th", "vi", "ja", "ko", "zh_hans", "zh_hant",
)
LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "nl": "Nederlands",
    "fr": "Français",
    "de": "Deutsch",
    "es": "Español",
    "it": "Italiano",
    "pt": "Português",
    "pt_br": "Português (Brasil)",
    "pl": "Polski",
    "cs": "Čeština",
    "sk": "Slovenčina",
    "hu": "Magyar",
    "ro": "Română",
    "bg": "Български",
    "el": "Ελληνικά",
    "hr": "Hrvatski",
    "sr": "Српски",
    "sl": "Slovenščina",
    "sv": "Svenska",
    "da": "Dansk",
    "no": "Norsk",
    "fi": "Suomi",
    "et": "Eesti",
    "lv": "Latviešu",
    "lt": "Lietuvių",
    "uk": "Українська",
    "ru": "Русский",
    "tr": "Türkçe",
    "ar": "العربية",
    "he": "עברית",
    "hi": "हिन्दी",
    "id": "Bahasa Indonesia",
    "ms": "Bahasa Melayu",
    "th": "ไทย",
    "vi": "Tiếng Việt",
    "ja": "日本語",
    "ko": "한국어",
    "zh_hans": "简体中文",
    "zh_hant": "繁體中文",
}
AUTO_LANGUAGE = "auto"
RTL_LANGUAGES: tuple[str, ...] = ("ar", "he")

# Windows LANGID primary language ids -> supported codes.  Region/script
# variants (pt-BR, zh-Hans/Hant, Norwegian Bokmal) are resolved from the full
# locale name first and fall back to these primary mappings.
_WIN_LANGIDS = {
    0x01: "ar", 0x02: "bg", 0x05: "cs", 0x06: "da", 0x07: "de", 0x08: "el",
    0x09: "en", 0x0A: "es", 0x0B: "fi", 0x0C: "fr", 0x0D: "he", 0x0E: "hu",
    0x10: "it", 0x11: "ja", 0x12: "ko", 0x13: "nl", 0x14: "no", 0x15: "pl",
    0x16: "pt", 0x18: "ro", 0x19: "ru", 0x1A: "hr", 0x1B: "sk", 0x1C: "sr",
    0x1D: "sv", 0x1E: "th", 0x1F: "tr", 0x21: "id", 0x22: "uk", 0x24: "sl",
    0x25: "et", 0x26: "lv", 0x27: "lt", 0x2A: "vi", 0x39: "hi", 0x3E: "ms",
}

# Fonts shipped with a standard Windows 10/11 install.  Qt uses the first
# family that has the needed glyphs (and Windows font fallback covers the
# rest), so every script renders without bundling font files.
_FONT_FALLBACKS = (
    "Segoe UI", "Segoe UI Variable", "Tahoma", "Arial", "Nirmala UI",
    "Leelawadee UI", "Malgun Gothic", "Microsoft YaHei UI",
    "Microsoft JhengHei UI", "Yu Gothic UI", "Noto Sans", "DejaVu Sans",
)
_SCRIPT_FONTS = {
    "ar": ("Segoe UI", "Tahoma", "Arial", "Noto Sans Arabic"),
    "he": ("Segoe UI", "Tahoma", "Arial", "Noto Sans Hebrew"),
    "hi": ("Nirmala UI", "Mangal", "Segoe UI", "Arial"),
    "th": ("Leelawadee UI", "Tahoma", "Segoe UI"),
    "ja": ("Yu Gothic UI", "Meiryo UI", "MS Gothic", "Segoe UI"),
    "ko": ("Malgun Gothic", "Gulim", "Batang", "Segoe UI"),
    "zh_hans": ("Microsoft YaHei UI", "Microsoft YaHei", "SimSun", "Segoe UI"),
    "zh_hant": ("Microsoft JhengHei UI", "Microsoft JhengHei", "MingLiU", "Segoe UI"),
    "el": ("Segoe UI", "Arial", "Tahoma"),
    "ru": ("Segoe UI", "Arial", "Tahoma"),
    "uk": ("Segoe UI", "Arial", "Tahoma"),
    "bg": ("Segoe UI", "Arial", "Tahoma"),
    "sr": ("Segoe UI", "Arial", "Tahoma"),
}

_lock = threading.RLock()
_current = "en"
_previous = "en"


def _code(value: str | None) -> str:
    text = str(value or "").strip().lower()
    if not text or text in ("c", "posix", "auto", "system", "default"):
        return ""
    text = text.split(":", 1)[0]
    text = text.split(".", 1)[0].split("@", 1)[0]
    text = text.replace("-", "_")
    if text in ("pt_br", "zh_cn", "zh_sg", "zh_hans"):
        return "pt_br" if text == "pt_br" else "zh_hans"
    if text in ("zh_tw", "zh_hk", "zh_mo", "zh_hant"):
        return "zh_hant"
    if text in ("nb", "nn", "nb_no", "nn_no", "no_no"):
        return "no"
    if text in LANGUAGES:
        return text
    base, _, region = text.partition("_")
    if base == "pt":
        return "pt_br" if region == "br" else "pt"
    if base == "zh":
        return "zh_hant" if region in ("tw", "hk", "mo") else "zh_hans"
    if base in ("nb", "nn"):
        return "no"
    return base if base in LANGUAGES else ""


def detect_system_language(env: dict[str, str] | None = None) -> str:
    """Detect the UI language from the environment / Windows UI language."""
    environ = os.environ if env is None else env
    for key in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        raw = str(environ.get(key) or "").strip()
        if not raw:
            continue
        for part in raw.split(":"):
            code = _code(part)
            if code:
                return code
    if os.name == "nt" and env is None:
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            try:
                locale_name = ctypes.create_unicode_buffer(85)
                if kernel32.GetUserDefaultLocaleName(locale_name, 85):
                    code = _code(locale_name.value)
                    if code:
                        return code
            except Exception:
                pass
            langid = int(kernel32.GetUserDefaultUILanguage())
            code = _WIN_LANGIDS.get(langid & 0x3FF)
            if code:
                return code
        except Exception:
            pass
    return "en"


def resolve_language(preference: str | None = "auto", *, system: str | None = None) -> str:
    """Map a stored preference (or "auto") to one of :data:`LANGUAGES`."""
    pref = str(preference or "").strip().lower()
    if pref and pref not in ("auto", "system", "default"):
        code = _code(pref)
        if code:
            return code
    if system is not None:
        code = _code(system)
        if code:
            return code
    return detect_system_language()


def set_language(code: str) -> str:
    """Set the active UI language; returns the resolved code."""
    global _current, _previous
    raw = str(code or "").strip().lower()
    if raw in ("", AUTO_LANGUAGE, "system", "default"):
        resolved = resolve_language("auto")
    else:
        resolved = _code(raw) or "en"
    with _lock:
        if resolved != _current:
            _previous = _current
        _current = resolved
    return resolved


def get_language() -> str:
    with _lock:
        return _current


def previous_language() -> str:
    """Language that was active before the last set_language() change."""
    with _lock:
        return _previous


def reverse_lookup(language: str) -> dict[str, str]:
    """Map text shown in *language* back to its English source key."""
    lang = _code(language) or "en"
    english = _TRANSLATIONS.get("en", {})
    if lang == "en":
        return {key: key for key in english}
    table = _TRANSLATIONS.get(lang, {})
    result: dict[str, str] = {}
    for key in english:
        value = table.get(key)
        if isinstance(value, str) and value.strip():
            result.setdefault(value, key)
        else:
            result.setdefault(key, key)
    return result


def is_rtl(language: str | None = None) -> bool:
    """True for right-to-left UI languages (Arabic and Hebrew)."""
    return (get_language() if language is None else _code(language)) in RTL_LANGUAGES


def font_families_for_language(language: str | None = None) -> list[str]:
    """Ordered font family list available on a standard Windows PC."""
    lang = get_language() if language is None else _code(language)
    families: list[str] = []
    for family in _SCRIPT_FONTS.get(lang, ()) + _FONT_FALLBACKS:
        if family not in families:
            families.append(family)
    return families


def tr(text: str, **kwargs) -> str:
    """Translate an English source string and format placeholders.

    Missing or empty translations always fall back to the English source text,
    never to an empty string or to a key name.
    """
    lang = get_language()
    translated = text
    if lang != "en":
        table = _TRANSLATIONS.get(lang) or {}
        value = table.get(text)
        if isinstance(value, str) and value.strip():
            translated = value
        else:
            english = (_TRANSLATIONS.get("en") or {}).get(text)
            if isinstance(english, str) and english.strip():
                translated = english
    else:
        english = (_TRANSLATIONS.get("en") or {}).get(text)
        if isinstance(english, str) and english.strip():
            translated = english
    if kwargs:
        try:
            return translated.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return translated
    return translated


__all__ = [
    "AUTO_LANGUAGE",
    "LANGUAGES",
    "LANGUAGE_NAMES",
    "RTL_LANGUAGES",
    "detect_system_language",
    "font_families_for_language",
    "get_language",
    "is_rtl",
    "previous_language",
    "resolve_language",
    "reverse_lookup",
    "set_language",
    "tr",
]
