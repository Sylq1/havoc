"""Pack models and read-only pack storage (built-in packs, settings persistence)."""

from __future__ import annotations

import json

import pytest
from conftest import make_sound

from havoc.models import Sound, SoundPack, clean_trigger, slugify
from havoc.packs import PackError, PackNotFoundError, PackStore


class TestModels:
    def test_slugify(self):
        assert slugify("Vine Boom! (HD)") == "vine-boom-hd"
        assert slugify("  Café  Déjà Vu  ") == "cafe-deja-vu"
        assert slugify("") == "sound"
        assert slugify("!!!", "pack") == "pack"
        assert len(slugify("x" * 200)) <= 64

    def test_clean_trigger(self):
        assert clean_trigger("  Vine,  BOOM! ") == "vine boom"
        assert clean_trigger("Don't stop") == "dont stop"
        assert clean_trigger("!!!") == ""

    def test_sound_normalises_fields(self):
        s = Sound(
            id="My Sound!",
            title="  My Sound  ",
            file="sounds\\x.wav",
            hotkey="ctrl+alt+1",
            triggers=[" Vine  Boom ", "vine boom", "", "!!!"],
            volume_trim_db=99.0,
            cooldown_s=-5.0,
            overlap="weird",
            tags=[" Meme ", "", "TikTok"],
        )
        assert s.id == "my-sound"
        assert s.title == "My Sound"
        assert s.file == "sounds/x.wav"
        assert s.hotkey == "Ctrl+Alt+1"
        assert s.triggers == ["vine boom"]
        assert s.volume_trim_db == 12.0
        assert s.cooldown_s == 0.0
        assert s.overlap == "ignore"
        assert s.tags == ["meme", "tiktok"]

    def test_sound_drops_invalid_hotkey_and_traversal(self):
        s = Sound(id="x", title="X", hotkey="Ctrl+Alt+Nope", file="../secret.wav")
        assert s.hotkey == ""
        assert s.file == ""

    def test_sound_trim_lower_clamp(self):
        assert Sound(id="x", title="X", volume_trim_db=-100.0).volume_trim_db == -24.0

    def test_sound_roundtrip(self):
        s = make_sound("vine", "Vine Boom", triggers=["vine boom"], volume_trim_db=2.0, cooldown_s=2.0, overlap="cut", scream=True)
        again = Sound.from_dict(s.to_dict())
        assert again.to_dict() == s.to_dict()

    def test_sound_from_dict_requires_id_and_title(self):
        with pytest.raises(ValueError):
            Sound.from_dict({"id": "x"})
        with pytest.raises(ValueError):
            Sound.from_dict({"title": "X"})

    def test_sound_from_dict_ignores_unknown_keys(self):
        s = Sound.from_dict({"id": "x", "title": "X", "future_field": 1})
        assert s.id == "x"

    def test_pack_unique_ids(self):
        pack = SoundPack(id="p", name="P", sounds=[Sound(id="same", title="A"), Sound(id="same", title="B"), Sound(id="same", title="C")])
        assert [s.id for s in pack.sounds] == ["same", "same-2", "same-3"]

    def test_pack_invalid_color_defaulted(self):
        assert SoundPack(id="p", name="P", color="red").color == "#22d3ee"

    def test_pack_from_dict_skips_bad_sounds(self):
        pack = SoundPack.from_dict({"id": "p", "name": "P", "sounds": [{"id": "ok", "title": "OK"}, {"id": "bad"}, "junk"]})
        assert [s.id for s in pack.sounds] == ["ok"]
        assert "2 invalid" in pack.description

    def test_pack_from_dict_requires_identity(self):
        with pytest.raises(ValueError):
            SoundPack.from_dict({})
        with pytest.raises(ValueError):
            SoundPack.from_dict([])  # type: ignore[arg-type]

    def test_pack_from_dict_uses_name_as_id(self):
        pack = SoundPack.from_dict({"name": "My Cool Pack"})
        assert pack.id == "my-cool-pack"


def _save_pack(store: PackStore, pack_id: str = "p", name: str = "P", **kwargs) -> SoundPack:
    pack = SoundPack(id=pack_id, name=name, **kwargs)
    store.save(pack)
    return pack


class TestPackStore:
    def test_save_and_load_roundtrip(self, store, tmp_path):
        pack = SoundPack(
            id="gaming-rage",
            name="Gaming & Rage",
            description="Loud stuff",
            color="#ff3d81",
            sounds=[Sound(id="boom", title="Boom", file="sounds/boom.wav", hotkey="Ctrl+Alt+1")],
        )
        store.save(pack)
        assert (tmp_path / "packs" / "gaming-rage" / "pack.json").is_file()
        loaded = store.load("gaming-rage")
        assert loaded.id == "gaming-rage"
        assert (loaded.name, loaded.description, loaded.color) == ("Gaming & Rage", "Loud stuff", "#ff3d81")
        assert [s.id for s in loaded.sounds] == ["boom"]
        assert loaded.sounds[0].hotkey == "Ctrl+Alt+1"

    def test_load_missing_raises(self, store):
        with pytest.raises(PackNotFoundError):
            store.load("nope")

    def test_load_corrupt_json_raises_pack_error(self, store, tmp_path):
        (tmp_path / "packs" / "broken").mkdir(parents=True)
        (tmp_path / "packs" / "broken" / "pack.json").write_text("{not json", encoding="utf-8")
        with pytest.raises(PackError):
            store.load("broken")
        assert store.list_packs() == []

    def test_folder_name_is_authoritative(self, store, tmp_path):
        _save_pack(store, "folder-id", "Real Name")
        data = json.loads((tmp_path / "packs" / "folder-id" / "pack.json").read_text(encoding="utf-8"))
        data["id"] = "something-else"
        (tmp_path / "packs" / "folder-id" / "pack.json").write_text(json.dumps(data), encoding="utf-8")
        assert store.load("folder-id").id == "folder-id"

    def test_list_packs_sorted_by_name(self, store):
        _save_pack(store, "zebra", "Zebra")
        _save_pack(store, "alpha", "Alpha")
        _save_pack(store, "middle", "Middle")
        assert [p.name for p in store.list_packs()] == ["Alpha", "Middle", "Zebra"]
        assert store.list_pack_ids() == ["alpha", "middle", "zebra"]

    def test_exists(self, store):
        assert store.exists("missing") is False
        _save_pack(store, "here", "Here")
        assert store.exists("here") is True

    def test_resolve_active(self, store):
        assert store.resolve_active("x") is None
        b = _save_pack(store, "beta", "Beta")
        _save_pack(store, "alpha", "Alpha")
        assert store.resolve_active(b.id) == "beta"
        assert store.resolve_active("missing") == "alpha"  # first by name
        assert store.resolve_active(None) == "alpha"

    def test_sound_path_blocks_traversal(self, store):
        pack = _save_pack(store, "p", "P")
        bad = Sound(id="x", title="X", file="../../outside.txt")
        bad.file = "../../outside.txt"
        with pytest.raises(PackError):
            store.sound_path(pack, bad)

    def test_sound_path_inside_pack(self, store):
        pack = _save_pack(store, "p", "P")
        good = Sound(id="x", title="X", file="sounds/x.wav")
        assert store.sound_path(pack, good) == (store.packs_dir / "p" / "sounds" / "x.wav").resolve()
