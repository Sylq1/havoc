"""Pack storage, models, import/export and adding/removing sounds."""

from __future__ import annotations

import json
import zipfile

import numpy as np
import pytest
import soundfile as sf
from conftest import make_normalized, make_samples, make_sound

from havoc.hotkeys import HOTKEY_POOL
from havoc.models import Sound, SoundPack, clean_trigger, slugify
from havoc.normalization import TARGET_SR
from havoc.packs import PackError, PackImportError, PackNotFoundError, PackStore


def write_tone(path, *, sr=44100, dur=0.4, amp=0.3, freq=440.0, channels=1):
    samples = make_samples(amp, freq, dur, sr=sr, channels=channels)
    sf.write(str(path), samples, sr)
    return path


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


class TestPackStoreBasics:
    def test_create_pack_layout(self, store, tmp_path):
        pack = store.create_pack("Gaming & Rage", "Loud stuff", "#ff3d81")
        assert pack.id == "gaming-rage"
        assert (tmp_path / "packs" / "gaming-rage" / "pack.json").is_file()
        assert (tmp_path / "packs" / "gaming-rage" / "sounds").is_dir()
        loaded = store.load("gaming-rage")
        assert loaded.name == "Gaming & Rage" and loaded.description == "Loud stuff"
        assert loaded.color == "#ff3d81"

    def test_create_duplicate_name_gets_suffix(self, store):
        a = store.create_pack("Memes")
        b = store.create_pack("Memes")
        assert (a.id, b.id) == ("memes", "memes-2")

    def test_create_requires_name(self, store):
        with pytest.raises(PackError):
            store.create_pack("   ")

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
        store.create_pack("Real Name", pack_id="folder-id")
        data = json.loads((tmp_path / "packs" / "folder-id" / "pack.json").read_text(encoding="utf-8"))
        data["id"] = "something-else"
        (tmp_path / "packs" / "folder-id" / "pack.json").write_text(json.dumps(data), encoding="utf-8")
        assert store.load("folder-id").id == "folder-id"

    def test_list_packs_sorted_by_name(self, store):
        store.create_pack("Zebra")
        store.create_pack("Alpha")
        store.create_pack("Middle")
        assert [p.name for p in store.list_packs()] == ["Alpha", "Middle", "Zebra"]

    def test_update_pack(self, store):
        pack = store.create_pack("Old", "desc", "#22d3ee")
        store.update_pack(pack, name="New", description="new desc", color="#AABBCC")
        loaded = store.load(pack.id)
        assert (loaded.name, loaded.description, loaded.color) == ("New", "new desc", "#AABBCC")
        with pytest.raises(PackError):
            store.update_pack(pack, name="  ")
        with pytest.raises(PackError):
            store.update_pack(pack, color="blue")

    def test_delete_pack(self, store):
        a = store.create_pack("A")
        b = store.create_pack("B")
        store.delete_pack(a.id)
        assert store.list_pack_ids() == [b.id]
        with pytest.raises(PackError):
            store.delete_pack(b.id)  # last pack
        with pytest.raises(PackNotFoundError):
            store.delete_pack("missing")

    def test_resolve_active(self, store):
        assert store.resolve_active("x") is None
        a = store.create_pack("Beta")
        b = store.create_pack("Alpha")
        assert store.resolve_active(a.id) == a.id
        assert store.resolve_active("missing") == b.id  # first by name
        assert store.resolve_active(None) == b.id

    def test_sound_path_blocks_traversal(self, store):
        pack = store.create_pack("P")
        bad = Sound(id="x", title="X", file="../../outside.txt")
        bad.file = "../../outside.txt"
        with pytest.raises(PackError):
            store.sound_path(pack, bad)


