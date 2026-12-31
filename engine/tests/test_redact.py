import json

import pytest

from atlas_engine.redact import redact_contacts


@pytest.mark.parametrize(
    "text",
    [
        "call 9825012345 now",
        "call 98250 12345 now",
        "call +91-98250-12345 now",
        "call +91 9825012345 now",
        "call 09825012345 now",
        '<a href="tel:+919825012345">call</a>',
        '{"mobile":"\\u002B919825012345"}',
        "call ૯૮૨૫૦૧૨૩૪૫ now",
        "call ९८२५०१२३४५ now",
        "office 079-26575757",
        "office (079) 2657 5757",
        "office 02838 224466",
    ],
)
def test_phone_numbers_are_redacted(text):
    redacted, contacts = redact_contacts(text)
    assert "[REDACTED:phone]" in redacted
    assert any(c.kind == "phone" for c in contacts)
    for fragment in ("9825012345", "98250", "26575757", "224466", "૯૮૨૫", "९८२५"):
        assert fragment not in redacted


@pytest.mark.parametrize(
    "text",
    [
        "write to owner@example.com today",
        '<a href="mailto:owner@example.com?subject=Hi">mail</a>',
        '{"email":"Owner.Name+tag@sub.example.co.in"}',
    ],
)
def test_emails_are_redacted(text):
    redacted, contacts = redact_contacts(text)
    assert "@example" not in redacted and "@sub.example" not in redacted
    assert any(c.kind == "email" for c in contacts)


@pytest.mark.parametrize(
    "text",
    [
        "Price 85 lakh, carpet 1200 sq ft, ready to move",
        "Pincode 380015, RERA PR/GJ/AHMEDABAD/AHMEDABAD CITY/AUDA/RAA00001/010120",
        "Project 8704 started 2021-03-15 completion 2024-12-31",
        "3 BHK in Bopal, 1,250 sqft, floor 7 of 14",
    ],
)
def test_ordinary_listing_text_is_left_alone(text):
    redacted, contacts = redact_contacts(text)
    assert redacted == text and contacts == []


def test_json_stays_valid_after_redaction():
    payload = {"data": {"agentlist": [{"mobileNo": "9825012345", "email": "x@y.com"}]}}
    redacted, contacts = redact_contacts(json.dumps(payload))
    parsed = json.loads(redacted)
    assert parsed["data"]["agentlist"][0]["mobileNo"] == "[REDACTED:phone]"
    assert len(contacts) == 2


def test_contact_values_are_returned_for_a_vault_only():
    _, contacts = redact_contacts("a@b.com 9825012345")
    assert {c.kind for c in contacts} == {"email", "phone"}
    assert any(c.value == "a@b.com" for c in contacts)


@pytest.mark.parametrize(
    "text",
    [
        "mail owner&#64;example.com now",
        "mail owner&#x40;example.com now",
        "mail owner&commat;example.com now",
        '<a href="mailto:owner%40example.com">x</a>',
        '{"email":"owner\\u0040example.com"}',
        "mail owner [at] example [dot] com now",
        "mail owner (at) example (dot) com now",
        "mail owner＠example.com now",
    ],
)
def test_encoded_and_obfuscated_emails_are_redacted(text):
    redacted, contacts = redact_contacts(text)
    assert "owner" not in redacted.replace("[REDACTED:email]", "")
    assert any(c.kind == "email" for c in contacts)


@pytest.mark.parametrize(
    "text",
    [
        "call &#57;&#56;&#50;&#53;&#48;&#49;&#50;&#51;&#52;&#53; now",
        "call &#x39;825012345 now",
        "call \\u0039825012345 now",
        "call 98\u200b250‌12345 now",
        "call ９８２５０１２３４５ now",
        "call %2B919825012345 now",
    ],
)
def test_encoded_phone_forms_are_redacted(text):
    redacted, contacts = redact_contacts(text)
    assert any(c.kind == "phone" for c in contacts)
    assert "825012345" not in redacted and "8250" not in redacted


def test_escape_normalisation_does_not_turn_entities_into_markup():
    text = "<p>5 &lt; 6 &amp;&amp; 7 &gt; 3</p>"
    redacted, contacts = redact_contacts(text)
    assert redacted == text and contacts == []


