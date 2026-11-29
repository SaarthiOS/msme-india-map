# usaciv, reverse-engineered

What Andrej Karpathy's [usaciv](https://karpathy.ai/usaciv/) is, how every part works, and what has to change to
re-theme it. This folder is the reference for the India × MSME fork in this repository.

| File | Covers | Size |
|---|---|---|
| [pipeline.md](pipeline.md) | The Python data pipeline: plumbing, projection and hex sampling, all 31 sources, every builder's formulas, thresholds and rule texts, `check.py`, theme coupling, bugs | ~1,190 lines |
| [render.md](render.md) | The map engine: boot, static cache and z-steps, LOD, sprites, camera, terrain/water/city/banner art, icons, lens colouring, snapshots, palette, theme coupling | ~1,000 lines |
| [ui.md](ui.md) | Everything around the map: the extension API, top bar and yield reports, lenses UI, panels, search, City View, the 9 advisors and the Explorer, map layers, Almanac, share, help, the trailer maker | ~1,210 lines |
| [rea-evidence/](rea-evidence/) | REA output: the static module graph (`module-graph.json`) and screenshots of the live site | |
| [../DATA_CONTRACTS.md](../DATA_CONTRACTS.md) | Upstream's own contract for every `web/data/*.json` file and the browser extension API (copied verbatim, to be revised for India) | 834 lines |

## How this was established

1. **Source.** The live site links its own source: `https://karpathy.ai/usaciv/usaciv-source.zip` (MIT, 189 files).
   All **92/92 deployed files** (`web/` minus `dev/`) are **byte-identical** to the zip's copies, so the source is
   the deployed app, not an older snapshot.
