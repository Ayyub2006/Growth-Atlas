/* Screens 4-5: Bopal locality page (ribbon, chart, Budget lens, 5 Sponsored tiles, contact flow) and a real GujRERA project page. */
'use strict';
const ADS = [ // all SAMPLE advertisers; real advertisers arrive through Ads Manager
  { slot: 'strip', adv: 'Sample Developer A', logo: 'SA', msg: '2 and 3 BHK homes near Bopal ring road. Weekend site visits.', full: 'Sample copy: a gated community with a clubhouse, 10 minutes from SG Highway. Book a site visit this weekend.', project: true },
  { slot: 'feature', adv: 'Sample Homes B', logo: 'SB', msg: 'Ready-to-move 3 BHK, possession now. Sample offer.', full: 'Sample copy: ready-to-move 3 BHK flats with covered parking. Ask for the current availability sheet.', project: true },
  { slot: 'band', adv: 'Sample Realty Advisors C', logo: 'SC', msg: 'Compare Bopal and Satellite with a free shortlist call.', full: 'Sample copy: a broker offering a free call to shortlist areas by budget. Not a project advertisement.', project: false },
  { slot: 'card', adv: 'Sample Interiors D', logo: 'SD', msg: 'Interior design for new flats in Bopal.', full: 'Sample copy: modular kitchens and wardrobes for new flats. Free home measurement.', project: false },
  { slot: 'card', adv: 'Sample Legal Desk E', logo: 'SE', msg: 'Sale agreement and RERA document review.', full: 'Sample copy: a fixed-fee review of the sale agreement and RERA documents before you pay a token amount.', project: false }
];
const adTile = (i, cls) => { const a = ADS[i]; return `<div class="slot ${cls}"><button type="button" class="ad" data-ad="${i}" aria-haspopup="dialog" aria-expanded="false" aria-label="Sponsored: ${esc(a.adv)}. ${esc(a.msg)} Opens details.">
  <span class="lab"><span class="tag sponsored">Sponsored</span><span>Sample advertiser</span></span><span class="adv">${esc(a.adv)}</span><span class="msg">${esc(a.msg)}</span>${cls === 'slot-feature' ? `<span class="msg" style="opacity:.85">${esc(a.full)}</span>` : ''}${cls === 'slot-strip' || cls === 'slot-card' ? '' : `<span class="thumb" aria-hidden="true">${a.logo}</span>`}</button></div>`; };

