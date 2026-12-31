/* Realty Atlas prototype core: router, helpers, map + chart builders. No build step. */
'use strict';
/* Basemap tiles: single config point. OSM is the demo default; swap for a licensed/self-hosted tile URL in production.
   Keep the visible OpenStreetMap attribution wherever OSM data is shown. */
const TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const TILE_TIMEOUT_MS = 8000;
const D = window.DATA;
/* RBI quarter labels keep the provisional marker everywhere: 'Q1.2026-27p' -> 'Q1 FY2026\u201327 (provisional)'. */
const fmtQ = q => { const p = /p$/.test(q); const m = q.replace(/p$/, '').match(/^Q(\d)\.(\d{4})-(\d{2})$/); const base = m ? `Q${m[1]} FY${m[2]}\u2013${m[3]}` : q; return base + (p ? ' (provisional)' : ''); };
const RBI_TAG = `(RBI, ${fmtQ(D.rbiLatest).replace(' (provisional)', ', provisional')})`;
const NHB_TAG = '(NHB RESIDEX, Jan\u2013Mar 2025)';
const RBI_SRC = 'Source: RBI DBIE House Price Index (registered transactions), base 2022-23 = 100, read 2026-11-24.';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const SAMPLE = '<span class="tag sample" title="Illustrative, not real data">Sample</span>';
const REAL = '<span class="tag real" title="From the seed files">Real</span>';
const state = { evidence: 'range', cmp: [], route: '', cleanup: [] };

/* ---------- formatting ---------- */
function inr(n) { // Indian digit grouping
  const s = String(Math.round(n)); if (s.length <= 3) return s;
  return s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',') + ',' + s.slice(-3);
}
function money(n) { return n >= 1e7 ? '₹' + (n / 1e7).toFixed(2).replace(/\.?0+$/, '') + ' Cr' : '₹' + (n / 1e5).toFixed(n >= 1e6 ? 1 : 2).replace(/\.?0+$/, '') + ' L'; }
const pct = v => (v > 0 ? '+' : '') + v.toFixed(1) + '%';
const dmy = s => { const [d, m, y] = s.split('/'); return new Date(+y, +m - 1, +d).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }); };
const slug = s => s.toLowerCase().replace(/[^a-z0-9]+/g, '-');

/* ---------- growth bins (index growth layer only) ---------- */
const GBINS = [[-99, 0, 'Below 0%'], [0, 5, '0 to 5%'], [5, 10, '5 to 10%'], [10, 20, '10 to 20%'], [20, 999, '20% and above']];
const gbin = v => GBINS.findIndex(b => v >= b[0] && v < b[1]);
const SCALE = ['--s1', '--s2', '--s3', '--s4', '--s5'];
const scaleColor = i => css(SCALE[Math.max(0, Math.min(4, i))]);
function legendHTML(title, unit, labels, extra = '') {
  return `<div class="legend" role="group" aria-label="Map legend"><div class="row"><strong>${esc(title)}</strong><span>unit: ${esc(unit)}</span></div>
  <div class="row" style="margin-top:6px">${labels.map((l, i) => `<span><i class="sw ${'s' + (i + 1)}"></i>${esc(l)}</span>`).join('')}</div>${extra}</div>`;
}
const coverageLegend = `<div class="row" style="margin-top:6px"><span><i class="sw hatch"></i>Not yet measured</span><span><i class="sw" style="background:var(--surface2)"></i>Deep data available (coverage, not a value)</span></div>`;