class TestAddRemoveSounds:
    def test_add_sound_from_audio_writes_normalised_wav(self, store, tmp_path):
        pack = store.create_pack("P")
        sound = store.add_sound_from_audio(pack, make_normalized(amp=0.2, dur=0.3), title="Vine Boom Sound Effect")
        path = store.sound_path(pack, sound)
        assert path.is_file()
        info = sf.info(str(path))
        assert (info.samplerate, info.channels, info.subtype) == (48000, 2, "PCM_16")
        assert sound.triggers[0] == "vine boom"
        assert sound.hotkey in HOTKEY_POOL
        assert sound.duration_s == pytest.approx(0.3, abs=0.01)
        assert sound.rms_db == pytest.approx(-17.0, abs=1.0)
        assert store.load(pack.id).sounds[0].id == sound.id

    def test_add_sound_auto_hotkeys_are_unique(self, store):
        pack = store.create_pack("P")
        keys = [store.add_sound_from_audio(pack, make_normalized(), title=f"Sound {i}").hotkey for i in range(12)]
        assert len(set(keys)) == 12
        assert all(keys)

    def test_add_sound_respects_exclude_hotkeys(self, store):
        pack = store.create_pack("P")
        excluded = HOTKEY_POOL[:5]
        sound = store.add_sound_from_audio(pack, make_normalized(), title="X", exclude_hotkeys=excluded)
        assert sound.hotkey not in excluded

    def test_add_sound_duplicate_title_gets_unique_id(self, store):
        pack = store.create_pack("P")
        a = store.add_sound_from_audio(pack, make_normalized(), title="Bruh")
        b = store.add_sound_from_audio(pack, make_normalized(), title="Bruh")
        assert (a.id, b.id) == ("bruh", "bruh-2")
        assert a.file != b.file

    def test_add_sound_explicit_hotkey_and_triggers(self, store):
        pack = store.create_pack("P")
        sound = store.add_sound_from_audio(
            pack, make_normalized(), title="X", triggers=["hello there"], hotkey="Ctrl+Alt+9",
            volume_trim_db=3.0, cooldown_s=2.5, overlap="cut", scream=True, tags=["Tag"],
        )
        assert sound.hotkey == "Ctrl+Alt+9"
        assert sound.triggers == ["hello there"]
        assert (sound.volume_trim_db, sound.cooldown_s, sound.overlap, sound.scream) == (3.0, 2.5, "cut", True)
        assert sound.tags == ["tag"]

    def test_add_sound_without_usable_triggers_gets_empty_triggers(self, store):
        # A title without letters yields no usable trigger; the sound still gets a hotkey.
        pack = store.create_pack("P")
        sound = store.add_sound_from_audio(pack, make_normalized(), title="!!!")
        assert sound.triggers == []
        assert sound.hotkey

    def test_remove_sound_deletes_file(self, store):
        pack = store.create_pack("P")
        sound = store.add_sound_from_audio(pack, make_normalized(), title="Gone")
        path = store.sound_path(pack, sound)
        assert store.remove_sound(pack, sound.id) is True
        assert not path.exists()
        assert pack.sounds == []
        assert store.remove_sound(pack, "missing") is False

    def test_remove_sound_without_deleting_file(self, store):
        pack = store.create_pack("P")
        sound = store.add_sound_from_audio(pack, make_normalized(), title="Keep")
        path = store.sound_path(pack, sound)
        assert store.remove_sound(pack, sound.id, delete_file=False)
        assert path.exists()

    @pytest.mark.parametrize("ext", [".wav", ".ogg", ".flac", ".mp3"])
    def test_add_sound_from_file_formats(self, store, tmp_path, ext):
        pack = store.create_pack("P")
        src = write_tone(tmp_path / f"Vine Boom{ext}", sr=44100, dur=0.5, channels=1)
        sound = store.add_sound_from_file(pack, src)
        assert sound.title == "Vine Boom"
        assert sound.triggers[0] == "vine boom"
        assert sound.hotkey
        dest = store.sound_path(pack, sound)
        info = sf.info(str(dest))
        assert (info.samplerate, info.channels, info.subtype) == (48000, 2, "PCM_16")
        assert src.exists()  # original untouched
        data, sr = sf.read(str(dest), dtype="float32")
        assert sr == TARGET_SR and data.shape[1] == 2
        # Normalised to -18 dBFS active RMS: a sine peaks around -15 dBFS (0.18).
        rms_db = 20 * np.log10(float(np.sqrt(np.mean(data[:, 0].astype(np.float64) ** 2))))
        assert -19.0 < rms_db < -16.5
        assert 0.12 < float(np.max(np.abs(data))) <= 0.9
        assert sound.duration_s == pytest.approx(0.5, abs=0.06)

    def test_add_sound_from_file_long_file_truncated(self, store, tmp_path):
        pack = store.create_pack("P")
        src = write_tone(tmp_path / "long.wav", sr=48000, dur=14.0)
        sound = store.add_sound_from_file(pack, src)
        assert sound.duration_s == pytest.approx(12.0, abs=0.05)

    def test_add_sound_from_file_rejects_unsupported_extension(self, store, tmp_path):
        pack = store.create_pack("P")
        bad = tmp_path / "note.txt"
        bad.write_text("hello")
        with pytest.raises(PackError, match="Unsupported file type"):
            store.add_sound_from_file(pack, bad)

    def test_add_sound_from_file_rejects_corrupt_audio(self, store, tmp_path):
        pack = store.create_pack("P")
        bad = tmp_path / "broken.wav"
        bad.write_bytes(b"this is not audio at all")
        with pytest.raises(PackError):
            store.add_sound_from_file(pack, bad)
        assert pack.sounds == []

    def test_add_sound_from_file_rejects_too_short(self, store, tmp_path):
        pack = store.create_pack("P")
        src = write_tone(tmp_path / "blip.wav", sr=48000, dur=0.01)
        with pytest.raises(PackError, match="too short"):
            store.add_sound_from_file(pack, src)

    def test_add_sound_from_file_custom_metadata(self, store, tmp_path):
        pack = store.create_pack("P")
        src = write_tone(tmp_path / "clip.wav")
        sound = store.add_sound_from_file(pack, src, title="Custom Title", triggers=["custom"], hotkey="Ctrl+Shift+Q", overlap="stack")
        assert (sound.title, sound.triggers, sound.hotkey, sound.overlap) == ("Custom Title", ["custom"], "Ctrl+Shift+Q", "stack")