/* ---------- ad card: tile -> card ---------- */
const AD = { el: null, i: -1, pinned: false, tile: null, step: 'info', data: {}, enter: 0, leave: 0, sheet: false };
const hoverMode = () => matchMedia('(hover:hover) and (pointer:fine)').matches && window.innerWidth >= 768;
function closeAd(silent) {
  clearTimeout(AD.enter); clearTimeout(AD.leave);
  if (AD.el) { const hadFocus = AD.el.contains(document.activeElement); AD.el.remove(); $('#scrim')?.remove(); if (AD.tile) { AD.tile.setAttribute('aria-expanded', 'false'); if (hadFocus && !silent) AD.tile.focus(); } }
  AD.el = null; AD.i = -1; AD.pinned = false; AD.tile = null; AD.step = 'info'; AD.data = {};
}
function adBody() {
  const a = ADS[AD.i], d = AD.data, e = d.err || {};
  const head = `<button type="button" class="iconbtn close" aria-label="Close sponsored card" data-x>&times;</button><div class="tag sponsored" style="margin-bottom:6px">Sponsored</div> <span class="tag sample">Sample advertiser</span><h3 id="adt">${esc(a.adv)}</h3>`;
  if (AD.step === 'info') return `${head}<div class="img" aria-hidden="true">${a.logo}</div><p>${esc(a.full)}</p>
    ${a.project ? `<div style="display:flex;gap:12px;align-items:center;margin:8px 0"><div class="qr" role="img" aria-label="Sample RERA QR placeholder"></div><div><div class="sub" style="margin:0">RERA number</div><strong>SAMPLE-NOT-A-REAL-NUMBER</strong></div></div>` : ''}
    <p class="sub">Advertisement. Realty Atlas does not endorse this advertiser.</p><button type="button" class="btn" data-contact>Contact</button>`;
  if (AD.step === 'form') return `${head}<form novalidate data-form><p class="sub">Sample form. Nothing is sent.</p>
    <div class="field"><label for="c-n">Name</label><input id="c-n" name="n" autocomplete="name" value="${esc(d.n || '')}" ${e.n ? 'aria-invalid="true" aria-describedby="c-nE"' : ''}>${e.n ? `<span class="err" id="c-nE">${e.n}</span>` : ''}</div>
    <div class="field"><label for="c-p">Mobile number</label><input id="c-p" name="p" inputmode="numeric" autocomplete="tel-national" placeholder="10 digits" value="${esc(d.p || '')}" ${e.p ? 'aria-invalid="true" aria-describedby="c-pE"' : ''}>${e.p ? `<span class="err" id="c-pE">${e.p}</span>` : ''}</div>
    <div class="field"><label for="c-e">Email</label><input id="c-e" name="e" type="email" autocomplete="email" value="${esc(d.e || '')}" ${e.e ? 'aria-invalid="true" aria-describedby="c-eE"' : ''}>${e.e ? `<span class="err" id="c-eE">${e.e}</span>` : ''}</div>
    <div class="field"><label for="c-m">Message (optional)</label><textarea id="c-m" name="m" rows="2">${esc(d.m || '')}</textarea></div>
    <label class="check"><input type="checkbox" name="c" ${d.c ? 'checked' : ''} ${e.c ? 'aria-invalid="true"' : ''}><span>I agree that <strong>${esc(a.adv)}</strong> may contact me on this number and email about my enquiry. I can withdraw consent at any time.${e.c ? `<br><span class="err" style="color:var(--neg)">${e.c}</span>` : ''}</span></label>
    <button class="btn" type="submit">Send OTP</button></form>`;
  if (AD.step === 'otp') return `${head}<form novalidate data-otp><p>We sent a 6-digit code to +91 ${esc(d.p)}.</p><p class="sub"><span class="tag sample">Prototype</span> No SMS is sent. The code is 123456.</p>
    <div class="field"><label for="c-o">Enter the code</label><input id="c-o" inputmode="numeric" maxlength="6" autocomplete="one-time-code" ${d.oerr ? 'aria-invalid="true" aria-describedby="c-oE"' : ''}>${d.oerr ? `<span class="err" id="c-oE">${d.oerr}</span>` : ''}</div>
    <button class="btn" type="submit">Verify and send</button> <button class="btn ghost" type="button" data-back>Back</button></form>`;
  return `${head}<div class="diff" role="status"><strong>Thank you, ${esc(d.n)}.</strong><br>${esc(a.adv)} will contact you on +91 ${esc(d.p)}. Your phone is verified.</div><p class="sub" style="margin-top:10px">Prototype: no message was sent.</p><button type="button" class="btn ghost" data-x>Close</button>`;
}
function adRender(focus) {
  AD.el.innerHTML = adBody();
  $$('[data-x]', AD.el).forEach(b => b.onclick = () => closeAd());
  const c = $('[data-contact]', AD.el); if (c) c.onclick = () => { AD.pinned = true; AD.step = 'form'; adRender(true); };
  const f = $('[data-form]', AD.el);
  if (f) f.onsubmit = ev => {
    ev.preventDefault(); const fd = new FormData(f), d = { n: fd.get('n').trim(), p: fd.get('p').replace(/\D/g, ''), e: fd.get('e').trim(), m: fd.get('m'), c: !!fd.get('c') }, er = {};
    if (!d.n) er.n = 'Enter your name.'; if (!/^[6-9]\d{9}$/.test(d.p)) er.p = 'Enter a 10-digit Indian mobile number.'; if (!/^\S+@\S+\.\S+$/.test(d.e)) er.e = 'Enter a valid email address.'; if (!d.c) er.c = 'Tick to consent so the advertiser may contact you.';
    AD.data = { ...d, err: er }; if (Object.keys(er).length) { adRender(true); const first = $('[aria-invalid="true"]', AD.el); first && first.focus(); return; } AD.data.err = {}; AD.step = 'otp'; adRender(true);
  };
  const o = $('[data-otp]', AD.el);
  if (o) { o.onsubmit = ev => { ev.preventDefault(); if ($('#c-o', AD.el).value.trim() === '123456') { AD.step = 'done'; adRender(true); } else { AD.data.oerr = 'That code does not match.'; adRender(true); $('#c-o', AD.el).focus(); } }; $('[data-back]', AD.el).onclick = () => { AD.step = 'form'; adRender(true); }; }
  if (!AD.sheet && AD.tile) placeCard(AD.tile);
  if (focus) { const t = $('input,button:not(.close)', AD.el) || $('.close', AD.el); const tgt = $('[aria-invalid="true"]', AD.el) || (AD.step === 'done' ? $('.btn', AD.el) : t); tgt && tgt.focus(); }
}
function placeCard(tile) {
  const r = tile.getBoundingClientRect(), w = Math.min(380, innerWidth - 24), h = AD.el.offsetHeight; let x = r.right + 10, y = r.top;
  if (x + w > innerWidth - 12) x = r.left - w - 10; if (x < 12) { x = Math.min(Math.max(12, r.left), innerWidth - w - 12); y = r.bottom + 8; }
  y = Math.min(Math.max(12, y), innerHeight - h - 12); AD.el.style.left = x + 'px'; AD.el.style.top = y + 'px';
}
function openAd(i, tile, pinned) {
  if (AD.i === i && AD.el) { if (pinned) AD.pinned = true; return; }
  closeAd(true); AD.i = i; AD.tile = tile; AD.pinned = pinned; AD.step = 'info'; AD.data = {}; AD.sheet = !hoverMode();
  const el = document.createElement('div'); el.className = 'adcard' + (AD.sheet ? ' sheet' : ''); el.setAttribute('role', 'dialog'); el.setAttribute('aria-labelledby', 'adt'); el.setAttribute('aria-modal', AD.sheet ? 'true' : 'false');
  AD.el = el; if (AD.sheet) { const s = document.createElement('div'); s.className = 'scrim'; s.id = 'scrim'; s.onclick = () => closeAd(); $('#overlay').append(s); }
  $('#overlay').append(el); tile.setAttribute('aria-expanded', 'true'); adRender(AD.sheet || pinned); if (!AD.sheet) placeCard(tile);
  el.addEventListener('mouseenter', () => clearTimeout(AD.leave)); el.addEventListener('mouseleave', () => { if (!AD.pinned) AD.leave = setTimeout(() => closeAd(), 300); });
  el.addEventListener('focusin', () => { AD.pinned = true; }); el.addEventListener('keydown', trapTab);
}
function trapTab(e) { if (e.key !== 'Tab' || !AD.sheet) return; const f = $$('button,input,textarea,a[href]', AD.el).filter(x => !x.disabled); if (!f.length) return; const a = f[0], z = f[f.length - 1]; if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); } else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); } }
document.addEventListener('keydown', e => { if (e.key === 'Escape' && AD.el) { e.preventDefault(); closeAd(); } });
document.addEventListener('click', e => { if (AD.el && !AD.sheet && !e.composedPath().includes(AD.el) && !e.composedPath().some(n => n.dataset && n.dataset.ad !== undefined)) closeAd(true); });
document.addEventListener('scroll', () => { if (AD.el && !AD.sheet && !AD.pinned) closeAd(true); }, { passive: true });
function wireAds(root) {
  $$('[data-ad]', root).forEach(t => {
    const i = +t.dataset.ad;
    t.addEventListener('click', () => { if (AD.i === i && AD.el && AD.pinned) closeAd(); else { openAd(i, t, true); } });
    t.addEventListener('mouseenter', () => { if (!hoverMode()) return; clearTimeout(AD.leave); AD.enter = setTimeout(() => openAd(i, t, false), 350); });
    t.addEventListener('mouseleave', () => { clearTimeout(AD.enter); if (AD.el && !AD.pinned) AD.leave = setTimeout(() => closeAd(), 300); });
  });
}

