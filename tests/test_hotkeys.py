"""Hotkey parsing, Win32 mapping, pools, conflict memory and managers."""

from __future__ import annotations

import queue as _queue
import threading
import time

import pytest
from conftest import FakeHotkeyBackend

from havoc.hotkeys import (
    ERROR_HOTKEY_ALREADY_REGISTERED,
    HOTKEY_POOL,
    MOD_NOREPEAT,
    WM_HOTKEY,
    ConflictMemory,
    HotkeyError,
    HotkeyManager,
    NullHotkeyBackend,
    Win32HotkeyBackend,
    allocate_hotkey,
    canonical_hotkey,
    is_valid_hotkey,
    parse_hotkey,
    suggest_alternatives,
    to_win32,
)


class TestParseHotkey:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("Ctrl+Alt+M", "Ctrl+Alt+M"),
            ("ctrl + alt + m", "Ctrl+Alt+M"),
            ("ALT+CTRL+M", "Ctrl+Alt+M"),
            ("Control+Shift+F1", "Ctrl+Shift+F1"),
            ("shift+ctrl+alt+1", "Ctrl+Alt+Shift+1"),
            ("Win+Space", "Win+Space"),
            ("super+space", "Win+Space"),
            ("Ctrl+Alt+NumpadAdd", "Ctrl+Alt+NumpadAdd"),
            ("Ctrl+Alt+PageUp", "Ctrl+Alt+PageUp"),
            ("Ctrl+Alt+PgDn", "Ctrl+Alt+PageDown"),
            ("Ctrl+Alt+Del", "Ctrl+Alt+Delete"),
            ("Ctrl+Alt+Esc", "Ctrl+Alt+Esc"),
            ("Ctrl+Alt+Escape", "Ctrl+Alt+Esc"),
            ("Ctrl+Alt+Return", "Ctrl+Alt+Enter"),
            ("Ctrl+Alt+Comma", "Ctrl+Alt+Comma"),
            ("Ctrl+Alt+,", "Ctrl+Alt+Comma"),
            ("Ctrl+Alt+Ctrl+M", "Ctrl+Alt+M"),
            ("F9", "F9"),
            ("f24", "F24"),
            ("Pause", "Pause"),
            ("Ctrl+Alt+F12", "Ctrl+Alt+F12"),
        ],
    )
    def test_valid_forms(self, raw, expected):
        assert canonical_hotkey(raw) == expected
        assert is_valid_hotkey(raw)

    @pytest.mark.parametrize(
        "raw",
        [
            "", "   ", "M", "Ctrl", "Ctrl+Alt", "Ctrl+", "+M", "Ctrl++M",
            "Ctrl+Alt+Foo", "Ctrl+Alt+F25", "Ctrl+Alt+F0", "Foo+M",
            "Ctrl+Alt+Shift", "Ctrl+Alt+Spacebar+Extra", "Ctrl+Alt+é",
        ],
    )
    def test_invalid_forms(self, raw):
        with pytest.raises(HotkeyError):
            parse_hotkey(raw)
        assert not is_valid_hotkey(raw)

    def test_non_string_rejected(self):
        with pytest.raises(HotkeyError):
            parse_hotkey(None)  # type: ignore[arg-type]

    def test_bare_function_keys_can_be_disallowed(self):
        with pytest.raises(HotkeyError):
            parse_hotkey("F9", allow_bare_function_keys=False)
        assert parse_hotkey("Ctrl+F9", allow_bare_function_keys=False).key == "F9"

    def test_hotkey_object_fields(self):
        hk = parse_hotkey("Ctrl+Shift+Q")
        assert hk.key == "Q"
        assert hk.modifiers == frozenset({"Ctrl", "Shift"})
        assert hk.canonical == "Ctrl+Shift+Q"
        assert str(hk) == "Ctrl+Shift+Q"


