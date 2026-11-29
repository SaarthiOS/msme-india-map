# usaciv: UI, app API and extensions spec

Scope: everything outside the core map renderer. All paths are relative to `web/` of the source tree (byte-identical
to https://karpathy.ai/usaciv/). `file:line` refers to that tree. "US" marks theme-coupled behaviour (collected in §12).

Module map (who owns what):

| Area | Files | Wired in |
|---|---|---|
| app API building blocks | `js/app/api.js` (emitter, hash state, modes, docks, map toggles) | `js/main.js:16,609,687,847` |
| URL parse/format | `js/app/urlstate.js` (`parseHash`/`formatHash` used; `initUrlState` at `:30-91` is dead code, superseded by `createHashState`) | `api.js:11` |
| search, share, help | `js/app/search.js`, `share.js`, `help.js` | `main.js:670,783,100` |
| top bar + reports | `js/ui/topbar.js`, `js/ui/yieldReport.js` | `main.js:1257,802` |
| lens dock / picker / legend | `js/ui/lenses.js` | `main.js:493` |
| tooltip | `js/ui/tooltip.js` | `main.js:938-941` |
| city / state quick panel | `js/ui/cityPanel.js`, `statePanel.js`, shared `infoPanel.js` | `main.js:554,564,1242` |
| Almanac | `js/ui/pedia.js` | `main.js:99` |
| minimap | `js/ui/minimap.js` | `main.js:93` |
| DOM icons | `js/ui/icon.js` (`icon(id, emoji)`, `glyph(dataObj)`) | everywhere |
| extension loader | `js/ext/index.js` (`MODULES = cityView, advisors, layers`, `:6`) | `main.js:1270` |
| City View | `js/ext/cityView/*`, `css/cityview.css` | ext |
| Advisors | `js/ext/advisors/*`, `css/advisors.css` | ext |
| Map-art layers | `js/ext/layers/*` | ext |
| Dev tools | `dev/art.html`, `dev/gallery.js`, `dev/trailer.html`, `dev/trailer/*` | standalone pages |

Static DOM skeleton (`index.html:30-85`): `#topbar` (`.brand` ★ "United States", `#yields`, `.search` with
`#search-input`, `#turn`, `.tb-buttons` = `#btn-share`, `#btn-help`, `#btn-pedia`), `canvas#map`, `#tooltip`,
`aside#city-panel`, `#lens-area` (`#lens-picker`, `#legend`, `#lens-dock` = `#btn-res`, `#lens-quick`, `#btn-lenses`),
`#minimap-wrap > canvas#minimap`, `#btn-minimap`, `#search-results`, `#share-pop`, `#yield-report`, `#toast`,
`#announce` (sr-only live region), `#pedia` modal (`#pedia-nav`, `#pedia-body`), `#help` modal, `#loading`
("Surveying the land…", removed at `main.js:1262`; on failure shows the error text at `main.js:1278`).

---

## 1. App API (`window.__app`)

`main.js` builds one `app` object (`main.js:72`, filled at `:1169-1253`), passes it to every `ext/*/index.js`
`install(app)` (`ext/index.js:8-31`, modules fetched in parallel, installed in list order, a failed import is
`console.info` and skipped, a throwing install is logged and skipped) and exposes it as `window.__app` (`main.js:1254`).

### 1.1 Interface listing

```ts
interface App {
  // ---- data (docs/DATA_CONTRACTS.md) ----
  data: { world, cities, states, nation, lenses /*lenses.json*/, resources, sources /*[]*/, counties: null,
          [optional: string]: any };                       // main.js:1171; optional files land here via loadData
  loadData(name: string): Promise<any|null>;               // main.js:1139-1149: name must match /^[a-z0-9_-]+$/ (:39),
                                                           // fetch data/<name>.json once (cached promise), 404/err → null,
                                                           // sets app.data[name], emits "data" {name, data}
  loadCounties(): Promise<any|null>;                       // = loadData("counties") (:1173)
  w; cam; state; cityById: Map<id,city>; lensById: Map<id,lens>;   // prepared world, Camera, mutable view state (:59-63)
  // state = {cities, lens, band, hoverCell, selectedCity, selectedState, showResources,
  //          highlight, resourceFilter, [ext: bannerFocus, cityBadges]}

  // ---- drawing ----
  requestDraw(): void;
  invalidate(): void;                                      // drop static cache + highlight cache, redraw (:1177)
  registerOverlay(o: {id, z, space: "world"|"screen", draw(ctx, cam), snapshot?: bool}): () => void;  // sorted by z;
       // z < 100 draws under the city banners, z >= 100 over them (cityView/mapLayer.js:165-168); share image uses
       // overlays with snapshot && z < 100 (main.js:731)
  unregisterOverlay(idOrObj): void;
  registerStaticLayer(l: {id, z, draw(ctx, vp, w, o), visible?(), sig?(), minRpx?, maxRpx?, hit?(xKm,yKm,Rpx),
       tooltip?(item) → html|{text}|null, click?(item, ev) → bool, warm?(), snapshot?: false}): () => void;
       // drawn inside the cached static map; visibility+sig() are part of the cache key (main.js:107-121)
  unregisterStaticLayer(idOrObj): bool;
  staticLayers(): Layer[];
  layerZ: { WATER:10, LAND:20, GRID:30, GLYPHS:40, RIVERS_BORDERS:50, CITIES:60, FOG:70, RESOURCES:80, LABELS:90 };
                                                           // render/map.js:35-37
  hitLayer(mx, my): {layer: id, item} | null;              // topmost static layer hit, highest z first, only layers
                                                           // active at the current zoom (main.js:872-889)
  setHighlight(h: {cells?: Set, cities?, states?, resources?: Set<resourceIndex>, dimOthers?: bool, color?: css} | null);
  highlightBounds(h = state.highlight): {x0,y0,x1,y1}|null;
  setResourceFilter(f: {types?: Set<typeId>, minValue?: number} | null);
  setShowResources(on: bool);                              // clicks #btn-res when the state differs (:1204-1206)

  // ---- selection, lens, camera ----
  selectCity(cityOrId, {fly = true}): void;                // unknown → clearSelection
  selectState(ref /*index | "TX" | "48" | {index|abbr|fips}*/, {fly = true}): void;   // world.js:402 stateIndex
  clearSelection(): void;
  setLens(idOrLens | null): void;                          // also dock.remember(id) unless a mode is active (:1217-1222)
  setBand(band: [t0, t1] | null): void;                    // ramp units 0..1 (±Infinity = open end)
  flyTo(xKm, yKm, scale = cam.scale, ms = 750): void;      // centres the point in visibleArea() (:430-440)
  fitBounds(x0,y0,x1,y1, {padLeft=24,padRight=24,padTop=24,padBottom=24,maxScale,ms=750}): scale;  // (:466-481)
  home(): void;                                            // fly to the home fit, 750 ms
  visibleArea(): {x0,y0,x1,y1};                            // css px not covered by top bar / docks / panel (:418-427)
  isMobile(): bool;                                        // matchMedia("(max-width: 700px)") (:50)
  cellAt(mx,my): cell|-1; hitResource(mx,my): item|null; hitCity(mx,my): city|null;   // css px

  // ---- events ----
  on(name, fn): () => void; off(name, fn); emit(name, payload): bool;

  // ---- modes + URL ----
  registerMode(name, {enter(params), exit(), onEscape?() → bool}): () => void;
  setMode(name | null, params = {}): bool;
  hasMode(name): bool;
  readonly mode: string | null; readonly modeParams: object | null;      // (:1250-1253)
  hash: { register(key, {get() → string|null, set(v|null)}): () => void,
          update() /*debounced 350 ms*/, soon() /*next task*/, flush() /*now*/, value(key): string|null };

  // ---- DOM hosts ----
  ui: { dock(side: "left"|"right", {width = 380, label}): HTMLElement, undock(side), dockWidth(side): px,
        isDockOpen(side): bool, addTopButton({id, icon, label, onClick(e, btn), title}): HTMLButtonElement,
        toast(msg), addMapToggle({id,label,icon,get,set,title?,default?}): () => void,
        setMapToggle(id, on): bool, mapToggles(): [{id,label,on}], _layout() };
  panels: { city(city, ctx), state(idx, ctx), close(), element: #city-panel };   // replaceable (City View wraps city)

  // ---- built-ins, for the console ----
  search, share, help, lensDock, reports, pedia, minimap, shareInfo(), url, perf, stats();
  // ---- added by extensions ----
  extensions: string[];                                    // installed specs (ext/index.js:29)
  cityView: { open(city, {section?}), close(), city, model };   // cityView/index.js:474
  mapArt: { model, on, layers };                           // layers/index.js:49
  advisors: { list: ADVISORS, open(id, params), current, data(), ensureData() };   // advisors/index.js:340
}
```

### 1.2 Events (emitter: `api.js:18-50`)

Handlers run in registration order; the first one returning `true` stops the rest and makes `emit()` return true.
Thrown errors are caught and logged per handler.

| Event | Payload | Emitted at | Notes |
|---|---|---|---|
| `resize` | `{w, h, dpr, docks?: true}` | `main.js:359`, `:690` | `docks:true` when a dock opened/closed/resized |
| `lens` | lens object or `null` | `main.js:516` | only when the lens changed |
| `select` | `{kind:"city", city}` / `{kind:"state", index, state /*states.json row*/, info /*world.json state*/}` / `null` | `main.js:588-590` | only when the selection signature changes |
| `hover` | `{cell, city, resource, x, y, layer, item}` | `main.js:891-897` | emitted only if someone listens (`:942`); `city` = banner hit or the city on that cell; deduped |
| `camera` | `{x, y, scale, Rpx, moving}` | `main.js:900-915` | throttled to 100 ms while moving + trailing event 120 ms after settle |
| `mapclick` | `{cell, city, resource, state /*owner idx*/, x, y, pointerType, layer, item}` | `main.js:1019-1035` | consumable; fired 260 ms after a tap (double-tap guard) |
| `escape` | `{}` | `main.js:1096` | consumable; after built-in popovers and the active mode |
| `data` | `{name, data}` | `main.js:1144` | each optional file once |
| `mode` | `{name, prev, params}` | `api.js:241` | also hides the tooltip (`main.js:74`) |
| `extensions` | `string[]` | `ext/index.js:30` | after all installs |

Map click resolution (`main.js:988-1045`): tap = pointer moved ≤ 4 px; a second tap within 260 ms and 12 px zooms ×2
and never selects. Otherwise after 260 ms: (no mode) static layer `click()` → `mapclick` handlers → (mode) layer click →
default: city (banner or city tile) → `selectCity`; land → `selectState(owner, {fly: isMobile()})`; elsewhere → clear.
The City View extension consumes city clicks, so clicking a city on the map opens the City View directly (§5).

### 1.3 Modes (`api.js:201-268`)

One active mode. `setMode(name)` calls the old mode's `exit()`, sets current, calls `enter(params)`, emits `mode`,
writes the hash on the next task (`hash.soon`) and redraws. Esc: the active mode's `onEscape()` runs; unless it returns
`true` the mode is left. Registered modes: `"city"` (City View, `cityView/index.js:309`) and `"advisor"` (§6).
Unknown name → `console.warn`, returns false.

### 1.4 URL hash (`api.js:52-197`, `urlstate.js:7-22`, `main.js:596-655`)

Format: `#lens=<id>&city=<cbsa>&state=<ref>&at=<x>,<y>,<z>&<ext keys>`.

| Key | Owner | Value |
|---|---|---|
| `lens` | core | lens id (absent = Terrain) |
| `city` | core | city id (CBSA code, e.g. `35620`) |
| `state` | core | read: FIPS (`48`, `6`), postal (`TX`/`tx`) or name (`Texas`, `_`/`+` = space); written: FIPS, except a selection opened from the hash keeps its original form (`stateHashRef`, `main.js:608,615`) |
| `at` | core | `x,y` = map-km centre rounded; `z` = log2(scale / home-fit scale), 2 decimals with trailing zeros stripped (`urlstate.js:20`); written only once the user has moved (`userMoved`), during a flight its destination |
| `layers` | map toggles | comma list of toggles that are ON; `none` = all off; written only while some toggle differs from its default (`api.js:406-426`) |
| `view` | City View | `city` while the City View is open (`cityView/index.js:423-436`) |
| `advisor` | advisors | `<advisor id>` while a dashboard is open, `council` for the picker; unknown id → council (`advisors/index.js:330-338`) |

Rules: writes are debounced 350 ms and wait while the camera pans/zooms (`busy`, a flight is not busy: `main.js:611`).
A change of lens/city/state/extension values pushes a history entry; camera-only changes replace it (`api.js:94,116`).
`popstate`/`hashchange` re-apply the hash unless it is the one just written. Apply order: lens (and `dock.remember`),
then selection (city wins over state; `fly: !at`), then camera (initial load: set instantly; later: `flyTo` 650 ms);
no `at` and no selection on a later navigation flies home (`main.js:625-654`). Extension keys get `set(value|null)` on
every apply; a key registered after load gets `set()` once in a microtask if present (`api.js:159-179`). Core keys are
reserved (`api.js:160`). The lens band and the open report/picker are not in the URL.

### 1.5 Docks, top buttons, toasts (`api.js:272-370`)

- `dock(side, {width=380, label})`: one `<aside class="panel app-dock app-dock-<side>" role=region>` per side, re-used;
  width `max(200, width)` via `--dock-w`; un-hides it. Layout sets `body --dock-left/--dock-right` (0 on phones, where
  docks are 55vh bottom sheets: `style.css:521`) and `body.dock-open`; a `ResizeObserver` re-runs layout.
  On any change `main.js:onDocksChanged` (`:385-416`) re-frames: from the home view it fits the land into the free area
  (450 ms) and returns home when the last dock closes; otherwise it keeps the old centre of the usable area centred.
- `visibleArea()` (`main.js:418-427`): phones → `{0, 40, w, sheet ? 0.45h : h-56}`; desktop → `x1 = w - dockRight -
  (panel && w > 760 ? 394 : 0)`, `x0 = min(dockLeft, x1-100)`, `y0 = 40` (TOPBAR_H).
- `undock(side)` hides and empties. `addTopButton` inserts before `#btn-share` (extension buttons come first), adds
  `body.tb-ext` (CSS hides labels ≤1720 px and the brand text ≤1320 px, `style.css:203-204`).
- `toast(msg)`: `#toast` for 1800 ms (`main.js:679-686`).

### 1.6 Map toggles (`api.js:374-544`, wired `main.js:846-854`)

Button `#btn-maplayers` (class `lens-btn res-toggle map-layers-btn`) inserted right after `#btn-res` in `#lens-dock`:
terrain icon + "Map" + a count badge `<b class=ml-count>n</b>` when any is on; title "Map layers: roads, rail, military
and more"; aria-label "Map layers (n of N on)"; hidden when no toggles. Popover `#map-layers-pop` (role=menu) in
`#lens-area`: head "Map layers", one `button.ml-row[role=menuitemcheckbox]` per toggle (icon, label, CSS switch).
Click flips `set(!get())`; ArrowUp/Down cycle focus; outside pointerdown closes; Esc closes (`main.js:1093`).
`default` = state when the URL is silent. Ids in `layers=` not yet registered are kept in the URL until their toggle
arrives. `setMapToggle(id, on)` behaves exactly like the menu.

---

## 2. Top bar and yields

### 2.1 Bar (`ui/topbar.js`)

`renderTopbar(nation)` (`:6-24`) renders `statDefs(nation)` (`yieldReport.js:56-80`) as buttons
`.yield[data-report=<key>]` (icon in the stat colour, formatted value, caret). Title: "`<name>`: `<description>` Click
for the report." `#turn` = `Turn <b>{nation.year}</b> · {nation.vintage}` (e.g. "Turn 2025 · ACS 2025 1-year").
Overflow: `#yields.clipped` fade when the row overflows (ResizeObserver); on phones the whole bar scrolls and
`.more-l/.more-r` fade cues are toggled (`:28-49`, MutationObserver re-checks when extensions add buttons).

| Order | key | Label / name | Icon, colour | Value (nation.json) | Format (`fmtStat`, `:48-53`) | Description shown |
|---|---|---|---|---|---|---|
| 1 | `population` | Population | `pop` 👥 `#e8dcc0` | `nation.population` | compact | "Residents (ACS B01003)." (`:72`) |
| 2 | `food` | Food | `y-food` 🌾 `#7fbf3f` | `nation.yields.food` (agriculture workers) | compact | from `yields[].description` |
| 3 | `production` | Production | `y-production` ⚙️ `#d9823b` | workers in manufacturing+construction+mining | compact | " |
| 4 | `gold` | Gold, name "Gold (GDP)" | `y-gold` 💰 `#f2c94c` | `nation.gdp` (fallback `yields.gold`) | money (`$` + compact) | " (BEA) |
| 5 | `science` | Science | `y-science` 🔬 `#4fa3e0` | professional + information workers | compact | " |
| 6 | `culture` | Culture | `y-culture` 🎭 `#b07ce0` | arts workers | compact | " |
| 7 | `unemployment` | Unemployment, name "Unemployment rate" | `unemployment` 😐 `#e8dcc0` | `nation.unemployment` | pct | "Unemployed ÷ civilian labour force (ACS B23025)." |

Yields 2-6 come from `nation.yields[]` in file order (`{key, icon, emoji, label, color, unit, industries[], description}`);
the job-yield ↔ industry mapping lives only in the data (`industries` list).

### 2.2 Yield report ("National report") (`ui/yieldReport.js`)

Pure data half: `buildReport(key, {nation, states, cities, lenses, lensVintage})` (`:146-169`) →
`{key, def, total, totalText, context[], definition, source, breakdown{title, note, groups[{title, rows[]}],
collapseAfter} | null, boards{statesNote, modes[{id, label, hint, states[], metros[]}]}, lens, scope}`.
Leaderboard rows `{rank, kind, ref, name, sub, value, text, exact}`; top `TOP = 8` (`:13`); null values skipped.
Areas: every `states.json` row (index = world.json order) and every city with `metro !== false` (micropolitan areas
are excluded from leaderboards, `:93-95`). Thresholds: `METRO_MIN = 250000` (growth, per-person, specialisation),
`BIG_METRO_MIN = 500000` (unemployment) (`:11-12`).

| Report | Context lines | Breakdown section | Boards (mode `abs` / `rel`) |
|---|---|---|---|
| population (`:171-202`) | "+x.x% since Y (Census population estimates)"; "N employed, p% of residents" | "Population change Y0–Y1": United States (strong), Fastest-growing states (k = min(3, ⌊n/2⌋)), "Shrinking states" if all negative else "Slowest-growing states", same for "metros (250K+)"; tone good/bad by sign | Largest (count3) / Fastest growing (signedPct, metros ≥ 250K; hint "Population change since Y; metros of 250K+ people.") |
| unemployment (`:204-226`) | "About 1 in N people in the labour force is out of work"; "States & DC range from a to b" | "Spread": United States; States: Highest / Median / Lowest; "Large metros (500K+)": same; tone vs U.S. (±3% = neutral) | Highest / Lowest (metros ≥ 500K) |
| gold (`:228-255`) | "$X per person (2024 GDP ÷ 2025 residents)" (year mismatch spelled out); "Year Y, current dollars" | "GDP by industry": all `nation.gdp_by_industry` sorted, sub = share of GDP, collapsed after 8 with "Show all N" / "Show fewer" | Largest GDP / Per person (metros ≥ 250K); tooltip exact in dollars |
| food, production, science, culture (`:257-304`) | "p% of the N employed"; "N per 1,000 residents"; "These industries produce $X of GDP (p%, Y)" | "Workers by industry", note "Employed residents, where they live.", rows = the yield's `industries`, sub "p% of all jobs · GDP $X" | Most workers / Specialisation = (area yield ÷ area employed) ÷ U.S. share, shown "×1.23", sub "p% of jobs", metros ≥ 250K |

Source line: `def.source`; job reports with GDP rows become "`<ACS vintage>` (workers); `<BEA vintage>` (GDP)" (`:271-273`).
`stateScope` (`:113-127`): label "States & DC" when DC is present; if the ranked states' population sum misses ≥0.1% of
the U.S. total, the States tab hint adds "Ranks the N states on the map + DC; Alaska and Hawaii are in the U.S. total
but not ranked." (hard-coded AK/HI, US).

DOM half (`initYieldReports`, `:359-613`): click a stat button toggles `#yield-report` (non-modal popover, under the
bar, left-aligned to the button − 14 px; phones: full width). Layout (`render`, `:393-429`): head (icon, kicker
"National report", h2 name, ✕) → big total in stat colour + context `<ul>` → definition `<p>` → "Source: …" →
breakdown bars (`barsHtml`, width ∝ |value|/max, icon `i-<industry>` with emoji fallback `DISTRICT_ICON`) →
"Leaderboards": role=tablist **States | Metros** (tab remembered across reports; initial "states" if states.json),
mode buttons (aria-pressed), hint, `<ol>` of rank rows (rank, name + muted sub, value, bar; title "Open X (exact)") →
optional related-lens footer → optional advisor buttons.

- Related lens (`LENS_FOR`, `:17`): population→`density`, gold→`income`, food→`farmland`, unemployment→`poverty`; text
  "Related measure, not this total: `<lens.unit>` (`<ACS vintage>`)." + button "Related map: `<name>` lens" → closes and
  calls `onLens(id)` (sets the lens, remembers it).
- Advisor buttons (`ADVISOR_FOR`, `:20-28`, only when `__app.hasMode("advisor")`): population→People; gold→Economy;
  food→Land + "Economy (farming)" `industry=agriculture`; production→"Economy (manufacturing)" + "Energy & Resources";
  science→Knowledge; culture→"Economy (arts)"; unemployment→Prosperity. Label "Open advisor: X", click →
  `setMode("advisor", {id, industry?})`.
- Row click: state → `selectState(idx, {fly})` + focus the panel; city → `selectCity(city, {fly})` + focus (`main.js:802-813`).
- Keyboard: tabs follow WAI-ARIA (←/→/Home/End, `:579-590`); Tab from the open button enters the report; Shift+Tab
  from its first control returns to the button; Tab past the last control closes and moves on (`:545-571`); focus
  anywhere else, pointerdown outside or Esc closes. `app.reports = {open(key), close, toggle(key), build(key), isOpen, key}`.

---

## 3. Lenses UI (`ui/lenses.js`, `main.js:492-525`)

### 3.1 Dock (bottom-left, `#lens-dock`)

Order: `#btn-res` "Resources" (icon `resources`, toggles `state.showResources`, aria-pressed; hidden when there is no
resources layer; key R; `main.js:819-833`) → `#btn-maplayers` "Map" (§1.6) → `#lens-quick` → `#btn-lenses`.

- Quick row (`renderQuick`, `:102-110`): **Terrain** (`{id:null, icon:"terrain", name:"Terrain"}`) + the 3 "recent"
  lenses. Recent list: `localStorage["civusa.recentLenses"]` or default `["density","income","bachelors"]`, unknown ids
  dropped, padded with lenses in file order, max 3 (`:54-88`). Picking from the quick row does not reorder it;
  picking a lens from the picker that is not in the row prepends it (`:130-137`); `remember(id)` (URL, reports,
  `app.setLens` outside a mode) does the same (`:456-461`).
- `#btn-lenses`: icon `layers` + "Lenses" (or the active lens name when it is not in the quick row, then `.active`)
  + "▾"; title "All lenses (L cycles)".
- Keys (`main.js:1121-1125`): L = next, Shift+L = previous over `[Terrain, ...lenses]` in lenses.json order; R =
  resources.

### 3.2 Picker (`#lens-picker`, `renderPicker` `:112-128`)

Header "Choose a lens" + ✕. Sections: "Base map" (Terrain tile, `terrain` icon), then one section per
`lenses.json.groups[]` in file order (`{id, name}`; heading icon `g-<id>`), then "Other" for lenses whose group is
unknown. Tile: icon (20 px), name, a ramp strip (`linear-gradient` of `lens.ramp`; categorical lenses get hard-edged
equal blocks, `:94-96`), title = description. Arrow keys move focus across all tiles (wrap); click picks and closes;
outside pointerdown closes; opening hides the legend (`.behind`).

Shipping lens catalogue (data/lenses.json, groups People, Prosperity, Knowledge, Daily life, Faith, Hazards, Land):

| id | group | name | format | scale | higher_is | source | note (caveat) |
|---|---|---|---|---|---|---|---|
| density | people | Population | int, "people / km²" | log | neutral | acs_5yr | |
| income | prosperity | Income | usd | linear | good | acs_5yr | |
| home | prosperity | Home value | usd | log | neutral | acs_5yr | |
| poverty | prosperity | Poverty | pct | linear | bad | acs_5yr | |
| age | people | Median age | years | linear | neutral | acs_5yr | |
| foreign_born | people | Born abroad | pct | linear | neutral | acs_5yr | |
| bachelors | knowledge | Degrees | pct | linear | good | acs_5yr | |
| broadband | knowledge | Broadband | pct | linear | good | acs_5yr | |
| commute | life | Commute | minutes | linear | bad | acs_5yr | |
| homeownership | life | Homeowners | pct | linear | neutral | acs_5yr | |
| uninsured | life | Uninsured | pct | linear | bad | acs_5yr | |
| forest / farmland / developed | land | Forest / Farmland / Built-up | pct "share of land" | linear | neutral | nlcd | |
| faith | faith | Faith | float "adherents per 100 residents" | linear | neutral | usrc_2020 | yes |
| faith_tradition | faith | Largest tradition | category (7 traditions) | linear | neutral | usrc_2020 | yes |
| amenities | life | Wellbeing | float "index (100 = average county)" | linear | good | cdc_places | yes |
| disasters | hazards | Disasters | int "major-disaster declarations" | linear | bad | fema_declarations | yes |
| veterans | people | Veterans | pct | linear | neutral | acs_5yr | |

### 3.3 Legend (`#legend`, `renderLegend` `:281-319`)

Continuous lens:
1. Head: lens glyph, title, "+/−" details button (`.lg-more`, shown by CSS only while a dock is open, where the legend
   collapses to a compact strip, `style.css:379-387`; state kept for the session), ✕ "Back to terrain" (`onPick(null)`).
2. `.desc` = `lens.description || lens.unit` (clamped to 3 lines).
3. `.lg-note` = `lens.note` when present (the caveat line).
4. `.lg-scale[role=slider tabindex=0]`: `canvas.lg-hist` + `.ramp` gradient + `.band-mark`.
   Histogram (`histogram`, `:183-200`; `drawHist`, `:321-347`): 40 bins over the ramp position `t = lensScale(lens)(v)`
   of every hex with a value **and** `owner >= 0` (mapped land only); bar height `max(1.5, sqrt(count/max) × (H−2))`,
   coloured by `rampColor(ramp, bin centre)`, bins outside the band at alpha 0.22; gold baseline. Cached per lens id.
5. Ticks at t = 0, .25, .5, .75, 1 (`formatLensTick`, `:33-44`): number without a long (> 4 char) unit, counts rounded,
   "0" not "≤ 0.0", "≤ " on the first (unless zero) and "≥ " on the last (the ramp clamps).
6. `.lg-unit` (shown only in the compact strip), then meta: "▲ Higher is better" / "▲ Higher is worse"
   (`higher_is`) + "`unit` · `source`": source = sources.json `title`, or `publisher` when the title is > 44 chars, plus
   `vintage` (falls back to lenses.json vintage) (`sourceLine`, `:202-207`).
7. Hint (aria-live): "Hover or drag the scale to show only that range" → "Showing only A – B" / "≤ X" / "≥ X" /
   "all values".

Band brush (`wireScale`, `:392-442`; `normBand`, `:377-383`): values in ramp units, edges snapped to 1/80
(`QUANT`), a band touching 0 or 1 is opened to ±Infinity (so the top includes values above the domain).
Mouse hover → `[t−0.08, t+0.08]` (`HOVER_HALF`), snapped to the end within 0.04; drag → `[start, t]`; pointerdown →
a narrow `±0.04` band; mouse leave clears; touch: a drag keeps the band, a tap without drag clears it; keyboard ←/↓
−0.05, →/↑ +0.05 around a remembered centre; Esc clears (stops propagation); blur clears. Every change calls
`onBand(band)` → `main.setBand` → `applyLens(w, lens, band)` (out-of-band hexes are dimmed by world.js) + minimap rebuild
+ static re-render (band is in the cache key, `main.js:120`). A lens change resets the band (`main.js:509`).

Categorical lens (`format: "category"`, `:209-278`): values are indices into `lens.categories[]`
(`{name, color?, description?}`), domain `[0, n−1]` linear, colours = ramp stops. Legend = head + desc + note +
`.lg-cats` swatch buttons (colour = `category.color || ramp[k]`, title "description (N hexes)" counting mapped land
hexes) + source + hint "Click a category to show only it" → "Showing only `<name>`". Click toggles the band
`[k/(n−1) − h, k/(n−1) + h]`, h = 0.5/(n−1), ends open (`catBand`).

`formatLensValue(lens, v)` (`:15-28`, also used by tooltips and the share caption): null/NaN → "no data";
`category` → category name; `usd` → "$" + compact; `pct` → `v×100` with 1 decimal under 10% else 0, "%"; `int` →
integer-ish (`intish`: fractional values < 10 keep 1–2 significant digits) + " /km²" when unit starts "people", else
" unit"; `minutes` → "N min"; `years` → "N.N yrs"; `float` → 1 decimal under 10 else compact, + unit; no format: "$"
when the unit contains "$". `lensValueAt(lens, t)` inverts the ramp (log or linear over `domain`).

### 3.4 Tooltip (`ui/tooltip.js`, priority in `main.js:922-943`)

`#tooltip` is positioned at pointer +16 px, clamped 4–8 px inside the window (`show`, `:64-71`). Priority on mouse
move: a city banner hit → `showCityTooltip` (`<b>{city.full}</b><br>` muted "Click to open the city"); else a static
layer item with a non-empty `tooltip(item)` → raw HTML (string) or `{text}`; else a hex → `showCellTooltip`; else hide.
Hidden on pan, click, mode change and pointer leave.

Cell tooltip lines (`:10-48`), joined by `<br>`:
1. If the hex holds a city: **name** · "`popShort` people".
2. Water: **water-type name** (world tables) + " · N m deep" when elev < 0; land: **cover · relief** names (or relief,
   or "Land") + " · N m".
3. Owner ≥ 0: "`County name`, `State name`"; with a lens: lens glyph + "`Lens name`: **formatted value**". Foreign
   (`owner === FOREIGN = −2`): muted "Beyond the borders (not mapped)".
4. Resources (when shown): up to 4 items: coloured type glyph, item name (or type name), muted "· Type · value unit"
   (value `int` below 1e6 else compact); "+N more".
5. Muted action: "Click to open the city" or "Click to open `<State>`".

---

## 4. Selection, search, minimap

### 4.1 Quick panel shell (`ui/infoPanel.js:106-141`)

Both kinds render into `aside#city-panel` (desktop: fixed right, 370 px wide, top 52 px; phones: 55dvh bottom sheet,
`style.css:222,514`). `showPanel(spec)`: `.sheet-grip` (phones), `.cp-head` with a 6 px left stripe in the state
colour (`w.stateColor[idx]`), ✕ ("Close (Esc)"), kicker "City" / "State", `h2.cp-name` (uppercase serif), `.cp-full`
sub, head extra (population line), sections `<section class=cp-section><h3>`, foot + "Almanac ›" (opens the Almanac
on "Yields"). Adds `body.panel-open` (CSS moves the lens dock and hides the minimap at some widths). Opening a
panel announces "X selected." in `#announce`, updates the canvas `aria-label` ("Hex map of the contiguous United
States, coloured by the X lens, Y selected", `main.js:535-540`).

Shared blocks:
- `popLine` (`:99-100`): 👥 **population** people · N employed + `growthSpan` (" · ▲ 3.4% since 2021", class good/bad,
  title "Population change 2021–2025, Census population estimates: +3.4% (U.S. +2.1%)"; empty when `growth` missing).
- `yieldGrid(nation, yields, ranks?, rankOf?)` (`:16-29`): one tile per `nation.yields` (glyph, value via
  `yieldValue`, label; Gold shows "GDP"); with ranks adds "#r of N" (title "Rank among the N mapped states").
- `amenities` (`:44-51`) rows via `statRow` (`:32-42`): value + comparison chip "▲/▼/≈ US value" (≈ within 3%; colour
  good/bad by `higherIsGood`):

  | Row | field | higherIsGood |
  |---|---|---|
  | Unemployment | `unemployment` | false |
  | Median household income | `median_income` | true |
  | Median home value | `home_value` | null (neutral) |
  | Median gross rent / mo | `median_rent` | false |
  | Rent ÷ income | `rent_burden` | false |
- `gdpRow` (`:79-83`): 💰 GDP (year) **$X** + "$Y per person".
- `industries(o, nation, limit)` (`:54-77`): `o.jobs` sorted desc; row = `i-<key>` icon (emoji fallback `DISTRICT_ICON`,
  `:6-11`), `nation.industries[key]` label, LQ badge `×N.N` when LQ ≥ 1.3 (green "hi") or ≤ 0.6 ("lo"), "compact · p%",
  bar (width share/maxShare; green `#9fd76a` when LQ ≥ 1.3 else gold `#c9a45c`). LQ = (jobs/employed) ÷ (U.S. jobs/U.S. employed).

### 4.2 City panel vs state panel

| | City panel (`cityPanel.js:9-45`) | State panel (`statePanel.js:10-60`) |
|---|---|---|
| Title | ★ (title "National capital") if `isCapital(city)` + name | `states.json` name (fallback world.json) |
| Sub | `city.full` + state chips (`city.states` abbrs → buttons that open the state) | "TX · FIPS 48" |
| Head extra | `popLine` + growth | same (when states.json present) |
| Sections | "Yields"; "Amenities & Housing" (+GDP row); "Districts · where people work" (all industries) | "Yields · rank among states" (ranks "#r of N"); "Amenities & Housing"; "Top industries · where people work" (8); "Biggest cities" (first 8 cities whose `states` include the abbr, in cities.json order; ★ capital; " · NY–NJ–PA" for multi-state; click → selectCity); fallback "Data: State statistics are not in this data build…" |
| Foot | "Source: `<vintage>` (tables C24030, B19025, B19013, B25064, B25077, B23025); GDP: `<gdp_vintage>`. Green ×N = this industry's share of jobs is N× the U.S. share." | "Source: …; GDP: …. Ranks are among the N mapped states + DC (1 = largest)." |
| Extension | City View appends "Open City View" + a "Districts ›" link (§5.1) | none |

Mobile sheet swipe (`installSheetSwipe`, `infoPanel.js:144-173`): touch/pen only, ≤ 700 px; starts on the grip/head, or
anywhere while scrolled to the top (not on buttons/links/inputs); drag > 6 px translates the sheet; release after
> 80 px closes (`clearSelection`).

### 4.3 Search (`app/search.js`)

Index (`:21-30`): every city `{name, full (e.g. "New York-Newark-Jersey City, NY-NJ"), population}` and every
world.json state `{name (states.json), abbr, population}`. Normalisation (`norm`, `:5`): NFD, strip combining marks,
lowercase, non-alphanumerics → space, trim. Score (`:35-43`, lower is better): 0 = exact state abbr or exact name;
1 = name prefix; 2 = word prefix inside name; 3 = word prefix inside `full` (states: inside the abbr); 4 = substring of
name; 5 = substring of `full`. Sort by score then population desc; max 8 (`MAX`).
Results box `#search-results` (role=listbox, positioned under the input, ≥ 320 px wide): icon (`terrain` for states,
`pop` for cities), bold name, sub (`full` or "State"), `popShort`. Empty: "No city or state matches “q”".
Keys: `/` or Ctrl/⌘+K focus (+select text) (`main.js:1103-1114`); ↑/↓ wrap; Enter picks the highlighted (or first);
Esc clears the text if results are open, else blurs; hover moves the highlight; pointerdown in the box keeps focus.
Placeholder "Search cities & states", or "Search" at ≤ 1120 px. Pick → `selectCity(city, {fly})` (quick panel, not the
City View) or `selectState(idx, {fly: true})`. `app.search = {focus, close, query(q), isOpen}`.

### 4.4 Minimap (`ui/minimap.js`, `main.js:93-98,499-504,834-844`)

230 css px wide, height = world aspect; a base canvas paints one rect per hex in `w.colors[i]` (current lens colours,
so it follows lens and band; rebuilt once per animation frame on change) over `#0d2a47`; each map frame redraws only
when the camera view box changed: base + `#ffe9a8` 1.5 px rectangle of `cam.view()`. Pointer down/drag → `onJump(x, y)`
→ `cam.centerOn` + URL update. Placement bottom-left beside the lens dock (`style.css:391`); hidden: on phones unless
toggled by `#btn-minimap` (body `.minimap-on`, aria "Show/Hide the minimap"), while a dock is open at ≤ 1360 px, while a
panel is open at ≤ 1200 px (`style.css:446-463`), and in the City View on desktop (`cityview.css:384-387`).

---

## 5. City View (`ext/cityView/*`, mode `"city"`)

### 5.1 Entry, exit and lifecycle (`index.js`)

- Install (`:40-50`): injects `css/cityview.css` (waits ≤ 1.5 s), creates the banner focus and map layer, wraps
  `app.panels.city` (`:77-86`): in the mode it closes the quick panel and shows the city in the view; otherwise draws
  the original quick panel and appends (`addOpenButton`, `:52-64`) a gold button "Open City View ›" (title "Open X in
  the City View: its metro on the map, citizens, economy, workforce, resources and peers") and, under the "where people
  work" section, the note "These are residents' industries (ACS). The metro's specialised districts, from jobs counted
  at employers (BLS QCEW), are in the City View. [Districts ›]" (opens at the Districts section).
- Opening: map click on a city (`mapclick` handler `:389-397` consumes it when no other mode is active), the panel
  button, `#city=<id>&view=city`, a peer row, `app.cityView.open(city, {section})`.
- `enter(p)` (`:310-333`): city = `p.id` or the selected city (none → leaves); remembers the camera; `fromPreview` = the
  quick panel was showing this city; `body.cv-on`; forces resources on (restored on exit); `selectCity(city, {fly:
  false})` → `show()`; starts the border animation; observes `#tooltip` to rewrite its last line.
- `show(city)` (`:111-165`): `buildModel` → layer + banner focus; `app.ui.dock("right", {width, label: "City View: X"})`
  with width ≥ 1500 px → 470, ≥ 1100 → 430, else max(340, 42% of the window) (`:106-109`, re-applied on resize);
  `render()` (screen.js); `setHighlight({cells: footprint, resources: site indices, dimOthers: true, color: state rgb})`;
  map legend; `fitMetro` in a microtask (after the core's own fly): `fitBounds(bbox, {padTop 84|72, padBottom 86|16,
  padLeft 60|16, padRight 40|16 (desktop|phone), maxScale 90/R, ms 850})`; hash update; focus `.cv-name`.
- In-mode map clicks (`:398-419`): another city → switch to it; a resource of this metro (`item.cbsa === city.id`) → pin
  its hex, scroll its Resources row into view and flash it 1.2 s; a hex inside the footprint → consumed, nothing
  happens; outside → leave without flying back.
- `exit()` (`:334-376`): undock, remove legend, clear highlight, undo forced resources, fly back to the remembered
  camera (700 ms) only when `restoreCam`; back to the quick panel if it came from it, else `clearSelection()`.
  Leave paths: ✕ / Esc / swipe-down > 80 px (restore camera); `select` event to a state or nothing, click outside,
  hash `view` removed, state chip (no restore) (`:128,260,303-307,380-385,431-434`).
- Tooltip rewrite (`:284-300`): inside the mode "Click to open the city" is removed for the open city and becomes
  "Click to open its City View" for others.
- Hash key `view` (`:423-436`): get → "city" while open; set("city") opens the view for the selected city.
- Badges on map banners (`:452-472`): when the camera reaches hex radius > 24 px (`BADGE_RPX`, where banners show their
  yield row) `districts.json` loads; `app.state.cityBadges = Map(id → {label, color})` for cities whose badge has a
  district; `render/banners.js` draws the city-type tab.

### 5.2 Data model (`model.js`, pure)

`buildModel(app, city)` (`:111-192`) reads `cities.json` (city: `cell, footprint[], states[] (abbrs), peers[] (ids),
jobs{}, employed, gdp, gdp_by_industry{}, gdp_estimated[], gdp_undisclosed, population, pop_series{year:v}, growth,
growth_years, ranks{}, counties[] (GEOIDs), metro, full, capital`), `nation.json`, `lenses.json` (the `density` lens
values per hex), `world` (`pct` land-cover shares, cover colours, grid), `resources.json` (`items[]` with `cbsa`).
Output: `{city, N, nation, stateIdx, hexArea, stateRGB, states[{abbr, index, name}], footprint, mask, tiles, residentsSum,
sites, siteCells, inds, gdpInds, free, districts, placed, inCity, bbox, peers}`.
- Tiles: per footprint hex, `residents = density × hex area` (3√3/2·R², an estimate) and the dominant land group of
  `LAND` (`:31-36`): Built-up (developed), Farmland (crop+pasture), Forest, Open land (grass+shrub+wetland).
- Sites: resource items with `cbsa === city.id`, sorted energy → mineral → agri, then value desc.
- `jobIndustries` (`:42-58`, ACS C24030): share, U.S. share, LQ, `INDUSTRY[key]` short label + medallion colour
  (`:5-27`). `gdpIndustries` (`:61-92`, BEA): shares of the metro's whole GDP, LQ vs U.S. GDP shares, `estimated` flags,
  plus an "Undisclosed by BEA" row (`gdp_undisclosed`, else GDP − Σ disclosed when some are null).
- District placement (`placeDistricts`, `:199-208`): `free` = footprint hexes other than the city hex, without a
  resource site or another city, sorted by distance with a +3R penalty for hexes under the banner (dy ∈ (−3.2R, −0.5R),
  |dx| < 3R) (`:163-169`); districts fill free hexes in rank order; leftovers go in a row inside the city hex.

### 5.3 Screen (`screen.js`, right dock / bottom sheet)

`render(el, m, handlers)` (`:367-435`) writes header + 6 sections + footer, wires handlers, then fills Citizens
(`citizens.json`), Districts + header badge (`districts.json` + `military.json`) and Member counties (`counties.json`)
asynchronously, each with "Loading…" placeholders and "not available" fallbacks.

**Header** (`:52-95`): grip (phones), ribbon, ✕ "Back to the map (Esc)", kicker "City View · Metropolitan area" or
"Micropolitan area" (`metro === false`), crest with `popShort(population)`, `h2.cv-name` (★ capital), `full`, badge
slot, state chips. Headline: Population (int + growth "▲ 1.2% since 2020") and "GDP `<year>`" (money + "$X per person").
Rank medals (`rankBadge`, `:33-38`): Population, GDP, GDP / person, Growth from `city.ranks`; tier gold ≤ 10, silver
≤ 50, bronze; "of N" = number of cities with that rank non-null. Sticky tab strip **Citizens · Districts · Economy ·
Workforce · Resources · Compare** (`TABS`, `:15-22`); click smooth-scrolls; a scroll spy marks the current one;
`goToSection(id)` re-aligns for up to 4 s while late sections load (`:343-365`).

**Citizens** (`:98-143` + `citizens.js`):
- Top chips (`citizens.js:195-199`): median age (B01002), "have a degree" (bachelor's+, C15003), "born abroad" (B05002),
  each with "US x".
- "Standout citizens" (`:143-148`): the first `specialists[]` entry with ratio ≥ `rule.specialist_high` (1.5): its figure,
  category label, "p% of workers here, q% nationally: r× the U.S. share."
- Five rows (`ROWS`, `:14-20`), each: title + sub, a grid of figures (`--n` columns), U.S. mix bar, a read-out line, a
  legend of every category (share, ▲/▼ chevron for specialists; categories that round to zero stay listed, greyed).

  | Row id | Title / sub | Figures | Categories (citizens.json `groups`) |
  |---|---|---|---|
  | workforce | Workforce / by occupation | 20 (file `figures`) | executive, engineer, scholar, healer, service, clerk, farmer, builder, maker |
  | age | Generations / by age | 10 (file) | child, young, midlife, elder |
  | commute | Commute / how workers get to work | 10 (file) | drove_alone, carpool, transit, walk, other, home |
  | education | Education / adults 25 and over | 10, rounded client-side (`largestRemainder`, `:75-84`) | less_than_hs, high_school, some_college, bachelors, graduate |
  | nativity | Origins / where residents were born | 10, rounded client-side | born_in_state, other_state, native_abroad, foreign_born |

  Caption: "Each figure ≈ 72K workers · 1.4M in all" (+ " · rounded here"; age row adds " · median age 38.1 (US 39.1)").
  Hover/focus/tap a figure or legend chip → the category's figures light up and the read-out says
  "1 in 7 workers in San Jose is an engineer, coder or scientist (US: 1 in 14)" + "p% here · q% in the U.S. · ≈N people"
  (`sentence`/`oneIn`, `:87-106`: ≥ 30% → "k in 10", < 0.1% → "fewer than 1 in 1,000", verb phrases per category in
  `PHRASE` `:23-62`); a tap pins it. Specialist figures get `.up/.down`. Missing city → "Census published none of the
  citizen tables for X in the ACS 1-year release…"; missing row → "Census did not publish this table…"; `reliable ===
  false` → warning "Micropolitan area: the 1-year survey's margins of error are large here, so read these figures as
  rough." Footnote lists tables C24010, B01001, C08301, C15003, B05002 and the ▲▼ rule (≥ 1.5× / ≤ 0.67×).
- Figures (`figures.js`): `figureCanvas(row, key, 36 css px, dpr)` cached canvases at 2:3 aspect. The external painter
  `render/art/people.js` `drawCitizen(ctx, key, cx, cy, h, {row, color})` is lazily imported and wins for keys it knows
  (`:16-28,63-70`); fallback painter (`:81-697`): flat tokens with dark ink outline, one parchment skin tone for all
  (`SKIN`, `:46`, comment: rows show occupations/ages/journeys, not race), torso gradient in the category colour
  (`CATEGORY_COLOR`, `:31-44`), plus per-key props: executive tie + briefcase, engineer glasses + laptop, scholar book,
  healer stethoscope + red cross, service apron + tray, clerk collar + bag, farmer straw hat + wheat, builder hard hat +
  hi-vis + hammer, maker overalls + cap + crate; child balloon, young backpack, elder cane; commute = car (1 or 3 heads),
  tram/bus, walker, cyclist, house with desk; education diploma / mortarboard / graduate hood; nativity home pennant,
  suitcase, passport, globe.
- Population sparkline (`charts.js:10-47`, `pop_series`): inline SVG 400×92 area + line + dots, first/last labels,
  line turns coral when shrinking; note "Census population estimates (July 1, today's metro borders)…".
- Stat meters (`:131-138`, `meter` `charts.js:53-61`: bar on 0..max with a U.S. tick, good/bad vs U.S. at ≥ 3% diff):
  Employed residents (sub "p% of residents · US q%"), Unemployment (low better), Median household income (high better),
  Median rent / month, Median home value, Rent burden (low better).
- Tile legend (land-use group counts in the footprint, swatches = lifted cover colours) + note "On the map each metro
  hex shows ≈ residents … and its main land use…" (or "fits inside one map hex (about N km²)").
- Member counties (`countiesTable`, `:152-171`): `counties.json` `{columns, rows, vintage}` rows whose `geoid` is in
  `city.counties`, top 8 by population: County (+ state, bar), People, /km², Income; "and N more."

**Districts** (`districts.js`; data `districts.json` + `military.json`):
- `cityDistricts(dd, mil, id)` (`:53-81`): `dd.cities[id].districts[]` (`{id, lq, emp, share, avg_pay, strength, via,
  sub, sub_lq, sub_emp, sub_lower_bound, lower_bound, suppressed}`) joined with `dd.catalog[]` (`{id, name, icon, color,
  description, caveat, sub{naics: name}, badge}`); `short` = the speciality name when it qualified via a speciality
  (`via === "specialty"`), else `SHORT[id]`; `mapLq` = `sub_lq` or `lq`. The Encampment is merged from
  `military.json.cities[id]` (`{tier: garrison|fortress, naval, armed_forces, share, installations[], installation_count}`),
  appended if only military.json has it.
- Badge (`badgeOf`, `:84-91`): `dd.cities[id].badge {district, label, text}`; none → "Diversified" ("No district passes
  the rule: no industry group stands out."). Header chip title "City type: … (BLS QCEW 2025)".
- Section (`districtsHtml`, `:175-206`): lead "**Badge** · text. N jobs counted from a of b member counties, average pay $X
  (U.S. $Y)." → district cards (hex icon, name [· tier], description, LQ tag "×1.8" with "≥" for lower bounds; facts Jobs /
  Avg pay vs metro / "Above norm" = jobs − jobs ÷ LQ; speciality line "Qualifies through" / "Strongest speciality";
  military block "Garrison (naval): N residents in the armed forces, p% of people 16 and over." + up to 5 installation
  names "+N more"; catalog caveat) → "Most specialised industries" table (`top[]`: NAICS title from `dd.industries`,
  Jobs, ×US, Pay, 1 yr change `oty_pct`; bar ∝ log(1+LQ)) → schematic note "◆ On the map each district stands as a plaque
  … The positions are schematic" → `<details>` "How districts are chosen" = `dd.rule.text` + `mil.rule` + QCEW caveat →
  source note.
- Icons (`FALLBACK`, `:16-21`): catalog `d-*` icons if drawn, else stand-ins (campus→y-science, commercial_hub→i-finance,
  industrial_zone→i-manufacturing, harbor/aerodrome→i-transportation, theater_square→i-arts,
  entertainment_complex→i-accommodation, government_plaza→i-public_admin, aqueduct→i-utilities, encampment→⛺ / tent).

**Economy** (`:183-231`): three figures (GDP (year) + "#r of N"; GDP per person vs "US $X" good/bad; "Share of U.S.
GDP" + "p% of people"); "Yields rank among metros" (5 tiles, rank "#r of N"); "GDP by industry (tick = U.S. share)":
top 8 + `<details>` "All N industries"; row = medallion, short label + LQ badge (≥ 1.25 hi, ≤ 0.75 lo), "≈" when
estimated, money + share, bar with U.S.-share tick (green when LQ ≥ 1.25); grey "Undisclosed" row with a tooltip
listing withheld industries; note on BEA vintage, estimates and confidentiality.

**Workforce** (`:234-251`): lead "Where the metro's N employed residents work, by industry."; one card per
`jobIndustries` row (medallion in `INDUSTRY` colour, short, jobs + share, LQ badge; `.spec` when LQ ≥ 1.25); note
pointing to Districts (C24030 vs QCEW).

**Resources** (`:254-279`): "N mapped sites · X GW of mapped generating capacity. Click one to fly there." Rows
(buttons): type medallion, name, "Type · ST", `detail`, value (`resourceValue`, `model.js:228-237`: MW → "3.9 GW"/"420
MW", employees → "N workers", tons → "N t/yr", km² → "N km² play"). Hover/focus → `layer.focus(cell)` (hex glow);
click → `flyTo(cell, max(scale, 70/R), 700 ms)` and pin. Empty: "No mapped resource sites in this metro…".

**Compare** (`:282-325`): "The N metros closest in population." (`city.peers`), segmented control "Size & wealth"
(Population, GDP / person, Income, Growth) / "Housing & jobs" (Home value, Rent / mo, Rent burden, Jobless); table rows
= this city (bold) + peers (buttons → open that City View); each cell value + bar ∝ |v| / column max, negative coral.

Footer (`:327-332`): "Sources: `<ACS vintage>`; GDP: `<BEA vintage>`; Census population estimates; ACS 5-year county
estimates; EIA, MSHA and USGS sites. Ranks are among all N metro and micro areas on the map. Almanac ›".

### 5.4 Map layer (`mapLayer.js`) and banner focus (`bannerFocus.js`)

Three overlays (`:313-320,427`):

| id | z | space | snapshot | Draws |
|---|---|---|---|---|
| `cityview-border` | 6 | world | yes | 7% state-colour wash over the footprint; glow strokes 16 px (α .14+.08p) and 8 px (α .32+.12p), dark 4.2 px, state colour 2.6 px, marching dashed light line 0.9 px (dash 10/7, 18 px/s); focused hex (0.92 R, gold fill + `#ffe9a8` stroke). Pulse p = 0.5+0.5 sin(t/520 ms); animation runs ≈ 3.37 s (`ANIM_MS`, `:97`) then rests at p = 0.6 (reduced motion: still); index.js redraws every 40 ms while it runs |
| `cityview-marks` | 8 | screen | yes | marks that overlap the open city's banner (live), or all marks (share image) |
| `cityview-marks-over` | 120 | screen | no | the other marks, over the faded neighbour banners |

Marks (`drawMarks`, `:169-310`; nothing below hex radius 7 px), laid out with collision avoidance against each other
and the open city's banner rect (`focusRect`):
- District plaques (Rpx ≥ 9): screen hexes r = clamp(0.42·Rpx, 9, 30), gradient from the district colour, black + gold
  rims, icon (`drawIcon`, else a tent); label pill "Short ×1.8" at Rpx ≥ 36; leftover districts in a row inside the city
  hex at Rpx ≥ 22.
- Tile pills (Rpx ≥ 18; not on the city hex): "👤≈12K" + land-use icon, + "41%" at Rpx ≥ 30; phones only the 5 most
  populous hexes; dropped when colliding.
- Site labels (Rpx ≥ 14): per site hex the biggest site's name (clipped 16, or 26 chars at Rpx ≥ 40), value at Rpx ≥ 30,
  "+N"; tries spots above / higher / below; the focused site goes first and is always shown.

Map key (`index.js:188-233`): `.cv-maplegend` top-left (`cityview.css:353`): swatch · NAME · "N hexes" · ⓘ; folded line
"District positions are schematic"; open body: "≈ residents per hex (density × area)", "% main land use", "districts:
real specialisations (BLS QCEW)", note. Open state in `localStorage["cityview.legendOpen"]`.

Banner focus (`bannerFocus.js`): sets `app.state.bannerFocus = city` (other banners fade to α .35 and drop their yield
row, `render/banners.js:53`) and narrows `app.state.cities` so cities inside the metro's mask/bbox lose their banners
(restored on close); `focusRect` measures the open city's banner by drawing it into a 1×1 canvas.

Layout (`cityview.css`): dock = `.app-dock.cv-dock` with gold left border; phones (≤ 700 px) a 55dvh bottom sheet with a
sticky grip, swipe-down to close (`index.js:236-264`, same 6/80 px rule as the panel); ≤ 480 px the tabs show icons only
except the active one. Body `.cv-on` hides the minimap and moves the lens dock beside a left dock.

---

## 6. Advisors

Path convention in this section: `A/` = `web/js/ext/advisors/`, `css` = `web/css/advisors.css`. All refs are `file:line`.

### 6.1 Registration, lifecycle, URL, keyboard

| Aspect | What the code does | Ref |
|---|---|---|
| Loader | `ext/index.js` MODULES lists `./advisors/index.js`; it exports `install(app)` | `ext/index.js:6`, `A/index.js:53` |
| CSS | injected once as `<link id="advisors-css">` resolved relative to the module | `A/index.js:44-51` |
| Registry | `ADVISORS` array of 10 `{id, name, role, color, dark, blurb, load: () => import(view)}`; views are lazy dynamic imports | `A/index.js:16-27` |
| Top-bar button | `app.ui.addTopButton({id:"btn-advisors", label:"Advisors", title:"Advisors: explore the data behind the map"})`; innerHTML replaced by an inline SVG (classical-temple pediment + 3 columns) + label; toggles `setMode(null)` / `setMode("advisor",{id:lastId})` (reopens the last advisor); `aria-pressed` follows the `"mode"` event | `A/index.js:71-79` |
| Mode | `app.registerMode("advisor", {enter, exit, onEscape})`. `enter(params)` stores `prevCam` (only when not switching between advisors) and calls `show(id)`; unknown id → council | `A/index.js:290-296` |
| Switch vs close | a switch is `exit()+enter()` in one tick: `exit` sets `pendingTeardown` and defers teardown to a microtask; if `enter` follows, the dock is kept and only content rebuilt | `A/index.js:297-323` |
| Exit camera | on real exit flies back to `prevCam` (650 ms) or `app.home()` if prevCam was within 3% of fit scale; skipped if another mode took over | `A/index.js:307-314` |
| Exit dock | removes `.adv-root`, `adv-dock` class; `app.ui.undock("left")` only when the dock is otherwise empty | `A/index.js:315-321` |
| Esc | `onEscape()` delegates to the view's `onEscape()`; if it returns true Esc is consumed (e.g. clears a brush/filter), else core leaves the mode | `A/index.js:324-327`, `app/api.js:206,253` |
| Hash | `app.hash.register("advisor", {get, set})`: `#advisor=<id>`; `council` when the picker is open; absent when mode is off. `set` ignores unknown ids (→ council) | `A/index.js:330-338` |
| Public handle | `app.advisors = {list, open(id, params), current, data(), ensureData}` | `A/index.js:340` |
| External opener | Yield report buttons call `app.setMode("advisor", {id, industry?})` (Economy preselect) | `ui/yieldReport.js:432-436,522-526` |
| Data | `ensureData()` = `app.loadCounties()` (failure tolerated) then `buildData(app)` once; memoised promise | `A/index.js:68` |
| Framing | on first show of a given advisor (or council), `frameNation(app)` in the next frame: whole country fitted beside the dock | `A/index.js:153-158` |
| Accent | root CSS var `--adv` = advisor colour (`#c9a45c` for council) | `A/index.js:145` |

**Keyboard.** Header tabs are an ARIA tablist with roving tabindex: ArrowLeft/ArrowRight cycle (wrap), Home/End jump, focus *and* switch advisor (`A/index.js:105-113,146-150`). Tables: body focusable, ArrowUp/Down move hot row (scrolls), Enter = row click (`A/core/table.js:141-157`). Scatter canvas: tabIndex 0, ArrowLeft/Right step points ordered by x, Enter clicks, Escape clears hot+brush and stops propagation (`A/core/scatter.js:336-345`). Chips: Alt/Cmd-click = solo (`A/core/view.js:76`). Explorer filter value: Enter = Add (`A/views/explorer.js:201`). No global hotkey opens the advisors (only the top-bar button / hash / yield-report buttons).

### 6.2 Dock shell layout (frame + css)

* Dock: `app.ui.dock("left", {width: dockW(), label:"Advisors"})`; `dockW()` = 460 px at ≥1200 px viewport, else `clamp(340, 0.38·innerWidth, 460)` (`A/index.js:42,83`); CSS mirror `@media (701–1199px) width: clamp(340px,38vw,460px)` (`css:5`).
* DOM (`A/index.js:88-95`): `.adv-root` → `.adv-grip` (phone sheet handle, hidden on desktop, `css:8,325-326`) → sticky `header.adv-head` (`css:11-15`) = [`Council` button (people icon + label)] [`nav.adv-tabs` role=tablist: 10 round emblem buttons 31 px (28 px under container 470 px), selected = ring `box-shadow 0 0 0 2px var(--adv)` (`css:21-28,370-378`)] [close ✕ "Close (Esc)"] → `.adv-main` (scroll container) containing title block + `.adv-body`.
* Title block (`A/index.js:239-244`, `css:32-40`): 64 px emblem + kicker (role, uppercase, `--adv` colour) + `h2` name (serif, 23 px uppercase) + blurb; background radial gradient of `--adv`.
* Council picker (`A/index.js:246-252`): title "Your council / Advisors" + intro text; `COUNCIL` groups with `h4.adv-council-h` and a 1-column grid of `.adv-card` buttons (48 px emblem, role, name, blurb) (`css:43-54`); any advisor not in a group is appended to the last group (`A/index.js:30-40`). Footer note listing US sources.
* Body sections: `section()` → `<section class="adv-sec">` with optional kicker, `h3`, note (HTML allowed), `.adv-sec-body`; `open:false` makes a `<details>` collapsible (`A/core/view.js:6-15`). Padding 14/16 px, bottom hairline (`css:58`).
* Tiles: `.adv-tiles` 3-column grid using subgrid rows (`css:75-78`). Callouts `.adv-callout`, caveats `.adv-callout.adv-caveat` (`css:397`). Detail cards `.adv-card-detail` tinted by `--adv` (`css:387-392`).
* Phones (`@media max-width:700px`, `css:324-340`): dock is a bottom sheet (grip shown, Council label hidden, smaller title/emblem 44 px, single-column swatches, narrower stacked rows). `mapArea()` treats the sheet as covering the bottom 55% (`A/core/frame.js:21-22`).
* `.adv-maptip` fixed tooltip for dashboard marks; while shown `body.adv-tip-on` hides the core `#tooltip` (`css:315-321`, `A/core/link.js:275-297`).
* Loading line: "The {role lowercased} is gathering the figures…" kept until `mount()` resolves (`A/index.js:167,178-180,224`). Errors: "This advisor could not load (…)" / "Something went wrong drawing this advisor." (`A/index.js:173,221`).

### 6.3 View contract (`ctx`) and map→dashboard plumbing

A view module exports `mount(ctx)` (sync or async) returning `{onMapHover?(h), onMapClick?(ev) → true to consume, onEscape?() → true to consume, destroy?()}` (`A/index.js:6-8,218`).

| `ctx` member | Meaning | Ref |
|---|---|---|
| `app, data, el, link, tip, params, advisor` | app API; `buildData` model; `.adv-body` host; shared linker; shared map tooltip; mode params (e.g. `industry`, `level`) | `A/index.js:183-184` |
| `on(name, fn)` | `app.on` auto-removed on teardown | `:185` |
| `bubbles(id, opts)` | `createBubbles(app, "adv-<advisor>-<id>")` overlay; `opts.tip/onHover/onClick` become map handlers; destroyed on teardown | `:186-191` |
| `setResourceFilter(f)` / `setShowResources(on)` | change global resource state; previous value restored on teardown | `:192-199` |
| `setLens(ref)` | colour map with a lens id or a lens object; restored on exit unless the user picked another lens meanwhile | `:200-213` |
| `switchTo(id, params)`, `cleanup(fn)` | open another advisor; register teardown fn | `:214-215` |

Teardown (`A/index.js:123-137`): `destroy()`, reversed cleanups, bubbles destroyed, `link.clear()`, `tip.hide()`. A view switched away while awaiting files is disposed after mount (`:226-230`). `onMapHover` is wired via `app.on("hover")` only if the view defines it (`:232-236`); hover payload `{cell, city, resource, x, y, layer, item}` (`main.js:890-896`).

Map → dashboard (`A/index.js:255-287`): a canvas `pointermove` (mouse only, no buttons) hit-tests the active view's bubbles (smallest circle wins); on change sets `setHot` on every bubble set, calls `handlers.onHover(hit)` inside `link.fromMap()` (suppresses the beacon), and shows `tip.show(x, y, handlers.tip(hit))`. `pointerleave` clears. `app.on("mapclick")`: bubble `onClick` consumes; else `view.onMapClick(ev)`; returning false lets core select the city/state as usual (`main.js:1035-1041`). Click payload `{cell, city, resource, state, x, y, pointerType, layer, item}` where `item` is a map-art layer hit `{kind:"fort"|"range"|"port"|"airport"|"wonder"|"route", data}` (`docs/DATA_CONTRACTS.md:825-826`).

### 6.4 Shared core

**data.js: the model** (`A/core/data.js`)
* Input: `app.data.{cities, states, nation, counties?, resources, sources}` + world `grid`, `raw.owner`, `raw.county` (`:35-40`).
* Indexes: `stateCells` (owner→cells), `countyCells`, `cellMetro` (cell→city; footprints painted smallest-first so the larger metro wins, then each city's own cell) (`:43-59`).
* Field record `F(key,label,format,{unit, higher_is, source, description, lens, group, derived})` (`:67`). Formats: `int|usd|money|pct|signed|ratio|lq|mw|km2|years|minutes|float|text` (`A/core/fmt.js:2-3`).
* Econ fields for states+metros (`:68-81`): `population`(lens density), `growth`, `gdp`, `gdp_pc`, `median_income`(lens income), `median_rent`, `home_value`(lens home), `affordability`=home_value/median_income (derived), `rent_burden`, `unemployment`, `employed`, plus `y_<yield>` for every non-usd `nation.yields` entry ("<Yield> workers"). Values from the state/city record; `gdp` falls back to `yields.gold` (`:156-169`).
* County roll-ups to states (by `state` abbr) and metros (by `cbsa`) (`:102-154`): `ROLLUP` keys (density, poverty, median_age, foreign_born, bachelors, broadband, commute, homeownership, uninsured, faith, amenities) as population-weighted means; density = Σpop/Σland; `APPROX` (median_age, commute, faith, amenities) get label suffix " ≈" (`:19-21,82-91`). `SUMS` (veterans/veterans_pct, armed_forces/armed_forces_pct): counts summed, share = Σcount ÷ Σ(count/share) with zero-count counties' base estimated from population (`:24,122-152`).
* Levels (`makeLevel`, `:303-321`): `{id,label,noun,rows,fields,byKey,field(k),value(r,k),numericFields(),addFields(list),highlight(rows,opts),rowAtCell(cell),focus(row),cellsOf(row)}`. Row = `{key,name,sub,level,ref,v:{…}}`.

| Level | key / name / sub | Extra fields | highlight | rowAtCell | focus | Ref |
|---|---|---|---|---|---|---|
| states | `abbr` / name / abbr; `ref` = index in states.json | rollups, `land_km2`, `land_<forest,crop,pasture,grass,shrub,wetland,developed>` (from `s.land`), `energy_mw` (`s.energy.total`) | `{states:Set(ref)}` | `owner[cell]` | `app.selectState(ref,{fly:true})` | `:181-199` |
| metros | city `id` (CBSA) / name / `states.join("–")`; `ref` = city | `states`, `kind` Metro/Micro (`c.metro===false`), rollups, `energy_mw` (Σ MW resource items by `cbsa`) | `{cells: footprints, cities: ids if ≤ ringMax(30)}` | `cellMetro` | `app.selectCity(city,{fly:true})` | `:202-222` |
| counties (if counties.json) | `geoid` / short name ("X Co.", "X Par.") / state abbr; `full` = long name | every counties.json column except cbsa/geoid/cell; `metro` (name of its CBSA) inserted 3rd; `faith_tradition` id → category name via lens | `{cells}` (or `v.cell` stand-in for sub-hex counties) | `raw.county[cell]` | frameBox of its cells ±6R (max 2.4); no cells → metro footprint → else `selectState` | `:225-272,284-287` |

* `countiesOffMap` = county rows with no cell at all (used in caveats) (`:274`).
* `groupOf(key)` assigns Explorer column groups: People, Prosperity, Knowledge, Daily life, Land, Name, Faith, Wellbeing, Hazards, Military, Other (`:289-301`).
* `extendData(data, names)` (`:328-344`): loads `military`, `districts`, `citizens` via `app.loadData` once per model and adds fields:
  * military (`:346-383`): states `mil_active`, `mil_guard_reserve`, `mil_civilian`, `def_spending`, `def_per_resident`, `def_pct_gdp`, `installations` (MIRTA count by state); metros `encampment` ("Fortress"/"Garrison" + " (naval)"), `installations` (count by cbsa). Reads `mil.states[abbr].personnel.{active,guard_reserve,civilian}.total`, `.spending.{total,per_resident,pct_gdp}`, `mil.cities[id].{tier,naval}`, `mil.installations[].{state,cbsa}`.
  * districts (`:385-422`): metros `city_type` (`badge.label`), `districts` (names joined), `n_districts`, `qcew_jobs` (`emp`), `qcew_pay` (`avg_pay`), `top_industry` (`industries[top.naics].title` + " (at least)" if `lower_bound`), `top_lq`; counties `districts`, `qcew_jobs`.
  * citizens (`:424-457`): metros `cz_<key>` shares for 17 `[row,key]` pairs (workforce executive/engineer/healer/service/farmer/builder/maker; age child/young/elder; commute drove_alone/transit/walk/home; education graduate; nativity born_in_state/foreign_born), `cz_median_age`, `cz_degree` (`education.bachelors_plus`), `cz_specialist` ("<label> ×r" from first `specialists` with ratio ≥1, " (micro: rough)" if `reliable===false`).
* `rowsHighlight(level, rows, {label, dim, color, ringMax})` → `{...level.highlight(rows), dimOthers, color, label}`; default label = state name, or "full, sub" (`:460-465`).

**link.js: two-way map linking** (`A/core/link.js`)
* `createLinker(app)` → `{base(h,{frame}), hover(h), fromMap(fn), frame(), current, baseValue, clear()}` (`:20-184`). Effective highlight = hover (colour default `#fff3c4`, inherits base's `dimOthers`) else base; pushed with `app.setHighlight` (`:23-29`). `base(h,{frame:true})` flies (via `frameIfHidden`, 30% threshold, box padded 2R) when the highlight is mostly off the free map (`:155-162`). `clear()` only clears the global highlight if it is still ours (`:177-182`).
* Highlight shape consumed by core: `{cells?, cities?, states?, resources?, dimOthers?, color?, label?, noBeacon?}` (`render/overlays.js:4-5`).
* Hover beacon: screen-space overlay `adv-hover-beacon` z 120 (`:43`). Target box = `app.highlightBounds(h)` or the bbox of `h.cities`/`h.resources` (`:36,54-66`). Small targets (≤64 px): radial glow, expanding pulse ring (1.4 s, 2 rounds then still frame p=0.35; static under reduced motion), dark+gold ring, centre dot, label above; large targets: label only; centre outside free area: gold arrow on the edge + "<label> (off screen)" (`:76-146`). Suppressed for map-originated hovers (`fromMap`) and `noBeacon`.
* `createBubbles(app, id, opts)` (`:193-272`): world-space overlay (z 20, `snapshot:true`), items `{key,x,y,value,color,…}` sorted big-first; radius px = `max(minR, rMax·√(value/vMax)) · clamp(√(scale/fitScale), .75, 2.4)`; defaults rMax 22, minR 2.5, alpha .55; faded (alpha .12) when a selection set excludes it; inner ring when r>7 px; hot item gets dark+`#fff3c4` ring. API `set(list,opts)`, `setOpts`, `setHot(key)`, `setSelected(Set)`, `hit(sx,sy)` (smallest containing circle), `items`, `destroy`.
* `createMapTip()` (`:275-298`): `div.adv-maptip` positioned at pointer +14/+16, flipped above near bottom, min top 44 px.

**frame.js: fitting the free map** (`A/core/frame.js`): `mapArea(app)` = `app.visibleArea()` minus left/right dock widths (desktop) or y1 ≤ 45% height when any dock open on phone (≤700 px); min 120 px (`:17-32`). `landBox` = bbox of owned cells ±R, cached per world (`:36-51`). `frameBox(box,{pad=28,maxScale=2.4,ms=750})` → `app.fitBounds` with extra paddings for the docks (`:54-64`). `focusPoint(x,y,scale)` centres a point (`:67-71`). `frameNation` (pad 16, no max) (`:73-75`). `hiddenShare` measured at the camera's flight destination (`:83-93`); `frameIfHidden(box,k=.3)` (`:95-99`).

**charts.js** (`A/core/charts.js`; HTML/SVG, no libs; every chart takes `onHover(item|null)`, `onClick(item)` via delegated `[data-key]` pointer/focus/click (`:14-37`) and returns `{el, setHot(key), setSelected?}`):

| Primitive | Input | Draws | Ref |
|---|---|---|---|
| `barList(host,{rows,diverging,max,selected,rank,compact,ariaLabel})` | rows `{key,label,sub,value,text,color,icon,tone:"good"\|"bad",full}` | one `<button>` per row: rank, icon, label+sub, value text, track with bar (`width = |v|/max`; diverging = half-width from centre line, negatives left); empty → "No data." | `:53-79` |
| `stackedBars(host,{rows,keys,normalize,max,fmt})` | rows `{key,label,sub,parts,total,text}`, keys `{key,label,color}` | one row per item, segments by part (absolute or 100%); hover reports `{row, part}` | `:87-125` |
| `shareBar(host,{parts,legend,selected})` | parts `{key,label,value,color,text,icon}` | single 100% bar + 2-col swatch legend with % (1 dp below 1%) | `:130-149` |
| `donut(host,{parts,size=132,thickness=22,center,interactive})` | parts | SVG ring segments from −90°, 0.012 rad gaps, centre big/small text | `:154-185` |
| `histogram(host,{values,log,bins=28,domain,weighted,fmt,colorOf,markers,unitLabel,weightFmt,height=120})` | `[{key,v,w?}]` | SVG bins (linear or log10), bar heights by count or Σw, per-bin colour fn, ticks, vertical markers; `binOf(v)` maps a value to its bin | `:193-240` |
| `smallMultiples(host,{items,render,min=120})` | items | CSS grid of buttons with custom body; `setHot` scrolls into view | `:245-264` |
| `rampLegend({ramp,domain,fmt,label,log,mid})`, `swatchLegend(items,label)`, `sizeLegend(values,r,fmt,label)` | | HTML strings: gradient bar with ends (+ geometric mid on log), swatches, SVG circles | `:268-292` |

**scatter.js** (`A/core/scatter.js`): canvas, DPR-aware, re-layout on width change (`:348`). Options: `points [{key,x,y,s?,c?,label,sub,row,title,extra}]`, `x/y {label,fmt,log,domain}` (non-positive dropped on log; domain padded 4%/5%), `size {label,fmt,max=13,min=2}` (r ∝ √s), `radius` (default 3), `color(c,p)` (default `#e0b54c`), `colorLabel/colorFmt`, `refLines [{k,label}]` (y = k·x, drawn as 24-segment polyline, works on log axes), `refX/refY`, `labels [keys]` (greedy placement right/left/above/below avoiding other labels and labelled dots), `brush` (false disables), `height` (300) (`:3-13,39-61,197-236`). Margins l52 r12 t10 b38; axis titles serif with " (log)" (`:16,94-103`). Interaction: hover tip (title, x, y, size, colour, extra) inside the chart (`:256-272`); drag >5 px = rectangle brush → `onBrush(Set|null)`, kept rect drawn dashed while selection stands; click empty space clears; selected points drawn on top, others greyed .16 alpha (`:155-158,287-332`). Hint text "N points · drag to select" (`:59`). API `update(opts)`, `setHot(key)`, `setSelected(Set)`, `selected`, `destroy`.

**table.js** (`A/core/table.js`): virtualised (absolute rows, rowH 28, overscan 6, maxHeight 340) sortable table (`:79-103`). Column spec `{key,label,short(html header),value(row) sortable,text(row),html(row),align "l"|"r",width,bar:{max,color(row?)},title,tip(row),hideBelow px}` (`:4-12`). Header click: same key toggles dir; new key defaults asc for left-aligned, desc otherwise; nulls always last; strings `localeCompare` (`:55-70,106-115`). Optional search box filters by `searchText(row)` (default `full name sub`), count "n of N" (`:30,56-58,71`). Rank column `#`. Left-aligned cells get a title tooltip (name column = "full, sub") (`:98`). Row hover → `onHover`, click/Enter → `onClick`; `setHot(key, scroll)` ignored while the pointer hovers the table; `setSelected(Set)` adds `.sel`; `hideBelow` columns drop as the table narrows (`:177-184`).

**view.js** (`A/core/view.js`): `section` (`:6-15`), `tiles([{label,value,sub,color}])` (`:18-21`), `segmented` (aria-pressed buttons) (`:24-42`), `selectBox` with optgroups (`:45-59`), `chips` (checkbox chips, Alt/Cmd solo) (`:62-89`), `lensButton(app, lensId, label)` toggles a lenses.json lens, text "Showing X lens" (`:92-109`), `mapPicker(ctx,parent,{options:[{value,label,lens:()=>id|lensObj|null}],value,label="Map"})` segmented "Map" row that colours the map through `ctx.setLens` and un-presses when the lens is changed elsewhere (`:116-145`), `frameBtn()` "Frame on map" (handled by the shell `[data-frame]` → `link.frame()` or `frameNation`, `A/index.js:103`) (`:148`), `sourcesHtml(data, ids, caveats)` footer: "Read with care" list, "Sources" list `title, publisher vintage` from sources.json, button "All sources, files and checksums in the Almanac" (`data-pedia="Sources"` → `app.pedia.open`, `A/index.js:102`) (`:151-159`), `topBy(rows,f,{n,asc,min,pop})` (`:162-169`).

**lenses.js: advisor-made lenses** (`A/core/lenses.js`): plain lens objects `{id,group,name,icon,emoji,unit,format,scale,domain,ramp,higher_is,source,description,note?,values: per-cell}` accepted by `app.setLens`, memoised per data model in a WeakMap so the lens dock's histogram cache stays valid (`:10-17`).
* `growthLens(data, "metros"|"states")` id `adv-growth-<by>`: metro cells (via `cellMetro`) or state cells get `growth`; symmetric domain at 97th pct of |v| rounded to 0.5%; 7-stop diverging brick↔parchment↔teal ramp (`:7,19-24,31-56`).
* `scienceLens` id `adv-science-share`: `yields.science / employed` per metro cell; robust 2–98% domain; blue ramp (`:59-75`).
* `countyLens(data,key,opts)` id `adv-county-<key>`: each hex takes the county at its centre (`:82-98`). `stateLens(data,id,valueOf,opts)` id `adv-state-<id>` (`:101-117`).

**emblems.js** (`A/core/emblems.js:73-88`): 64×64 SVG medallion: black disc r31, gold linear-gradient rim r29.5, radial disc `adv.color→adv.dark` r25.5, faint top highlight arc, then a per-id glyph in parchment `#fff4d2` with dark `#2a1d08` outline (`:4-51`): energy = lightning bolt; economy = classical bank (pediment, 4 columns, plinth); people = two figures; prosperity = house with a coin ($); knowledge = open book + star; land = mountains, sun, furrowed field; explorer = compass rose (also the fallback); military = heater shield, star over two chevrons; commerce = merchant's balance with coin; culture = laurel wreath (12 computed leaves) around a flame (`:53-70`).

**fmt.js / util.js**: `fmtValue` (tables/tooltips), `fmtCell` (compact cells: `$121K`, `9.4M`), `fmtShort` (ticks/chips), `count3` (3 significant figures K/M/B/T), `mw` (MW, GW ≥10,000 MW), `signedPct` (uses "−"), `parseNum("1.5M"|"250k"|"12%"|"$80K")` with pct → fraction (`A/core/fmt.js:9-89`). `util.js`: `fin, clamp, ratio, sum, quantile, extent, robustDomain(q=.02)`, `scale` (linear/log10 with `invert`), `ticks` (nice 1/2/5), `logTicks`, `pad`, `RAMPS {seq, gold, div, heat}`, `rampColor`, `withAlpha`, `colorScale({type:"seq"|"div"|"cat",…})` (div centred on `mid`), `el`, `rafThrottle`, `onWidth` (ResizeObserver), `sizeCanvas` (`A/core/util.js:4-191`).

### 6.5 The advisors

Common pattern per view: headline `tiles` → (optional) `mapPicker` row → sections → `sourcesHtml` footer. Unless noted, row hover = `link.hover(rowsHighlight(level,[row]))` and row click = `level.focus(row)`. "Brush" = scatter rectangle → `link.base(rowsHighlight(level, sel, {dim:true}), {frame: n>1})` + an `.adv-brushinfo` summary with "Frame on map" and "Clear"; Esc clears it.

| id | Name | Role (kicker) | Colour | Blurb | Group |
|---|---|---|---|---|---|
| energy | Energy & Resources | Minister of Power | #d98a2b | Where the power comes from, and what lies underground. | Wealth and work |
| economy | Economy | Treasurer | #c9a43a | Who makes what: GDP by industry and the metros that lead it. | Wealth and work |
| people | People | Keeper of the Census | #c46a4f | Where people live, where they are moving, how old and how new. | People and land |
| prosperity | Prosperity & Housing | Steward of the Hearth | #3f9c82 | Incomes, home prices, rents and who is being left behind. | Wealth and work |
| knowledge | Knowledge | Royal Scholar | #4a86d6 | Degrees, broadband and the science workforce. | People and land |
| land | Land | Surveyor General | #6e9a3c | Forest, farmland, desert and city: what covers the country. | People and land |
| military | Military | General | #8796ab | Bases and ranges, troops and defense dollars by state, and where veterans live. | Defense |
| commerce | Commerce | Master of Trade | #2fa4b8 | The great freight routes between metros, and the busiest ports and airports. | Wealth and work |
| culture | Culture | Keeper of Wonders | #c25b9a | Wonders of the land, faith and wellbeing, and the disasters places endure. | People and land |
| explorer | Explorer | Cartographer | #9a7bc9 | Slice and dice every number: any level, any columns, any chart. | Your own questions |

(`A/index.js:16-36`; tab order = array order; council order = groups.)

#### Energy & Resources (`A/views/energy.js`)
* Needs `resources.json` (`types[]{id,name,unit,color,source,description}`, `items[]{type,name,value,x,y,state,cbsa,detail}`, `summary.national[type]{value,count}`, `summary.note`) (`:20-29`). Type groups `GROUPS` (Power plants / Hydro / Wind, solar & batteries / Mines / Oil & gas plays; unknown types → "Other") (`:10-16,34-37`). Turns resources on (`ctx.setShowResources(true)`, `:40`).
* Tiles: Mapped power (Σ MW-type `value`, sites), Mines (count), Shale plays (oil+gas hexes); callout `summary.note` (`:43-50`).
* "The national power mix" (kicker "Mapped sites above thresholds"): `shareBar` (no legend) + `barList` of MW types; hover → `link.hover({resources: idx of visible items of the type, dimOthers})` + bubbles selection; click → solo that type (click again = all) (`:53-71`).
* "Filter the map": type chips with counts; group buttons + All/None; "Minimum size" range 0–3000 MW step 100 (hides non-MW types, note shown); active state chip with ✕; size legend (250/1000/4000 MW) (`:74-112,229`).
* "Sites" table: search "Search sites, states, operators"; cols Site (glyph+name), Type, State, Size (`MW` / `staff` / `t/yr` / `km²`); sort Size desc; hover → resource highlight + bubble hot; click → `focusPoint` at ≥3.2× fit (`:115-148`).
* "Power by state": `stackedBars` of `states[].energy.{by_type,total}`; hover state (+part resources); click toggles state filter and frames it; note of states with no mapped power (`:151-168,204-212`).
* "What the symbols mean": per type glyph, name, count, total, unit, description, source title (`:171-180`).
* Map: bubbles "sites" (rMax 24) for visible MW items coloured by type; tip name/type/MW/state/detail; `apply()` sets `ctx.setResourceFilter({types,minValue})` and `link.base({dimOthers:true, states?})` (`:190-231`). Map hover on a resource icon → table hot (`:235-240`). Esc clears state filter.
* Sources `eia_860m, eia_coal, msha_mines, eia_shale_plays` + 4 caveats (`:182-187`).

#### Economy (`A/views/economy.js`)
* Reads `nation.nation.{gdp,gdp_year,population,gdp_by_industry,jobs,employed,growth}`, `nation.gdp_industries` (labels), `nation.industries` (job industries), `states[].{gdp,gdp_by_industry}`, metro `ref.{jobs,employed}`. `METRO_MIN = 250000` (`:12,18-23`).
* Tiles: GDP <year>, Per person, Top industry (+% of GDP) (`:26-31`).
* "GDP by industry" (kicker "United States"): `barList` with industry icons `i-<key>`; hover → 8 states with the highest industry share of state GDP (dimOthers); click → set the specialisation industry (`government`→`public_admin`) and scroll there (`:35-48`).
* "Metro economies on the map": bubbles "gdp" (rMax 30, minR 1.5) area = metro GDP, colour = `gdp_pc` on the gold ramp (robust domain over metros ≥100K); "Show GDP circles" checkbox; ramp + size legends; click → `app.selectCity` (`:51-69`).
* "Leading metros": segmented Largest GDP / GDP per person / Fastest growing (latter two restricted to ≥250K); table Metro, GDP (bar), Per person, Growth; click → `selectCity` (`:72-90`).
* "Who specialises in what": industry `<select>` (default `params.industry` or `manufacturing`); LQ = (metro jobs_k / employed) ÷ (US jobs_k / US employed) (`:103-107`); table Metro, Share of jobs, LQ (bar), Workers for metros ≥250K; the top 15 become `link.base` (outlined, ring ≤15) (`:93-119,181-201`).
* "Growth vs output" scatter: x `gdp_pc` (log), y `growth`, size population, refY national growth "U.S. ±x%"; colour select LQ (log, seq) / Unemployment (heat) / Income (gold) / None; 250K+ vs All; labels = 8 most populous; brush summary "n metros · people · GDP (x% of U.S.)" (`:122-179`).
* Map hover → metro row hot in scatter and spec table (`:211-215`). Sources `bea_gdp, acs_1yr, pep_population, cbsa_delineation` (`:204-208`).

#### People (`A/views/people.js`)
* Tiles: Residents, Growth <years>, Metros & micros (+ county count) (`:18-22`).
* Map picker (default Growth): Growth = `growthLens(data, level)`, Density/Age/Born abroad (lenses `density`,`age`,`foreign_born`, counties only), Terrain (null lens) (`:29-37`).
* "Who is growing, who is shrinking": Metros/States toggle (also re-applies the growth lens); diverging bar lists: 8 fastest and 8 slowest (≥250K for metros); second heading "Shrinking" when all negative (`:40-62`).
* No counties → "counties.json is not built…" and stop (`:64-68`).
* "How crowded": log histogram of county `density`, 30 bins, domain [0.3, 30000], Counties/People weighting, heat colours, marker "Lower-48 average" (Σpop/Σland); hover bin → those counties (dim); click pins bin as `link.base` + info line; button "Colour the map by density" (`:71-112`).
* "Age and immigration" scatter of counties: x `median_age`, y `foreign_born`, size pop, colour density (log heat), labels = 6 largest counties, refX "median county"; buttons colour map by median age / born abroad; brush summary incl. % of U.S. and 5 largest (`:115-150`).
* Map hover → county dot hot + density bin hot (`:161-165`). Sources `acs_1yr, pep_population, acs_5yr, census_gazetteer`.

#### Prosperity & Housing (`A/views/prosperity.js`)
* Tiles: Median income, Median home (×income), Unemployment (`:18-22`).
* "What a home costs": Counties/Metros toggle; lens buttons Income/Home value; scatter x income (county `income` / metro `median_income`, log), y `home_value` (log), size pop, colour = home÷income on heat [2,10], ref lines 3×/5×/8×; "Affordability table" Place/Income/Home/Ratio (dot) sorted by ratio; brush also selects table rows (`:25-84`).
* "Poverty" (counties): Poverty lens button; histogram `poverty` [0,0.45] with marker "Lower 48 x%" (pop-weighted); table County/People/Poverty (bar)/Income (`:87-122`).
* "Rent burden by metro": `rent_burden` Heaviest 10 / Lightest 5 of metros ≥250K, sub "$rent/mo" (`:125-134`).
* "Unemployment": States / Large metros (≥500K); Highest/Lowest 8, tone vs national ±3% (`:137-156`).
* Map hover → scatter/table/poverty-bin hot (`:167-176`). Sources `acs_1yr, acs_5yr`.

#### Knowledge (`A/views/knowledge.js`)
* Tiles: Science workers (`nat.yields.science`, share of employed, yield colour), Degree holders and Broadband (pop-weighted county means) (`:18-32`).
* Map picker (default Degrees): Degrees (`bachelors` lens), Science jobs (`scienceLens`), Broadband, Terrain (`:38-46`).
* "The Science yield" (note = yield description): Share of jobs (metros ≥250K, sub "×r U.S.") / Most workers; top 12; button "Colour the map by science jobs" (`:49-71`).
* "Degrees and income" scatter: x `bachelors`, y income (log), colour `broadband`; Counties/Metros (`:80-118`).
* "Who is offline": histogram `broadband` [0.5,1] + county table sorted ascending (County/People/Broadband/Degrees) (`:121-142`).
* Map hover → scatter + broadband bin (`:153-158`). Sources `acs_1yr, acs_5yr`.

#### Land (`A/views/land.js`)
* Needs `world.json raw.pct[landKey][cell]` (0–100) (`:14-20`). Computes national shares (mean over land hexes) and each hex's dominant cover (`:23-40`); "Other (barren rock, sand, ice)" = remainder.
* Tiles: Forest, Farmland (crop+pasture), Built-up (`:42-46`).
* "What covers the country" (kicker "Lower 48"): shareBar of 7 covers + Other; hover → cells where it dominates; click pins (frames) + info "X is the largest cover on n hexes…" with lens/frame/clear; lens buttons Forest / Farmland / Built-up (`LENS_OF`) (`:9,49-82`).
* "The states' make-up": sort-by-cover segmented + Table/Grid; table State / Land (inline stacked minibar) / share / Largest; Grid = small-multiple donuts per state (label = abbr) (`:85-138`).
* "Who works the land": `y_food / employed`, States or Metros (≥100K), top 10 (`:141-159`).
* Map hover → state row/grid hot + dominant cover of the hovered hex in the share bar (`:168-177`). Sources `nlcd, acs_1yr`. `LAND_LABEL/LAND_COLOR` palette in `A/core/data.js:26-31`.

#### Military, "General" (`A/views/military.js`)
* `await extendData(data, ["military"])`; needs `military.json` (`:35-40`). Reads `components[]`, `installations[]{id,name,component,tier,state,cbsa,x,y,cell,cells,area_km2,joint,status}`, `ranges[]{id,name,component,state,area_km2,cells}`, `states[abbr].{personnel,spending{total,contracts,payroll,grants,per_resident,pct_gdp,top_vendors,top_counties}}`, `cities[cbsa]{tier,naval,armed_forces,share,installations}`, `national`, `vintage`, `rules{tier,encampment,ranges}`, `caveats`, `sources`.
* Component palette/short names/groups (Active duty, Reserve, National Guard, Other) `COMP_COLOR/COMP_SHORT/COMP_GROUPS` (`:13-27`); tiers Major/Base/Site; circle area capped at 3000 km² (`:28-29`).
* Tiles: Active duty (+Guard & Reserve), Defense spending (% of GDP), Veterans; callout "No headcount is published for individual bases…" (`:61-65`).
* Map picker (default Terrain): Veterans lens, "Troops at home" = `countyLens(armed_forces_pct)` steel ramp, "$ per resident" = `stateLens` from `spending.per_resident` (`:70-86`).
* "Installations": component chips (counts), group buttons, size segmented Major / Major & bases / Every site, state chip, size legend; table Installation (dot, "joint") / Service (hidden <400 px) / Tier / State / Area; hover → `{cells}`; click → frame boundary (>2 cells) else `focusPoint` 3× (`:89-146`).
* "Troops and dollars by state": Troops (active/guard/civ) / Dollars (contracts/payroll/grants) / Per resident / % of GDP; stackedBars top 15 or All N; click toggles state filter (+frame) and shows a detail card: tiles, active duty by service (Army, Navy, Marine Corps, Air Force, Space Force, Coast Guard), money split, top contractors, "Contract dollars by county" chips linked to county rows (`:149-237`).
* "Garrison cities" (note = `rules.encampment`): table Metro / Tier ("Fortress"/"Garrison", ⚓ naval) / In uniform / Share (`:240-258`).
* "Ranges and restricted ground": table Range / State / Area; hover cells in `#f09a7f`; click frames (`:261-273`).
* "Veterans and troops at home": States/Metros/Counties (≥10K) table Place / Veterans / Share / In uniform (`:276-301`).
* Map: bubbles "bases" (rMax 14, value = min(area, 3000)), hover → table hot + boundary cells (no beacon) (`:312-323`). Map hover: state stack, range (cell or `item.kind==="range"`), installation (`item.kind==="fort"` or boundary cell), garrison, veterans rows (`:354-368`). Map click: fort → fly; plain state click (no city) toggles the state filter and consumes (`:369-378`). Esc clears state.

#### Commerce, "Master of Trade" (`A/views/commerce.js`)
* Loads `trade.json` and `infrastructure.json` (`:18`). Trade: `zones[]{id,name,short,kind,states,cities,anchor{city,cell},counties,totals_musd,partners[[id,v,mode]]}`, `routes[]{a,b,path(cells),value_musd,modes{mode:share},top_mode,top_commodity,rank,tons_k,dist_km,tmiles_m}`, `modes`, `commodities`, `national_musd{domestic,import,export}`, `rule`, `path_note`, `vintage`. Infra: `ports[]{id,name,state,x,y,cell,tons,domestic,imports,exports,year,rank}`, `airports[]{id,name,city,state,x,y,cell,hub,enplanements,enplanements_prev,cargo_lbs,year}`, `hubs`, `roads/rail [a,b,class]`, `road_classes`, `rail_tiers`, `rules`, `vintage`.
* Mode palette `MODE_COLOR` (truck, rail, water, air, multiple, pipeline, other) (`:12`).
* Tiles: Domestic freight, Busiest port, Busiest airport; FAF callout (`:31-35`).
* "Trade routes": value-weighted mode shareBar (hover fades other modes, click filters); filter chips (mode, zone); route barList (rank when unfiltered, sub "mode · commodity"); hover → hot route + zones' city footprints/anchor; click → route detail card (Value, Weight, Distance, by-mode, largest commodity) and frames the path (`:55-151`).
* "Freight zones": table Zone / Within / To & from other zones (bar) / Foreign trade; click → zone filter (`link.base`, frame) + detail card with partner barList (click partner → that zone) (`:154-192`).
* Overlay `adv-commerce-routes` (world, z 18): smoothed quadratic path through hex centres; width `1.2+4.5√(v/vMax)` px with dark casing; pipeline dashed; skips non-hot routes when a static layer whose id matches /trade/ is visible; hot route gold with endpoint dots (`:195-245,398-411`).
* "Ports": stackedBars top 15 domestic/imports/exports tons. "Airports": Passengers (±% on previous year) / Cargo, top 15. "On the map": Ports & airports / Ports / Airports / Routes only; port bubbles (blue, rMax 20), airport bubbles (gold, rMax 16, hubs only `hub && hub!=="N"`) (`:260-338`).
* "Roads and rails" (collapsed): hex-link counts per road class / rail tier + rules, pointer to the Map menu (`:341-348`).
* Map hover: route under cell (`routeCells`) or `item.kind==="route"`, port/airport items, zone of the metro (`:364-376`). Map click: port/airport → fly; route → select (not when a city is clicked) (`:377-383`). Esc: unselect route, then clear zone/mode.

#### Culture, "Keeper of Wonders" (`A/views/culture.js`)
* Awaits `wonders.json` (`wonders[]{id,name,short,kind,rule,rank,state,x,y,cell,cells,metrics{visits,rd_usd,designated},curated}`, `rules[]{id,text,curated}`, `national{park_visits,park_visits_year}`); `disasters.json` loaded lazily after mount (`:21-22,206-212`).
* Tiles: Wonders (park units · universities · landmarks), Park visits, then "$1B+ disasters" once disasters load (else "Adherents ≈ n / 100") (`:38-47`).
* Map picker (default Terrain): Faith, Tradition (`faith_tradition`), Amenities, Disasters lenses (`:52-61`).
* "Wonders" (kicker "Each chosen by a published rule"): kind segmented (All/Nature/Universities/Landmarks); per rule heading + rule text + barList (no rank if curated); value visits or R&D; bubbles "wonders" fixed 9 px, coloured by kind (`:64-107`).
* "Faith" (kicker "2020 U.S. Religion Census"): lens note as caveat; shareBar residents by county's largest tradition (categories from the `faith_tradition` lens); top 10 states by adherents per 100 (Most/Fewest), click colours map by faith and focuses state (`:118-157`).
* "Amenities and wellbeing" (kicker "CDC PLACES"): lens note/description; histogram `amenities` with marker 100 "average county"; table counties ≥50K Index / Mental distress (`mhlth`) / Lonely (`loneliness`) (`:160-186`).
* "Disasters" (kicker "FEMA declarations · NOAA billion-dollar events"): FEMA type shareBar (hover = counties with that type); "By state" table FEMA / $1B+ events / Its share of the cost; "Most-declared counties"; "Declared in the last N months" (hover outlines designated counties); NOAA events per year column chart; "The costliest" list (`:214-318,354-368`). Reads `fema.{types,states[abbr]{total,by_type},counties{columns,rows},recent[],recent_days,as_of,window,rule}`, `noaa.{national{events,cost_usd,by_year,costliest},states[abbr]{count,cost_usd},years,unit,rule,final}`.
* Map hover: faith/disaster state rows, amenity bin/table, county disaster row, wonder via `item.kind==="wonder"`; map click on a wonder → fly (`:320-336`).

#### Explorer, "Cartographer" (`A/views/explorer.js`)
* `await extendData(data, ["military","districts","citizens"])` so every optional column is pickable (`:45`). Variables = the level's `fields` from `buildData` + extensions (section 6.4); grouped by `field.group`. Lens link: `field.lens` (→ `app.lensById`).
* State: level (`ctx.params.level`, else localStorage, else `metros`), `cols` per level, `xy` per level `{x,y,s,c,logx?,logy?}`, filters, selection; persisted to `localStorage["advisors.explorer.v1"]` (level, cols, xy only) (`:11-20,37-56`).
* "Explore the data": Level segmented (States/Metros/Counties); "Columns (n)" `<details>` popover of grouped checkboxes (title = field description); filter builder: field select, op (`> ≥ < ≤ =` numeric, `= contains ≠` text; `=` numeric tolerance 0.5%), value parsed by `parseNum`, Add/Enter; presets 1M+ people / 250K+ (counties: 100K+ people); filter chips with ✕, "Clear all", Frame on map; summary "n of N · people · k selected" (`:60-81,117-232,390-394`).
* "Table": name + chosen columns; numeric cells `fmtCell`, tooltip `fmtValue`; bar on the sort column (population if shown); `SHORT` header overrides (`:22-33,234-261`); selection row ("n selected on the chart", Only show the selection) (`:363-374`).
* "Chart": selects X, Y (numeric), Size (numeric or None), Colour (any field or None); log X/log Y checkboxes, auto-log when all values >0 and max/min >60; colour numeric → seq ramp (heat if `higher_is==="bad"`, log if skewed) or div for `signed`; text → first 12 categories from a fixed 12-colour palette + "others"; labels = 10 (states) or 6 most populous; lens buttons for plotted columns with a lens ("Show X on the map as a lens"); field descriptions under the chart; footer sources from the plotted fields' `source` (`:263-361`).
* Map linking: brush → base highlight; with filters and no brush, rows passing filters are outlined when ≤300 (counties ≤1500) (`:363-382`). Map hover → row hot in scatter and table (`:415-419`). Esc clears selection.

### 6.6 Advisor copy worth renaming (Civ/US flavour)

* Registry names/roles/blurbs: table in 6.5 (`A/index.js:16-27`). Council groups "Wealth and work", "People and land", "Defense", "Your own questions" (`A/index.js:32-35`).
* Shell: "Advisors", "Advisors: explore the data behind the map" (`A/index.js:72,76`); "Council", "All advisors", "Close the advisors (Esc)" (`:91-93`); "The {role} is gathering the figures…" (`:167`); "Your council" / intro "Each advisor opens a dashboard on one part of the real economy…" (`:247-248`); source-list note "All figures are public data: Census ACS … FEMA and NOAA." (`:251`).
* Core: "Read with care", "Sources", "All sources, files and checksums in the Almanac" (`A/core/view.js:154-157`); "Frame on map" (`:148`); "Showing X lens"/"Show X lens on map" (`:100`); "Map" picker label (`:116`); "(off screen)" (`A/core/link.js:132`); "N points · drag to select" (`A/core/scatter.js:59`); "No data." (`A/core/charts.js:70`); "No rows." (`A/core/table.js:102`).
* Empty states: "resources.json is not built…" (`energy.js:22`); "military.json is not built, so the General has nothing to report." (`military.js:38`); "trade.json and infrastructure.json are not built, so the Master of Trade has nothing to report." (`commerce.js:20`); "counties.json is not built, so the county charts are missing." (`people.js:65`, `knowledge.js:74`); "world.json has no land-cover shares." (`land.js:18`); "wonders.json is not built." (`culture.js:107`); "Reading the disaster records…" (`culture.js:190`).
* Section titles: Energy "The national power mix", "Filter the map", "Sites", "Power by state", "What the symbols mean"; Economy "GDP by industry" (kicker "United States"), "Metro economies on the map", "Leading metros", "Who specialises in what", "Growth vs output"; People "Who is growing, who is shrinking", "How crowded", "Age and immigration"; Prosperity "What a home costs", "Poverty", "Rent burden by metro", "Unemployment"; Knowledge "The Science yield", "Degrees and income", "Who is offline"; Land "What covers the country" (kicker "Lower 48"), "The states' make-up", "Who works the land"; Military "Installations", "Troops and dollars by state", "Garrison cities", "Ranges and restricted ground", "Veterans and troops at home"; Commerce "Trade routes", "Freight zones", "Ports", "Airports", "On the map", "Roads and rails"; Culture "Wonders", "Faith" (kicker "2020 U.S. Religion Census"), "Amenities and wellbeing" (kicker "CDC PLACES"), "Disasters"; Explorer "Explore the data", "Table", "Chart".
* Civ vocabulary in data labels: yields "<Yield> workers" (`data.js:80`), "Science yield" (`knowledge.js:49`), garrison tiers "Fortress"/"Garrison" (+naval ⚓) (`data.js:380`, `military.js:250`), "Wonders", district/"City type" badge (`data.js:391`), citizen labels "Executives & managers … Born abroad (1-yr)" (`data.js:425-433`), "Citizens: work/age/commute/education/origin" groups (`data.js:439`).

### 6.7 Theme coupling in the advisors

**Reuse as-is (country-neutral mechanics)**
* Shell, mode, hash, dock, council, keyboard: `A/index.js` (only `ADVISORS`/`COUNCIL` content and the source note at `:251` change).
* `A/core/charts.js`, `scatter.js`, `table.js`, `link.js`, `frame.js`, `util.js`, `view.js`, `emblems.js` (glyph art is generic; keep ids), `lenses.js` (`growthLens`, `scienceLens`, `countyLens`, `stateLens` work off yields/levels).
* `A/core/data.js` level machinery (`makeLevel`, roll-ups, `SUMS` share maths, `rowsHighlight`, `extendData` pattern).
* Generic views by structure: People, Prosperity, Knowledge, Land, Explorer, Economy (they only read nation/state/city/county fields), once copy is changed.

**Must change for another country** (file:line)
* Unit of "state": rows keyed by `s.abbr`, sub = abbr (`data.js:182`); metro `sub` = `states.join("–")` (`data.js:203,205`); county roll-up keys `r[col.state]` (abbr) and `r[col.cbsa]` (`data.js:137-138`); military/disaster dicts keyed by state abbr (`military.js:48-49,186`, `culture.js:235-239`). Explorer placeholder "e.g. TX" (`explorer.js:177,186`).
* US statistical-area concepts: Metro vs "Micro" via `c.metro===false` and OMB 50,000+ description (`data.js:205,213`); CBSA as metro key; "OMB 2023 delineation" caveat (`economy.js:207`); `cbsa_delineation` source (`economy.js:204`).
* Census table codes and vintages in field descriptions: B01003, B23025, B01002, C15003; "ACS 1-year"/"ACS 5-year" defaults (`data.js:63-64,69,78,445-446`, `military.js:72`).
* County naming: `shortCounty` strips " County"/" Parish" (`data.js:285-287`); counties as the third level (`data.js:225-272`).
* Land cover: NLCD class keys/labels/colours (`data.js:25-31`), "NLCD 2021" text (`land.js:49,162`), "Lower 48" kickers/markers (`land.js:49`, `people.js:101`, `prosperity.js:106`).
* Energy/resource taxonomy: type ids in `GROUPS` (coal_plant, gas_plant, pumped_storage, rare_earths, … oil/gas "shale play") (`energy.js:10-16,79,124`); sources EIA 860M/coal, MSHA, EIA shale plays and thresholds caveats (`energy.js:182-187`); `energyField` source `eia_860m` (`data.js:190`).
* Economy: BEA GDP wording and `bea_gdp`; kicker "United States" and "U.S." strings (`economy.js:35,139,156,197`); `government`→`public_admin` industry-key mapping (`economy.js:14,47,199`); default industry `manufacturing` (`economy.js:94`); `METRO_MIN` 250K etc. are population thresholds to retune (`economy.js:12`, `people.js:10`, `prosperity.js:10-11`, `knowledge.js:11`).
* Districts: QCEW + NAICS (`industries[top.naics]`, "share of US jobs") (`data.js:385-422`); citizen categories tied to ACS tables incl. "Born in the state" (`data.js:425-457`).
* Military (whole view): DoD components and US branch palette/short names (Army, Navy, Air Force, Marines, Reserve, Army/Air National Guard) (`military.js:13-27`); Space Force/Coast Guard breakdown (`military.js:215`); MIRTA/DMDC/OLDCC field descriptions (`data.js:355-363,376`); `STATE_NAMES` AK/HI/PR (`military.js:387`); Connecticut/Alaska/Hawaii notes (`military.js:227,308`); "Utah Test and Training Range … Nevada" caveat (`military.js:307`); garrison headcount rule text (`military.js:258`).
* Commerce: FAF zone model (`kind==="rest_of_state"`, "metro areas and the rest of each state") (`commerce.js:156,184`); short tons/ton-miles (`:145-146,275`); FAA hub codes (`hub!=="N"`, `infra.hubs`) and "lb" landed weight (`:305,327,334`); USACE/FAA/Natural Earth caveats (`:356-360`).
* Culture: US Religion Census (`culture.js:44,120`), CDC PLACES and "Kentucky and Pennsylvania have no PLACES data" (`:162,185`), NPS park visits/units and rule titles "National parks/Other park units/Research universities" (`:16,40-41`), FEMA declarations ("DR-" ids, all-caps titles title-cased, Connecticut planning regions) (`:197,217,226,290,351`), NOAA billion-dollar CPI series (`:198,248-249,311`).
* Council source note listing Census ACS, BEA, BLS QCEW, EIA, MSHA, USGS, DoD, FHWA, USACE, FAA, NPS, NSF, Religion Census, CDC PLACES, FEMA, NOAA (`A/index.js:251`).
* Locale/currency: `$` prefixes in `fmtCell`/tiles and `parseNum` stripping `$` (`fmt.js:55,80`), `toLocaleString("en-US")` counts (`table.js:71`, `scatter.js:59`); "Alaska and Hawaii are not on the map" (`explorer.js:358`).

---

## 7. Map-layers extension (`ext/layers/*`)

`install` (`index.js:22-50`) builds a model (`model.js createModel`), registers 9 static layers (`layers.js
makeLayers`) and 6 toggles (`index.js:13-20`), and feeds `infrastructure`, `military`, `wonders`, `trade` (main.js loads
them eagerly after the first frame, `main.js:38,1263-1268`); a missing file leaves its layers empty. `app.mapArt =
{model, on, layers}`. Drawing helpers live in `render/art/improvements.js` and `render/art/sites.js` (outside this
scope); the gallery (`dev/gallery.js`) calls the same factories.

Toggles (menu order):

| Toggle id | Label | Icon | Default | Title (tooltip) | Layers |
|---|---|---|---|---|---|
| roads | Roads | `t-road` | on | "Interstates and major highways (Natural Earth, as map art)" | roads |
| rail | Railroads | `t-rail` | on | "Main and secondary rail lines (Natural Earth, as map art)" | rail |
| hubs | Ports & airports | `d-harbor` | on | "USACE principal ports by tonnage, FAA primary and cargo airports" | hubs |
| military | Military | `m-army` | on | "DoD installations as forts, the largest ranges as restricted ground" | forts, restricted, plates |
| wonders | Wonders | `w-landmark` | on | "Most-visited parks, top research universities and curated landmarks" | wonders, protected, plates |
| trade | Trade routes | `t-trade` | **off** | "The 40 largest freight flows between states (FAF5 estimates)" | trade |

Layers (`layers.js:44-224`; every `sig()` = model version, so a data arrival or toggle re-renders the cache; nothing
animates). No layer defines `click()`: clicking a site falls through to `mapclick` / the default selection.

| Layer id | z | minRpx | Visible when | Draws | hit → tooltip |
|---|---|---|---|---|---|
| roads | 55 | 10 (`ROAD_MIN_RPX`) | roads on + network | `drawRoads` (Interstates; major highways from Rpx 18); α .55 while a lens is on | none |
| rail | 56 | 10 | rail on | `drawRail` (main lines; secondary from 18); α .55 with a lens | none |
| protected | 57 | 3 | wonders on + parks | `drawProtected` hatch on natural wonders' multi-hex `cells`; skipped while a lens is on | none |
| restricted | 58 | 3 | military on + ranges | `drawRestricted` hatch on the 30 largest DoD ranges' cells | the range holding the hex → `tips.range` |
| hubs | 65 | 10 | hubs on | `drawPort` (tier, type) / `drawAirport` (tier) at decluttered sites | `hitSites` → `tips.port` / `tips.airport` |
| forts | 66 | 8 | military on | `drawFort(kind from component, tier, joint, muted = non-active status, coastal, airfield)` | → `tips.fort` |
| wonders | 67 | 2.4 | wonders on | `drawWonder(kind, variant, motif, rank)` | → `tips.wonder` |
| plates | 68 | 30 | wonders or military on | name plaques (`drawPlaque`) under wonders (by rank) and, at Rpx ≥ 60, major forts; skip overlaps with each other, estimated banner boxes and City View metro hexes | none |
| trade | 85 | 2 | trade on | `drawTradeRoutes` arcs between each zone's largest city, styled by dominant mode (`MODE_STYLE`: Truck, Rail, Water, Air, Multiple modes, Pipeline, Other) | `hitRoute` → `tips.route` |

Site placement (`model.js`): each site keeps its true `cell`; if that hex is blocked (city tile, metro spill tile,
or the two hexes above a city ≥ 250K where its banner stands) it is drawn on the best free hex one ring out (two rings
if needed; water only for ports and coast/bridge/dam motifs) and marked `nudged` (`:160-210`); sites in a shared hex
take ring slots at 0.52 R (0.64 R in city hexes), preferring the lower half, and shrink (×0.74 for 2, ×0.6 for 3+)
(`:213-253`). Zoom rules (`SITE_RULES`, `:56-73`): ports appear at Rpx 10 (rank ≤ 12), 22 (≤ 50), 40; airports by tier
10/15/22/36/36; forts major 8, base 22, site 40; wonders 2.4; sizes clamp(Rpx × factor, min, max). Declutter
(`visibleSites`, `:269-292`): greedy by priority (wonders by rank, then forts, ports by rank, airports by tier), a site
overlapping > ~40% of a kept one is skipped; cached per 0.25 px zoom bucket so hit tests match the drawing.
Wonder motifs are hand-mapped by wonders.json id (`WONDER_MOTIF_BY_ID`, `:25-39`, e.g. `nps-GRCA` canyon,
`nps-STLI` statue); universities hash to hall/redhall/spire.

Tooltips (`tips.js`, HTML, every value escaped; a nudged site adds "Drawn on the next hex so it stays visible; its true
location falls in X's city hex.", `layers.js:33-38`):

| Kind | Lines |
|---|---|
| port | **name** "Coastal port / Great Lakes port / Inland river port, ST"; "#rank by tonnage · **tons** short tons (year)"; "Foreign x · domestic y"; "Imports · exports"; muted "USACE principal ports; placed at the port area's centre (long river ports are approximate)." |
| airport | **CODE · name** city, ST; "Large hub / Medium hub / Small hub / Nonhub primary airport" or "All-cargo airport…"; "**N** boardings in Y (+x% on Y−1)"; "All-cargo landed weight N lb"; muted "FAA CY enplanements and all-cargo data." |
| fort | **name** ST; component name (military.json `components`, else Army / Navy / Air Force & Space Force / Marine Corps / Army National Guard / Air National Guard / Reserve / Defense agency) + " · joint base" + " · Major installation/Base/Site" + " · semi-active/caretaker status"; "Boundary N km²"; muted "DoD MIRTA. Sized by boundary area: no per-base headcount is published." |
| range | **name** ST; "Restricted ground · component · N km²"; muted "One of the 30 largest DoD boundaries (MIRTA), drawn on the hexes it covers." |
| wonder | **name** ST; university: "Great university · #r by research spending", "R&D $X (FYy), p% federal", "N students (12-month headcount, y)"; curated: "Landmark · hand-picked (curated, not ranked by data)", visits, "National Historic Landmark since y"; parks: "Natural wonder · #r by visits among National Parks / other park units", visits, area; + the wonders.json rule text |
| route | **A ⇄ B** "trade route #r"; "**$X billion** of freight a year, N short tons (FAF y estimate)"; mode shares ≥ 5%; "Top commodity: …"; muted "Both directions summed. Drawn as an arc between each zone's largest city: FAF records where freight starts and ends, not its route." |

---

## 8. Almanac (`ui/pedia.js`)

Modal `#pedia` (`aria-modal`, Tab trapped inside the card, click on the backdrop or ✕ closes, Esc closes; focus
restored). Left nav header "Almanac" + one button per page (phones: horizontal scrolling strip, full-screen card,
`style.css:533-538`). `open(page = "About this map")`; the panels' "Almanac ›" open "Yields". Pages (`:24-127`):

| Page | Content and data it renders |
|---|---|
| About this map | Prose: real US drawn like a strategy game; "The lower 48 states are projected (Albers equal-area) and cut into `cols×rows` hexes, each `2·radius` km corner to corner" (from `world.grid`); cities = ACS 1-year metro/micro areas (~65,000+) at their principal city; controls summary; the address bar always holds a link |
| Yields | Intro ("Civilization's yields mapped onto real measures … Gold is GDP"); table of `nation.yields` (glyph, coloured label, "(GDP)" for gold, `description`); "Amenities & housing" definitions (B23025; rent × 12 ÷ income) |
| States | How state numbers work (`nation.vintage`, `gdp_vintage`); ranks compare "the 48 contiguous states and the District of Columbia"; Alaska, Hawaii and territories not mapped; multi-state metros listed under every state; note when states.json is missing |
| Terrain | ETOPO1 averaging, relief and hill-shading prose; tables from `world.tables` (resolved by `terrain.js resolveTables`): Land cover (`cover[]` with id > 0: swatch, `COVER_ICON` glyph for forest/farm/urban keys, **name**, `rule`), Relief (`relief[]`), Water (`water[]` id > 0); "Beyond the borders" (Canada, Mexico, Cuba, the Bahamas under fog) |
| Lenses | How lenses are built (7 sample points per hex, small dense counties added to the hex at their centre, population-weighted income/home value; `lenses.vintage`); then per group (`g-<id>` icon heading) per lens: glyph, name, description, ramp strip, "Scale: `log|linear`, `d0–d1` `unit` · higher is better/worse · `<source title>`" |
| Resources | Intro (biggest power plants, mines, oil & gas fields; thresholds; zoom; R key); per category (energy → "Energy", mineral → "Minerals", agri → "Agriculture"): table Type (medallion in `type.color` with legible ink, name, "value in unit"), What counts (`type.description` + "Source: `<source title>`"), Sites (count of `resources.items` of that type) |
| Sources | Every `sources.json` entry: h4 `title`; `description`; muted "`publisher` · `license` · `vintage` · homepage link"; table of `files[]`: `url` (code), `retrieved` date (first 10 chars) and size `bytes/1e6` MB. (`used_for` is not rendered.) |

Lens/rule provenance elsewhere: legend source line (§3.3), report source line (§2.2), City View footnotes and
`districts.json rule.text` / `citizens.json rule` / `military.json rule` / `wonders.json rules[].text` /
`trade.json rule` (tooltips), all rendered verbatim from data.

---

## 9. Share, help, keyboard, URL round-trip, mobile

### 9.1 Share (`app/share.js`, `main.js:693-792`)

`#btn-share` ("Share") toggles `#share-pop` (positioned under the button, right-aligned): title "Share this view",
buttons "Copy link" and "Download image `1600×900 PNG`", a status line (aria-live) and a hidden read-only URL input.
- Copy link: `url.flush()` first (so the hash is current), then `navigator.clipboard.writeText(location.href)`,
  fallback `execCommand("copy")` on a hidden textarea; success → status "Link copied to the clipboard" + toast "Link
  copied"; failure → "Copy this link:" + the URL input selected.
- Download image: status "Drawing the map…", `composeImage(getInfo())` → PNG blob → download as
  `united-states-<lens|terrain>[-<selection-slug>].png` (`main.js:787-790`); status "Saved …" or "Could not create the
  image in this browser."
- `composeImage(info, {height = 900})` (`:61-185`), 1600 px wide: map area = height − 118; caption strip 118 px
  (gradient `#24364a → #111a25`, gold rule). Left: emblem (gold ring, blue `#2a4d8f` disc, white 5-point star) + "UNITED
  STATES" (bold 36 px serif, tracked) + italic "A strategy-map atlas of the real economy". Middle (x 640): lens icon +
  "`NAME` LENS" (or "TERRAIN") + 330 px ramp with "≤ lo" / "≥ hi" (`formatLensValue` at t 0 and 1), or "Land cover,
  relief, rivers and resources". Right: "STATE"/"CITY" kicker + selection name (ellipsised to 460 px), credit "Data:
  Census ACS, BEA, NOAA, USGS/MRLC, EIA, Natural Earth" (`CREDIT`, `:28`), site label in gold (`SITE_URL =
  "karpathy.ai/usaciv"`, `:7`; empty → host+path, or "usaciv" on localhost). Thin gold frame.
- Off-screen map (`renderShareMap`, `main.js:694-748`): a fresh Camera sized to the image at ≈ on-screen css scale
  (pixel ratio k = clamp(W / visible width, 1, 2)); centre = centre of the visible area; scale = min(cover, max(contain,
  no-fog fit: world width × 1.2 / land height)); frame kept within the world ± 10%; nudged up 14 px for banners. Draws
  via `render/snapshot.js renderToCanvas` with overlays `snapshot && z < 100` and static layers with `snapshot !==
  false` (fallback: `drawStatic` + `drawOverlay`), then `shareVignette` (deep-water fades where the frame passes the
  world edge + a radial vignette), then banners. Hover is cleared.

### 9.2 Help modal (`app/help.js`) and every shortcut

`?` toggles `#help` ("Controls"); three columns (`ROWS`, `:7-27`) + foot "Every number traces back to public data:
open the Almanac for sources. The link in the address bar always reopens this exact view. Source code:
usaciv-source.zip (MIT; run it with uv, see its README)." Tab is pinned to the close button.

| Key / gesture | Action | Where |
|---|---|---|
| Drag, ←↑→↓, WASD | pan (held keys: 750 px/s; arrows are left to a focused slider / lens picker / share pop / report) | `main.js:1069-1084,1115-1118` |
| Wheel, `+`/`=`, `−`/`_` | zoom (wheel exp(−Δ·0.0022), Δ clamped ±300; keys ×1.5 about the centre) | `:1060-1066,1119-1120` |
| Double-click / double-tap | zoom ×2 at the point (never selects) | `:999-1007` |
| Two fingers | pinch zoom + pan | `:966-977` |
| Minimap click/drag | jump | `minimap.js:22-28` |
| Click city / land | open City View / state panel | §1.2 |
| `/`, Ctrl/⌘ K | focus search (⌘K works even while typing; ignored while help or Almanac is open) | `:1103-1114` |
| L / Shift L | next / previous lens | `:1121-1124` |
| R | resources on/off | `:1125` |
| `?` | help | `:1110` |
| Esc | closes, in order: help → search → share → report → lens picker → map-layers menu → Almanac → active mode (`onEscape`) → `escape` event handlers → selection | `:1087-1098` |
| Legend slider ←/→/↑/↓, Esc | move / clear the band | `lenses.js:430-440` |
| Lens picker arrows; map menu ↑/↓; report tabs ←/→/Home/End; search ↑/↓/Enter/Esc | in-widget navigation | §2-4 |

Keys are ignored while typing in inputs (except Esc and ⌘K) and with Ctrl/Meta/Alt held; window blur releases held
pan keys (`main.js:1131`).

### 9.3 URL round-trip

See §1.4. Every user-visible state that matters for sharing is in the hash: lens, selection, camera, map toggles,
City View, advisor state. Not persisted: the band, open popovers, Almanac page, compare set, citizens pin. Per-browser
`localStorage`: `civusa.recentLenses`, `cityview.legendOpen`, `advisors.explorer.v1` (Explorer level, columns, axes).

### 9.4 Mobile behaviour (≤ 700 px unless noted)

- Top bar scrolls sideways with edge fades; brand text and the `/` hint hidden; brand then search at the front (`style.css:474-490`). (Desktop: `#turn` hidden ≤ 1380 px, `style.css:445`.)
- Lens area becomes a full-width bottom dock; button labels hidden; map-layers menu rows 42 px tall.
- Quick panel and every `app.ui.dock` = 55dvh bottom sheets with a grip; swipe down > 80 px closes (panel,
  City View); `visibleArea` keeps the map above the sheet (top 45%), and land taps fly to the state.
- Minimap hidden behind a round toggle button; hidden while a panel is open.
- Yield report spans the width under the bar; Almanac is full screen with a horizontal page strip.
- Tooltips are mouse-only (`pointermove` with `pointerType === "mouse"`, `main.js:960`); touch uses tap/pin
  equivalents (legend tap clears, citizens tap pins).
- City View: tile pills limited to the 5 most populous hexes (`mapLayer.js:256-258`); legend folded to one line.

---

## 10. Dev tools

Paths are relative to `web/dev/`. Both tools are static pages served from the same web root as the app (they import `../js/...` and fetch `../data/*.json`); `noindex`, no favicon, same navy/gold dark theme tokens (`art.html:10-14`, `trailer.html:10-14`). Opened by URL only: gallery header comment gives `http://127.0.0.1:8765/dev/art.html` (`gallery.js:2`); nothing in the app links to them (the two dev pages link to each other: `art.html:50` Trailer, `trailer.html:44` Art gallery).

### 10.1 Art gallery (`art.html` + `gallery.js`, 708 lines)

**Purpose**: every piece of tile art drawn side by side by the REAL art modules, so an artist's change shows on reload (`gallery.js:1-8`). Everything is synthetic except banners, which use `data/cities.json` + `data/nation.json` (`gallery.js:416`).

**Page** (`art.html`): sticky header with h1 "Art gallery", anchor nav (Terrain, Landscape, Cities, Water, Map layers, Sites, Citizens, Icons, Banners, Trailer; `:46-50`), checkboxes `#opt-outline` "hex outlines", `#opt-light` "light page" (toggles `body.light`, `:17`), `#opt-lod` "LOD labels" (checked), button `#btn-reload` "Reload art" (`location.reload()`, `gallery.js:707`). `<main id="gallery">` starts with "Rendering…". Each option change calls `renderAll()` (`gallery.js:703-706`); `renderAll` runs the steps in order terrain, scene, cities, water, layers, sites, citizens, icons, banners, catching per-step errors into `.err` (`:684-700`).

**Imports** (`gallery.js:9-23`): `world.js` (prepareWorld, applyLens, terrainColors), `terrain.js` (resolveTables, COVER), `color.js` STATE_PALETTE, `render/map.js` drawStatic, `render/art/{terrain,city,water,lod,improvements,sites,people}.js`, `icons.js` (drawIcon, ICON_IDS, ALIASES), `render/banners.js` drawBanners, `ext/layers/{model,layers}.js` (createModel, SITE_RULES, makeLayers).

**Layout engine**: constants R=25 km; four zoom tiers `TIERS=[8,14,28,60]` hex radius css px (far/mid/near/close; `:25-26`); `DPR=min(2,devicePixelRatio)`; helper `makeCanvas` makes one canvas per tier in a `.scroll` card (`:36-49`), `section()` and `tierBlock()` add h2/h3 headings (`:51-65`), `tierName` = `lodFor(R)` + "R n px" (`:67`). `synthWorld()` builds a world.json-shaped object (two fake states "Alpha"/"Beta", `:92-117`). Grids are CSS-pixel cells sized from the tier (e.g. `colW=max(sqrt3*R+26,92)`).

| Section (id) | Fn | What is drawn |
|---|---|---|
| Terrain (`terrain`) | `renderTerrain` `:124` | grid cover x relief: 12 columns (cover ids 1-11 + "foreign" fog), 6 rows (Flat/Hills/Mountains/Peaks, Flat/Hills 35% forest); fill `w.colors[i]` then `drawTerrainGlyphs` when R > `GLYPHS_MIN_RPX`; shade disabled (`:146`) |
| Landscape (`scene`) | `renderScene` `:227`, `sceneWorld` `:186` | 26x16 synthetic map (ocean, coast, lake, 3 rivers, 2 states, foreign land north, urban, 4 cities, 1 capital) via real `drawStatic`; close tier is a centre crop (`:237`) |
| City tiles (`cities`) | `renderCities` `:259` | `drawCityTile` on a grass hex for pops 80K, 250K, 800K, 3M, 20M + capital; labelled `cityClass(p).id · fmtPop` (`:265`); dot/hidden states via `cityIsDot`/`cityTileVisible` |
| Water (`water`) | `renderWater` `:305` | deep ocean/ocean/coast/lake hexes with `drawOceanTexture`+`drawWaterGlyphs`; rivers by rank 1,3,5,8 (`:360`) |
| Map layers (`layers`) | `renderLayers` `:537`, data `:465-535` | made-up roads (I-1, I-2, dirt-track highway), rail, ports, airports, forts, restricted range, park, 3 wonder kinds, 4 trade arcs, via `createModel`+`makeLayers` all-on (`:547`); prints per-layer ms timings (`:557`) |
| Sites (`sites`) | `renderSites` `:562` | glyph groups: Forts (army/navy/air/marines x major/base, guard, reserve, joint, caretaker), Wonders (every `WONDER_MOTIFS` motif), Ports (tiers 0-2, Great Lakes, river), Airports (L/M/S/N/cargo), trade markers (cart/boat/rail/plane/barrel), plaque (`:569-590`) |
| Citizens (`citizens`) | `renderCitizens` `:643` | every kind in `CITIZEN_ROWS` at 16/24/40/64 px, 5 hair variants, dimmed, disk-backed, plus `citizenSVG` at 28 px (`:660-677`) |
| Icons (`icons`) | `renderIcons` `:378` | all non-alias `ICON_IDS` sorted: medallions at 14/20/32 px + bare glyph at 32; then resource medallions with value pips 1-5 (`r-nuclear, r-wind, r-solar, r-coal_mine, r-oil`; `:398-400`) |
| Banners (`banners`) | `renderBanners` `:410` | `drawBanners` with real cities (short/long names, with/without growth, capital, selected) at three zooms: R 6 compact, 16, 30 with yield strip (`:440`) |

### 10.2 Trailer maker (`trailer.html` + `trailer/*`)

**Opened** at `/dev/trailer.html` (module `trailer/main.js`, `trailer.html:58`). `?save` in the query makes Render also POST outputs to an optional local receiver `http://127.0.0.1:8799/` (`main.js:20,398`). Output is a 30 s, 1920x1080, 30 fps (`storyboard.js:18-19,106`; 900 frames) H.264+AAC MP4, rendered offline frame by frame, entirely in the tab.

**UI** (`trailer.html:37-56`): h1 "Trailer"; buttons `#btn-render` "Render" (disabled until loaded), `#btn-download` "Download MP4" (enabled after a render; saves `trailer.mp4`, `main.js:399-406`), `#btn-test` "Self-test muxer" (runs `runMp4SelfTest`, status "MP4 self-test passed (N checks)", `:407-410`); checkboxes `#opt-ss` "2x supersampling" (checked; `setSS` 2 vs 1, `main.js:55,397`), `#opt-sound` "Sound" (checked); link "Art gallery". Body: 1920x1080 `#preview` canvas (16:9, max 1280 wide), `#scrub` range 0..899 + `#time` "0.00 s" (`main.js:395-396`), `#status` line ("Loading data…", "Ready: 900 frames at 30 fps. Press Render.", per-10-frame progress `main.js:335`), explanatory note.
**Console API** `window.__trailer` (`main.js:4-11,154-437`): `preview(i)`, `render({save,sound})`, `audio({save})`, `snap(i)`, `motion(a,b)` (luma jolt check), `selfTest`, `muxMp4`, `stage`, `sb`, `blob`, `state`, `lastMux`.

**Booting the real app (`stage.js`)**: `loadStage("../data/")` fetches 13 JSONs (world, cities, nation, lenses, sources, resources, states, infrastructure, military, wonders, trade, districts, citizens; `:33-36`), runs `prepareWorld`, builds a fake `app` object (`registerOverlay`, `staticLayers`, cam, state; `:55-66`) with no DOM shell, creates `ext/layers` model+`makeLayers` and the City View map layer (`createMapLayer`, `buildModel`, `placeDistricts`; `:42-85`). `stage.render(canvas, view)` (`:92-143`): view = `{x,y,rpx,lens,layers{roads,rail,hubs,military,wonders,trade},banners,resources,labels,city,cityAnimMs,dpr}`; applies lens if changed, toggles layers, drives City View border animation by monkey-patching `performance.now` (`:101-109`), hides state names by emptying `w.stateLabels` for one draw (`:130-140`), draws through `render/snapshot.js renderToCanvas`. `stage.dpr=1.5` (label scale, `:90`).

**Frame pipeline** (`main.js`): per layer `drawView` renders to a `W*SS x H*SS` canvas and downsamples with high-quality smoothing (`:61-70`); `composeShot` blends the shot's layers (alpha) then calls `shot.overlay(ctx, sec, frame)` where `frame.toScreen` maps km to output px (`:72-88`). `renderFrame(i)` (`:90-135`) uses `activeShots` and transitions: **dip** = old shot fades to rgba(4,7,12,.92*d) then new rises; **punch** = zoom-blur (up to 1.16x, 4 ghost passes) + warm flash, hard cut at 40%; default = crossfade; plus a 0.7 s fade-in from half-black at start.

**Video encode** (WebCodecs `VideoEncoder`): `pickConfig` tries `avc1.640028`, `avc1.4d0028`, `avc1.42e028` (High/Main/Baseline L4.0) x `hardwareAcceleration` no-preference/prefer-software via `isConfigSupported` (`:185-197`); config `{1920x1080, bitrate 5.6e6 VBR, framerate 30, avc:{format:"avc"}, latencyMode:"quality"}`; keyframe every 60 frames (`KEY_EVERY`, `:22`); `VideoFrame` timestamps `round(i*1e6/30)`; backpressure `encodeQueueSize>6` (`:325-340`). After flush checks one chunk per frame, in order (`:346-349`), captures `avcC` + colorSpace from `decoderConfig`. Review stills (JPEG q .9) every 45 frames and each shot's first/last frame go to the receiver when `?save`.

**Audio encode** (`AudioEncoder`): `buildScore(sb)` renders to an AudioBuffer, then `encodeAac` feeds 1024-sample `f32-planar` `AudioData` chunks to an encoder `{codec "mp4a.40.2" (AAC-LC), 48 kHz, 2 ch, 192 kbps CBR}` (`:201-236`), grabbing the AudioSpecificConfig from `decoderConfig.description`. Encoder priming is measured at runtime (`aacPriming`, `:260-272`: encode a click, decode with `AudioDecoder`, find the peak; 2112 on Chromium/macOS) and written as an edit list. Aborts if mastering misses target (`:278`).

**Muxer (`mp4.js`, 415 lines, no deps)**: `muxMp4({width,height,timescale,avcC,colorSpace,samples,audio?})` returns Uint8Array. Layout `ftyp, moov, mdat` (faststart; `:9`). `ftyp` major `isom`, brands isom/iso2/avc1/mp41 (`:66-67`). moov: `mvhd` (movie timescale `MOVIE_TS`=1000), per track `trak`: `tkhd`, optional `edts/elst` (audio only, skips priming), `mdia`(`mdhd`, `hdlr` vide/soun, `minf`: `vmhd`|`smhd`, `dinf/dref/url `, `stbl`: `stsd`, `stts` run-length, `stss` omitted if all-key, `stsc`, `stsz`, `stco` or `co64` if >4 GB, and for audio `sgpd`+`sbgp` "roll" group roll_distance -1; `:148-209`). Video entry `avc1` with `avcC`, optional `colr nclx` (from decoder colorSpace), `pasp 1:1` (`:95-110,137-145`); audio entry `mp4a` + `esds` (ES -> DecoderConfig 0x40 -> ASC; `:121-134`). No B-frames, so no `ctts`. First sample must be a keyframe. Audio muxed as 2nd track (id 2, timescale 48000), tracks interleaved in ~1 s chunks, video first (`:231-262`). Reader `parseBoxes/tracksOf/findBox` for tests (`:299-415`). `main.js:360-366` reads the file back and fails render unless top boxes are `ftyp,moov,mdat`, stsz counts equal frames/audio frames, track count matches.

**`mp4.test.js`** (`runMp4SelfTest`, 125 lines; UI button or `(await import(...)).runMp4SelfTest()`): synthetic 95-sample 1920x1080 track at timescale 30000 with bt709 colr. Checks: box order/size sum, ftyp major, mdhd/mvhd/tkhd values, hdlr vide, stsd children `avcC,colr,pasp` and avcC bytes, stts `[[94,1000],[1,512]]`, stss `[1,31,61,91]`, stsc, stsz, stco -> mdat, every sample's bytes at its offset, mdat ends file, no stss when all keys, throws if first sample not key (21 video checks, `:62`). Then A/V with 120 AAC frames, skip 2112: handlers `vide,soun`, mvhd next_track_ID 3, audio tkhd/mdhd, elst `[dur, skip, 1]`, smhd, mp4a (2 ch, 16-bit, 48000), esds (0x40, stream 5, ASC), roll sgpd/sbgp, no stss on audio, per-chunk byte equality, chunks tile mdat with no gaps, >=3 interleaved chunks per track, first chunk is video. Returns `{ok, fails, checks}`.

### 10.3 Storyboard (`storyboard.js`) and overlays (`overlays.js`)

`CONFIG` (`:5-10`): `title`, `subtitle`, `url` (end-card CTA; `""` falls back to `cta`), `cta`. `buildStoryboard(stage,cfg)` (`:95`) returns `{shots, duration:30, fps:30, frames:900, fade:0.45, cfg, facts, panel}`. Shot = `{id, t0, t1, trans?, cues?, render(t)->[{view,alpha}], overlay(ctx,t,frame)}`. `trans`: undefined = crossfade 0.45 s, `dip` 0.6 s, `punch` 0.4 s, `cut` 0 (`:395-396`); `activeShots` `:397`. Every number on screen comes from `web/data` (`:1`). Camera helpers `camAt` (linear pos, geometric zoom), `camZoom` (steady ground), `camFly` (rise mid-flight), easings `smoother/glide/easeOutQ` (`:50-70`). `gatherFacts` computes land bbox and `homeRpx` whole-map zoom (`:73-89`). Time landmarks `T_ROCK=3.1, T_NY=5.8, T_LENS=9.8, T_IMP=15.3, T_CITY=19.9, T_TRADE=24.6, T_END=27.4, T_OUT=30` (`:106`).

| # | id (line) | Time | Trans | Camera / lens | On-screen text and overlays |
|---|---|---|---|---|---|
| 1 | title `:109` | 0-3.3 | (first) | slow push-in on whole map, no banners/labels | darken .42, vignette, `titleCard` (emblem, CONFIG title uppercase, ornament, subtitle) |
| 2 | rockies `:122` | 3.1-5.8 | dip | fixed world coords (1700,1420,R30) -> (1520,1560,R37), `glide` | caption "Terrain" / "Every hex from real data" / "Elevation and land cover paint the map" / source ETOPO + NLCD |
| 3 | cities `:142` | 5.8-9.8 | punch | (4080,1300,R28) -> New York end R62, smooth, drift -24 km/s | `pulseRing` on NY; caption "Cities" / city name / "$GDP · pop people" / "Metro GDP: BEA yr · population: Census vintage" |
| 4 | lenses `:180` | 9.8-15.3 | cut | pull-out via `camZoom`, then drift lensA->lensB; lenses `income, bachelors, density` cross-faded (`:160`) | `lensLegend` (name, unit, ramp, lo/hi); caption "Lenses" / "`N` lenses" / "Colour the map by income, degrees, broadband, faith…"; cues for score |
| 5 | improvements `:232` | 15.3-19.9 | cut | dive to Seattle/Puget Sound R62->72 | 4 staged layers at 1.05/1.75/2.45/3.15 s with chips: "Interstates & railroads"; "U.S.: N ports · N airports" (USACE tonnage/FAA); "N military sites nationwide"; "N wonders nationwide" ("Top parks by visits, R&D universities, landmarks") (`:217-222`) |
| 6 | city `:304` | 19.9-24.6 | cut | `camFly` down coast to San Jose, bowing +330 km inland, then City View opens (`city`, `cityAnimMs`) | `cityPanel`: name, badge, stats (people, GDP, median income), "Glowing: ...", workforce citizen rows San Jose vs "United States" with "1 in N workers", 2 districts with LQ line "N.Nx the U.S. share of jobs", source "Census ... · BEA GDP ·" (`:279-291`) |
| 7 | trade `:345` | 24.6-27.4 | punch | start on #1 route, `easeOutQ` pull-out to whole map | `caravans` (moving glows), `routeGlow`; caption "Trade routes" / "N largest interstate freight flows" / "#1: A <-> B (km), $ a year" / "Between states, N km+ apart · Freight Analysis Framework v" |
| 8 | end `:368` | 27.4-30 | cut | continues pull-out | darken .55, `endCard`: title, subtitle, facts "N public data sources · every number traceable", url/cta |

Overlays (`overlays.js`, all Canvas 2D in 1920x1080 px): timing helpers `smooth/easeInOut/easeOut/win` (`:12-21`); `vignette`, `darken`; `emblem` = gold ring, blue disc, 5-point star (`:54-75`); `ornament`; `goldText` (Palatino bold, tracked); `titleCard :140`, `endCard :152`; `caption :177` (lower-left: gold small-caps kicker, serif title, sans sub, small source); `chip :205` (pill with `drawIcon` medallion); `lensLegend :254` (cross-fades two legends, uppercase name); `pulseRing :318`; `cityPanel :343` (right ~45% panel with hard-coded labels "CITIZENS · WORKFORCE" `:416`, "DISTRICTS" `:470`, uses `drawCitizen`); `caravans :517` (additive "lighter" glows, spacing 420 km, 300 km/s, both directions); `routeGlow :547`.

### 10.4 Score (`score.js`, 693 lines)

Synthesised entirely in code, no samples: `buildScore(sb)` makes `new OfflineAudioContext(2, round(48000*duration), 48000)` (`:453`), schedules everything, `startRendering()`, then masters in JS. Seeded PRNG (`prng(20261125)`, `:23,454`) so renders are identical.
- **Key/harmony**: D major. Chord table (`:53-55`): Dadd9, D, Bm7, Gadd9, Em7, Asus, A, Dmaj9, Gmaj9, Asus9, with bass roots A1..A2. Progression (`:72-96`, 23 chords): D, Bm7, G, D, Em7, Asus, A | D, Bm7, G, A (lenses) | D/F#, G, Em7, Asus (improvements) | Dmaj9, Gmaj9, Gmaj9/B, Asus9 (city) | G, A, A (trade) | D (end).
- **Sync to storyboard**: `clock(sb)` requires shots title, rockies, cities, lenses, improvements, city, trade, end (`:39-40`); chord times use shot `t0/t1`, `hit(id)` (where a dip/punch visually lands: dip 50%, punch 40% of fade) and `cues[]` from `lenses` and `improvements`/`city` shots, so retiming the storyboard retimes the music. Tempo is therefore not fixed BPM; hits are on picture cuts.
- **Motif** `MOTIF=[69,74,76,81,78]` = A-D-E-A-F#, rhythm 2:1:1:2:4 units (`:63-65`): three bells at title, horn at lenses, echo at city, full pickup by horn+bells into the end card (`:111-137`).
- **Instruments** (class `Synth`, `:214-445`): strings = 5 detuned sawtooths with per-voice delayed vibrato and 2 low-passes (`:278`); brass = 2 saws + square, opening low-pass (`:301`); bass = low strings + sine octave below (`:325`); timpani = inharmonic membrane partials with pitch drop (`:334`); bell = struck inharmonic sine partials with detuned twin (`:377`); riser = band-passed noise swell (`:394`); drone = triangle D pedal through low-pass (`:420`). Buses (strings, brass, low, drone, perc, chimes, lead) with level automation arcs (`:140-148,457-463`) and a shared synthetic convolution reverb (generated noise IR, 3.2 s, RT60 ~3 s, `makeIR :182`); high-pass 38 Hz + 3 kHz high-shelf +2 dB on master (`:218-222`).
- **Mastering** (`:535-672`): BS.1770 K-weighted gated loudness (`loudness`), 4x oversampled true-peak, look-ahead limiter (3 ms, 120 ms release); iterates to **-16 LUFS** with ceiling **-1.2 dBTP** (`:16-17`); `masterOk` tolerance 0.3 LU. `toWav` = 24-bit PCM (`:674`). Stats shown in status line ("Score: x LUFS, true peak y dBTP").

### 10.5 US/Civ-flavoured copy (re-theme targets)

- `storyboard.js:6-9` CONFIG: "The United States", "as a strategy game — built from real public data", `karpathy.ai/usaciv`, "Open source · link below".
- `storyboard.js:127-129,150-153,206-207,358-362,382` captions: "Terrain / Every hex from real data", "Cities", "Lenses ... income, degrees, broadband, faith…", "Trade routes ... largest interstate freight flows", "N public data sources · every number traceable".
- `storyboard.js:218-221` chips: "Interstates & railroads", "U.S.: N ports · N airports", "military sites nationwide", "wonders nationwide"; `:287` row label "United States"; `:277` "the U.S. share of jobs"; `:290,153,362` source strings "Census", "BEA", "Freight Analysis Framework"; `:40` SHORT names NOAA ETOPO1/USGS NLCD/Census ACS.
- `overlays.js:66-75` emblem = blue disc with white star; `:416` "CITIZENS · WORKFORCE", `:470` "DISTRICTS"; gold/navy palette `:9`.
- `trailer.html:6` title "Trailer renderer — United States atlas (dev)", `:53` "30-second announcement trailer"; `art.html:6` "Art gallery — United States atlas (dev)".
- `gallery.js:101,220,507-509` placeholder names (Alpha/Beta, Harbor City, Capitol, Fort Alpha, "Beta Air Force Base"); `:571-576` fort kinds (army/navy/air/marines/guard/reserve); `:586-588` "Great Lakes", FAA airport classes L/M/S/N; `:488` state code "AL".
- `score.js:1` comments only; music has no text.

### 10.6 US-specific coupling

- `storyboard.js:136,214,261` hardcoded cities by name (`F.city("New York")`, "Seattle", "San Jose", requires `c.metro`); `:87` lookup by `name` + `metro`; `:137-141` NY end cam offset; `:225-226` Seattle offsets (`sea.x-55`); `:303` "bows inland" +330 km (Cascades/Sierra); `:119,124` Rockies/Colorado Plateau as raw world km (1700,1420)->(1520,1560); `:138` start (4080,1300) = Northeast corridor; comments `:135,213,260,329` (NE corridor, Puget Sound, west coast, New York<->Boston). All coordinates are in the US projection's km space.
- `storyboard.js:160` lens ids `income`, `bachelors`, `density`; `:120` source ids `etopo`, `nlcd`; `:40` ids `acs_5yr`, `acs_1yr`; `:334` parses "at least N km" from `trade.rule`; `:153` fields `ny.gdp_year`, `data.nation.vintage`; `:268` citizens row `"workforce"`; `:217-222` icon ids `t-road, d-harbor, m-army, w-landmark`; `:332-336` `trade.routes[0]`, `zones[].short`, `value_musd`, `dist_km`.
- `score.js:39` requires shot ids title/rockies/cities/lenses/improvements/city/trade/end (the score is coupled to this exact eight-shot structure); `:81-95` cue indices of lenses/improvements/city.
- `stage.js:33-36` fixed list of 13 data files; `stage.js:24` layer keys roads/rail/hubs/military/wonders/trade; `stage.js:57-58` badges via districts.
- `gallery.js:119-135` NLCD-style land-cover ids 1-11 (`PCT_KEY`, "foreign" = fog); `:416` fetches `cities.json`, `nation.json`; `:488,503-516` site fields `state:"AL"`, cbsa, components (army, air_force, navy, guard, reserve, marines).
- `main.js:20` port 8799 receiver; `gallery.js:2` port 8765.

---

## 11. User-facing copy to rename (Civ / US flavour)

| Copy | Where |
|---|---|
| "Surveying the land…" (loading) | `index.html:84` |
| Page title "usaciv — the United States as a strategy game", meta/OG text, og:url | `index.html:6-21` |
| Brand "★ United States" | `index.html:31` |
| "Turn {year} · {vintage}" | `ui/topbar.js:23` |
| Yield names Food / Production / Gold (GDP) / Science / Culture, their colours and descriptions | `data/nation.json` `yields[]`; "GDP" relabel for gold `infoPanel.js:21`, `yieldReport.js:61`, `screen.js:194` |
| Population "Residents (ACS B01003)."; "Unemployment rate" "(ACS B23025)" | `yieldReport.js:71-78` |
| "National report", "Leaderboards", "States" / "Metros", mode labels (Largest, Fastest growing, Highest, Lowest, Largest GDP, Per person, Most workers, Specialisation), "Related map: X lens", "Open advisor: X" | `yieldReport.js:196-302,405-436` |
| "Choose a lens", "Base map", "Terrain", "Lenses", "Higher is better/worse", "Hover or drag the scale…", "Showing only …", "Back to terrain" | `lenses.js:53,107,123-125,243-309,357-368` |
| "Map", "Map layers"; toggle labels Roads / Railroads / Ports & airports / Military / Wonders / Trade routes | `api.js:437,479-481`; `layers/index.js:13-20` |
| "Resources" | `main.js:822` |
| Search "Search cities & states", "No city or state matches …", "State" | `search.js:17,29,67` |
| Panel kickers "City" / "State", "★ National capital", section titles "Yields", "Amenities & Housing", "Districts · where people work", "Yields · rank among states", "Top industries · where people work", "Biggest cities", stat-row labels, "US x" comparisons, "Almanac ›" | `infoPanel.js:22-121`, `cityPanel.js:29-38`, `statePanel.js:39-48` |
| Tooltip "Click to open the city", "Click to open X", "Beyond the borders (not mapped)", "N m deep" | `tooltip.js:18-46,61` |
| Almanac page names and prose ("This is the real United States, drawn like a strategy game", "Civilization's yields mapped onto real measures") | `pedia.js:24-127,139` |
| Help rows, "Controls", foot with usaciv-source.zip | `help.js:7-43` |
| Share: "Share this view", "UNITED STATES", "A strategy-map atlas of the real economy", "LENS", CREDIT, SITE_URL, file name prefix `united-states-` | `share.js:7-8,28,118-122,216-218`, `main.js:789` |
| City View: "Open City View", "City View · Metropolitan/Micropolitan area", tabs Citizens / Districts / Economy / Workforce / Resources / Compare, "Standout citizens", rank labels | `cityView/index.js:59`, `screen.js:15-22,70,86-89`, `citizens.js:147` |
| Citizen row titles Workforce / Generations / Commute / Education / Origins, short legend labels (Executives, Engineers, Teachers & arts, Health, Service, Sales & office, Farm, Builders, Makers & movers; Under 18…; Drive alone…; No diploma…; This state / Other state / U.S. citizen abroad / Other country), verb phrases | `citizens.js:14-72`; long labels in `data/citizens.json groups` |
| District names (Campus, Commercial hub, Industrial zone, Harbor, Theater square, Entertainment complex, Aerodrome, Government plaza, Encampment, Aqueduct & dam), plaque shorts (Campus, Commerce, Industry, Harbor, Theater, Leisure, Aerodrome, Gov. plaza, Encampment, Aqueduct), tiers Garrison / Fortress | `districts.js:22-27`; names, colours, descriptions in `data/districts.json catalog` |
| City-type badges ("Knowledge city", "College town", "Tech city", "Finance capital", "Factory town", "Motor city", "Steel town", "Oil town", "Port city", "Film capital", "Resort city", "Casino city", "Air hub", "Government town", "Space city", "Military town", "Utility town", "Seat of government", "Capital city", "Diversified") | `data/districts.json catalog[].badge`; "Diversified" `districts.js:88` |
| Industry short labels (Logistics, Hospitality, Government, …) and medallion colours | `cityView/model.js:5-27` |
| Map legend "District positions are schematic", "residents per hex", "districts: real specialisations (BLS QCEW)" | `cityView/index.js:214-222` |
| Layer tooltips (USACE, FAA, DoD MIRTA, FAF, "Great university", "Natural wonder", "Landmark", hub names) | `layers/tips.js:21-108`, `render/art/sites.js:64-73,469-473` |
| Advisor names, titles, quotes, panel headings | §6 |
| Trailer captions and CONFIG | §10 |

---

## 12. Theme coupling (US-specific logic in scope)

### 12.1 Must change for another country

| # | What | file:line | Why / what to do |
|---|---|---|---|
| 1 | Capital fallback `city.id === "47900"` (Washington-Arlington-Alexandria CBSA) | `world.js:113` (used by `cityPanel.js:29`, `statePanel.js:28`, `screen.js:74`) | set `city.capital` in data, or change the fallback id |
| 2 | State hash parsing: 1–2 digit = FIPS padded to 2, else postal abbr, else name | `main.js:597-607`; `stateIndex` `world.js:402` | new region code scheme |
| 3 | State panel sub "XX · FIPS nn"; foot "N mapped states + DC" | `statePanel.js:39,48` | rename "FIPS", "+ DC" |
| 4 | `stateScope`: DC detection by abbr "DC", hard-coded `[["AK","Alaska"],["HI","Hawaii"]]` missing-state note, "States & DC" labels | `yieldReport.js:113-127` | rewrite for the new country's unmapped regions |
| 5 | Leaderboard tab "States"/"Metros", "Metros" from `metro !== false` (OMB metro vs micro) | `yieldReport.js:93-95,418-419` | region / city tier names |
| 6 | Metro thresholds 250K / 500K | `yieldReport.js:11-12` | tune to city sizes |
| 7 | `LENS_FOR` (density, income, farmland, poverty) and `ADVISOR_FOR` ids incl. industry keys agriculture/manufacturing/arts | `yieldReport.js:17-28` | match the new lens/advisor/industry ids |
| 8 | Source/table citations in copy: B01003, B23025 (`yieldReport.js:72,77`), C24030/B19025/B19013/B25064/B25077/B23025 (`cityPanel.js:37`), C24010/B01001/C08301/C15003/B05002/B01002 (`citizens.js:196-203`), C24030 & QCEW (`screen.js:249`, `cityView/index.js:73`), "Census population estimates" (`infoPanel.js:93`, `screen.js:61,129`), BEA (`model.js:88`, `screen.js:200,227-229`), QCEW/NAICS (`districts.js:96,160-164,202-204`), "EIA, MSHA and USGS sites" (`screen.js:330`), share CREDIT (`share.js:28`) | text | rewrite per data provider |
| 9 | "US x" / "U.S." comparison wording everywhere (stat rows, meters, LQ tips, citizens "US: 1 in 14") | `infoPanel.js:31-39`, `charts.js:60,67`, `screen.js:42,103,113,206,218-219`, `citizens.js:105,142,175-183,254` | national label |
| 10 | Citizens nativity categories (born in state / other U.S. state / U.S. citizen abroad or territory / foreign) and phrases | `citizens.js:56-61,71`; `data/citizens.json` | census-specific nativity split |
| 11 | Citizens' microdata assumptions: micropolitan `reliable === false` warning, "ACS 1-year release" omission messages | `citizens.js:130,155,192-193` | survey-specific |
| 12 | Districts: QCEW suppression ("BLS withheld … member counties", lower bounds), NAICS-coded `top[]` table, "federal and state only for the Government plaza and Encampment" | `districts.js:113,127,160-169,184,202-205` | a different employer-side jobs source; districts.json catalog uses NAICS codes |
| 13 | Encampment tier from `military.json.cities` (armed-forces residents, DoD installations) | `districts.js:42-81,132-142`, `cityView/index.js:7-8` | military coupling; drop or replace |
| 14 | GDP "Undisclosed by BEA" row and estimated-county logic | `model.js:81-91`, `screen.js:199-229` | BEA confidentiality specific |
| 15 | Map-layer toggles text: Interstates, USACE, FAA, DoD, FAF5, "freight flows between states" | `layers/index.js:13-20` | rename per source |
| 16 | Tooltips: port types (coastal, Great Lakes, inland river), FAA hub classes L/M/S/N, enplanements, DoD MIRTA, "30 largest DoD boundaries", NPS "National Parks", "National Historic Landmark", FAF estimate wording, short tons, "FY" | `layers/tips.js:21-106` | rewrite |
| 17 | Military components → fort kinds (army, navy, air_force, marines, army_guard, air_guard, *_reserve) | `render/art/sites.js:64-87` via `layers/model.js:96`, `tips.js:52-53` | new force structure |
| 18 | Wonder motifs keyed by US ids (`nps-GRCA`, `nhl-…`) | `layers/model.js:25-39` | re-key to the new wonders.json ids (unknown ids fall back by kind) |
| 19 | Almanac prose: "lower 48 states … Albers", "ACS 1-year … 65,000+", "48 contiguous states and the District of Columbia", "Alaska, Hawaii and the territories", "New York–Newark, Kansas City, Philadelphia", ETOPO1, "Canada, Mexico … Cuba and the Bahamas", "Manhattan, Virginia's independent cities" | `pedia.js:27-37,42-47,50-57,65-81,85-89,108-110` | rewrite |
| 20 | Canvas aria-label "Hex map of the contiguous United States" | `main.js:536`, `index.html:47` | country name |
| 21 | Share image "UNITED STATES", emblem (blue disc + white star), file prefix `united-states-`, `SITE_URL` | `share.js:7,99-122`, `main.js:789` | branding |
| 22 | Brand ★ and "United States" | `index.html:31` | branding |
| 23 | `DISTRICT_ICON` / `INDUSTRY` keys = the 20 ACS C24030 industry groups (+ BEA `government`) | `infoPanel.js:6-11`, `cityView/model.js:5-28`, `yieldReport.js:82-86` | if the new industry taxonomy differs |
| 24 | City View footprints by county GEOID (`city.counties`, `counties.json geoid/state` columns) | `screen.js:152-171` | county-equivalent unit |
| 25 | "Metropolitan / Micropolitan area" kicker | `screen.js:70` | city-tier vocabulary |
| 26 | Resource value units MW / employees / tons / km² play (shale plays) | `cityView/model.js:228-237` | per new resource types |
| 27 | Advisors and trailer couplings | §6, §10.6 | |

### 12.2 Reuse as-is (theme-neutral mechanics)

- `app/api.js` entirely (emitter, hash state, modes, docks, map toggles); `ext/index.js` loader.
- `urlstate.js` `parseHash`/`formatHash` (core keys `lens/city/state/at`; only the state value scheme is US).
- Search ranking/normalisation (`search.js`), help modal mechanics, share popover + clipboard + PNG pipeline
  (`share.js` minus copy), minimap, tooltip positioning, sheet swipe, quick-panel shell (`showPanel`), `statRow`,
  `growthSpan`, `yieldGrid` (yield set is data-driven from `nation.yields`).
- Lens dock, picker, legend, histogram, band brush, categorical swatches, `formatLensValue` (formats are data-driven).
- Yield report engine (`buildReport` structure, `rank`, `count3`, `barsHtml`, `boardHtml`, keyboard handling): only the
  stat list, thresholds and scope note are US.
- City View: mode lifecycle, dock/sheet, map layer (border, plaques, pills, labels, collision layout), banner focus,
  sparkline/meter/bar charts, figure painter and largest-remainder rounding, peers compare table, tab spy and
  `goToSection`; the data model only needs the same field names.
- Map-layers engine: site placement/nudging, zoom rules, declutter cache, plates layout, toggles. Data shapes per
  DATA_CONTRACTS.md; copy and kind tables change.
- Almanac page mechanics and Sources/Lenses/Resources/Terrain tables (rendered from data); only the prose pages change.
