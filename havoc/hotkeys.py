"""Hotkey parsing, Win32 registration and conflict memory.

Hotkey strings look like ``Ctrl+Alt+M`` or ``Ctrl+Shift+F1``.  The parser is
pure Python and unit-tested on every platform.  Global hotkeys use the Win32
``RegisterHotKey`` API (no extra dependency, works in fullscreen games).
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from .i18n import tr

MODIFIER_ORDER = ("Ctrl", "Alt", "Shift", "Win")

_MODIFIER_ALIASES = {
    "ctrl": "Ctrl", "control": "Ctrl", "ctl": "Ctrl",
    "alt": "Alt", "option": "Alt",
    "shift": "Shift",
    "win": "Win", "super": "Win", "meta": "Win", "windows": "Win", "cmd": "Win",
}

# Named keys -> canonical name.  Letters (A-Z) and digits (0-9) are handled
# separately.  Single punctuation keys are supported through _PUNCT_KEYS.
_NAMED_KEYS = {
    "space": "Space", "spacebar": "Space",
    "tab": "Tab",
    "enter": "Enter", "return": "Enter",
    "esc": "Esc", "escape": "Esc",
    "backspace": "Backspace",
    "insert": "Insert", "ins": "Insert",
    "delete": "Delete", "del": "Delete",
    "home": "Home", "end": "End",
    "pageup": "PageUp", "pgup": "PageUp",
    "pagedown": "PageDown", "pgdn": "PageDown",
    "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "pause": "Pause", "printscreen": "PrintScreen", "prtsc": "PrintScreen",
    "numpad0": "Numpad0", "numpad1": "Numpad1", "numpad2": "Numpad2",
    "numpad3": "Numpad3", "numpad4": "Numpad4", "numpad5": "Numpad5",
    "numpad6": "Numpad6", "numpad7": "Numpad7", "numpad8": "Numpad8",
    "numpad9": "Numpad9",
    "numpadadd": "NumpadAdd", "numpadplus": "NumpadAdd",
    "numpadsub": "NumpadSub", "numpadsubtract": "NumpadSub",
    "numpadmul": "NumpadMul", "numpadmultiply": "NumpadMul",
    "numpaddiv": "NumpadDiv", "numpaddivide": "NumpadDiv",
    "numpaddecimal": "NumpadDecimal",
    "comma": "Comma", ",": "Comma",
    "period": "Period", ".": "Period",
    "slash": "Slash", "/": "Slash",
    "semicolon": "Semicolon", ";": "Semicolon",
    "minus": "Minus", "-": "Minus",
    "plus": "Plus", "=": "Plus", "equals": "Plus",
    "bracketleft": "BracketLeft", "[": "BracketLeft",
    "bracketright": "BracketRight", "]": "BracketRight",
    "backslash": "Backslash", "\\": "Backslash",
    "quote": "Quote", "'": "Quote",
    "backquote": "Backquote", "`": "Backquote",
}

_WIN32_VK = {
    "Space": 0x20, "Tab": 0x09, "Enter": 0x0D, "Esc": 0x1B, "Backspace": 0x08,
    "Insert": 0x2D, "Delete": 0x2E, "Home": 0x24, "End": 0x23,
    "PageUp": 0x21, "PageDown": 0x22, "Up": 0x26, "Down": 0x28,
    "Left": 0x25, "Right": 0x27, "Pause": 0x13, "PrintScreen": 0x2C,
    "Numpad0": 0x60, "Numpad1": 0x61, "Numpad2": 0x62, "Numpad3": 0x63,
    "Numpad4": 0x64, "Numpad5": 0x65, "Numpad6": 0x66, "Numpad7": 0x67,
    "Numpad8": 0x68, "Numpad9": 0x69, "NumpadMul": 0x6A, "NumpadAdd": 0x6B,
    "NumpadSub": 0x6D, "NumpadDecimal": 0x6E, "NumpadDiv": 0x6F,
    "Comma": 0xBC, "Period": 0xBE, "Slash": 0xBF, "Semicolon": 0xBA,
    "Minus": 0xBD, "Plus": 0xBB, "BracketLeft": 0xDB, "BracketRight": 0xDD,
    "Backslash": 0xDC, "Quote": 0xDE, "Backquote": 0xC0,
}
_WIN32_MOD = {"Alt": 0x0001, "Ctrl": 0x0002, "Shift": 0x0004, "Win": 0x0008}
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
ERROR_HOTKEY_ALREADY_REGISTERED = 1409


class HotkeyError(ValueError):
    """A hotkey string is invalid."""


@dataclass(frozen=True)
class Hotkey:
    modifiers: frozenset[str]
    key: str

    def __str__(self) -> str:
        mods = [m for m in MODIFIER_ORDER if m in self.modifiers]
        return "+".join(mods + [self.key])

    @property
    def canonical(self) -> str:
        return str(self)


def parse_hotkey(text: str, *, allow_bare_function_keys: bool = True) -> Hotkey:
    """Parse a hotkey string.  Raises HotkeyError for invalid input."""
    if not isinstance(text, str):
        raise HotkeyError(tr("Hotkey must be text."))
    raw = text.strip()
    if not raw:
        raise HotkeyError(tr("Hotkey is empty."))
    parts = [p.strip() for p in raw.split("+")]
    # Allow trailing '+' key ("Ctrl++") by merging empty pieces from "++".
    if any(p == "" for p in parts):
        raise HotkeyError(tr("Invalid hotkey '{hotkey}'.", hotkey=text))
    *mod_parts, key_part = parts
    mods: set[str] = set()
    for part in mod_parts:
        canon = _MODIFIER_ALIASES.get(part.lower())
        if canon is None:
            raise HotkeyError(tr("Unknown modifier '{modifier}' in '{hotkey}'.", modifier=part, hotkey=text))
        mods.add(canon)
    key = _canonical_key(key_part)
    if key is None:
        raise HotkeyError(tr("Unknown key '{key}' in '{hotkey}'.", key=key_part, hotkey=text))
    if key in ("Ctrl", "Alt", "Shift", "Win"):
        raise HotkeyError(tr("'{key}' is a modifier, not a key.", key=key_part))
    if not mods:
        is_fkey = key.startswith("F") and key[1:].isdigit()
        if not (allow_bare_function_keys and (is_fkey or key == "Pause")):
            raise HotkeyError(
                tr("Use at least one modifier (Ctrl, Alt, Shift or Win), or a function key such as F9.")
            )
    return Hotkey(frozenset(mods), key)


def _canonical_key(part: str) -> str | None:
    low = part.lower()
    if len(part) == 1 and part.isalpha() and part.isascii():
        return part.upper()
    if len(part) == 1 and part.isdigit():
        return part
    if re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", low):
        return low.upper()
    return _NAMED_KEYS.get(low)


def canonical_hotkey(text: str) -> str:
    """Return the canonical form (e.g. ``ctrl + shift + f1`` -> ``Ctrl+Shift+F1``)."""
    return str(parse_hotkey(text))


def is_valid_hotkey(text: str) -> bool:
    try:
        parse_hotkey(text)
        return True
    except HotkeyError:
        return False


def hotkey_vk(key: str) -> int:
    """Virtual-key code for a canonical key name (pure function)."""
    if len(key) == 1 and (key.isalpha() and key.isascii() or key.isdigit()):
        return ord(key.upper())
    if re.fullmatch(r"F([1-9]|1[0-9]|2[0-4])", key):
        return 0x70 + int(key[1:]) - 1
    if key in _WIN32_VK:
        return _WIN32_VK[key]
    raise HotkeyError(tr("No virtual-key code for '{key}'.", key=key))


def to_win32(hotkey: str | Hotkey) -> tuple[int, int]:
    """Return ``(modifier_mask, vk)`` for ``RegisterHotKey``."""
    hk = hotkey if isinstance(hotkey, Hotkey) else parse_hotkey(hotkey)
    mods = 0
    for mod in hk.modifiers:
        mods |= _WIN32_MOD[mod]
    return mods, hotkey_vk(hk.key)


# --------------------------------------------------------------- hotkey pools
def _build_pool() -> list[str]:
    pool: list[str] = []
    digits = list("1234567890")
    for prefix in ("Ctrl+Alt", "Ctrl+Alt+Shift", "Ctrl+Shift", "Alt+Shift"):
        for d in digits:
            pool.append(f"{prefix}+{d}")
    for prefix in ("Ctrl+Alt", "Ctrl+Shift", "Ctrl+Alt+Shift", "Alt+Shift"):
        for n in range(1, 13):
            pool.append(f"{prefix}+F{n}")
    letters = [chr(c) for c in range(ord("A"), ord("Z") + 1)]
    for prefix in ("Ctrl+Shift", "Ctrl+Alt+Shift"):
        for ch in letters:
            pool.append(f"{prefix}+{ch}")
    # De-duplicate while keeping order.
    seen: set[str] = set()
    out: list[str] = []
    for item in pool:
        key = canonical_hotkey(item)
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


HOTKEY_POOL: list[str] = _build_pool()


def allocate_hotkey(
    used: Iterable[str],
    *,
    offset: int = 0,
    exclude: Iterable[str] = (),
) -> str:
    """Return the first free hotkey from the pool, or '' when none is left."""
    used_canon: set[str] = set()
    for hk in used:
        try:
            used_canon.add(canonical_hotkey(hk))
        except HotkeyError:
            continue
    for hk in exclude:
        try:
            used_canon.add(canonical_hotkey(hk))
        except HotkeyError:
            continue
    n = len(HOTKEY_POOL)
    for i in range(n):
        candidate = HOTKEY_POOL[(offset + i) % n]
        if candidate not in used_canon:
            return candidate
    return ""


# ----------------------------------------------------------- conflict memory
@dataclass
class ConflictMemory:
    """Remembers hotkeys that could not be registered (taken by a game/app)."""

    entries: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def from_settings(cls, raw: Any) -> "ConflictMemory":
        return cls(entries=dict(raw) if isinstance(raw, dict) else {})

    def record(self, hotkey: str, reason: str = "in use by another app or game", now: float | None = None) -> None:
        # The reason is stored as an English key and translated when displayed.
        try:
            key = canonical_hotkey(hotkey)
        except HotkeyError:
            key = str(hotkey)
        ts = time.time() if now is None else float(now)
        entry = self.entries.get(key, {})
        self.entries[key] = {
            "reason": reason,
            "last_seen": ts,
            "first_seen": entry.get("first_seen", ts),
            "count": int(entry.get("count", 0)) + 1,
        }

    def clear(self, hotkey: str) -> None:
        try:
            key = canonical_hotkey(hotkey)
        except HotkeyError:
            key = str(hotkey)
        self.entries.pop(key, None)

    def is_taken(self, hotkey: str) -> bool:
        try:
            key = canonical_hotkey(hotkey)
        except HotkeyError:
            return False
        return key in self.entries

    def reason(self, hotkey: str) -> str:
        try:
            key = canonical_hotkey(hotkey)
        except HotkeyError:
            return ""
        return str(self.entries.get(key, {}).get("reason", ""))

    def taken(self) -> list[str]:
        return sorted(self.entries, key=lambda k: self.entries[k].get("last_seen", 0), reverse=True)


def suggest_alternatives(hotkey: str, used: Iterable[str] = (), count: int = 3) -> list[str]:
    """Suggest nearby free hotkeys (same modifier set, other key)."""
    try:
        hk = parse_hotkey(hotkey)
    except HotkeyError:
        return [h for h in HOTKEY_POOL[:count]]
    used_canon = set()
    for item in used:
        try:
            used_canon.add(canonical_hotkey(item))
        except HotkeyError:
            pass
    mods = [m for m in MODIFIER_ORDER if m in hk.modifiers]
    prefix = "+".join(mods)
    candidates: list[str] = []
    # Try numbers, then letters, then function keys with the same modifiers.
    keys: list[str] = list("1234567890") + [chr(c) for c in range(ord("A"), ord("Z") + 1)]
    keys += [f"F{n}" for n in range(1, 13)]
    for key in keys:
        if key == hk.key:
            continue
        text = f"{prefix}+{key}" if prefix else key
        try:
            canon = canonical_hotkey(text)
        except HotkeyError:
            continue
        if canon not in used_canon and canon not in candidates:
            candidates.append(canon)
        if len(candidates) >= count:
            break
    return candidates


# ------------------------------------------------------------------ backends
class HotkeyBackend:
    """Interface for global hotkey backends."""

    def start(self, bindings: dict[int, tuple[str, Callable[[], None]]], on_result: Callable[[int, bool, int], None]) -> None:
        """Register ``bindings`` (id -> (canonical hotkey, callback)).

        ``on_result(binding_id, ok, error_code)`` must be called for every
        binding once registration finished.
        """
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError


class NullHotkeyBackend(HotkeyBackend):
    """Backend that registers nothing (used on non-Windows or when disabled)."""

    def __init__(self) -> None:
        self.registered: dict[int, str] = {}

    def start(self, bindings, on_result) -> None:
        for bid in bindings:
            on_result(bid, False, -1)

    def stop(self) -> None:
        self.registered.clear()


class _Win32Api:
    """Thin ctypes wrapper, replaceable in tests."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.wintypes = wintypes
        self.user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        self.user32.RegisterHotKey.restype = wintypes.BOOL
        self.user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        self.user32.UnregisterHotKey.restype = wintypes.BOOL
        self.user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        self.user32.GetMessageW.restype = wintypes.BOOL
        self.user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
        self.user32.PeekMessageW.restype = wintypes.BOOL
        self.user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self.user32.PostThreadMessageW.restype = wintypes.BOOL

    def register(self, hid: int, mods: int, vk: int) -> bool:
        return bool(self.user32.RegisterHotKey(None, hid, mods, vk))

    def unregister(self, hid: int) -> None:
        self.user32.UnregisterHotKey(None, hid)

    def last_error(self) -> int:
        return int(self.ctypes.get_last_error())

    def create_queue(self) -> None:
        msg = self.wintypes.MSG()
        self.user32.PeekMessageW(self.ctypes.byref(msg), None, 0, 0, 0)

    def get_message(self) -> tuple[int, int, int]:
        msg = self.wintypes.MSG()
        ret = self.user32.GetMessageW(self.ctypes.byref(msg), None, 0, 0)
        if ret == 0 or ret == -1:
            return (0, 0, 0)
        return (int(msg.message), int(msg.wParam), int(msg.hwnd or 0))

    def post_quit(self, thread_id: int) -> None:
        self.user32.PostThreadMessageW(thread_id, WM_QUIT, 0, 0)

    def current_thread_id(self) -> int:
        return int(self.kernel32.GetCurrentThreadId())


