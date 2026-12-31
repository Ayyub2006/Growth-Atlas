"""Make a data-bound copy of a reference board: literal sample values -> {{bindings}}. Layout and styles untouched."""
import re, sys
src_path, out_path, board = sys.argv[1], sys.argv[2], sys.argv[3]
s = open(src_path).read()

def rep(old, new, n=1):
    global s
    c = s.count(old)
    assert c == n, f"{board}: expected {n} x {old!r}, found {c}"
    s = s.replace(old, new)

# --- ads (all boards): unsold placements say so, in route-aware words; the box and its reserved size stay as drawn
s = re.sub(r'(<span class="adl"[^>]*>)Sponsored(</span>)', r'\1{{ad.label}}\2', s)
s = re.sub(r'(<b style="color:#EAF0F6">)(A[135]) · [^<]*(</b>)<span>[^<]*</span>', lambda m: f'{m.group(1)}{{{{ad.{m.group(2)}.t}}}}{m.group(3)}<span>{{{{ad.{m.group(2)}.b}}}}</span>', s)
s = s.replace('<span class="ph">[Sponsor headline, up to 40 characters]</span>', '{{ad.A2.t}}')
s = s.replace('<span class="ph">[One line of sponsor copy]</span>', '{{ad.A2.b}}')
s = s.replace('<span class="ph">[Call to action]</span>', '{{ad.A2.cta}}')
s = re.sub(r'A2 · Native card 300×250 · [^<]*', '{{ad.A2.note}}', s)
s = s.replace('<span class="ph">[Sponsor name · one line]</span>', '<span>{{ad.A4.t}}</span>')
s = s.replace('<span class="ph">[Sponsored project · name and area · no price bar]</span>', '<span>{{ad.A4.t}}</span>')
s = re.sub(r'A4 · In-list row[^<]*', '{{ad.A4.b}}', s)
# --- search forms (all boards): the drawn "Search" link becomes the form's submit button, same look
s = re.sub(r'<form style=', '<form onSubmit="{{onSearch}}" style=', s)
s = re.sub(r'<input id="q" type="search"', '<input id="q" name="q" type="search" autocomplete="off"', s)
s = re.sub(r'<a href="[A-Za-z]+\.dc\.html"( style="[^"]*background:#FFC857[^"]*")>Search</a>', lambda m: '<button type="submit"' + m.group(1)[:-1] + ';border:0;cursor:pointer;font-family:inherit">Search</button>', s)
# --- header nav (all boards): directories, not one example page; no dropdown arrow without a menu
# home search placeholder: short enough for the narrow phone field (Third Eye 2026-11-26: the long one truncated before 'area');
# the (off-screen) <label> keeps the full accessible name; the Search button beside it makes the action plain
s = s.replace('placeholder="Search a state, city or area — try Bopal"', 'placeholder="Find a place"')
# home search works without JS: the form GETs /search (server page: exact match redirects, else a result list)
s = s.replace('<form onSubmit={v.onSearch}', '<form action="/search" method="get" role="search" onSubmit={v.onSearch}')
# the search API accepts at most 60 characters: the input says so (longer queries returned 422, shown as an outage)
s = s.replace('<input id="q" name="q" type="search" autoComplete="off"', '<input id="q" name="q" type="search" maxLength={60} autoComplete="off"')
# the header section links get an accessible name (Third Eye 2026-11-26: the phone row scrolls, so the region needs a name)
s = re.sub(r'<nav (style="[^"]*margin-left:\s*auto[^"]*")>', r'<nav aria-label="Site sections" \1>', s, count=1)
s = re.sub(r'<a href="State\.dc\.html"((?: style="[^"]*")?)>States ▾</a>', r'<a href="{{nav.states}}"\1>States</a>', s)
s = re.sub(r'<a href="City\.dc\.html"((?: style="[^"]*")?)>Cities</a>', r'<a href="{{nav.cities}}"\1>Cities</a>', s)
s = re.sub(r'<a href="Area\.dc\.html"((?: style="[^"]*")?)>Areas</a>', r'<a href="{{nav.areas}}"\1>Areas</a>', s)
# --- chrome (all boards)
rep('>Preview</span>', '>{{pill}}</span>')
rep('· growthatlas.in · preview</span>', '· growthatlas.in{{previewTag}}</span>')

