// First-party analytics emitter (Plan 3 Task 7c, browser side). Plain DOM script, inlined once in the root layout like the consent bar:
// no React, no hydration, no extra request, and nothing in the JS-KB budget (it is HTML, not a chunk). It sends to the same-origin
// collector described in docs/platform/ANALYTICS_COLLECTOR.md (POST /api/v1/t, at most 12 events per batch).
//
// What it sends is exactly what lib/consent-copy.ts discloses: page views with the area or project, the few actions below, masked-by-the-
// server searches with their result count, scroll and time on page, page-speed numbers and page errors. Nothing else, and never a cookie.
// Identity tiers (the server decides; this script only reports the choice):
//   - Do Not Track or Global Privacy Control: no id is ever made or sent; the server stores hourly counts only.
//   - no choice or Reject: consent "unset" / "denied", no vid. The server uses its daily code.
//   - Accept (or a ticked purpose): consent "granted" plus a random id kept in localStorage ("ra-vid"), never a cookie.
//   - Reject or withdrawal: the id is removed here and POST /api/v1/t/forget deletes what was stored under it, AFTER every request that
//     was already in flight, so a late batch cannot recreate the id's rows.
// Other code adds events through `window` event `atlas:track` ({type, ...fields}); only the event types listed in ALLOWED are accepted.
import { CONSENT_KEY, NOTICE_VERSION } from "./consent";

export const VID_KEY = "ra-vid";
export const MAX_BATCH = 12;
/** The id lives 13 months (about 396 days) from the day it is made; after that the next visit deletes it. */
export const VID_DAYS = 396;
export const FLUSH_MS = 4000;
/** Event types a page may emit through atlas:track (the collector knows more; the page uses these). */
export const ALLOWED = ["page_view", "search", "compare_add", "save_area", "locality_select", "map_open", "budget_lens_use", "why_status_open", "project_open", "outbound_click"] as const;

