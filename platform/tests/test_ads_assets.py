import io

import pytest
from PIL import Image

from atlas_platform.ads import assets

PATH_RE = r"^/ad-assets/[0-9a-f]{64}\.webp$"


def png_bytes(size=(40, 30), exif=True, color=(200, 30, 30)):
    img = Image.new("RGB", size, color)
    out = io.BytesIO()
    kw = {}
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "SecretCameraMaker"  # Make
        ex[0x8298] = "Copyright Somebody"
        kw["exif"] = ex
    img.save(out, "PNG", **kw)
    return out.getvalue()


def jpeg_bytes():
    out = io.BytesIO()
    Image.new("RGB", (20, 20), (1, 2, 3)).save(out, "JPEG")
    return out.getvalue()


def webp_bytes():
    out = io.BytesIO()
    Image.new("RGB", (20, 20), (1, 2, 3)).save(out, "WEBP")
    return out.getvalue()


def test_png_with_exif_comes_back_as_webp_without_metadata(tmp_path):
    src = png_bytes()
    assert Image.open(io.BytesIO(src)).getexif()  # the fixture really carries EXIF
    path = assets.store_ad_image(src, asset_dir=tmp_path)
    import re

    assert re.match(PATH_RE, path)
    stored = (tmp_path / path.rsplit("/", 1)[1]).read_bytes()
    img = Image.open(io.BytesIO(stored))
    assert img.format == "WEBP" and img.size == (40, 30)
    assert not dict(img.getexif()) and "exif" not in img.info and b"SecretCameraMaker" not in stored


def test_jpeg_and_webp_are_accepted(tmp_path):
    assert assets.store_ad_image(jpeg_bytes(), asset_dir=tmp_path).endswith(".webp")
    assert assets.store_ad_image(webp_bytes(), asset_dir=tmp_path).endswith(".webp")


def test_same_bytes_give_the_same_path_and_one_file(tmp_path):
    a = assets.store_ad_image(png_bytes(), asset_dir=tmp_path)
    b = assets.store_ad_image(png_bytes(), asset_dir=tmp_path)
    assert a == b and len(list(tmp_path.iterdir())) == 1
    assert assets.store_ad_image(png_bytes(color=(0, 0, 255)), asset_dir=tmp_path) != a


def test_filename_is_the_sha256_of_the_stored_bytes(tmp_path):
    import hashlib

    path = assets.store_ad_image(png_bytes(), asset_dir=tmp_path)
    name = path.rsplit("/", 1)[1]
    assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() + ".webp" == name


SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


@pytest.mark.parametrize(
    "data",
    [
        SVG,
        b'<?xml version="1.0"?>' + SVG,
        b"",
        b"GIF89a" + b"\0" * 50,
        b"not an image at all",
        b"\x89PNG\r\n\x1a\n" + b"garbage",  # right magic, undecodable body
        b"RIFF\x00\x00\x00\x00WAVE" + b"\0" * 20,  # RIFF but not WebP
    ],
)
def test_non_images_and_svg_are_rejected(tmp_path, data):
    with pytest.raises(assets.AdImageError):
        assets.store_ad_image(data, asset_dir=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_oversize_bytes_and_dimensions_are_rejected(tmp_path):
    big = png_bytes(exif=False) + b"\0" * assets.MAX_BYTES
    with pytest.raises(assets.AdImageError, match="2 MB"):
        assets.store_ad_image(big, asset_dir=tmp_path)
    for size in ((assets.MAX_PX + 1, 10), (10, assets.MAX_PX + 1)):
        with pytest.raises(assets.AdImageError, match="px"):
            assets.store_ad_image(png_bytes(size, exif=False), asset_dir=tmp_path)
    assets.store_ad_image(png_bytes((assets.MAX_PX, 8), exif=False), asset_dir=tmp_path)


def test_directory_comes_from_the_environment_and_is_required(tmp_path, monkeypatch):
    monkeypatch.delenv("ATLAS_AD_ASSET_DIR", raising=False)
    with pytest.raises(assets.AssetConfigError):
        assets.store_ad_image(png_bytes())
    monkeypatch.setenv("ATLAS_AD_ASSET_DIR", str(tmp_path / "new"))
    path = assets.store_ad_image(png_bytes())  # creates the directory
    assert (tmp_path / "new" / path.rsplit("/", 1)[1]).exists()
