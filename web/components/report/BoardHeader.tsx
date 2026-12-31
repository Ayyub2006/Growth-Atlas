/* Shared header for board pages (.tpl-board): renders the exact same redesigned SiteHeaderNav as the rest of the site,
   so State, City, Area, Developer, and Report pages share one unified header with zero duplication. */
import SiteHeaderNav from "@/components/SiteHeaderNav";
import { chrome } from "@/lib/boards/common";

export default function BoardHeader() {
  const c = chrome();
  return <SiteHeaderNav variant="board" links={c.links} nav={c.nav} pill={c.pill} />;
}