class Win32HotkeyBackend(HotkeyBackend):
    """Global hotkeys through ``RegisterHotKey`` in a dedicated message thread."""

    def __init__(self, api: Any | None = None) -> None:
        self._api = api
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._thread_id: int | None = None
        self._bindings: dict[int, tuple[str, Callable[[], None]]] = {}
        self._registered: set[int] = set()
        self._on_result: Callable[[int, bool, int], None] | None = None

    def start(self, bindings, on_result) -> None:
        if self._thread is not None and self._thread.is_alive():
            self.stop()
        if self._api is None:
            self._api = _Win32Api()
        self._bindings = dict(bindings)
        self._on_result = on_result
        self._registered = set()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="HavocHotkeys", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    def _run(self) -> None:
        api = self._api
        api.create_queue()
        try:
            self._thread_id = api.current_thread_id()
        except Exception:
            self._thread_id = None
        results: list[tuple[int, bool, int]] = []
        for bid, (hotkey, _cb) in self._bindings.items():
            try:
                mods, vk = to_win32(hotkey)
            except HotkeyError:
                results.append((bid, False, -2))
                continue
            ok = api.register(bid, mods | MOD_NOREPEAT, vk)
            err = 0 if ok else api.last_error()
            if ok:
                self._registered.add(bid)
            results.append((bid, ok, err))
        self._ready.set()
        if self._on_result is not None:
            for bid, ok, err in results:
                try:
                    self._on_result(bid, ok, err)
                except Exception:
                    pass
        # Message loop until WM_QUIT.
        while True:
            msg, wparam, _hwnd = api.get_message()
            if msg == 0:
                break
            if msg == WM_HOTKEY:
                # Only dispatch ids that really registered (Windows never sends
                # WM_HOTKEY for failed ids, but the test double might).
                bid = int(wparam)
                entry = self._bindings.get(bid) if bid in self._registered else None
                if entry is not None:
                    try:
                        entry[1]()
                    except Exception:
                        pass
        for bid in list(self._registered):
            try:
                api.unregister(bid)
            except Exception:
                pass
        self._registered.clear()

    def stop(self) -> None:
        thread = self._thread
        if thread is None:
            return
        tid = self._thread_id
        if tid is not None and self._api is not None:
            try:
                self._api.post_quit(tid)
            except Exception:
                pass
        thread.join(timeout=2.0)
        self._thread = None
        self._thread_id = None