@pytest.mark.parametrize(
    "text",
    [
        "x &#xFFFFFF; y",
        "x &#1114112; y",
        "x &#0; y",
        "x \\u0000 y",
        "x &#x110000; y",
        "x &#xD800; y",
    ],
)
def test_out_of_range_escapes_never_crash_redaction(text):
    redacted, contacts = redact_contacts(text)
    assert redacted == text and contacts == []


@pytest.mark.parametrize(
    "text",
    [
        "mail a&#0000064;b.com now",
        "mail a&#64b.com now",
        "mail a&#x0000040;b.com now",
        "call &#00057;825012345 now",
    ],
)
def test_entities_without_semicolons_or_with_leading_zeros_are_decoded(text):
    redacted, contacts = redact_contacts(text)
    assert contacts and "b.com" not in redacted and "825012345" not in redacted


from atlas_engine.redact import redact_fields


def test_dictionary_keys_are_redacted_too():
    cleaned = redact_fields({"owner a@b.com": "x", "ok": {"9825012345": 1}})
    flat = str(cleaned)
    assert "a@b.com" not in flat and "9825012345" not in flat


def test_numbers_that_look_like_phone_numbers_are_redacted():
    cleaned = redact_fields(
        {"phone": 9825012345, "units": 40, "rate": 12.5, "ok": True, "none": None}
    )
    assert cleaned["phone"] == "[REDACTED:phone]"
    assert cleaned["units"] == 40 and cleaned["rate"] == 12.5 and cleaned["ok"] is True


@pytest.mark.parametrize(
    "text",
    ["mail a&#00000000000064;b.com now", "mail a&#x0000000000040;b.com now", "a&#0064;b.com"],
)
def test_entities_with_many_leading_zeros_are_decoded_as_a_whole(text):
    redacted, contacts = redact_contacts(text)
    assert contacts and "b.com" not in redacted


@pytest.mark.parametrize(
    "text", ["x &#" + "9" * 5000 + "; y", "x &#x" + "F" * 5000 + "; y", "&#99999999; z"]
)
def test_absurdly_long_numeric_entities_neither_crash_nor_leave_a_partial_match(text):
    redacted, contacts = redact_contacts(text)
    assert redacted == text and contacts == []


def test_float_and_decimal_phone_numbers_are_redacted():
    from decimal import Decimal

    cleaned = redact_fields(
        {"a": 9825012345.0, "b": Decimal(9825012345), "c": 12.5, "d": Decimal("85.25"), "e": 3.0}
    )
    assert cleaned["a"] == "[REDACTED:phone]" and cleaned["b"] == "[REDACTED:phone]"
    assert cleaned["c"] == 12.5 and cleaned["d"] == Decimal("85.25") and cleaned["e"] == 3.0


@pytest.mark.parametrize(
    "text",
    [
        "<span>98250</span><span>12345</span>",
        "call 9825 012 345 now",
        "call 9 8 2 5 0 1 2 3 4 5 now",
        "call <b>98</b>25<i>01</i>2345 now",
        "call 98250.12345 now",
        "call (98250) 12345 now",
    ],
)
def test_phone_numbers_split_by_spaces_punctuation_or_tags_are_redacted(text):
    redacted, contacts = redact_contacts(text)
    assert any(c.kind == "phone" for c in contacts)
    assert "9825" not in redacted and "12345" not in redacted and "2345" not in redacted


@pytest.mark.parametrize(
    "text",
    [
        "3 BHK 1200 sq ft 85 lakh floor 7 of 14",
        "<tr><td>2026-11-20</td><td>20:55</td><td>1,250</td></tr>",
        "<li>RERA PR/GJ/AHMEDABAD/2021 380015</li>",
        "area 1200 1300 1400 sqft",
    ],
)
def test_split_phone_detection_does_not_eat_ordinary_numbers(text):
    redacted, contacts = redact_contacts(text)
    assert redacted == text and contacts == []


@pytest.mark.parametrize(
    "text",
    [
        "call ۹۸۲۵۰۱۲۳۴۵ now",  # Persian
        "call ٩٨٢٥٠١٢٣٤٥ now",  # Arabic-Indic
        "call ৯৮২৫০১২৩৪৫ now",  # Bengali
        "call ੯੮੨੫੦੧੨੩੪੫ now",  # Gurmukhi
    ],
)
def test_phone_numbers_in_any_unicode_digit_script_are_redacted(text):
    redacted, contacts = redact_contacts(text)
    assert any(c.kind == "phone" for c in contacts)
    assert "[REDACTED:phone]" in redacted


