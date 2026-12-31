// The Ahmedabad locality list as plain HTML (no React tree to hydrate) plus the ~2 KB script that makes it interactive.
// Why a string and not JSX: the 80-row table was the largest single hydration cost on a Moto G4 class CPU. React skips the
// children of a `dangerouslySetInnerHTML` element when it hydrates, so the table costs the browser only the HTML parse.
// Every dynamic value is escaped here; the markup contains nothing but data attributes, text and same-origin links.
import type { LocalityCard } from "./api";
import { count, dmy } from "./format";
import { formatPriceTyped } from "./price";

export const esc = (s: string): string => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

export type SortKey = "name" | "projects" | "pipeline";
export const MAX_COMPARE = 3;

/**
 * The compare tray's URL state, shared by the page script and the unit tests (the tests run this text in a vm).
 * parseCompare reads `?compare=a,b,c`: slugs are lower-cased, unknown ones and repeats are dropped BEFORE the cap, so a bad
 * slug never takes one of the MAX places. compareSearch is the inverse and keeps every other query parameter.
 */
export const COMPARE_JS = `function parseCompare(search,known,max){var m=/[?&]compare=([^&]*)/.exec(search||''),out=[];if(!m)return out;
var raw;try{raw=decodeURIComponent(m[1].replace(/\\+/g,' '))}catch(e){return out}var parts=raw.split(',');
for(var i=0;i<parts.length&&out.length<max;i++){var s=parts[i].trim().toLowerCase();if(s&&known[s]===true&&out.indexOf(s)<0)out.push(s)}return out}
function compareSearch(search,slugs){var rest=(search||'').replace(/^\\?/,'').split('&').filter(function(p){return p&&p.split('=')[0]!=='compare'});
var all=(slugs.length?['compare='+slugs.join(',')]:[]).concat(rest);return all.length?'?'+all.join('&'):''}`;

const num = (v: number | null): number => v ?? -1;

type Indexed = { c: LocalityCard; i: number };
/** The same ordering the script applies in the browser: ties keep the API order whatever the direction. */
export function orderRows(cards: LocalityCard[], sort: SortKey, dir: 1 | -1): Indexed[] {
  const key = { name: (c: LocalityCard) => c.name, projects: (c: LocalityCard) => num(c.supply.projects.value), pipeline: (c: LocalityCard) => num(c.supply.projects_future_completion.value) }[sort];
  return cards.map((c, i) => ({ c, i })).sort((a, b) => { const x = key(a.c), y = key(b.c); return (x > y ? 1 : x < y ? -1 : 0) * dir || a.i - b.i; });
}

export function toolbarHtml(): string {
  return `<div class="field" style="margin:0;flex:1 1 220px;max-width:320px"><label for="locq">Search localities</label><input id="locq" type="search" placeholder="Type a locality" autocomplete="off"></div>`
    + `<div class="seg only-narrow" role="group" aria-label="View"><button type="button" data-view-btn="map" aria-pressed="false" title="Show map">Map</button><button type="button" data-view-btn="list" aria-pressed="true">List</button></div>`;
}

const head = (key: SortKey, label: string, cls = "", sorted = false): string =>
  `<th scope="col" role="columnheader"${cls ? ` class="${cls}"` : ""} aria-sort="${sorted ? "descending" : "none"}" data-th="${key}"><button type="button" data-sort="${key}">${label}</button></th>`;

