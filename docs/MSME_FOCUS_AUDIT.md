# MSME focus audit (2026-11-29)

The rule: every number, lens, report, panel, advisor and map layer is an MSME measure, even where usaciv (the
upstream) had something else in that place. The map itself (relief, land cover, rivers, neighbours, state and district
lines, highways and railways) stays as the base map: it gives the tiles their look and carries no statistics. People
appear only as the denominator of "per 1,000 people" rates and the "cities of 10 lakh+ people" floor in leaderboards.

## What was removed

| Where | Item | Why it went | What replaced it |
|---|---|---|---|
| Top bar | Population (121 Cr) | not an MSME measure | **MSMEs** registered on Udyam (4.5 Cr) |
| Top bar | Literacy rate | not an MSME measure | **Women-owned** share of proprietary informal firms (27.2%) |
| Yields | Food = farm workers (Census) | farming, not enterprise | **Food = new MSMEs** registered in FY2025-26 (growth) |
| City banners | population badge, population order | not an MSME measure | **MSME count** badge, banners ordered by MSMEs |
| City banners | medallion = US job industry (ACS) | US data | medallion = the city's most over-represented **Udyam activity** |
| Lenses | Population density, Literacy, Women's literacy, Farm workers, Women's work, Forest, Farmland, Built-up | not MSME measures | see "added" |
| City / state panel | Literacy, women's literacy, women who work, Scheduled Castes and Tribes, "Where people work (2011)", GSDP | not MSME measures | Registered MSMEs, Informal enterprises, Clusters & crafts sections |
| Top-bar reports | Population report (growth), GSDP-by-industry, worker counts by industry | not MSME measures | MSMEs report (activity, size, registrations by year, Udyam Assist), artisans report |
| Map layers | Airports (OurAirports) | not an MSME measure | — |
| Map layers | Wonders: 45 UNESCO World Heritage Sites | heritage, not enterprise | **SFURTI clusters and GI products** as resources |
| Map resources | 209 power plants, wind and solar clusters (WRI) | energy, not enterprise | **512 SFURTI clusters, 239 GI products** |
| Advisors | Economy (GSDP), People (literacy, density), Energy & Resources, Land | not MSME measures | **Treasurer** (informal economy), **Workforce**, **Clusters & crafts** |
| MSME advisor | scatter coloured by literacy | not an MSME measure | **registered vs informal** scatter, coloured by formalisation |
| Explorer | population, GSDP, literacy, land, energy columns and defaults | not MSME measures | 33 MSME columns; filters by MSME count |
| City View | Population headline, Census "citizens" (workers, literacy, castes), "Workforce" (2011 job categories), power-plant "Resources", hex chips of ≈residents and land use | not MSME measures | Firms rows, Products (ODOP), MSMEs, Informal, Crafts tabs; hex chips show **MSMEs per 1,000 and makers' share** |
| City View rows | workers by category, literacy | not MSME measures | activity, hiring, formalisation, owners (women / men) |
| Almanac, share card | text about population, power plants, US fog | stale | MSME wording and credits |

## Removed from the code

- Sources: `unesco_whs`, `wri_power`, `mospi_gsdp`, `ourairports` (and their raw data are no longer used).
- Builders: `wonders.py`; airports in `infrastructure.py`; land shares, energy and GSDP in `states.py`; literacy, caste,
  farm and job fields in `economy.py`, `cities.py`, `counties.py`, `citizens.py`, `lenses.py`.
- Census 2011 now reads only six columns: population, workers and household-industry workers (all, and women).
- Web: advisor views `energy.js`, `land.js`, `people.js`; `advisors/core/lenses.js` (US population growth);
  `layers/tips.js`; `render/art/sites.js` (forts, wonders, temple and stupa motifs); ports, airports and trade routes in
  `render/art/improvements.js`; military code paths in the City View; military, wonder, power-plant and mineral icons.
- `web/dev/` (upstream's US trailer and art gallery, which only exercised the removed layers). The trailer maker came back later as `web/dev/trailer/` with an MSME-only storyboard (launch video; dev-only, not in the deploy package).
- `web/data/wonders.json`.

## What was added (more MSME)

| Addition | Source | Where it shows |
|---|---|---|
| **SFURTI clusters**: 513 traditional-industry clusters (376 functional), 2.99 lakh artisans, ₹1,336 Cr central grant; 512 matched to districts | Ministry of MSME, SFURTI dashboard | map resources, Clusters & crafts advisor, city/state panels, City View Crafts tab, Explorer |
| **GI products**: 503 registered GIs for handicraft, handloom, foodstuff and manufactured goods (agricultural and natural GIs left out, logo registrations folded in); 239 placed in districts by their names, 264 at state level | GI Registry (IP India), registered GIs as on 31 Oct 2026 | map resources, Clusters & crafts advisor, city/state panels |
| **New MSMEs** per 1,000 (FY2025-26) and **momentum** (FY26 ÷ FY23) | Udyam (Lok Sabha USQ 2479 annexure) | Food yield, lens, panels, City View, Explorer |
| **Small & medium share** of registrations | Udyam | lens, MSME advisor, Explorer |
| **Udyam Assist** informal micro enterprises (live total) | MSME Dashboard | MSMEs report, state panel, MSME advisor |
| **Informal firms per 1,000**, **workers per firm**, **GVA per firm**, **wage per hired worker**, **hiring share**, **formalisation** (registered share) | NSO ASUSE 2025 district estimates | lenses, Treasurer and Workforce advisors, panels, City View, Explorer |
| **Women among household artisans** | Census 2011 | Workforce advisor, artisans report |

Lenses now: MSME density, New MSMEs, Momentum, Makers, Traders, Small & medium (registered MSMEs); Informal firms,
Productivity, Wages, Employers, Formalised, Women at work, Women-owned (informal enterprises); Artisans (crafts).

## Kept on purpose (base map, no statistics)

- Relief (ETOPO), land-cover tile colours (MODIS), rivers and lakes, neighbouring countries under fog (Natural Earth).
- Highways and railways (Natural Earth) as texture; each has a switch in the Map menu.
- GeoNames towns, used to name and place district cities.
- Census 2011 population, used only as the per-1,000 denominator (and the 10 lakh+ floor for city leaderboards).

## Manufacturing depth (added later the same day)

*What a district makes* comes from the live Udyam register (data.gov.in, MSME-only): city specialisations, badges,
the leading-industry lens, the Makers lens and the Manufacturing advisor all use it. Census 2011 table B-18 (all
manufacturing workers, MSMEs and large factories alike) remains only as a labelled 2011 comparison in panels, the
City View and the advisor (and as a fallback for a city with no makers on the register).
See [MANUFACTURING_DEPTH.md](MANUFACTURING_DEPTH.md).

## Not done (candidates for later)

- MSME Samadhaan (delayed payments) and MUDRA / PMEGP credit: their public pages load figures by script, with no table
  to read; they need an API or a published annexure.
- MSE-CDP clusters (Cluster Development Programme): a second cluster scheme, from the MSME dashboard.
- 264 GI products are named after a whole state or a community and stay at state level; a hand-made place list would
  put more of them on the map.
