/* Screens 6-7: Admin import review (spec 16e guard report) and Ads Manager (booking + lead CRM). All figures here are SAMPLE unless stated. */
'use strict';
const IMPORTS = {
  first: { label: 'First import: the 2,167-row Drive fixture', file: 'drive_sample_2167.csv', asof: '24 Nov 2026', family: 'Set at import (Square Yards or Magicbricks)', measure: 'Asking price', blocked: false,
    rows: 2167, exact: 21, present: 0, held: 0, versioned: 0, quarantine: 111, clusters: 1, linked: 0,
    note: 'Pinned golden fixture. Real facts from the spec: 111 rows of "5 BHK Villa for Sale in Jahangirpura" share one price and coordinates (quarantined), and 22 rows share source, price, area and coordinates (21 collapsed). Other counts are zero on a first import.' },
  later: { label: 'Later re-export (illustrative)', file: 'drive_sample_reexport.csv', asof: '08 Dec 2026', family: 'Set at import (Square Yards or Magicbricks)', measure: 'Asking price', blocked: false,
    rows: 2190, exact: 24, present: 1812, held: 7, versioned: 96, quarantine: 111, clusters: 1, linked: 58,
    note: 'Illustrative counts. Unchanged entities are skipped, changed prices become new dated versions (history kept, entity counted once), contradictions are held, and cross-source matches are linked, not deleted.' },
  same: { label: 'Same file again (blocked)', file: 'drive_sample_2167.csv', asof: '24 Nov 2026', family: 'Set at import (Square Yards or Magicbricks)', measure: 'Asking price', blocked: true,
    rows: 2167, exact: 0, present: 0, held: 0, versioned: 0, quarantine: 0, clusters: 0, linked: 0, note: 'The SHA-256 matches batch B-0001.' }
};
const toInsert = r => r.rows - r.exact - r.present - r.held - r.quarantine;
const csvDownload = (name, rows) => { const b = new Blob([rows.map(r => r.map(c => '"' + String(c).replace(/"/g, '""') + '"').join(',')).join('\n')], { type: 'text/csv' }); const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = name; document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500); };

function screenAdmin() {
  const A = state.admin = state.admin || { sc: 'first', reviewed: false, batch: null, confirm: '' };
  const draw = () => {
    const r = IMPORTS[A.sc], ins = toInsert(r), ok = r.rows === r.exact + r.present + r.held + r.quarantine + ins;
    const groups = [['exact-duplicates', 'Exact duplicate rows collapsed', r.exact], ['already-present', 'Already present, unchanged (skipped)', r.present], ['new-versions', 'Changed entities (new dated versions)', r.versioned], ['held-for-review', 'Revisions held for review', r.held], ['quarantined-clusters', 'Suspected scraping artefacts (quarantined)', r.quarantine], ['cross-source-links', 'Cross-source links', r.linked], ['to-insert', 'Rows to insert', ins]];
    const stat = (k, v, cls = '') => `<div class="${cls}"><b>${inr(v)}</b><span>${k}</span></div>`;
    $('#view').innerHTML = `<nav class="crumbs" aria-label="Breadcrumb"><span>Admin</span> / <span>Import</span></nav><h1>Import review</h1>
    <p class="headline" style="max-width:48ch">Nothing reaches the live tables until you have read this report and pressed Commit ${SAMPLE}</p>
    <div class="toolbar"><div class="field" style="margin:0"><label for="sc">Scenario (demo)</label><select id="sc">${Object.entries(IMPORTS).map(([k, x]) => `<option value="${k}" ${k === A.sc ? 'selected' : ''}>${esc(x.label)}</option>`).join('')}</select></div></div>
    <div class="card"><h2>Staged file</h2><dl class="kv"><dt>File</dt><dd>${esc(r.file)}</dd><dt>Source family</dt><dd>${esc(r.family)}</dd><dt>Measure</dt><dd>${esc(r.measure)}</dd><dt>As-of date</dt><dd>${esc(r.asof)}</dd><dt>Mapping</dt><dd>Saved mapping "${esc(r.family)} v1" reused. Contact fields go to the pii schema only.</dd></dl></div>
    ${r.blocked ? `<div class="card" style="margin-top:16px;border-color:var(--neg)" role="alert"><h2>Blocked: same file again</h2><p>This file's SHA-256 matches <strong>batch B-0001</strong> uploaded on 24 Nov 2026. No rows can be inserted.</p><div class="field" style="max-width:260px"><label for="rodate">Declared as-of date of this re-export</label><input id="rodate" type="date" value="2026-12-08"></div><button class="btn ghost" id="reobs" type="button">Record as re-observation</button><p class="sub" style="margin-top:8px">A later as-of date only updates last-seen on every entity in the batch. A missing listing stays unknown.</p></div>` : ''}
    <h2 style="margin:20px 0 8px">Guard report</h2>
    <div class="bignum">${stat('Rows in', r.rows)}${stat('Exact duplicates collapsed', r.exact)}${stat('Already present (skipped)', r.present)}${stat('Revisions held', r.held)}${stat(`Quarantined (${r.clusters} cluster${r.clusters === 1 ? '' : 's'})`, r.quarantine)}${stat('Cross-source links', r.linked)}${stat(`New versions (inside insert)`, r.versioned)}${stat('Rows to insert', ins, 'ok')}</div>
    <p class="sub" style="margin-top:8px" role="status">${ok ? 'Check passed' : 'Check failed'}: rows in ${inr(r.rows)} = collapsed ${inr(r.exact)} + present ${inr(r.present)} + held ${inr(r.held)} + quarantined ${inr(r.quarantine)} + to insert ${inr(ins)}. Links and new versions are shown inside these, not extra.</p>
    <p class="sub">${esc(r.note)}</p>
    <h2 style="margin:20px 0 8px">Download each group</h2><div class="tablewrap"><table><thead><tr><th>Group</th><th class="num">Rows</th><th>File</th></tr></thead><tbody>${groups.map(g => `<tr><th scope="row" style="font-weight:500">${g[1]}</th><td class="num">${inr(g[2])}</td><td><button class="btn ghost" style="min-height:36px" data-dl="${g[0]}" ${g[2] ? '' : 'disabled'}>Download CSV</button></td></tr>`).join('')}</tbody></table></div>
    <p class="sub">Downloads carry the header and up to 5 sample rows in this prototype.</p>
    <div class="card" style="margin-top:20px"><h2>Decision</h2>
    ${A.batch ? `<div class="diff" role="status"><strong>${A.batch.state === 'committed' ? 'Committed' : 'Rolled back'}: batch ${esc(A.batch.id)}</strong><br>${A.batch.state === 'committed' ? `${inr(ins)} rows inserted at ${esc(A.batch.at)} IST by admin (sample). Rollback is one click.` : `${inr(ins)} rows removed. The previous state is restored.`}</div>` : ''}
    <label class="check"><input type="checkbox" id="rev" ${A.reviewed ? 'checked' : ''} ${r.blocked ? 'disabled' : ''}><span>I have read the report and downloaded the groups I needed.</span></label>
    ${A.confirm ? `<div class="empty" role="alertdialog" aria-label="Confirm"><p><strong>${A.confirm === 'commit' ? `Commit ${inr(ins)} rows to the live tables?` : 'Roll back this whole batch?'}</strong></p><button class="btn ${A.confirm === 'commit' ? '' : 'danger'}" id="yes" type="button">${A.confirm === 'commit' ? 'Yes, commit' : 'Yes, roll back'}</button> <button class="btn ghost" id="no" type="button">Cancel</button></div>` : `<div style="display:flex;gap:10px;flex-wrap:wrap"><button class="btn" id="commit" type="button" ${(!A.reviewed || r.blocked || (A.batch && A.batch.state === 'committed')) ? 'disabled' : ''}>Commit</button><button class="btn danger" id="rollback" type="button" ${A.batch && A.batch.state === 'committed' ? '' : 'disabled'}>Rollback batch</button></div>`}
    </div>`;
    $('#sc').onchange = e => { A.sc = e.target.value; A.reviewed = false; A.batch = null; A.confirm = ''; draw(); $('#sc').focus(); };
    const rev = $('#rev'); rev.onchange = () => { A.reviewed = rev.checked; draw(); $('#rev').focus(); };
    $$('[data-dl]').forEach(b => b.onclick = () => csvDownload(b.dataset.dl + '.csv', [['title', 'price_inr', 'area_sqft', 'source', 'note'], ...(b.dataset.dl === 'quarantined-clusters' ? [['5 BHK Villa for Sale in Jahangirpura', 12100000, '(varies)', r.family, 'sample row, cluster of 111']] : [['sample listing', 8000000, 1200, r.family, 'sample row, not real']])]));
    const c = $('#commit'); c && (c.onclick = () => { A.confirm = 'commit'; draw(); $('#yes').focus(); });
    const rb = $('#rollback'); rb && (rb.onclick = () => { A.confirm = 'rollback'; draw(); $('#yes').focus(); });
    const yes = $('#yes'); yes && (yes.onclick = () => { if (A.confirm === 'commit') A.batch = { id: 'B-0002', state: 'committed', at: new Date().toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit' }) }; else A.batch = { ...A.batch, state: 'rolled back' }; A.confirm = ''; draw(); });
    const no = $('#no'); no && (no.onclick = () => { A.confirm = ''; draw(); });
    const ro = $('#reobs'); ro && (ro.onclick = () => toast('Recorded as re-observation: last-seen updated for the entities in batch B-0001 (sample).'));
  };
  draw();
}

/* ---------- 7. Ads Manager ---------- */
const SLOTS = [['strip', 'Header strip, 12 x 1'], ['feature', 'Feature tile, 4 x 4'], ['band', 'Band, 6 x 2'], ['card', 'Card, 3 x 2 (two per page)']];
const PAGES = [['gujarat', 'Gujarat (state page)', 0], ['ahmedabad', 'Ahmedabad (city page)', 6], ['bopal', 'Bopal (locality page)', 0], ['bopal-all', 'All of Bopal\'s pages (bundle)', 0]];
const LEADS = [
  ['08 Dec 2026, 11:42', 'Sample Lead 1', '+91 98•••••12', 'Bopal', 'Feature tile', 'Phone', 'Ahmedabad', 'new', ''], ['07 Dec 2026, 19:05', 'Sample Lead 2', '+91 97•••••40', 'Bopal', 'Header strip', 'Desktop', 'Gandhinagar', 'contacted', '2026-12-10'],
  ['06 Dec 2026, 09:18', 'Sample Lead 3', '+91 99•••••75', 'Ahmedabad', 'Band', 'Phone', 'Ahmedabad', 'site visit', '2026-12-12'], ['04 Dec 2026, 21:30', 'Sample Lead 4', '+91 90•••••08', 'Bopal', 'Card', 'Phone', 'Surat', 'lost', ''], ['03 Dec 2026, 13:11', 'Sample Lead 5', '+91 96•••••51', 'Bopal', 'Feature tile', 'Desktop', 'Ahmedabad', 'won', '']
].map(r => ({ at: r[0], name: r[1], phone: r[2], page: r[3], slot: r[4], dev: r[5], city: r[6], status: r[7], follow: r[8], note: '' }));
const STATUSES = ['new', 'contacted', 'site visit', 'won', 'lost'];

function screenAds() {
  const S = state.ads = state.ads || { tab: 'book', page: 'bopal', slot: 'feature', from: '2026-12-14', to: '2026-12-27', filter: 'all', done: false, leads: LEADS };
  const draw = () => {
    const pg = PAGES.find(p => p[0] === S.page), booked = (page, slot, wk) => ((page.length * 7 + slot.length * 3 + wk * 5) % 4 === 0) ? 'booked' : ((page.length + slot.length + wk) % 7 === 0 ? 'waitlist' : 'free');
    const weeks = []; for (let d = new Date(S.from), i = 0; d <= new Date(S.to) && i < 12; d.setDate(d.getDate() + 7), i++) weeks.push(new Date(d));
    const avail = weeks.map((w, i) => ({ w, s: booked(S.page, S.slot, i) })), conflict = avail.some(a => a.s !== 'free'), bad = new Date(S.to) < new Date(S.from);
    const est = pg[2] >= 4 ? `Observed weekly range: 1,200 to 1,900 viewable impressions (measured over ${pg[2]} weeks) ${SAMPLE}` : '<strong>New page: estimate unavailable.</strong> An estimate appears only after 4 weeks of measured viewable impressions, and then it is the observed range, never a projection.';
    const book = `<div class="split"><form class="card" id="bk" novalidate><h2>Book a slot</h2>
    <div class="field"><label for="bp">Page</label><select id="bp">${PAGES.map(p => `<option value="${p[0]}" ${p[0] === S.page ? 'selected' : ''}>${esc(p[1])}</option>`).join('')}</select></div>
    <div class="field"><label for="bs">Slot</label><select id="bs">${SLOTS.map(p => `<option value="${p[0]}" ${p[0] === S.slot ? 'selected' : ''}>${esc(p[1])}</option>`).join('')}</select></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px"><div class="field"><label for="bf">From</label><input id="bf" type="date" value="${S.from}"></div><div class="field"><label for="bt">To</label><input id="bt" type="date" value="${S.to}" ${bad ? 'aria-invalid="true" aria-describedby="btE"' : ''}>${bad ? '<span class="err" id="btE">End date must be on or after the start date.</span>' : ''}</div></div>
    <div class="empty" style="margin-bottom:10px">${est}</div>
    <p><strong>Price:</strong> free during the pilot. Prices open only after the pilot shows which pages produce qualified leads. ${SAMPLE}</p>
    ${S.slot === 'strip' || S.slot === 'feature' ? '<div class="field"><label for="rr">RERA number (required for project ads)</label><input id="rr" placeholder="e.g. PR/GJ/..."></div>' : ''}
    <button class="btn" type="submit" ${bad ? 'disabled' : ''}>${conflict ? 'Request booking and join waitlist for taken weeks' : 'Request booking'}</button>
    ${S.done ? '<div class="diff" role="status" style="margin-top:12px"><strong>Request received (sample).</strong> Admin approval is needed before the first ad goes live.</div>' : ''}</form>
    <div class="card"><h2>Availability</h2><p class="sub">Each row is one week. Sold-out weeks offer a waitlist. ${SAMPLE}</p><div class="tablewrap"><table><thead><tr><th>Week starting</th><th>Status</th></tr></thead><tbody>${avail.map(a => `<tr><th scope="row" style="font-weight:500">${a.w.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}</th><td>${a.s === 'free' ? 'Free' : a.s === 'booked' ? '<span class="tag">Booked</span> Waitlist open' : '<span class="tag">Waitlist only</span>'}</td></tr>`).join('') || '<tr><td colspan="2">Pick valid dates.</td></tr>'}</tbody></table></div></div></div>`;
    const lf = S.leads.filter(l => S.filter === 'all' || l.status === S.filter);
    const leads = `<div class="bignum" style="margin-bottom:12px"><div><b>12,400</b><span>Viewable impressions ${'(sample)'}</span></div><div><b>310</b><span>Card opens (sample)</span></div><div><b>64</b><span>Forms started (sample)</span></div><div class="ok"><b>${S.leads.length}</b><span>OTP-verified leads (sample)</span></div></div>
    <div class="toolbar"><div class="field" style="margin:0"><label for="lf">Status</label><select id="lf"><option value="all">All</option>${STATUSES.map(s => `<option ${S.filter === s ? 'selected' : ''}>${s}</option>`).join('')}</select></div><button class="btn ghost" id="lexp" type="button">Export CSV</button></div>
    <div class="scroller"><div class="tablewrap"><table><thead><tr><th>Received (IST)</th><th>Lead</th><th>Page, slot</th><th>Device, city</th><th>Status</th><th>Follow-up</th><th>Note</th></tr></thead><tbody>${lf.map(l => { const i = S.leads.indexOf(l); return `<tr><td>${esc(l.at)}</td><td><strong>${esc(l.name)}</strong><br>${esc(l.phone)}</td><td>${esc(l.page)}, ${esc(l.slot)}</td><td>${esc(l.dev)}, ${esc(l.city)}</td>
    <td><label class="sr" for="st${i}" style="position:absolute;left:-999px">Status for ${esc(l.name)}</label><select id="st${i}" data-st="${i}" style="min-height:40px">${STATUSES.map(s => `<option ${l.status === s ? 'selected' : ''}>${s}</option>`).join('')}</select></td>
    <td><label class="sr" for="fu${i}" style="position:absolute;left:-999px">Follow-up date for ${esc(l.name)}</label><input id="fu${i}" type="date" data-fu="${i}" value="${l.follow}" style="min-height:40px"></td>
    <td><label class="sr" for="nt${i}" style="position:absolute;left:-999px">Note for ${esc(l.name)}</label><input id="nt${i}" data-nt="${i}" value="${esc(l.note)}" placeholder="Add a note" style="min-height:40px;width:150px"></td></tr>`; }).join('') || '<tr><td colspan="7"><div class="empty">No leads with this status.</div></td></tr>'}</tbody></table></div></div>
    <p class="sub" style="margin-top:8px">The advertiser sees contact details, time, page, device type and city-level location. The raw device fingerprint stays internal (proposal, pending Nash).</p>`;
    $('#view').innerHTML = `<nav class="crumbs" aria-label="Breadcrumb"><span>Ads Manager</span></nav><h1>Ads Manager</h1><p class="headline" style="max-width:48ch">Book a Sponsored slot and follow your leads ${SAMPLE}</p>
    <div class="toolbar"><div class="seg" role="tablist" aria-label="Ads Manager sections"><button role="tab" type="button" aria-selected="${S.tab === 'book'}" data-tab="book">Booking</button><button role="tab" type="button" aria-selected="${S.tab === 'leads'}" data-tab="leads">Leads</button></div></div>
    <div role="tabpanel">${S.tab === 'book' ? book : leads}</div>`;
    $$('[data-tab]').forEach(b => b.onclick = () => { S.tab = b.dataset.tab; draw(); });
    const bind = (id, k) => { const e = $(id); e && (e.onchange = () => { S[k] = e.value; S.done = false; draw(); $(id).focus(); }); };
    bind('#bp', 'page'); bind('#bs', 'slot'); bind('#bf', 'from'); bind('#bt', 'to');
    const f = $('#bk'); f && (f.onsubmit = e => { e.preventDefault(); S.done = true; draw(); });
    const lf2 = $('#lf'); lf2 && (lf2.onchange = () => { S.filter = lf2.value; draw(); $('#lf').focus(); });
    $$('[data-st]').forEach(s => s.onchange = () => { S.leads[+s.dataset.st].status = s.value; });
    $$('[data-fu]').forEach(s => s.onchange = () => { S.leads[+s.dataset.fu].follow = s.value; });
    $$('[data-nt]').forEach(s => s.onchange = () => { S.leads[+s.dataset.nt].note = s.value; });
    const ex = $('#lexp'); ex && (ex.onclick = () => csvDownload('leads-sample.csv', [['received_ist', 'name', 'phone_masked', 'page', 'slot', 'device', 'city', 'status', 'follow_up', 'note'], ...S.leads.map(l => [l.at, l.name, l.phone, l.page, l.slot, l.dev, l.city, l.status, l.follow, l.note])]));
  };
  draw();
}