export function listHtml(cards: LocalityCard[], city: string): string {
  const rows = orderRows(cards, "projects", -1).map(({ c, i }) =>
    `<tr role="row" data-key="${esc(c.name.toLowerCase())}" data-name="${esc(c.name)}" data-i="${i}" data-asof="${esc(dmy(c.supply.projects.as_of))}" data-n="${num(c.supply.projects.value)}" data-f="${num(c.supply.projects_future_completion.value)}">`
    + `<th scope="row" role="rowheader"><a href="${esc(c.url)}">${esc(c.name)}</a></th>`
    + `<td class="num" role="cell">${count(c.supply.projects.value)}</td><td class="num" role="cell">${count(c.supply.projects_future_completion.value)}</td>`
    + `<td role="cell">${esc(formatPriceTyped(c.price))}</td>`
    + `<td role="cell"><label class="check" style="margin:0"><input type="checkbox" value="${esc(c.slug)}" aria-label="Compare ${esc(c.name)}"></label></td></tr>`).join("");
  return `<h2 class="only-wide" style="margin-bottom:8px">Localities</h2><div class="scroller"><div class="tablewrap"><table role="table">`
    + `<caption class="hide-sr">Localities in ${esc(city)}. Counts are projects from the GujRERA export; a blank count is not known, not zero. Prices are flat prices unless a house or plot is named.</caption>`
    + `<thead role="rowgroup"><tr role="row">${head("name", "Locality")}${head("projects", "Projects", "num", true)}${head("pipeline", "Future completion", "num")}<th scope="col" role="columnheader">Price (₹/sqft)</th><th scope="col" role="columnheader">Compare</th></tr></thead>`
    + `<tbody role="rowgroup">${rows}<tr data-empty hidden><td colspan="5"><div class="empty">No locality matches that search.</div></td></tr></tbody></table></div></div>`
    + `<p role="status" class="sub" data-note></p>`;
}

/**
 * Runs once, as soon as the HTML is parsed (it only touches nodes React never hydrates). Search, sort, the compare tray and the
 * Map/List switch live here; the map is a separate React island and talks to this script with two window events:
 *   atlas:visible {detail: names[] | null}   the rows left after a search (null = all)
 *   atlas:hot     {detail: {name, from}}     the row or pin the pointer or focus is on
 */
