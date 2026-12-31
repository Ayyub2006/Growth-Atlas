# ruff: noqa: F811, F401
"""Codex: the GujRERA QR is decoded server-side and must match the ad's RERA number."""

import io

import psycopg
import pytest
import qrcode
from PIL import Image

from atlas_platform.ads import assets, qr
from tests.test_ads_model import QR, ad, adb, advertiser, sp

RERA = "PR/GJ/1"  # the project the adb fixture loads into the GujRERA data


def qr_png(text: str) -> bytes:
    out = io.BytesIO()
    qrcode.make(text, box_size=8, border=4).save(out, "PNG")
    return out.getvalue()


def blank_png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (200, 200), (240, 240, 240)).save(out, "PNG")
    return out.getvalue()


def project_ad_with_qr(adb, tmp_path, image: bytes, rera=RERA) -> int:
    path = assets.store_ad_image(image, asset_dir=tmp_path, lossless=True)
    a = ad(
        adb,
        advertiser(adb),
        rera=rera,
        rera_qr_asset=path,
        rera_qr_verified_at=None,
        rera_qr_verified_asset=None,
        rera_qr_verified_for=None,
        rera_qr_decoded=None,
    )
    return a


def approve(adb, a):
    adb.execute("UPDATE ads.ad SET status='approved' WHERE id=%s", (a,))


@pytest.mark.parametrize(
    "text",
    [RERA, f"Registered {RERA} (GujRERA)", f"https://gujrera.gujarat.gov.in/project/{RERA}",
     "https://gujrera.gujarat.gov.in/project/view?id=123"],
)  # fmt: skip
def test_a_matching_qr_passes_and_is_recorded_and_approval_logs_it(adb, tmp_path, text):
    a = project_ad_with_qr(adb, tmp_path, qr_png(text))
    result = qr.verify_ad_qr(adb, a, asset_dir=tmp_path)
    assert result.decoded == text
    row = adb.execute(
        "SELECT rera_qr_decoded, rera_qr_verified_at IS NOT NULL, rera_qr_verified_for"
        " FROM ads.ad WHERE id=%s",
        (a,),
    ).fetchone()
    assert row == (text, True, RERA)
    approve(adb, a)
    detail = adb.execute(
        "SELECT detail FROM ads.ad_approval_log WHERE ad_id=%s AND to_status='approved'", (a,)
    ).fetchone()[0]
    assert detail["rera_qr_decoded"] == text and detail["rera_qr_verified_at"]
    assert detail["rera_project_no"] == RERA


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("PR/GJ/AHMEDABAD/777", "qr_number_mismatch"),
        ("https://gujrera.gujarat.gov.in/project/PR/GJ/AHMEDABAD/777", "qr_number_mismatch"),
        (f"https://evil.example.com/{RERA}", "qr_not_gujrera"),
        ("http://gujrera.gujarat.gov.in.evil.example/x", "qr_not_gujrera"),
        ("just some text", "qr_not_gujrera"),
    ],
)
def test_a_wrong_qr_is_rejected_with_a_specific_reason(adb, tmp_path, text, reason):
    a = project_ad_with_qr(adb, tmp_path, qr_png(text))
    with pytest.raises(qr.QrRejected) as err:
        qr.verify_ad_qr(adb, a, asset_dir=tmp_path)
    assert err.value.reason == reason and str(err.value)
    with pytest.raises(psycopg.errors.RaiseException, match="QR"), sp(adb):
        approve(adb, a)


def test_an_image_that_is_not_a_qr_code_is_rejected(adb, tmp_path):
    a = project_ad_with_qr(adb, tmp_path, blank_png())
    with pytest.raises(qr.QrRejected) as err:
        qr.verify_ad_qr(adb, a, asset_dir=tmp_path)
    assert err.value.reason == "no_qr_found"


def test_approval_needs_the_verification_and_it_goes_stale_when_the_ad_changes(adb, tmp_path):
    a = project_ad_with_qr(adb, tmp_path, qr_png(RERA))
    with pytest.raises(psycopg.errors.RaiseException, match="QR"), sp(adb):
        approve(adb, a)  # never verified
    qr.verify_ad_qr(adb, a, asset_dir=tmp_path)
    other = assets.store_ad_image(qr_png("PR/GJ/2"), asset_dir=tmp_path, lossless=True)
    adb.execute("UPDATE ads.ad SET rera_qr_asset=%s WHERE id=%s", (other, a))  # swap the image
    with pytest.raises(psycopg.errors.RaiseException, match="QR"), sp(adb):
        approve(adb, a)
    adb.execute("UPDATE ads.ad SET rera_qr_asset=%s WHERE id=%s", (QR, a))


def test_a_failed_check_clears_an_earlier_verification(adb, tmp_path):
    a = project_ad_with_qr(adb, tmp_path, qr_png(RERA))
    qr.verify_ad_qr(adb, a, asset_dir=tmp_path)
    (
        tmp_path
        / adb.execute("SELECT rera_qr_asset FROM ads.ad WHERE id=%s", (a,))
        .fetchone()[0]
        .rsplit("/", 1)[1]
    ).write_bytes(blank_png())  # the file on disk is replaced  # fmt: skip
    with pytest.raises(qr.QrRejected):
        qr.verify_ad_qr(adb, a, asset_dir=tmp_path)
    assert adb.execute("SELECT rera_qr_verified_at FROM ads.ad WHERE id=%s", (a,)).fetchone() == (
        None,
    )


def test_missing_asset_file_and_non_project_ads_are_rejected(adb, tmp_path):
    a = project_ad_with_qr(adb, tmp_path, qr_png(RERA))
    for f in tmp_path.iterdir():
        f.unlink()
    with pytest.raises(qr.QrRejected) as err:
        qr.verify_ad_qr(adb, a, asset_dir=tmp_path)
    assert err.value.reason == "qr_asset_missing"
    broker = ad(adb, advertiser(adb, "broker", name="B"), kind="broker")
    with pytest.raises(qr.QrRejected) as err:
        qr.verify_ad_qr(adb, broker, asset_dir=tmp_path)
    assert err.value.reason == "not_a_project_ad"