class TestExportImport:
    def _pack_with_sounds(self, store):
        pack = store.create_pack("Export Me", "desc", "#ff3d81", pack_id="export-me")
        store.add_sound_from_audio(pack, make_normalized(freq=330.0), title="Vine Boom", hotkey="Ctrl+Alt+1")
        store.add_sound_from_audio(pack, make_normalized(freq=550.0), title="Bruh", hotkey="Ctrl+Alt+2", triggers=["bruh"], overlap="cut")
        return store.load(pack.id)

    def test_export_creates_zip_with_manifest_and_audio(self, store, tmp_path):
        pack = self._pack_with_sounds(store)
        out = store.export_pack(pack.id, tmp_path / "exported")
        assert out.suffix == ".zip" and out.is_file()
        with zipfile.ZipFile(out) as zf:
            names = set(zf.namelist())
            assert "pack.json" in names
            assert "sounds/vine-boom.wav" in names and "sounds/bruh.wav" in names
            manifest = json.loads(zf.read("pack.json"))
            assert manifest["name"] == "Export Me"
            assert len(manifest["sounds"]) == 2

    def test_import_roundtrip_into_fresh_store(self, store, tmp_path):
        pack = self._pack_with_sounds(store)
        zip_path = store.export_pack(pack.id, tmp_path / "p.zip")
        other = PackStore(tmp_path / "other_packs")
        imported = other.import_pack(zip_path)
        assert imported.id == "export-me"
        assert imported.name == "Export Me"
        assert [s.title for s in imported.sounds] == ["Vine Boom", "Bruh"]
        assert imported.sounds[1].overlap == "cut"
        assert imported.sounds[0].hotkey == "Ctrl+Alt+1"
        for sound in imported.sounds:
            path = other.sound_path(imported, sound)
            assert path.is_file()
            info = sf.info(str(path))
            assert info.samplerate == 48000 and info.channels == 2
        # Audio content survived the roundtrip.
        orig = sf.read(str(store.sound_path(pack, pack.sounds[0])), dtype="float32")[0]
        copy = sf.read(str(other.sound_path(imported, imported.sounds[0])), dtype="float32")[0]
        np.testing.assert_allclose(orig, copy, atol=1e-4)

    def test_import_into_same_store_renames_id(self, store, tmp_path):
        pack = self._pack_with_sounds(store)
        zip_path = store.export_pack(pack.id, tmp_path / "p.zip")
        imported = store.import_pack(zip_path)
        assert imported.id == "export-me-2"
        assert store.exists("export-me") and store.exists("export-me-2")
        assert len(store.load("export-me").sounds) == 2
        assert len(store.load("export-me-2").sounds) == 2

    def test_import_zip_with_nested_folder(self, store, tmp_path):
        pack = self._pack_with_sounds(store)
        src_zip = store.export_pack(pack.id, tmp_path / "p.zip")
        nested = tmp_path / "nested.zip"
        with zipfile.ZipFile(src_zip) as zin, zipfile.ZipFile(nested, "w") as zout:
            for name in zin.namelist():
                zout.writestr("my-pack/" + name, zin.read(name))
        other = PackStore(tmp_path / "other")
        imported = other.import_pack(nested)
        assert len(imported.sounds) == 2
        assert other.sound_path(imported, imported.sounds[0]).is_file()

    def test_import_rejects_missing_file(self, store, tmp_path):
        with pytest.raises(PackImportError):
            store.import_pack(tmp_path / "nope.zip")

    def test_import_rejects_unsupported_extension(self, store, tmp_path):
        bad = tmp_path / "pack.rar"
        bad.write_bytes(b"x")
        with pytest.raises(PackImportError):
            store.import_pack(bad)

    def test_import_rejects_non_zip(self, store, tmp_path):
        bad = tmp_path / "fake.zip"
        bad.write_text("not a zip")
        with pytest.raises(PackImportError):
            store.import_pack(bad)

    def test_import_rejects_zip_without_manifest(self, store, tmp_path):
        bad = tmp_path / "nomanifest.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("sounds/x.wav", b"123")
        with pytest.raises(PackImportError, match="pack.json"):
            store.import_pack(bad)

    def test_import_rejects_invalid_manifest_json(self, store, tmp_path):
        bad = tmp_path / "badjson.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("pack.json", "{oops")
        with pytest.raises(PackImportError):
            store.import_pack(bad)

    def test_import_blocks_path_traversal(self, store, tmp_path):
        bad = tmp_path / "evil.zip"
        manifest = {
            "id": "evil", "name": "Evil",
            "sounds": [
                {"id": "a", "title": "A", "file": "../escape.wav"},
                {"id": "b", "title": "B", "file": "/abs.wav"},
                {"id": "c", "title": "C", "file": "sounds/../../escape2.wav"},
                {"id": "d", "title": "D", "file": "sounds/ok.wav"},
            ],
        }
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("pack.json", json.dumps(manifest))
            zf.writestr("../escape.wav", b"evil")
            zf.writestr("sounds/../../escape2.wav", b"evil")
            zf.writestr("sounds/ok.wav", b"RIFFfake")
        imported = store.import_pack(bad)
        assert [s.id for s in imported.sounds] == ["d"]
        assert not (tmp_path / "packs" / "escape.wav").exists()
        assert not (tmp_path / "escape.wav").exists()
        assert not (tmp_path / "escape2.wav").exists()

    def test_import_without_any_audio_fails_cleanly(self, store, tmp_path):
        bad = tmp_path / "empty.zip"
        manifest = {"id": "empty", "name": "Empty", "sounds": [{"id": "a", "title": "A", "file": "sounds/a.wav"}]}
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("pack.json", json.dumps(manifest))
        with pytest.raises(PackImportError, match="no sounds"):
            store.import_pack(bad)
        assert not store.exists("empty")

    def test_import_skips_sounds_without_audio(self, store, tmp_path):
        src = tmp_path / "partial.zip"
        manifest = {
            "id": "partial", "name": "Partial",
            "sounds": [
                {"id": "a", "title": "A", "file": "sounds/a.wav"},
                {"id": "b", "title": "B", "file": "sounds/missing.wav"},
            ],
        }
        with zipfile.ZipFile(src, "w") as zf:
            zf.writestr("pack.json", json.dumps(manifest))
            zf.writestr("sounds/a.wav", b"RIFFdata")
        imported = store.import_pack(src)
        assert [s.id for s in imported.sounds] == ["a"]
        assert "skipped" in imported.description

    def test_import_bare_pack_json_folder(self, store, tmp_path):
        folder = tmp_path / "loose"
        (folder / "sounds").mkdir(parents=True)
        (folder / "sounds" / "a.wav").write_bytes(b"RIFFdata")
        manifest = {"id": "loose", "name": "Loose", "sounds": [{"id": "a", "title": "A", "file": "sounds/a.wav"}]}
        (folder / "pack.json").write_text(json.dumps(manifest), encoding="utf-8")
        imported = store.import_pack(folder / "pack.json")
        assert imported.id == "loose" and len(imported.sounds) == 1

    def test_import_bare_pack_json_without_audio_fails(self, store, tmp_path):
        manifest = {"id": "loose", "name": "Loose", "sounds": [{"id": "a", "title": "A", "file": "sounds/a.wav"}]}
        path = tmp_path / "pack.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        with pytest.raises(PackImportError, match="not next to it"):
            store.import_pack(path)

    def test_export_missing_pack_raises(self, store, tmp_path):
        with pytest.raises(PackNotFoundError):
            store.export_pack("missing", tmp_path / "x.zip")
