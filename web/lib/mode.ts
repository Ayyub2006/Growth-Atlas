/** Site mode. Preview (default): the edge sends noindex everywhere and pages carry a Preview pill. Data-public
 *  (DATA_PUBLIC=true, or the full commercial PUBLIC_LAUNCH=true): measured pages are indexable. Commercial surfaces are a
 *  separate API switch (COMMERCIAL_LIVE) and stay off in data-public mode. Read per request, never at build time. */
export const dataPublic = (): boolean => process.env.DATA_PUBLIC === "true" || process.env.PUBLIC_LAUNCH === "true";
