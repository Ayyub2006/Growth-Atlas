Unable to find image 'node:22-slim' locally
22-slim: Pulling from library/node
71b5e3e9b037: Pulling fs layer
113023ab6545: Pulling fs layer
7b4a092553c1: Pulling fs layer
b1dd3d113aab: Pulling fs layer
6eed964225b6: Pulling fs layer
71b5e3e9b037: Download complete
113023ab6545: Download complete
6eed964225b6: Download complete
7b4a092553c1: Download complete
b1dd3d113aab: Download complete
bc171a3f1e78: Download complete
2f79f1946ad1: Download complete
b1dd3d113aab: Pull complete
113023ab6545: Pull complete
7b4a092553c1: Pull complete
71b5e3e9b037: Pull complete
6eed964225b6: Pull complete
Digest: sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070
Status: Downloaded newer image for node:22-slim
Modern Web Guidance legacy-scan — /src/app, /src/components
Found 51 modernization opportunities across 5 guides (scanned 38 guides with deterministic rules; ~20% of the guidance corpus):
Note: Static analysis results are provisional — verify against the Keep/Drop criteria below.

* custom-text-decorations (1 finding)
  Use native CSS text-decoration shorthand, text-decoration-thickness, and text-underline-offset instead of border-bottom and padding-bottom underline hacks.
  Keep when: CSS border-bottom and padding-bottom underline simulation on inline text or link selectors paired with text-d…
  Drop when: Block-level container borders (cards, tables, panels, modals, headers, footers); Tab navigation component act…
  - /src/app/dash.css:27
    .hb-k a{color:inherit;text-decoration:none;border-bottom:1px dotted currentColo…

* dark-mode (2 findings)
  Stylesheets overriding colors in @media (prefers-color-scheme: dark) without color-scheme should use color-scheme: light dark and light-dark().
  Keep when: CSS rules duplicate theme properties inside @media (prefers-color-scheme: dark) without declaring color-schem…
  Drop when: The stylesheet already declares color-scheme: light dark on :root, html, or container elements; The styleshee…
  - /src/app/board-theme.css:116
    @media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  - /src/app/brand.css:29
    @media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .hero2 .eyeb…

* dark-mode-toggle (2 findings)
  Dark mode toggles that persist theme overrides in localStorage and toggle root .dark classes or data-theme attributes should update <meta name="color-scheme"> ("light dark", "light", "dark") paired with CSS color-scheme and light-dark().
  Keep when: JavaScript implements a user-facing dark/light theme override stored in localStorage and applies it by toggli…
  Drop when: The code already updates <meta name="color-scheme"> content ("light dark", "light", "dark"); The code only re…
  - /src/components/ThemeKeeper.tsx:13
    root.dataset.theme = t;
  - /src/components/ThemeToggle.tsx:8
    root.dataset.theme = next;

* ime-safe-enter-submit (2 findings)
  Flag keydown event listeners on inputs or textareas intercepting Enter (event.key or event.code "Enter") to submit forms, send messages, or trigger actions without checking event.isComposing or event.keyCode === 229, breaking IME input in CJK languages.
  Keep when: Keydown event listeners on inputs or textareas checking event.key === "Enter" or event.code === "Enter" to tr…
  Drop when: Keyup or keypress event listeners (composition has already ended by keyup); Handlers that check event.isCompo…
  - /src/components/atlas/LensControls.tsx:38
    onChange={(e) => setDraft(e.target.value)} onBlur={commit} onKeyDown={(e) => {…
  - /src/components/BudgetLens.tsx:102
    <input id="bl-b" type="number" min={MIN_LAKH} max={MAX_LAKH} step={5} value={dr…

* js (44 findings)
  Replace shallow-copy array sorting, reversing, and reverse search with toSorted(), toReversed(), findLast(), and findLastIndex().
  Keep when: Array (or TypedArray via .slice()) copied via [...arr], arr.slice(), arr.slice(0), or arr.concat()
  Drop when: Spread [...x] on non-Array iterable (Set, Map, NodeList, HTMLCollection, DOMTokenList, FileList, arguments, s…
  - /src/app/[state]/page.tsx:101
    const ranked = [...items].sort((a, b) => b.value - a.value);
  - /src/components/atlas/AreaBriefBlocks.tsx:73
    for (const c of [...charts].sort((x, y) => y.w - x.w)) {
  - /src/components/atlas/AreasTable.tsx:18
    const sorted = useMemo(() => [...rows].sort((a, b) => {
  - /src/components/atlas/AreaSupplyInsights.tsx:27
    const types = [...loc.types].sort((a, b) => b.projects - a.projects);
  - /src/components/atlas/CityDashboard.tsx:33
    const median = (a: number[]) => { const s = [...a].sort((x, y) => x - y), m = s…
  ... and 39 more findings

Retrieve a guide: npx modern-web-guidance retrieve <guide-id>
npm notice
npm notice New major version of npm available! 10.9.9 -> 12.2.3
npm notice Changelog: https://github.com/npm/cli/releases/tag/v12.2.3
npm notice To update run: npm install -g npm@12.2.3
npm notice
