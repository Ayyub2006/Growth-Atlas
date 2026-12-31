import SearchBox from "@/components/SearchBox";
/* The board site header (identical to the one in components/tpl/boards/City.tsx): logo, "Site sections" nav, theme toggle, preview pill.
   Pages built on the report template render it so State, City and Area share one chrome (the global header is hidden by `.tpl-board`). */
import ThemeToggle from "@/components/ThemeToggle";
import { chrome } from "@/lib/boards/common";

export default function BoardHeader() {
  const c = { ...chrome(), nav: chrome().nav };
  return (
    <header role="banner" style={{borderBottom:"1px solid var(--k-border-1A2B42)"}}><div className="b-w b-nv" style={{display:"flex",flexWrap:"wrap",alignItems:"center",gap:"8px 26px",paddingTop:"12px",paddingBottom:"12px"}}><a href={c.links.main} style={{display:"flex",alignItems:"center",gap:"10px",color:"var(--k-text-FFFFFF)"}}><svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><rect x="1" y="17" width="7" height="12" rx="2" fill="#2FC4B5" /><rect x="11.5" y="9" width="7" height="20" rx="2" fill="#FFC857" /><rect x="22" y="1" width="7" height="28" rx="2" fill="#F0825A" /></svg><span className="b-h" style={{fontSize:"20px",fontWeight:"700"}}>Growth Atlas</span></a><div className="b-hs"><SearchBox inputId="board-search" /></div><nav aria-label="Site sections" style={{display:"flex",flexWrap:"wrap",gap:"0 24px",marginLeft:"auto"}}><a href={c.links.main}>India</a><a href={c.nav.states}>States</a><a href={c.nav.cities} style={{color:"var(--k-text-FFC857)",borderBottom:"2px solid var(--k-border-FFC857)"}}>Cities</a><a href={c.nav.areas}>Areas</a><a href={c.links.area+"#budget"}>Budget Lens</a><a href={c.links.main+"#read"}>Method</a></nav><ThemeToggle />{c.pill ? <><span style={{fontSize:"12px",fontWeight:"700",color:"var(--k-text-0A1424)",background:"var(--k-bg-FFC857)",borderRadius:"99px",padding:"6px 12px"}}>{c.pill}</span></> : null}</div></header>
  );
}