if board == "Main":
    rep('India · 36 states and union territories', 'India · {{nStates}} states and union territories')
    for k, lit in [("kIdx", "52"), ("kStates", "21"), ("kRanges", "651"), ("kProj", "17,129")]:
        rep(f'>{lit}</div><div', f'>{{{{{k}}}}}</div><div')
    rep('Index data · 20 more', 'Index data · {{nIndexMore}} more')
    rep('No data yet · 15</span>', 'No data yet · {{nNone}}</span>')
    rep('15 show a plain coverage note', '{{nNone}} show a plain coverage note')
    rep('18 cities · 17 quarterly points · 30 Jun 2022 to 30 Jun 2026', '{{rbi.sub}}')
    rep('aria-label="Quarterly RBI house price index, 17 points, latest provisional"', 'aria-label="{{rbi.aria}}"')
    rep('M0 118 25 115 50 112 75 108 100 106 125 101 150 97 175 94 200 88 225 84 250 80 275 73 300 69 325 62 350 57 375 50 400 44V130H0z', '{{rbi.area}}')
    rep('points="0,118 25,115 50,112 75,108 100,106 125,101 150,97 175,94 200,88 225,84 250,80 275,73 300,69 325,62 350,57 375,50"', 'points="{{rbi.line}}"')
    rep('d="M375 50 400 44"', 'd="{{rbi.prov}}"')
    rep('<span>Jun 2022</span><span>Jun 2024</span>', '<span>{{rbi.x0}}</span><span>{{rbi.x1}}</span>')
    rep('Jun 2026 · provisional (dashed)', '{{rbi.x2}}')
    rep('Line shape is a layout placeholder until the series is wired in.', '{{rbi.note}}')
    rep('aria-label="2 cities RBI only, 16 in both, 34 NHB only"', 'aria-label="{{venn.aria}}"')
    rep('flex:2;background:#9A9DFF', 'flex:{{venn.r}};background:#9A9DFF'); rep('>2</span>', '>{{venn.r}}</span>')
    rep('flex:16;background:#FFC857', 'flex:{{venn.b}};background:#FFC857'); rep('>16 in both</span>', '>{{venn.b}} in both</span>')
    rep('flex:34;background:#5EDCCB', 'flex:{{venn.n}};background:#5EDCCB'); rep('>34</span>', '>{{venn.n}}</span>')
    rep('RBI · 18 cities', 'RBI · {{venn.rbi}} cities'); rep('NHB · 50 cities', 'NHB · {{venn.nhb}} cities')
    rep('52 distinct cities</b> across 21 states and UTs', '{{venn.all}} distinct cities</b> across {{venn.states}} states and UTs')
    rep('Buy and rent ranges for 27 cities', 'Buy and rent ranges for {{guj.cities}} cities')
    rep('>37,791</b> listings', '>{{guj.listings}}</b> listings'); rep('>27</b> cities', '>{{guj.cities}}</b> cities'); rep('>79</b> Ahmedabad areas', '>{{guj.areas}}</b> area pages in {{guj.areaCities.length}} cities')  # NOTE: Main.tsx also carries hand-added area-entry links, jump nav and section ids (2026-11-27): re-apply them if Main is regenerated
    rep('GujRERA register · 17,129 projects · observed 26 Nov 2026', 'GujRERA register · {{kProj}} projects · observed {{guj.asOf}}')
    rep('earns a typical band: 299 of our ranges.', 'earns a typical band: {{nTypical}} of our ranges.')

if board == "Area":
    rep('>Size my budget</a>', '>Size my budget</a>{{heroLinks}}')  # live hero links (Bedrooms)
