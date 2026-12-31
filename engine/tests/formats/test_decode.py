import random

from atlas_engine.formats.decode import decode_text

GUJARATI = "અમદાવાદ બોપલ શેલા ૩ BHK ફ્લેટ"


def test_declared_windows_1252():
    result = decode_text("café price".encode("windows-1252"), "windows-1252")
    assert result.text == "café price" and result.charset == "windows-1252"


def test_utf16_with_bom_and_utf8_with_bom():
    assert decode_text("héllo".encode("utf-16"), None).text == "héllo"
    assert decode_text("﻿hello".encode(), None).text == "hello"


def test_undeclared_utf8_gujarati_decodes_cleanly():
    result = decode_text(GUJARATI.encode("utf-8"), None)
    assert result.text == GUJARATI and not result.repairs


def test_mojibake_gujarati_is_repaired_and_the_repair_is_named():
    garbled = GUJARATI.encode("utf-8").decode("latin-1")
    result = decode_text(garbled.encode("utf-8"), "utf-8")
    assert result.text == GUJARATI
    assert any("mojibake" in r for r in result.repairs)


def test_a_repair_that_does_not_improve_the_text_is_not_applied():
    text = "Ã is a letter and so is Â"
    result = decode_text(text.encode("utf-8"), "utf-8")
    assert "Ã" in result.text or not result.repairs


def test_nul_and_control_characters_are_stripped_but_whitespace_kept():
    result = decode_text(b"a\x00b\x01c\td\ne\rf", None)
    assert result.text == "abc\td\ne\rf" and any("control" in r for r in result.repairs)


def test_replacement_characters_are_counted():
    result = decode_text(b"ok \xff\xfe bad", "utf-8")
    assert isinstance(result.replacement_count, int)
    assert "ok" in result.text and "bad" in result.text


def test_text_is_nfc_normalised():
    decomposed = "é"
    assert decode_text(decomposed.encode("utf-8"), None).text == "é"


def test_unknown_declared_charset_falls_back_instead_of_raising():
    assert decode_text(b"plain", "x-not-a-charset").text == "plain"


def test_decode_never_raises_on_random_bytes():
    rng = random.Random(7)
    for _ in range(200):
        data = rng.randbytes(rng.randint(0, 2048))
        assert isinstance(
            decode_text(data, rng.choice([None, "utf-8", "latin-1", "bogus"])).text, str
        )