/* ---------- maps ---------- */
function hatchImage() {
  const c = document.createElement('canvas'); c.width = c.height = 8; const x = c.getContext('2d');
  x.fillStyle = css('--nomap'); x.fillRect(0, 0, 8, 8); x.strokeStyle = css('--hatch'); x.lineWidth = 1.2;
  x.beginPath(); x.moveTo(-1, 9); x.lineTo(9, -1); x.moveTo(-1, 1); x.lineTo(1, -1); x.moveTo(7, 9); x.lineTo(9, 7); x.stroke();
  return x.getImageData(0, 0, 8, 8);
}
function bboxOf(fc) {
  let b = [999, 999, -999, -999];
  const walk = a => typeof a[0] === 'number' ? (b = [Math.min(b[0], a[0]), Math.min(b[1], a[1]), Math.max(b[2], a[0]), Math.max(b[3], a[1])]) : a.forEach(walk);
  fc.features.forEach(f => walk(f.geometry.coordinates)); return b;
}
function newMap(el, opts = {}) {
  if (!window.maplibregl) { el.innerHTML = '<div class="empty" style="margin:12px">Map library unavailable offline. The ranking list carries the same data.</div>'; return null; }
  const style = { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': css('--nomap') } }] };
  if (opts.osm) {
    style.sources.osm = { type: 'raster', tiles: [TILE_URL], tileSize: 256, maxzoom: 19, attribution: '© OpenStreetMap contributors' };
    style.layers.push({ id: 'osm', type: 'raster', source: 'osm', paint: { 'raster-opacity': document.documentElement.dataset.theme === 'dark' || css('color-scheme') === 'dark' ? 0.55 : 0.9, 'raster-brightness-max': document.documentElement.dataset.theme === 'dark' ? 0.45 : 1, 'raster-saturation': -0.4 } });
  }
  const m = new maplibregl.Map({ container: el, style, center: opts.center || [79, 22], zoom: opts.zoom || 3.4, attributionControl: false, dragRotate: false, cooperativeGestures: true, fadeDuration: 0, canvasContextAttributes: { preserveDrawingBuffer: true } });
  m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left');
  m.touchZoomRotate.disableRotation();
  m.on('load', () => { try { m.addImage('hatch', hatchImage(), { pixelRatio: 1 }); } catch (e) {} });
  if (opts.osm) guardTiles(m, el);
  state.cleanup.push(() => m.remove());
  return m;
}
/* Failed-tile fallback: on tile error or timeout the map area says "Map unavailable"; lists and tables stay fully usable. */
function guardTiles(m, el) {
  let ok = false, down = false;
  const fail = () => { if (ok || down) return; down = true; const d = document.createElement('div'); d.className = 'mapdown'; d.setAttribute('role', 'status'); d.innerHTML = '<strong>Map unavailable</strong><span>The list beside it has the same localities and stays usable.</span>'; el.parentElement.append(d); };
  m.on('sourcedata', e => { if (e.sourceId === 'osm' && e.tile) ok = true; });
  m.on('error', e => { if (e && e.sourceId === 'osm') fail(); });
  const t = setTimeout(() => { if (!ok) fail(); }, TILE_TIMEOUT_MS);
  state.cleanup.push(() => clearTimeout(t));
}
function whenReady(m, fn) { if (!m) return; m.loaded() || m.isStyleLoaded() ? fn() : m.once('load', fn); }
const attribHTML = extra => `<div class="attrib">© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a> (<a href="https://opendatacommons.org/licenses/odbl/" target="_blank" rel="noopener">ODbL</a>)${extra ? ' · ' + extra : ''}</div>`;
function popup(m, lngLat, html) { new maplibregl.Popup({ closeButton: true, offset: 10, maxWidth: '260px' }).setLngLat(lngLat).setHTML(html).addTo(m); }

/* ---------- charts (inline SVG, always with a table alternative) ---------- */
function lineChart({ id, labels, series, yLabel, provisionalLast, source }) {
  const NARROW = window.innerWidth < 700, W = NARROW ? 330 : 640, H = NARROW ? 240 : 260, L = 36, R = 12, T = 12, B = 34;
  const all = series.flatMap(s => s.values.filter(v => v != null)); const lo = Math.floor(Math.min(...all) - 2), hi = Math.ceil(Math.max(...all) + 2);
  const x = i => L + (W - L - R) * i / (labels.length - 1), y = v => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
  const ticks = [lo, lo + (hi - lo) / 2, hi].map(Math.round);
  let g = ticks.map(t => `<line class="gl" x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}"/><text x="${L - 6}" y="${y(t) + 4}" text-anchor="end">${t}</text>`).join('');
  const shortQ = l => { const m = l.replace(/p$/, '').match(/^Q(\d)\.\d{4}-(\d{2})$/); return m ? `Q${m[1]} \u2019${m[2]}` : l; };
  const lab = (l, i) => i === labels.length - 1 && provisionalLast ? shortQ(l) + '*' : shortQ(l);
  g += labels.map((l, i) => i % (NARROW ? 4 : 3) === (labels.length - 1) % (NARROW ? 4 : 3) && !(provisionalLast && i !== labels.length - 1 && labels.length - 1 - i < (NARROW ? 8 : 5)) ? `<text x="${x(i)}" y="${H - 12}" text-anchor="${i === labels.length - 1 ? 'end' : 'middle'}">${esc(lab(l, i))}</text>` : '').join('');
  series.forEach(s => {
    const pts = s.values.map((v, i) => v == null ? null : [x(i), y(v)]).filter(Boolean), cut = provisionalLast ? pts.length - 1 : pts.length;
    g += `<polyline class="${s.cls}" points="${pts.slice(0, cut).map(p => p.join(',')).join(' ')}"/>`;
    if (provisionalLast) { const e = pts[pts.length - 1], pv = pts[pts.length - 2]; g += `<line class="${s.cls}" style="stroke-dasharray:3 3" x1="${pv[0]}" y1="${pv[1]}" x2="${e[0]}" y2="${e[1]}"/><circle cx="${e[0]}" cy="${e[1]}" r="4.5" fill="var(--surface)" stroke="${s.cls === 'ln' ? 'var(--accent)' : 'var(--ink2)'}" stroke-width="2"><title>${esc(s.name)}, ${esc(fmtQ(labels[labels.length - 1]))}: ${s.values[s.values.length - 1]}. Hollow point and dashed segment = provisional. ${esc(source || '')}</title></circle>`; }
  });
  const rows = labels.map((l, i) => `<tr><th scope="row">${esc(provisionalLast && i === labels.length - 1 ? fmtQ(l) : l.replace(/p$/, ''))}</th>${series.map(s => `<td class="num">${s.values[i] ?? ''}</td>`).join('')}</tr>`).join('');
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="${id}t"><title id="${id}t">${esc(yLabel)}. ${esc(source || '')}</title>${g}
  <text x="${L}" y="9">${esc(yLabel)}</text></svg>
  ${provisionalLast ? `<p class="sub" style="margin:2px 0 0;font-size:.8rem">* Provisional: ${esc(fmtQ(labels[labels.length - 1]).replace(' (provisional)', ''))}</p>` : ''}
  <div class="row" style="display:flex;gap:16px;flex-wrap:wrap;font-size:.85rem;margin-top:4px">${series.map(s => `<span><svg width="26" height="8" aria-hidden="true"><line x1="0" x2="26" y1="4" y2="4" class="${s.cls}"/></svg> ${esc(s.name)}</span>`).join('')}</div>
  <details class="alt"><summary>View as table</summary><div class="tablewrap"><table><thead><tr><th>Quarter</th>${series.map(s => `<th class="num">${esc(s.name)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div></details>`;
}
function barChart({ id, data, yLabel, unit }) {
  const NARROW = window.innerWidth < 700, W = NARROW ? 330 : 640, H = NARROW ? 200 : 220, L = 28, R = 8, T = 14, B = 30, n = data.length, mx = Math.max(...data.map(d => d[1])) * 1.1;
  const bw = (W - L - R) / n, y = v => T + (H - T - B) * (1 - v / mx);
  const g = data.map((d, i) => `<rect class="bar" x="${L + i * bw + 4}" y="${y(d[1])}" width="${bw - 8}" height="${H - B - y(d[1])}"><title>${d[0]}: ${d[1]} ${unit}</title></rect><text x="${L + i * bw + bw / 2}" y="${y(d[1]) - 3}" text-anchor="middle">${d[1]}</text><text x="${L + i * bw + bw / 2}" y="${H - 12}" text-anchor="middle">${d[0]}</text>`).join('');
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="${id}t"><title id="${id}t">${esc(yLabel)}</title><line class="gl" x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}"/>${g}<text x="${L}" y="9">${esc(yLabel)}</text></svg>
  <details class="alt"><summary>View as table</summary><div class="tablewrap"><table><thead><tr><th>Year</th><th class="num">${esc(unit)}</th></tr></thead><tbody>${data.map(d => `<tr><th scope="row">${d[0]}</th><td class="num">${d[1]}</td></tr>`).join('')}</tbody></table></div></details>`;
}

/* ---------- ranking list ---------- */
function rankList(items, unitLabel, fmt, onPick) { // items: [{name,v,note}] sorted by caller
  const mx = Math.max(...items.map(i => Math.abs(i.v)), 1);
  return `<ol class="rank" aria-label="Ranking, ${esc(unitLabel)}">${items.map((it, i) => `<li><span class="no">${i + 1}</span><span><button class="link" data-pick="${esc(it.name)}">${esc(it.name)}</button>${it.note ? `<span class="no"> ${esc(it.note)}</span>` : ''}</span><span class="val">${fmt(it.v)}</span><span class="bar" aria-hidden="true"><i class="${it.v < 0 ? 'neg' : ''}" style="width:${Math.max(2, Math.abs(it.v) / mx * 100)}%"></i></span></li>`).join('')}</ol>`;
}

/* ---------- router ---------- */
const ROUTES = [['/', 'India', () => screenIndia()], ['/gujarat', 'Gujarat', () => screenGujarat()], ['/gujarat/ahmedabad', 'Ahmedabad', () => screenAhmedabad()],
  ['/gujarat/ahmedabad/bopal', 'Bopal', () => screenBopal()], ['/gujarat/ahmedabad/bopal/' + D.proj.slug, 'Project', () => screenProject()],
  ['/admin/import', 'Admin: import', () => screenAdmin()], ['/ads', 'Ads Manager', () => screenAds()]];
function toast(msg) { const t = document.createElement('div'); t.className = 'toast'; t.setAttribute('role', 'status'); t.textContent = msg; document.body.append(t); setTimeout(() => t.remove(), 3200); }
function route() {
  const path = (location.hash.replace(/^#/, '') || '/').split('?')[0];
  state.cleanup.forEach(f => { try { f(); } catch (e) {} }); state.cleanup = [];
  closeAd(true);
  const r = ROUTES.find(r => r[0] === path) || ROUTES[0]; state.route = r[0];
  $('#nav').innerHTML = ROUTES.map(x => `<a href="#${x[0]}"${x[0] === r[0] ? ' aria-current="page"' : ''}>${x[1]}</a>`).join('');
  $('#evwrap').hidden = r[0] !== '/gujarat/ahmedabad/bopal' && r[0] !== '/gujarat/ahmedabad';
  const v = $('#view'); v.innerHTML = ''; r[2]();
  document.title = r[1] + ' | Realty Atlas prototype'; renderTray(); window.scrollTo(0, 0);
}
function bindPicks(root, fn) { $$('[data-pick]', root).forEach(b => b.addEventListener('click', () => fn(b.dataset.pick))); }

/* ---------- boot ---------- */
function setTheme(t) { try { document.documentElement.dataset.theme = t; localStorage.setItem('ra-theme', t); } catch (e) {} }
(function boot() {
  try { const t = localStorage.getItem('ra-theme'); if (t) document.documentElement.dataset.theme = t; } catch (e) {}
  const q = new URLSearchParams(location.search).get('theme'); if (q) document.documentElement.dataset.theme = q;
  $('#themebtn').addEventListener('click', () => { const dark = css('color-scheme') === 'dark'; setTheme(dark ? 'light' : 'dark'); route(); });
  $('#evsel').addEventListener('change', e => { state.evidence = e.target.value; route(); });
  const names = [...D.loc.map(l => l.name), 'Gujarat', 'India', 'Ahmedabad']; $('#arealist').innerHTML = names.map(n => `<option value="${esc(n)}">`).join('');
  $('#areasearch').addEventListener('change', e => {
    const v = e.target.value.trim().toLowerCase(); if (!v) return;
    const map = { india: '/', gujarat: '/gujarat', ahmedabad: '/gujarat/ahmedabad', bopal: '/gujarat/ahmedabad/bopal' };
    if (map[v]) { location.hash = '#' + map[v]; e.target.value = ''; } else toast('Only India, Gujarat, Ahmedabad and Bopal pages are built in this prototype.');
  });
  window.addEventListener('hashchange', route);
  const boot2 = () => route(); if (document.fonts && document.fonts.ready) document.fonts.ready.then(boot2); else boot2();
})();
