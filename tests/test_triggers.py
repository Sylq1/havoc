"""Trigger word suggestions and keyword/phrase matching."""

from __future__ import annotations

from conftest import make_sound

from havoc.triggers import (
    TriggerIndex,
    find_keyword_matches,
    keyword_matches,
    normalize_text,
    suggest_triggers,
    tokenize,
)


class TestNormalize:
    def test_lowercase_and_punctuation(self):
        assert normalize_text("Vine BOOM!") == "vine boom"
        assert normalize_text("  Hello,   World...  ") == "hello world"

    def test_apostrophes_removed(self):
        assert normalize_text("Don't Stop!") == "dont stop"
        assert normalize_text("It’s free real estate") == "its free real estate"

    def test_accents_folded(self):
        assert normalize_text("Café Pokémon") == "cafe pokemon"

    def test_tokenize_empty(self):
        assert tokenize("") == []
        assert tokenize("!!!") == []
        assert tokenize("vine boom") == ["vine", "boom"]


class TestKeywordMatching:
    def test_single_word_whole_token(self):
        assert keyword_matches("bruh", "bruh")
        assert keyword_matches("oh bruh moment", "bruh")
        assert not keyword_matches("boomer", "boom")
        assert not keyword_matches("brussels", "bruh")

    def test_phrase_contiguous_tokens(self):
        assert keyword_matches("oh vine boom", "vine boom")
        assert keyword_matches("VINE BOOM!", "vine boom")
        assert not keyword_matches("vine big boom", "vine boom")
        assert not keyword_matches("boom vine", "vine boom")

    def test_case_and_punctuation_insensitive(self):
        assert keyword_matches("Metal-Gear, ALERT!", "metal gear alert")
        assert keyword_matches("Taco Bell, Bong", "taco bell bong")

    def test_empty_keyword_never_matches(self):
        assert not keyword_matches("anything", "")
        assert not keyword_matches("", "bruh")

    def test_partial_transcript_prefix(self):
        # Vosk partials grow word by word: the keyword fires once its words are there.
        assert not keyword_matches("vine", "vine boom")
        assert keyword_matches("vine boom", "vine boom")
        assert keyword_matches("vine boom sound", "vine boom")

    def test_find_keyword_matches_dedupes_and_keeps_order(self):
        found = find_keyword_matches("bruh vine boom bruh", ["vine boom", "bruh", "vine boom", "nope"])
        assert found == ["vine boom", "bruh"]


class TestSuggestTriggers:
    def test_vine_boom_title(self):
        assert suggest_triggers("Vine Boom Sound Effect") == ["vine boom", "vine", "boom"]

    def test_bruh(self):
        assert suggest_triggers("BRUH sound effect!") == ["bruh"]

    def test_taco_bell_bong(self):
        result = suggest_triggers("Taco Bell Bong")
        assert result[0] == "taco bell bong"
        assert "taco" in result and "bong" in result

    def test_spongebob_fail(self):
        result = suggest_triggers("SpongeBob Fail")
        assert result[0] == "spongebob fail"
        assert "spongebob" in result and "fail" in result

    def test_tags_are_used(self):
        result = suggest_triggers("Rizz Sound Effect", ["sigma", "brainrot"])
        assert "rizz" in result
        assert "sigma" in result
        assert "brainrot" in result

    def test_brackets_and_extensions_removed(self):
        result = suggest_triggers("Metal Gear Alert (HD).mp3")
        assert result[0] == "metal gear alert"

    def test_long_title_limited(self):
        result = suggest_triggers("This Is A Very Long Sound Title That Keeps Going Forever")
        assert result
        assert all(len(t.split()) <= 4 for t in result)

    def test_empty_title_falls_back(self):
        assert suggest_triggers("", []) == []
        assert suggest_triggers("!!!", []) == []

    def test_no_duplicates(self):
        result = suggest_triggers("Bonk Bonk Bonk", ["bonk"])
        assert len(result) == len(set(result))


class TestTriggerIndex:
    def test_partial_and_final(self):
        sounds = [
            make_sound("vine", "Vine Boom", triggers=["vine boom"], trigger_on_partial=True),
            make_sound("bruh", "Bruh", triggers=["bruh"], trigger_on_partial=False),
            make_sound("off", "Disabled", triggers=["huh"], enabled=False),
            make_sound("none", "No triggers", triggers=[]),
        ]
        index = TriggerIndex.from_sounds(sounds)
        assert index.match("bruh", is_final=False) == []
        assert index.match("bruh", is_final=True) == [("bruh", "bruh")]
        assert index.match("oh vine boom", is_final=False) == [("vine", "vine boom")]
        # Final transcript still triggers partial-allowed sounds.
        assert ("bruh", "bruh") in index.match("bruh bruh", is_final=True)
        # Disabled sounds and sounds without triggers never match.
        assert index.match("huh", is_final=True) == []

    def test_each_sound_reported_once_with_first_keyword(self):
        sounds = [make_sound("multi", triggers=["vine boom", "boom", "vine"])]
        index = TriggerIndex.from_sounds(sounds)
        assert index.match("vine boom", is_final=True) == [("multi", "vine boom")]

    def test_empty_transcript(self):
        index = TriggerIndex.from_sounds([make_sound("s", triggers=["hi"])])
        assert index.match("", is_final=True) == []
        assert index.match("...", is_final=False) == []
