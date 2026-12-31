// One short claim per page, built from live numbers (never typed in). Each stays within CLAIM_MAX characters so it reads in
// two lines on a 360 px phone; the source and date sit on the data chips beside it, not in the sentence.
import { inr } from "./format";

export const CLAIM_MAX = 70;
const within = (s: string, fallback: string): string => (s.length <= CLAIM_MAX ? s : fallback);

// The claim never restates chip 1: the chips carry the figures, the claim says what they mean or what is missing.
export function indiaClaim(rose: number, measured: number): string {
  if (measured <= 0) return "Housing evidence for India is being loaded";
  const share = rose / measured;
  const lead = share > 0.5 ? "Most measured cities rose" : share === 0 ? "No measured city rose" : "Fewer than half of measured cities rose";
  return within(`${lead} over the year; no price level per sqft yet`, `${lead} over the year`);
}

/** A state with city price indices but no district data. */
export function stateIndexClaim(state: string, cities: number): string {
  return within(`${state}: price direction for ${cities} ${cities === 1 ? "city" : "cities"}`, `${cities} ${cities === 1 ? "city" : "cities"} with a price index`);
}

export function stateClaim(state: string, top: { name: string; n: number } | null): string {
  if (!top) return `${state}: district counts are not published yet`;
  return within(`${top.name} leads with ${inr(top.n)} future-dated projects`, `${inr(top.n)} future-dated projects lead the state`);
}

/** A city the price indices cover but where no locality data exists yet. */
export function cityIndexClaim(city: string): string {
  return within(`${city}: city price direction, no locality data yet`, "City price direction only");
}

export function cityClaim(city: string, localities: number, ranged: number): string {
  return within(`${localities} localities tracked, ${ranged} with a price range`, `${localities} localities tracked, ${ranged} priced`);
}

export function localityClaim(name: string, future: number | null, projects: number | null, priced: boolean): string {
  if (projects === null) return within(`${name} is being tracked: no matched projects yet`, "Tracking: no matched projects yet");
  if (future === null) return within(`${name}: ${projects} projects, future dates not known`, `${projects} projects, future dates not known`);
  return priced ? within(`${name}: asking range and projects`, "Asking range and projects") : within(`${name} has project counts but no asking price yet`, "Project counts, no asking price yet");
}
