/* Screens 1-3: India, Gujarat, Ahmedabad. Real = seed files; Sample = labelled illustration. */
'use strict';
const SP = { // SAMPLE locality asking prices (INR per sqft), trend and evidence. Not real.
  'Bopal': [5200, 6100, '+4% to +8%', 'range'], 'South Bopal': [4700, 5600, '+3% to +7%', 'range'], 'Satellite': [7800, 9400, '+2% to +5%', 'range'],
  'Bodakdev': [9200, 11500, '+3% to +6%', 'range'], 'Thaltej': [7000, 8600, '+3% to +7%', 'range'], 'Shela': [4600, 5800, '+5% to +10%', 'weak'],
  'Ambli': [6200, 7600, '+4% to +8%', 'weak'], 'Gota': [3900, 4700, '+2% to +6%', 'range'], 'Chandkheda': [3600, 4500, '+1% to +5%', 'weak']
};
const SAMPLE_CITY_PRICE = { Ahmedabad: [5400, 7200], Gandhinagar: [4600, 6100], Surat: [4800, 6600], Vadodara: [4100, 5600], Rajkot: [3600, 5000] };
const evOf = n => n === 'Bopal' ? state.evidence : (SP[n] ? SP[n][3] : 'tracking');
const evTag = e => e === 'range' ? '<span class="tag">Range, medium evidence</span>' : e === 'weak' ? '<span class="tag weak">Weak evidence</span>' : '<span class="tag">Tracking this area</span>';
const priceCell = n => { const e = evOf(n); return e === 'tracking' || !SP[n] ? 'Tracking this area' : `₹${inr(SP[n][0])} to ${inr(SP[n][1])}`; };
const PIPE_NOTE = 'Pipeline = projects whose GujRERA declared completion date (completion_date) is on or after 1 Dec 2026, as of 24 Nov 2026. A declared date does not show that a project is under construction. These are project counts, not units.';
const distCenter = name => { const f = GEO_DIST.features.find(f => f.properties.district === name); if (!f) return null; const b = bboxOf({ features: [f] }); return [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]; };
const NH = n => D.nhb.find(x => x.city === n);
const layerSeg = (cur, items) => `<div class="seg" role="radiogroup" aria-label="Map layer">${items.map(i => `<button type="button" role="radio" aria-checked="${cur === i[0]}" data-layer="${i[0]}">${i[1]}</button>`).join('')}</div>`;
const pageHead = (crumbs, h1) => `<nav class="crumbs" aria-label="Breadcrumb">${crumbs}</nav><h1>${h1}</h1>`;
const ribbon = (a, b, c) => `<div class="ribbon" role="group" aria-label="Three key metrics">${[a, b, c].map(m => `<div class="metric ${m.cls || ''}"><div class="k">${m.k}</div><div class="v">${m.v}</div><div class="n">${m.n}</div></div>`).join('')}</div>`;