class TestWin32Mapping:
    def test_ctrl_alt_m(self):
        assert to_win32("Ctrl+Alt+M") == (0x0003, 0x4D)

    def test_all_modifiers(self):
        mods, vk = to_win32("Ctrl+Alt+Shift+Win+Space")
        assert mods == 0x0001 | 0x0002 | 0x0004 | 0x0008
        assert vk == 0x20

    def test_function_keys(self):
        assert to_win32("Ctrl+Alt+F1")[1] == 0x70
        assert to_win32("Ctrl+Alt+F12")[1] == 0x7B
        assert to_win32("Ctrl+Alt+F24")[1] == 0x87

    def test_digits_and_numpad(self):
        assert to_win32("Ctrl+Alt+1")[1] == 0x31
        assert to_win32("Ctrl+Alt+0")[1] == 0x30
        assert to_win32("Ctrl+Alt+Numpad0")[1] == 0x60
        assert to_win32("Ctrl+Alt+Numpad9")[1] == 0x69

    def test_punctuation(self):
        assert to_win32("Ctrl+Alt+Plus")[1] == 0xBB
        assert to_win32("Ctrl+Alt+Minus")[1] == 0xBD
        assert to_win32("Ctrl+Alt+Comma")[1] == 0xBC
        assert to_win32("Ctrl+Alt+Period")[1] == 0xBE

    def test_accepts_parsed_hotkey(self):
        assert to_win32(parse_hotkey("Ctrl+Shift+F5")) == (0x0006, 0x74)


class TestHotkeyPool:
    def test_pool_is_valid_and_unique(self):
        assert len(HOTKEY_POOL) >= 100
        assert len(HOTKEY_POOL) == len(set(HOTKEY_POOL))
        for hk in HOTKEY_POOL:
            assert canonical_hotkey(hk) == hk

    def test_pool_avoids_ctrl_alt_letters_for_altgr(self):
        for hk in HOTKEY_POOL:
            hk_obj = parse_hotkey(hk)
            if hk_obj.modifiers == frozenset({"Ctrl", "Alt"}):
                assert not hk_obj.key.isalpha(), hk

    def test_pool_has_digits_and_fkeys(self):
        assert "Ctrl+Alt+1" in HOTKEY_POOL
        assert "Ctrl+Alt+F1" in HOTKEY_POOL
        assert "Ctrl+Shift+A" in HOTKEY_POOL

    def test_allocate_returns_first_free(self):
        assert allocate_hotkey([]) == HOTKEY_POOL[0]
        assert allocate_hotkey([HOTKEY_POOL[0]]) == HOTKEY_POOL[1]
        assert allocate_hotkey([HOTKEY_POOL[0], HOTKEY_POOL[1]], offset=0) == HOTKEY_POOL[2]

    def test_allocate_offset_rotates(self):
        assert allocate_hotkey([], offset=5) == HOTKEY_POOL[5]
        assert allocate_hotkey([], offset=len(HOTKEY_POOL) + 3) == HOTKEY_POOL[3]

    def test_allocate_excludes_panic_and_taken(self):
        hk = allocate_hotkey([], exclude=["Ctrl+Alt+1", "ctrl+alt+2"])
        assert hk == "Ctrl+Alt+3"

    def test_allocate_ignores_invalid_used_entries(self):
        assert allocate_hotkey(["not a hotkey", "", "Ctrl+Alt+1"]) == HOTKEY_POOL[1]

    def test_allocate_returns_empty_when_exhausted(self):
        assert allocate_hotkey(HOTKEY_POOL) == ""

    def test_sequential_allocation_is_unique(self):
        used: list[str] = []
        for _ in range(40):
            hk = allocate_hotkey(used)
            assert hk and hk not in used
            used.append(hk)

    def test_pack_offsets_give_different_keys(self):
        a = allocate_hotkey([], offset=0)
        b = allocate_hotkey([], offset=30)
        c = allocate_hotkey([], offset=60)
        d = allocate_hotkey([], offset=90)
        assert len({a, b, c, d}) == 4