def test_digits_outside_the_basic_multilingual_plane_are_redacted():
    redacted, contacts = redact_contacts(
        "call \U0001d7ff\U0001d7fe\U0001d7f8\U0001d7fb\U0001d7f6\U0001d7f7\U0001d7f8\U0001d7f9\U0001d7fa\U0001d7fb now"
    )
    assert any(c.kind == "phone" for c in contacts) and "[REDACTED:phone]" in redacted
    _plain, found = redact_contacts(
        "call \U0001d7d7\U0001d7d6\U0001d7d0\U0001d7d3\U0001d7ce\U0001d7cf\U0001d7d0\U0001d7d1\U0001d7d2\U0001d7d3"
    )
    assert found


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ('{"structuEnggPanNo":"ABCDE1234F"}', "pan"),
        ("PAN: abcde1234f", "pan"),
        ("aadhaar 2345 6789 0123", "id"),
        ("aadhaar 2345-6789-0123", "id"),
        ('{"aadharNo":"234567890123"}', "id"),
    ],
)
def test_pan_and_aadhaar_are_redacted(text, kind):
    redacted, found = redact_contacts(text)
    assert [c.kind for c in found] == [kind]
    assert f"[REDACTED:{kind}]" in redacted


@pytest.mark.parametrize(
    "text",
    [
        "licence SD-I-040(AUDA)",
        "reg PR/GJ/AHMEDABAD/AHMEDABAD CITY/Others/RAA01234/010121",
        '{"totalProjectCost":3340603404,"carpetArea":123456789012.5}',
        "plot ABCDEF1234G",
    ],
)
def test_pan_and_aadhaar_patterns_do_not_hit_ordinary_values(text):
    assert redact_contacts(text)[1] == []


@pytest.mark.parametrize(
    ("text", "kind"),
    [("aadhaar २३४५ ६७८९ ०१२३", "id"), ("PAN ABCDE१२३४F", "pan")],
)
def test_unicode_digit_pan_and_aadhaar_are_redacted(text, kind):
    redacted, found = redact_contacts(text)
    assert [c.kind for c in found] == [kind] and f"[REDACTED:{kind}]" in redacted


@pytest.mark.parametrize(
    "text",
    [
        "1234 2345 6789 0123",
        "1123 4567 2345 6789 0123",
        "ref 1111 2222 3333 id 2345 6789 0123",
    ],
)
def test_a_rejected_twelve_digit_group_does_not_hide_a_real_aadhaar_next_to_it(text):
    redacted, found = redact_contacts(text)
    assert "2345 6789 0123" not in redacted and [c.kind for c in found] == ["id"]


def test_redact_csv_masks_only_the_named_columns_and_kinds(tmp_path):
    from atlas_engine.redact import redact_csv

    src, dst = tmp_path / "in.csv", tmp_path / "out.csv"
    src.write_text(
        "office,address,property_id,note\n"
        'SRO Anand,"Tel (02692) 221496, Mo. 9876543210, Email sro@gmail.com",SY_GJ_9876543210,"index 99 999.99 999 mail a@b.in"\n'
        "SRO Surat,Plain address with no contact,ACCDB1234E,fine\n",
        encoding="utf-8",
    )
    counts = redact_csv(src, dst, {"address": {"email", "phone"}, "note": {"email"}})
    out = dst.read_text(encoding="utf-8")
    assert counts == {"email": 2, "phone": 2}
    assert (
        "9876543210" not in out.split("SY_GJ_")[0]
        and "sro@gmail.com" not in out
        and "a@b.in" not in out
    )
    assert (
        "SY_GJ_9876543210" in out and "ACCDB1234E" in out
    )  # ids are never touched: their column is not named
    assert (
        "index 99 999.99 999" in out
    )  # numeric-looking text is not a phone where only e-mails are masked
    assert "SRO Anand" in out and "Plain address with no contact" in out


def test_redact_csv_reports_nothing_and_writes_nothing_when_clean(tmp_path):
    from atlas_engine.redact import redact_csv

    src, dst = tmp_path / "in.csv", tmp_path / "out.csv"
    src.write_text("a,b\nx,1\n", encoding="utf-8")
    assert redact_csv(src, dst, {"a": {"email", "phone"}}) == {}
    assert not dst.exists()