export const ANALYTICS_JS = `(function(){
var w=window,d=document,L=location,N=navigator,K='${CONSENT_KEY}',V='${NOTICE_VERSION}',VK='${VID_KEY}',MAX=${MAX_BATCH},WAIT=${FLUSH_MS};
var OK={${ALLOWED.map((t) => `${t}:1`).join(",")}},Q=[],timer=0,firstBatch=true,chain=Promise.resolve(),lastQ='',forgotten='',errs=0,hidden=false,reported=false;
var dnt=N.doNotTrack==='1'||w.doNotTrack==='1'||N.msDoNotTrack==='1'||N.globalPrivacyControl===true;
function stored(){try{var r=JSON.parse(localStorage.getItem(K));return r&&r.v===V&&r.exp>Date.now()?r:null}catch(e){return null}}
function granted(){var r=stored(),p=r&&r.purposes;return !dnt&&!!(p&&(p.analytics||p.ad_matching))}
var ID=/^[A-Za-z0-9_-]{16,64}$/;
// ra-vid holds {id, exp}: exp is 13 months after the id was made. A bare string from an earlier build counts as expired.
function rawId(){try{var t=localStorage.getItem(VK);if(t===null)return null;var r;try{r=JSON.parse(t)}catch(e){r=t}var i=r&&typeof r==='object'?r.id:r;return typeof i==='string'&&ID.test(i)?i:null}catch(e){return null}}
function vid(make){try{var t=localStorage.getItem(VK);if(t!==null){var r;try{r=JSON.parse(t)}catch(e){r=null}
if(r&&typeof r==='object'&&ID.test(r.id)&&r.exp>Date.now())return r.id;localStorage.removeItem(VK)}
if(!make)return null;var a=new Uint8Array(24);crypto.getRandomValues(a);var v='';for(var i=0;i<24;i++)v+=(a[i]+256).toString(16).slice(1);
localStorage.setItem(VK,JSON.stringify({id:v,exp:Date.now()+${VID_DAYS}*864e5}));return v}catch(e){return null}}
function where(){var p=L.pathname,m=/^\\/([a-z0-9-]+)\\/([a-z0-9-]+)\\/([a-z0-9-]+)\\/?$/.exec(p),o={path:p},q=/^\\/projects\\/([a-z0-9-]{1,80})\\/?$/.exec(p);
if(m&&!/^(account|admin|api|projects|sitemaps|cookies|privacy|terms|design)$/.test(m[1]))o.area=m[1]+'/'+m[2]+'/'+m[3];if(q)o.project=q[1];return o}
// every event is stamped with the tier and id in force WHEN IT HAPPENED; a batch never re-reads storage, so a page_view from before Accept
// can never go out under the new id
function stamp(){if(dnt)return{c:'unset'};if(granted()){var v=vid(true);return v&&v!==forgotten?{c:'granted',v:v}:{c:'denied'}}return{c:stored()?'denied':'unset'}}
function add(type,f){if(!OK[type]&&type!=='engaged_time'&&type!=='scroll_depth'&&type!=='web_vital'&&type!=='js_error')return;
var e=where();for(var k in f)if(f[k]!=null)e[k]=f[k];e.type=type;var t=stamp();Q.push({e:e,c:t.c,v:t.v});if(Q.length>=MAX)flush(false);else if(!timer)timer=setTimeout(function(){flush(false)},WAIT)}
function body(evs,c,v){var b={v:1,consent:c,events:evs};if(c==='granted')b.vid=v;
if(firstBatch){firstBatch=false;if(d.referrer)b.ref=d.referrer.slice(0,500);var u=new URLSearchParams(L.search),s=u.get('utm_source'),m=u.get('utm_medium'),c=u.get('utm_campaign');
if(s||m||c){b.utm={};if(s)b.utm.source=s.slice(0,100);if(m)b.utm.medium=m.slice(0,100);if(c)b.utm.campaign=c.slice(0,100)}}return JSON.stringify(b)}
function post(url,text,beacon){try{if(beacon&&N.sendBeacon&&N.sendBeacon(url,text))return}catch(e){}
chain=chain.then(function(){return fetch(url,{method:'POST',body:text,keepalive:true,headers:{'content-type':'text/plain'}})}).catch(function(){})}
function flush(beacon){if(timer){clearTimeout(timer);timer=0}while(Q.length){var h=Q[0],n=1;while(n<MAX&&n<Q.length&&Q[n].c===h.c&&Q[n].v===h.v)n++;
post('/api/v1/t',body(Q.splice(0,n).map(function(x){return x.e}),h.c,h.v),beacon)}}
function forget(){var v=rawId();if(!v)return;try{localStorage.removeItem(VK)}catch(e){}
forgotten=v;
chain=chain.then(function(){return fetch('/api/v1/t/forget',{method:'POST',body:JSON.stringify({vid:v}),keepalive:true,headers:{'content-type':'text/plain'}})}).catch(function(){})}
// consent change: events recorded before the choice are sent first under THEIR OWN stamped tier (none, no id), then the id is minted
// A withdrawal CANCELS what is queued (those events were recorded under the id being forgotten; the collector keeps a 30-day tombstone for it and would drop them anyway),
// and a later grant always mints a NEW id: forget() removed the old one, and vid(true) only ever reads storage or makes a fresh random value.
w.addEventListener('atlas:consent',function(){if(granted()){flush(false);vid(true)}else{Q.length=0;if(timer){clearTimeout(timer);timer=0}forget()}});
if(!granted())forget();
w.addEventListener('atlas:track',function(e){var x=e.detail||{};if(typeof x.type!=='string')return;var f={};
if(typeof x.q==='string')f.q=x.q.trim().slice(0,200);if(typeof x.n==='number'&&x.n>=0)f.n=Math.floor(x.n);if(typeof x.area==='string')f.area=x.area;if(typeof x.project==='string')f.project=x.project;if(x.props&&typeof x.props==='object')f.props=x.props;add(x.type,f)});
// page views: first load and every client-side navigation (Next uses history.pushState)
var last='';function view(){if(L.pathname===last)return;last=L.pathname;marks={};add('page_view')}
var marks={};['pushState','replaceState'].forEach(function(n){var o=history[n];history[n]=function(){var r=o.apply(this,arguments);setTimeout(view,0);return r}});w.addEventListener('popstate',function(){setTimeout(view,0)});
// compare tray: a ticked box that the tray accepted (the tray un-ticks it when full, before this runs)
d.addEventListener('change',function(e){var t=e.target;if(!t||t.type!=='checkbox'||!t.checked||!t.closest||!t.closest('[data-explorer] tbody')||!/^[a-z0-9-]{1,40}$/.test(t.value))return;
var m=/^\\/([a-z0-9-]+)\\/([a-z0-9-]+)\\/?$/.exec(L.pathname);add('compare_add',m?{area:m[1]+'/'+m[2]+'/'+t.value}:null)});
// the locality filter on a city page: a search once the visitor pauses, with the number of rows left (0 when none match)
var sTimer=0;w.addEventListener('atlas:visible',function(e){clearTimeout(sTimer);sTimer=setTimeout(function(){var i=d.getElementById('locq'),q=i&&i.value.trim();
if(!q||q.length<2||q===lastQ)return;lastQ=q;var n=e.detail?e.detail.length:d.querySelectorAll('[data-explorer] tbody tr[data-key]').length;add('search',{q:q.slice(0,200),n:n})},900)});
// scroll depth (25, 50, 75, 100 once each per page view) and time on page (visible time only)
var vis=d.visibilityState==='visible'?Date.now():0,eng=0;
w.addEventListener('scroll',function(){var h=d.documentElement,t=h.scrollHeight-h.clientHeight;if(t<=0)return;var p=Math.round((h.scrollTop+h.clientHeight)/h.scrollHeight*100);
[25,50,75,100].forEach(function(x){if(p>=x&&!marks[x]){marks[x]=1;add('scroll_depth',{pct:x})}})},{passive:true});
// page speed, reported once when the page is hidden: LCP, CLS (largest session window) and INP (slowest interaction)
var lcp=null,cls=0,win=0,winEnd=0,winStart=0,inp=null;
function watch(type,fn,x){try{new PerformanceObserver(function(l){l.getEntries().forEach(fn)}).observe(Object.assign({type:type,buffered:true},x||{}))}catch(e){}}
watch('largest-contentful-paint',function(e){lcp=e.startTime});
watch('layout-shift',function(e){if(e.hadRecentInput)return;if(e.startTime-winEnd>1000||e.startTime-winStart>5000){win=0;winStart=e.startTime}win+=e.value;winEnd=e.startTime;if(win>cls)cls=win});
watch('event',function(e){if(e.interactionId||e.name==='click'||e.name==='keydown'||e.name==='pointerdown')inp=Math.max(inp||0,e.duration)},{durationThreshold:40});
w.addEventListener('error',function(e){if(errs++>=3)return;var pr={err:String(e.message||'error').replace(/[^A-Za-z0-9_.: -]/g,'').slice(0,64)||'error'};if(/hydrat|418|423|425/i.test(String(e.message||'')))pr.mut=String((w.__mut||[]).join(' ')).replace(/[^A-Za-z0-9_.: -]/g,'').slice(0,64)||'none';add('js_error',{props:pr})});
function leave(){if(vis){eng+=Date.now()-vis;vis=0}if(eng>=1000){add('engaged_time',{ms:Math.min(eng,36e5)});eng=0}
if(!reported){reported=true;if(lcp!=null)add('web_vital',{name:'LCP',value:Math.round(lcp)});add('web_vital',{name:'CLS',value:Math.round(cls*1e4)/1e4});if(inp!=null)add('web_vital',{name:'INP',value:Math.round(inp)})}
flush(true)}
d.addEventListener('visibilitychange',function(){if(d.visibilityState==='hidden'){hidden=true;leave()}else{hidden=false;vis=Date.now()}});
w.addEventListener('pagehide',leave);
view()
})();`;