class TestConflictMemory:
    def test_record_and_query(self):
        mem = ConflictMemory()
        mem.record("ctrl+alt+1", "in use by another app or game", now=100.0)
        assert mem.is_taken("Ctrl+Alt+1")
        assert mem.is_taken("ctrl + alt + 1")
        assert not mem.is_taken("Ctrl+Alt+2")
        assert "another app" in mem.reason("Ctrl+Alt+1")
        assert mem.taken() == ["Ctrl+Alt+1"]

    def test_record_increments_count_and_keeps_first_seen(self):
        mem = ConflictMemory()
        mem.record("Ctrl+Alt+1", now=100.0)
        mem.record("Ctrl+Alt+1", now=200.0)
        entry = mem.entries["Ctrl+Alt+1"]
        assert entry["count"] == 2
        assert entry["first_seen"] == 100.0
        assert entry["last_seen"] == 200.0

    def test_clear(self):
        mem = ConflictMemory()
        mem.record("Ctrl+Alt+1")
        mem.clear("ctrl+alt+1")
        assert not mem.is_taken("Ctrl+Alt+1")
        assert mem.taken() == []

    def test_taken_sorted_by_last_seen(self):
        mem = ConflictMemory()
        mem.record("Ctrl+Alt+1", now=100.0)
        mem.record("Ctrl+Alt+2", now=300.0)
        mem.record("Ctrl+Alt+3", now=200.0)
        assert mem.taken() == ["Ctrl+Alt+2", "Ctrl+Alt+3", "Ctrl+Alt+1"]

    def test_from_settings_handles_garbage(self):
        assert ConflictMemory.from_settings(None).entries == {}
        assert ConflictMemory.from_settings("x").entries == {}
        mem = ConflictMemory.from_settings({"Ctrl+Alt+1": {"reason": "taken", "last_seen": 1}})
        assert mem.is_taken("Ctrl+Alt+1")

    def test_invalid_hotkey_does_not_crash(self):
        mem = ConflictMemory()
        mem.record("garbage!!")
        assert mem.entries
        assert not mem.is_taken("Ctrl+Alt+1")


class TestSuggestAlternatives:
    def test_same_modifiers_and_free(self):
        alts = suggest_alternatives("Ctrl+Alt+1", used=["Ctrl+Alt+2", "Ctrl+Alt+3"], count=3)
        assert alts == ["Ctrl+Alt+4", "Ctrl+Alt+5", "Ctrl+Alt+6"]
        assert all(a.startswith("Ctrl+Alt+") for a in alts)

    def test_skips_the_original(self):
        alts = suggest_alternatives("Ctrl+Shift+F1", count=2)
        assert "Ctrl+Shift+F1" not in alts
        assert all(a.startswith("Ctrl+Shift+") for a in alts)

    def test_invalid_input_returns_pool_head(self):
        assert suggest_alternatives("nonsense", count=2) == HOTKEY_POOL[:2]