export const ISLAND_JS = `(function(){
${COMPARE_JS}
function boot(){var root=document.querySelector('[data-explorer]');if(!root||root.__ra)return;root.__ra=1;
var q=root.querySelector('#locq'),tb=root.querySelector('tbody'),empty=tb.querySelector('[data-empty]'),note=root.querySelector('[data-note]'),tray=root.querySelector('[data-tray]');
var rows=[].slice.call(tb.querySelectorAll('tr[data-key]')),heads=[].slice.call(root.querySelectorAll('th[data-th]')),byName={},bySlug={};
rows.forEach(function(r){byName[r.dataset.name]=r;bySlug[r.querySelector('input').value]=r});
var known={};Object.keys(bySlug).forEach(function(k){known[k]=true});
var sort='projects',dir=-1,cmp=[],hot=null,MAX=${MAX_COMPARE};
function fire(n,d){window.dispatchEvent(new CustomEvent(n,{detail:d}))}
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
function filter(){var s=q.value.toLowerCase(),vis=[],n=0;
rows.forEach(function(r){var ok=!s||r.dataset.key.indexOf(s)>-1;r.hidden=!ok;if(ok){n++;vis.push(r.dataset.name)}});
empty.hidden=n>0;window.__raVisible=s?vis:null;fire('atlas:visible',window.__raVisible)}
function doSort(k){dir=sort===k?-dir:(k==='name'?1:-1);sort=k;
var f=k==='name'?'name':k==='projects'?'n':'f';
rows.sort(function(a,b){var x=f==='name'?a.dataset.name:+a.dataset[f],y=f==='name'?b.dataset.name:+b.dataset[f];return (x>y?1:x<y?-1:0)*dir||a.dataset.i-b.dataset.i});
rows.forEach(function(r){tb.insertBefore(r,empty)});
heads.forEach(function(h){h.setAttribute('aria-sort',h.dataset.th===k?(dir>0?'ascending':'descending'):'none')})}
function setHot(name,from){if(hot&&byName[hot])byName[hot].removeAttribute('data-hot');hot=name;if(name&&byName[name])byName[name].setAttribute('data-hot','1');if(from==='list')fire('atlas:hot',{name:name,from:'list'})}
function say(t){note.textContent=t}
function url(){try{history.replaceState(null,'',location.pathname+compareSearch(location.search,cmp)+location.hash)}catch(e){}}
function draw(){tray.textContent='';tray.hidden=!cmp.length;url();if(!cmp.length)return;
var w=el('div','wrap'),h=el('div','cmphead'),g=el('div','cmpgrid'),clear=el('button','btn ghost','Clear'),cp=el('button','btn ghost','Copy comparison link'),bar=el('div','cmpbar');
h.appendChild(el('strong','','Compare ('+cmp.length+' of '+MAX+')'));clear.type='button';clear.dataset.clear='1';cp.type='button';cp.dataset.copy='1';bar.appendChild(cp);bar.appendChild(clear);h.appendChild(bar);
cmp.forEach(function(s){var r=bySlug[s],d=el('div'),st=el('strong'),a=el('a','',r.dataset.name),x=el('button','iconbtn mini'),kv=el('dl','kv'),known=r.dataset.n!=='-1';
a.href=r.querySelector('a').getAttribute('href');st.appendChild(a);d.appendChild(st);
x.type='button';x.dataset.remove=s;x.setAttribute('aria-label','Remove '+r.dataset.name);
x.innerHTML='<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>';
d.appendChild(x);
kv.appendChild(el('dt','','Price'));kv.appendChild(el('dd','',r.cells[3].textContent));
kv.appendChild(el('dt','','Projects'));var pd=el('dd','',r.cells[1].textContent+(known?' projects, not units':''));
pd.appendChild(el('span','src',known?'GujRERA, as of '+r.dataset.asof:'GujRERA: not known'));kv.appendChild(pd);
kv.appendChild(el('dt','','Future completion'));kv.appendChild(el('dd','',r.cells[2].textContent));
d.appendChild(kv);g.appendChild(d)});
w.appendChild(h);w.appendChild(g);tray.appendChild(w)}
function fallbackCopy(t){var a=document.createElement('textarea');a.value=t;a.setAttribute('readonly','');a.style.cssText='position:fixed;opacity:0';document.body.appendChild(a);a.select();var ok=false;try{ok=document.execCommand('copy')}catch(e){}document.body.removeChild(a);return ok}
function copyLink(){var t=location.origin+location.pathname+compareSearch(location.search,cmp);
function done(ok){say(ok?'Comparison link copied.':'Copy failed. The link is in the address bar: '+t)}
if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t).then(function(){done(true)},function(){done(fallbackCopy(t))});else done(fallbackCopy(t))}
function drop(s){cmp=cmp.filter(function(x){return x!==s});bySlug[s].querySelector('input').checked=false;say('');draw()}
q.addEventListener('input',filter);
root.addEventListener('click',function(e){var t=e.target.closest&&e.target.closest('button');if(!t)return;
if(t.dataset.sort)doSort(t.dataset.sort);
else if(t.dataset.viewBtn){root.dataset.view=t.dataset.viewBtn;root.querySelectorAll('[data-view-btn]').forEach(function(b){b.setAttribute('aria-pressed',String(b===t))})}
else if(t.dataset.remove)drop(t.dataset.remove);
else if(t.dataset.copy)copyLink();
else if(t.dataset.clear){cmp.slice().forEach(drop)}});
tb.addEventListener('change',function(e){var c=e.target;if(c.type!=='checkbox')return;
if(c.checked){if(cmp.length>=MAX){c.checked=false;say('The compare tray holds up to '+MAX+' areas.');return}say('');cmp.push(c.value)}
else cmp=cmp.filter(function(x){return x!==c.value});draw()});
function rowOf(e){return e.target.closest&&e.target.closest('tr[data-key]')}
tb.addEventListener('mouseover',function(e){var r=rowOf(e);if(r)setHot(r.dataset.name,'list')});
tb.addEventListener('mouseleave',function(){setHot(null,'list')});
tb.addEventListener('focusin',function(e){var r=rowOf(e);if(r)setHot(r.dataset.name,'list')});
tb.addEventListener('focusout',function(){setHot(null,'list')});
window.addEventListener('atlas:hot',function(e){if(e.detail.from==='map')setHot(e.detail.name,'map')});
var fromUrl=/[?&]compare=/.test(location.search);
cmp=fromUrl?parseCompare(location.search,known,MAX):[];
rows.forEach(function(r){var i=r.querySelector('input');if(fromUrl)i.checked=cmp.indexOf(i.value)>-1;else if(i.checked&&cmp.length<MAX)cmp.push(i.value)});
if(cmp.length)draw();else if(fromUrl)url();if(q.value)filter()}
boot();
// A recoverable React hydration error (seen on about 1 page in 5 under load, on every page type) re-creates the explorer's DOM and
// orphans the listeners bound above; boot again on the fresh nodes, which restores the tray from ?compare=.
try{var mo=new MutationObserver(boot);mo.observe(document.body,{childList:true,subtree:true});setTimeout(function(){mo.disconnect()},15000)}catch(e){}
})();`;
