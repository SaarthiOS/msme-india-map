# India x MSME hex map: public data sources

> **What the build uses (2026-11-29, MSME only):** Udyam (district annexure and MSME Dashboard), ASUSE 2025, ODOP,
> SFURTI, the GI Registry and Census 2011 (household industry; population as the per-1,000 denominator), plus the base
> map (geoBoundaries / DataMeet, Natural Earth, ETOPO, MODIS land cover, GeoNames). This file is the research catalog of
> everything considered; sources here that are not MSME measures (GSDP, WRI power plants, OurAirports, UNESCO,
> NFHS-5 …) are not used. See [MSME_FOCUS_AUDIT.md](MSME_FOCUS_AUDIT.md).

Probe date: 2026-11-28. Every URL below was requested with `curl` from this machine unless marked "not probed".
The probe column shows `HTTP status | content type | total size`. 206 means the server answered a byte-range request,
so the size is the full file size from `Content-Range`. `000` means no answer within 25-45 s.
Test downloads are in `scratchpad/india-probe/` (untrusted, nothing from them was executed).

Status key:
- **GREEN**: direct file or open API, no key, no login, scriptable today.
- **AMBER**: free key, login, form, CAPTCHA/WAF, a manual step, an unclear licence, or a host that did not answer today.
- **RED**: not published, paywalled, or not usable for this map.

Two cross-cutting findings:
1. **Much of the MSME data is published only as PDF.** Udyam by district, ODOP, ASUSE districts, SEZ, GI, AAI and port traffic all come as PDFs. A stdlib-only pipeline cannot parse PDF tables reliably. The practical choice is a one-time `pdftotext -layout` (poppler) extraction, with the extracted CSV and the PDF's sha256 committed as the cached raw input. The alternative is a small PDF text extractor built on zlib.
2. **Some Indian government hosts timed out from here:** dcmsme.gov.in, iilb.gov.in, ipa.nic.in, niryat.gov.in and eparlib.sansad.in. Other hosts on the same networks answered, so these hosts probably filter by IP or region. Retest them from an Indian IP before you mark them dead. `coastwatch.pfeg.noaa.gov` (ERDDAP) also timed out on 5 tries today. That looks like an outage, not a block.

---

## Prior art: three community India ports of usaciv

I read the READMEs, `SOURCES.md` and the pipeline source modules through `gh api`. **None of the three is MSME-themed.** The three repo trees have no file or path matching msme/udyam/odop. The one near miss is a stub in india-civ, `data/meta/industrial_clusters.md`, which reads "Not built. No dataset written". It lists SEZ PDF URLs and says "MSME cluster list: not searched".