/* ---------- 1. India ---------- */
function screenIndia() {
  const S = { layer: 'growth', src: 'rbi' };
  const pos = D.rbi.filter(c => c.yoy > 0).length, ahd = D.rbi.find(c => c.city === 'Ahmedabad');
  const draw = () => {
    const v = $('#view');
    const cities = S.src === 'rbi' ? D.rbi.map(c => ({ name: c.city, lat: c.lat, lng: c.lng, v: c.yoy })) : D.nhb.map(c => ({ name: c.city, lat: c.lat, lng: c.lng, v: c.yoy }));
    const ranked = [...cities].sort((a, b) => b.v - a.v);
    const srcNote = S.src === 'rbi' ? `RBI house price index (registered transactions), ${esc(fmtQ(D.rbiLatest))} against ${esc(fmtQ(D.rbiPrev))}, % change, index points. The latest quarter is provisional.` : 'NHB RESIDEX (lender valuations, four-quarter moving average), Jan-Mar 2025 against Jan-Mar 2024, % change, index points.';
    let side = '';
    if (S.layer === 'growth') side = `<h2>City ranking</h2><p class="sub">${srcNote} ${REAL}</p>${rankList(ranked, '% change', x => pct(x.v ?? x))}`;
    if (S.layer === 'price') side = `<h2>Asking price, ₹ per sqft</h2><div class="empty"><strong>Tracking.</strong> No city has a published asking-price range yet. A figure appears only when at least 3 source families agree (see the blend rules). The hollow rings on the map are ${SAMPLE} illustrations.</div><ol class="rank" style="margin-top:12px">${Object.entries(SAMPLE_CITY_PRICE).map(([n, r], i) => `<li><span class="no">${i + 1}</span><span>${esc(n)} ${SAMPLE}</span><span class="val">₹${inr(r[0])} to ${inr(r[1])}</span></li>`).join('')}</ol>`;
    if (S.layer === 'supply') { const gd = [...D.dist].sort((a, b) => b.pipeline - a.pipeline).slice(0, 10).map(d => ({ name: d.district, v: d.pipeline, note: `of ${inr(d.total)} registered` })); side = `<h2>Projects with a future declared completion, Gujarat only</h2><p class="sub">GujRERA register export, ${esc(D.asof)}. ${PIPE_NOTE} Other states are not yet measured. ${REAL}</p>${rankList(gd, 'projects', x => inr(x.v ?? x) + ' projects')}`; }
    v.innerHTML = `${pageHead('<span>India</span>', 'India')}
    <p class="headline">Registered-transaction prices rose in ${pos} of ${D.rbi.length} measured cities over the year ${RBI_TAG}</p>
    <p class="sub">${esc(ahd.city)} is ${pct(ahd.yoy)} on the same measure. This is an index of registered deals, not a price per sqft, and states without a measured city stay grey.</p>
    ${ribbon({ k: 'Price level (₹ per sqft)', v: 'Tracking', n: 'No asking-price range is published yet', cls: '' }, { k: 'Direction, all India (RBI index)', v: pct(D.rbiAll.yoy), n: `${RBI_TAG}. Index ${D.rbiAll.now}, base 2022-23 = 100 ${REAL}` }, { k: 'Registered projects (GujRERA count, not units)', v: inr(D.rows), n: 'Gujarat only; other states not yet measured ' })}
    <div class="toolbar">${layerSeg(S.layer, [['growth', 'Index growth (%)'], ['price', 'Price level (₹/sqft)'], ['supply', 'Projects (GujRERA count)']])}
    ${S.layer === 'growth' ? `<div class="seg" role="radiogroup" aria-label="Index source"><button type="button" role="radio" aria-checked="${S.src === 'rbi'}" data-src="rbi">RBI, 18 cities</button><button type="button" role="radio" aria-checked="${S.src === 'nhb'}" data-src="nhb">NHB, 50 cities</button></div>` : ''}</div>
    <div class="split wide"><div><div class="mapbox"><div class="map" id="map" role="group" aria-label="Map of India with observed city points. The ranking list is the text alternative."></div>${attribHTML('State outlines: open district data')}</div>
    ${S.layer === 'growth' ? legendHTML('Index growth', '% change over the year', GBINS.map(b => b[2]), coverageLegend) : S.layer === 'supply' ? legendHTML('Future declared completion (project count)', 'registered projects (circle area)', ['Larger circle = more projects'], coverageLegend) : legendHTML('Asking price (sample)', '₹ per sqft; hollow ring = sample', ['Sample only'], coverageLegend)}</div>
    <div class="card" id="side">${side}</div></div>
    <p class="sub" style="margin-top:16px">Rule: a state is coloured only when a published state-level metric exists. None does yet, so no state is coloured. Growth is shown as observed city points, never as a state rate.</p>`;
    $$('[data-layer]', v).forEach(b => b.onclick = () => { S.layer = b.dataset.layer; teardown(); draw(); });
    $$('[data-src]', v).forEach(b => b.onclick = () => { S.src = b.dataset.src; teardown(); draw(); });
    const m = newMap($('#map'), { center: [80.5, 22.5], zoom: window.innerWidth < 700 ? 2.6 : 3.55 }); if (!m) return;
    state.map = m;
    whenReady(m, () => {
      if (!m.hasImage('hatch')) m.addImage('hatch', hatchImage(), { pixelRatio: 1 });
      m.addSource('states', { type: 'geojson', data: GEO_STATES });
      m.addLayer({ id: 'st-hatch', type: 'fill', source: 'states', filter: ['!=', ['get', 'name'], 'Gujarat'], paint: { 'fill-pattern': 'hatch' } });
      m.addLayer({ id: 'st-guj', type: 'fill', source: 'states', filter: ['==', ['get', 'name'], 'Gujarat'], paint: { 'fill-color': css('--surface2') } });
      m.addLayer({ id: 'st-line', type: 'line', source: 'states', paint: { 'line-color': css('--ink2'), 'line-width': 0.6 } });
      m.addLayer({ id: 'st-gline', type: 'line', source: 'states', filter: ['==', ['get', 'name'], 'Gujarat'], paint: { 'line-color': css('--accent'), 'line-width': 2 } });
      let feats = [], hollow = false;
      if (S.layer === 'growth') feats = cities.map(c => ({ type: 'Feature', properties: { name: c.name, tip: `${c.name}: ${pct(c.v)} ${S.src === 'rbi' ? RBI_TAG : NHB_TAG}`, col: scaleColor(gbin(c.v)), r: 7 }, geometry: { type: 'Point', coordinates: [c.lng, c.lat] } }));
      if (S.layer === 'price') { hollow = true; feats = Object.keys(SAMPLE_CITY_PRICE).map(n => { const c = NH(n); return { type: 'Feature', properties: { name: n, tip: `${n}: sample range`, col: css('--sample'), r: 8 }, geometry: { type: 'Point', coordinates: [c.lng, c.lat] } }; }); }
      if (S.layer === 'supply') feats = D.dist.map(d => ({ d, c: distCenter(d.district) })).filter(x => x.c).map(x => ({ type: 'Feature', properties: { name: x.d.district, tip: `${x.d.district}: ${inr(x.d.pipeline)} projects list a future declared completion`, col: css('--s4'), r: Math.max(3, Math.sqrt(x.d.pipeline) / 2.2) }, geometry: { type: 'Point', coordinates: x.c } }));
      m.addSource('pts', { type: 'geojson', data: { type: 'FeatureCollection', features: feats } });
      m.addLayer({ id: 'pts', type: 'circle', source: 'pts', paint: { 'circle-radius': ['get', 'r'], 'circle-color': hollow ? 'rgba(0,0,0,0)' : ['get', 'col'], 'circle-stroke-color': hollow ? ['get', 'col'] : css('--surface'), 'circle-stroke-width': hollow ? 2.5 : 1.5, 'circle-opacity': 0.92 } });
      m.on('click', 'pts', e => popup(m, e.lngLat, esc(e.features[0].properties.tip)));
      m.on('mouseenter', 'pts', () => m.getCanvas().style.cursor = 'pointer'); m.on('mouseleave', 'pts', () => m.getCanvas().style.cursor = '');
      state.pts = feats; m.getContainer().dataset.ready = '1';
    });
    bindPicks($('#side'), name => { const f = (state.pts || []).find(f => f.properties.name === name); if (f && state.map) { state.map.flyTo({ center: f.geometry.coordinates, zoom: 5 }); popup(state.map, f.geometry.coordinates, esc(f.properties.tip)); } else if (name) { toast('Gujarat is the only state with deep data in the prototype.'); } });
  };
  const teardown = () => { state.cleanup.forEach(f => { try { f(); } catch (e) {} }); state.cleanup = []; };
  draw();
}

