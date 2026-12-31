"""Sponsored-slot markup, identical to what the public site draws.

`sponsored_html` takes an item in the shape the ad API serves (ads/serving.py AD_FIELDS plus
`slot`) and returns the markup of web/components/SponsoredAd.tsx. The creative builder previews
with this function and a test renders the API's real response through it and finds the same
string in the builder page, so a preview can never drift from what a visitor sees. The CSS is the
site's (copied into the portal base template); previews are wrapped in an `inert` container so
the CTA does not navigate.
"""

from markupsafe import escape

from atlas_platform.ads import SLOTS

KIND = {"strip": "strip", "feature": "feature", "band": "band", "card1": "card", "card2": "card"}
IMG = {"strip": (96, 64), "feature": (360, 180), "band": (220, 132), "card1": (160, 96),
       "card2": (160, 96)}  # fmt: skip
LABEL = {"strip": "Strip", "feature": "Feature", "band": "Band", "card1": "Card 1",
         "card2": "Card 2"}  # fmt: skip
FORMATS = ("text", "image_text")


def sponsored_html(item: dict) -> str:
    slot = item["slot"]
    w, h = IMG[slot]
    image = item.get("image_url")
    with_image = item.get("creative_format") == "image_text" and bool(image)
    rera = item.get("rera_project_no") or item.get("rera_agent_no")
    qr = item.get("rera_qr_asset")
    e = escape
    classes = f"sponsored sp-{slot} {'sp-image' if with_image else 'sp-text'}"
    out = [
        (
            f'<div class="slot slot-{KIND[slot]}" data-slot="{KIND[slot]}" data-ad-slot="{slot}"'
            f' data-format="{"image_text" if with_image else "text"}">'
        ),
        f'<article class="{classes}{" sp-hasqr" if qr else ""}">',
    ]
    if with_image:
        out.append(
            f'<div class="sp-media" style="aspect-ratio: {w} / {h}"><img src="{e(image)}" alt=""'
            f' width="{w}" height="{h}" loading="lazy"></div>'
        )
    out.append(
        '<div class="sp-copy"><p class="sp-meta"><span class="tag sponsored">Sponsored</span> '
        f'<span class="sp-adv">{e(item["advertiser"])}</span>'
    )
    if rera:
        out.append(f'<span class="sp-rera-inline">RERA {e(rera)}</span>')
    out.append(f'</p><h3 class="sp-headline">{e(item["headline"])}</h3>')
    if item.get("body"):
        out.append(f'<p class="sp-body">{e(item["body"])}</p>')
    if rera:
        link = (
            f'<a class="sp-qrlink" href="{e(qr)}" target="_blank" rel="noopener"> QR</a>'
            if qr
            else ""
        )
        out.append(f'<p class="sp-rera">RERA {e(rera)}{link}</p>')
    out.append("</div>")
    if qr:
        out.append(
            f'<img class="sp-qr" src="{e(qr)}" alt="GujRERA QR code for {e(rera or "this project")}"'
            ' width="64" height="64" loading="lazy">'
        )
    out.append(
        f'<a class="btn sp-cta" href="{e(item["cta_url"])}" rel="sponsored nofollow noopener"'
        ' target="_blank">Learn more</a></article></div>'
    )
    return "".join(out)


def _safe_link(url: str | None) -> str:
    """A preview never carries a non-https link (a typed `javascript:` URL, for example)."""
    url = (url or "").strip()
    return url if url.startswith("https://") and " " not in url else "https://example.com/"


def preview_item(ad: dict, slot: str, fmt: str) -> dict:
    """The API-shaped item for this creative drawn in `slot` in `fmt`."""
    return {
        "slot": slot,
        "kind": "sponsored",
        "ad_kind": ad.get("ad_kind"),
        "advertiser": ad["advertiser"],
        "headline": ad.get("headline") or "Your headline",
        "body": ad.get("body"),
        "image_url": ad.get("image_url") if fmt == "image_text" else None,
        "cta_url": _safe_link(ad.get("cta_url")),
        "rera_project_no": ad.get("rera_project_no"),
        "rera_agent_no": ad.get("rera_agent_no"),
        "rera_qr_asset": ad.get("rera_qr_asset"),
        "creative_format": fmt if fmt == "text" or ad.get("image_url") else "text",
    }


def previews(ad: dict) -> list[dict]:
    """One preview per slot size and creative format (text-only always; image + text when the
    creative has an image)."""
    formats = FORMATS if ad.get("image_url") else FORMATS[:1]
    return [
        {
            "slot": slot,
            "format": fmt,
            "label": f"{LABEL[slot]}, {'image and text' if fmt == 'image_text' else 'text only'}",
            "html": sponsored_html(preview_item(ad, slot, fmt)),
        }
        for slot in SLOTS
        for fmt in formats
    ]
