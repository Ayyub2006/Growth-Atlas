/** Pilot gate (Nash 2026-11-27): the district-market City and Area reports are PARKED behind this flag until the Gujarat, Ahmedabad and Bopal
 *  pilot template is approved. Off by default: production keeps the existing pages. Turn on only with ATLAS_DISTRICT_REPORTS=1 (local QA, or a
 *  deliberate, Nash-approved rollout). Read per request, so no rebuild is needed to flip it. */
export const districtReportsOn = (): boolean => process.env.ATLAS_DISTRICT_REPORTS === "1";