2. **REA** ([morluto/rea](https://github.com/morluto/rea), `rea-agents` 6.10.1, run with Node 24):
   - `analyze-javascript-application` on `web/` gave 98 files, 80 parsed JS modules, 0 parse failures and
     247,947 AST nodes. The graph has 477 nodes and 1,157 edges (696 imports). The network endpoints it found:
     `${base}${name}.json` (the only data fetch, `app.loadData`), `../data/${n}.json` (the dev gallery),
     `trailer.mp4`/`trailer_audio.wav` (the trailer maker's receiver), and `localStorage`
     get/set. No other network calls, no analytics, no backend.
   - `capture-web-screenshot` over CDP against the live site (`rea-evidence/live-home.png`).
3. **Reading.** Three deep reads, one per layer (pipeline, renderer, UI), each with file:line references, were
   spot-checked against the code. The Python was not executed here: it came from a downloaded archive. The live
   site is the same bytes, so runtime behaviour was observed there instead.

## The architecture in one picture

```
 public downloads (no API keys)        pipeline/ (Python, standard library only)              web/ (static, no build)
 ────────────────────────────          ───────────────────────────────────────────           ────────────────────────
 Census, BEA, BLS, EIA, NOAA,   fetch   sources/<id>.py ──process──► data/interim/<id>.json
 USGS, NPS, FAA, FEMA, DoD … ────────►  (cached, sha256 manifest)          │
                                                                          ▼
                                        build/<name>.py  (REQUIRES/PRODUCES DAG, staleness)
                                        world → cities → states → counties → lenses →
                                        resources → districts → citizens → wonders → military
                                        → infrastructure → trade → disasters → catalog
                                                                          │
                                                                          ▼
                                        check.py (PASS/NOTE/WARN/FAIL)   web/data/*.json ──fetch──► main.js
                                                                                                    │
                                        Canvas 2D: cached static map (z-steps 10..90 + extension layers)
                                        + per-frame overlays/banners; ext/ = City View, Advisors, Layers
```

- **One grid.** Pointy-top hexes, radius 25 km, odd-r offset (`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`, kept
  identical down to tie-rounding). They sit on a spherical Albers equal-area projection in km. The US grid is
  117 × 90 = 10,530 cells, 4,807 of them US land.
- **7 samples per hex** (centre + 6 points at 60 % toward the corners) decide land/water/owner state, the hex's
  county, and the population weights that spread every county statistic onto hexes.
- **Null is never zero.** Missing data stays `null` end to end, and suppressed figures are flagged as lower bounds
  (`≥`).
- **Rules are data.** Every selection (districts, wonders, forts, trade routes, resources) publishes its rule text
  inside the JSON, and the UI quotes it. `sources.json` is generated from the download manifests, so the Almanac's
  bibliography (URL, sha256, bytes, date) is always accurate.
- **The browser is a data-driven shell.** Yields, lens groups and formats, the district catalog, badges, citizen
  categories and Almanac tables all come from JSON. The core app exposes a small extension API
  (`registerStaticLayer`, `registerOverlay`, `registerMode`, `ui.dock`, `addMapToggle`, `loadData`,
  `setHighlight`). City View, Advisors and the map layers are extensions on top of it.
- **Rendering.** One offscreen cache covers the view plus 160 px per side and is keyed on lens, band, toggles,
  DPR, size, selection and layer signatures, not on camera position. Pans are a blit. Zoom re-renders when it
  settles. LOD tiers by hex radius in px: far < 10, mid < 22, near < 44, close ≥ 44. All art is procedural and
  deterministic (`hash01(cell, salt)`, mulberry32). Nothing animates continuously.

## The game metaphor (what the numbers *are*)

| Civ concept | usaciv data | Rule |
|---|---|---|
| Food / Production / Science / Culture | ACS C24030 workers by industry, counted where they live | agriculture / manufacturing+construction+mining / professional+information / arts |
| Gold | BEA CAGDP2 GDP | suppressed county values recovered through the industry identity tree |
| Cities | 524 CBSAs (metro + micro) | banner at the principal city; footprint = hexes with ≥ 4/7 samples in member counties |
| Districts | BLS QCEW location quotients over 10 NAICS bundles | LQ ≥ 1.25 and ≥ 1,000 jobs or ≥ 1 %; or a speciality LQ ≥ 3; ≤ 5 per city, ranked by jobs above the national norm |
| City-type badge | the strongest district's nickname ("Tech city", "Motor city", …) | an extreme district (LQ ≥ 6, ≥ 3 %) wins; "College town" from IPEDS |
| Citizens | ACS occupation, age, commute, education, nativity | 20/10/10 figures by largest-remainder rounding; specialists at ≥ 1.5× / ≤ 0.67× national |
| Resources | EIA plants, coal, shale plays; MSHA mines | per-type thresholds; one icon per cell at low zoom |
| Wonders | NPS parks by visits, R1 universities by R&D, landmarks | 15 + 5 + 20 + 12 (curated) |
| Trade routes | FAF5 inter-state freight flows | top 40 by value, anchors ≥ 250 km apart, drawn along roads |
| Lenses (19) | ACS 5-yr, NLCD, Religion Census, CDC PLACES, FEMA | county values spread to hexes by sample weight; domain = 2nd–98th percentile |

## What a re-theme must change (summary; details in each spec's "theme coupling" section)

- **Reusable as-is.** The fetch/cache/manifest plumbing, source and builder discovery, the check framework, hex
  maths, the 7-sample world builder algorithms, label placement, the whole renderer (cache, LOD, sprites, water,
  forests, hills, generic mountains, the city grid painter, banners, icons engine), the extension API, lens UI,
  Explorer, City View layout and the advisor core.
- **Re-parameterise.** Projection parameters (now shipped in world.json), extent, hex radius, snow and relief
  thresholds, city-size classes, number/currency formatting, and the region-keyed art (Colorado Plateau mesas,
  Great Basin, centre pivots, township grid, Appalachian ridge trend).
- **Rewrite.**
  - Every `sources/*.py`, because they are US publishers.
  - The admin hierarchy: FIPS → state/district codes, CBSA → cities.
  - The yields' industry map (ACS/BEA codes).
  - The districts catalog (NAICS).
  - Military, trade and disaster sources.
  - US-specific art: Capitol complex, church steeples, cul-de-sacs, US armed-service forts, Interstates.
  - Every user-facing US string.

Known upstream quirks worth not copying: `core/` edits don't mark builders stale; `nearest_land` starts at cell 0
for off-grid points; EIA drops plants under 50 MW before per-hex clustering; two constants are both named
`SELECT_ANIM_MS`; `banners.js` (core) imports `ext/cityView/fmt.js` (an extension).