if board == "State":
    rep('<span style="color:#fff;padding:12px 0">Gujarat</span></nav>', '<span style="color:#fff;padding:12px 0">{{name}}</span></nav>')
    rep('line-height:.95">Gujarat</h1>', 'line-height:.95">{{name}}</h1>')
    rep('color:#5EDCCB">17,129</div>', 'color:#5EDCCB">{{kProj}}</div>')
    rep('color:#FFC857">37,791</div>', 'color:#FFC857">{{kListings}}</div>')
    rep('color:#F6A183">305</div>', 'color:#F6A183">{{kCityRanges}}</div>')
    rep('city ranges, 27 cities', 'city ranges, {{kCities}} cities')
    rep('color:#B9BBFF">29 of 34</div>', 'color:#B9BBFF">{{kDistricts}}</div>')
    rep('>All 27 cities</a>', '>All {{kCities}} cities</a>')
    rep('5 districts: no records in this export, not zero', '{{nNoRec}} districts: no records in this export, not zero')
    rep('GujRERA register · 17,129 projects · observed 26 Nov 2026 · tile map', 'GujRERA register · {{kProj}} projects · observed {{asOfProj}} · tile map')
    rep('Top 10 of 27 cities · asking listings usable for ranges · 26 Nov 2026', 'Top {{nTop}} of {{kCities}} cities · asking listings usable for ranges · {{asOfList}}')
    rep('Ranges are by property type; bedroom-level ranges are not published yet. Bar positions are layout placeholders · 26 Nov 2026', 'Flats, city level. Ranges are by property type; bedroom-level ranges are not published yet · {{asOfList}}')
    rep('aria-label="Donut: homes for sale 20,656, homes for rent 8,280, commercial for sale 4,262, commercial for rent 4,593"', 'aria-label="{{mix.aria}}"')
    rep('conic-gradient(#2FC4B5 0 54.7%,#F0825A 54.7% 76.6%,#A5F2E7 76.6% 87.9%,#F9C2AC 87.9%)', '{{mix.conic}}')
    rep('>37,791</span>', '>{{kListings}}</span>')
    for k, lit in [("sr", "20,656"), ("rr", "8,280"), ("sc", "4,262"), ("rc", "4,593")]:
        rep(f'<b>{lit}</b>', f'<b>{{{{mix.{k}}}}}</b>')
    rep('aria-label="32,738 usable, 5,053 excluded"', 'aria-label="{{use.aria}}"')
    rep('flex:32738;', 'flex:{{use.u}};'); rep('>32,738 usable</span>', '>{{use.uf}} usable</span>')
    rep('flex:5053;', 'flex:{{use.x}};'); rep('>5,053</span>', '>{{use.xf}}</span>')
    rep('87% of 37,791 listings feed the ranges', '{{use.pct}} of {{kListings}} listings feed the ranges')
    rep('17,129 projects · 29 districts · 26 Nov 2026', '{{kProj}} projects · {{nWithRec}} districts · {{asOfProj}}')
    s = re.sub(r'(<div role="img" aria-label="Column chart of declared completion years"[^>]*>\n?)(<span style="flex:1;height:\d+%;background:#[0-9A-F]+;border-radius:6px 6px 0 0"></span>)+',
               lambda m: m.group(1) + '<sc-for list="{{yrs}}" as="y"><span style="flex:1;height:{{y.h}};background:{{y.c}};border-radius:6px 6px 0 0" title="{{y.t}}"></span></sc-for>', s)
    s = re.sub(r"(<span style=\"flex:1\">'\d\d</span>)+", '<sc-for list="{{yrs}}" as="y"><span style="flex:1">{{y.l}}</span></sc-for>', s)
    rep('Detailed export only: 3,856 of 17,129 projects, 5,069 unit-type lines. Column heights are layout placeholders.', 'Projects by declared completion year, {{yrSpan}} · {{yrN}} of {{kProj}} projects carry a date · {{asOfProj}}')
    rep('font-weight:700">1,822</div>', 'font-weight:700">{{jan.rows}}</div>')
    rep('font-weight:700">436</div>', 'font-weight:700">{{jan.villages}}</div>')
    rep('font-weight:700">4</div><div style="font-size:12px;color:#A9B8C8">districts', 'font-weight:700">{{jan.districts}}</div><div style="font-size:12px;color:#A9B8C8">districts')
    rep('margin-top:6px">27 cities with published ranges</h2>', 'margin-top:6px">{{kCities}} cities with published ranges</h2>')
    rep('>17 more cities →</a>', '>{{moreLabel}}</a>')
    rep('<a href="#cities" style="display:flex;align-items:center;padding:14px;border-radius:12px;background:#FFC857', '<a href="#map" style="display:flex;align-items:center;padding:14px;border-radius:12px;background:#FFC857')
    rep('<a href="City.dc.html" style="display:flex;flex-direction:column;gap:4px;padding:14px;border-radius:12px;border:1px dashed #5B7389', '<a href="{{gift.href}}" style="display:flex;flex-direction:column;gap:4px;padding:14px;border-radius:12px;border:1px dashed #5B7389')
    rep('3 zones · 21 linked projects · no price range yet', '{{gift.line}}')

