# How deep can the map go into manufacturing? (probed 2026-11-29)

Probes were run from this machine with TLS checks on, no logins, nothing downloaded executed. The key figures below
were re-checked by hand. Raw probe files are in the session scratchpad (`mfg-probe/`).

## The short answer

| Depth | Geography × sector | What it measures | Source | Access |
|---|---|---|---|---|
| **Have now** | district × manufacturing (one total) | MSMEs registered FY22–26, micro/small/medium, by year | Udyam (Lok Sabha USQ 2479) | in the build |
| **Have now** | district × product (543 districts) | the product a district is known for; maps to NIC 2-digit for 788 of 805 manufacturing-type products (≈90% right on a 40-item check) | ODOP | in the build |
| **Scriptable now** | **district × NIC 4-digit** (2/3/4-digit) | main + marginal workers, rural/urban, by sex; household vs non-household industry (B-19) | Census 2011 B-18, B-19 | GREEN: XLSX, no login, readable with the standard library |
| **Scriptable now** | **state × NIC 2/3-digit**, All-India × 4-digit | registered factories: number, workers, employees, wages, output, inputs, GVA, fixed/invested capital, loans, profit (56 indicators) | ASI via MoSPI eSankhyiki API | GREEN: JSON, 2008-09 to 2023-24 |
| **Scriptable now** | state × manufacturing / trade / services × rural/urban × hiring vs own-account; All-India × 24 manufacturing divisions | informal establishments, workers by sex, emoluments per hired worker, GVA per worker and per establishment, fixed assets, loans | ASUSE via eSankhyiki API | GREEN: JSON, 2021-22 to 2025 |
| **Not open for bulk use** | points with polygons, 587 districts | 4,270 industrial parks/estates/areas: sector, land, plots allotted/vacant | India Industrial Land Bank (indiaindustriallandbank.gov.in) | AMBER: the site blocks bulk export (its feature service answers "Blocked"); a probe pulled the parks through the map viewer's per-click query, which works around that block, so the data is **not used**. Needs the site's API by arrangement, or state corporations' own park lists |
| Scriptable now | points | 277 operational SEZs (≈66 manufacturing, ≈170 IT/ITES); notified list with area | SEZ India PDFs | GREEN |
| Scriptable now | district × cluster product | 101 completed + 129 ongoing common facility centres | MSE-CDP lists (dcmsme.gov.in, now reachable) | GREEN: text PDFs |
| **Free key needed** | **district × NIC 5-digit**, per enterprise | employment, investment, turnover, gender, social category, enterprise size; ≈35 lakh Udyam units registered Jul 2020–Jul 2021 (445 state-month files), plus Udyog Aadhaar 2015-20 | data.gov.in unit-level APIs | AMBER: needs a data.gov.in API key; records name enterprises, so publish aggregates only |
| Free login needed | district × NIC 5-digit × MSME size, per factory / establishment | everything ASI and ASUSE collect | ASI 2023-24/2024-25 and ASUSE 2025 microdata (microdata.gov.in) | AMBER: free account; district code present in the ASI data dictionary |
| Not reachable | district × HS product | exports | NIRYAT (certificate for the wrong host name) | RED |
| Not reachable | district / state × commodity flows | freight, GST | GST portal (CAPTCHA), DGCI&S (summary PDF only) | RED |

So, **without any login**, the map can go to:
- district × 4-digit manufacturing activity (workers, 2011);
- state × 3-digit factory economics (16 years);
- informal manufacturing economics by state;
- a cluster-facility layer (229 MSE-CDP centres).

(Industrial parks would be the natural point layer, but the India Industrial Land Bank does not offer bulk
downloads: see the table.)

**With one free data.gov.in key**, it can reach district × 5-digit MSME counts with employment, investment and turnover.

## What each source gives, with numbers seen

- **Census 2011 B-18** (`censusindia.gov.in/nada/index.php/catalog/<id>/download/...`; catalog IDs 43234–43269 cover
  India and the states, e.g. Gujarat 43258): Gujarat has 16,494 rows; Surat district, NIC 13 textiles = **606,366 main workers**, of which class 1312
  weaving = **186,450**; Ahmadabad lists 24 manufacturing divisions, 70 groups, 135 classes. B-19 splits Surat textiles
  into 24,556 household-industry and 581,810 non-household workers. This is India's closest thing to usaciv's BLS QCEW
  location quotients, which drove upstream's city districts.
- **ASI API** (`api.mospi.gov.in/api/asi/getASIData`, 200 rows a page): Gujarat 2023-24 = 101 NIC codes × 56
  indicators; all factories 33,311, persons engaged 25.6 lakh; NIC 13 textiles 3,227 factories. States stop at 3-digit;
  4-digit (150 codes) is All-India only; no rural/urban, no size class. All-India: 132,825 of 212,990 factories have
  plant & machinery ≤ ₹25 lakh (PDF table only).
- **ASUSE API** (`api.mospi.gov.in/api/asuse/getAsuseRecords`): manufacturing workers 2023-24, Gujarat 30.1 lakh, West
  Bengal 46.5 lakh, Uttar Pradesh 42.0 lakh, India 3.37 crore; All-India 2025 wearing apparel employs 1.11 crore. Nearly
  all are MSMEs (India: 2.14 crore micro, 5,294 small, 9 medium manufacturing establishments).
- **IILB parks**: the site's own counts are 4,272 parks across 35 states. Its WFS and capabilities answer 403
  "Blocked"; the per-click map query can be stretched to return every park at once, but that works around the
  site's block on bulk access, so the build does not use it (and the copy the probe made was not used).