/* ---------- 2. Gujarat ---------- */
function screenGujarat() {
  const S = { layer: 'pipeline' };
  const tot = D.dist.reduce((a, d) => a + d.pipeline, 0), top = [...D.dist].sort((a, b) => b.pipeline - a.pipeline)[0];
  const BIN = [0, 50, 200, 500, 1000], bi = n => BIN.reduce((r, t, i) => n >= t ? i : r, 0), BL = ['Under 50', '50 to 199', '200 to 499', '500 to 999', '1,000 and above'];
  const ahdN = NH('Ahmedabad');
  const draw = () => {
    const v = $('#view'), gc = ['Ahmedabad', 'Gandhinagar', 'Rajkot', 'Surat', 'Vadodara'].map(n => NH(n));
    let side = '';
    if (S.layer === 'pipeline') side = `<h2>Future declared completion, by district</h2><p class="sub">${PIPE_NOTE} ${REAL}</p>${rankList([...D.dist].sort((a, b) => b.pipeline - a.pipeline).map(d => ({ name: d.district, v: d.pipeline, note: `of ${inr(d.total)} registered` })), 'projects', x => inr(x.v ?? x))}`;
    if (S.layer === 'growth') side = `<h2>City ranking, index growth</h2><p class="sub">NHB RESIDEX lender-valuation index, Jan-Mar 2025 against 2024, % change. ${REAL}</p>${rankList([...gc].sort((a, b) => b.yoy - a.yoy).map(c => ({ name: c.city, v: c.yoy })), '% change', x => pct(x.v ?? x))}<p class="sub" style="margin-top:10px">RBI registered-transaction index, Ahmedabad: ${pct(D.rbi.find(c => c.city === 'Ahmedabad').yoy)} over the year ${RBI_TAG}.</p>`;
    if (S.layer === 'price') side = `<h2>Asking price, ₹ per sqft</h2><div class="empty"><strong>Tracking.</strong> No Gujarat city has a published asking-price range yet. The rings are ${SAMPLE}.</div><ol class="rank" style="margin-top:12px">${Object.entries(SAMPLE_CITY_PRICE).map(([n, r], i) => `<li><span class="no">${i + 1}</span><span>${esc(n)} ${SAMPLE}</span><span class="val">₹${inr(r[0])} to ${inr(r[1])}</span></li>`).join('')}</ol>`;
    const leg = S.layer === 'pipeline' ? legendHTML('Future declared completion, by district', 'projects (GujRERA count, not units)', BL, '<div class="row" style="margin-top:6px"><span><i class="sw hatch"></i>No registered project in the export</span></div>') : S.layer === 'growth' ? legendHTML('Index growth, city points', '% change over the year', GBINS.map(b => b[2]), '<div class="row" style="margin-top:6px"><span><i class="sw" style="background:var(--surface2)"></i>Districts are not coloured on this layer</span></div>') : legendHTML('Asking price (sample)', '₹ per sqft; hollow ring = sample', ['Sample only']);
    v.innerHTML = `${pageHead('<a href="#/">India</a> / <span>Gujarat</span>', 'Gujarat')}
    <p class="headline">${esc(top.district)} has ${inr(top.pipeline)} of the ${inr(tot)} Gujarat projects that list a future declared completion date (GujRERA, as of 24 Nov 2026)</p>
    <p class="sub">Counted from the GujRERA register export of ${esc(D.asof)}. ${PIPE_NOTE}</p>
    ${ribbon({ k: 'Price level (₹ per sqft)', v: 'Tracking', n: 'No asking-price range is published yet' }, { k: 'Direction, Ahmedabad (NHB index)', v: pct(ahdN.yoy), n: 'Lender valuations, Jan-Mar 2025 ' + '' }, { k: 'Future declared completion (project count)', v: inr(tot), n: `list a future declared completion, of ${inr(D.rows)} registered (GujRERA, not units)` })}
    <div class="toolbar">${layerSeg(S.layer, [['pipeline', 'Projects (GujRERA count)'], ['growth', 'Index growth (%)'], ['price', 'Price level (₹/sqft)']])}</div>
    <div class="split wide"><div><div class="mapbox"><div class="map" id="map" role="group" aria-label="Map of Gujarat districts. The ranking list is the text alternative."></div>${attribHTML('District outlines: open data')}</div>${leg}</div>
    <div class="card" id="side">${side}</div></div>
    <div style="margin-top:16px"><a class="btn" href="#/gujarat/ahmedabad">Open Ahmedabad</a></div>`;
    $$('[data-layer]', v).forEach(b => b.onclick = () => { S.layer = b.dataset.layer; teardown(); draw(); });
    const b = bboxOf(GEO_DIST); const m = newMap($('#map'), { center: [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], zoom: window.innerWidth < 700 ? 5.2 : 6.1 }); if (!m) return; state.map = m;
    whenReady(m, () => {
      if (!m.hasImage('hatch')) m.addImage('hatch', hatchImage(), { pixelRatio: 1 });
      const byName = Object.fromEntries(D.dist.map(d => [d.district, d]));
      const fc = { type: 'FeatureCollection', features: GEO_DIST.features.filter(f => f.properties.district).map(f => { const d = byName[f.properties.district]; return { ...f, properties: { ...f.properties, has: d ? 1 : 0, col: d ? scaleColor(bi(d.pipeline)) : '#000', tip: `${f.properties.district}: ${d ? inr(d.pipeline) + ' with a future declared completion, of ' + inr(d.total) + ' registered' : 'no records in this export (coverage unknown)'}` } }; }) };
      m.addSource('d', { type: 'geojson', data: fc });
      if (S.layer === 'pipeline') {
        m.addLayer({ id: 'd-h', type: 'fill', source: 'd', filter: ['==', ['get', 'has'], 0], paint: { 'fill-pattern': 'hatch' } });
        m.addLayer({ id: 'd-f', type: 'fill', source: 'd', filter: ['==', ['get', 'has'], 1], paint: { 'fill-color': ['get', 'col'] } });
      } else m.addLayer({ id: 'd-f', type: 'fill', source: 'd', paint: { 'fill-color': css('--surface2') } });
      m.addLayer({ id: 'd-l', type: 'line', source: 'd', paint: { 'line-color': css('--ink2'), 'line-width': 0.6 } });
      m.on('click', 'd-f', e => popup(m, e.lngLat, esc(e.features[0].properties.tip)));
      const hollow = S.layer === 'price'; let feats = [];
      if (S.layer === 'growth') feats = gc.map(c => ({ type: 'Feature', properties: { name: c.city, tip: `${c.city}: ${pct(c.yoy)} ${NHB_TAG}`, col: scaleColor(gbin(c.yoy)) }, geometry: { type: 'Point', coordinates: [c.lng, c.lat] } }));
      if (S.layer === 'price') feats = Object.keys(SAMPLE_CITY_PRICE).map(n => { const c = NH(n); return { type: 'Feature', properties: { name: n, tip: `${n}: sample range`, col: css('--sample') }, geometry: { type: 'Point', coordinates: [c.lng, c.lat] } }; });
      m.addSource('pts', { type: 'geojson', data: { type: 'FeatureCollection', features: feats } });
      m.addLayer({ id: 'pts', type: 'circle', source: 'pts', paint: { 'circle-radius': 9, 'circle-color': hollow ? 'rgba(0,0,0,0)' : ['get', 'col'], 'circle-stroke-color': hollow ? ['get', 'col'] : css('--surface'), 'circle-stroke-width': hollow ? 2.5 : 2 } });
      m.on('click', 'pts', e => popup(m, e.lngLat, esc(e.features[0].properties.tip)));
      state.pts = feats; m.getContainer().dataset.ready = '1';
    });
    bindPicks($('#side'), name => { const f = (state.pts || []).find(f => f.properties.name === name); if (f) { state.map.flyTo({ center: f.geometry.coordinates, zoom: 7 }); popup(state.map, f.geometry.coordinates, esc(f.properties.tip)); } else { const c = distCenter(name); if (c) { state.map.flyTo({ center: c, zoom: 7 }); popup(state.map, c, esc(name)); } } });
  };
  const teardown = () => { state.cleanup.forEach(f => { try { f(); } catch (e) {} }); state.cleanup = []; };
  draw();
}