/* ---------- 4. Bopal ---------- */
function screenBopal() {
  const B = D.bopal, rbiA = D.rbi.find(c => c.city === 'Ahmedabad'), ev = state.evidence, sp = SP.Bopal;
  const wk = ev === 'weak', trk = ev === 'tracking';
  const price = trk ? { v: 'Tracking this area', n: 'Not enough source families yet to show a range.' } : wk ? { v: `₹${inr(4900)} to ${inr(6400)}`, n: 'Weak evidence: one source family. Treat as a rough guide.' } : { v: `₹${inr(sp[0])} to ${inr(sp[1])}`, n: 'Asking price per sqft, medium evidence.' };
  const dir = trk ? { v: pct(rbiA.yoy), n: `City only ${RBI_TAG}. Bopal trend: tracking.` } : wk ? { v: pct(rbiA.yoy), n: `City ${RBI_TAG}. Area trend: weak evidence.` } : { v: sp[2], n: `Area trend. City ${RBI_TAG}: ${pct(rbiA.yoy)}.` };
  const idx = D.ahd.map(r => r.v);
  const chart = lineChart({ id: 'ch1', labels: D.ahd.map(r => r.q), provisionalLast: /p$/.test(D.rbiLatest), source: RBI_SRC, yLabel: 'Registered-transaction index, base 2022-23 = 100',
    series: [{ name: 'Ahmedabad city, RBI (real)', cls: 'ln', values: idx }, { name: 'All India, RBI (real)', cls: 'ln2', values: D.ahd.map(r => r.all) }] });
  const sy = Object.entries(B.byStart).map(([y, n]) => [y, n]), dy = Object.entries(B.byDone).map(([y, n]) => [y, n]);
  const v = $('#view'), related = ['South Bopal', 'Shela', 'Ghuma', 'Ambli'];
  v.innerHTML = `<div class="grid12">
  <div style="order:-3">${pageHead('<a href="#/">India</a> / <a href="#/gujarat">Gujarat</a> / <a href="#/gujarat/ahmedabad">Ahmedabad</a> / <span>Bopal</span>', 'Bopal, Ahmedabad')}
    <nav class="jump only-narrow" aria-label="Jump to a section"><span>Jump to</span><button type="button" data-jump="projects">Projects</button><button type="button" data-jump="chart">Price direction</button><button type="button" data-jump="budget">Budget lens</button><button type="button" data-jump="supply">Supply charts</button></nav></div>
  <div class="g-strip order-late" style="order:4">${adTile(0, 'slot-strip')}</div>
  <div style="order:-1"><p class="headline">${B.pipeline} Bopal projects list a future declared completion date (GujRERA, as of 24 Nov 2026), and the Ahmedabad index is ${pct(rbiA.yoy)} over the year ${RBI_TAG}</p>
    <p class="sub">Counts are projects whose GujRERA address names Bopal (not South Bopal, and no other locality). Prices below are ${SAMPLE} until real asking-price sources are blended.</p>
    ${ribbon({ k: 'Price level (asking, ₹ per sqft)', v: `${price.v}${trk ? '' : ' ' + SAMPLE}`, n: wk ? `${evTag('weak')} ${price.n}` : price.n, cls: wk ? 'weak' : '' }, { k: 'Direction', v: dir.v, n: dir.n + (!trk && !wk ? ' ' + SAMPLE : '') }, { k: 'Registered projects (GujRERA count, not units)', v: inr(B.n), n: `${B.pipeline} list a future declared completion date. Projects whose GujRERA address names Bopal and no other locality; ${B.review} more also name another locality (needs review). ${REAL}` })}</div>
  <div class="span-8 card" id="chart" style="order:0"><h2>Price direction</h2><p class="sub">Real RBI city and all-India index; the last quarter is provisional (hollow point, dashed segment). Bopal has no line here: its asking price is a \u20B9 per sqft range with no history yet, and a different measure is never drawn on this scale.</p>${chart}</div>
  <div class="span-4 order-late" style="order:1">${adTile(1, 'slot-feature')}</div>
  <div class="span-12 card" id="budget" style="order:2">${budgetHTML()}</div>
  <div class="span-6 order-late" style="order:3">${adTile(2, 'slot-band')}</div>
  <div class="span-6 card" style="order:3"><h2>What changed ${SAMPLE}</h2><ul style="margin:0;padding-left:18px"><li>Asking prices moved within the range this week.</li><li>2 new projects registered nearby.</li><li>Listing activity up compared with the city.</li></ul><p class="sub" style="margin-top:8px">A one-off import cannot support a "this week" claim; this list is illustrative.</p></div>
  <div class="span-6 card" id="supply" style="order:5"><h2>Projects by start year ${REAL}</h2><p class="sub">Projects whose GujRERA address names Bopal and no other locality. Count of projects, not units. ${B.review} more also name another locality and need review.</p>${barChart({ id: 'ch2', data: sy, yLabel: 'Projects registered, by declared start year', unit: 'projects' })}</div>
  <div class="span-6 card" style="order:5"><h2>Declared completion year ${REAL}</h2><p class="sub">Types: ${Object.entries(B.types).map(([k, n]) => `${esc(k)} ${n}`).join(', ')}.</p>${barChart({ id: 'ch3', data: dy, yLabel: 'Projects, by declared completion year', unit: 'projects' })}</div>
  <div class="span-3 card" style="order:6"><h3>Nearby and similar</h3><ul style="list-style:none;padding:0;margin:0">${related.map(n => `<li style="padding:6px 0;border-bottom:1px solid var(--line2)"><strong>${esc(n)}</strong><br><span class="sub">${esc(priceCell(n))} ${SP[n] ? SAMPLE : ''} ${evTag(evOf(n))}</span></li>`).join('')}</ul></div>
  <div class="span-3 order-late" style="order:6">${adTile(3, 'slot-card')}</div>
  <div class="span-3 card" style="order:6"><h3>Watch-outs ${SAMPLE}</h3><ul style="margin:0;padding-left:18px"><li>${B.pipeline} projects list a declared completion after Nov 2026: a declared date is not proof of progress, check each RERA date.</li><li>Asking prices are not sale prices.</li></ul></div>
  <div class="span-3 order-late" style="order:6">${adTile(4, 'slot-card')}</div>
  <div class="span-12 card o-proj" id="projects"><h2>New and recent projects ${REAL}</h2><p class="sub">Residential projects whose GujRERA address names Bopal alone, with a declared price range, newest start first. Prices are declared unit-price bounds in the register, not asking prices.</p>
  <div class="tablewrap ptable"><table><thead><tr><th>Project</th><th>Type</th><th class="num">Declared price bounds</th><th>Start</th><th>Completion</th></tr></thead><tbody>${B.projects.map(p => `<tr><th scope="row" style="font-weight:600">${esc(p.name)}</th><td>${esc(p.type)}</td><td class="num">${money(p.lo)} to ${money(p.hi)}</td><td>${dmy(p.start)}</td><td>${dmy(p.done)}</td></tr>`).join('')}</tbody></table></div>
  <ul class="pcards" aria-label="Projects">${B.projects.map(p => `<li><strong>${esc(p.name)}</strong><span class="sub">${esc(p.type)}</span><dl class="kv"><dt>Declared price</dt><dd>${money(p.lo)} to ${money(p.hi)}</dd><dt>Start</dt><dd>${dmy(p.start)}</dd><dt>Completion</dt><dd>${dmy(p.done)}</dd></dl></li>`).join('')}</ul>
  <p style="margin-top:12px"><a class="btn ghost" href="#/gujarat/ahmedabad/bopal/${D.proj.slug}">Open the project page: ${esc(D.proj.name)}</a></p></div></div>`;
  wireAds(v); wireBudget();
  $$('[data-jump]', v).forEach(j => j.onclick = () => { const t = document.getElementById(j.dataset.jump); t.scrollIntoView({ block: 'start' }); t.setAttribute('tabindex', '-1'); t.focus({ preventScroll: true }); });
  if (location.hash.includes('budget')) setTimeout(() => $('#budget').scrollIntoView(), 50);
}
function budgetHTML() {
  const pool = ['Bopal', 'South Bopal', 'Satellite', 'Shela', 'Ghuma', 'Thaltej'];
  state.lens = state.lens || (state.cmp.length >= 2 ? state.cmp.filter(n => pool.includes(n)) : ['Bopal', 'Satellite']);
  if (state.lens.length < 2) state.lens = ['Bopal', 'Satellite'];
  state.budget = state.budget || 75;
  const out = state.lens.map(n => { const e = evOf(n), s = SP[n]; if (e === 'tracking' || !s) return `<div class="card" style="padding:12px"><strong>${esc(n)}</strong><p style="margin:4px 0 0"><span class="tag">Tracking this area</span><br>Not enough data to show what this budget buys.</p></div>`;
    const lo = Math.round(state.budget * 1e5 / s[1] / 10) * 10, hi = Math.round(state.budget * 1e5 / s[0] / 10) * 10;
    return `<div class="card" style="padding:12px;${e === 'weak' ? 'background:var(--amber-bg);border-color:var(--amber-line)' : ''}"><strong>${esc(n)}</strong> ${e === 'weak' ? '<span class="tag weak">Weak evidence</span>' : ''}<p class="v" style="font:600 1.35rem var(--serif);margin:4px 0">about ${inr(lo)} to ${inr(hi)} sqft</p><span class="sub">at ₹${inr(s[0])} to ${inr(s[1])} per sqft ${SAMPLE}</span></div>`; }).join('');
  return `<h2>Budget lens ${SAMPLE}</h2><p class="sub">What size range a budget buys, from asking-price ranges only. Pick 2 or 3 areas.</p>
  <div class="toolbar"><div class="field" style="margin:0"><label for="bl-b">Budget (₹ lakh)</label><input id="bl-b" type="number" min="5" max="1000" step="5" value="${state.budget}" style="width:140px"></div>
  <div class="field" style="margin:0"><label for="bl-t">Property type</label><select id="bl-t"><option>Flat</option><option disabled>Villa (no data yet)</option><option disabled>Plot (no data yet)</option></select></div></div>
  <fieldset style="border:1px solid var(--line);border-radius:6px;margin:0 0 12px"><legend>Areas (2 or 3)</legend><div style="display:flex;flex-wrap:wrap;gap:4px 18px">${pool.map(n => `<label class="check" style="margin:2px 0"><input type="checkbox" data-bl="${esc(n)}" ${state.lens.includes(n) ? 'checked' : ''}>${esc(n)}</label>`).join('')}</div></fieldset>
  <p aria-live="polite" class="sub" style="margin:0 0 8px">₹${state.budget} L buys, approximately:</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px">${out}</div>
  <details class="alt" open><summary>Assumptions</summary><ul style="margin:4px 0;padding-left:18px"><li>Asking prices, not sale prices.</li><li>Area basis: carpet area (sample assumption).</li><li>Data date: sample values, illustrative as of ${esc(D.asof)}.</li><li>Not included: stamp duty, registration, GST, loans or EMI. No forecast, no loan advice.</li></ul></details>`;
}
function wireBudget() {
  const root = $('#budget'); if (!root) return;
  const redraw = () => { root.innerHTML = budgetHTML(); wireBudget(); };
  $('#bl-b', root).onchange = e => { state.budget = Math.min(1000, Math.max(5, +e.target.value || 75)); redraw(); $('#bl-b').focus(); };
  $$('[data-bl]', root).forEach(c => c.onchange = () => { const n = c.dataset.bl; if (c.checked) { if (state.lens.length >= 3) { c.checked = false; toast('Pick up to 3 areas.'); return; } state.lens = [...state.lens, n]; } else { if (state.lens.length <= 2) { c.checked = true; toast('Keep at least 2 areas.'); return; } state.lens = state.lens.filter(x => x !== n); } redraw(); });
}