class TestHotkeyManager:
    def test_registers_panic_and_sounds(self, fake_hotkeys):
        actions = []
        mgr = HotkeyManager(backend=fake_hotkeys, on_action=actions.append)
        result = mgr.apply("Ctrl+Alt+M", {1: "Ctrl+Alt+1", 2: "Ctrl+Alt+2"})
        assert result.backend_available
        assert result.registered == {0: "Ctrl+Alt+M", 1: "Ctrl+Alt+1", 2: "Ctrl+Alt+2"}
        assert result.failed == {}
        assert fake_hotkeys.start_calls[-1][0][0] == "Ctrl+Alt+M"
        fake_hotkeys.press(0)
        fake_hotkeys.press(2)
        assert actions == [0, 2]

    def test_taken_hotkeys_are_remembered(self, fake_hotkeys):
        fake_hotkeys.taken_reasons[1] = ERROR_HOTKEY_ALREADY_REGISTERED
        conflicts = []
        mgr = HotkeyManager(backend=fake_hotkeys, on_conflict=lambda hk, code: conflicts.append((hk, code)), now=lambda: 123.0)
        result = mgr.apply("Ctrl+Alt+M", {1: "Ctrl+Alt+1", 2: "Ctrl+Alt+2"})
        assert result.registered == {0: "Ctrl+Alt+M", 2: "Ctrl+Alt+2"}
        assert result.failed == {"Ctrl+Alt+1": "taken"}
        assert mgr.memory.is_taken("Ctrl+Alt+1")
        assert mgr.memory.entries["Ctrl+Alt+1"]["last_seen"] == 123.0
        assert conflicts == [("Ctrl+Alt+1", "taken")]

    def test_other_register_errors_are_not_marked_taken(self, fake_hotkeys):
        fake_hotkeys.taken_reasons[1] = 5
        mgr = HotkeyManager(backend=fake_hotkeys)
        result = mgr.apply("Ctrl+Alt+M", {1: "Ctrl+Alt+1"})
        assert result.failed == {"Ctrl+Alt+1": "error:5"}
        assert not mgr.memory.is_taken("Ctrl+Alt+1")

    def test_success_clears_old_conflict(self, fake_hotkeys):
        mem = ConflictMemory()
        mem.record("Ctrl+Alt+1")
        mgr = HotkeyManager(backend=fake_hotkeys, memory=mem)
        result = mgr.apply("Ctrl+Alt+M", {1: "Ctrl+Alt+1"})
        assert result.registered[1] == "Ctrl+Alt+1"
        assert not mem.is_taken("Ctrl+Alt+1")

    def test_invalid_and_duplicate_entries_reported(self, fake_hotkeys):
        mgr = HotkeyManager(backend=fake_hotkeys)
        result = mgr.apply("Ctrl+Alt+M", {1: "Ctrl+Alt+1", 2: "ctrl+alt+1", 3: "nonsense", 4: ""})
        assert result.registered == {0: "Ctrl+Alt+M", 1: "Ctrl+Alt+1"}
        assert result.failed == {"Ctrl+Alt+1": "duplicate", "nonsense": "invalid"}

    def test_no_panic_hotkey(self, fake_hotkeys):
        mgr = HotkeyManager(backend=fake_hotkeys)
        result = mgr.apply(None, {1: "Ctrl+Alt+1"})
        assert result.registered == {1: "Ctrl+Alt+1"}

    def test_no_backend_marks_unavailable(self):
        mgr = HotkeyManager(backend=None)
        result = mgr.apply("Ctrl+Alt+M", {1: "Ctrl+Alt+1"})
        assert not result.backend_available
        assert result.registered == {}
        assert result.failed == {"Ctrl+Alt+M": "unavailable", "Ctrl+Alt+1": "unavailable"}

    def test_backend_crash_is_reported(self):
        class Broken(FakeHotkeyBackend):
            def start(self, bindings, on_result):
                raise RuntimeError("boom")

        mgr = HotkeyManager(backend=Broken())
        result = mgr.apply("Ctrl+Alt+M", {})
        assert result.failed == {"Ctrl+Alt+M": "error:boom"}

    def test_reapply_stops_previous_backend(self, fake_hotkeys):
        mgr = HotkeyManager(backend=fake_hotkeys)
        mgr.apply("Ctrl+Alt+M", {1: "Ctrl+Alt+1"})
        mgr.apply("Ctrl+Alt+M", {1: "Ctrl+Alt+2"})
        assert fake_hotkeys.stopped >= 2
        assert fake_hotkeys.start_calls[-1][1][0] == "Ctrl+Alt+2"

    def test_action_exception_is_swallowed(self, fake_hotkeys):
        def bad_action(_bid):
            raise RuntimeError("noise")

        mgr = HotkeyManager(backend=fake_hotkeys, on_action=bad_action)
        mgr.apply("Ctrl+Alt+M", {})
        fake_hotkeys.press(0)  # must not raise

    def test_null_backend_reports_failure(self):
        results = []
        NullHotkeyBackend().start({0: ("Ctrl+Alt+M", lambda: None)}, lambda *a: results.append(a))
        assert results == [(0, False, -1)]