/* ---------- 3. Ahmedabad ---------- */
function screenAhmedabad() {
  const S = { q: '', sort: 'projects', dir: -1, view: 'map' };
  const rbiA = D.rbi.find(c => c.city === 'Ahmedabad'), nA = NH('Ahmedabad'), topLoc = [...D.loc].sort((a, b) => b.projects - a.projects)[0];
  const BINS = [0, 40, 80, 120, 200], bi = n => BINS.reduce((r, t, i) => n >= t ? i : r, 0);
  const rows = () => {
    let r = D.loc.filter(l => l.name.toLowerCase().includes(S.q.toLowerCase()));
    const key = { name: l => l.name, projects: l => l.projects, pipeline: l => l.pipeline, price: l => evOf(l.name) === 'tracking' || !SP[l.name] ? -1 : SP[l.name][0] }[S.sort];
    return r.sort((a, b) => { const x = key(a), y = key(b); return (x > y ? 1 : x < y ? -1 : 0) * S.dir; });
  };
  const listHTML = () => `<div class="scroller"><div class="tablewrap"><table><caption class="sr" style="position:absolute;left:-999px">Localities. Counts are real; prices and trends are sample.</caption><thead><tr>
    <th scope="col" aria-sort="${S.sort === 'name' ? (S.dir > 0 ? 'ascending' : 'descending') : 'none'}"><button data-sort="name">Locality</button></th>
    <th scope="col" class="num" aria-sort="${S.sort === 'projects' ? (S.dir > 0 ? 'ascending' : 'descending') : 'none'}"><button data-sort="projects">Projects ${REAL}</button></th>
    <th scope="col" class="num" aria-sort="${S.sort === 'pipeline' ? (S.dir > 0 ? 'ascending' : 'descending') : 'none'}"><button data-sort="pipeline">Future completion ${REAL}</button></th>
    <th scope="col" class="num" aria-sort="${S.sort === 'price' ? (S.dir > 0 ? 'ascending' : 'descending') : 'none'}"><button data-sort="price">₹/sqft ${SAMPLE}</button></th>
    <th scope="col">Trend ${SAMPLE}</th><th scope="col">Evidence</th><th scope="col">Compare</th></tr></thead><tbody>
    ${rows().map(l => `<tr><th scope="row" style="font-weight:600"><button class="link" style="background:none;border:0;padding:0;color:var(--accent);cursor:pointer;text-decoration:underline;min-height:32px" data-open="${esc(l.name)}">${esc(l.name)}</button></th><td class="num">${inr(l.projects)}</td><td class="num">${inr(l.pipeline)}</td><td class="num">${esc(priceCell(l.name))}</td><td>${evOf(l.name) === 'tracking' ? '-' : esc(SP[l.name][2])}</td><td>${evTag(evOf(l.name))}</td>
    <td><label class="check" style="margin:0"><input type="checkbox" data-cmp="${esc(l.name)}" ${state.cmp.includes(l.name) ? 'checked' : ''} aria-label="Compare ${esc(l.name)}"><span class="sr" style="position:absolute;left:-999px">Compare</span></label></td></tr>`).join('') || '<tr><td colspan="7"><div class="empty">No locality matches that search.</div></td></tr>'}
    </tbody></table></div></div>`;
  const v = $('#view');
  v.innerHTML = `${pageHead('<a href="#/">India</a> / <a href="#/gujarat">Gujarat</a> / <span>Ahmedabad</span>', 'Ahmedabad')}
  <p class="headline">Ahmedabad registered-transaction prices are ${pct(rbiA.yoy)} over the year; ${esc(topLoc.name)} has the most registered projects</p>
  <p class="sub">Each count is projects whose GujRERA address names this locality, matching the longest name first (South Bopal before Bopal). A project is counted in one locality only; ${inr(D.reviewTotal)} Ahmedabad projects name two or more and sit in a needs-review bucket, and ${inr(D.unassigned)} name none of these localities. Locality prices and trends are ${SAMPLE}.</p>
  ${ribbon({ k: 'Price level (₹ per sqft)', v: 'Tracking', n: 'City range opens once 3 source families agree' }, { k: 'Direction (RBI, registered deals) ' + RBI_TAG, v: pct(rbiA.yoy), n: `${esc(fmtQ(D.rbiLatest))} against ${esc(fmtQ(D.rbiPrev))}. NHB: ${pct(nA.yoy)} ${NHB_TAG}` }, { k: 'Registered projects (GujRERA count, not units)', v: inr(D.ahdTotal), n: 'District of Ahmedabad, GujRERA export' })}
  <div class="toolbar"><div class="field" style="margin:0;flex:1 1 220px;max-width:320px"><label for="locq">Search localities</label><input id="locq" type="search" placeholder="Type a locality" value="${esc(S.q)}"></div>
  <div class="seg only-narrow" role="group" aria-label="View"><button type="button" aria-pressed="true" data-view="map">Map</button><button type="button" aria-pressed="false" data-view="list">List</button></div></div>
  <div class="split equal" id="eq"><div id="mapcol"><div class="mapbox"><div class="map" id="map" role="group" aria-label="Locality map. Each locality is a button; the list is an equal alternative."></div>${attribHTML('Locality positions are approximate')}</div>
  ${legendHTML('Registered projects whose GujRERA address names the locality', 'projects (real). Not a price.', ['Under 40', '40 to 79', '80 to 119', '120 to 199', '200 and above'])}</div>
  <div id="listcol"><h2 class="only-wide" style="margin-bottom:8px">Localities</h2><div id="list">${listHTML()}</div></div></div>`;
  const wire = () => {
    $$('[data-sort]', v).forEach(b => b.onclick = () => { S.dir = S.sort === b.dataset.sort ? -S.dir : -1; S.sort = b.dataset.sort; $('#list').innerHTML = listHTML(); wire(); });
    $$('[data-cmp]', v).forEach(c => c.onchange = () => { toggleCmp(c.dataset.cmp); c.checked = state.cmp.includes(c.dataset.cmp); });
    $$('[data-open]', v).forEach(b => b.onclick = () => { if (b.dataset.open === 'Bopal') location.hash = '#/gujarat/ahmedabad/bopal'; else toast(b.dataset.open + ' page is not built in this prototype. Bopal is the worked example.'); });
  };
  wire();
  $('#locq').oninput = e => { S.q = e.target.value; $('#list').innerHTML = listHTML(); wire(); const vis = new Set(rows().map(r => r.name)); (state.markers || []).forEach(mk => mk.el.style.display = vis.has(mk.name) ? '' : 'none'); };
  $$('[data-view]', v).forEach(b => b.onclick = () => { S.view = b.dataset.view; $$('[data-view]', v).forEach(x => x.setAttribute('aria-pressed', x === b)); if (window.innerWidth < 1024) { $('#mapcol').style.display = S.view === 'map' ? '' : 'none'; $('#listcol').style.display = S.view === 'list' ? '' : 'none'; state.map && state.map.resize(); } });
  const apply = () => { if (window.innerWidth >= 1024) { $('#mapcol').style.display = ''; $('#listcol').style.display = ''; } else { $('#mapcol').style.display = S.view === 'map' ? '' : 'none'; $('#listcol').style.display = S.view === 'list' ? '' : 'none'; } state.map && state.map.resize(); };
  window.addEventListener('resize', apply); state.cleanup.push(() => window.removeEventListener('resize', apply)); apply();
  const m = newMap($('#map'), { osm: true, center: [72.55, 23.04], zoom: window.innerWidth < 700 ? 10.2 : 10.6 }); if (!m) return; state.map = m; state.markers = [];
  whenReady(m, () => {
    D.loc.forEach(l => {
      const el = document.createElement('button'); el.className = 'pin'; el.type = 'button'; el.textContent = l.projects; el.style.background = scaleColor(bi(l.projects));
      el.style.color = bi(l.projects) >= 2 ? (document.documentElement.dataset.theme === 'dark' && bi(l.projects) >= 3 ? '#06201d' : '#fff') : '#06201d';
      el.setAttribute('aria-label', `${l.name}: ${l.projects} projects whose GujRERA address names this locality`);
      el.onclick = () => popup(m, [l.lng, l.lat], `<strong>${esc(l.name)}</strong><br>${l.projects} projects whose GujRERA address names it, ${l.pipeline} list a future declared completion; ${l.review} more need review<br>${esc(priceCell(l.name))} ${SP[l.name] ? '(sample)' : ''}`);
      new maplibregl.Marker({ element: el }).setLngLat([l.lng, l.lat]).addTo(m); state.markers.push({ name: l.name, el });
    });
    m.getContainer().dataset.ready = '1';
  });
}

