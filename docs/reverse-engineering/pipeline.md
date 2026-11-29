# usaciv data pipeline: re-implementation spec

Scope: `pipeline/core/*`, `pipeline/sources/*`, `pipeline/build/*`, `pipeline/check.py`, `pipeline/package.py`, and `tests/` where they confirm behaviour.
All constants below are copied from the code. File references are `path:line` relative to `pipeline/` unless they say otherwise.
I took the deployed numbers (marked "deployed") from the shipped `web/data/*.json`.

Conventions that hold everywhere:
- Standard library only (`pyproject.toml`: `dependencies = []`, `requires-python >= 3.11`). There is no numpy, shapely or pyproj. Projection, point-in-polygon, xlsx parsing and KML parsing are all hand-written.
- `null` means "no data". A `0` is written only when it is a real zero. For the exceptions, see §7.
- Map space is "map km": Albers km shifted so the top-left of the map is (0, 0), with y pointing **down**.
- An interim file is `data/interim/<name>.json` = `{"name", "processed", "vintage", "data", "files"?}`. Sources write `<source_id>`. Builder-private interims start with `_` (only `_world` exists).
- Web outputs are `web/data/<name>.json`. They are written compactly with `allow_nan=False`.

---

## 1. Plumbing

### 1.1 core/paths.py
`ROOT` = repo root (`parents[2]` of the file). `DATA=ROOT/data`, `RAW=DATA/raw` (one folder per source id), `INTERIM=DATA/interim`, `WEB=ROOT/web`, `WEB_DATA=WEB/data`.

### 1.2 core/fetch.py: cached downloads with provenance
Constants: `USER_AGENT="civ-usa-visualizer/0.1 (open data pipeline)"`, `OFFLINE=False` (the CLI sets it), `RETRIES=3` (total attempts), `BACKOFF=2.0` s (the wait doubles: 2 s, then 4 s).

- **Cache layout.** A file goes to `data/raw/<source_id>/<rel_path>`. Each source folder has a `manifest.json` = `{rel_path: {"url", "sha256", "bytes", "retrieved" (UTC ISO, seconds), ...extra}}`. The manifest is written atomically with `indent=2, sort_keys=True`.
- **`download(source_id, url, rel_path, *, force=False, timeout=600, headers=None, expect_binary=False)`** (fetch.py:151):
  - If the file exists and `force` is not set, return it. Nothing is checked over the network.
  - If `OFFLINE` and the file is not cached, raise `OfflineError`.
  - Otherwise stream into `<dest>.part` in 1 MiB chunks while computing the SHA-256. On success, `os.replace` the `.part` file onto `dest` and add the manifest entry.
  - `expect_binary`: a `Content-Type` starting `text/html` raises `UnexpectedContentError`. Some publishers answer a missing file with HTTP 200 and an HTML page.
  - **Short read.** If there is no `Content-Encoding` and `Content-Length` is numeric but differs from the bytes received, raise `ConnectionError`, which is retryable.
  - **Retries** (`_retryable`, fetch.py:52): HTTP status ≥ 500, `URLError`, `TimeoutError`, `ConnectionError` and `http.client.HTTPException` are retried. A 4xx is never retried. After any failure the `.part` file is deleted. A failed re-download with `force` keeps the old cached file and its manifest entry (tested).
- **`download_prefix(source_id, url, rel_path, prefix, *, header_start="", ...)`** (fetch.py:208) is for big line-sorted files:
  - It keeps the header line plus the first contiguous block of lines starting with `prefix`, and stops reading at the first non-matching line after that block.
  - The first line must start with `header_start`, or it raises `UnexpectedContentError`.
  - A block that is never found is an error.
  - If the stream reaches EOF, the byte count must match `Content-Length`.
  - The manifest gets `"partial": "header + rows up to the end of the <prefix> block (<n> rows)"`, and its sha256 and bytes describe the saved prefix only.
  - ACS 5-year uses it with `prefix="0500000US"` and `header_start="GEO_ID|"`.
- **`url_exists(url, timeout=30)`** tries `HEAD`, then a ranged `GET` with `Range: bytes=0-0` (EIA answers 503 to HEAD). Status 200 or 206 counts as true. Under `OFFLINE` it raises `OfflineError`. Sources use it to discover the newest release year.
- **`discard(source_id, rel_path)`** deletes the cached file and removes its manifest entry.
- **Offline contract.** Under `OFFLINE` there are no discovery requests: each source uses its newest *complete* cached release. `fetch --offline` only verifies the cache and lists the sources whose files are missing. `--offline --force` exits with an error.

### 1.3 core/source.py
```
@dataclass(frozen=True) SourceInfo: id, title, publisher, homepage, license, description, used_for: list[str] = []
class Source: info; id; raw_dir = RAW/id; offline (= fetch.OFFLINE);
  download(url, rel, force, headers, expect_binary); download_prefix(url, rel, prefix, header_start, force); discard(rel)
  fetch(force=False) -> None   # abstract
  process() -> dict             # abstract; may contain "vintage" and "_files" (raw rel paths actually used)
```
`cmd_process` pops `vintage` and calls `save_interim(sid, data, vintage=...)`. `save_interim` moves `_files` into the payload's top-level `"files"` (sorted). The Almanac cites only those files.

### 1.4 core/store.py
- `atomic_write_text(path, text)` writes a sibling `.<name>.<pid>.tmp` and then calls `os.replace`. The tmp file is unlinked in `finally`.
- `save_interim(name, data, vintage)` writes the payload `{name, processed: UTC ISO, vintage, data, files?}` with compact separators.
- `load_interim_payload(name)` raises `FileNotFoundError("interim '<name>' missing – run: uv run python -m pipeline process <name>")` when the file is absent. `load_interim(name)` returns the payload's `["data"]`.
- `write_web(name, data)` calls `json.dumps(..., separators=(",",":"), allow_nan=False)` and writes to `web/data/<name>`. A NaN raises an error (tested).

### 1.5 Auto-discovery
- **Sources** (`sources/__init__.py`): `pkgutil.iter_modules` imports every module in the package. Every class that subclasses `Source`, is defined in that module and has a non-None `info` is instantiated. A duplicate id raises an error. `SOURCES` is sorted by id and `BY_ID` maps id to instance. One module can hold several sources: `acs.py` holds 2, `natural_earth.py` 2, `transport_hubs.py` 2. `_resource_util.py` has no `Source` subclass, so the registry ignores it.
- **Builders** (`build/__init__.py`): a module is a builder if it has a callable `build` **and** a `PRODUCES` attribute.
  - `REQUIRES` lists interim names (source ids, or `_x`) and/or web file names. `PRODUCES` lists `_x` and/or `x.json`. `RUN_LAST=True` is optional.
  - Ordering is a DFS topological sort over `producer[REQUIRES]`, visiting modules sorted by `(RUN_LAST, name)` and dependencies in sorted order. A cycle raises `RuntimeError`. RUN_LAST modules are moved to the end.
  - Modules without `build` (`yields.py`, `growth.py`) are helpers.
- **Checks** (`check.py:916`): every module in `pipeline/build` with a callable `check(web_dir)` is discovered, helpers included. See §5.
- **Staleness** (`__main__.py`):
  - `output_path(name)`: a name that starts with `_` or does not end in `.json` lives in `INTERIM/<name>.json`. Anything else lives in `WEB_DATA/<name>`.
  - `is_stale` is true if any output is missing or any input is missing. It is also true if `max(mtime of REQUIRES ∪ helper_files(module))` ≥ `min(mtime of outputs)`.
  - `helper_files` follows only **level-1 relative imports** (`from .x import`, `from . import x`), transitively.
  - `RUN_LAST` builders always run. `--deps` adds upstream producers transitively.

### 1.6 Builder DAG in run order
I derived this order by running `_order` over the REQUIRES/PRODUCES lists. "deps" are the builders it waits for.

| # | builder | REQUIRES | PRODUCES | deps |
|---|---|---|---|---|
| 1 | world | census_boundaries, natural_earth, etopo, nlcd | `_world`, world.json | – |
| 2 | cities | _world, census_gazetteer, acs_1yr, acs_5yr, cbsa_delineation, bea_gdp, pep_population | cities.json, nation.json | world |
| 3 | citizens | acs_1yr, cities.json | citizens.json | cities |
| 4 | counties | _world, census_gazetteer, acs_5yr, cbsa_delineation, cities.json, usrc_2020, cdc_places, fema_declarations | counties.json | cities, world |
| 5 | disasters | _world, fema_declarations, noaa_billions | disasters.json | world |
| 6 | districts | bls_qcew, ipeds, _world, cities.json, world.json | districts.json | cities, world |
| 7 | infrastructure | _world, natural_earth_roads, natural_earth, usace_ports, faa_airports, census_boundaries, cbsa_delineation, cities.json | infrastructure.json | cities, world |
| 8 | lenses | _world, census_gazetteer, acs_5yr, usrc_2020, cdc_places, fema_declarations | lenses.json | world |
| 9 | military | _world, mirta, dmdc_personnel, oldcc_spending, acs_5yr, census_boundaries, cbsa_delineation, cities.json | military.json | cities, world |
| 10 | resources | _world, eia_860m, eia_coal, msha_mines, eia_shale_plays, census_boundaries, cbsa_delineation, cities.json | resources.json | cities, world |
| 11 | states | _world, census_boundaries, acs_1yr, bea_gdp, pep_population, resources.json | states.json | resources, world |
| 12 | trade | _world, faf5, census_boundaries, cities.json, infrastructure.json | trade.json | cities, infrastructure, world |
| 13 | wonders | _world, nps_boundaries, nps_visits, ipeds, herd, nhl_landmarks, census_boundaries, cbsa_delineation, cities.json | wonders.json | cities, world |
| 14 | catalog (RUN_LAST) | – | sources.json | – |

Helpers and cross-imports:
- `yields.py` is used by cities, states and check.
- `growth.py` is used by cities and states.
- `cities.nearest_land` is used by counties and lenses.
- `disasters.county_declarations` is used by lenses and counties.
- `lenses.*` formulas are used by counties.
- `military.Locator`, `_is_num` and `_load` are used by wonders.

### 1.7 package.py
- `cmd_package` requires `web/data/cities.json`, `web/data/world.json` and `web/index.html`.
- It copies `web/` into `dist/usaciv/`, leaving out the top-level `dev/` folder.
- It zips the source items `README.md, LICENSE, pyproject.toml, uv.lock, .gitignore, docs, pipeline, tests, web` into `dist/usaciv/usaciv-source.zip`. Paths containing `__pycache__` or `.DS_Store`, and files ending `.pyc` or `.part`, are skipped.
- It then zips `dist/usaciv` into `ROOT/usaciv.zip`.
- The zips are deterministic: entries are sorted, timestamps are fixed at `ZIP_TIME=(2026,1,1,0,0,0)`, the mode is `0o644`, and the compression is DEFLATE level 9. Each zip is written to a `.zip.part` file and then replaced.

---

## 2. Geography

### 2.1 Projection (core/geo.py)
**`Albers`** (geo.py:20) is a **spherical** Albers equal-area conic with output in **km**. It uses `R_EARTH_KM = 6371.0088` (mean Earth radius) and defaults `lat1=29.5, lat2=45.5, lat0=37.5, lon0=-96.0`.
```
n    = (sin φ1 + sin φ2)/2                      = 0.6028370046
C    = cos²φ1 + 2 n sin φ1                      = 1.3512213254
ρ0   = R √(C − 2 n sin φ0) / n                  = 8303.0964 km
ρ    = R √(C − 2 n sin φ) / n ;  θ = n (λ − λ0)
x = ρ sin θ ;  y = ρ0 − ρ cos θ                 (y north-up)
inverse: dy = ρ0 − y; ρ = hypot(x, dy); θ = atan2(x, dy);
         s = (C − (ρ n / R)²)/(2n); lon = λ0 + θ/n; lat = asin(clamp(s, −1, 1))
```
**`MapProjection(min_x, max_y, margin)`** converts lon/lat to map km: `X = x − min_x + margin` and `Y = max_y − y + margin`, which flips y. Its inverse is the matching reverse. `to_dict()` returns `{min_x, max_y, margin}` and is stored in `_world.projection`.

**Fitting the map** (build/world.py:260):
- Project every vertex of every lower-48 state ring (+DC) with the raw Albers.
- `min_x = min(xs)` and `max_y = max(ys)`. `MARGIN_KM = 200.0`.
- `width = max(xs) − min(xs) + 2·200` and `height = max(ys) − min(ys) + 2·200`.
- Deployed: `width=5002.0`, `height=3301.7`.

**`AlbersEllipsoid`** (geo.py:44) is EPSG:5070 (Snyder eqs. 14-3..14-6, output in metres): GRS80 `a=6378137.0`, `1/f=298.257222101`, `lat1=29.5`, `lat2=45.5`, **`lat0=23.0`**, `lon0=-96`. It is used **only** to look up NLCD pixels: map km → `proj.inverse` → lon/lat → EPSG:5070 metres.

### 2.2 Hex grid (core/hexgrid.py)
- Pointy-top hexes in odd-r layout with `HEX_RADIUS_KM = 25.0` (world.py:19).
- `W = √3·r = 43.301 km` and `H = 1.5·r = 37.5 km`. Hex area = `1.5·√3·r² = 1623.80 km²`.
- `HexGrid.covering(width, height, r)` gives `cols = ceil(width/W) + 1` and `rows = ceil(height/H) + 1`. Deployed: **117 × 90 = 10,530 cells**.
- `cell_at` rounds with `floor(v+0.5)`, which matches JS `Math.round`. Neighbour order is E, SE, SW, W, NW, NE. These parts were already summarised and are mirrored in `web/js/hex.js`.
- Golden fixture: `tests/fixtures/hex_cases.json`, generated by `tests/make_hex_fixture.py` on a 12×9 grid with r=25. It includes the rounding-tie cases.

### 2.3 Point-in-polygon
- `ring_contains` is a standard crossing test.
- `Shape(rings)` treats a multipolygon as a "bag of rings" under the **even-odd rule across all rings**, so holes work without ring roles. Rings with fewer than 3 points are dropped. The bounding box is pre-checked.
- `ShapeIndex(shapes, cell_km=100)` buckets each shape's bbox into a square grid of `cell_km`. `locate(x, y)` returns the **first** shape index in the bucket that contains the point, or −1.
- Bucket sizes used in world.py: states 100 km, counties 60 km, foreign countries 200 km, lakes 100 km.
- KML reader: `read_kml_placemarks` uses `iterparse` on `{http://www.opengis.net/kml/2.2}Placemark`. Properties come from `SimpleData@name`. Each `<coordinates>` block becomes a ring, rounded to 5 dp.
- GeoJSON helpers (`geojson_rings`, `geojson_lines`) also round to 5 dp.

### 2.4 Cell ownership: the 7-sample pattern (world.py:313)
**Offsets** are the centre plus six points at **60% of the radius toward each corner**: angles `60k − 30°` for k = 0..5 (y down).
```
(0,0), (12.990,-7.5), (12.990,7.5), (0,15.0), (-12.990,7.5), (-12.990,-7.5), (0,-15.0)   [km]
```
**Classifying a sample point**, in this order:
1. Inside a Natural Earth 1:50m **lake** polygon → `"lake"`.
2. Inside a Census state polygon → the state index (states sorted by `name`).
3. Inside a Natural Earth foreign country → `FOREIGN (-2)`.
4. Otherwise → `"sea"`.

Variables used below: `kinds` is the 7 labels (`kinds[0]` is the centre). `land` is the non-string labels: state indexes plus FOREIGN. `m_all` is the mean of *all* ETOPO samples in the hex. `sea_share` is (samples with alt < 0) ÷ (all samples).

- **Tidal guard.** `tidal = kinds[0]=="sea" and m_all is not None and (m_all <= 0 or sea_share >= TIDAL_SEA_SHARE=0.5)`.
- **Land.** `len(land)·2 > 7` (at least 4 of 7) **and not tidal**:
  - `us` = the state labels and `n_foreign` = the FOREIGN count.
  - If `len(us) > n_foreign`, or the two are equal and the centre is not FOREIGN, the owner is `majority(us, kinds[0])`.
  - `majority` returns the most common value. On a tie it picks the centre if the centre is among the tied values, else the first seen.
  - Otherwise the owner is FOREIGN. In both cases `water = LAND`.
- **Water.** Otherwise, with `wet` = the string labels:
  - `LAKE` if `"lake" in wet and (m_all > 0 or majority(wet, centre-if-wet-else-"lake") == "lake")`.
  - Else `OCEAN`, and the owner is `WATER (-1)`.
- **Sliver fix** (world.py:357), done in one pass after classification:
  - Applies to every hex with `water == OCEAN` (COAST does not exist yet), `m_all > 0` and `sea_share < 0.5`.
  - It must have **at least 4 LAND neighbours**, or neighbours that include both FOREIGN and some US state.
  - It becomes LAND with owner `Counter(land neighbour owners).most_common(1)`. The winner can be FOREIGN. Ties go to the first counted, in neighbour order E, SE, SW, W, NW, NE.
  - All changes are applied after the scan.

Codes: `owner` is a state index ≥ 0, −1 water or −2 foreign. `water` is `LAND 0, OCEAN 1, COAST 2, LAKE 3` (see §2.6 for COAST).

### 2.5 Counties per cell (world.py:374)
- For every US cell (`owner ≥ 0`), `county_samples[i]` = the county index (counties sorted by GEOID) at each of the 7 offsets, or −1. Non-US cells get `[]`.
- **Borrowing.** If all 7 samples are −1, sample[0] becomes the most common valid county among the samples of same-owner neighbours.
- **The hex's county** is chosen from `valid` = the samples ≥ 0 and `same` = the valid samples whose county `state_fips` equals the owner state's FIPS. `pool = same or valid`. `county[i] = smp[0] if smp[0] in pool else Counter(pool).most_common(1)`. Otherwise it is −1.
- `county_samples` keep every point, so lenses area-weight across state lines.

### 2.6 Elevation and relief (world.py:283, 406)
- ETOPO1 samples (§3 `etopo`, about 9 km apart, roughly 20 per hex) are binned by `grid.cell_at(proj(lon, lat))`.
- There are two accumulators per hex: **all** samples, and **land** samples (`alt ≥ LAND_MIN_ALT_M = -100`). The code also tracks `below_sea` (count and sum of samples with alt < 0) and keeps the land samples themselves.
- `mean_std` uses the population SD `√max(0, Σx²/n − m²)`.

**LAND hexes:**
- `m, sd` come from the land stats. If there are none, use the all-sample stats with `m = max(m, 0)`. If there are no samples at all: `elev 0`, `FLAT`.
- `elev = round(m)`. This uses Python's banker's rounding, and the value can be negative down to −100.
- `relief = classify_relief(max(m,0), sd)`:
  - `PEAKS(3)` if mean ≥ 2700.
  - `MOUNTAINS(2)` if sd ≥ 260 or mean ≥ 2300.
  - `HILLS(1)` if sd ≥ 85.
  - else `FLAT(0)`.
