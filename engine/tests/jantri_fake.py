"""A small fake of the garvi calculator: chained dropdowns, rates after a survey, an alert when there is no data."""

import httpx

DISTRICTS = [("12", "AHMEDABAD")]
TALUKAS = {"12": [("101", "AMC"), ("2", "DASKROI")]}
VILLAGES = {
    "101": [("10173", "THALTEJ - FINAL T.P.S. NO.- 1"), ("10135", "GOTA - DRAFT TPS 30")],
    "2": [("10019", "BOPAL")],
}
TYPES = [("1", "T.P/F.P-URBAN"), ("3", "Survey-URBAN"), ("5", "RURAL")]
# (village, type) -> {landtype: (text, surveys)}; missing means "Please Select Other Field"
DATA = {
    ("10173", "1"): {"51": ("Open Plot", {"1": ("54500", "54500", "0"), "2": ("54600", "54600", "0")}),
                     "52": ("Flat", {"1": ("28000", "54500", "28000"), "2": ("28100", "54600", "28100")}),
                     "58": ("Agriculture (Open Land Farm)", {"1": ("100", "100", "0"), "2": ("110", "110", "0")})},
    ("10019", "3"): {"52": ("Flat", {"0": ("7750", "8250", "7750"), "5": ("7800", "8300", "7800")})},
}  # fmt: skip
PREFIX = "ctl00$MainContent$"


def _select(name, options, selected):
    body = '<option value="-Select-">-Select-</option>' + "".join(
        f'<option value="{v}"{" selected" if v == selected else ""}>{t}</option>'
        for v, t in options
    )
    return f'<select name="{PREFIX}{name}">{body}</select>'


def render(form: dict, alert: str = "") -> str:
    g = lambda k: form.get(PREFIX + k, "")
    district, taluka, village, typ, landtype, survey = (
        g(k)
        for k in ("cmbDistrict", "cmbTaluka", "cmbVillage", "drpType", "cmbLandtype", "cmbsurvey")
    )
    parts = [
        '<form><input type="hidden" name="__VIEWSTATE" value="vs">',
        _select("cmbArticle", [("74-5", "20(a)")], g("cmbArticle")),
    ]
    parts.append(_select("cmbDistrict", DISTRICTS, district))
    parts.append(_select("cmbTaluka", TALUKAS.get(district, []), taluka))
    parts.append(_select("cmbVillage", VILLAGES.get(taluka, []), village))
    parts.append(_select("drpType", TYPES if village else [], typ))
    lands = DATA.get((village, typ), {})
    land_options = [(k, v[0]) for k, v in lands.items()] or (
        [("101", "Gamtal")] if village and typ else []
    )
    parts.append(_select("cmbLandtype", land_options, landtype))
    surveys = lands.get(landtype, ("", {}))[1]
    parts.append(_select("cmbsurvey", [(k, k) for k in surveys], survey))
    j1 = j2 = c1 = ""
    if survey in surveys:
        j1, j2, c1 = surveys[survey]
    for name, value in (("j1", j1), ("j2", j2), ("c1", c1)):
        parts.append(f'<input type="text" name="{PREFIX}{name}" value="{value}" disabled>')
    if alert:
        parts.append(f"<script>alert('{alert}');</script>")
    return "".join(parts) + "</form>"


def handler(request: httpx.Request) -> httpx.Response:
    if request.method == "GET":
        return httpx.Response(200, text=render({}))
    from urllib.parse import parse_qsl

    form = dict(parse_qsl(request.content.decode()))
    target = form.get("__EVENTTARGET", "").replace(PREFIX, "")
    order = [
        "cmbArticle",
        "cmbDistrict",
        "cmbTaluka",
        "cmbVillage",
        "drpType",
        "cmbLandtype",
        "cmbsurvey",
    ]
    if target in order:  # changing a dropdown clears everything after it
        for later in order[order.index(target) + 1 :]:
            form[PREFIX + later] = ""
    alert = ""
    if target == "cmbLandtype" and not DATA.get(
        (form.get(PREFIX + "cmbVillage"), form.get(PREFIX + "drpType"))
    ):
        alert, form[PREFIX + "cmbLandtype"] = "Please Select Other Field", ""
    return httpx.Response(200, text=render(form, alert))
