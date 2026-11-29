# msme-india-map: plan

India drawn as a 4X strategy map through its micro, small and medium enterprises. It is a fork of
[usaciv](https://karpathy.ai/usaciv/) (MIT): the engine is reused and every source and rule is re-done for India.
How usaciv works is documented in [reverse-engineering/](reverse-engineering/README.md). Every Indian source
considered, with probe results, is in [INDIA_SOURCES.md](INDIA_SOURCES.md).

> **2026-11-29: MSME only.** Everything on screen is now an MSME measure; the plan items below that were not
> (Food = farm workers, GSDP, power plants, land-cover lenses, literacy and caste shares, wonders, airports and ports,
> NFHS-5 and religion lenses, the People, Energy and Land advisors) are superseded and were removed. What changed,
> and why, is in [MSME_FOCUS_AUDIT.md](MSME_FOCUS_AUDIT.md).

## Ground rules carried over from usaciv

- Python standard library only. One exception, stated in the source's `SourceInfo`: PDF tables are read with
  poppler's `pdftotext -layout`, called as a subprocess. Its text output is cached next to the PDF. The PDF's
  sha256 stays in the manifest, so provenance still holds.
- No API keys. Every number traces to a public file, and that file is listed in the Almanac with its URL and
  sha256.
- Missing data stays `null`, never `0`. Rules that select things are published as text inside the JSON.
- **Maps of India follow the official boundary** (Survey of India: all of Jammu & Kashmir and Ladakh, including the
  areas administered by Pakistan and China, and Arunachal Pradesh). Boundaries come from geoBoundaries ADM1/ADM2
  (DataMeet / LGD lineage), which follow it. Neighbours come from Natural Earth's **India point-of-view** file.
  Areas without Indian statistics are hatched and stay `null`. GADM, Natural Earth default and raw OSM boundaries
  are not used.
- No military-installation layer. Mapping defence sites is legally sensitive in India, so usaciv's Military
  advisor is dropped.
- No national emblem. The State Emblem's use is restricted by law, so the brand mark is a cog.

## Geometry

| | usaciv | msme-india-map | Why |
|---|---|---|---|
| Projection | spherical Albers 29.5/45.5, 37.5°N, 96°W | spherical Albers **12/32, 22°N, 82.5°E** | 1/6 rule over 6.5–37.5°N; IST meridian. Shipped in world.json `projection`. |
| Hex radius | 25 km (4,807 US land hexes) | **15 km** (about 5,600 Indian land hexes) | Similar art density. About 7.6 hexes per district instead of 2.7 at 25 km. |
| "States" | 48 + DC | 36 states and UTs (geoBoundaries ADM1) | |
| "Counties" | 3,109 Census counties | **735 districts** (geoBoundaries ADM2, LGD 2021) | ODbL, official outline. Newer districts (AP 2022, Rajasthan 2023 …) are mapped to their 2021 parent. |
| Second geography | – | **640 Census 2011 districts** (DataMeet, `censuscode`) | 2011 statistics are spread through their own polygons: no 2011→2021 crosswalk. |
| "Cities" | 524 CBSAs (groups of counties) | **districts, with metro merges** (Delhi NCT, Mumbai, Kolkata, Hyderabad, Bengaluru, Chennai …) | Like a CBSA, a city is a set of districts; the banner sits on the largest town (GeoNames). |

## The game metaphor, India × MSME

| Yield | usaciv | msme-india-map (MVP) | Source |
|---|---|---|---|
| 🌾 Food | agriculture workers | farm workers (cultivators + agricultural labourers) | Census 2011 PCA |
| ⚙️ Production | manufacturing + construction + mining workers | **manufacturing MSMEs** registered on Udyam, FY2021-22 to FY2025-26 | Lok Sabha USQ 2479 annexure (Ministry of MSME) |
| 💰 Gold | GDP (BEA) | **gross value added by unincorporated non-farm enterprises** (₹/yr): the informal MSME economy | NSO ASUSE 2025 district report (phase 2) |
| 🔬 Science | professional + information workers | **services MSMEs** on Udyam (IT, repair, logistics, professional …) | Udyam annexure |
| 🎭 Culture | arts workers | **household-industry workers**: artisans, weavers, potters | Census 2011 PCA |

Trading MSMEs and the micro/small/medium mix go into panels and lenses. State-level GSDP (MoSPI) is shown next to
Gold, never mixed into it.

| Civ element | msme-india-map |
|---|---|
| Districts (city specialisations) | Phase 2: ODOP product sectors (handloom, handicraft, food processing, manufacturing, agriculture, marine …), SFURTI clusters and operational SEZs, with a published rule. |
| City-type badge | Phase 2: the ODOP flagship as a nickname: "Brass city" (Moradabad), "Carpet town" (Bhadohi), "Knitwear city" (Tiruppur), "Lock city" (Aligarh) … |
| Citizens | Phase 2: ASUSE 2025 district rows: hired vs. owner/family workers, women workers, women-owned enterprises, registration; Udyam micro/small/medium mix. |
| Luxury resources | Phase 2: GI-tagged products and ODOP products. Strategic: power plants (WRI GPPD), mines. |
| Wonders | Phase 3: UNESCO World Heritage sites (45), top NIRF institutions, ASI monuments by footfall. |
| Trade routes | Phase 3, data permitting: DGCI&S inter-state e-way-bill flows (manual download), else dropped. |
| Advisors | Economy, People, Prosperity, Knowledge, Land, Energy, Commerce, Culture, Explorer, plus a new **MSME advisor**. Military is dropped. |

## Phases

**MVP (done 2026-11-28)**: all four steps below shipped. `pipeline check` gives 38 pass, 0 warn, 0 fail.
1. Sources: `india_boundaries` (geoBoundaries ADM1+ADM2, DataMeet 2011 districts), `natural_earth` (India POV
   countries, lakes, rivers), `etopo` (ETOPO 2022 via NCEI OPeNDAP), `landcover` (NASA GIBS MODIS IGBP PNG,
   decoded with zlib), `census2011` (PCA district xlsx + UA xlsx), `geonames` (IN towns and ADM2 points),
   `udyam_districts` (USQ 2479 PDF), `udyam_states` (MSME dashboard), `mospi_gsdp` (NAS API), `wri_power`.
2. Builders: `world` (15 km grid, two district geographies, IGBP → cover ids), `cities` (districts + metro merges,
   yields), `states`, `lenses` (population density, MSME density, manufacturing share, micro share, literacy,
   artisans, farm workers, land cover), `resources` (power plants), `catalog`. `check` re-pointed at India.
3. Front end: India projection art, ₹/lakh/crore formatting, branding (done). Then copy edits for India (the US
   strings listed in the specs) and the Almanac.
4. Verify in a real browser, with REA screenshots of home, a city, a lens and the Almanac.

**Phase 2: the MSME heart.** ASUSE 2025 district tables (Gold, citizens), the ODOP-based district catalog and badges,
SFURTI clusters and SEZs as improvements, GI products as luxury resources, the MSME advisor, and the Udyam
FY-series for growth.

**Phase 3: breadth.** NFHS-5 lenses (wellbeing, women's literacy, banking), religion (Census 2011), bank branches
(IFSC), WorldCover land cover, GHS-POP 2025 population, ports (MoPSW), airports (AAI + OurAirports), wonders,
disasters (IBTrACS cyclones, USGS earthquakes), roads and rail (Natural Earth), and India-specific art (Rashtrapati
Bhavan and India Gate for the capital, temple and mosque village landmarks, paddy terraces).

## Known gaps (stated in the Almanac)

- No machine-readable district employment by industry (the QCEW equivalent). Udyam by sector is the closest.
- No current official district population: Census 2011 is the latest count; GHS-POP 2025 is modelled.
- No district GDP: the informal-sector GVA (ASUSE) stands in for Gold at district level.
- Udyam counts **registrations**, not active enterprises. Registration is voluntary, so a district's count
  partly measures outreach.

## Phase 2 progress (2026-11-29)

Done:
- ODOP source (all 1,243 products parsed). City specialisations (`districts.json`): one district per ODOP sector,
  plus Udyam activity shares ≥ 1.25× India's. Badges from the flagship product: 703 of 717 cities
  ("Lock & Hardware town", "Chikankari town"). They show on banners, map plaques and the City View's Products tab.
- Enterprise figure rows (`citizens.json`): Udyam activity, informal firms owner-run or hiring, registered or not,
  and owned by women or men (ASUSE 2025), with "standout enterprises".
- ASUSE name reconstruction uses pdftotext's centring rule, leaving 2 unmatched rows of 756 (was 13).
- The city art is sized by the largest town's population (`art_population`), not the district's.
- **SFURTI clusters** (513; 512 matched to districts) and **GI products** (503 handicraft, handloom, foodstuff and
  manufactured GIs; 239 placed in districts) are the map's resources.
- **Advisors:** MSMEs (Master of Guilds), Informal economy (Treasurer), Workforce, Clusters & crafts, Explorer
  (33 MSME columns, lakh and crore input).
- Highways and railways (Natural Earth) as base-map texture.
- **Manufacturing depth:** Census 2011 B-18 (district × NIC 4-digit workers) as specialisations, badges, lenses and
  City View tables; ASUSE informal manufacturing by state (MoSPI API); MSE-CDP facility centres; ODOP → NIC; a
  Manufacturing advisor. See [MANUFACTURING_DEPTH.md](MANUFACTURING_DEPTH.md).
- City names: a town claimed by two cities stays with its namesake district (Ghaziabad vs Gautam Buddha Nagar).

## Next (MSME only)

- **Udyam unit lists by district × NIC 5-digit** (data.gov.in, needs a free API key from the user) and ASI / ASUSE
  microdata by district and size class (needs a free microdata.gov.in login).
- **Industrial parks**: the India Industrial Land Bank offers no bulk download; ask for its API, or use state
  industrial corporations' published park lists.

- **MSE-CDP clusters** (Cluster Development Programme) beside SFURTI.
- **MSME credit and payments:** MUDRA and PMEGP by state or district, MSME Samadhaan delayed-payment cases. Their
  public pages load figures by script; find an API or a published annexure.
- **More GI products on the map:** 264 GIs are named after a whole state or a community; a hand-made place list
  would place more of them.
- **ASUSE names:** 2 of 756 district rows are still unmatched (part of Shahid Bhagat Singh Nagar, and one Uttar
  Pradesh row named only "Nagar").
- **Delhi, Chandigarh and Lakshadweep** have no ASUSE district estimates: use the state rows of the ASUSE 2025
  factsheet for Delhi (the city is the whole NCT).
- **The capital's art** is upstream's US Capitol complex: draw Rashtrapati Bhavan, Kartavya Path and India Gate.