if board == "City":
    rep('>All {{kAreas}} areas</a>', '>All {{kAreas}} areas</a>{{tabsExtra}}')  # live jump tabs (Bedrooms)
    # cities with only city-level ranges: honest wording, no Ahmedabad-only river, no GIFT City aside off its region
    rep('>City · area-level detail</span>', '>{{eyebrow}}</span>')
    rep('font-weight:600">Tap an area to open it</div>', 'font-weight:600">{{mapTitle}}</div>')
    rep('One square per area. Brighter means more listings behind its ranges.', '{{mapDesc}}')
    s = re.sub(r'(<div style="grid-area:1/7/9/8;[^"]*">.*?SABARMATI</span></div>)', r'<sc-if value="{{river}}">\1</sc-if>', s, count=1)
    rep('margin-top:6px">Areas with the most listings · flat, buy</h2>', 'margin-top:6px">{{rankTitle}}</h2>')
    s = re.sub(r'(<a href="#areas" style="display:flex;flex-direction:column;gap:4px;padding:16px;border-radius:14px;border:1px dashed #5B7389[^>]*>.*?</a>)', r'<sc-if value="{{showGift}}">\1</sc-if>', s, count=1, flags=re.S)
    rep('<a href="State.dc.html" style="color:#C9D4E0;padding:12px 0">Gujarat</a>', '<a href="{{stateHref}}" style="color:#C9D4E0;padding:12px 0">{{stateName}}</a>')
    rep('<span style="color:#fff;padding:12px 0">Ahmedabad</span></nav>', '<span style="color:#fff;padding:12px 0">{{name}}</span></nav>')
    rep('line-height:.95">Ahmedabad</h1>', 'line-height:.95">{{name}}</h1>')
    rep('color:#FFC857">17,683</div>', 'color:#FFC857">{{kUsable}}</div>')
    rep('color:#F6A183">346</div>', 'color:#F6A183">{{kAreaRanges}}</div>')
    rep('area ranges, 56 areas', '{{kAreaRangesLabel}}')
    rep('color:#5EDCCB">4,882</div>', 'color:#5EDCCB">{{kProj}}</div>')
    rep('color:#B9BBFF">79</div>', 'color:#B9BBFF">{{kAreas}}</div>')
    rep('>All 79 areas</a>', '>All {{kAreas}} areas</a>')
    rep('23 areas: no market range yet', '{{kNoRange}} areas: no market range yet')
    rep('79 areas, 56 with market ranges · 26 Nov 2026 · schematic layout, west and east of the river; names and shading are placeholders', '{{mapSrc}}')
    rep('font-weight:700">Bopal</div>', 'font-weight:700">{{sel.name}}</div>')
    rep('color:#5EDCCB">Selected area</span>', 'color:#5EDCCB">{{selEyebrow}}</span>')
    rep('padding:5px 9px">Corroborated</span>', 'padding:5px 9px">{{sel.badge}}</span>')
    rep('<span class="ph">[N]</span> listings</span></div>', '{{sel.n}} listings</span></div>')
    rep('<span class="ph">₹[low]–[high] L</span>', '{{sel.buy}}')
    rep('<span class="ph">₹[low]–[high]K</span>', '{{sel.rent}}')
    rep('<a href="Area.dc.html" style="display:flex;align-items:center;min-height:44px;padding:0 18px;border-radius:12px;background:#FFC857', '<a href="{{sel.href}}" style="display:flex;align-items:center;min-height:44px;padding:0 18px;border-radius:12px;background:#FFC857')
    rep('>Open Bopal →</a>', '>{{sel.open}}</a>')
    rep('What does a home cost in Ahmedabad?', 'What does a home cost in {{name}}?')
    keys = ["selBF", "selBT", "selRF", "selRT", "flatBF", "flatBT", "flatRF", "flatRT", "houseBF", "houseBT", "houseRF", "houseRT", "plotBF", "plotBT", "offF", "offT", "shopF", "shopT"]
    it = iter(keys)
    s, n = re.subn(r'left:\d+%;width:\d+%', lambda m: (lambda k: f"left:{{{{g.{k}.left}}}};width:{{{{g.{k}.width}}}}")(next(it)), s)
    assert n == len(keys), f"City bars: {n}"
    for k in ["flatN", "houseN", "plotN"]:
        s = s.replace('<span class="ph" style="width:56px;text-align:right;border:0">[N]</span>', f'<span style="width:56px;text-align:right;border:0">{{{{g.{k}}}}}</span>', 1)
    rep('Ranges are by property type; bedroom-level ranges are not published yet. Bar positions and type names are layout placeholders · 26 Nov 2026', 'Ranges are by property type; bedroom-level ranges are not published yet. Buy and rent each on their own scale · {{asOf}}')
    s = s.replace('<span class="ph">₹[low]–[high]</span>', '{{psf.carpet}}', 1); s = s.replace('<span class="ph">₹[low]–[high]</span>', '{{psf.super}}', 1)
    rep('Kept apart from residential. Sale and rent shown in separate tables. Bars are layout placeholders.', 'Kept apart from residential. Sale prices on one scale · {{offShopN}}')
    rep('aria-label="Quarterly RBI house price index for Ahmedabad, 17 points, latest provisional"', 'aria-label="{{rbi.aria}}"')
    rep('Which way are Ahmedabad prices moving?', 'Which way are {{name}} prices moving?')
    rep('M0 98 25 96 50 92 75 90 100 86 125 80 150 78 175 72 200 68 225 62 250 60 275 52 300 48 325 42 350 36 375 30 400 24V110H0z', '{{rbi.area}}')
    rep('points="0,98 25,96 50,92 75,90 100,86 125,80 150,78 175,72 200,68 225,62 250,60 275,52 300,48 325,42 350,36 375,30"', 'points="{{rbi.line}}"')
    rep('d="M375 30 400 24"', 'd="{{rbi.prov}}"')
    rep('<span>Jun 2022</span><span>Jun 2024</span>', '<span>{{rbi.x0}}</span><span>{{rbi.x1}}</span>')
    rep('Jun 2026 · provisional</span>', '{{rbi.x2}}</span>')
    rep('Line shape is a layout placeholder.', '{{rbi.note}}')
    rep('color:#FFC857">56 of 79</b>', 'color:#FFC857">{{kAreasRanged}} of {{kAreas}}</b>')
    rep('color:#F6A183">63</b>', 'color:#F6A183">{{kLegacy}}</b>')
    rep('color:#5EDCCB">2,732</b>', 'color:#5EDCCB">{{kLinked}}</b>')
    s = s.replace('<a href="Area.dc.html" style="width:110px;padding:12px 0">{{a.n}}</a>', '<a href="{{a.href}}" style="width:110px;padding:12px 0">{{a.n}}</a>')
    s = s.replace('<span class="ph" style="width:44px;text-align:right;border:0">[N]</span>', '<span style="width:44px;text-align:right;border:0">{{a.v}}</span>')
    rep('<a href="#areas" style="display:flex;flex-direction:column;gap:4px;padding:16px', '<a href="{{gift.href}}" style="display:flex;flex-direction:column;gap:4px;padding:16px')
    rep('3 zones · 21 linked registered projects · no price range yet', '{{gift.line}}')
    rep('Area order, names and bars are layout placeholders. A sponsored row never carries a price bar, so it cannot be read as data.', 'Areas by flat sale listings · thick bar typical band, thin line full range, one scale · {{asOf}}. A sponsored row never carries a price bar, so it cannot be read as data.')

