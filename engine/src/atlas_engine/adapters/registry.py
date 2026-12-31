from __future__ import annotations

from atlas_engine.adapters.adani_project import AdaniProjectAdapter
from atlas_engine.adapters.auda_notice import AudaNoticeAdapter
from atlas_engine.adapters.base import Adapter
from atlas_engine.adapters.gujrera_json import GujreraJsonAdapter
from atlas_engine.adapters.houssed_cards import HoussedAdapter
from atlas_engine.adapters.html_listing import HtmlListingAdapter
from atlas_engine.adapters.pdf_text import PdfTextAdapter
from atlas_engine.adapters.rss import RssAdapter
from atlas_engine.adapters.sitemap import SitemapAdapter
from atlas_engine.adapters.squareyards_ld import SquareYardsAdapter

ADAPTERS: dict[str, Adapter] = {
    adapter.name: adapter
    for adapter in (
        SitemapAdapter(),
        RssAdapter(),
        GujreraJsonAdapter(),
        HtmlListingAdapter(),
        PdfTextAdapter(),
        AdaniProjectAdapter(),
        AudaNoticeAdapter(),
        SquareYardsAdapter(),
        HoussedAdapter(),
    )
}


def get_adapter(name: str) -> Adapter:
    return ADAPTERS[name]