/* ---------- compare tray ---------- */
function toggleCmp(n) {
  if (state.cmp.includes(n)) state.cmp = state.cmp.filter(x => x !== n); else if (state.cmp.length >= 3) { toast('The compare tray holds up to 3 areas.'); } else state.cmp = [...state.cmp, n];
  renderTray(); $$('[data-cmp]').forEach(c => c.checked = state.cmp.includes(c.dataset.cmp));
}
function renderTray() {
  const t = $('#tray'); if (!state.cmp.length) { t.innerHTML = ''; return; }
  const loc = n => D.loc.find(l => l.name === n);
  t.innerHTML = `<section class="cmp" aria-label="Compare tray"><div class="wrap"><div style="display:flex;justify-content:space-between;gap:8px;align-items:center;margin-bottom:6px"><strong>Compare (${state.cmp.length} of 3)</strong><span>${state.cmp.length >= 2 ? '<a class="btn" href="#/gujarat/ahmedabad/bopal?budget=1">Budget lens</a>' : ''} <button class="btn ghost" id="cmpclear" type="button">Clear</button></span></div>
  <div class="cmpgrid">${state.cmp.map(n => { const l = loc(n); return `<div><strong>${esc(n)}</strong> <button type="button" class="iconbtn" style="min-height:32px;min-width:32px" data-rm="${esc(n)}" aria-label="Remove ${esc(n)}">&times;</button>
  <dl class="kv"><dt>Price</dt><dd>${esc(priceCell(n))} ${SP[n] ? SAMPLE : ''}</dd><dt>Trend</dt><dd>${evOf(n) === 'tracking' ? '-' : esc(SP[n][2])} ${evTag(evOf(n))}</dd><dt>Projects</dt><dd>${l.projects} whose GujRERA address names this locality ${REAL}</dd><dt>RERA</dt><dd>${l.pipeline} with a future declared completion ${REAL}</dd><dt>Last change</dt><dd>${SAMPLE} 2 new projects this week</dd></dl></div>`; }).join('')}</div></div></section>`;
  $('#cmpclear').onclick = () => { state.cmp = []; renderTray(); $$('[data-cmp]').forEach(c => c.checked = false); };
  $$('[data-rm]', t).forEach(b => b.onclick = () => toggleCmp(b.dataset.rm));
}