def test_redact_csv_catches_obfuscated_contacts_like_redact_contacts(tmp_path):
    from atlas_engine.redact import redact_csv

    src, dst = tmp_path / "in.csv", tmp_path / "out.csv"
    cells = [
        "Mo. 98\u200b765\u200b43210",  # zero-width characters inside a mobile number
        "Mo. ９８７６５４３２１０",  # fullwidth digits
        "Mo. &#57;&#56;&#55;&#54;&#53;&#52;&#51;&#50;&#49;&#48;",  # HTML numeric entities
        "mail sro&#64;gmail&#46;com",  # entity-encoded e-mail
    ]
    src.write_text("address\n" + "\n".join(f'"{c}"' for c in cells) + "\n", encoding="utf-8")
    counts = redact_csv(src, dst, {"address": {"email", "phone"}})
    out = dst.read_text(encoding="utf-8")
    assert counts.get("phone") == 3 and counts.get("email") == 1
    assert "9876543210" not in out and "gmail" not in out
    assert "\u200b" not in out  # redacted cells come back normalised


def test_redact_csv_keeps_a_cell_byte_for_byte_when_it_has_no_contact(tmp_path):
    from atlas_engine.redact import redact_csv

    src, dst = tmp_path / "in.csv", tmp_path / "out.csv"
    untouched = "Area １２０ sq ft, &lt;ok&gt;"  # fullwidth digits and an entity, but no contact
    src.write_text(f'address,note\n"{untouched}","call 9876543210"\n', encoding="utf-8")
    redact_csv(src, dst, {"note": {"phone"}, "address": {"phone"}})
    assert untouched in dst.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "text",
    [
        "call 9876543210&#53; now",  # decoding appends a digit: raw matches a mobile, decoded text does not
        "call 9876543210%35",
        "9876543210&#x35;",
        "tel 9876543210\\u0035",
        "mail sro@gmail.com&#46;in",  # decoding changes the address: raw has a complete address
    ],
)
def test_contacts_visible_only_before_decoding_are_still_redacted(text):
    from atlas_engine.redact import redact_contacts

    cleaned, contacts = redact_contacts(text)
    assert contacts, text
    assert "9876543210" not in cleaned and "sro@gmail.com" not in cleaned


def test_redact_csv_also_matches_the_raw_text_before_decoding(tmp_path):
    from atlas_engine.redact import redact_csv

    src, dst = tmp_path / "in.csv", tmp_path / "out.csv"
    src.write_text('address\n"call 9876543210&#53; now"\n', encoding="utf-8")
    assert redact_csv(src, dst, {"address": {"phone"}}).get("phone", 0) >= 1
    assert "9876543210" not in dst.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mo. 98\u200b765\u200b43210", True),
        ("Mo. ９８７６５４３２１０", True),
        ("call 9876543210&#53; now", True),
        ("mail sro&#64;gmail&#46;com", True),
        ("2 BHK, 1250 sq ft, price 1,25,00,000 near the metro", False),
    ],
)
def test_contains_contact_sees_both_forms(text, expected):
    from atlas_engine.redact import contains_contact

    assert contains_contact(text) is expected


def test_many_repeats_of_one_contact_are_masked_quickly():
    import time

    from atlas_engine.redact import redact_contacts

    text = " ".join(["call 9876543210&#53;"] * 20000)
    started = time.monotonic()
    cleaned, contacts = redact_contacts(text)
    assert time.monotonic() - started < 5
    assert "9876543210" not in cleaned and contacts


def test_a_written_form_contact_that_cannot_be_located_redacts_the_whole_cell():
    import re

    from atlas_engine.redact import _both_views

    def scrub(text, replacer):
        if (
            "\u200b" in text
        ):  # only the written view reports a phone, and its text is gone from the decoded view
            replacer("phone")(re.search("QQQ", "QQQ"))
        return text

    cleaned, contacts = _both_views("a\u200bb visit", scrub)
    assert cleaned == "[REDACTED:phone]" and contacts