# ------------------------------------------------------------------- manager
@dataclass
class HotkeyApplyResult:
    registered: dict[int, str] = field(default_factory=dict)       # binding id -> hotkey
    failed: dict[str, str] = field(default_factory=dict)           # hotkey -> "taken" | "invalid" | "duplicate" | "error:<code>"
    backend_available: bool = True


def is_backend_available() -> bool:
    return _can_use_win32()


def _can_use_win32() -> bool:
    import os
    return os.name == "nt"


class HotkeyManager:
    """Registers global hotkeys, remembers conflicts and dispatches actions.

    Binding ids: ``0`` is reserved for panic mute, positive ids are sound
    hotkeys (allocated by the caller).
    """

    PANIC_ID = 0

    def __init__(
        self,
        backend: HotkeyBackend | None = None,
        memory: ConflictMemory | None = None,
        on_action: Callable[[int], None] | None = None,
        on_conflict: Callable[[str, str], None] | None = None,
        now: Callable[[], float] = time.time,
    ) -> None:
        self.backend = backend
        self.memory = memory or ConflictMemory()
        self.on_action = on_action
        self.on_conflict = on_conflict
        self._now = now
        self._lock = threading.RLock()
        self._bindings: dict[int, tuple[str, Callable[[], None]]] = {}
        self._id_to_hotkey: dict[int, str] = {}
        self._hotkey_to_id: dict[str, int] = {}
        self._available = backend is not None
        self.last_result: HotkeyApplyResult | None = None

    def _callback(self, binding_id: int) -> None:
        if self.on_action is not None:
            try:
                self.on_action(binding_id)
            except Exception:
                pass

    def apply(
        self,
        panic_hotkey: str | None,
        sound_hotkeys: dict[int, str],
    ) -> HotkeyApplyResult:
        """(Re)register all hotkeys.  Invalid/duplicate entries are reported."""
        with self._lock:
            if self.backend is not None:
                try:
                    self.backend.stop()
                except Exception:
                    pass
            result = HotkeyApplyResult(backend_available=self._available)
            requested: list[tuple[int, str]] = []
            if panic_hotkey:
                requested.append((self.PANIC_ID, panic_hotkey))
            requested.extend(sound_hotkeys.items())

            canon_by_id: dict[int, str] = {}
            seen: dict[str, int] = {}
            for bid, raw in requested:
                if not raw:
                    continue
                try:
                    canon = canonical_hotkey(raw)
                except HotkeyError:
                    result.failed[raw] = "invalid"
                    continue
                if canon in seen:
                    result.failed[canon] = "duplicate"
                    continue
                seen[canon] = bid
                canon_by_id[bid] = canon

            self._bindings = {
                bid: (hk, (lambda b=bid: self._callback(b))) for bid, hk in canon_by_id.items()
            }
            self._id_to_hotkey = dict(canon_by_id)
            self._hotkey_to_id = {hk: bid for bid, hk in canon_by_id.items()}

            if self.backend is None or not self._bindings:
                for bid, hk in canon_by_id.items():
                    result.registered[bid] = hk
                # No backend: still remember nothing was actually registered.
                if self.backend is None:
                    result.registered.clear()
                    for hk in canon_by_id.values():
                        result.failed[hk] = "unavailable"
                self.last_result = result
                return result

            outcome: dict[int, tuple[bool, int]] = {}
            done = threading.Event()

            def on_result(bid: int, ok: bool, err: int) -> None:
                outcome[bid] = (ok, err)
                if len(outcome) >= len(canon_by_id):
                    done.set()

            try:
                self.backend.start(self._bindings, on_result)
            except Exception as exc:  # backend crashed
                for hk in canon_by_id.values():
                    result.failed[hk] = f"error:{exc}"
                self.last_result = result
                return result
            done.wait(timeout=3.0)
            for bid, hk in canon_by_id.items():
                ok, err = outcome.get(bid, (False, -3))
                if ok:
                    result.registered[bid] = hk
                    self.memory.clear(hk)
                else:
                    code = "taken" if err == ERROR_HOTKEY_ALREADY_REGISTERED else f"error:{err}"
                    result.failed[hk] = code
                    if code == "taken":
                        self.memory.record(hk, "in use by another app or game", now=self._now())
                    if self.on_conflict is not None:
                        try:
                            self.on_conflict(hk, code)
                        except Exception:
                            pass
            self.last_result = result
            return result

    def stop(self) -> None:
        with self._lock:
            if self.backend is not None:
                try:
                    self.backend.stop()
                except Exception:
                    pass