if board == "Area":
    # breadcrumb, hero, badges
    s = re.sub(r'(<a href=")State\.dc\.html("[^>]*>)Gujarat(</a>)', r'\1{{stateHref}}\2{{stateName}}\3', s)
    s = re.sub(r'(<a href=")City\.dc\.html("[^>]*>)Ahmedabad(</a><span[^>]*>›</span><span[^>]*>)Bopal(</span></nav>)', r'\1{{cityHref}}\2{{cityName}}\3{{name}}\4', s)
    rep('>Area · Ahmedabad</span>', '>Area · {{cityName}}</span>')
    rep('line-height:.95">Bopal</h1>', 'line-height:.95">{{name}}</h1>')
    rep('>Corroborated · 2+ sources</span>', '>{{badge}}</span>')
    rep('<span class="ph">[N]</span> listings</span>', '{{nBoth}} listings</span>')
    rep('>Observed 26 Nov 2026</span>', '>Observed {{asOf}}</span>')
    # KPI cards
    s = s.replace('<span class="ph">₹[low]–[high] L</span></div>', '{{kBuy}}</div>', 1)
    rep('<span class="ph">₹[low]–[high]K</span>', '{{kRent}}')
    s = s.replace('Typical band · <span class="ph">[N]</span> asking listings', '{{buyLbl}} · {{nBuy}} asking listings', 1)
    s = s.replace('Typical band · <span class="ph">[N]</span> asking listings', '{{rentLbl}} · {{nRent}} asking listings', 1)
    s = s.replace('<span class="ph">₹[lo]–[hi]</span>', '{{psf.carpet}}', 1); s = s.replace('<span class="ph">₹[lo]–[hi]</span>', '{{psf.super}}', 1)
    rep('<span class="ph">[N]</span> <span', '{{nProj}} <span')
    rep('Linked from the GujRERA register · 2,732 across Ahmedabad areas', 'Linked from the GujRERA register · {{cityProj}} across {{cityName}} areas')
    # types
    rep('What does each property type cost in Bopal?', 'What does each property type cost in {{name}}?')
    for k in ["flatN", "houseN", "plotN"]:
        s = s.replace('<span class="ph" style="width:52px;text-align:right;border:0">[N]</span>', f'<span style="width:52px;text-align:right;border:0">{{{{g.{k}}}}}</span>', 1)
    rep('<div class="r" style="flex-wrap:wrap;color:#A9B8C8;font-weight:500"><span style="width:104px;font-weight:600">Shop</span>', '<sc-for list="{{few}}" as="f"><div class="r" style="flex-wrap:wrap;color:#A9B8C8;font-weight:500"><span style="width:104px;font-weight:600">{{f.label}}</span>')
    rep('so no range is shown.</span></div>', 'so no range is shown.</span></div></sc-for>')
    rep('House or villa has under 20 listings: full range only, labelled indicative. By property type; bedroom-level ranges are not published yet. Bars and type names are layout placeholders · 26 Nov 2026', '{{typesNote}} · {{asOf}}')
    # budget lens (live: the budget-lens API at the slider value)
    rep('How much home does my budget buy in Bopal?', 'How much home does my budget buy in {{name}}?')
    rep('<span class="ph">[lo]–[hi]</span> <span', '{{superLo}}–{{superHi}} <span')
    rep('Likely sizes from asking listings, not a quote. The slider scales the 75 lakh example in a straight line for this mockup.', '{{lensNote}}')
    # live lens controls (typed budget, type switch, area comparison) render right under the note (2026-11-26)
    rep('{{lensNote}}</p>', '{{lensNote}}</p>{{lensExtra}}')
    # trend, supply, older range
    rep('Which way is Ahmedabad moving?', 'Which way is {{cityName}} moving?')
    rep('aria-label="Quarterly RBI house price index for Ahmedabad, latest provisional"', 'aria-label="{{rbi.aria}}"')
    rep('M0 98 25 96 50 92 75 90 100 86 125 80 150 78 175 72 200 68 225 62 250 60 275 52 300 48 325 42 350 36 375 30 400 24V110H0z', '{{rbi.area}}')
    rep('points="0,98 25,96 50,92 75,90 100,86 125,80 150,78 175,72 200,68 225,62 250,60 275,52 300,48 325,42 350,36 375,30"', 'points="{{rbi.line}}"')
    rep('d="M375 30 400 24"', 'd="{{rbi.prov}}"')
    rep('RBI index, city level, Jun 2022 to Jun 2026. Not an area price trend. Line shape is a placeholder.', 'RBI index, city level, {{rbi.range}}. Not an area price trend.')
    rep('When will Bopal projects complete?', 'When will {{name}} projects complete?')
    s = re.sub(r'(<div role="img" aria-label="Column chart of declared completion years"[^>]*>\n?)(<span style="flex:1;height:\d+%;background:#[0-9A-F]+;border-radius:6px 6px 0 0"></span>)+',
               lambda m: m.group(1) + '<sc-for list="{{yrs}}" as="y"><span style="flex:1;height:{{y.h}};background:{{y.c}};border-radius:6px 6px 0 0" title="{{y.t}}"></span></sc-for>', s)
    s = re.sub(r"(<span style=\"flex:1\">'\d\d</span>)+", '<sc-for list="{{yrs}}" as="y"><span style="flex:1">{{y.l}}</span></sc-for>', s)
    rep('No project map: the register has no coordinates. Heights are placeholders.', 'No project map: the register has no coordinates. {{yrN}} dated projects.')
    rep('<span class="ph">₹[low]–[high] L</span>', '{{older.range}}')
    # the whole lead is bound, so a missing date reads "Collection date unavailable." (live Paldi QA 2026-11-26), never "dated date not stated"
    # UNVERIFIED against the reference source (not on this box): rep() asserts each match, so a rebuild fails loudly if it differs
    rep('From an earlier collection, dated <span class="ph">[DATE]</span>.', '{{older.lead}}')
    s, n = re.subn(r"\{\{older\.lead\}\} Shown for context and never merged into today(?:'|&#39;|&apos;|\u2019)s range\.", "{{older.lead}}", s)
    assert n == 1, f"{board}: expected 1 x older-evidence context tail, found {n}"  # the tail now lives in older.lead (r16 Fable)
    rep('font-weight:600">Older sale-price range</div>', 'font-weight:600">{{older.title}}</div>')
    # neighbours: two rows before "here", two after the in-list placement
    row = lambda lst: f'<sc-for list="{{{{{lst}}}}}" as="a"><div class="r" style="min-height:48px;flex-wrap:wrap"><a href="{{{{a.href}}}}" style="width:110px;padding:12px 0">{{{{a.n}}}}</a><span class="bd"><i style="left:{{{{a.l1}}}};width:{{{{a.w1}}}};background:#23807F"></i><b style="left:{{{{a.l2}}}};width:{{{{a.w2}}}};background:#2FC4B5"></b></span><button class="tb" aria-label="{{{{a.cmp}}}}">+</button></div></sc-for>'
    s, k1 = re.subn(r'<div class="r" style="min-height:48px;flex-wrap:wrap"><a href="#"[^>]*>South Bopal</a>.*?</div>\n<div class="r" style="min-height:48px;flex-wrap:wrap"><a href="#"[^>]*>Shela</a>.*?</div>', lambda m: row("nb1"), s, flags=re.S)
    s, k2 = re.subn(r'<div class="r" style="min-height:48px;flex-wrap:wrap"><a href="#"[^>]*>Ghuma</a>.*?</div>\n<div class="r" style="min-height:48px;flex-wrap:wrap"><a href="#"[^>]*>Thaltej</a>.*?</div>', lambda m: row("nb2"), s, flags=re.S)
    assert k1 == 1 and k2 == 1, (k1, k2)
    rep('font-weight:700">Bopal · here</span>', 'font-weight:700">{{name}} · here</span>')
    rep('Nearby in Ahmedabad</span>', 'Nearby in {{cityName}}</span>')
    rep('font-size:14px;font-weight:700">Bopal</span>', 'font-size:14px;font-weight:700">{{name}}</span>')
    rep('<a href="City.dc.html" style="margin-left:auto', '<a href="{{cityHref}}#areas" style="margin-left:auto')
    rep('Each area has its own sample size in the table. Neighbour names and bars are layout placeholders.', '{{nbLabel}} {{cityName}} areas with a flat sale range · thick bar typical band, thin line full range, one scale · {{asOf}}')
    keys = ["heroBF", "heroBT", "heroRF", "heroRT", "flatBF", "flatBT", "flatRF", "flatRT", "houseBF", "houseRF", "plotBF", "plotBT", "olderF", "hereF", "hereT"]
    it = iter(keys)
    s, n = re.subn(r'left:\d+%;width:\d+%', lambda m: (lambda k: f"left:{{{{g.{k}.left}}}};width:{{{{g.{k}.width}}}}")(next(it)), s)
    assert n == len(keys), f"Area bars: {n}"