def test_an_unlocated_written_contact_wipes_the_cell_even_when_another_phone_was_masked():
    import re

    from atlas_engine.redact import _both_views

    text = "call 555-123-4567 or 9999999999"

    def scrub(raw, replacer):
        if (
            raw is text
        ):  # written view reports a number that is not literally in the text (it is spelled with hyphens)
            replacer("phone")(re.search("5551234567", "5551234567"))
        return re.sub(
            "9999999999", lambda m: replacer("phone")(m), raw
        )  # decoded view masks only the other number

    cleaned, contacts = _both_views(text, scrub)
    assert cleaned == "[REDACTED:phone]" and contacts


def test_an_unlocated_written_contact_with_nothing_left_visible_keeps_the_cell():
    import re

    from atlas_engine.redact import _both_views

    text = "reach [REDACTED:phone] today"

    def scrub(raw, replacer):
        if raw is text:
            replacer("phone")(
                re.search("5551234567", "5551234567")
            )  # reported, but none of its digits remain anywhere
        return raw

    cleaned, _ = _both_views(text, scrub)
    assert cleaned == text


def test_a_big_page_is_not_wiped_because_scattered_digits_resemble_a_phone_number():
    """ERR-022: the fallback compared six digits against ALL the digits of the result, so any big page "still showed" a number and was wiped whole."""
    from atlas_engine.redact import Contact, _remnant_visible, redact_contacts

    contact = Contact("phone", "9876543210")
    assert not _remnant_visible(
        contact, "a 98 b 76 c 54 d 32 e 10"
    )  # same digits, but not one number
    assert _remnant_visible(
        contact, "call 98765 43210 now"
    )  # a real number with separators still shows
    page = "<html>" + "<div>room 98 and 76 and 54 and 32 and 10</div>" * 2000 + "</html>"
    cleaned, _ = redact_contacts(page)
    assert cleaned == page


def test_an_email_local_part_elsewhere_in_the_text_is_not_a_remnant():
    from atlas_engine.redact import Contact, _remnant_visible

    contact = Contact("email", "info@example.invalid")
    assert not _remnant_visible(contact, "more info about the project")
    assert _remnant_visible(contact, "write to info@example.invalid today")


def test_a_page_with_hundreds_of_phone_numbers_is_patched_not_wiped():
    """ERR-022 part 2: more than 200 distinct contacts used to blank the whole text."""
    numbers = [f"9{i:09d}" for i in range(1000, 1400)]
    page = (
        "<html>"
        + "".join(f"<li>listing {n} one</li>" for n in numbers)
        + "<p>keep this sentence</p></html>"
    )
    cleaned, contacts = redact_contacts(page)
    assert "keep this sentence" in cleaned and cleaned.count("[REDACTED:phone]") == 400
    assert not any(n in cleaned for n in numbers) and len(contacts) >= 400


def test_thousands_of_distinct_phone_like_substrings_still_redacts_quickly_and_keeps_the_page():
    """ERR-022 follow-up #2: removing the old wipe-cap left redaction with no cost bound; a real listing page full of
    PIN-code/ID-like numbers (not a privacy attack, just a lot of them) must not take tens of seconds to redact."""
    import time

    from atlas_engine.redact import redact_contacts

    numbers = [f"9{i:09d}" for i in range(100000, 103000)]
    page = (
        "<html>"
        + "".join(f"<div>call {x} today</div>" for x in numbers)
        + ("filler text " * 50000)
        + "</html>"
    )
    t0 = time.time()
    cleaned, _ = redact_contacts(page)
    assert time.time() - t0 < 5
    assert "filler text" in cleaned
    assert not any(n in cleaned for n in numbers)


def test_an_unlocatable_written_contact_still_wipes_the_cell_even_among_thousands_of_decoys():
    """The HIGH finding: failing open above a count threshold (skipping the whole patch/remnant pass) would let a
    genuine contact slip through unmasked once a page has enough numeric noise. A written-form contact this view
    cannot locate in the decoded result (and whose digits still show) must still wipe the cell, decoy count or not."""
    import re

    from atlas_engine.redact import _both_views

    decoys = [f"991234{i:04d}" for i in range(2500)]
    text = "call 555-123-4567 " + " ".join(decoys)

    def scrub(raw, replacer):
        if (
            raw is text
        ):  # written view reports a number not literally in the text (it is spelled with hyphens)
            replacer("phone")(re.search("5551234567", "5551234567"))
        for decoy in decoys:  # every decoy IS literally present and decodes normally
            raw = re.sub(re.escape(decoy), lambda m: replacer("phone")(m), raw)
        return raw

    cleaned, _ = _both_views(text, scrub)
    assert cleaned == "[REDACTED:phone]"


