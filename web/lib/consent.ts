// Visitor consent (Plan 3 Task 7c addendum). One compact bar on the first visit: Accept, Reject and Manage with equal weight.
// The choice is kept in localStorage only (no cookie of any kind before or after the choice) for 12 months, a PRODUCT POLICY
// and not a statutory maximum, and it is asked again when NOTICE_VERSION changes. DPDP Act sections 3 to 17 are not yet in
// force; we follow the section 6 standard now (specific, unticked, withdrawable, not bundled with the Terms).
//
// INTEGRATION POINT: there is no anonymous consent endpoint yet. Every choice fires `window` event `atlas:consent` with the
// stored record as `detail`; the analytics backend (Task 7c) subscribes to it, POSTs the record to its consent ledger and sets
// or deletes its visitor id. Until it exists nothing here leaves the browser.
// Bumped to draft-2 when the notice began to say plainly what is recorded before a choice: everyone is asked again.
export const NOTICE_VERSION = "2026-11-25-draft-2";
export const CONSENT_KEY = "ra-consent";
export const CONSENT_DAYS = 365;
export const PURPOSES = [
  { id: "analytics", label: "Remember repeat visits", detail: "A first-party visitor id (13 months) and coarse city and state from your IP, to count visits per day, week and month." },
  { id: "ad_matching", label: "Match ads to areas I view", detail: "The areas and projects you view build an interest profile used to pick which sponsored placements you see. Advertisers never receive it." },
] as const;

/** Head script: decides, before first paint, whether the bar shows. No bar markup depends on React. */
export const CONSENT_INIT_JS = `try{var r=JSON.parse(localStorage.getItem('${CONSENT_KEY}'));document.documentElement.dataset.consent=r&&r.v==='${NOTICE_VERSION}'&&r.exp>Date.now()?'set':'ask'}catch(e){document.documentElement.dataset.consent='ask'}`;

/**
 * Behaviour of the bar and of the footer "Privacy choices" link. Plain DOM, so the bar works before React hydrates and costs no
 * hydration. The bar is only drawn once this script has run (data-ready, set in height()): the script comes after the bar's last element, so a
 * page that is still streaming in never shows a bar that is missing its buttons and then grows (a 0.058 layout shift on a slow arrival). It never holds on to nodes: every handler looks the bar up when it runs, because React can throw away and re-create
 * the document body when a hydration error recovers (the bar would otherwise point at detached nodes). `window.__atlasConsentSync`
 * recomputes html[data-consent] and the reserved height from storage; ConsentSync calls it after hydration, so a recovered render
 * shows the bar again.
 */
export const CONSENT_BAR_JS = `(function(){
if(!document.getElementById('consent'))return;
var d=document.documentElement,K='${CONSENT_KEY}',V='${NOTICE_VERSION}';
function bar(){return document.getElementById('consent')}
function panel(){return document.getElementById('consent-panel')}
function boxes(){var p=panel();return p?[].slice.call(p.querySelectorAll('input[type=checkbox]')):[]}
function stored(){try{var r=JSON.parse(localStorage.getItem(K));return r&&r.v===V&&r.exp>Date.now()?r:null}catch(e){return null}}
function height(){var b=bar();if(b)b.setAttribute('data-ready','');var ask=d.dataset.consent==='ask',h=ask&&b?b.offsetHeight+'px':'0px';d.style.setProperty('--consent-h',h);if(document.body)document.body.style.paddingBottom=ask?h:'';[].forEach.call(document.querySelectorAll('.cmp'),function(c){c.style.bottom=h})} // --consent-h is a registered NON-inherited property (globals.css): writing it restyles html only, not the whole tree (67-215 ms at 4x CPU on the home Reject tap); body and the compare tray get the value written to them directly
var ro=null;function observe(){var b=bar();if(!window.ResizeObserver||!b)return;if(ro)ro.disconnect();ro=ro||new ResizeObserver(function(){height()});ro.observe(b)} // any growth (More, focus-expand, Manage) re-reserves the page bottom; re-attached in sync() if React recreated the bar
function expand(x){var b=bar();if(!b)return;b.classList.toggle('expanded',x);var t=b.querySelector('[data-consent=more]');if(t)t.setAttribute('aria-expanded',String(x));height()} // labels swap in CSS on aria-expanded: no text is rewritten before hydration
function showPanel(on){var b=bar(),p=panel(),m=b&&b.querySelector('[data-consent=manage]');if(p)p.hidden=!on;if(m)m.setAttribute('aria-expanded',String(on));height()}
function save(choice,all){var now=Date.now(),p={};boxes().forEach(function(b){p[b.value]=all===null?b.checked:all});
var r={v:V,t:now,exp:now+${CONSENT_DAYS}*864e5,choice:choice,purposes:p};
try{localStorage.setItem(K,JSON.stringify(r))}catch(e){}
d.dataset.consent='set';showPanel(false);height();
var m=document.getElementById('main');if(m)m.focus();
window.dispatchEvent(new CustomEvent('atlas:consent',{detail:r}))}
function reopen(){var r=stored();
boxes().forEach(function(b){b.checked=!!(r&&r.purposes&&r.purposes[b.value])});
d.dataset.consent='ask';showPanel(true);var p=panel(),f=p&&p.querySelector('input');if(f)f.focus()}
function sync(){observe();var p=panel();if(d.dataset.consent==='ask'&&p&&!p.hidden)return;d.dataset.consent=stored()?'set':'ask';height()}
window.__atlasConsentSync=sync;
document.addEventListener('click',function(e){var t=e.target.closest&&e.target.closest('[data-consent],[data-consent-open]');if(!t)return;
if(t.hasAttribute('data-consent-open')){reopen();return}
var a=t.dataset.consent;
if(a==='accept')save('accept',true);else if(a==='reject')save('reject',false);else if(a==='save')save('custom',null);else if(a==='manage'){var p=panel();showPanel(p?p.hidden:false)}else if(a==='more'){var b=bar();expand(!(b&&b.classList.contains('expanded')))}});
document.addEventListener('keydown',function(e){var b=bar(),p=panel();
if(e.key==='Escape'&&b&&p&&!p.hidden&&b.contains(e.target)){showPanel(false);var m=b.querySelector('[data-consent=manage]');if(m)m.focus()}});
document.addEventListener('focusin',function(e){if(e.target.closest&&e.target.closest('#consent-text'))expand(true)}); // a keyboard user on a clamped link sees it, and the toggle says so
addEventListener('resize',height);addEventListener('pageshow',sync);observe();height()
})();`;
