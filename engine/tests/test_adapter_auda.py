from datetime import UTC, datetime

from atlas_engine.adapters.auda_notice import AudaNoticeAdapter
from atlas_engine.adapters.base import ParsedSnapshot

HOME = """<html><body>
<a href="http://www.auda.org.in/uploads/Assets/news/dtps-417-bhathijan-geratnagaron29-5-202106022021115313236.pdf">DTPS 417</a>
<a href="https://auda.org.in/uploads/Assets/notifications/draftzundalayodhyanagariavas01272025035241480.pdf">Draft</a>
<a href="/uploads/Assets/news/sanandawasdrawresult02132024033310902.pdf">Draw result</a>
<a href="https://www.youtube.com/watch?v=x">video</a>
<a href="mailto:a@b.example">mail</a>
<a href="/about">About</a>
</body></html>"""

TEXT = """Ahmedabad Urban Development Authority
Notice: Draft Town Planning Scheme No. 417 (Bhathijan - Geratnagar) under section 41(1)
Dated 29/05/2021. Total area of the scheme is 123.45 hectares. Contact 9876543210 or officer@auda.example.
Final Plot allotment, Draft TPS 138 Aroopavati also referred."""


def snap(body, url="https://www.auda.org.in/", kind="html"):
    return ParsedSnapshot(
        "auda",
        url,
        200,
        body.encode(),
        "text/html",
        "sha",
        datetime(2026, 11, 26, tzinfo=UTC),
        kind,
    )


def test_homepage_discovers_notice_pdfs_as_https_and_skips_everything_else():
    urls = list(AudaNoticeAdapter().discover(snap(HOME)))
    assert (
        "https://www.auda.org.in/uploads/Assets/news/dtps-417-bhathijan-geratnagaron29-5-202106022021115313236.pdf"
        in urls
    )
    assert any("draftzundal" in u for u in urls)
    assert all(u.startswith("https://") and u.endswith(".pdf") for u in urls)
    assert not any("youtube" in u or "mailto" in u or "about" in u for u in urls)


def test_a_notice_pdf_becomes_one_record_with_scheme_numbers_area_date_and_no_contacts():
    [rec] = AudaNoticeAdapter().parse(
        snap(TEXT, url="https://www.auda.org.in/uploads/Assets/news/dtps-417.pdf", kind="pdf")
    )
    f = rec.fields
    assert rec.kind == "auda_notice"
    assert f["scheme_numbers"] == ["138", "417"] and f["status_words"] == [
        "draft",
        "final",
        "notice",
    ]
    assert f["area_text"] == ["123.45 hectares"] and f["document_date"] == "2021-05-29"
    assert (
        "excerpt" not in f and "9876543210" not in str(f) and "officer@" not in str(f)
    )  # facts only: no free text, so no owner names either
    assert f["file_name"] == "dtps-417.pdf"


def test_html_snapshots_yield_no_records_and_hostile_text_never_raises():
    adapter = AudaNoticeAdapter()
    assert list(adapter.parse(snap(HOME))) == []
    big = "TPS No. " * 200_000 + "9" * 100_000
    assert len(list(adapter.parse(snap(big, kind="pdf")))) == 1
    assert len(list(adapter.parse(snap("", kind="pdf")))) == 1


def test_scheme_numbers_fall_back_to_the_file_name_and_read_gujarati_digits():
    a = AudaNoticeAdapter()
    [r1] = a.parse(
        snap(
            "", url="https://www.auda.org.in/uploads/Assets/news/dtps-417-bhathijan.pdf", kind="pdf"
        )
    )
    [r2] = a.parse(
        snap(
            "",
            url="https://www.auda.org.in/uploads/Assets/news/ownersmeetingfordtps138-aroopavati.pdf",
            kind="pdf",
        )
    )
    [r3] = a.parse(
        snap(
            "નગર રચના યોજના TPS નં. ૪૧૭ ની જાહેરાત",
            url="https://www.auda.org.in/uploads/Assets/news/x.pdf",
            kind="pdf",
        )
    )
    assert r1.fields["scheme_numbers"] == ["417"] and r2.fields["scheme_numbers"] == ["138"]
    assert r3.fields["scheme_numbers"] == ["417"]