- **Valley floor** (`is_valley_floor`):
  - Needs at least 6 land samples. Sort them and take `lo = the first max(3, int(0.6·n))`.
  - It is a valley floor if `lo[-1] < 400` **and** `lo[-1] − lo[0] < 60`.
  - If HILLS or MOUNTAINS, relief drops by 1.
- `elev_max = max(0, round(max(land samples)))`. It is used for snow on high ranges.

**Water hexes:**
- With no samples, `elev = -4000`.
- Else, if not LAKE and `below_sea > 0`: `elev = round(Σ below-sea alt ÷ count)`, the mean depth.
- Else `elev = min(round(m_all), 0)`.
- Then an `OCEAN` hex becomes **`COAST`** if any neighbour is LAND or `elev > COAST_DEPTH_M = -200`.
- Water relief is always FLAT, and check.py FAILs otherwise.

Published rule strings (`tables.water` / `tables.relief`, world.py:31-58):
- Land: "At least 4 of the hex's 7 sample points (centre + 6) fall on Census state or Natural Earth country outlines, unless the centre is sea and the ETOPO1 mean is at or below sea level, or at least half its ETOPO1 samples are (tidal bays such as the Chesapeake stay water)."
- Ocean `#1b4266`: "Sea deeper than 200 m and not next to land."
- Coast `#2d6d97`: "Sea next to a land hex, or shallower than 200 m (ETOPO1 mean)."
- Lake `#3a80b0`: "Water hex (most of its 7 sample points off land) with Natural Earth 1:50m lake points that outnumber sea points, or above sea level."
- Relief: Flat "Elevation standard deviation inside the hex under 85 m."; Hills "≥ 85 m"; Mountains "≥ 260 m, or mean elevation ≥ 2,300 m"; Peaks "Mean elevation ≥ 2,700 m (alpine)".
- `notes.water`, `notes.relief` and `notes.cover` hold longer prose (WATER_NOTE, RELIEF_NOTE and COVER_NOTE, world.py:38, 55, 75).

### 2.7 Land cover: NLCD → cover id (world.py:442)
**Sampling:**
- A square lattice with `NLCD_STEP_KM = 2.0` inside the hex: points `((ix+0.5)·2, (iy+0.5)·2)` for ix, iy in −13..13, kept if `|x| ≤ √3/2·r` and `|y| ≤ r − |x|/√3`. That gives **408 points per hex**.
- Only US cells (`owner ≥ 0`) are sampled.
- Pixel lookup: `ex, ey = AlbersEllipsoid(proj.inverse(cx+ox, cy+oy))`, then `col = round((ex−x0)/dx)` and `row = round((ey−y0)/dy)`. Here x0 and y0 are pixel **centres** and `dy` is negative.

**Counting:**
- `land` = points whose code is not 0 (no-data) or 11 (open water).
- `pct[k][i] = round(100·Σcounts(codes)/land)` for the PCT groups: `forest (41,42,43)`, `crop (82)`, `pasture (81)`, `grass (71,21)`, `shrub (52)`, `wetland (90,95)`, `developed (22,23,24)`.
- Cells with no land points keep `pct = 0` and `cover = 0`.

**`dominant_cover(counts, land)`:**
1. If `land == 0`, return 0.
2. If `round(100·(n22+n23+n24)/land) ≥ URBAN_MIN_PCT = 30`, return **9 (urban)**. The rounding is the same as `pct.developed`.
3. Otherwise pick the group with the strictly largest count, in dict order. Ties go to the earlier group: `forest(41,42,43)`, `scrub(52)`, `grassland(71,21)`, `pasture(81)`, `cropland(82)`, `wetland(90,95)`, `barren(31)`, `ice(12)`. Developed land (22–24) below the threshold is in no group.
4. If no group has any count, return 0.
5. Forest becomes `{41:1, 42:2, 43:3}[argmax(n41,n42,n43)]`. Ties go to 41 first, because of `max` over `(41,42,43)`.

| id | key | name | colour | NLCD | rule (published) |
|---|---|---|---|---|---|
| 0 | none | None | – | – | Water, foreign land, or no NLCD land pixels. |
| 1 | forest_deciduous | Deciduous forest | #4f7a35 | [41] | Forest (41+42+43) is the largest group and deciduous (41) the largest forest type. |
| 2 | forest_evergreen | Conifer forest | #2f5a3a | [42] | Forest is the largest group and evergreen (42) the largest forest type. |
| 3 | forest_mixed | Mixed forest | #43703f | [43] | Forest is the largest group and mixed (43) the largest forest type. |
| 4 | scrub | Scrub & desert | #c9b07a | [52] | Shrub/scrub (52) is the largest group: deserts, chaparral, sagebrush. |
| 5 | grassland | Grassland | #a9b35a | [71, 21] | Grassland/herbaceous (71) plus developed open space (21: lawns, parks) is the largest group. |
| 6 | pasture | Pasture | #8fb04e | [81] | Pasture/hay (81) is the largest group. |
| 7 | cropland | Cropland | #c2b84e | [82] | Cultivated crops (82) is the largest group. |
| 8 | wetland | Wetland | #4f8a6e | [90, 95] | Woody (90) plus emergent herbaceous (95) wetlands is the largest group. |
| 9 | urban | Urban | #8a8378 | [22, 23, 24] | Developed low/medium/high intensity (22+23+24) is ≥ 30% of the hex's land, whatever else is there. |
| 10 | barren | Barren | #bfae95 | [31] | Barren land (31: rock, sand, playa) is the largest group. |
| 11 | ice | Ice & snow | #e8eef2 | [12] | Perennial ice/snow (12) is the largest group. |

Deployed cover counts: 0:5723, 4:1205, 7:923, 2:736, 1:697, 5:649, 8:230, 6:164, 3:112, 9:83, 10:8.

### 2.8 Rivers (world.py:471)
- Natural Earth 1:50m `rivers_lake_centerlines` with `rank (=scalerank) ≤ 8`, each line projected to map km.
- Features whose `featurecla` starts with `"Lake Centerline"` are clipped to the map rectangle (Liang–Barsky) and then split into **land runs**. A run is densified every 2 km and keeps the points whose cell has `water == LAND`.
- Other features are only clipped to the rectangle.
- Pieces are grouped by `(name, rank)` and joined with `join_lines`: greedy, end-to-end within 0.5 km, reversing pieces as needed.
- A piece shorter than 1 km in total is dropped.
- `simplify(pts, 4.0)` keeps the first and last points, plus each point ≥ 4 km from the last kept point.
- Output `{name, rank, pts:[x0,y0,x1,y1,...]}` with coordinates rounded to 0.1. Deployed: 60 rivers.

### 2.9 world.json and _world
- `world.json` (`version: 2`): `grid {radius, cols, rows}`, `width`, `height` (1 dp), `margin`, `owner`, `county`, `elev`, `elev_max`, `water`, `relief`, `cover`, `pct{7 keys}`, `tables{water, relief, cover, notes}`, `states [{fips, abbr, name}]`, `counties [{geoid, name}]`, `rivers`.
- `_world` holds `grid`, `projection {min_x, max_y, margin}`, `owner`, `county`, `county_samples`, `states` (FIPS list in index order), `counties` (GEOID list), `water`, `cover`, `pct`.
- Deployed: 49 states (48 + DC), 3,109 counties, 4,807 US land cells, 2,133 foreign, 3,590 water. Water codes: 0:6940, 1:2572, 2:826, 3:192. Relief: 0:7974, 1:1621, 2:881, 3:54.

### 2.10 State label anchor (states.py:32 `label_anchor`)
Input: the grid, `owner`, the state index `s` and the state name. If the state has no cells it returns `None`. This happens for DC.

1. **Depth.** Multi-source BFS from the border cells. A border cell has fewer than 6 grid neighbours or any neighbour not owned by `s`. Distances are hex steps inside the state.
2. **Centroid** `(mx, my)` of the hex centres. **Principal axis** `θ = ½·atan2(2·Sxy, Sxx − Syy)`. Candidate angles are `[0]`, plus `[θ]` if `1° ≤ |θ| ≤ 45°`.
3. `step = r/4 = 6.25 km`. `reach(x, y, u)` walks t = 0, step, 2·step, ... and tests the point at `t+step`. At the first point outside the state (cell −1 or owner ≠ s) it returns `t + step/2`.
4. `fit(c, t)` for the hex centre c at angle t, with `u = (cos t, sin t)` and perpendicular `(−uy, ux)`:
   - `across = 2·min(reach(perp), reach(−perp))` and `h = 0.8·across`.
   - Repeat 3 times: `along = min over o in offsets of 2·min(reach(p+o·perp, u), reach(p+o·perp, −u))`, then `h = min(h, 0.9·along / (0.6·max(len(name), 4)))`, then `offsets = [0, h/2, −h/2]`. The first pass uses offsets `[0]`.
5. **Candidates** are cells with `dist ≥ max(dist) − 1`.
   - For each angle: `size = fit / (1.25 if tilted else 1)` and `score = (round(size), −hypot(centre − centroid))`.
   - The highest score wins. On a tie, the first in cell-index order wins, with angle 0 before θ.
   - A tilted label therefore needs to be 25% bigger to win. The returned size is the un-penalised `fit`.
6. Output: `{x, y}` = the winning hex centre (1 dp), `angle` in degrees (1 dp, clockwise on screen), `size = clamp(fit, MIN_LABEL_KM=14, MAX_LABEL_KM=110)` (1 dp).

### 2.11 Shared "nearest land" helpers
| helper | file | rule |
|---|---|---|
| `ring_search(grid, start, max_rings)` | cities.py:80 | BFS rings; yields `(ring, cell)` |
| `nearest_land(grid, owner, cell, x, y, state, max_rings=8)` | cities.py:96 | Scans the first ring containing any US land **plus one more ring**. Scores each candidate by `(owner ≠ state, euclidean distance to the true point)` and returns the minimum, or −1. |
| `free_cell(..., taken, ..., max_rings=2)` | cities.py:113 | Nearest untaken US land cell within 2 rings, preferring `state`; None if there is none. |
| `Placer.land_cell(x, y, rings=1)` | resources.py:211 | The cell itself if it is US land. Else, ring by ring up to `rings`, the land cell nearest the point in the first ring that has land; −1 if none. |
| `military.Locator.land_cell` | military.py:188 | Same as `Placer` (`rings` default 1; installations use 2, wonders use 2). |
| `infrastructure.Locator.land_cell` | infrastructure.py:243 | Same, with `SITE_RINGS=2`. |

---

## 3. Sources (31)

Discovery probes go from the current year downwards. Under `--offline` each source uses its newest complete cached release. "Probe Y..Y−k" is the exact `range()` in the code.