# --- Main board: {{extra}} (India index cards) moved before the Gujarat deep-data section (it continues the national trend) (2026-11-26, Codex: surface the comparison sooner).
# --- Main board: {{heroExtra}} after the hero KPI tiles (index coverage strip, design critique 2026-11-26).
# --- Theme toggle (2026-11-26): <ThemeToggle /> after </nav> in every board header (boards hide the site chrome).
# --- Status pill (2026-11-26): {{pill}} span rendered only when the pill has text (public mode has none).
# --- State board tab "City map" -> "District map" (2026-11-26): the map is the SoI district choropleth (city dots on top).
# --- India map slot (2026-11-26): the Main board's "Pick a state" tile-map card is wrapped as {{mapCard ?? <tile card>}} and
#     replaced by the Survey of India state choropleth (components/atlas/IndiaChoropleth.tsx), applied by hand to the TSX.
# --- map slot (2026-11-26, Nash: "sliced" heat maps): the City and State boards' tile-map card (the first card in
#     <section id="map">) is replaced by {{mapCard}} (components/atlas/HeatDotMap.tsx), applied by hand to the generated TSX.
# --- extension slot (2026-11-26): live modules added after the reference (unit supply, notices) render here,
#     inside the board and above its footer, so the board itself stays 1:1.
rep("<footer", "{{extra}}<footer")
if board == "City":
    # 2026-11-26 (Nash): the unlabelled "Buy and rent bands by property type" card is replaced by labelled price tiles
    s, k = re.subn(r'<div class="c" style="grid-column:1/-1"><div[^>]*><div><div class="h"[^>]*>Buy and rent bands by property type</div>.*?Buy and rent each on their own scale[^<]*</p></div>', "{{typeTiles}}", s, count=1, flags=re.S)
    assert k == 1, "City: type-bands card not found"
if board == "State":
    # live jump tabs added after the reference (unit filings), right after Land rates (2026-11-26)
    rep('>Land rates</a>', '>Land rates</a>{{tabsExtra}}')
open(out_path, "w").write(s)
left = re.findall(r'\[(?:low|high|N|DATE)\]|class="ph"', s)
print(board, "bound; placeholders left:", len(left))