| Repo | Scope | Boundaries (official outline?) | Land cover | District population | Reusable for us |
|---|---|---|---|---|---|
| **0xAnto/india-civ** (MIT, live at 0xanto.github.io/india-civ) | 9,197 hexes of 20 km, ~720 districts, 75 lenses, 112 cities | DataMeet `Country/india-soi.geojson` and `States/Admin2` (Survey of India outline). It uses DataMeet `Country/disputed/*` to hatch PoK, Gilgit-Baltistan and Aksai Chin as "no statistics", and udit-001 for ~2020 districts. | MODIS MCD12Q1 IGBP 2023 via **NASA GIBS WMTS PNG tiles** (no Earthdata login) | Census 2011 from a **GitHub mirror** (`nishusharma1608/India-Census-2011-Analysis`), checked against the 1,210,854,977 national total | Its `SOURCES.md` has a "not reached" log. It found that **RBI rbidocs XLSX/PDF tables return a CAPTCHA/WAF page**. It uses the MoSPI NAS API (`api.mospi.gov.in/api/nas/getNASData`), AWS Terrarium elevation tiles, the UNESCO `data.unesco.org` API and Wikidata SPARQL. It has a Gold-yield check against Maharashtra's district GDP. |
| **kairon007/indiaciv** (MIT) | 36 states/UTs, 640 Census-2011 districts, reconciled to 767 current districts with an LGD sub-district crosswalk | geoBoundaries IND ADM1 (from DataMeet) and DataMeet 2011 districts through `yashveeeeeeer/india-geodata` | **ESA WorldCover 10 m 2021, full S3 tiles** (7.5 GB of its 9.4 GB first run) | **Official Census NADA direct links**: PCA district, PCA sub-district/town, UA PCA, C-01 religion (all tested GREEN below) | It has the cleanest official Census links. It found that C-01 is **state-level only**. It builds the 2011-to-current district crosswalk with LGD sub-districts. It still carries the inherited US modules (acs.py, bls_qcew.py and others) as dead code. |
| **amishra95/bharat-hex-atlas** (no licence file) | 25 km hexes (541 km²), Albers equal-area, "no Census 2011" | geoBoundaries IND ADM2 (LGD 2021, which includes Gilgit-Baltistan as "DATA NOT AVAILABLE" under Ladakh) | ESA WorldCover 2021 **read from COG overviews with GDAL /vsicurl/** | **GHS-POP 2025** (JRC grid). It uses NFHS-6 (state-level), PLFS 2025, MoSPI GSDP 2024-25 and the GHSL UCDB 2025 (1,925 cities). | It shows the WorldCover COG-overview approach works. It has no fetch scripts (raw/ is manual), so only the URLs in its "How it's made" panel can be reused. It depends on numpy, geopandas and rasterio, so it is not stdlib. |

What to take from them: kairon007's NADA Census URLs and LGD crosswalk idea, india-civ's GIBS and MoSPI API patterns and its disputed-area hatching, and amishra's GHS-POP/UCDB and WorldCover-overview approach. None of them covers Udyam, ODOP, clusters, ASUSE, SEZ, GI or MSME credit, which is our opening.

---

## 1. Boundaries (state + district) [US: Census cartographic boundaries]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key/login | Official outline? | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| geoBoundaries IND ADM2 | geoLab W&M, from Pathways Data / LGD | API: `https://www.geoboundaries.org/api/current/gbOpen/IND/ADM2/`, file: `https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/IND/ADM2/geoBoundaries-IND-ADM2_simplified.geojson` | 206, octet-stream. Full is 48.6 MB, simplified is 7.7 MB (downloaded) | GeoJSON | district (735 features) | 2021 | **ODbL 1.0** | none | **Yes.** Leh bbox 76.44-80.33E (Aksai Chin). A "DATA NOT AVAILABLE" polygon covers 72.52-77.84E up to 37.08N (Gilgit-Baltistan). Overall bbox 68.18-97.40E, 6.76-37.08N. | **GREEN** |
| geoBoundaries IND ADM1 | geoLab, from DataMeet | `.../gbOpen/IND/ADM1/geoBoundaries-IND-ADM1.geojson` | 206, 46.2 MB | GeoJSON | state (36) | "2011" label, 36 current units | CC BY 2.5 IN | none | Yes (DataMeet-based) | **GREEN** |
| DataMeet States/Admin2 | DataMeet community | `https://raw.githubusercontent.com/datameet/maps/master/States/Admin2.shp` (+ .dbf .shx .prj) | 206, 17.1 MB | Shapefile | state (36, incl. Ladakh and DNH&DD) | ~2020 | CC BY 4.0 (repo default) | none | **Yes.** Ladakh 72.53-80.33E, 32.34-37.08N. J&K 73.39-76.78E up to 35.12N (incl. PoK). Arunachal up to 29.46N. | **GREEN** |
| DataMeet Districts/Census_2011 | DataMeet, from Census 2011 Admin Atlas | `https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist.shp` | 206, 10.2 MB. DBF has 641 records with `censuscode` | Shapefile | district (640 + 1 extra) | 2011 | CC BY 2.5 IN | none | Yes (bbox up to 37.08N, Leh to 80.33E) | **GREEN** |
| DataMeet Country outline + disputed | DataMeet | `.../Country/india-soi.geojson` (12.3 MB); `.../Country/disputed/india-disputed-lsib.geojson` (663 KB), `pok-alhasan.geojson`, `shaksgam-ne.geojson` | 206 | GeoJSON | country + claimed areas | current | india-soi: CC BY-SA 2.5 / ODbL. Composite and disputed: CC0 | none | Yes (README: "in accordance with the Official boundary of India as per the Survey of India") | **GREEN** |
| Esri India Living Atlas "IAB 2024" districts | Esri India (credits SoI, Census, LGD in 2023 notes) | `https://livingatlas.esri.in/server/rest/services/IAB2024/IAB_District_2024/MapServer/0/query?where=1%3D1&outFields=name,state,lgd_districtcode,lgd_statecode,censuscode2011&returnGeometry=true&outSR=4326&maxAllowableOffset=0.01&f=geojson` | 200, application/geo+json, 1.24 MB in 6.9 s, **782 districts, every one with an LGD code** | GeoJSON (ArcGIS REST) | district (782, 36 states) | 2024 | **Not stated.** Esri terms apply. I found no open licence. | none | **Yes.** Leh 72.51-80.34E up to 37.09N | **AMBER** (licence). Best technical fit (LGD + 2011 codes), so ask Esri India before you ship it. |
| india-geodata releases (SOI_Districts, LGD_Districts, bhuvan_districts) | yashveeeeeeer (redistributes SoI, LGD, Bhuvan) | `gh release download admin/districts -R yashveeeeeeer/india-geodata` (e.g. `SOI_Districts.geojsonl.7z` 27.7 MB, `LGD_Districts.parquet` 22.2 MB) | listed through the GitHub API, release 2026-03-08 | 7z / Parquet / PMTiles | district | 2024 | Claims CC0 for the release files. The repo licence is NOASSERTION, so the redistribution rights are unclear. | none | Presumably yes (SoI/LGD) | **AMBER** (7z and parquet are not stdlib; provenance unclear) |
| udit-001/india-maps-data | individual | `https://cdn.jsdelivr.net/gh/udit-001/india-maps-data@2884453/geojson/india.geojson` (4.1 MB) | listed | GeoJSON/TopoJSON | district (~2020) | ~2020 | **none stated** | none | Probably (DataMeet-derived), not verified | **AMBER** |
| Survey of India Online Maps Portal | Survey of India | `https://onlinemaps.surveyofindia.gov.in/` | not probed deeply | SHP | state/district | current | SoI terms (no resale) | **registration + OTP** | Authoritative | **AMBER** |
| Bhuvan (ISRO/NRSC) | NRSC | `https://bhuvan.nrsc.gov.in/` | not probed | WMS/SHP | admin | current | Bhuvan terms | login for downloads | Yes | **AMBER** |
| **Do not use:** GADM IND, Natural Earth default admin-0/admin-1, OSM country boundary as-is | | | | | | | | | **No.** These show de-facto lines: they leave out PoK and Gilgit-Baltistan, and treat Aksai Chin as disputed or Chinese. Natural Earth is fine only in its India point-of-view (IND POV) version, see §2. | **RED** for boundaries |

Notes:
- Recommended: districts from **geoBoundaries ADM2** (ODbL, 735, official outline, plain GeoJSON). States from **DataMeet Admin2** (shapefile reading is ~40 lines of stdlib `struct`, see `scratchpad/scripts/shpbbox.py`). Hatch claimed areas with DataMeet `Country/disputed`. Keep statistics null there, as india-civ does.
- If Esri India confirms the licence, IAB 2024 is better: 782 current districts with `lgd_districtcode` and `censuscode2011` in one 1.2 MB request.
- Join keys: LGD district code for current data (Udyam, NFHS-5, ASUSE). Census 2011 code for PCA. Build the crosswalk through LGD sub-districts (kairon007's method).

## 2. Neighbours, coastline, rivers, roads, railways [US: Natural Earth]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **NE admin-0 countries, India POV** | Natural Earth | `https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries_ind.zip`; GeoJSON: `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_0_countries_ind.geojson` | 206 zip 4.9 MB; GeoJSON 13.2 MB (downloaded) | SHP/GeoJSON | country | v5.x (GitHub master VERSION = 5.2.0-pre) | Public domain | none | **GREEN** |
| Checked: IND bbox 68.14-97.36E, 6.75-37.05N. Pakistan stops at 75.36E/36.90N (Gilgit-Baltistan is not in Pakistan), so neighbours are drawn from India's point of view. Use this for neighbours and sea, not the default `ne_10m_admin_0_countries`. | | | | | | | | | |
| NE coastline | Natural Earth | `https://naciscdn.org/naturalearth/10m/physical/ne_10m_coastline.zip` | 206, 3.1 MB | SHP | line | v5 | PD | none | **GREEN** |
| NE rivers + lake centerlines | Natural Earth | `https://naciscdn.org/naturalearth/10m/physical/ne_10m_rivers_lake_centerlines.zip` | 206, 2.1 MB | SHP | line | v5 | PD | none | **GREEN** |
| NE roads / railroads | Natural Earth | `.../10m/cultural/ne_10m_roads.zip` (9.1 MB), `.../ne_10m_railroads.zip` (15.1 MB) | 206 | SHP | line | v5 | PD | none | **GREEN** (india-civ: covers ~40.8k of ~68k km of rail) |
| NE land boundary lines (de facto) | Natural Earth | `.../ne_10m_admin_0_boundary_lines_land.zip` (1.0 MB) | 206 | SHP | line | v5 | PD | none | **RED for India** (de facto lines). `ne_10m_admin_0_pov.zip` returned 403 (no such file). |
| DataMeet railway stations | DataMeet | `https://raw.githubusercontent.com/datameet/railways/master/stations.json` | 206, 1.9 MB | GeoJSON | point | ~2016 | CC BY 4.0 (repo) | none | **GREEN** |
| OSM India (Geofabrik) | OSM contributors | `https://download.geofabrik.de/asia/india-latest.osm.pbf` (1.72 GB); zone shapefiles e.g. `.../asia/india/central-zone-latest-free.shp.zip` (890 MB) | 206 | PBF / SHP | features | daily | ODbL | none | **GREEN** but large (prior art: 1.7 GB). PBF needs a protobuf decoder, which is not stdlib. |

## 3. Elevation [US: NOAA ETOPO via ERDDAP]

| Source | Publisher | URL | Probe | Format | Res | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|
| **ETOPO 2022 via NCEI THREDDS OPeNDAP** | NOAA NCEI | `https://www.ngdc.noaa.gov/thredds/dodsC/global/ETOPO2022/60s/60s_surface_elev_netcdf/ETOPO_2022_v1_60s_N90W180_surface.nc.ascii?z%5B5760:15:7650%5D%5B14880:15:16680%5D` (India bbox 6-37.5N, 68-98E, every 15th cell = 0.25°) | **200, text/plain, 169 KB in 1.9 s.** A check cell near Everest (27.99N, 86.925E) = 8157 m | OPeNDAP ASCII (stdlib-parseable) | 1 arc-min (index = (lat+90)*60, (lon+180)*60) | US Gov PD | none | **GREEN** (recommended) |
| ETOPO1 via ERDDAP `etopo180` (the usaciv route) | NOAA SWFSC CoastWatch | `https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv?altitude%5B(6.0):15:(37.5)%5D%5B(68.0):15:(98.0)%5D` | **000 (timeout) on 5 tries.** `upwell.pfeg` also timed out. NCEI's own ERDDAP has no ETOPO. | CSV | 1 arc-min | PD | none | **AMBER** (query syntax is right; kairon007 used it; the server was down today) |
| SRTM30+ / ETOPO5 via PacIOOS ERDDAP | Univ. Hawaii PacIOOS | `https://pae-paha.pacioos.hawaii.edu/erddap/griddap/srtm30plus_v11_land.csv?elev%5B(37.5):60:(6.0)%5D%5B(68.0):60:(98.0)%5D` | **200, text/csv, 164 KB** | CSV (ERDDAP) | 30 arc-sec (land) | PD | none | **GREEN** (ERDDAP fallback with the same code path as usaciv) |
| AWS Terrain Tiles (Terrarium PNG) | Mapzen / AWS Open Data | `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/7/92/54.png` | 206, image/png, 54 KB | PNG tiles | z7 ≈ 1.2 km | mixed open, attribution | none | **GREEN** (used by india-civ and amishra; PNG decodes with zlib) |

## 4. Land cover [US: NLCD]

| Source | Publisher | URL | Probe | Format | Res | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **ESA WorldCover v200, COG overviews** | ESA / VITO | `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N27E075_Map.tif` (3°x3° tiles named by SW corner) | 206, 91 MB per tile. **I parsed the header:** 7 IFDs (36000, 18000, 9000, 4500, 2250, 1125, 562 px), 1024 px tiles, **DEFLATE (compression=8), 8-bit** | Cloud-Optimised GeoTIFF | 10 m. Overview 5 = 1125 px (~300 m), overview 6 = 562 px (~600 m) | 2021 | CC BY 4.0 | none | **GREEN** (recommended). Read only the IFD 5/6 tiles with HTTP Range. Decoding is `zlib.decompress`, all stdlib. My estimate (not measured) is about 0.3-1 MB per 3° tile and roughly 60-110 tiles for India, versus kairon007's 7.5 GB of full tiles. |
| NASA GIBS WMS: MODIS Combined IGBP Land Cover Annual (MCD12Q1) | NASA | `https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual&CRS=EPSG:4326&BBOX=6,68,38,98&WIDTH=1200&HEIGHT=1280&FORMAT=image/png&TIME=2022-01-01` | **200, image/png, 264 KB** (1200x1280 RGBA) | PNG (map classes by palette, colormap XML at `gibs.earthdata.nasa.gov/colormaps/`) | 500 m native | annual (2001-2023) | NASA open data | none | **GREEN** (quickest; india-civ used it) |
| MODIS MCD12Q1 / MCD12C1 raw HDF | NASA LP DAAC | `https://lpdaac.usgs.gov/products/mcd12q1v061/` | not probed | HDF4 | 500 m / 0.05° | annual | open | **Earthdata login** | **AMBER** |
| Terrascope WMS (WorldCover) | VITO | `https://services.terrascope.be/wms/v2?...LAYERS=WORLDCOVER_2021_MAP...` | 000 (timeout) | PNG | 10 m | 2021 | CC BY 4.0 | none | **AMBER** |
| Copernicus GLC 100 m (CGLS-LC100) | Copernicus / Zenodo | Zenodo records (global GeoTIFFs, several GB) | not probed | GeoTIFF | 100 m | 2015-2019 | CC BY 4.0 | none | AMBER (size) |

## 5. Population, towns, urban agglomerations [US: ACS, Gazetteer, CBSA]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **Census 2011 PCA, India-state-district** | ORGI (Census of India) | `https://censusindia.gov.in/nada/index.php/catalog/6191/download/9268/DDW_PCA0000_2011_Indiastatedist.xlsx` | **206, 1.38 MB, XLSX** (downloaded; sharedStrings show district rows such as Kupwara, Leh(Ladakh)) | XLSX | state + 640 districts, T/R/U | 2011 | GoI open data (Census) | none | **GREEN** |
| Census 2011 PCA, state-district-subdistrict-town | ORGI | `https://censusindia.gov.in/nada/index.php/catalog/42559/download/46185/2011-IndiaStateDistSbDistTwn-0000.xlsx` | **206, 16.0 MB, XLSX** | XLSX | sub-district + town | 2011 | GoI | none | **GREEN** (for the 2011-to-LGD crosswalk) |
| **Census 2011 PCA for UAs and towns** | ORGI | `https://censusindia.gov.in/nada/index.php/catalog/45261/download/48987/PCA11-UA-0000.xlsx` | **206, 2.0 MB, XLSX** | XLSX | UA / city | 2011 | GoI | none | **GREEN** ("cities" = Class-I UAs; kairon007 placed 459) |
| Census 2011 district mirror CSV (PCA + religion + households, 118 columns) | third-party compilation (Kaggle mirror on GitHub) | `https://raw.githubusercontent.com/nishusharma1608/India-Census-2011-Analysis/master/india-districts-census-2011.csv` | 206, 448 KB, 640 rows | CSV | district | 2011 | none stated (derived from Census) | none | **GREEN** (mirror; national total matches per india-civ) |
| **GHS-POP 2025 (R2023A), WGS84 30 arc-sec tiles** | EC JRC | `https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_POP_GLOBE_R2023A/GHS_POP_E2025_GLOBE_R2023A_4326_30ss/V1-0/tiles/GHS_POP_E2025_GLOBE_R2023A_4326_30ss_V1_0_R7_C26.zip` (rows R6-R9 x cols C25-C28 cover India; 348 tiles globally) | 206, 10.2 MB (R7_C26), 2.4 MB (R8_C27). The global zip is 484 MB. | zipped GeoTIFF | ~1 km grid | 2025 (modelled) | © EU, CC BY 4.0 (GHSL terms) | none | **GREEN** (current population for 25 km hexes; amishra used it). Needs a TIFF reader. Check the compression: if LZW, write a small decoder. |
| WorldPop India 2020 1 km UN-adjusted | WorldPop (Southampton) | `https://data.worldpop.org/GIS/Population/Global_2000_2020_1km_UNadj/2020/IND/ind_ppp_2020_1km_Aggregated_UNadj.tif` | 200, image/tiff, 18.3 MB | GeoTIFF | 1 km | 2020 | CC BY 4.0 | none | **GREEN** (alternative) |
| GHSL Urban Centre Database R2024A v1.1 | EC JRC | `https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_UCDB_GLOBE_R2024A/GHS_UCDB_GLOBE_R2024A/V1-1/GHS_UCDB_GLOBE_R2024A_V1_1.zip` | 206, 308 MB | GeoPackage (SQLite, readable with stdlib `sqlite3`) | urban centre polygons + attributes | 2025 epoch | CC BY 4.0 | none | **GREEN** (amishra: 1,925 Indian cities). Large single zip. |
| GeoNames India | GeoNames | `https://download.geonames.org/export/dump/IN.zip` (15.8 MB); `.../cities15000.zip` (3.4 MB); `.../admin2Codes.txt` | 206 | TSV | point (towns + admin2) | daily | CC BY 4.0 | none | **GREEN** (coordinates for UAs, ODOP districts, SEZ, GI places) |
| Population projections 2011-2036 (Technical Group, NCP) | MoHFW / NHM | `https://nhm.gov.in/New_Updates_2018/Report_Population_Projection_2019.pdf` | 206, application/pdf, 11.5 MB. The mohfw.gov.in copy timed out. | PDF | state, annual to 2036 | July 2020 | GoI | none | **GREEN** (state only; no official district projections) |
| UN WUP 2018 cities >300k | UN DESA | `https://population.un.org/wup/assets/Download/WUP2018-F12-Cities_Over_300K.xls` | 404 (moved) | XLS | city points | 2018 | UN | none | AMBER |

## 6. MSME core

### 6a. Udyam Registration (counts by district, type, sector, social category)

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **MSME Dashboard, Udyam state-wise** | Ministry of MSME (NIC) | `https://dashboard.msme.gov.in/Udyam_Statewise.aspx` | **200, HTML, 94 KB.** The table has 36 states plus a total, with columns Micro / Small / Medium / Total Udyam / IMEs (UAP) / Total. All-India: 5.59 cr micro, 5.47 lakh small, 42,147 medium, **5.64 cr Udyam + 4.61 cr Udyam Assist = 10.25 cr** | HTML table | state | live (Nov 2026) | GoI (GODL-India terms implied) | none | **GREEN** |
| **Lok Sabha USQ 2479 (10.08.2026) annexure: "State/UT-wise, District-wise, Sector-wise MSMEs on Udyam"** | Ministry of MSME | `https://www.udyamregistration.gov.in/docs/RSQ_2479_10082026.pdf` | **206, application/pdf, 10.6 MB, 75 pages** (downloaded, text layer present) | PDF tables | **district** (current LGD districts; new districts show "-" for early years) x Micro/Small/Medium x **Manufacturing/Services/Trading** | 5 tables, one per year **FY2021-22 to FY2025-26** (yearly totals 5.09 M ... 12.24 M) | GoI | none | **GREEN** (PDF, the best district Udyam source found) |
| data.gov.in "District Wise Total MSME Registered Enterprises under UDYAM Registration till last date" | MoMSME via OGD | page: `https://www.data.gov.in/resource/district-wise-total-msme-registered-enterprises-under-udyam-registration-till-last-date`; API: `https://api.data.gov.in/resource/f8cd85a1-f9b8-4ff1-b195-9f75c10eb338?format=csv&limit=all&api-key=YOUR_KEY` | The page's "datafile" `.../s3fs-public/datafile/district_level_total_Registered_msme.csv` returns **200 with a 4-byte stub** (BOM only). The API without a key returns **400 "Authorization field missing"**. | CSV/JSON via API | district with **LGD codes**, Micro/Small/Medium | updated daily (page shows 2026) | GODL-India | **free data.gov.in API key** (sign-up) | **AMBER** |
| data.gov.in: District-wise Services / District-level Manufacturing / "List of MSME Registered Units under UDYAM" | MoMSME via OGD | `https://www.data.gov.in/resource/district-wise-services-msme-registered-enterprises-under-udyam-registration-till-last-date`, `.../resource/list-msme-registered-units-under-udyam` | Services file is the same 4-byte stub. The enterprise list's sample file returns 403, and the page says "API not available, Request API". | API | district / enterprise | daily | GODL-India | key, or a request for the enterprise list | **AMBER** |
| MSME Dashboard district page | MoMSME | `https://dashboard.msme.gov.in/udyam_dist_wise.aspx?stid=9` | 200, but the table is empty (headers Total/Micro/Small/Medium, no rows, for every stid tried) | HTML | district | - | GoI | none | RED today (re-check later) |
| Legacy Udyog Aadhaar (UAM) district-wise | MoMSME | `https://dashboard.msme.gov.in/uam_dist_wise.aspx?stid=9` | 200, 75 UP districts + total (e.g. Agra 60,232) | HTML | district x Micro/Small/Medium | 2015-2020 (pre-Udyam) | GoI | none | GREEN (historical only) |
| Social category / women / employment / investment | MoMSME | Udyam metadata `https://www.udyamregistration.gov.in/docs/Udyam_Metadata.pdf` (206, 1.4 MB) confirms the fields: NIC-2008 activity, investment and turnover, social category, gender | - | PDF | - | - | - | - | These are published only as **state totals** in Parliament answers (eparlib.sansad.in timed out) and the MSME Annual Report (msme.gov.in annual-report page is JS-driven; no direct PDF link found). **AMBER** |

### 6b. MSME clusters

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **SFURTI functional clusters** | MoMSME (KVIC, Coir Board, nodal agencies) | `https://sfurti.msme.gov.in/SFURTI/Reports/DPR_Functional_Upto.aspx` (also `DPR.aspx` = approved) | **200, HTML; 376 clusters** with Name, Sector (Agro, Textile ...), Implementing/Technical/Nodal agency, **State, District**, No. of artisans, project cost | HTML table | district | live | GoI | none | **GREEN** |
| MSE-CDP CFC lists (completed / ongoing / dropped) | DC-MSME | `https://www.dcmsme.gov.in/schemes/Completed%20CFC%20under%20MSE-CDP22032024.pdf`, `.../On-going%20CFC%20under%20MSE-CDP22032024.pdf` | **000 (dcmsme.gov.in timed out)** | PDF | state / cluster / district | 22.03.2024 | GoI | none | **AMBER** (retry from an Indian IP) |
| MSE-CDP dashboard | MoMSME | `https://dashboard.msme.gov.in/cdp.aspx` | 200, national approved/completed counts per FY 2020-21 to 2026-27 only | HTML | national | live | GoI | none | GREEN (national only) |
| Cluster Observatory (Foundation for MSME Clusters) | FMC (NGO) | `https://www.clusterobservatory.in/clustermap.php` | 200 HTML; no bulk data or API found; has a login | HTML map | cluster | ~2010s | unclear | login for some parts | **RED/AMBER** |

### 6c. ODOP (One District One Product)

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **ODOP Product List V33** | DPIIT / Invest India | `https://static.investindia.gov.in/s3fs-public/2026-02/odop_product_list.pdf` (previous: `.../2025-08/20250819_v32_odop_product_list.pdf`) | **206, application/pdf, 851 KB, 39 pages** (downloaded) | PDF table: S.No, State/UT, District, Product, Category, Sector | district (**773 districts, 1,243 products**). Sectors: Agriculture 412, Handicraft 235, Manufacturing 193, Food Processing 124, Handloom 109, Textile 105, Marine 32 ... | 31 Dec 2025 | GoI | none | **GREEN** (PDF) |
| ODOP catalogues vol 1-4, vendor directory | Invest India | `https://static.investindia.gov.in/s3fs-public/2024-04/ODOP%20Catalogue%20Vol%201.pdf` etc. | linked from `https://www.investindia.gov.in/one-district-one-product` (200) | PDF | district | 2024 | GoI | none | GREEN (flavour text) |

### 6d. GI-tagged products

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **"Details of GI Applications Registered as on October 31, 2026"** | GI Registry, IP India (DPIIT) | `https://ipindia.gov.in/storage/uploads/docs-operator/d15963f9-69c6-4e66-8f8f-3004991c6db8.pdf` | **206, application/pdf, 215 KB, 14 pages** (text layer: Sl, App.No, GI name, Status, Date of filing, Goods class, **State**) | PDF | **state** (no district) | 31 Oct 2026 | GoI | none | **GREEN** (map the place name in the GI title to a district with GeoNames) |
| "Registration details of GIs" (full register) | IP India | `https://ipindia.gov.in/storage/uploads/docs-operator/acd84122-0241-40e2-ac65-131946fb7bb4.pdf` | 206, 656 KB, 30 pages | PDF | state | 2026 | GoI | none | GREEN |
| IP India GI page | IP India | `https://ipindia.gov.in/geographical-indications-track-application-list-of-registered-geographical-indications-and-authorised-users-part-a-register-list-of-registered-gi-of-india` | 200. On this page the "Total Registered GI" link points to an **unrelated PDF** (GUI design guidelines), and the "State wise" PDF (6.8 MB) has **no text layer** (rendered image). | - | - | - | - | - | note |

### 6e. Industrial estates, parks, SEZs

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **Operational SEZs (upto 31.03.2026)** | Dept of Commerce (sezindia.gov.in) | `https://sezindia.gov.in/sites/default/files/operational_SEZ/Operational%20SEZs%20in%20India%20277.pdf` | **206, application/pdf, 320 KB, 24 pages** (created 03 Aug 2026). The "280" filename returns 404. | PDF: State, Developer, Location (place text), Type (sector) | point by geocoding (277 SEZs) | 31 Mar 2026 | GoI | none | **GREEN** (PDF + geocode) |
| Notified SEZs | Dept of Commerce | `https://sezindia.gov.in/sites/default/files/notifed/Notified%20351.pdf` | 206, 449 KB | PDF | state / location | 2026 | GoI | none | GREEN |
| India Industrial Land Bank (IILB) | DPIIT / BISAG-N | `https://iilb.gov.in/` | **000 (timeout; iilb.investindia.gov.in also)** | web GIS (industrial parks with coordinates) | point/polygon | live | GoI | none known | **AMBER** (retry from India; likely JSON behind the map) |
| OSM `landuse=industrial` | OSM | via Geofabrik (§2) | 206 | PBF/SHP | polygon | daily | ODbL | none | GREEN (fallback; large) |

### 6f. Credit to MSMEs, Udyam Assist, Samadhaan, procurement

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| RBI Handbook of Statistics on Indian States (182 XLSX tables: GSDP, bank credit, branches, SCB credit to MSE ...) | RBI | list: `https://www.rbi.org.in/Scripts/AnnualPublications.aspx?head=Handbook%20of%20Statistics%20on%20Indian%20States` (206, 317 KB); tables e.g. `https://rbidocs.rbi.org.in/rdocs/Publications/DOCs/1T_11122025F08514EBAFB142FEA1EE504EC9CA95E5.XLSX` | List page 200. **Every rbidocs XLSX returns 200 text/html, a WAF page with a "support ID"** (also seen by india-civ) | XLSX | state | Dec 2025 edition | RBI | **CAPTCHA/WAF** | **AMBER** (download by hand in a browser and cache) |
| RBIH "Indian Financial Data Atlas" (DBIE prototype) | RBI Innovation Hub | `https://dbie.rbihub.in/handbook` (200, 76 tables) | 200; state tables are NSDP / per-capita NSDP only | HTML with embedded JSON | state | lagging | RBI | none | GREEN (limited) |
| Udyam Assist (IMEs) | MoMSME | the "IMEs (UAP)" column of `Udyam_Statewise.aspx` | 200 | HTML | state | live | GoI | none | **GREEN** |
| MSME Samadhaan (delayed payments) | MoMSME | `https://samadhaan.msme.gov.in/MyMsme/MSEFC/MSEFC_Welcome.aspx` | 200, HTML 91 KB (state-wise MSEFC dashboard; ASP.NET) | HTML | state | live | GoI | none | GREEN-ish (scrape; table structure not checked) |
| MSME Sambandh (procurement from MSEs by CPSEs) | MoMSME | `https://sambandh.msme.gov.in/PPP_Index.aspx` | 200, HTML 60 KB | HTML | CPSE / ministry (not state) | FY | GoI | none | GREEN (not geographic) |
| PMMY / Mudra | MUDRA / DFS | `https://www.mudra.org.in/Default/DownloadFile/Annual-Report-2024-25.pdf` (linked from `/Home/PMMYReport`, 200) | page 200; state-wise tables are inside the annual-report PDFs | PDF | state | FY2024-25 | GoI | none | GREEN (PDF) |
| SIDBI MSME Pulse | SIDBI / TransUnion CIBIL | `https://www.sidbi.in/en/msme-pulse` | 200, but the page has CAPTCHA/forms | PDF | state (some) | quarterly | SIDBI | form/CAPTCHA | AMBER |
| GeM procurement from MSEs | GeM | not probed | dashboards (JS) | - | - | - | - | - | AMBER (not checked) |

### 6g. ASUSE / NSS 73rd / ASI

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **ASUSE 2025 district report: "Unincorporated Sector at the District Level"** (first NSO district estimates) | NSO, MoSPI | `https://www.mospi.gov.in/uploads/publications_reports/publications_reports1789035226607_451d53da-f89d-45b1-aa73-b04d9e05f790_Full_Report_District_Level_(1).pdf`; press note: `https://www.mospi.gov.in/uploads/latestReleases/latest_release_1789035138998_a5c9e7a1-007e-43d5-97a7-efa59a676e81_Press_Note_District_Report_ASUSE_English.pdf` | **206, application/pdf, 5.4 MB, 176 pages** (downloaded). The appendix tables per state/district give sample size, **no. of establishments**, % market estab., % proprietary/partnership, % hiring workers, **no. of workers**, **% female workers**, % registered under some act, **% female-owned proprietary**, emoluments per hired worker, **GVA per establishment, GVA per worker** | PDF tables | **district** (+ million-plus cities) | Jan-Dec 2025 (released 10 Sep 2026) | GoI | none | **GREEN** (the core "citizens / production" source) |
| ASUSE 2025 full report, factsheet | NSO | `https://www.mospi.gov.in/uploads/publications_reports/publications_reports1778063953577_942565ce-f832-4fc4-aa99-90b0b2a5a6e1_ASUSE_2025_Full_Report.pdf`; factsheet `https://www.mospi.gov.in/uploads/latestreleasesfiles/1777360756062-publications_reports1774347275480_658da785-11e1-4df3-9f02-27e08a8675f6_Factsheet_ASUSE_2025-f.pdf` (206, 5.8 MB) | factsheet 206 | PDF | state | 2025 | GoI | none | GREEN |
| ASUSE / NSS 73rd unit-level data | NSO | `https://microdata.gov.in/NADA/index.php/catalog/293/get-microdata` | 200, but the page requires **login/registration** | CSV/Stata | enterprise | 2015-16 ... 2025 | GoI | login | AMBER |
| **ASI via MoSPI eSankhyiki API** | NSO, MoSPI | `https://api.mospi.gov.in/api/asi/getASIData?classification_year=2008&year=2023-24&state_code=24&Format=JSON&limit=200&page=1` | **200, JSON.** Gujarat returns 5,656 rows (indicators such as Number of Factories and Factories in Operation, by NIC 2/3/4-digit). 2.27 M records in all. `state_code` filters, `state=` does not. 200 rows per page. | JSON API | state x NIC | 2023-24 (and earlier) | GoI | **none** | **GREEN** |
| ASI district-level | - | - | not published (unit data via microdata, with login) | - | - | - | - | - | RED |

## 7. Economy [US: BEA GDP]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **GSDP via MoSPI NAS API** | NSO, MoSPI | `https://api.mospi.gov.in/api/nas/getNASData?base_year=2011-12&series=Current&frequency_code=Annually&indicator_code=23&year=2023-24,2024-25&Format=JSON&limit=200&page=1` (23 = GSDP, 24 = NSDP, 25 = per-capita NSDP, 29 = GSVA by activity) | **200, JSON, 13 KB, 60 records** (e.g. Andhra Pradesh 2024-25: ₹15,91,226 cr current) | JSON | state | 2011-12 to 2024-25 | GoI | none | **GREEN** |
| MoSPI SDP xls | MoSPI | `https://mospi.gov.in/sites/default/files/press_releases_statements/Statewise_SDP.xls` (kairon007 fallback) | not probed | XLS | state | 2025 | GoI | none | GREEN (per prior art) |
| District GDP (official) | State DES (e.g. Maharashtra) | `https://mahaces.maharashtra.gov.in/files/report/DDP_2022-23_002.pdf` | 206, application/pdf, 4.25 MB | PDF | district (one state) | 2022-23 | GoI-state | none | GREEN (one state; there is **no national district GDP**) |
| Gridded / admin-2 GDP per capita (Kummu et al. 2025) | Aalto Univ., Zenodo | `https://zenodo.org/api/records/13943886/files/tabulated_adm2_gdp_perCapita.csv/content` (9.4 MB); total GDP raster `rast_gdpTot_1990_2022_30arcmin.tif` (9 MB) | Zenodo API 200, files listed | CSV / GeoTIFF | admin-2 (modelled) | 1990-2022 | **CC BY 4.0** | none | **GREEN** (modelled, label it so) |

## 8. Workforce / occupations [US: ACS occupation, BLS QCEW]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **Census 2011 PCA workers** (main/marginal; cultivators, agricultural labourers, **household-industry workers**, other) | ORGI | the PCA xlsx in §5 | 206 | XLSX | district | 2011 | GoI | none | **GREEN** (household-industry workers = artisan/MSME "citizens" baseline) |
| PLFS Annual Report 2025 (Jan-Dec 2025) | NSO | `https://www.mospi.gov.in/uploads/publications_reports/publications_reports1780040415321_0624fb13-fb47-40bc-b470-7c7e9635c3ef_PLFS_2025_F_REV_29052026.pdf` | 206, application/pdf, 5.9 MB | PDF | state | 2025 | GoI | none | **GREEN** (PDF) |
| PLFS via eSankhyiki API | NSO | `https://api.mospi.gov.in/api/plfs/getData?...` | Endpoint exists: 500 "check the input parameters", or 200 "No Data Found" for guessed parameters. The parameters are undocumented. | JSON | state | - | GoI | none | AMBER (find the parameter names in eSankhyiki network calls) |
| Economic Census 6th (2013-14) | MoSPI | microdata: `https://microdata.gov.in/NADA/index.php/catalog/47` (200, login for data); `https://mospi.gov.in/6th-economic-census` (206, 2.6 KB stub) | district/NIC tables not found as direct files | PDF/microdata | district (in state reports) | 2013-14 | GoI | login for microdata | **AMBER**. The 7th EC was never fully released. **RED** |
| SHRUG (EC 1990-2013, PCA, nightlights at shrid/town/district) | Development Data Lab | `https://www.devdatalab.org/shrug_download/` | 200, but downloads go through a JS POST with a CSRF token (`post_selection`); there is no static file list | CSV/Stata/SHP | village/town/district | 1990-2013 | CC BY-NC-SA 4.0 | form-driven, no key | **AMBER** |
| Census 2011 B-series (B-04, main workers by NIC division) | ORGI | NADA catalog (search "B-04"); catalog ID not found today | - | XLS | district | 2011 | GoI | none | AMBER (find the catalog ID) |

## 9. Power plants [US: EIA-860M]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **WRI Global Power Plant Database v1.3** | WRI | `https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv` | 206, text/plain, 12.0 MB | CSV | point (capacity, fuel) | 2021 (India data from CEA ~2019) | CC BY 4.0 | none | **GREEN** (dated) |
| CEA Installed Capacity report (dashboard Excel) | Central Electricity Authority | `https://cea.nic.in/reports/dashboardView?headingId=107&subHeadingId=1003&subSubHeadingId=10014&title=Installed%20Capacity&lang=en` → e.g. `https://cea.nic.in/api/dashboardReports/download-excel/en/3233b499-aa7f-4719-86fe-73d12f17ae84` | **200, XLSX, 60 KB** (fuel-wise installed MW). Token URLs, so scrape them from the dashboard page each month. | XLSX | national/state (by report) | monthly 2026 | GoI | none | **GREEN** |
| GEM Global Integrated Power Tracker | Global Energy Monitor | `https://globalenergymonitor.org/projects/global-integrated-power-tracker/download-data/` | 200; download behind a form | XLSX | unit point | 2026 | CC BY 4.0 | **form (email)** | AMBER |

## 10. Mines and minerals [US: MSHA, EIA coal]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **Global mining polygons v2 (Maus et al. 2022)** | PANGAEA | `https://download.pangaea.de/dataset/942325/files/global_mining_polygons_v2.gpkg` | 206, 24.7 MB | GeoPackage (sqlite3) | polygon | 2019 imagery | CC BY-SA 4.0 | none | **GREEN** |
| Wikidata mines (Q820477 and subclasses, in India) | Wikidata | `https://query.wikidata.org/sparql` | WDQS 200 (see §14) | JSON | point | 2026 | CC0 | none | GREEN (patchy; india-civ used it) |
| IBM Indian Minerals Yearbook / state production | Indian Bureau of Mines | `https://ibm.gov.in/IBMPortal/pages/Indian_Minerals_Yearbook` | 200 HTML (forms and register links) | PDF | state | 2023-24 | GoI | some forms | AMBER |
| Coal Directory of India / coal mine list | Ministry of Coal | `https://coal.gov.in/` | 200 | PDF | state / mine | 2024-25 | GoI | none | GREEN-ish (PDF; india-civ used it for state coal) |
| GEM Global Coal Mine Tracker | GEM | `https://globalenergymonitor.org/projects/global-coal-mine-tracker/download-data/` | 200, form | XLSX | mine point | 2026 | CC BY 4.0 | form | AMBER |

## 11. Ports (cargo) [US: USACE]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **Cargo handled at Major Ports, monthly** | Ministry of Ports, Shipping & Waterways | `https://shipmin.gov.in/sites/default/files/Cargo%20handled%20at%20Major%20Ports%20October%2C%202026.pdf` | 206, application/pdf, 2.4 MB, 10 pages | PDF | 12 major ports | Oct 2026 (FYTD) | GoI | none | **GREEN** |
| **Cargo handled at Non-Major Ports, monthly** | MoPSW (69 ports, 11 SMBs) | `https://shipmin.gov.in/sites/default/files/Cargo%20handled%20at%20Non-Major%20Ports%20October%2C%202026.pdf` | 206, 2.4 MB, 10 pages | PDF | port | Oct 2026 | GoI | none | **GREEN** |
| Indian Ports Association | IPA | `https://ipa.nic.in/` | **000 (timeout)** | HTML/PDF | major ports | - | GoI | - | AMBER |
| NGA World Port Index (coordinates) | NGA | `https://msi.nga.mil/api/publications/world-port-index?output=csv` | **503 today** | CSV | point | 2024+ | US PD | none | AMBER (transient). Fallback: Wikidata port coordinates (india-civ). |

## 12. Airports (passengers / cargo) [US: FAA]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **AAI Traffic News annexures** (Annex III = airport-wise passengers; others = aircraft movements and freight) | Airports Authority of India | `https://www.aai.aero/sites/default/files/traffic-news/Oct2k26Annex3.pdf` (index: `https://www.aai.aero/en/business-opportunities/aai-traffic-news`; full FY in `Mar2k26Annex*.pdf`) | 206, application/pdf, 500 KB (e.g. DELHI (DIAL) int'l pax Oct-26: 1,881,040) | PDF | airport | monthly + FYTD | GoI | none (prior art: a browser UA helps) | **GREEN** |
| OurAirports | OurAirports (community) | `https://davidmegginson.github.io/ourairports-data/airports.csv` | 206, text/csv, 12.8 MB | CSV | point (IATA/ICAO) | daily | Public domain | none | **GREEN** |

## 13. Universities [US: IPEDS + NSF HERD]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **NIRF 2025 Overall ranking** (also University, Engineering ...) | Ministry of Education | `https://www.nirfindia.org/Rankings/2025/OverallRanking.html`; `.../2025/UniversityRanking.html` | **403 to a non-browser UA; 200 (360 KB, 100 institutes with IR-IDs) with a browser User-Agent.** The 2026 path returns 404. | HTML | institution (city/state) | 2025 | GoI | none | **GREEN** (send a browser UA) |
| Wikidata universities in India with coordinates | Wikidata | `https://query.wikidata.org/sparql` (`?u wdt:P31/wdt:P279* wd:Q3918; wdt:P17 wd:Q668; wdt:P625 ?c`) | 200, **1,641** with coordinates | JSON | point | 2026 | CC0 | none (polite UA) | **GREEN** |
| AISHE final report | MoE | `https://aishe.gov.in/aishe-final-report/` | 206 HTML 111 KB (PDF links; kairon007 used a cdnbbsr.s3waas PDF) | PDF | state | 2022-23 | GoI | none | GREEN (PDF) |

## 14. Wonders [US: NPS parks, landmarks]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **UNESCO World Heritage List (India)** | UNESCO WHC (OpenDataSoft) | `https://data.unesco.org/api/explore/v2.1/catalog/datasets/whc001/exports/csv?where=iso_codes%20like%20%22in%22` | **200, text/csv, 640 KB; 45 Indian sites (including the newest, Sarnath) with a `coordinates` MultiPoint**, criteria, area, date | CSV (`;`) | point | 2026 | UNESCO data-portal terms (attribute UNESCO) | none | **GREEN**. Do not use `whc.unesco.org/en/list/xml/` (403). |
| **ASI Monuments of National Importance** | Wikidata (built from ASI lists) | `https://query.wikidata.org/sparql` (`?m wdt:P1371 ?id`) | 200: **7,764 items with an ASI ID, ~4,415 with coordinates** | JSON | point | 2026 | CC0 | none | **GREEN** |
| Visitors to ASI ticketed monuments | Ministry of Tourism | India Tourism Data Compendium 2025 / Annual Tourism Snapshot 2025 (URLs from search, e.g. `https://tourism.gov.in/sites/default/files/2025-09/India%20Tourism%20Data%20Compendium%202025_1.pdf`) | **404 (site restructured)**; `https://data.tourism.gov.in/dashboard` 200 (JS) | PDF / dashboard | monument (145 ticketed) | FY2024-25 | GoI | none | **AMBER** (locate the current PDF) |
| Tiger reserves | NTCA | `https://ntca.gov.in/tiger-reserves/` | 200 HTML 62 KB | HTML | reserve | 2026 | GoI | none | GREEN (coordinates via Wikidata) |
| Protected areas (WDPA) | UNEP-WCMC | `https://www.protectedplanet.net/country/IND` | 200, downloads need terms acceptance | SHP/GDB | polygon | monthly | non-commercial | terms click-through | AMBER |

## 15. Faith [US: Religion Census]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| Census 2011 C-01 (India file) | ORGI | `https://censusindia.gov.in/nada/index.php/catalog/11361/download/14474/DDW00C-01%20MDDS.XLS` | 206, 52.7 KB, BIFF XLS | XLS | **state only** (district column = 000; confirmed by kairon007) | 2011 | GoI | none | GREEN (state) |
| **District religion** (Hindus, Muslims, Christians, Sikhs, Buddhists, Jains, Others, Not stated) | third-party mirror of Census C-01 district tables | `https://raw.githubusercontent.com/nishusharma1608/India-Census-2011-Analysis/master/india-districts-census-2011.csv` (columns 26-33) | 206, 448 KB, 640 districts | CSV | district | 2011 | none stated | none | **GREEN** (mirror; verify against the per-state official C-01 files on NADA) |
| Places of worship | OSM `amenity=place_of_worship` + `religion=*` | Geofabrik | 206 | PBF | point | daily | ODbL | none | GREEN (large) |

## 16. Health / wellbeing [US: CDC PLACES]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **NFHS-5 district fact sheets (parsed), all phases** | IIPS/MoHFW, mirror by jvargh7 (used by india-civ) | `https://raw.githubusercontent.com/jvargh7/nfhs5_factsheets/main/data%20for%20analysis/districts.csv` | **200, 9.0 MB, 73,319 rows = 705 districts x ~104 indicators** (long format: state, district, Indicator, NFHS5, NFHS4, flags) | CSV | district (705) | 2019-21 (+ NFHS-4) | GoI data; repo MIT | none | **GREEN** (recommended) |
| NFHS-5 Phase 1 only | mirror by pratapvardhan | `https://raw.githubusercontent.com/pratapvardhan/NFHS-5/master/NFHS-5-Districts.csv` | 206, 4.15 MB; **only 341 districts** (Phase-1 states; kairon007 used this) | CSV | district (341) | 2019-20 | repo licence file present | none | GREEN but incomplete. Do not use it alone. |
| NFHS-5 district (official OGD) | MoHFW via data.gov.in | `https://www.data.gov.in/resource/india-districts-factsheets-national-family-health-survey-nfhs-5-2019-2021` | not probed | API | district | 2019-21 | GODL | API key | AMBER |
| NFHS-6 (2023-24) | IIPS | official: `https://rchiips.org/nfhs/` (the NFHS-6 factsheet path returned 404); state mirror `https://raw.githubusercontent.com/drpakhare/NFHS-6/main/dashboard/data/nfhs_full.csv` (8 MB, 42,300 rows, **state level only**) | 206 | CSV | **state** | 2023-24 | mirror NOASSERTION | none | GREEN (state). **I found no district NFHS-6 release.** |

## 17. Disasters [US: FEMA, NOAA]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **IBTrACS North Indian basin** (includes IMD New Delhi tracks) | NOAA NCEI | `https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.NI.list.v04r01.csv` | 206, text/csv, 27.9 MB | CSV | track points | 1842-2026 | PD | none | **GREEN** |
| **USGS earthquakes (FDSN)** | USGS | `https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=1970-01-01&minlatitude=6&maxlatitude=38&minlongitude=68&maxlongitude=98&minmagnitude=5` | 200, text/csv, 516 KB | CSV | point | live | PD | none | **GREEN** |
| IMD RSMC New Delhi best tracks / e-Atlas | IMD | `https://rsmcnewdelhi.imd.gov.in/report.php?internal_menu=MzM=` | 200 HTML; no file links found on that page | XLSX/PDF | track | - | GoI | none | AMBER (IBTrACS already carries IMD) |
| EM-DAT | CRED UCLouvain | `https://public.emdat.be/` | 200 (login page) | XLSX | event (admin1 tags) | 1900-2026 | non-commercial | **login** | AMBER |
| DesInventar India | UNDRR | `https://www.desinventar.net/DesInventar/profiletab.jsp?countrycode=ind` | 206 HTML 147 KB (only some states, historical) | HTML/XML | district (some states) | to ~2013 | open | download needs a form | AMBER |
| NDMA hazard atlas | NDMA / BMTPC | - | no machine-readable data found | - | - | - | - | - | RED |
| India Flood Inventory, flood atlas | via india-geodata `data/environment` | listed in repo README | not probed | Parquet/GeoJSON | event polygons | - | mixed | none | AMBER |

## 18. Military [US: DoD]

| Source | Publisher | URL | Probe | Format | Granularity | Status |
|---|---|---|---|---|---|---|
| Cantonment boards | Wikipedia (from DGDE) | `https://en.wikipedia.org/w/api.php?action=parse&page=List_of_cantonments_in_India&prop=wikitext&format=json` | 200, JSON, 12.9 KB | wikitext table | town | GREEN (CC BY-SA), low value. Skip for the MVP. |
| Defence facilities | Wikidata / OSM `military=*` | - | - | point | india-civ has a "defence_public" Wikidata layer. Be careful: showing military locations on maps is sensitive under Indian law. Recommend **skip**. |

## 19. Freight / trade routes [US: FAF5]

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| Indian Railways Year Book / freight by zone | Railway Board | `https://indianrailways.gov.in/railwayboard/view_section.jsp?lang=0&id=0,1,304,366,554` | **403 to scripts, even with a browser UA** | PDF | zone / commodity | FY | GoI | - | AMBER (manual) |
| E-way bill state-wise (intra/inter-state counts) | GSTN | `https://www.gst.gov.in/download/gststatistics` | 200 HTML but JS-rendered, no file links | - | state | monthly | - | - | AMBER; CEIC republishes it (**paywalled, RED**) |
| DGCI&S inter-state movement of goods (from e-way bills) | DGCI&S Kolkata | `https://dgciskol.gov.in/writereaddata/Downloads/20241009154102Report_GSTN_2022_23.pdf` | 200 text/html 2 KB (block/redirect page, not the PDF) | PDF | state x state x commodity | 2022-23 | GoI | - | **AMBER** (closest public FAF-like matrix; manual download) |
| District-wise exports (NIRYAT) | Dept of Commerce | `https://niryat.gov.in/public` | **000 (timeout)** | dashboard | **district** x commodity | FY | GoI | - | AMBER (retry from India; very MSME-relevant: "Districts as Export Hubs") |
| TradeStat (EIDB) | DGCI&S / Commerce | `https://tradestat.commerce.gov.in/` | 200 HTML | HTML forms | national x commodity (state-wise exports in RBI Handbook) | monthly | GoI | none | GREEN-ish |

## 20. Banking / financial inclusion

| Source | Publisher | URL | Probe | Format | Granularity | Vintage | Licence | Key | Status |
|---|---|---|---|---|---|---|---|---|---|
| **Bank branches (IFSC master)** | Razorpay (compiled from RBI IFSC lists) | `https://github.com/razorpay/ifsc/releases/download/v2.0.62/IFSC.csv` | 206 (redirects to release-assets.githubusercontent.com), 36.4 MB. Columns: BANK, IFSC, BRANCH, CENTRE, **DISTRICT**, STATE, ADDRESS, CITY, ISO3166 ... | CSV | **branch → district** | 2026-09-01 | MIT | none | **GREEN** (branch counts per district) |
| **PMJDY state-wise** | DFS, MoF | `https://pmjdy.gov.in/statewise-statistics` | 200 HTML 175 KB: beneficiaries rural/urban, deposits, RuPay cards, as on 18/11/2026 (the district rows are only the 2015 household survey) | HTML | state | live | GoI | none | **GREEN** |
| PMMY (Mudra) | MUDRA | see §6f | 200 | PDF | state | FY2024-25 | GoI | none | GREEN (PDF) |
| RBI BSR / Quarterly deposits & credit of SCBs by district | RBI DBIE | `https://data.rbi.org.in/DBIE/` | 200 (JS app); the Handbook XLSX hits the WAF/CAPTCHA | XLSX via UI | **district** | quarterly | RBI | CAPTCHA / interactive | **AMBER** (manual export; the main source for district credit/deposit and credit/deposit ratio) |

---

## Recommended MVP source list (GREEN, fastest working India MSME map)

1. **Boundaries:** geoBoundaries IND ADM2 simplified GeoJSON (735 districts, official outline, ODbL), DataMeet States/Admin2 (36 states), and DataMeet `Country/disputed/*` for hatching. Upgrade to Esri IAB 2024 (782 districts with LGD codes) if the licence is cleared.
2. **Neighbours and physical layers:** Natural Earth `ne_10m_admin_0_countries_ind` + coastline + rivers + roads + railroads.
3. **Elevation:** ETOPO 2022 60s via NCEI THREDDS OPeNDAP ASCII (PacIOOS ERDDAP srtm30plus as the drop-in ERDDAP fallback).
4. **Land cover:** ESA WorldCover 2021 COG overview level 5/6 by HTTP Range + zlib. For day one, use the NASA GIBS MODIS IGBP PNG.
5. **Population:** Census 2011 PCA district xlsx (NADA) for the official counts, GHS-POP 2025 tiles for the current per-hex population.
6. **Cities:** Census 2011 UA/town PCA xlsx + GeoNames IN.zip for coordinates (or GHSL UCDB 2025).
7. **Udyam (MSME stock):** MSME Dashboard state table (live, incl. Udyam Assist) + **LS USQ 2479 annexure PDF** (district x micro/small/medium x manufacturing/services/trading, FY22-FY26).
8. **ASUSE 2025 district report PDF:** establishments, workers, % women, GVA per worker by district. These are the "citizens" and the production yield.
9. **ODOP V33 PDF** (773 districts, 1,243 products) for Civ "district" specialisations and resources. Add **SFURTI clusters** (376, district-level HTML) and **Operational SEZs PDF** (277) as improvements, with GeoNames geocoding.
10. **MoSPI eSankhyiki API:** GSDP (NAS, gold) + ASI by state x NIC (factory production), no key.
11. **Infrastructure and wonders, all GREEN:** WRI GPPD, OurAirports + AAI Annex III, MoPSW major/non-major port PDFs, UNESCO API CSV + Wikidata ASI monuments, IBTrACS + USGS quakes, NFHS-5 district CSV (jvargh7, 705 districts), Razorpay IFSC (branches per district).

Build note: items 7, 8 and 9 are PDFs. Plan one `extract_pdf_tables` step with poppler `pdftotext -layout`, and commit the CSV outputs with their source sha256. That keeps the runtime pipeline stdlib-only.

## Top 5 data gaps vs the US original

1. **No machine-readable district establishment and employment by industry (the QCEW/CBP equivalent).** The 7th Economic Census was never fully released. The 6th (2013-14) is microdata behind a login. Udyam district x sector exists only in a Parliament-answer PDF, or through a data.gov.in API that needs a key. ASUSE 2025 gives district totals but not NIC detail.
2. **No current official district population.** Census 2011 is the latest count (Census 2027 results are pending), there are no official district projections, and there is nothing like the ACS. You have to choose between official-but-15-years-old and modelled (GHS-POP / WorldPop).
3. **No district GDP.** BEA publishes county GDP. India has only scattered state DES district-domestic-product reports (e.g. Maharashtra) and modelled grids (Kummu et al.).
4. **No freight origin-destination matrix (FAF5).** E-way-bill inter-state flows go only into DGCI&S reports, which were not scriptable today. Rail freight by zone is in PDFs that return 403 to scripts. NIRYAT district exports did not answer from here.
5. **No machine-readable MSME finance and social-category data at district level.** District credit/deposits (RBI BSR) sit behind DBIE's UI and the rbidocs WAF/CAPTCHA. Udyam women/SC/ST-owned, employment and investment exist only as state totals in Parliament answers. MSME Samadhaan and GeM have no bulk export.

Also missing (lower priority): a public disaster-loss database (EM-DAT needs a login, DesInventar is partial), a public military-installation list (skip, it is legally sensitive), an official metro (CBSA-like) delineation (only 2011 UAs), and ASI district data (unit data needs a login).