/* ---------- 5. Project page (real GujRERA record) ---------- */
function screenProject() {
  const P = D.proj, signed = !!state.signed, short = !!state.short;
  const today = new Date('2026-11-24'), parse = s => { const [d, m, y] = s.split('/'); return new Date(+y, +m - 1, +d); };
  const ms = [{ d: P.start, t: 'Project start declared', real: true }, { d: '30/09/2025', t: 'Plinth level reached', real: false }, { d: '31/03/2026', t: 'Structure frame to the 6th floor', real: false }, { d: '30/09/2026', t: 'Quarterly progress update filed', real: false }, { d: '31/12/2026', t: 'Next quarterly update due', real: false }, { d: P.done, t: 'Declared completion date', real: true }];
  const v = $('#view');
  v.innerHTML = `${pageHead(`<a href="#/">India</a> / <a href="#/gujarat">Gujarat</a> / <a href="#/gujarat/ahmedabad">Ahmedabad</a> / <a href="#/gujarat/ahmedabad/bopal">Bopal</a> / <span>${esc(P.name)}</span>`, esc(P.name))}
  <p class="headline">${esc(P.name)} declares completion on ${dmy(P.done)}; ${Math.round((parse(P.done) - today) / 2.63e9)} months from now</p>
  <p class="sub">${REAL} Name, registration, dates and price bounds come from the GujRERA register export of ${esc(D.asof)}. Milestones tagged Sample are illustrative.</p>
  <div class="split wide" style="margin-top:16px"><div class="card"><h2>Milestones</h2><ol class="tl">${ms.map(m => { const dn = parse(m.d) <= today; return `<li class="${dn ? 'done' : ''} ${m.real ? '' : 'sample'}"><time datetime="${m.d.split('/').reverse().join('-')}">${dmy(m.d)}</time> ${m.real ? REAL : SAMPLE}<br>${esc(m.t)}${dn ? '' : ' (upcoming)'}</li>`; }).join('')}</ol></div>
  <div><div class="card"><h2>Register details ${REAL}</h2><dl class="kv"><dt>RERA number</dt><dd style="overflow-wrap:anywhere">${esc(P.reg)}</dd><dt>Type</dt><dd>${esc(P.type)}</dd><dt>Address</dt><dd>${esc(P.address)}</dd><dt>Declared unit-price bounds</dt><dd>${money(P.lo)} to ${money(P.hi)} (not asking prices)</dd><dt>Description</dt><dd>${esc(P.desc)}</dd></dl></div>
  <div class="card" style="margin-top:16px"><h2>Since your last visit ${SAMPLE}</h2>
  <div class="toolbar"><label class="check" style="margin:0"><input type="checkbox" id="sg" ${signed ? 'checked' : ''}>Signed in (demo)</label><label class="check" style="margin:0"><input type="checkbox" id="sh" ${short ? 'checked' : ''}>On my shortlist (demo)</label></div>
  ${signed && short ? `<div class="diff"><strong>Since 10 Nov 2026</strong><ul style="margin:6px 0 0;padding-left:18px"><li>1 new milestone filed: quarterly progress update.</li><li>Declared completion date unchanged.</li><li>Price bounds unchanged.</li><li>1 new project registered within 1 km.</li></ul></div>` : `<div class="empty">${!signed ? 'Sign in and add this project to your shortlist to see what changed since you last visited.' : 'Add this project to your shortlist to see what changed.'}</div>`}</div></div></div>`;
  $('#sg').onchange = e => { state.signed = e.target.checked; screenProject(); $('#sg').focus(); }; $('#sh').onchange = e => { state.short = e.target.checked; screenProject(); $('#sh').focus(); };
}