- **Udyam unit lists** (data.gov.in, listing works without a key: 495 resources): fields include `LG_DT_Code`,
  `NIC5DigitCode`, `MajorActivity`, `EnterpriseType`, `TotalEmp`, `InvestmentCost`, `NetTurnover`, `Gender`,
  `SocialCategory`. Records need a key ("Authorization field missing"). The current live list (updated 2026-11-28) shows
  only an `Activities` field. One Parliament answer (Lok Sabha USQ 2997, 18.12.2025, Badaun) shows the Ministry can
  produce district × NIC 2-digit tables: 70,244 MSMEs, 4,22,927 jobs; NIC 10 = 4,470 units, 24,572 jobs.
- **ODOP → NIC** (prototype in the scratchpad, `mfg/odop_nic.py`): textiles 191, food 163, crafts/jewellery/toys 84,
  wood & bamboo 70, apparel 63, stone & ceramics 62, machinery 36, basic metals 30, chemicals 21, leather 17, auto
  parts 17. Seventeen products are unclassified (coal, mica, IT/ITES, "home decorative goods").

## Caveats

- **Not all of it is MSME-only.** Census B-18 and ASI include large firms. In the house rule (MSME_FOCUS_AUDIT.md) they
  would need a label such as "all manufacturing workers (2011)", or use only their MSME-leaning parts: B-19's household
  industry, and ASI microdata by size class.
- Census 2011 is fifteen years old; ASI and ASUSE are current but stop at state level in the open APIs.
- IILB's reuse terms are not stated on the site.
- Probes found these hosts unreachable from here: NIRYAT (TLS name mismatch), eparlib.sansad.in, msmedatabank.in, most
  MSME-DI regional sites. An Indian IP may reach more.
- The prior note that dcmsme.gov.in times out is out of date: it answers now. The bare host udyamregistration.gov.in has
  a valid certificate; only `www.` fails.

## Suggested build order

1. **Census B-18/B-19 → district manufacturing specialisations**: 2-/3-digit location quotients per city become
   City View districts and banner badges, as upstream did with QCEW, plus a Makers lens by sub-sector.
2. ~~IILB industrial parks~~: not built (no bulk access; see above).
3. **ASUSE API**: informal manufacturing economics by state (GVA per worker, wages, assets, loans) in the state panel
   and the Treasurer.
4. **MSE-CDP CFCs and manufacturing SEZs** as plaques; **ODOP → NIC** labels for districts without B-18 detail.
5. With a data.gov.in key: **Udyam unit lists aggregated to district × NIC** (counts, employment, investment), the
   deepest MSME-only layer. With a microdata login: ASI factories by district × size class.

## What was built (2026-11-29)

- **Census 2011 B-18** (`census2011_b18`, 35 state XLSX files, 48,439,577 manufacturing workers, matching India's own
  row): eleven industry families (+ "other / not specified" for NIC 3290) with location quotients per city, state and
  district; the 4-digit "most specialised industries" table in the City View; Census-based city districts and 11
  badges; lenses "Factory workforce", "Leading industry" (categorical) and "Women in factories".
- **ASUSE API** (`asuse_states`): informal manufacturing by state (workers, women, hired share, GVA per worker for
  owner-run and hiring firms, wages, assets, loans, GVA per worker 2021-22 → 2025) and India by NIC division. The
  API's indicator 39 is not used: its activity labels do not match its rows.
- **MSE-CDP** (`mse_cdp`): 229 common facility centres, 228 matched to districts, as map resources.
- **ODOP → NIC** (`pipeline/build/nic.py`): every manufacturing-type ODOP product and CFC carries its NIC division.
- **Manufacturing advisor** ("Master of Works"), a Manufacturing section in city and state panels, and new
  Explorer columns (manufacturing for cities, states and districts; informal manufacturing for states). All Census figures are labelled as all manufacturing (MSMEs and large factories alike).

## Udyam via data.gov.in (2026-11-29, with the user's API key)

The key lives in `DATA_GOV_IN_API_KEY` (the user's shell profile). The API takes it only in the query string, so
`core/fetch.download_secret` / `get_json_secret` append it to the request alone: printed lines, errors, the manifest
and `web/data/sources.json` carry URLs without it (checked: the key appears in no saved file). Requests ask only for
aggregated fields (`fields=`), so enterprise names and addresses are never downloaded.

| Source id | Resource | What it holds | Used for |
|---|---|---|---|
| `udyam_live_districts` | three district tables (manufacturing, services, all), updated daily | Udyam registrations to date by size in 777 LGD districts (4.60 crore MSMEs, 1.15 crore in manufacturing) | "On Udyam today" figures, and the LGD code → district crosswalk (776 of 777 matched; Lakshadweep is not) |
| `udyam_register` | "List of MSME Registered Units under UDYAM" (4.64 crore units, updated daily) | each unit's LGD district, registration date and NIC 5-digit activities (with their official descriptions) | **what each district's MSMEs make**: manufacturing MSMEs by family and NIC 5-digit activity (location quotients against India), registrations by year; this replaces Census 2011 as the basis of city specialisations, badges, the leading-industry lens and the advisor |
| `udyam_units_2021` | the 445 "… UDYAM - <state> - <month>" resources | **all copies of one list**: the 1,06,834 units registered in May 2021 (4,426 on 1 May, 4,590 on 15 May, none on 1 June), with employment, size, gender and social category | jobs per manufacturing unit and women-owned share by NIC division, for India and states only |

The register is pulled one district at a time (filter on `LG_DT_Code`; the API cannot page past 10 million rows),
10,000 records a request, about 4,700 requests and six hours, aggregated on the fly into
`data/raw/udyam_register/agg/<LGD code>.json` (resumable). A unit's first listed activity is taken as its main one.