| id | publisher | URL / pattern | format | extracted → interim | cleaning |
|---|---|---|---|---|---|
| **acs_1yr** (acs.py:108) | U.S. Census Bureau | `https://www2.census.gov/programs-surveys/acs/summary_file/{Y}/table-based-SF/data/1YRData/acsdt1y{Y}-{table}.dat`. Year probe `range(today, today−5)` on the first table. | Pipe-delimited `.dat`, latin-1 | Tables `b01003, c24030, b19025, b19013, b25064, b25077, b23025, c24010, b01001, b01002, c08301, c15003, b05002`. Geos with GEO_ID prefix `0100000US`, `0400000US` go to `geos[GEO_ID]`. Prefixes `310M600US`/`310M700US` go to `cbsa[GEO_ID[-5:]]`. | Header columns containing `_E` are renamed with `_E`→`_`, so `B01003_E001` becomes `B01003_001`. Values are floats. Unparsable values and the `MISSING` sentinels `{-666666666, -999999999, -888888888, -222222222, -333333333, -555555555}` become **None**. Output: `{vintage:"ACS {Y} 1-year", year, geos, cbsa}`. |
| **acs_5yr** (acs.py:137) | U.S. Census Bureau | Same, with `5YRData/acsdt5y{Y}-{table}.dat` and `download_prefix("0500000US", header_start="GEO_ID\|")`. | same | `b01003, b19013, b25077, b15003, b01002, b17001, b28002, b08013, b08303, b05012, b25003, b27010, b21001, b23025`. County rows only, in `geos["0500000US"+5-digit]` (Puerto Rico included). | Same. Deployed year 2024 while acs_1yr is 2025: the years are discovered independently. |
| **bea_gdp** (bea_gdp.py) | U.S. Bureau of Economic Analysis | `https://apps.bea.gov/regional/zip/CAGDP2.zip` (`expect_binary`, then `is_zipfile`) | Zip containing CSV `CAGDP2__ALL_AREAS_\d{4}_\d{4}.csv`, latin-1, `skipinitialspace` | **Last** year column. Col0 GeoFIPS, col1 GeoName, col4 LineCode, col6 Description, col7 Unit (must be `"Thousands of dollars"`, else raise). Value ×1000 → USD. FIPS `00000` → `nation`; `xx000` (< 90000) → `states[xx]`; other < 90000 → `counties` plus `county_names`. `lines[code]` = description stripped of trailing digits and `/ `. | `(D) (NA) (NM) (L) (X) (S)` or blank → **None**. Raises if the nation has no line 1. |
| **bls_qcew** (bls_qcew.py) | BLS | `https://data.bls.gov/cew/data/api/{Y}/a/industry/{code}.csv` for 39 codes (list in §4.6). Year probe `range(this, this−4)` on code `10`. | CSV, utf-8 | Rows with `qtr=="A"`. Fields `area_fips, own_code, disclosure_code, annual_avg_emplvl, total_annual_wages, oty_annual_avg_emplvl_chg`. Code 10, own 0: `US000` → `us_total`, counties → `totals[fips]`. Other codes, owns `[1,2,3,5]` (fed, state, local, private): `us[code][k]` and `counties[code][fips][k]`. | `disclosure_code == "N"` → entry **None** (suppressed). An ownership with no row → `0`. A county is 5 digits and does not end `000` or `999`. Unparsable numbers → 0 (`_num`). Raises if `us_total` is missing. |
| **cbsa_delineation** | Census / OMB Bulletin 23-01 | `https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2023/delineation-files/list1_2023.xlsx`, `list2_2023.xlsx` | xlsx (own reader) | The header row is the first row whose A cell is `"CBSA Code"`. Data rows have a 5-digit col A. list1: `counties[CBSA Code] += FIPS State Code(2)+FIPS County Code(3)` (sorted), `titles`. list2: `principal_cities[code] = [{name: Principal City Name, place_geoid: state(2)+FIPS Place Code(5)}]` in file order, the first being the main one. | |
| **cdc_places** | CDC | `https://data.cdc.gov/resource/i46a-9kgh.csv?$limit=5000` plus metadata `https://data.cdc.gov/api/views/i46a-9kgh.json` | CSV (Socrata) | `counties[countyfips] = {state: stateabbr, <m>: float(<m>_adjprev)}` for `mhlth, depression, ghlth, lpa, phlth, loneliness, emotionspt, sleep, binge`. `release` = the first 4-digit word in the metadata `name`. | Blank → None. Requires ≥ 3000 counties. The header must contain `countyfips`, else discard. |
| **census_boundaries** | Census | `https://www2.census.gov/geo/tiger/GENZ2023/kml/cb_2023_us_state_20m.zip`, `.../cb_2023_us_county_20m.zip` | Zip containing KML | states `{fips: STATEFP, abbr: STUSPS, name: NAME, rings}`; counties `{geoid: GEOID, name: NAMELSAD or NAME, state_fips: STATEFP, rings}` | Coordinates rounded to 5 dp. |
| **census_gazetteer** | Census | `https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_{cbsa_national,counties_national,place_national}.zip` | Zip containing tab-separated txt (utf-8-sig, else latin-1) | cbsa `{GEOID: name, metro (CBSA_TYPE=="1"), lat, lon (INTPTLAT/INTPTLONG)}`; counties `{GEOID: name, usps, lat, lon, aland_km2 = ALAND/1e6 (2 dp)}`; places `[{geoid, usps, name, lat, lon, aland_km2}]` | Values stripped. |
| **dmdc_personnel** | DoD DMDC | `https://dwp.dmdc.osd.mil/dwp/api/download?fileName=DMDC_Website_Location_Report_{yymm}.xlsx&groupName=milRegionCountry`, trying the quarter ends 12/9/6/3 strictly before today, newest 8 | xlsx (column letters) | `active {army C, navy D, marines E, air_force F, space_force G, coast_guard H, total I}`, `guard_reserve {army_guard J, army_reserve K, navy_reserve L, marine_reserve M, air_guard N, air_force_reserve O, coast_guard_reserve P, total Q}`, `civilian {army R, navy S, marines T, air_force U, defense_wide V, total W}`, `total X`. Rows under the region (col A) `UNITED STATES` → `states[NAME upper]`; `UNITED STATES TOTAL` → `us_total`. | The header row (C=ARMY …) is checked against `HEADER`. `as_of` = regex `As of (\w+ \d+, \d{4})`. Requires ≥ 50 states. Magic `PK`. |
| **eia_860m** | EIA | Landing page `https://www.eia.gov/electricity/data/eia860m/` scraped for `(archive/)?xls/<month>_generator<yyyy>.xlsx`, plus guesses `xls/{month}_generator{y}.xlsx` for the last 12 months. Each is tried at `BASE+rel`, then `BASE+"archive/"+rel`. | xlsx, sheet `Operating`, header row containing `Plant ID` | Per generator: Plant ID, Plant Name, Plant State, County, Latitude, Longitude, Nameplate Capacity (MW), Net Summer Capacity (MW) (falls back to nameplate), Status (`[1:3]` of "(OP) Operating"), Energy Source Code, Prime Mover Code, Entity Name, Operating Year. Aggregated to plants: `{id, name, state, county, lat, lon, operator (entity with most MW), mw, nameplate_mw, idle_mw, fuels{cat: {mw, generators, years[min,max]}}` (fuels sorted by MW desc), `offshore` if prime mover `WS`}`. | In service = `{OP, SB}`. `OA` MW is kept per plant as `idle_mw`. Fuel map: nuclear `NUC`; coal `ANT BIT LIG SUB SGC WC RC`; gas `NG BFG OG PG SG SGP`; oil `DFO RFO JF KER PC WO`; hydro `WAT` (with prime mover `PS` → `pumped_storage`); wind `WND`; solar `SUN`; battery `MWH`; geothermal `GEO`; bio `WDS WDL BLQ AB MSW OBS OBL OBG LFG`; else `other`. **Plants under `KEEP_MW=50` total are dropped unless they have geothermal.** |
| **eia_coal** | EIA / MSHA | `https://www.eia.gov/coal/data/public/xls/coalpublic{Y}.xlsx`, Y probe `range(today, today−4)` | xlsx, header row containing `MSHA ID` | `{msha_id: MSHA ID minus ".0", zfill 7; name; state; county; type; operator: Operating Company; region: Coal Supply Region; tons: int(Production (short tons)); employees: Average Employees}`, sorted by tons desc | Tons must be > 0. |
| **eia_shale_plays** | EIA (U.S. Energy Atlas) | `https://services7.arcgis.com/FGr1D95XCGALKXqM/arcgis/rest/services/TightOil_ShaleGas_Plays_Lower48_EIA/FeatureServer/0/query?where=1%3D1&outFields=*&outSR=4326&maxAllowableOffset=0.02&f=geojson` | GeoJSON (magic `{`) | `{name: Shale_play, basin: Basin, lithology: Lithology, age: Age_shale, area_km2: Area_sq_km, rings}` | Features without rings are dropped. |
| **etopo** | NOAA NCEI via ERDDAP | `https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv?altitude%5B(22):5:(56)%5D%5B(-131):5:(-60)%5D`, i.e. lat 22–56, lon −131 to −60, stride 5 (1 arc-minute × 5 ≈ 9 km) | CSV with 2 header rows | Parallel arrays `lat` and `lon` (4 dp) and `alt` (int m) | `NaN` rows dropped. |
| **faa_airports** (transport_hubs.py:103) | FAA + BTS NTAD | `https://www.faa.gov/airports/planning_capacity/passenger_allcargo_stats/passenger` scraped for `arp-cy(\d{4})-commercial-service-enplanements\.xlsx` and `arp-cy(\d{4})-all-cargo-airports\.xlsx` (else name guesses for years today−1..−3). Coordinates: `https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/NTAD_Aviation_Facilities/FeatureServer/0/query` with `where=FAR_139_TYPE_CODE <> ''`, plus a second query `ARPT_ID IN (...)` for ids still missing. | xlsx (header row containing `Locid`) + GeoJSON | Per Locid with a numeric Rank: `value` = column `CY {yy} Enplanements` or `{y} Landed Weight (lbs.)`, plus the previous year; ST, Airport Name, City, `S/L` or `Svc Lvl`, Hub. Merged per id: `{id, name, city, state, level, hub (only L/M/S/N), enplanements, enplanements_prev, enplanements_rank, cargo_lbs, cargo_lbs_prev, cargo_rank, lat, lon}` | Header newlines are replaced by spaces. |
| **faf5** | FHWA / BTS (ORNL) | Zip `https://faf.ornl.gov/faf5/Data/Download_Files/FAF5.7.1_2018-2024.zip`; crosswalk `https://faf.ornl.gov/faf5/data/CFS%20area%20code%20-%20FAF5%20zone%20id.xlsx`; metadata `https://faf.ornl.gov/faf5/data/FAF5_metadata.xlsx`; delineation `.../2023/delineation-files/list1_2023.xlsx` (a copy, because CSA codes are needed) | Zip with a ~700 MB CSV, streamed | Year Y = max `current_value_{Y}` in the header. Uses `dms_orig, dms_dest, dms_mode, sctg2, trade_type, current_value_Y, tons_Y, tmiles_Y`. trade_type 2 → `zone_totals[dest].import`; 3 → `[orig].export`; 1 with o==d → `within`; 1 otherwise → `out`/`in`, plus `pairs[(min,max)][mode] += [value, tons, tmiles]` and `pair_sctg += value`. Modes `{1 truck, 2 rail, 3 water, 4 air, 5 multiple, 6 pipeline, 7 other}`. The 5 top SCTG2 codes per pair. Zones `{faf (3-digit), state_fips, state (STPOSTAL), cfsma, name (CFSAREANAM minus "_x000D_" and " CFS Area…"), short (SHORTNAME), counties, delineation_title, rest_of_state}`. `commodities` = SCTG labels from the metadata sheet whose name contains "Commodity". | Member counties = CSA/CBSA members restricted to the zone's state. `CODE_PATCH {"314":"315"}`. A rest-of-state zone (`CFSMA 99999`) = the state's delineation counties minus its metro zones. The builder recomputes this from map counties. |
| **fema_declarations** (openfema.py) | FEMA | `https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries.csv?$filter=declarationDate ge '2000-01-01' and declarationType eq 'DR' and incidentType ne 'Biological'&$select=disasterNumber,state,declarationType,declarationDate,incidentType,declarationTitle,incidentBeginDate,incidentEndDate,fipsStateCode,fipsCountyCode,designatedArea&$orderby=id&$top=10000&$skip=N·10000`; CT crosswalk `https://www2.census.gov/geo/docs/reference/ct_change/ct_cou_to_cousub_crosswalk.xlsx` | CSV pages under `dr_since_2000/<YYYY-MM-DD>/page_NN.csv` + xlsx | Per disaster number: `{state, type: incidentType, title, date: declarationDate[:10], begin, end, counties: sorted set of state(2)+county(3), statewide}`. `ct_crosswalk {old CT county GEOID: [planning-region GEOIDs]}` from `STATEFP, OLD_COUNTYFP, NEW_COUNTYFP`, which must cover exactly 8 counties. | County code `000` → `statewide=True` (state only). `RENAMED {"46113":"46102", "51515":"51019"}`. The set is reused if younger than `REFRESH_DAYS=7`; older sets are discarded. A set is complete when its last page has < 10000 rows; more than 50 pages raises. Requires ≥ 1000 disasters. |
| **herd** (nsf_herd.py) | NSF NCSES | Page `https://ncses.nsf.gov/explore-data/microdata/higher-education-research-development` scraped for `higher_education_r_and_d_(\d{4}).zip`; fallback `https://ncses.nsf.gov/821/assets/0/files/higher_education_r_and_d_2025.zip`; newest 3 tried | Zip with a long-format CSV | Rows with `questionnaire_no` `01.g` (total R&D) → `rd_usd` and `01.a` → `federal_usd`, using `data` ×1000. Also `inst_name_long, inst_city, inst_state_code, ipeds_unitid, med_sch_flag=="T"`. Sorted by rd_usd desc. | The hand `CROSSWALK` (9 names → UNITID) applies when `ipeds_unitid` is blank, and sets `unitid_matched_by_hand`. |
| **ipeds** | NCES | `https://nces.ed.gov/ipeds/datacenter/data/HD{Y}.zip`, `DRVEF12{Y}.zip`, Y probe `range(today, today−5)` per stem | Zip CSV (prefers `*_rv.csv`; utf-8, else cp1252) | HD rows with `CYACTIVE=="1"`: `{name: INSTNM (whitespace collapsed), city, state: STABBR, county: COUNTYCD zfill5 (if > 0), cbsa: CBSA zfill5 (if > 0), lat: LATITUDE, lon: LONGITUD, research: CARNEGIERSCH (1 = R1), control, enrollment: UNDUP (> 0), fte: FTE12MN}` | |
| **mirta** | DoD (via Esri federal org) | Points `https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/MIRTA_Points_A_view/FeatureServer/0/query?where=1%3D1&outFields=*&outSR=4326&f=geojson`; polygons `.../MIRTA_Polygons_A_view/FeatureServer/0/query?where=1%3D1&outFields=*&geometryPrecision=4&outSR=4326&f=geojson`; plus both layers `?f=json` | GeoJSON | Fields matched case-insensitively: `siteName, featureName, siteReportingComponent` (→ component id), `siteOperationalStatus` (lower), `isJointBase=="yes"`, `stateNameCode` (upper). Points carry lon/lat (5 dp). Polygons carry `area_km2` (2 dp) and simplified rings. | Area = spherical-Albers shoelace (outer ring minus holes). Rings simplified with Douglas–Peucker at 0.004° and 4 dp; rings under 4 points dropped. Polygons without area are dropped; the rest are sorted by area desc. Component map: `usa→army, usn→navy, usaf→air_force, usmc→marines, usar→army_reserve, usnr→navy_reserve, afr→air_force_reserve, usmcr→marine_reserve, armynationalguard→army_guard, airnationalguard→air_guard`, else `other`. |
| **msha_mines** | MSHA | `https://arlweb.msha.gov/OpenGovernmentData/DataSets/Mines.zip` | Zip containing `Mines.txt`, pipe-delimited, latin-1 | `coal {MINE_ID zfill7: [lat, lon]}` where `COAL_METAL_IND=="C"`. `metal []` where `PRIMARY_SIC` is in the commodity map and `CURRENT_MINE_STATUS` is in `{Active, Intermittent, New Mine, NonProducing}`: `{msha_id, name, commodity, sic, status, type, controller, operator, state, employees: NO_EMPLOYEES, lat, lon}` | lat or lon of 0 → skip. A **positive longitude is negated**. Commodity map: Gold Ore→gold, Silver Ore→silver, Copper Ore NEC→copper, Iron Ore→iron, Lead-Zinc Ore and Zinc→lead_zinc, Molybdenum Ore→molybdenum, Platinum Group Ore→platinum, Rare Earths Ore→rare_earths, Uranium Ore and Uranium-Vanadium Ore→uranium, Lithium Minerals→lithium. |
| **natural_earth** | Natural Earth | `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/{ne_50m_admin_0_countries, ne_50m_lakes, ne_50m_rivers_lake_centerlines}.geojson` | GeoJSON (tag-pinned) | countries `{name: ADMIN, rings}` except `ADM0_A3=="USA"`, keeping only rings that intersect BBOX; lakes `{name, rings}` if the first ring intersects; rivers per line `{name, rank: scalerank (default 10), featurecla, line}` | `BBOX=(-132, 20, -60, 56)`. "Intersects" means any vertex inside. |
| **natural_earth_roads** | Natural Earth | Same base: `ne_10m_roads`, `ne_10m_railroads` | GeoJSON | roads with `sov_a3=="USA"`, not `featurecla=="Ferry"`, not `type=="Ferry Route"`: `{level, type, name, expressway (1/0), scalerank, lines}`; rail `{scalerank, category, lines}` | Lines in BBOX, 4 dp. |
| **nhl_landmarks** (nrhp_nhl.py) | NPS (NRHP GIS) | `https://mapservices.nps.gov/arcgis/rest/services/cultural_resources/nrhp_locations/MapServer/0/query?where=Is_NHL%3D%27X%27&outFields=NRIS_Refnum,RESNAME,ResType,City,County,State,CertDate&outSR=4326&f=geojson` and `/1/query` (polygons, `maxAllowableOffset=0.0005&geometryPrecision=5`) | GeoJSON | `landmarks[NRIS_Refnum] = {ref, name, type, city, county, state (upper), designated: CertDate[:4] if digits, lon, lat, geometry}` | A point beats a polygon. A polygon's position = mean of its outer-ring vertices. |
| **nlcd** | USGS / MRLC | `https://www.mrlc.gov/geoserver/ows?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mrlc_download__NLCD_2021_Land_Cover_L48&format=text/plain&scalesize=i(2418),j(1567)&interpolation=http://www.opengis.net/def/interpolation/OGC/1/nearest-neighbor` | Text grid (≈ 2 km pixels, EPSG:5070) | Affine from `PARAMETER["elt_*"]` lines: `x0=elt_0_2, dx=elt_0_0, y0=elt_1_2, dy=elt_1_1` (negative), all pixel centres in metres. Rows follow the `Band 0` line. Each row is stored as a string of one character per class: `0 . 11 w 12 i 21 o 22 l 23 m 24 h 31 b 41 d 42 e 43 x 52 s 71 g 81 p 82 c 90 f 95 v`. | Unknown codes → `.` (no-data). Ragged rows raise. |
| **noaa_billions** (noaa_billion.py) | NOAA NCEI | `https://www.ncei.noaa.gov/access/billions/{state-cost-data.csv, state-freq-data.csv, events-US-1980-2024.csv}` | CSV with title lines above the header | `states[st].cost_usd{hazard}` = $M ×1e6; `states[st].count{hazard}` summed over years; `events [{name, type: Disaster, begin: YYYY-MM-DD, cost_usd: CPI-Adjusted Cost ×1e6, deaths}]`. Hazards: drought, flooding, freeze, severe_storm, tropical_cyclone, wildfire, winter_storm. | The freq years must be exactly 1980–2024. Requires ≥ 300 events. The `US` row is popped out of `states`. `final: True`. |
| **nps_boundaries** (nps.py) | NPS Land Resources Division | `https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/NPS_Land_Resources_Division_Boundary_and_Tract_Data_Service/FeatureServer/0/query?where=1%3D1&outFields=*&outSR=4326&f=geojson` (centroids); `/2/query?where=1%3D1&outFields=UNIT_CODE,UNIT_NAME,UNIT_TYPE,STATE,REGION&maxAllowableOffset=0.005&geometryPrecision=4&outSR=4326&f=geojson` (boundaries); `/0?f=json` (edit date) | GeoJSON | `units [{code (upper), name, park: PARKNAME, type (singularised), state, region, lon, lat, area_km2, rings}]` sorted by code | `unit_type` singularises: `National Parks→National Park`, `Parkways→Parkway`, `National Scenic Trails→National Scenic Trail`, else strips a trailing `s` unless the word ends `ss`. Rings (DP at 0.005°) are kept only if area ≥ 100 km². |
| **nps_visits** | NPS IRMA | `https://irmaservices.nps.gov/v3/rest/stats/visitation?startMonth=1&startYear={y}&endMonth=12&endYear={y}` with `Accept: application/json`; y from today−1 down to today−3 | JSON | `units[UnitCode] = {name, visits: Σ RecreationVisitors, months}`, `total`, `year` | A year is "complete" when every unit has all 12 months. An incomplete year is discarded. |
| **oldcc_spending** (oldcc.py) | DoD OLDCC | `https://oldcc.gov/defense-spending-state-fiscal-year-{fy}` scraped for `.xlsx` links containing the FY, "online" links first; fallback FY2024 `.../2025-11/oldcc_spending_by_state_fy2024_online_data_final_abridged_nov2025.xlsx`. A TLS intermediate is fetched from `https://cacerts.digicert.com/DigiCertGlobalG2TLSRSASHA2562020CA1-1.crt`. | xlsx | Sheet `15.All Stats, FY{fy}` (header `Spending in State`): `contracts, grants, civilian_pay, active_duty_pay, guard_reserve_pay, payroll (Ttl. Payroll), total, pct_gdp, per_resident, personnel`; the row starting "50 states" → `total`. Sheet `2.Contract Spending by Cnty` → `counties[State] = [{county, contracts: Spending FY{fy}}]`. Sheet `3.Top Defense Vendors` → `vendors[State]`. | Requires ≥ 50 states. |
| **pep_population** (pep.py) | Census PEP | `https://www2.census.gov/programs-surveys/popest/datasets/{decade}-{v}/metro/totals/cbsa-est{v}-alldata.csv` and `.../state/totals/NST-EST{v}-ALLDATA.csv`, v probe `range(today, today−4)` on the metro file | CSV, latin-1 | `years` (from `POPESTIMATE{y}` headers), `nation` (SUMLEV 010), `states[STATE zfill2]` (SUMLEV 040), `cbsa[CBSA] = {name, pop[], counties[STCOU]}` (LSAD ending "Statistical Area" = the area's own row; LSAD "County or equivalent" = a member) | The first line must start `CBSA,` or `SUMLEV,`. Requires ≥ 51 states and ≥ 900 CBSAs. |
| **usace_ports** (transport_hubs.py:38) | USACE WCSC via BTS NTAD | `https://services7.arcgis.com/n1YM8pTrFmm7L4hs/arcgis/rest/services/Principal_Ports/FeatureServer/0/query?where=1=1&outFields=*&outSR=4326&returnGeometry=false&returnCentroid=true&f=json` (urlencoded) + layer `?f=json` | ArcGIS JSON | `{id: PORT, name, state, type, rank: RANK, tons: TOTAL, domestic, foreign: FOREIGN_, imports, exports, lon, lat (centroid)}` | `", XX"` is stripped from PORTNAME into `state`. `"X, Port of"` becomes `"Port of X"`. TYPE coastal / great lakes / internal / inland → `coastal / great_lakes / inland`. Year = max of regex `(CY\|[Cc]alendar [Yy]ear\|year)\s*(20\d\d)` over the layer description. |
| **usrc_2020** | ASARB via ARDA (OSF) | `https://osf.io/download/5a6sk/` → `RCMSCY20.xlsx` | xlsx, header row containing `TOTADH_2020` | `counties[FIPS zfill5] = {name: COUNAM, pop: POP2020, adherents: TOTADH_2020, congregations: TOTCNG_2020, evangelical: EVANADH, black_protestant: BPRTADH, mainline: MPRTADH, catholic: CATHADH, orthodox: ORTHADH, other: OTHADH, lds: LDSADH, jewish: CJUDADH+IJUDADH+OJUDADH+RJUDADH+RFRMADH, muslim: MSLMADH, nondenominational: NONDADH}` (all `_2020`) | A blank `TOTADH` → `adherents=None` and all tradition values None. Otherwise a blank tradition cell counts as 0. Sanity check: Los Angeles 06037 adherents/pop must be in (0.3, 0.8). Requires ≥ 3000 counties. |

Shared helpers in `sources/_resource_util.py`:
- `download_checked(source, url, rel, force, magic, binary, skip_errors)` returns None on 403/404/410, on `UnexpectedContentError`, or when the body does not start with `magic` (it then discards the file). With `skip_errors` it also returns None on other network errors.
- `xlsx_rows(path, sheet)` streams `{column letter: text}` and resolves the sheet through `workbook.xml.rels`.
- `xlsx_records(path, header_cell, sheet)` uses the first row containing `header_cell` as the header.
- `num()` returns a float or None.

---

## 4. Builders

### 4.0 Helper: yields.py (the game-concept → data map)
**ACS C24030 (Sex by Industry, civilian employed 16+).** Industry lines are male-block line numbers; the female line is `line + FEMALE_OFFSET (27)`. `industries(rec)[k] = int(M + F)`, and None only if both lines are None.

| key | line M / F | label | BEA CAGDP2 line |
|---|---|---|---|
| agriculture | 4 / 31 | Agriculture, forestry, fishing & hunting | 3 |
| mining | 5 / 32 | Mining, quarrying, oil & gas | 6 |
| construction | 6 / 33 | Construction | 11 |
| manufacturing | 7 / 34 | Manufacturing | 12 |
| wholesale | 8 / 35 | Wholesale trade | 34 |
| retail | 9 / 36 | Retail trade | 35 |
| transportation | 11 / 38 | Transportation & warehousing | 36 |
| utilities | 12 / 39 | Utilities | 10 |
| information | 13 / 40 | Information | 45 |
| finance | 15 / 42 | Finance & insurance | 51 |
| real_estate | 16 / 43 | Real estate | 56 |
| professional | 18 / 45 | Professional, scientific & technical | 60 |
| management | 19 / 46 | Management of companies | 64 |
| admin | 20 / 47 | Administrative & waste services | 65 |
| education | 22 / 49 | Educational services | 69 |
| health | 23 / 50 | Health care & social assistance | 70 |
| arts | 25 / 52 | Arts, entertainment & recreation | 76 |
| accommodation | 26 / 53 | Accommodation & food services | 79 |
| other | 27 / 54 | Other services | 82 |
| public_admin | 28 / 55 | Public administration | – |
| government (GDP only) | – | "Government & government enterprises (federal, state & local, incl. public schools & hospitals)" | 83 |

**YIELDS** (exported verbatim to nation.json):

| key | icon | emoji | label | colour | unit | industries | description |
|---|---|---|---|---|---|---|---|
| food | y-food | 🌾 | Food | #7fbf3f | workers | agriculture | "Workers in agriculture, forestry, fishing & hunting, counted where they live (ACS C24030)." |
| production | y-production | ⚙️ | Production | #d9823b | workers | manufacturing, construction, mining | "Workers in manufacturing, construction and mining, counted where they live (ACS C24030)." |
| gold | y-gold | 💰 | Gold | #f2c94c | usd | [] (BEA line 1 = all-industry GDP) | "Gross domestic product per year in current dollars, counted where the work is done (BEA CAGDP2, all industries). Metro GDP is the sum of the metro's counties (OMB 2023 delineations); for Virginia's combined county + independent city areas BEA reports one figure, split here by population only where the parts fall in different metros." |
| science | y-science | 🔬 | Science | #4fa3e0 | workers | professional, information | "Workers in professional, scientific & technical services and the information sector, counted where they live (ACS C24030)." |
| culture | y-culture | 🎭 | Culture | #b07ce0 | workers | arts | "Workers in arts, entertainment & recreation, counted where they live (ACS C24030)." |

A worker yield is the sum of its industries, and **None if any of them is None**. Gold is `gdp.total`.

**`economy(rec, gdp)`** returns:
- `population=B01003_001`, `yields`, `jobs` (all 20 industries), `employed=C24030_001`.
- `median_income=B19013_001`, `median_rent=B25064_001`, `home_value=B25077_001`.
- `unemployment = round(B23025_005 / B23025_003, 4)`, if the labour force is truthy and the unemployed count is not None.
- `rent_burden = round(B25064_001·12 / B19013_001, 4)`, if both are truthy.
- `gdp`, `gdp_year`, `gdp_by_industry`, `gdp_undisclosed`, `gdp_estimated`.

**Recovering BEA-suppressed values:**
- `GDP_IDENTITIES` (parent = Σ children): `1=[2,83]`; `2=[91,92]`; `91=[87,11,12]`; `92=[10,88,36,45,50,59,68,75,82]`; `87=[3,6]`; `88=[34,35]`; `89=[36,10]`; `90=[12,45]`; `12=[13,25]`; `50=[51,56]`; `59=[60,64,65]`; `68=[69,70]`; `75=[76,79]`.
- `_exact` loops until nothing changes. For each identity whose terms are all present as keys with **exactly one** unknown: an unknown child = `round(parent − Σ known children)`, an unknown parent = `round(Σ children)`.
- `fill_suppressed(lines, ref, estimated)` runs `_exact` first. Then, if `ref` (the nation row) is given, it loops over `APPORTION_ORDER = [87,88,89,90,12,50,59,68,75,91,92,2,1]`.
  - For each parent that is known, whose kids are all present as keys, and that has **≥ 2 unknown kids**: `rest = max(0, parent − Σ known)`.
  - Each unknown kid gets `round(rest · ref_k/Σref)`, or an equal split if Σref = 0. These lines are added to `estimated`, and `_exact` is re-run.
- `gdp_profile(lines, year, estimated)`:
  - If `lines` is empty, everything is None.
  - Otherwise `lines = fill_suppressed(lines)` (exact only), `by_industry = {k: lines[GDP_LINES[k]]}` and `total = lines["1"]`.
  - `undisclosed = max(0, round(total − Σ known by_industry))` if any industry is None.
  - `estimated` = the industry keys whose line is in `estimated` and whose value is not None, or None.

**BEA combination areas** (`bea_combos`):
- A BEA county name containing `" + "` is split on `", "` and `" + "`.
- The first part becomes `"<p> County"`. Later parts become `"<p minus ' City'> city"` in Virginia, or `"<p> County"` elsewhere.
- Each name is looked up as `(usps, lower name)` in the Gazetteer. An unresolved name raises.
- Examples: VA independent cities, and `Maui + Kalawao, HI`.

**`sum_counties(fips_list, bea, combos, pop, estimated)`**, used for metro GDP:
- Each member county gets share 1 if BEA lists it.
- If the county is part of a combination area: share 1 if all of the combination's parts are members, else `Σpop(parts inside)/Σpop(parts)`, using ACS 5-year B01003, and `split=True`.
- If BEA does not have the county at all: share None, which makes every line None.
- Each county's lines go through `fill_suppressed(..., ref=bea.nation, estimated)`. Then `out[line] = round(Σ v·share)`, or None if any value or share is None.

### 4.0b Helper: growth.py
- `BASELINE_YEAR = 2021` and `MAX_GROWTH = 0.25`.
- `rate(latest, earlier) = round(latest/earlier − 1, 4)`, and None if either is falsy or `|g| > 0.25`.
- `Growth(pep, end_year)`: `end` = `end_year` (the ACS 1-year year) if PEP has it, else the newest PEP year (with a printed warning).
- `years = [2021, end]` if the baseline exists and `end > 2021`, else None.
- `nation()` and `state(fips)` use the PEP series.
- `cbsa(code, members)` returns `(None, reason)` if there are no estimates, the CBSA is not in PEP, `set(members) ≠ set(PEP counties)` ("estimates use a different county list"), or the cap is exceeded.

### 4.1 world: see §2.

### 4.2 cities (cities.json, nation.json)
**Which cities:**
- Iterate over the ACS 1-year `cbsa` records, keeping those that have Gazetteer CBSA metadata.
- `parse_cbsa_name(full)`: strip `" (Metro|Micro) Area$"`, then rpartition on `", "` to get `(cities, states)`.
  - The short name is the first `HYPHENATED` prefix that matches (`Winston-Salem, Wilkes-Barre, Sedro-Woolley, Lee's Summit, Coeur d'Alene`).
  - Otherwise it is `re.split(r"--|-|/", cities)[0]`. States are split on `"-"`.
- Skip a CBSA if `states[0] ∈ NON_CONUS={"AK","HI","PR"}` or `B01003_001` is falsy.
- Deployed: 524 cities, of which 383 are metros.

**Position:**
1. `delineated_place` looks through the OMB principal cities in file order. It takes the first whose Gazetteer place exists, whose name minus `PLACE_SUFFIX` satisfies `name_matches` against the short name, and whose `usps` is in the CBSA's states.
   - `name_matches(p, n)` is `p == n` or `p` starts with `n+" "`, `n+"-"` or `n+"/"`.
   - `PLACE_SUFFIX = r" (city|town|village|borough|municipality|CDP|city and borough|urban county|metropolitan government|consolidated government|unified government)\b.*$"`.
2. Fallback `principal_place`: the Gazetteer places in `states[0]` that pass `name_matches`, scored by `(exact, aland_km2)` and taking the maximum. `exact` means the suffix-stripped name equals `n` or starts with `n+"-"`.
3. Last resort: the CBSA internal point.

`x, y = proj(lon, lat)` (1 dp) and the initial `cell = grid.cell_at(x, y)`.

**Banner cell:**
- Cities are processed in population order, largest first.
- `own` = the state indexes of all of the CBSA's states. `state` = the index of the first state.
1. If the cell is −1 or not US land: `nearest_land(grid, owner, max(cell,0), x, y, state)` (snapped).
2. Else, if the owner is not in `own`: `alt = free_cell(..., 2 rings, prefer state)`, used only if `owner[alt] == state` (pulled).
3. Then, if the cell is taken: `free_cell(2 rings)` (moved). If there is none, the city keeps the cell and shares it.

**Footprint:**
- The cells where **≥ 4 of the 7** county samples are member counties of this CBSA (OMB list1).
- The banner cell is always added. The list is sorted.

**Other fields:**
- **GDP**: `sum_counties(members, bea, combos, county_pop=ACS5 B01003, est)` → `gdp_profile`.
- **Growth**: `Growth.cbsa`.
- **`pop_series`**: `{str(year): round(pop)}` from PEP, or None if the CBSA is missing or the county lists differ.
- **`capital`**: `cbsa_id == "47900"`.
- **`name`**: `DISPLAY_NAME {"Boise City":"Boise"}` applied to the short name.
- **Ranks**: `RANK_KEYS = population, gdp, gdp_per_capita (gdp/population), growth, food, production, gold, science, culture`.
  - Stable sort by `-value` over the cities that have a value (the list is already in population order, so ties follow population). Rank 1 is the highest. The rank is None where the value is None.
- **Peers**: the 5 cities with the smallest `|ln pop − ln pop_i|`, ties broken by list index.
- City fields: `id, name, full, states, metro, capital, x, y, cell, …economy, growth, growth_years, counties (sorted members), pop_series, footprint, ranks, peers`.

**nation.json**: `{vintage: "ACS {Y} 1-year", year, gdp_vintage, nation: economy(0100000US, gdp_profile(bea.nation)) + growth + growth_years, yields: YIELDS, industries: {key: label} (20), gdp_industries}`.

### 4.3 citizens (citizens.json)
The rows come from the ACS 1-year CBSA records. A category's value is the sum of its `plus` lines minus its `minus` lines, each taken **male + female** when `female` is set. If **any** line is missing the whole row is None. The value is floored at 0.

| row | total | figures | categories (key: lines) |
|---|---|---|---|
| workforce (C24010, female +36) | C24010_001 | 20 | executive 004; engineer 007; scholar 011; healer 016+020; service 019−020; clerk 027; farmer 031; builder 030−031; maker 034 |
| age (B01001, female +24) | B01001_001 | 10 | child 003–006; young 007–012; midlife 013–019; elder 020–025 (+ `median` = B01002_001, 1 dp) |
| commute (C08301) | C08301_001 | 10 | drove_alone 003; carpool 004; transit 008; walk 009; other 010; home 011 |
| education (C15003) | C15003_001 | – | less_than_hs 002–009; high_school 010–011; some_college 012–014; bachelors 015; graduate 016–018 (+ `bachelors_plus = (bachelors+graduate)/total`, 4 dp) |
| nativity (B05002) | B05002_001 | – | born_in_state 003; other_state 004; native_abroad 002−003−004; foreign_born 013 (+ `foreign_born`, `born_in_state` shares) |

Labels, in key order:
- workforce: "Executives & managers", "Engineers, coders & scientists", "Teachers, lawyers, artists & media", "Health workers", "Service workers (food, cleaning, care, protection)", "Sales & office workers", "Farmers, fishers & foresters", "Builders & repairers", "Factory, transport & warehouse workers".
- age: "Children (under 18)", "Young adults (18-34)", "Middle-aged (35-64)", "Elders (65+)".
- commute: "Drive alone", "Carpool", "Public transit", "Walk", "Bike, taxi, motorcycle & other", "Work from home".
- education: "No high-school diploma", "High school or GED", "Some college or associate's", "Bachelor's degree", "Master's, professional or doctorate".
- nativity: "Born in this state", "Born in another state", "Born a U.S. citizen abroad or in a territory", "Born in another country".
- Icons: `c-executive, c-engineer, c-scholar, c-healer, c-service, c-clerk, c-farmer, c-builder, c-maker, c-child, c-young, c-midlife, c-elder, c-car, c-carpool, c-transit, c-walk, c-bike, c-home, c-edu0..c-edu4, c-local, c-newcomer, c-abroad, c-immigrant`.

**Row contents:**
- A row is `{total: round, counts: {k: round(v)}, shares: {k: round(count/total, 3)}, figures?}`.
- A row is None if `total` is falsy or ≤ 0.
- `figures` = **largest-remainder (Hamilton)** over the counts into N:
  - `quota = v·N/Σ` and `base = floor(quota)`.
  - The leftover units go to the cells ordered by `(−(quota−base), −value, index)`.
  - Negative values count as 0. All-zero input gives all zeros.

**Specialists**, for each row and category:
- `s = count/total` and `ns` = the national share. Skip when `ns == 0`, or when `s < 0.01` and `ns < 0.01`.
- `ratio = s/ns`. A category is "high" if `ratio ≥ 1.5` and "low" if `≤ 0.67`.
- Highs are sorted by ratio descending and lows ascending. Keep `hi[:4] + lo[:2]`.
- Items are `{row, key, share, national, ratio}`.

**Output:**
- Each city row is `{workforce, age, commute, education, nativity, specialists, reliable: city.metro}`. A city missing every table is None.
- The national row comes from `0100000US`, has `specialists: []` and no `reliable`. If it is missing the builder raises.
- `doc = {version:1, vintage, year, sources:["acs_1yr"], figures:{workforce:20, age:10, commute:10}, rows: ROW_LABELS, groups (without _spec, with lines text like "C24010 016 + 020 (male lines; female = male + 36)"), rule{…, text}, national, cities}`.
- Rule text: "Figures are rounded with the largest-remainder method so each row adds up exactly. A specialist is a category whose share is at least 1.5× or at most 0.67× the national share (categories under 1% both here and nationally are skipped); up to 4 over- and 2 under-represented are listed. Micropolitan areas are marked unreliable: their 1-year margins of error are large. Commute shares are of workers, not of all residents."

### 4.4 counties (counties.json: columnar `{vintage, fields, columns, rows}`)
Rows follow world.json county order (map counties only).

**Columns, in order:** `geoid, name, state, population, land_km2, density, income, home_value, poverty, median_age, foreign_born, bachelors, broadband, commute, homeownership, uninsured, forest, crop, pasture, developed, cbsa, cell, faith, faith_tradition, amenities, mhlth, loneliness, disasters, veterans, veterans_pct, armed_forces, armed_forces_pct`.

**Base columns:**
- `population = round(B01003_001)`.
- `land_km2` = Gazetteer `aland_km2` (1 dp).
- `density = round(pop/area, 1)`.
- `METRICS` maps a column to its lens id: `income→income, home_value→home, poverty, median_age→age, foreign_born, bachelors, broadband, commute, homeownership, uninsured`. The value is the lens's county formula (§4.8), set only when the population is known.
- `_round`: pct → 4 dp, else 1 dp if `|v| < 1000`, else 0 dp.

**Land columns** (forest, crop, pasture, developed):
- For each US cell with `cover ≠ 0`, each sample k ≥ 0 adds that cell's `pct[key]` to county k.
- The value is `round(sum/n/100, 4)`, or None if the county has no samples.

**Other columns:**
- `cbsa` = the CBSA (OMB list1) id if that id is in cities.json, else None.
- `cell = nearest_land(grid, owner, max(cell_at(gaz point), 0), x, y, state_idx.get(geoid[:2], −9))`, or None if that returns −1 or the Gazetteer has no point.

**Community columns:**
- `faith` (1 dp) and `faith_tradition` (category id).
- `amenities` (1 dp).
- `mhlth` and `loneliness` = PLACES % ÷ 100, 4 dp.
- `disasters` = the `county_declarations` total.
- `veterans = round(B21001_002)` and `veterans_pct = B21001_002/B21001_001` (4 dp).
- `armed_forces = round(B23025_006)` and `armed_forces_pct = B23025_006/B23025_001` (4 dp).

**Field metadata:**
- Each field carries `{key, label, format (text|int|km2|float|pct|usd|years|minutes), unit, higher_is, source, description}`.
- Lens descriptions are reworded with `_county_text`: it drops " of the counties in each hex" and ", weighted by population", and removes the regex `r" A hex [^.]*\."`.

### 4.5 disasters (disasters.json)
**FEMA_TYPES** (`incident_types`):
- `hurricane` [Hurricane, Tropical Storm, Tropical Depression, Typhoon]
- `flood` [Flood, Dam/Levee Break, Mud/Landslide]
- `fire` [Fire]
- `severe_storm` [Severe Storm, Severe Storm(s), Tornado, Straight-Line Winds]
- `winter` [Winter Storm, Snowstorm, Severe Ice Storm, Freezing]
- `other` [] (everything else)

**`county_declarations(fema, counties)`:**
- Every map county starts with `{total:0, <type>:0, last_date:None}`. These zeros are real.
- For each disaster, its counties are mapped through `ct_crosswalk` (an old CT county becomes its planning regions) and kept only if on the map. Each counts **once per disaster**.
- For each kept county: `total += 1`, `type += 1`, and `last_date` = the latest date.

**Output:**
- `fema.counties = {columns: [geoid,total,hurricane,flood,fire,severe_storm,winter,other,last_date], rows}`.
- `fema.states[st] = {total, statewide, by_type}` (all disasters for the state).
- `fema.recent` = disasters with `date ≥ as_of − 365 days`, sorted newest first by `(date, disaster)`: `{disaster, type, incident_type, title (title-cased), date, state, counties (mapped), statewide, areas: count of raw counties}`.
- `fema.window = [window_start, as_of]`, `fema.rule`, `fema.types`, `fema.recent_days`.
- NOAA: `{years, final, unit:"USD, CPI-adjusted", rule, types, states: {st: {count, cost_usd}}, national: {events, cost_usd, deaths (sum of non-null), by_year [{year, events, cost_usd}] for y0..y1, costliest: top 10 events by cost}}`.

**Rule texts:**
- FEMA_RULE (with `{start}` = 2000-01-01): "Distinct major-disaster (DR) declarations naming the county since {start}, one per disaster number (FEMA lists New England towns separately under one county code); Biological (COVID-19) and emergency (EM) or fire-management (FM) declarations excluded; statewide or tribal designations count for the state only. Connecticut's planning regions count a disaster declared for any old county they overlap (Census Bureau town crosswalk). A declaration is an administrative act, not a measure of damage."
- NOAA rule: "Weather and climate disasters costing at least $1 billion each (CPI-adjusted). State figures are each state's share of the events that touched it; events span states, so never sum states."

### 4.6 districts (districts.json)
**Constants:** `MIN_LQ=1.25, MIN_JOBS=1000, MIN_SHARE=0.01, SPECIALTY_LQ=3.0, SPECIALTY_JOBS=5000, SPECIALTY_SHARE=0.005, MAX_PER_CITY=5, TOP_INDUSTRIES=8, ALL_OWN=[1,2,3,5], BADGE_LQ=6.0, BADGE_SHARE=0.03, COLLEGE_SHARE=0.15`.

**QCEW codes (39):** `10` (Total), `31_33, 3361, 3344, 3254, 3241, 331, 211, 2121, 52, 5231, 524, 5417, 6113, 5415, 5132, 5182, 483, 4883, 711, 512, 516, 713, 7132, 721, 481, 4881, 3364, 921, 922, 923, 924, 925, 926, 927, 928110, 22, 2211, 2213`.

**CATALOG** (id, name, colour, NAICS, ownerships, specialities {code: label}, badge (id, generic label), speciality nicknames, caveat). Icons are `d-<id with - for _>`.

| id | name | colour | naics | own | sub | badge | sub labels | caveat |
|---|---|---|---|---|---|---|---|---|
| campus | Campus | #4a7bd0 | 5417, 6113, 5415, 5132, 5182 | all | 5417 Research labs, 6113 Universities, 5132 Software, 5415 Computer services, 5182 Data centres & hosting | scientific / Knowledge city | 5417 Research city, 6113 College town, 5132/5415/5182 Tech city | – |
| commercial_hub | Commercial hub | #d0a23a | 52 | all | 5231 Securities & brokerage, 524 Insurance | commercial / Finance city | 5231 Finance capital, 524 Insurance city | – |
| industrial_zone | Industrial zone | #c2643a | 31_33, 211, 2121 | all | 3361 Motor vehicles, 3344 Semiconductors, 3254 Pharmaceuticals, 3241 Oil refining, 331 Primary metals, 211 Oil & gas, 2121 Coal mining | industrial / Factory town | Motor city, Silicon city, Pharma city, Refinery town, Steel town, Oil town, Coal town | – |
| harbor | Harbor | #2f8fb0 | 483, 4883 | all | 483 Shipping lines, 4883 Port services | maritime / Port city | Port city, Port city | "Only for metros with a hex on or next to water or a mapped river." |
| theater_square | Theater square | #a15bc4 | 711, 512, 516 | all | 711 Performing arts & sports, 512 Film & recording, 516 Broadcasting | cultural / Arts city | Arts city, Film capital, Media city | – |
| entertainment_complex | Entertainment complex | #d0508a | 713, 721 | all | 7132 Casinos, 713 Amusement & recreation, 721 Hotels & resorts | entertainment / Resort city | Casino city, Resort city, Resort city | – |
| aerodrome | Aerodrome | #6a8fb8 | 481, 4881, 3364 | all | 481 Airlines, 4881 Airport services, 3364 Aerospace | aviation / Air hub | Air hub, Air hub, Aerospace city | – |
| government_plaza | Government plaza | #8a9a5b | 921–927 | [1,2] | 921 Government offices, 922 Courts, police & prisons, 923 Benefit agencies, 926 Economic agencies, 927 Space agency | governmental / Government town | 921–926 Government town, 927 Space city | "State universities and hospitals are not public administration (they count in Campus)." |
| encampment | Encampment | #8a4a3a | 928110 | [1,2] | 928110 Defense civilians | militaristic / Military town | Military town | "Civilian defense staff only: uniformed troops are not in QCEW (see the Military layer)." |
| aqueduct | Aqueduct & dam | #3aa0a0 | 22 | all | 2211 Power utilities, 2213 Water & sewer | utility / Utility town | Power town, Waterworks town | – |

**`Metrics`** (sums over county FIPS lists):
- `total(fips)` = Σ the non-null all-industry county totals. `emp` is None if no county is known. Also returns `known`.
- `industry(codes, own, fips)`, per county:
  - A missing code row adds 0 jobs (no establishments).
  - Each ownership entry adds jobs if it is a list, is skipped if it is 0, and **marks the county suppressed** if it is None.
  - The result is `{emp, wages, chg, suppressed (count of counties)}`. `emp` is None only if no county was disclosed, at least one was suppressed, and the sum is 0.
- `us(codes, own)` = Σ the non-null US000 entries.

**Formulas:**
- `lq = (emp/total) / (us_emp/us_total)`, or None if anything is falsy. `us_total` is QCEW code 10, own 0.
- `excess(emp, q) = emp·(1 − 1/q)` if `q > 1`, else 0.

**`evaluate(m, fips, total, wet)`**, for each catalog district (Harbor is skipped unless `wet`):
- `v = industry(d.naics, d.own)`. Skip if `emp` is None.
- `dlq = lq(...)` and `share = emp/total`.
- `broad = dlq ≥ 1.25 and (emp ≥ 1000 or share ≥ 0.01)`.
- `subs` = the specialities with `emp ≥ 1000` and `slq > 1`. `special` = the subs with `slq ≥ 3` and `(emp ≥ 5000 or emp ≥ 0.005·total)`.
- `best_sub = argmax excess(special or subs)`.
- The district appears if `broad or special`.
- `strength = max(excess(district) if broad, best_sub.excess if special)`.
- Record: `{id, lq (2 dp), emp, share (4 dp), avg_pay = round(wages/emp), sub, sub_lq, sub_emp, sub_lower_bound, via: "broad"|"specialty", strength (int), suppressed, lower_bound = suppressed > 0}`.
- Records are sorted by `−strength` and the first 5 are kept.

**Which district names the city (`badge_district`):** the strongest district with `lq ≥ 6` and `share ≥ 0.03` if one exists, else the first (strongest) district.

**`badge_for(best, capital, state_capital)`:**
- `use_sub = best.sub is not None and best.sub_lq ≥ 3`.
- `label = labels[sub]` if `use_sub`, else the generic label.
- For government_plaza: if `capital`, the label is `"Capital city"`. Else, if `use_sub and sub=="921" and state_capital`, it is `"Seat of government"`.
- `text = "<sub label or district name>: [≥]<lq:.1f>× the national share of jobs"`. The `≥` appears when the value is a lower bound.
- Returns `{id, label, district, text, basis:"qcew"}`.

**College town (`college_badge`):**
- Applies only when Campus is **not** among the city's districts and some Campus county is suppressed.
- The R1 universities of the metro (IPEDS `research==1`, IPEDS `cbsa` field equal to the city id, with enrollment) must have `Σ enrollment ≥ 0.15·population`.
- Returns `{id:"scientific", label:"College town", district:"campus", basis:"ipeds", withheld:true, text:"<top 2 names>: R1 research university enrolment equal to X% of the metro's people (IPEDS, 12-month headcount). BLS withholds part of the Campus jobs here, so that district cannot be measured."}`.
- It is tried **before** `badge_for`.

**State capitals:**
- `holds_state_capital` is true if any `-`-separated part of the CBSA title before `", "` equals a `STATE_CAPITALS` name whose state is in the CBSA's states.
- `STATE_CAPITALS` lists the 48 lower-48 capitals, with Idaho's spelled `"Boise City"` as in its CBSA title, plus `("Barre","VT")` because Montpelier's micro area is named after Barre. That makes 49 entries. DC is not in the list; it is handled by `capital`.

**`wet_cities`:**
- River cells are found by walking each river segment in `max(1, int(len/4))` steps and adding the `cell_at` cells.
- A city is wet if any footprint cell is a river cell, or that cell or any neighbour has `water > 0` (ocean, coast or lake).

**Per-city output:** `{emp, avg_pay, counties: [known, n], top, districts, badge}`, or **null** if no member county has a QCEW total.
- `top` = the detail industries (every code except `10, 31_33, 52, 22`) with `emp ≥ 1000`.
- Each top item is `{naics, emp, lq, avg_pay, oty_pct = chg/(emp−chg), suppressed, lower_bound}`, sorted by lq descending, first 8.

**Per county:** every county with a non-null total gets `[[id, lq, emp], …]` from `evaluate(..., wet=True)`, so county districts skip the water test.

**doc:** `{version:1, vintage, year, sources:["bls_qcew","ipeds"], rule:{min_lq, min_jobs, min_share, specialty_lq, specialty_jobs, specialty_share, max_per_city, harbor_needs_water:true, badge_lq, badge_share, college_share, text, county_note:"County districts use the same rule without the Harbor water test."}, catalog, industries:{code:{title, us_emp}}, national:{emp, avg_pay}, cities, counties}`.

Rule text (rendered): "A district appears when the jobs in its industries have a location quotient (the metro's share of jobs in them divided by the national share) of at least 1.25 and number at least 1,000 or 1% of the metro's jobs, or when one of its listed specialities has a location quotient of at least 3 with at least 5,000 jobs or 0.5% of the metro's jobs (and never fewer than 1,000). Districts are ranked by how many jobs they have above the national norm (jobs minus jobs divided by the quotient); up to 5 per city. A Harbor also needs a metro hex on or next to water or a mapped river. Metro jobs add up the member counties (BLS publishes metros as totals only from 2025 on); counties BLS withheld are left out, so such values are lower bounds. The city type is named after the strongest district, or after a listed district with a quotient of at least 6 and at least 3% of the metro's jobs when there is one, and labelled by its speciality when one passes; 'Seat of government' and 'Capital city' go only to metros holding a state capital or the national capital. When BLS withholds the Campus jobs but R1 research universities enrol students numbering at least 15% of the metro's population (IPEDS 12-month headcount, which includes online students), the city type is 'College town'."

### 4.7 infrastructure (infrastructure.json)
**Constants:** `SAMPLE_KM=4.0, MAJOR_MAX_SCALERANK=6, MAJOR_TYPES={"Major Highway","Beltway"}, RAIL_MAX_SCALERANK=7, RAIL_MAIN_SCALERANK=5, SITE_RINGS=2`.

**Rasterising lines onto hex links:**
1. `sample_cells` walks each projected segment in `ceil(len/4)` steps, plus the final point.
   - Each sample becomes `cell_at`. A repeat of the previous cell is dropped, and an off-grid sample is skipped.
   - `keep(x,y)` False ends the current run. Rail uses it to drop samples inside a foreign polygon (ShapeIndex at 100 km).
2. `links_of(run)` expands each consecutive pair with `hex_walk`, then calls `straighten` on the result.
   - `hex_walk` is a cube lerp with a `+1e-6` nudge, using **Python `round`**, over `hex_distance`.
   - `straighten`: while `c` neighbours `out[-2]`, pop `out[-1]`.
3. The run is then walked again and every consecutive step emitted as an unordered `(min,max)` link.

**Roads:**
- A feature is kept if `level=="Interstate"` (class 0), or if `scalerank ≤ 6` or `(expressway and type ∈ MAJOR_TYPES)` (class 1). A missing scalerank counts as 99.
- A link is skipped if both ends are non-US, or if either end is FOREIGN (−2).
- `cls_of[link] = min class`. A lower class clears the name tally. Names are counted at the current class.
- Name formatting: an Interstate becomes `"I-<n>"` unless it already starts with I. A Federal road becomes `"US <n>"`. Others keep their name.
- The chosen name is the minimum by `_route_key = (digit count or 9, int(digits) or 999, name)`.
- Output `[a, b, cls, name|null]`, sorted.

**Rail:** `scalerank ≤ 7` and `tier = 0 if ≤ 5 else 1`. The same end rules apply. Each link keeps its minimum tier. Output `[a, b, tier]`.

**Ports:** every USACE port that places within 2 rings. Output `{id, name, type, rank, tons, domestic, foreign, imports, exports, year, x, y (true position, 1 dp), cell, county (world county of the cell), cbsa (cities.json id via list1), state (abbr of the cell owner)}`.

**Airports:** `hub ≠ None or cargo_lbs ≠ None`, placed within 2 rings. Output `{id, name, city, hub, enplanements, enplanements_prev, cargo_lbs (ints), year, …placement}`, sorted by enplanements descending.

**doc:** `{version:1, vintage{roads, rail, ports, airports}, sources:["natural_earth_roads","usace_ports","faa_airports"], rules (4 texts below), road_classes:[{id:"interstate",name:"Interstate"},{id:"major",name:"Major highway"}], rail_tiers:[{id:"main",name:"Main line"},{id:"secondary",name:"Secondary line"}], hubs:{L:"Large hub",M:"Medium hub",S:"Small hub",N:"Nonhub primary"}, roads, rail, ports, airports}`.

Rule texts:
- roads: "Natural Earth 1:10m roads in the US, sampled every 4 km and snapped to hex-centre links. Class 0: every Interstate. Class 1: other roads at Natural Earth scale rank 6 or less (its most prominent US and state highways) plus every expressway Natural Earth marks as a major highway or beltway, where no Interstate already joins the same two hexes."
- rail: "Natural Earth 1:10m railroads at scale rank 7 or less, sampled every 4 km and snapped to hex-centre links; tier 0 (main line) is scale rank 5 or less. Lines in Canada and Mexico are clipped. Natural Earth holds about half of the real US rail network and carries no owner or traffic data."
- ports: "The USACE principal ports by total tonnage (short tons). Each is a port statistical area, placed at the area's centroid, so long river ports are approximate."
- airports: "Every primary airport (FAA hub class large, medium, small or nonhub: 10,000+ boardings a year) and every airport in FAA's all-cargo table, placed by FAA location id with the NASR airport master."

### 4.8 lenses (lenses.json)
**Spreading county values over hexes:**
- `total_hits[k]` = the number of samples, across all hexes, that fall in county k. Only US hexes have samples.
- A hex's parts are `(k, pop_k · hits_in_hex / total_hits[k])`.
- **Unsampled counties** (`total_hits = 0`) are added in full to the hex holding their Gazetteer point. If that hex has no samples, they go to `nearest_land(..., prefer own state)`.
- `people[i] = Σ part pops`. `land_i` = the number of samples ≥ 0, or 1 if there are none.
- `density[i] = round(people / (hex_area · land/7), 2)`.
- Every other county lens is the **population-weighted mean** over the parts whose county value is not None. Rounding: pct → 4 dp, else 1 dp if `v < 1000`, else 0 dp.

**Domain:**
- `percentile_domain(values, log)`:
  - `vals` = the sorted non-null values (positive only for log). `lo = vals[int(0.02·(n−1))]` and `hi = vals[int(0.98·(n−1))]`, a floor index with no interpolation.
  - `nice(v, up)` rounds outward to 2 significant digits: `mag = 10^(floor(log10|v|)−1)`, then `ceil`/`floor(v/mag)·mag`, then `round(…, 10)`.
  - If `hi ≤ lo`, the domain becomes `[lo, nice(max)]`.
- Unless a lens fixes its own `domain`, the description gets `DOMAIN_NOTE = " Colours span the 2nd–98th percentile of hexes; values beyond are drawn at the end colours."`.

**Groups** (output order; only groups that have lenses are kept): `people "People", prosperity "Prosperity", knowledge "Knowledge", life "Daily life", faith "Faith", hazards "Hazards", land "Land"`.

**Every lens, in output order.** Every lens also has `values` (one per cell; null off US land), `domain` and `description` (text in lenses.py:68–206 and 424–495).

| # | id | group | name | icon / emoji | unit | format | scale | higher_is | source | formula (county) | ramp | domain (deployed) / note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | density | people | Population | l-people 👥 | people / km² | int | log | neutral | acs_5yr | people ÷ (hex_area·land share), 2 dp | #1b1035 #4b2377 #9a3b8a #e0645e #f9b24a #fff3a8 | [0.34, 390] |
| 2 | income | prosperity | Income | l-income 💵 | median household income, $ | usd | linear | good | acs_5yr | B19013_001 | #3a1c0b #7a4413 #b8781f #e3b23c #f6e27f #fffbe0 | [41000, 110000] |
| 3 | home | prosperity | Home value | l-home 🏠 | median home value, $ | usd | log | neutral | acs_5yr | B25077_001 | #0b2a2e #165a5c #2f8f83 #7cc29a #d4ecb0 #ffffe0 | [89000, 690000] |
| 4 | poverty | prosperity | Poverty | l-poverty 🥣 | share of people below the poverty line | pct | linear | bad | acs_5yr | B17001_002 / B17001_001 | #03051a #4c1d4b #a11a5b #e83f3f #f69c73 #faebdd | [0.065, 0.3] |
| 5 | age | people | Median age | l-age 🎂 | years | years | linear | neutral | acs_5yr | B01002_001 | #00224e #35456c #666970 #948e77 #c8b866 #fee838 | [31, 54] |
| 6 | foreign_born | people | Born abroad | l-foreign-born 🌍 | share of residents born outside the U.S. | pct | linear | neutral | acs_5yr | B05012_003 / B05012_001 | #0b0405 #382a54 #395d9c #3497a9 #60ceac #def5e5 | [0.007, 0.25] |
| 7 | bachelors | knowledge | Degrees | l-degrees 🎓 | adults 25+ with a bachelor's degree or higher | pct | linear | good | acs_5yr | (B15003_022+023+024+025) / B15003_001 | #08203e #0f4c81 #2a7fc1 #5fa8e0 #a6d1f2 #eaf5ff | [0.12, 0.51] |
| 8 | broadband | knowledge | Broadband | l-broadband 📡 | households with a broadband subscription | pct | linear | good | acs_5yr | B28002_004 / B28002_001 | #1a0a2e #3f1d6b #6a3fa0 #9a72c9 #c9a9e6 #f3e8ff | [0.72, 0.95] |
| 9 | commute | life | Commute | l-commute 🚗 | mean minutes to work, one way | minutes | linear | bad | acs_5yr | B08013_001 / B08303_001 | #2b0b1e #5e1742 #93275f #c84f7c #ea8fa8 #fbd9e1 | [13, 33] |
| 10 | homeownership | life | Homeowners | l-homeownership 🔑 | occupied homes lived in by their owner | pct | linear | neutral | acs_5yr | B25003_002 / B25003_001 | #1c1a05 #45410f #76701d #a8a033 #d4ce62 #f8f6c4 | [0.55, 0.84] |
| 11 | uninsured | life | Uninsured | l-uninsured 🩺 | share of people without health insurance | pct | linear | bad | acs_5yr | (B27010_017+033+050+066) / B27010_001 | #1a0505 #4a0f0f #80201a #b8452b #e07b54 #f9c9a8 | [0.036, 0.22] |
| 12 | forest | land | Forest | l-forest 🌲 | share of land | pct | linear | neutral | nlcd | `pct.forest/100` (2 dp); null unless `owner ≥ 0` and `cover ≠ 0` | #0b1f0f #14401c #1f6b2b #3a9443 #7fc07a #d5efcd | [0, 0.84] |
| 13 | farmland | land | Farmland | l-farmland 🚜 | share of land | pct | linear | neutral | nlcd | `(crop+pasture)/100` | #141d05 #2f4510 #557019 #84a02a #b8cf55 #eef7b8 | [0, 0.87] |
| 14 | developed | land | Built-up | l-developed 🏙️ | share of land | pct | linear | neutral | nlcd | `developed/100` (NLCD 22–24) | #121218 #2c2c3c #4b4b66 #727294 #a3a3c2 #e2e2f0 | [0, 0.27] |
| 15 | faith | faith | Faith | l-faith 🕍 | adherents per 100 residents | float | linear | neutral | usrc_2020 | `adherents / POP2020 × 100`, spread at 1 dp | #1a1033 #3d2466 #6b3d8f #a5649c #d99a8f #f7dca0 | **fixed [0,100]**; note = FAITH_NOTE |
| 16 | faith_tradition | faith | Largest tradition | l-faith-tradition ⛪ | largest religious tradition by adherents | category | linear | neutral | usrc_2020 | index of the max over hex Σ(trad adherents · part_pop/county_pop); None if the max is 0 | the 7 category colours | **fixed [0,6]**; `categories`; note = FAITH_NOTE |
| 17 | amenities | life | Wellbeing | l-amenities 🎭 | index (100 = average county) | float | linear | good | cdc_places | `100 − 10·mean_m((x_m − μ_m)/σ_m)` over m = mhlth, depression, ghlth, lpa | #3b0a1e #7a1f3d #b9534f #e3a35c #c9d97a #7ecf8e | [85, 120]; note = AMENITIES_NOTE |
| 18 | disasters | hazards | Disasters | l-disasters 🌪️ | major-disaster declarations | int | linear | bad | fema_declarations | `county_declarations` total, spread at 1 dp, then `int(round(v))` | #14161f #2e2a4a #5b3466 #93405f #cf6a4a #f4b860 | [0, 18]; note = DISASTERS_NOTE |
| 19 | veterans | people | Veterans | l-veterans 🎖️ | share of civilian adults who are veterans | pct | linear | neutral | acs_5yr | B21001_002 / B21001_001, spread at 6 dp, then 4 dp | #0d1a12 #1f3d2a #3b6340 #6b8a4e #a9b46a #ece2a6 | [0.034, 0.16] |

- `ratio(rec, num, den)` is None if the denominator is falsy or any numerator is None.
- Lenses 15–18 are skipped if their interim is missing (`_optional` prints a hint). Lens 19 is added only if some county has a value.

**Faith:**
- `faith_county(rec)` is None if there is no record, the adherents are None, or the population is falsy.
- `trad = {cat: rec[cat] or 0}` for the categories in the order `evangelical, mainline, black_protestant, catholic, orthodox, lds, other`. Then `other = max(other − lds, 0)`.
- `dominant_tradition` = the first index with the max value (category order breaks ties), or None if that max is ≤ 0.
- FAITH_CATEGORIES (id, name, colour):

  | id | name | colour |
  |---|---|---|
  | evangelical | Evangelical Protestant | #c8643b |
  | mainline | Mainline Protestant | #4f7cc0 |
  | black_protestant | Black Protestant | #8a5bb5 |
  | catholic | Catholic | #e3b23c |
  | orthodox | Orthodox Christian | #2f9e95 |
  | lds | Latter-day Saints | #6aa84f |
  | other | Other faiths | #9a9aa8 |

**Wellbeing (amenities):** μ and σ (the **population** SD) are taken unweighted over the map counties that have all 4 measures. Counties missing any measure get None and are never imputed. The description embeds `"mhlth μ% ± σ; …"` and the PLACES release.

**Notes:**
- FAITH_NOTE: "Counts adherents of congregations where they worship, not residents' beliefs. About half of Americans are counted, and some traditions (notably historically Black churches) are under-reported. 2020 data. Connecticut not shown."
- AMENITIES_NOTE: "Model-based CDC estimates of adult health, not a happiness survey. No data for Kentucky or Pennsylvania (2025 release)."
- DISASTERS_NOTE: "A declaration is an administrative act that unlocks federal aid, not a measure of damage."

**doc:** `{vintage: acs_5yr vintage, groups, lenses}`.

`lenses.check` (part 3 of check.py):
- The 5 community lenses must exist (NOTE if one does not), and all but veterans must have a `note` (FAIL).
- The `faith` domain must be `[0,100]` (FAIL).
- It also reports PASS stats.

### 4.9 military (military.json)
**Components** (id → MIRTA code(s)):
- `army usa`, `navy usn`, `air_force usaf` ("Air Force & Space Force"), `marines usmc`.
- `army_reserve usar`, `navy_reserve usnr`, `air_force_reserve afr`, `marine_reserve usmcr`.
- `army_guard armyNationalGuard`, `air_guard airNationalGuard`.
- `other whs/other`.

Id suffixes: `usa usn usaf usmc usar usnr afr usmcr arng ang dod`.

Sets: `GUARD={army_guard, air_guard}`, `RESERVE={4 reserves}`, `NAVAL={navy, marines, navy_reserve, marine_reserve}`. `SHOWN_STATUS={act, semi, care}` out of `STATUSES [act, semi, care, clsd, excs]`.

**Installations:**
- Kept if the status is shown and the MIRTA `stateNameCode` is a mapped state abbr (lower 48 + DC). The point is placed with `rings=2`.
- Key = `(" ".join(site.lower().split()), component)`. `area` = the sum of all polygon areas with that key, at 3 significant digits.
- `cells = covered_cells(shapes)` (US land cells whose centre is inside) only if `area ≥ 200` km². Otherwise, or if empty, `cells` is null.
- The county comes from a county ShapeIndex on the point. A point just offshore uses the hex's county. `state = state_of(county, cell)`, which is where the point lies. `state_filed` keeps the MIRTA value.
- `id = slug(site)[:40].rstrip("-") + "-" + suffix`, plus `-2`, `-3` for duplicates. `slug` lowercases, turns non-alphanumeric runs into `-`, and cuts to 48 characters.

**Tier (`_tier`):**
- Guard or Reserve: `base` if area ≥ `BASE_KM2=10`, else `site`.
- Others (including `other`): `major` if flagship or area ≥ `MAJOR_KM2=100`; `base` if area ≥ `PARCEL_KM2=1`; else `site`.

**FLAGSHIPS** (28, `curated: true`), by exact MIRTA site name and component:
- Navy: Naval Station Norfolk, Naval Air Station Oceana, Naval Base San Diego, NAVBASE Coronado, Naval Base Kitsap Bangor, NAS Jacksonville FL, NAVSTA Mayport FL, Naval Submarine Base Kings Bay, NAS Pensacola FL, Naval Station Great Lakes IL, Naval Air Station Whidbey Island, Naval Air Station Patuxent River.
- Marines: Marine Corps Air Station Miramar.
- Air force: Joint Base Langley-Eustis, Joint Base Andrews, Joint Base Charleston, Wright-Patterson Air Force Base, Nellis Air Force Base, Hill Air Force Base, Tinker Air Force Base, Robins AFB, Travis Air Force Base, MacDill Air Force Base, Keesler AFB, Offutt Air Force Base, Scott Air Force Base.
- Army: Fort Belvoir, Fort Meade.

**Folding (`_fold`):**
- `ALIASES` maps `("barry goldwater range","marines")` and `("barry m goldwater range","air_force")` to `("the barry m goldwater air force range","air_force")`.
- Then, per `(cell, component)` group: if there is a "big" member (non-curated with area ≥ 1, or any curated), every other non-curated member with area < 1 folds into the **nearest** big one.
- The parent appends the child's name to `parts` (sorted), adds its area (3 significant digits), merges `components`, and ORs `joint`.
- Tiers are recomputed after folding. Installations are sorted by `(tier index, −area, name)`.

**Ranges:**
- Aliased areas and shapes are merged.
- Candidates have area ≥ `RANGE_MIN_KM2=400`, a first polygon (the largest) with status in `{act, semi}`, and shapes. They are sorted by area descending.
- `cells` = covered cells, or `[installation cell]` if there are none. A candidate with neither is skipped.
- Without an installation, every cell must be in a mapped state.
- `state` = the installation's state, else the state holding most of the hexes. `hex_state` = the state holding most of the hexes.
- The first `RANGES_N=30` are kept, with `area_km2` at 4 significant digits.

**Renames:** after the cities block is computed, the 2025 Army names are applied to installations and ranges with `\b`-bounded regexes: Cavazos→Hood, Johnson→Polk, Novosel→Rucker, Eisenhower→Gordon, Gregg-Adams→Lee, Walker→A.P. Hill, Barfoot→Pickett. The MIRTA spelling is kept in `name_mirta` and in the parts list.

**States block:**
- DMDC rows are keyed by upper-case state name, which is mapped to an abbr.
- OLDCC: `{total, contracts, grants, payroll, payroll_parts{civilian, active_duty, guard_reserve}, pct_gdp (4 dp), per_resident, personnel, top_counties[{name, county GEOID via (abbr, normalised name), contracts}], top_vendors[:5]}`.
- `_county_key` lowercases, removes `.`, and strips the suffixes ` city and borough, census area, municipality, borough, county, parish`. An ambiguous name maps to None.

**Encampment (cities block):**
- `sites` = the installations with `status=="act"`, a component not in GUARD, `tier ≠ site`, and a county among the city's member counties. Add the installation of any range whose cells hit the city footprint.
- If there are sites: `af = Σ B23025_006` and `pop16 = Σ B23025_001` over the members (None-skipping; skip the city if `af` is None or `pop16` is 0).
- Qualifies if `share = af/pop16 ≥ 0.01`, or `af ≥ 2000 and share ≥ 0.003`.
- `tier = "fortress"` if share ≥ 0.03, else `"garrison"`.
- `naval` = Σ TIER_WEIGHT over the NAVAL sites > Σ over the non-naval, non-`other` sites, with `TIER_WEIGHT {major:4, base:1, site:0}`.
- Output `{tier, armed_forces, share (4 dp), naval, installations (first 8 ids by tier then area), installation_count}`, sorted by share descending.

**National:**
- DMDC `us_total`. OLDCC totals.
- Veterans `Σ B21001_002` and resident armed forces `Σ B23025_006` over ACS 5-year counties, excluding `72` (PR).

**doc:** `{version:1, vintage{installations, personnel, spending, acs}, sources:[mirta, dmdc_personnel, oldcc_spending, acs_5yr], rule: CITY_RULE, rules:{tier, ranges, encampment, installations, names}, flagships, caveats, components, installations, ranges, states, national, cities}`.

Rule texts (rendered):
- TIER_RULE: "No per-installation headcount is published, so size comes from the MIRTA boundary and component: 'major' = an active-duty site (Army, Navy, Air Force incl. Space Force, Marine Corps, or other DoD) with a boundary of at least 100 km² (about 25,000 acres), or one of 28 flagship active-duty bases on small land picked by this project (fleet bases, air logistics complexes, headquarters posts such as Naval Station Norfolk; flagged curated); 'base' = any other active-duty site of at least 1 km², or a Guard or Reserve site of at least 10 km² (Guard and Reserve are never 'major'); 'site' = everything else. Parcels under 1 km² that share a hex and component with a larger installation are folded into the nearest one and listed as its parts; the Barry M. Goldwater Range's Air Force and Marine Corps halves are one installation."
- RANGE_RULE: "The 30 largest MIRTA boundaries in the lower 48 (by area, at least 400 km²; sites with several boundaries are summed), active or semi-active. Their cells are the hexes whose centre lies inside the boundary; a range that covers no hex centre is shown on the one hex holding its point. A hex is about 1,600 km², so small ranges are drawn larger than they are. A range's state is its installation's state (where the installation point lies), so a range that spills over a state line (Fort Bliss: TX headquarters, mostly New Mexico ground) is listed under the same state as its installation; the state holding most of its hexes is given too."
- CITY_RULE: "A metro gets an Encampment when (a) an active non-Guard MIRTA installation of tier 'major' or 'base' (not a small reserve centre or office) lies in one of its member counties, or one of the restricted ranges covers one of its hexes, and (b) residents in the armed forces (ACS 5-year B23025_006, by place of residence, summed over the member counties) are at least 1% of the population 16 and over, or at least 2,000 and at least 0.3%. Tier: 'fortress' at 3% or more, otherwise 'garrison'. 'naval' when the metro's qualifying Navy and Marine Corps installations outweigh its Army and Air Force ones, counting a 'major' installation as 4 and a 'base' as 1."
- installations: "MIRTA installation points in the lower 48 that are active, semi-active or in caretaker status (closed and excess sites are left out). A point just offshore is placed on the nearest US land hex. Large boundaries (200 km² or more) also list the hexes whose centre they cover. Each site is placed in the state where its point lies, which can differ from the state MIRTA files it under."
- names: RENAME_RULE (lists the 7 renames and the army.mil source URL).
- `caveats`: see military.py:148.

### 4.10 resources (resources.json)
**Thresholds:**
- `PLANT_MIN {hydro:250, coal:1000, gas:1500, pumped_storage:1000}` MW per single plant.
- `CLUSTER_MIN {wind:500, solar:500, battery:400, geothermal:100}` MW summed per hex.
- `COAL_MINE_MIN = 2,000,000` short tons a year. `METAL_MIN_EMPLOYEES = 100`.
- `STRATEGIC = {rare_earths, uranium, lithium}` with `STRATEGIC_MIN_EMPLOYEES = 10`.
- `OFFSHORE_RINGS = 3`; other sites snap within 1 ring. `LATTICE = 2`.

**Power plants:**
- Each plant is placed with `rings=3` if offshore, else 1. Unplaceable plants are skipped.
- `fuel = "nuclear"` if the plant has any nuclear capacity. Otherwise it is the **first fuel in MW-descending order** that is in PLANT_MIN and meets its threshold.
- The single key is `(type (coal→coal_plant, gas→gas_plant, else the fuel), cell, name minus " (XX)")`. This merges Hoover Dam (AZ) and (NV).
- Single value = Σ the plants' **total** MW. x, y = MW-weighted mean. `detail = "<n> reactor(s)|generator(s>, online Y0–Y1, <operator>, <states>; also <other fuels MW>; <idle> MW out of service"`.
- **Clusters**: for every `cat ∈ CLUSTER_MIN ∩ plant fuels`, the plant joins `clusters[(cat, cell)]`. The cluster value is Σ that technology's MW. Clusters below the threshold are dropped.
  - Name: `_cluster_name` = the two-word prefix (at least one word not in `GENERIC`) holding the most MW, used if it covers ≥ 2 plants and ≥ 40% of the MW. Otherwise `"<lead> (+n)"`.
  - The detail mentions offshore placement and hybrid MW.

**Coal mines:** EIA tons ≥ 2 million, joined to MSHA coordinates by msha_id (a missing id is listed as a warning). Value = tons.

**Metal mines:**
- `status=="Active"`. Strategic commodities need employees ≥ 10 (mills allowed). Others need `type ≠ "Facility"` and employees ≥ 100.
- Grouped by `(commodity, cell)`. Value = Σ employees. The name and position are those of the biggest mine.

**Shale plays:**
- `PLAYS` in priority order (first match names the hex):
  - oil: (Williston, Bakken), (Williston, Three Forks), (Permian, Wolfcamp - Midland), (Permian, Spraberry), (Permian, Wolfcamp), (Permian, Bone Spring), (Permian, *any*), (Western Gulf, Eagle Ford), (Denver Basin, Niobrara), (Powder River, Niobrara), (Powder River, Niobrara- Mowry).
  - gas: (Appalachian, Marcellus), (Appalachian, Utica), (TX-LA-MS Salt Basin, Haynesville-Bossier), (Ft. Worth, Barnett), (Arkoma, Fayetteville), (Arkoma, Woodford-Caney), (Anadarko, Woodford), (Ardmore, Woodford), (Uinta, Mancos).
- `in_cell[cell]` = the indexes of plays whose outline contains the centre of a **US land** cell. `cells_of[first play]` = the cells that play names.
- `keep` = the lattice cells: odd-r → axial `q = col − (row − (row&1))//2`, with `q % 2 == 0 and row % 2 == 0`.
- Each play with no kept cell gets one icon:
  - `free` = its cells with no neighbour in `keep`.
  - If there is no free cell and some kept cell already lists the play, it gets no icon.
  - Otherwise add the cell of `free or cells` nearest the play's centroid.
- Item: `name "<play> play"`, value = `round(area_km2)`, `detail "<Basin label>; <lithology lower>, <age>[; also over the X, Y play(s)]"`.

**Finishing:**
- Items are sorted by `(RANK[type], −value)`.
- `_settle` rounds x, y to 1 dp, and moves a point to its cell centre if `cell_at(x,y) ≠ cell`.
- `locate` sets `state` = the source's filed state (abbr or full name) if it is a mapped state, else the owner abbr. `cbsa` = the cities.json id of the CBSA containing `county[cell]`.
- `summary = {note, national:{type:{count, value, unit}}, states:{abbr:{…}}}`. The value is a rounded sum, and **null for oil and gas** (NOT_ADDITIVE).
- `types` lists only the types present, in rank order.

| rank | id | name | category | emoji | colour | unit | source | threshold |
|---|---|---|---|---|---|---|---|---|
| 0 | nuclear | Nuclear plant | energy | ☢️ | #e8d44d | MW | eia_860m | any reactor in service |
| 1 | hydro | Hydroelectric dam | energy | 💧 | #3fa7d6 | MW | eia_860m | ≥ 250 MW |
| 2 | coal_mine | Coal mine | mineral | ⛏️ | #4a4038 | short tons/yr | eia_coal | ≥ 2 M tons |
| 3 | gold | Gold mine | mineral | 🥇 | #d4af37 | employees | msha_mines | ≥ 100 emp, not Facility |
| 4 | copper | Copper mine | mineral | 🥉 | #b87333 | employees | msha_mines | same |
| 5 | iron | Iron mine | mineral | ⛓️ | #8a4b2a | employees | msha_mines | same |
| 6 | silver | Silver mine | mineral | 🥈 | #b8c0c8 | employees | msha_mines | same |
| 7 | platinum | Platinum-group mine | mineral | 💍 | #9fb4c7 | employees | msha_mines | same |
| 8 | molybdenum | Molybdenum mine | mineral | 🔩 | #6f7f8f | employees | msha_mines | same |
| 9 | lead_zinc | Lead-zinc mine | mineral | 🪨 | #7d8a99 | employees | msha_mines | same |
| 10 | rare_earths | Rare-earth mine | mineral | 🧲 | #b05fc7 | employees | msha_mines | ≥ 10 emp, mills OK |
| 11 | uranium | Uranium mine/mill | mineral | ⚛️ | #6fcf3f | employees | msha_mines | ≥ 10 emp |
| 12 | lithium | Lithium mine | mineral | 🧪 | #c7e3f0 | employees | msha_mines | ≥ 10 emp |
| 13 | coal_plant | Coal power plant | energy | 🏭 | #5a5a5a | MW | eia_860m | ≥ 1000 MW coal |
| 14 | gas_plant | Gas power plant | energy | ⚡ | #f08a24 | MW | eia_860m | ≥ 1500 MW gas |
| 15 | geothermal | Geothermal field | energy | ♨️ | #d9534f | MW | eia_860m | ≥ 100 MW per hex |
| 16 | pumped_storage | Pumped-storage hydro | energy | 🔄 | #2f7fb8 | MW | eia_860m | ≥ 1000 MW |
| 17 | wind | Wind farms | energy | 🌬️ | #9fd8cb | MW | eia_860m | ≥ 500 MW per hex |
| 18 | solar | Solar farms | energy | ☀️ | #ffc93c | MW | eia_860m | ≥ 500 MW per hex |
| 19 | battery | Battery storage | energy | 🔋 | #7bc96f | MW | eia_860m | ≥ 400 MW per hex |
| 20 | oil | Oil (shale play) | energy | 🛢️ | #3a2f2a | km² play area | eia_shale_plays | lattice |
| 21 | gas | Natural gas (shale play) | energy | 🔥 | #8fb3c9 | km² play area | eia_shale_plays | lattice |

Every type carries `icon = "r-<id>"`. Description strings are composed in resources.py:71–124 from `IN_SERVICE`, `ONE_ICON`, `CLUSTER` and `THINNED`. Deployed counts: wind 97, coal_plant 70, solar 66, hydro 56, nuclear 54, coal_mine 53, gas 48, battery 41, oil 38, gas_plant 35, gold 15, copper 13, pumped_storage 10, lead_zinc 5, geothermal 5, iron 3, molybdenum 3, silver 2, uranium 2, platinum 1, rare_earths 1. There are no lithium items, so `types` omits lithium.

### 4.11 states (states.json): a list in world order (sorted by name; 48 states + DC)
- `{fips, abbr, name, …economy(acs_1yr "0400000US"+fips, gdp_profile(bea.states[fips])), growth: Growth.state, growth_years, ranks, label: label_anchor (§2.10), land, energy}`.
- State GDP uses exact identities only, with no apportioning.
- `ranks[y]`: stable sort by `−yield` over the states with a non-null yield, in world order. Null otherwise.
- `land` = `{forest, crop, pasture, grass, shrub, wetland, developed}`, each the mean `pct` over the state's cells with `cover ≠ 0`, ÷100, at 3 dp. Null if there are no such cells.
- `energy` is read from **resources.json**:
  - MW types = the types with `unit=="MW"`. Per item state: `by_type` = Σ value (rounded), `sites` = the count, `total` = Σ by_type, `unit "MW"`, `note`.
  - States without a mapped site get the `""` default row (all zeros).
  - ENERGY_NOTE: "Only the power plants and wind/solar/battery clusters mapped as resources, each above its type's size threshold (e.g. gas plants of 1,500 MW or more), are counted: this is not the state's total generating capacity."

### 4.12 trade (trade.json)
**Constants:** `TOP_N=40, MIN_KM=250, PARTNERS=5, OFF_MAP={"02","15"}`.
- Path costs per hex step `STEP_COST {interstate:1.0, major:1.4, rail:1.8, land:4.0, water:10.0}`.
- Modes: `truck "Truck", rail "Rail", water "Water", air "Air (incl. truck-air)", multiple "Multiple modes and mail", pipeline "Pipeline", other "Other and unknown"`.

**Zones (`build_zones`):**
- FAF parts outside AK and HI are grouped by `cfsma`. `99999` becomes the singleton `rest-<faf>`.
- Zone `id` = the first FAF code in the group.
- Metro counties = the union of the members' counties. Rest-of-state counties = the **map counties of that state** minus every metro-zone county in it.
- Name: rest-of-state uses `"Rest of …"` (from "Remainder of"). A metro uses `delineation_title`; a single-part zone uses its CFS name.
- Each cities.json city, in population order, joins the zone holding most of its member counties. Ties go to the larger zone id.
- `anchor` = the biggest city's `{cell, x, y, city}`. Otherwise it is the cell (among cells whose `county` is in the zone) nearest the mean of those cells' centres. Otherwise None.
- `short` = the first city's name, else the FAF SHORTNAME (metro), or the name (rest).
- `counties` = a count.

**Aggregation:**
- Pairs with both parts mapped and different merged zones are counted.
- **Partners** get every pair, in both directions.
- **Routes** get only pairs whose two **parts' states differ**. The key is `(min, max)` of the zone ids, and modes `[value, tons, tmiles]` and SCTG values are summed.

**Candidates:**
- Both zones are anchored and **share no state**.
- `dist` = the Euclidean distance between the anchors' x, y and must be ≥ 250 km. A city anchor uses the city's true x, y; a rest-of-state anchor uses its cell centre. `value = Σ mode values > 0`.
- Sorted by `(−value, a, b)`. The top 40 are kept, with rank 1..40.

**Each route:**
- `{a, b, rank, value_musd (1 dp), tons_k, tmiles_m, modes {id: share 4 dp, 0.0 if absent}, top_mode, top_commodity (SCTG2 code with max value), dist_km, path}`.
- `path` = `shortest_path`:
  - Dijkstra with an A* heuristic `dist/(√3 r)·1.0`.
  - A step costs the link cost from `road_graph`: rail links are 1.8, then each road link takes `min(existing, interstate 1.0 or major 1.4)`. With no link the step costs 4.0 onto US land (`owner ≥ 0`), else 10.0.

**Per zone:**
- `partners` = the top 5 `[other, value (1 dp), top mode]`.
- `totals_musd {within (Σ FAF within + internal flows between merged parts), other_zones, import, export}`.

**doc:** `{version:1, vintage, year, sources:["faf5"], rule, path_note, units, modes, commodities (only the codes used), national_musd {domestic = Σ(within+out) over ALL FAF zones (including AK/HI), import, export}, zones (sorted by id), routes}`.
- RULE: "The 40 largest domestic freight flows by value between FAF zones in different states (no state in common), counting only shipments that cross a state line, between zones whose anchors are at least 250 km apart. The parts of one metro area split by a state line (e.g. New York-Newark in NY, NJ, CT and PA) are merged into one zone. Both directions are summed. Values are FAF model estimates for the year, in million current dollars and thousand short tons."
- PATH_NOTE: "FAF gives a shipment's start and end zones, not its route: any line drawn between the two anchor cities is a drawing aid, not the way the goods travel."
- Deployed: 115 zones and 40 routes, FAF year 2024.

### 4.13 wonders (wonders.json)
**Constants:** `N_PARKS=15, N_UNITS=5, N_UNIVERSITIES=20, PER_METRO=2`. Placement uses `military.Locator` and `_place(lon, lat, rings=2, filed, county)`:
1. `x, y, cell = loc.place`. An off-map point returns None.
2. `filed` is kept only if it is a mapped abbr.
3. The county is the given one (IPEDS) if it is on the map. Otherwise it is `_county_in`: the county at the point, or, if it lies outside the filed state, a search for a county of the filed state at offsets r ∈ (1, 2, 4, 8) km in 8 directions.
4. If the county's state differs from `filed`, `filed` is dropped.
5. `state = state_of(county, cell, filed)`, which must be mapped.
6. `x, y` are settled. The result is `{x, y, cell, county, cbsa, state}`.

**Parks:**
- Kept: units in `nps_boundaries` with visits > 0.
- `MALL` codes (LINC, VIVE, WWII, KOWA, MLKM, FDRM, JEFM, WAMO) are merged into one `MALL` unit: name "National Mall and Memorial Parks", park "National Mall", type "National Memorial", the mean lon/lat of the memorials, state DC, ranked by the **max** memorial visits, and with `metrics.memorials` + `visits_of`.
- LINEAR types are dropped: Parkway, National Scenic Trail, National Trails System, National Wild & Scenic River, National River, National Recreational River, National Scenic River.
- Type `National Park` competes in `national_park` (top 15). Everything else competes in `park_unit` (top 5). The rank counts only placed units.
- `kind = KIND_OVERRIDE {JEFF:monument, MALL:monument}` or `UNIT_KIND`: NRA→recreation; Seashore and Lakeshore→coastal; Memorial, Historical Park, Historic Site, Battlefield, Military Park→monument. Everything else is `natural`.
- `cells` = covered cells of the boundary rings, or null.
- `short = park or name`.

**Universities:**
- HERD is in rd_usd-descending order. A university needs an IPEDS match by unitid with `research==1`, a latitude and `rd_usd`.
- Per-metro cap: at most 2 for `pos.cbsa or ipeds.cbsa`.
- `metrics {rd_usd, federal_usd, year, enrollment, enrollment_year, r1:true, med_school, reported_as?}`.
- `short` = `SHORT[unitid]` (31 hand labels, e.g. 166683 "MIT"). Otherwise the name minus "-Main Campus", with "University of California-" → "UC ", and "-" → " ".

**Landmarks** (curated, alphabetical, rank 1..n, each skipped if its id is already taken):
- nps STLI Statue of Liberty, INDE Independence Hall, MORU Mount Rushmore, WRBR Wright Brothers National Memorial, GOSP Golden Spike.
- nhl 66000808 The Alamo, 66000899 Cahokia Mounds, 66000496 Taos Pueblo, 84003872 Cape Canaveral launch complexes, 66000377 French Quarter (Vieux Carré), 66000826 Monticello, 87002652 Wrigley Field.
- `DESIGNATED_FILL {87002652: 2020 + note}`. `PLACE_OVERRIDE {"nps-STLI": ("NY","36061", reason)}`.
- `short = name.split(" (")[0]`. `listed_as` = the source name.

**Wonder record:** `{id ("nps-CODE" | "univ-UNITID" | "nhl-REF"), name, short, kind, rule, rank, metrics, x, y, cell, county, cbsa, state, cells, curated}`.

**doc:** `{version:1, vintage{parks, boundaries, universities, landmarks}, sources, rules[4], national{park_visits, park_visits_year, r1_universities}, wonders}`. Deployed: 15 + 5 + 20 + 12 = 52.

Rule texts:
- national_park: "The 15 lower-48 National Parks with the most recreation visits in {visits_year} (NPS Visitor Use Statistics). Ranked only against other National Parks, because each unit type counts visits differently. Each park is drawn by its NPS unit type, so the Gateway Arch counts as a monument." (`kind: natural`, `kinds: [natural, recreation, coastal, monument]`)
- park_unit: "The 5 most-visited other lower-48 park units in {visits_year} (recreation areas, seashores, monuments, memorials ...). Parkways, trails and rivers are left out because their counts are mostly through-traffic. The National Mall memorials count the same visitors at each memorial, so they are merged into one 'National Mall' wonder ranked by its most-visited memorial, never by their sum. Each is drawn by its NPS unit type: recreation areas, seashores and lakeshores, and monuments and memorials are not called natural wonders."
- research_university: "The 20 universities with the most research and development spending in fiscal {herd_year} (NSF HERD, all sources) among those with the R1 Carnegie research designation (IPEDS {ipeds_year}), at most 2 per metro. R&D totals include medical schools; a few universities report together with their medical centre."
- landmark (`curated: true`): "Hand-picked by this project, not ranked by any data: 12 widely recognised National Historic Landmarks and NPS sites, at most one per metro, spread across regions and themes. Listed alphabetically; positions from the NPS National Register GIS layer or the NPS unit centre point. No landmark repeats a site that a park rule already picked."

### 4.14 catalog (sources.json, RUN_LAST)
- For each source in id order: `{...SourceInfo, vintage, files:[{file, url, retrieved, sha256, bytes}]}`.
- `files` = the interim's `"files"`, intersected with the manifest. If the interim did not record files, every manifest entry is cited.
- Used files missing from the manifest are printed as a warning.

---

## 5. check.py
`uv run python -m pipeline check` returns exit code 1 if any line is FAIL. `all` also exits 1 on FAIL. WARN and NOTE never fail a run.

**Constants:** `CONSERVATION_TOLERANCE=0.005`, `LENS_NULL_WARN=0.05`, `GROWTH_MAX=0.25`, `PEERS=5`.
- `REQUIRED` = world, cities, states, nation, lenses and sources json (a missing one is a FAIL). `OPTIONAL` = resources and counties (missing is a NOTE).
- Allowed values: `LENS_FORMATS {int, usd, pct, float, minutes, years, category}`, `LENS_SCALES {log, linear}`, `HIGHER_IS {good, bad, neutral}`, `RESOURCE_CATEGORIES {energy, mineral, agri}`.
- Colour regex `^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?([0-9a-fA-F]{2})?$`.

**Part 1: contracts (FAIL unless noted):**
- **world**:
  - `version == 2`. The grid has positive radius, cols and rows. All keys are present.
  - Cell arrays have length cols×rows. `owner ∈ [−2, nStates−1]`, `county ∈ [−1, nCounties−1]`, `elev` int, `elev_max ∈ [0, 9000]`, `water ∈ [0,3]`, `relief ∈ [0,3]`, `cover ∈ [0,11]`, `pct.* ∈ [0,100]`.
  - Water cells must have `relief == 0` and `elev ≤ 0`. Σpct > 107 FAILs. Non-US cells with non-zero pct FAIL.
  - Table ids: water and relief must be 0..3 with names. Cover ids and keys must equal `COVER_KEYS`, and each non-zero id needs a colour.
  - Rivers need `name`, an int `rank` and an even `pts` list of length ≥ 4.
  - **WARN** if owner and water disagree: a land owner with `water > 0`, or water with `water == 0`.
- **sources**: every entry has the keys and `files[]` entries with `file/url/retrieved/sha256/bytes`, and ids are unique. **WARN** for a source with no files.
- **nation**:
  - Keys, a string vintage, an int year, and `gdp_vintage` a string or null.
  - Each yield has `key, icon, emoji, label, color, unit ∈ {workers, usd}` and a hex colour.
  - `industries` is `{str: str}`. `nation` has `ECON_KEYS`.
- **econ shape** (cities, states, nation):
  - Numeric fields are numbers or null. `yields` has exactly the nation's keys.
  - `jobs` values are number|null. `unemployment` and `rent_burden` are in [0,1].
  - `|growth| ≤ 0.25`. `growth_years` is null or `[a<b]` ints. Growth without growth_years is a FAIL.
- **cities**:
  - Non-empty, all keys present, unique ids, ids are 5-digit strings, populations positive and **sorted descending**.
  - `cell` in range. `states` ⊆ world abbrs. `metro` and `capital` are bools.
  - The footprint is a non-empty sorted distinct list that includes `cell`, all US land.
  - `counties` are 5-digit strings. `pop_series` is null or `{4-digit year: positive|null}`.
  - `peers`: `min(5, N−1)` distinct other ids.
  - `ranks` has exactly `[population, gdp, gdp_per_capita, growth] + yields`. Per key, ranks are null exactly where the value is null, the non-null ranks are a permutation of 1..N, and they are monotone in the value (relative tolerance 1e-9).
  - **WARN** unless exactly one `capital`.
  - It stops after 20 FAILs.
- **states**:
  - Same fips order as world.
  - `ranks` = `{yield: 1..len(states)}` with permutation and order checks.
  - `label` is null or `{x, y, angle, size}` numbers.
  - `land` is null or the 7 keys in [0,1] with Σ ≤ 1.07.
  - `energy`: `unit=="MW"`, a non-empty note, `by_type` and `sites` with the same keys, `total = Σ by_type ± 1`, and MW > 0 exactly where sites > 0.
- **lenses**:
  - Group ids and names. Unique lens ids. All keys present (`id, group, name, icon, emoji, unit, format, scale, domain, ramp, higher_is, source, description, values`).
  - Enumerations are valid. `domain` is `[lo < hi]`, with lo > 0 on a log scale. `ramp` has ≥ 2 hex colours. `note` is str|null.
  - Categorical lenses need `categories` (≥ 2, each with `{id, name, color}`), the ramp equal to the category colours in order, `linear`, and `domain [0, n−1]`.
  - `categories` on a non-categorical lens is a FAIL.
  - `values` has length n, number|null, and is **null on non-US cells**. `pct` values are in [0,1]. Categorical values are ints in [0, n).
  - **WARN** if a source is not in sources.json.
- **resources**:
  - Type keys are present. Category in RESOURCE_CATEGORIES and a hex colour.
  - Items have `type, name, x, y, cell, value, detail, state, cbsa`. The state is a world abbr. `cbsa` is a cities id.
  - The summary is recomputed from the items: counts, units and value sums within ±1, oil and gas values null. National has exactly the present types, and states exactly the states that have items.
  - **WARN** if a source is not in sources.json, and for items outside the map rectangle.
- **counties**:
  - Fields with keys `key, label, format, unit, higher_is, source, description`. `fields[].key == columns`. Formats in LENS_FORMATS − {category} ∪ {text, km2}.
  - Required columns: `geoid, name, state, population, land_km2, density, cbsa`.
  - Row lengths match. Text columns are strings. pct in [0,1]. population, land and density ≥ 0. geoid is 5 digits. `cbsa` is in cities.
  - Rows are in world county order.
- **growth** (cross-file):
  - There is exactly one `growth_years` window across nation, states and cities, and it ends at nation.json `year`.
  - The nation and every state must have a non-null growth whenever the window is set.

**Part 2: data quality:**
- **Density conservation**: Σ over US cells of `density × hex_area × (county samples ≥ 0)/7`, compared with Σ ACS county population over map counties (CONUS only). **WARN** if `|ratio−1| > 0.5%`.
- **Lens nulls**: **WARN** for each lens where more than 5% of US cells are null.
- **County coverage**: counties with ACS population that no sample hits (and that are not a hex's county).
  - NOTE if the density ratio is within `min(0.5%, share/2)` of 1, else **WARN**.
  - Then each unsampled county's Gazetteer point is checked for US land, with the same NOTE/WARN logic.
- **Cities**: **WARN** for cities on non-land cells, and for cells holding more than one city.
- **Null and zero yields** for cities and states:
  - Nulls are a NOTE.
  - A yield of 0 is a **WARN**, unless the ACS 1-year interim recomputes to 0 for that city, in which case it is a NOTE.
- **Growth**: a NOTE with the count and range.
- **Rivers**: **WARN** for any vertex outside the map or any river entirely outside it.

**Part 3: builder checks** (`check(web_dir)` in each build module). Each returns `[(level, msg)]` and is prefixed with the module name. A check that raises becomes a FAIL with the error. A malformed item or unknown level is a FAIL.

| module | FAIL on | WARN on |
|---|---|---|
| citizens | Missing keys. `version ≠ 1`. `figures ≠ {20,10,10}`. Group keys differ from the contract. Missing label or lines. City ids ≠ cities.json ids. Per row: category keys mismatch, negative or null counts, `|Σcounts − total| > max(2, 0.1%)`, figures not covering every category or not summing to N. `reliable` not a bool. | Sources missing from sources.json |
| districts | Missing keys. `version ≠ 1`. Empty sources. Missing `rule.text`. Catalog ids ≠ `IDS`, or a catalog entry missing a key. City ids ≠ cities.json. `emp ≤ 0`. More than 5 districts. Unknown district id. A district without jobs. `lower_bound ≠ (suppressed > 0)`. A top NAICS not in `industries`. An IPEDS badge that is not a withheld campus. A QCEW badge naming none of the city's districts. Districts without a badge. | Sources missing from sources.json |
| disasters | Missing keys. Column list ≠ the types. Rows not in world county order. Malformed row, or types not summing to total. A state's by_type not summing. `recent` not newest first. NOAA states or by_year missing. by_year events ≠ national events. | (size ≥ 600 kB is a NOTE) |
| infrastructure | Missing keys. `version ≠ 1`. A link that is not `[a<b]`, not neighbours, has no US-land end, or has a bad class. Duplicate links. A non-string route name. A site cell that is not US land. A non-numeric value. x, y further than `(2+1)·r·2` from the cell. Unknown county or cbsa. Duplicate ids. | Sources missing from sources.json. File > 300 kB. |
| lenses | A community lens without a `note` (except veterans). Faith domain ≠ [0,100]. | – |
| military | `version ≠ 1`. Sources missing. `rule` missing. Components missing. Duplicate or missing ids. Unknown component. Bad status, tier or joint. `area ≤ 0`. Bad cells or cell/x/y. Unknown county or cbsa. Ranges without area or cells, or with an unknown installation. Personnel values not ints ≥ 0. `spending.total < 0`. `pct_gdp ∉ [0,1]`. Unknown top county. A city not in cities.json, with a bad tier or share, or an unknown installation. Up to 12 problems are listed. | File > 300 kB |
| trade | Missing keys. `version ≠ 1`. Zone missing keys, a bad kind, an anchor cell that is not US land, unknown cities, or duplicate ids. Route with an unknown zone, a negative value, tons or distance, a non-positive value, an unknown mode, mode shares off 1 by more than 0.01, an unnamed commodity, a path that does not join the anchors or steps between non-neighbours. Ranks not 1..N. Not sorted by value. Duplicate pairs. | No routes. File > 300 kB. |
| wonders | `version ≠ 1`. Empty sources. Rules malformed. Missing or duplicate id. Kind not allowed by its rule. Rank < 1. Name or short missing. Metrics not an object. Bad cell/x/y, or cells not US land. Unknown county or cbsa. `curated` ≠ the rule's flag. Visits, rd, federal or enrollment ≤ 0. Duplicate ranks within a rule. | File > 300 kB. Wonder count not within 30–60. |

---

## 6. Theme coupling

### 6.1 Pure plumbing: reuse as-is
- `core/fetch.py`, `core/store.py`, `core/source.py`, `core/paths.py`: caching, manifest, retries, offline, atomic writes.
- `core/hexgrid.py`, and its JS twin plus the golden fixture: grid maths, with r a parameter.
- `core/geo.py`: `MapProjection`, `Shape`, `ShapeIndex`, `ring_contains`, the KML and GeoJSON readers, `bbox_intersects`. Albers is parameterised, but its defaults are US (§6.2).
- `sources/__init__.py` and `build/__init__.py` discovery. `__main__.py` CLI and staleness. `catalog.py`. `package.py` (only `NAME="usaciv"` changes).
- `sources/_resource_util.py`: xlsx reader, `download_checked`, `num`. `mirta.py` geometry helpers `_dp`, `simplify_rings`, `layer_edit_date`. `polygon_area_km2` uses US Albers (§6.2).
- Algorithms that carry no theme:
  - world.py: `simplify`, `clip_segment`, `clip_polyline`, `land_runs`, `join_lines`, `hex_lattice`, `majority`, the 7-sample ownership, sliver fix, county sampling, relief statistics.
  - `states.label_anchor`.
  - cities `ring_search`, `nearest_land`, `free_cell`, `footprints`, `add_ranks`.
  - citizens `largest_remainder`, `specialists`.
  - lenses `nice`, `percentile_domain`, `_spread`, the population-weighting scheme and the density formula.
  - districts `Metrics`, `lq`, `excess`, `evaluate`, `badge_district` (its catalog is data).
  - trade `shortest_path`, `road_graph`. infrastructure `hex_walk`, `sample_cells`, `straighten`, `links_of`.
  - resources `_on_lattice`, the shale-thinning algorithm, `_settle`, `summarize`.
  - military `_fold`, `covered_cells`, `Locator`.
  - yields `fill_suppressed` and `_exact` (generic given an identity table).
  - growth `Growth` (generic given a series).
- check.py framework: `Report`, `need_keys`, `check_cells`, the builder-check discovery, `run`.

### 6.2 Rewrite or re-parameterise for a new country

**Projection, extent and grid:**
- `core/geo.py:23` `Albers(lat1=29.5, lat2=45.5, lat0=37.5, lon0=-96.0)` (CONUS USGS). `world.py:261` constructs `MapProjection` without arguments, so these defaults are used. For India, pick parallels near 12°N and 28°N, a central meridian near 80–82°E and an origin near 22–24°N, and pass them through.
- `core/geo.py:51` `AlbersEllipsoid` = EPSG:5070, used only for NLCD. A new land-cover raster needs its own CRS forward transform (e.g. EPSG:4326 → index directly).
- `mirta.py:29` `_ALBERS = Albers()` for polygon areas (used by MIRTA and NPS).
- `world.py:19-21`: `HEX_RADIUS_KM=25.0`, `MARGIN_KM=200.0`, `CONUS_EXCLUDE={"02","15","60","66","69","72","78"}` (AK, HI, territories). The same set appears in `check.py:37`.
- `etopo.py:8` window `LAT (22,56)`, `LON (−131,−60)`. `natural_earth.py:7` `BBOX=(−132,20,−60,56)`. `natural_earth.py:39` excludes `ADM0_A3=="USA"`. `natural_earth.py:96` roads `sov_a3=="USA"`.
- `world.py:62-93`: the NLCD class codes in `COVER`, `GROUPS`, `FOREST_ID`, `PCT` and the urban rule (codes 22–24). The cover **ids** are fixed by the contract, but the source codes map from NLCD. `COVER_NOTE` (world.py:75) names NLCD 2021. `nlcd.py` is entirely US (an MRLC WCS URL, a `LEGEND` with one character per code).
- `world.py:31-45` water, relief and cover rule and note strings mention Census, Natural Earth and the Chesapeake.

**Administrative hierarchy (state → county → metro):**
- `census_boundaries.py` (state and county KML, `STATEFP/STUSPS/NAME/GEOID/NAMELSAD`). `census_gazetteer.py` (CBSA, county and place points, ALAND, `CBSA_TYPE`, `USPS`).
- The FIPS conventions are baked in everywhere:
  - The county GEOID is a 5-digit state(2)+county(3) and `geoid[:2]` is the state: `counties.py:168`, `lenses.py:246`, `military.py:535`, `trade.py:62-70`, `check.py:357, 673, 998`.
  - City ids are 5-digit CBSA codes: `check.py:309`.
- `cbsa_delineation.py` (OMB list1/list2 xlsx). `cities.py:28-49` (`NON_CONUS`, `CAPITAL_CBSA="47900"`, `DISPLAY_NAME`, `HYPHENATED`, `PLACE_SUFFIX`, `parse_cbsa_name` assumes `"A-B-C, ST1-ST2 Metro Area"`). `cities.py:202` slices `k[9:]` off `0500000US`.
- The capital: `cities.py:29,254`, and `check.py:317-319` WARNs unless exactly one capital (the message says "Washington"). `districts.py:304-307` uses "Capital city"/"Seat of government". `districts.py:273-285` `STATE_CAPITALS` (48 capitals + Barre).
- DC is treated as a state with no hexes (`label=None`). The `check.py:1014` message assumes it.
- Connecticut planning regions: `openfema.py:9-10, 33-34, 115-125` (CT crosswalk, must have 8 counties), `disasters.py:49-55, 61, 82`, and the text in `lenses.py:346-348, 433, 480`, `counties.py`, and `usrc_2020` description ("Connecticut not shown").
- FEMA `RENAMED` county codes: `openfema.py:37`. BEA combination areas: `yields.py:263-284` (Virginia independent cities, `" city"` suffix rule, Maui+Kalawao).

**Statistics tables (all Census, BEA or BLS codes):**
- `acs.py:20-28`: summary-file URL, GEO_ID prefixes `0100000US`, `0400000US`, `310M600US`, `310M700US`, `0500000US`, the `MISSING` sentinels, and the table lists at `acs.py:124-133` and `155-170`.
- `yields.py:14-36`: C24030 line numbers, `FEMALE_OFFSET=27`. `yields.py:41-65`: BEA CAGDP2 line codes. `yields.py:67-122`: YIELDS industries and descriptions. `yields.py:149-168`: ACS codes in `economy`. `yields.py:173-191`: the CAGDP2 identity tree.
- `lenses.py:68-177`: every ACS 5-year code (B19013, B25077, B17001, B01002, B05012, B15003, B28002, B08013/B08303, B25003, B27010). `lenses.py:225, 485`: `"0500000US"+geoid`. `lenses.py:485-496`: B21001.
- `counties.py:56-112`: field descriptions with ACS codes. `counties.py:123, 192` `0500000US`. `states.py:170` `"0400000US"+fips`. `cities.py:323` and `citizens.py:33` `0100000US`.
- `citizens.py:53-96`: C24010, B01001, C08301, C15003 and B05002 line numbers and the female offsets (+36, +24). Labels such as "Born a U.S. citizen abroad or in a territory".
- `growth.py:23-24` (`BASELINE_YEAR=2021`, cap 25%). `pep.py` (PEP URL patterns, SUMLEV/LSAD codes).
- `bea_gdp.py` (CAGDP2 zip, FIPS rules `00000`, `xx000`, `<90000`, suppression flags). `bls_qcew.py:37-88`: **NAICS 2022** codes and the QCEW ownership codes `OWNS=[1,2,3,5]`, plus county-FIPS rules.
- `districts.py:77-132`: the NAICS catalog and nicknames. `districts.py:3-9, 52-66`: rule text mentions BLS and IPEDS.

**Thematic layers whose sources are US-only** (replace the source, keep the builder skeleton):
- resources: `eia_860m.py` (fuel codes `FUEL`, status codes), `eia_coal.py`, `msha_mines.py` (SIC → commodity map, `lon > 0` sign fix), `eia_shale_plays.py`. In `resources.py:34-41` the thresholds are tuned to US scale. `resources.py:71-124` holds the descriptions. `resources.py:131-153` holds the `PLAYS` basin names.
- military: `mirta.py` (component codes), `dmdc.py` (column letters, header text), `oldcc.py` (sheet names, TLS workaround). `military.py:32-59` components. `military.py:64-81` FLAGSHIPS and ALIASES. `military.py:95-106` 2025 Army renames. `military.py:82-155` rule texts. `military.py:137` Encampment thresholds. B23025/B21001 in `military.py:499, 535-537`.
- wonders: `nps.py`, `nps_visits.py`, `nrhp_nhl.py`, `nsf_herd.py` (CROSSWALK of 9 US universities), `ipeds.py` (CARNEGIERSCH). In `wonders.py:26-83`: N values, `LINEAR`, `MALL`, `LANDMARKS`, `DESIGNATED_FILL`, `UNIT_KIND`, `KIND_OVERRIDE`, `PLACE_OVERRIDE` (Liberty Island), `SHORT` (31 labels), `UC`. `wonders.py:100-123` rule texts. `wonders.py:203` `"state":"DC"`.
- trade: `faf5.py` (FAF zones = CFS areas, CSA codes, `CODE_PATCH`, trade_type and mode codes, SCTG2). `trade.py:41` `OFF_MAP={"02","15"}`. `trade.py:47-51` rule mentions New York-Newark.
- infrastructure: `transport_hubs.py` (USACE layer and fields, FAA page and file patterns, NTAD airports, hub classes L/M/S/N). `infrastructure.py:37` `MAJOR_TYPES`. `infrastructure.py:161-169` Interstate and "US" route naming. `infrastructure.py:43` HUBS. `infrastructure.py:45-57` rules (the "10,000+ boardings" definition).
- disasters and hazard lenses: `openfema.py` (DR filter, the Biological exclusion), `noaa_billion.py` (fixed 1980–2024, US hazards). `disasters.py:19-36` FEMA incident types.
- faith and wellbeing: `usrc_2020.py` (ARDA column names, the LA sanity check `06037`), `cdc_places.py` (dataset id, measures, ≥ 3000 counties). `lenses.py:332-351` categories and notes.
- Sanity thresholds sized to the US: `cdc_places` ≥ 3000 counties, `usrc` ≥ 3000, `pep` ≥ 51 states and ≥ 900 CBSAs, `dmdc` and `oldcc` ≥ 50 states, `openfema` ≥ 1000 disasters, `noaa` ≥ 300 events. `wonders.check` expects 30–60 wonders. The eager size budgets are 300 kB.

**Text and labels** that say "US", "lower 48", "U.S.": the descriptions in every `SourceInfo`, the lens descriptions ("born outside the U.S."), `ENERGY_NOTE`, `SUMMARY_NOTE`, and the `USER_AGENT` string `fetch.py:34`.

---

## 7. Surprises, subtleties and bugs

1. **JS `Math.round` parity.**
   - `hexgrid.cell_at` uses `floor(v+0.5)`, which matches JS. Python's `round()` would place exact ties differently, so the fixture includes tie cases.
   - **But** `infrastructure.hex_walk` (infrastructure.py:92) uses Python `round()` with a `+1e-6` nudge. This is harmless because it runs only in Python, but it is a second rounding convention.
   - Elsewhere Python's banker's rounding leaks into data. Examples: `elev = round(m)`, the Disasters lens `int(round(v))` after rounding to 1 dp (2.5 → 2, 3.5 → 4), and NLCD pixel indices.
2. **The null-never-zero rule and its deliberate exceptions.**
   - None: ACS sentinels, BEA `(D)` and friends, QCEW `disclosure_code N`, a blank PLACES value, a blank USRC `TOTADH`. Growth outside the cap is None. A city row missing a table is None.
   - Real zeros:
     - QCEW: an ownership with no row is 0, and a missing industry row in a county adds 0.
     - FEMA `county_declarations` start every county at 0.
     - `states.energy` and the resources summary use zeros.
     - USRC: a blank tradition cell when the total is present is 0.
   - **World `pct` is 0 (not null) for no-data cells.** Consumers must gate on `cover != 0`; lenses.py and counties.py do.
   - The density lens has `format: "int"` but its values have 2 decimals.
3. **Staleness does not track `core/`.** `helper_files` follows only `level == 1` relative imports, i.e. sibling build modules. Editing `core/geo.py` or `core/hexgrid.py` does not make any builder stale, so run `build --force`.
4. **Latent off-grid start.** `nearest_land(grid, owner, max(cell, 0), …)` starts its ring search at **cell 0** (the top-left corner) when the point is off the grid (`cities.py:275`, `counties.py:168`, `lenses.py:246`). With the 200 km margin this never triggers for CONUS. A clone should search from the clamped nearest cell instead.
5. **Density conservation mismatch.** lenses.py uses `land = (#samples ≥ 0) or 1`, so a hex whose samples all miss counties counts 1/7 of its area. `check.quality_density` uses 0/7 for such a hex. This only matters when a hex has small-county population but no county samples; borrowing makes that rare.
6. **EIA clusters omit small plants.** `eia_860m.KEEP_MW=50` drops plants under 50 MW (except geothermal) **before** resources.py sums wind, solar and battery per hex. So "summed per hex" undercounts fields made of many small plants.
7. **MSHA status mismatch.** The interim keeps `{Active, Intermittent, New Mine, NonProducing}`, but resources.py requires `status == "Active"`.
8. **Unused ACS table.** acs_1yr fetches `b19025` (aggregate household income), but no builder reads it.
9. **The two ACS vintages drift.** acs_1yr and acs_5yr each discover their own newest year (deployed: 2025 and 2024). Discovery runs from `date.today().year`, so a fresh online run is not reproducible; `--offline` is.
10. **Curated, not enforced.**
    - The landmark rule says "at most one per metro", but the code does not enforce it.
    - FLAGSHIPS, LANDMARKS, SHORT, HYPHENATED, DISPLAY_NAME, CODE_PATCH, CROSSWALK and the renames are all hand curation.
    - `TIER_RULE` says "28 flagship" because `len(FLAGSHIPS)` is 28.
11. **First-match semantics.** `ShapeIndex.locate` returns the first shape in bucket order. Samples test lakes before states, so lake points inside a state count as wet. The sliver fix can hand a hex to FOREIGN. The county chosen for a hex prefers the owner state's county even when the centre lies in another state.
12. **Ranking stability.** City ranks and peers break ties by population order (a stable sort over the population-sorted list). State ranks break ties by world (alphabetical) order. The trade zone vote breaks ties by the *larger* zone id. Shale-play icons follow `PLAYS` priority.
13. **Trade national totals include AK and HI.** `national_musd` sums `zone_totals` over every FAF zone, but zones and routes exclude AK and HI. The rest-of-state counties in the faf5 interim are ignored; the builder recomputes them from map counties.
14. **GDP gaps.**
    - City GDP is null if any member county is missing from BEA (for example a county code BEA does not use).
    - State GDP uses only the exact identities, while metros also get apportioning by the national row.
    - `gdp_estimated` lists only metro industries that took an apportioned county value.
15. **Mixed geography vintages.** Gazetteer 2024, boundaries 2023, OMB delineation 2023, PEP vintage 2025 on 2023 delineations, NLCD 2021, USRC 2020 (old CT counties, hence CT is blank). growth.py guards CBSAs whose PEP member list differs from OMB.
16. **Placement differs by layer.**
    - Resources, ports and airports use the cell owner's state, except resources prefer the filed state when it is mapped.
    - Wonders prefer the publisher's state (with a jitter search for a county of that state).
    - Military uses the point's county state and keeps `state_filed`.
    - Every layer keeps the true x/y, but `_settle`/`Locator.settle` move a point to its cell centre when the rounded point falls outside its cell.
17. **NLCD pixel centres.** The affine `elt_0_2`/`elt_1_2` are pixel *centres*, so the pixel index is `round((e − x0)/dx)` with no half-pixel shift. `dy` is negative.
18. **Projection subtleties.** The map Albers is **spherical** (R = 6371.0088 km). Only NLCD uses ellipsoidal EPSG:5070 (with lat0 = 23, not 37.5). The map origin depends on the state ring vertices of the 2023 1:20M file.
19. **ETOPO subtleties.** A sample with alt < −100 is "sea floor" for land stats. The tidal test uses *all* samples. Water depth averages only the samples below 0 m.
20. **Offline subtleties.** `OpenFEMA.fetch` always downloads the CT crosswalk first, but that is a cached no-op. `eia_860m` and `eia_coal` return early whenever any cached file exists (unless `force`), so they never refresh without `--force`.
21. **Districts.** `Metrics.industry` treats a county with no row for a code as disclosed with 0 jobs. Only explicit `N` rows make a value a lower bound. The College-town badge is checked *before* the QCEW badge. `wet_cities` treats any river-crossed cell as wet, even if it is dry land.
22. **Disasters.** Statewide declarations count only in `fema.states`. FEMA may name a New England town several times under one county code; the set de-duplicates per disaster number.
23. **Tests to port**:
    - `tests/test_hexgrid.py` (production grid `HexGrid(25.0, 117, 90)`) and the golden fixture.
    - `test_gdp_fill.py`: identity recovery and the valley floor.
    - `test_fetch.py`: retries, truncation, HTML guard, prefix download.
    - `test_check.py`: a 3×2 synthetic dataset for check.
    - `test_districts.py`, `test_citizens.py`, `test_trade.py`, `test_military.py`, `test_wonders.py`, `test_infrastructure.py`, `test_county_lenses.py`, `test_growth.py`, `test_city_view.py`: pure-function unit tests on tiny inputs that pin the rules above.