class FakeWin32Api:
    """In-memory stand-in for the ctypes user32/kernel32 calls."""

    def __init__(self, taken: set[tuple[int, int]] | None = None) -> None:
        self.taken = taken or set()
        self.registered: dict[int, tuple[int, int]] = {}
        self.unregistered: list[int] = []
        self._queue: _queue.Queue = _queue.Queue()
        self._last_error = 0
        self.thread_id = 4242

    def create_queue(self) -> None:
        pass

    def current_thread_id(self) -> int:
        return self.thread_id

    def register(self, hid: int, mods: int, vk: int) -> bool:
        key = (mods & ~MOD_NOREPEAT, vk)
        if key in self.taken or hid in self.registered:
            self._last_error = ERROR_HOTKEY_ALREADY_REGISTERED
            return False
        self.registered[hid] = (mods, vk)  # raw mask, including MOD_NOREPEAT
        self._last_error = 0
        return True

    def unregister(self, hid: int) -> None:
        self.unregistered.append(hid)
        self.registered.pop(hid, None)

    def last_error(self) -> int:
        return self._last_error

    def get_message(self) -> tuple[int, int, int]:
        item = self._queue.get()
        if item[0] == "quit":
            return (0, 0, 0)
        return (WM_HOTKEY, item[1], 0)

    def post_quit(self, thread_id: int) -> None:
        self._queue.put(("quit",))

    def push_hotkey(self, binding_id: int) -> None:
        self._queue.put(("hotkey", binding_id))


class TestWin32Backend:
    def test_registers_dispatches_and_unregisters(self):
        api = FakeWin32Api(taken={(0x0003, 0x32)})  # Ctrl+Alt+2 is taken
        backend = Win32HotkeyBackend(api=api)
        results: dict[int, tuple[bool, int]] = {}
        pressed = []
        done = threading.Event()

        def on_result(bid, ok, err):
            results[bid] = (ok, err)
            if len(results) == 3:
                done.set()

        backend.start(
            {
                0: ("Ctrl+Alt+M", lambda: pressed.append("panic")),
                1: ("Ctrl+Alt+1", lambda: pressed.append("one")),
                2: ("Ctrl+Alt+2", lambda: pressed.append("two")),
            },
            on_result,
        )
        assert done.wait(2.0)
        assert results[0] == (True, 0)
        assert results[1] == (True, 0)
        assert results[2] == (False, ERROR_HOTKEY_ALREADY_REGISTERED)
        assert api.registered[0] == (0x0003 | MOD_NOREPEAT, 0x4D)
        assert 2 not in api.registered

        api.push_hotkey(0)
        api.push_hotkey(1)
        api.push_hotkey(2)  # not registered -> ignored
        deadline = time.time() + 2.0
        while len(pressed) < 2 and time.time() < deadline:
            time.sleep(0.01)
        assert pressed == ["panic", "one"]

        backend.stop()
        assert sorted(api.unregistered) == [0, 1]
        assert not backend._thread

    def test_invalid_hotkey_reported_without_registering(self):
        api = FakeWin32Api()
        backend = Win32HotkeyBackend(api=api)
        results = []
        backend.start({5: ("not-a-hotkey", lambda: None)}, lambda *a: results.append(a))
        deadline = time.time() + 2.0
        while not results and time.time() < deadline:
            time.sleep(0.01)
        assert results == [(5, False, -2)]
        backend.stop()

    def test_manager_with_win32_backend(self):
        api = FakeWin32Api(taken={(0x0003, 0x31)})
        backend = Win32HotkeyBackend(api=api)
        actions = []
        mgr = HotkeyManager(backend=backend, on_action=actions.append)
        result = mgr.apply("Ctrl+Alt+M", {1: "Ctrl+Alt+1", 2: "Ctrl+Alt+2"})
        assert result.registered == {0: "Ctrl+Alt+M", 2: "Ctrl+Alt+2"}
        assert result.failed == {"Ctrl+Alt+1": "taken"}
        assert mgr.memory.is_taken("Ctrl+Alt+1")
        api.push_hotkey(2)
        deadline = time.time() + 2.0
        while not actions and time.time() < deadline:
            time.sleep(0.01)
        assert actions == [2]
        mgr.stop()
        assert sorted(api.unregistered) == [0, 2]