def test_thousands_of_decoys_that_are_all_locatable_still_mask_every_one_in_bounded_time():
    import re
    import time

    from atlas_engine.redact import _both_views

    decoys = [f"991234{i:04d}" for i in range(2500)]
    text = " ".join(decoys)

    def scrub(raw, replacer):
        for decoy in decoys:
            raw = re.sub(re.escape(decoy), lambda m: replacer("phone")(m), raw)
        return raw

    started = time.monotonic()
    cleaned, contacts = _both_views(text, scrub)
    assert time.monotonic() - started < 5
    assert len(contacts) == len(decoys)
    assert not any(d in cleaned for d in decoys)


def test_aho_corasick_mask_matches_what_a_naive_alternation_would_do():
    from atlas_engine.redact import Contact, _mask_longest

    spellings = {
        "abc": Contact("phone", "abc"),
        "abcdef": Contact("phone", "abcdef"),
        "xyz": Contact("email", "xyz"),
    }
    text = "see abcdef and xyz and abc here"
    out, matched = _mask_longest(text, spellings)
    assert out == "see [REDACTED:phone] and [REDACTED:email] and [REDACTED:phone] here"
    assert matched == {"abcdef", "xyz", "abc"}


def test_aho_corasick_mask_on_thousands_of_patterns_stays_linear():
    import time

    from atlas_engine.redact import Contact, _mask_longest

    decoys = [f"991234{i:04d}" for i in range(4000)]
    spellings = {d: Contact("phone", d) for d in decoys}
    text = " ".join(decoys) + " filler " * 20000
    started = time.monotonic()
    out, matched = _mask_longest(text, spellings)
    assert time.monotonic() - started < 3
    assert len(matched) == len(decoys)
    assert not any(d in out for d in decoys)


def test_redact_contacts_end_to_end_stays_fast_when_the_decoded_pass_already_caught_everything():
    """The real cost after fixing the masking pass: once the decoded pass has already replaced every genuine contact
    with a token, every one of them falls through to the remnant check (this is the ordinary case, not a rare one),
    so that check must also stay bounded regardless of how many contacts the page had."""
    import time

    from atlas_engine.redact import redact_contacts

    numbers = [f"9{i:09d}" for i in range(100000, 103000)]
    page = (
        "<html>"
        + "".join(f"<div>call {x} today</div>" for x in numbers)
        + ("filler text " * 50000)
        + "</html>"
    )
    t0 = time.time()
    cleaned, contacts = redact_contacts(page)
    assert time.time() - t0 < 5
    assert len(contacts) == 3000
    assert "filler text" in cleaned
    assert not any(n in cleaned for n in numbers)


def test_digit_run_boundary_matches_the_same_rule_as_the_regex_it_replaced():
    """HIGH + MEDIUM findings: the window-set approach must use the exact \\d boundary rule (not str.isdigit, which
    disagrees with \\d on some Unicode digits) and must not build one set entry per sliding position (memory)."""
    from atlas_engine.redact import _digit_runs

    # a superscript digit is Unicode "No" (isdigit() True on some platforms, never \d): must not count as a boundary digit
    text = "x9876543210¹y call 9876543210 again, and 19876543210 is a longer run"
    runs = _digit_runs(text)
    assert "9876543210" in runs  # the clean, bounded occurrence
    assert "19876543210" in runs  # the longer run is its own distinct entry
    assert len(runs) < 10  # a handful of distinct runs, not one entry per character position


def test_the_email_remnant_check_lowers_the_result_once_not_once_per_candidate():
    """The MEDIUM finding: `result.lower()` was recomputed on every email candidate; with a shared cache dict it is
    computed once and reused, however many candidates are checked."""
    from atlas_engine.redact import Contact, _remnant_visible

    big_result = "filler " * 100000 + "reach Owner@Example.com for details"
    cache: dict = {}
    contact = Contact("email", "owner@example.com")
    assert _remnant_visible(contact, big_result, cache=cache) is True
    assert cache["lowered"] == big_result.lower()
    cache["lowered"] = (
        "deliberately stale"  # prove the second call reuses the cache instead of recomputing
    )
    assert _remnant_visible(contact, big_result, cache=cache) is False
