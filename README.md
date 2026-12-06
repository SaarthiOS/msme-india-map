# msme-india-map: India's small businesses as a strategy game

India drawn like a turn-based 4X strategy map, seen only through its **micro, small and medium enterprises
(MSMEs)**: painted hex terrain on India's official outline, district cities with MSME banners, MSME lenses, artisan
clusters and GI-tagged crafts as resources, city panels and advisors. Every number is an MSME measure from public
data (see [docs/MSME_FOCUS_AUDIT.md](docs/MSME_FOCUS_AUDIT.md)).

It is a fork of Andrej Karpathy's [usaciv](https://karpathy.ai/usaciv/) (MIT), which does the same for the United
States. The engine is reused (58 of 86 front-end files unchanged), and every data source and rule is re-done for
India. How usaciv works, file by file, is in [docs/reverse-engineering/](docs/reverse-engineering/README.md).

![The home view: MSME registration momentum by district](docs/screenshots/home.png)

The map opens on the **whole of India**, on the **Momentum** lens: new Udyam registrations in FY2025-26 ÷ FY2022-23 in every district (India 1.7×; Meghalaya 3.8×, Arunachal Pradesh 3.0×, Telangana 2.7×). A link with `#lens=…` opens any other lens; `#lens=terrain` gives the plain map.

**Motion.** On the home page the districts light up out of a darkened map, highest momentum first, and the top-bar figures count up. Lenses cross-fade, resource icons pop in from the centre outwards, a selected city sends out a ring, panels slide in with their numbers counting up and bars growing, and a hovered banner lifts. Every effect is short, runs once per action, never blocks input and is off when the device asks for reduced motion (`web/js/ui/motion.js`; the map effects are in `main.js`).

"About this map" in the footer (or an `#about` link) opens a plain-text overview with links to the state, district and
ranking pages. The ⚖ button in the top bar (or a `#legal` link) opens the legal disclaimer: publicly available sources, good-faith presentation, no advice, no warranty. The home page opens the lens picker, with a one-line how-to, as a cue to explore; a link to a city, state, advisor or City View opens without it.

| | |
|---|---|
| ![MSME density lens](docs/screenshots/lens-msme-density.png) | ![City View: Tiruppur](docs/screenshots/cityview-tiruppur.png) |
| ![Clusters & crafts advisor](docs/screenshots/advisor-crafts.png) | ![SFURTI clusters and GI products around Varanasi](docs/screenshots/resources-varanasi.png) |
| ![Manufacturing advisor](docs/screenshots/advisor-manufacturing.png) | ![Leading manufacturing industry by district](docs/screenshots/lens-leading-industry.png) |

## The game metaphor

| Yield | What it is | Source |
|---|---|---|
| 🌾 Food | growth: MSMEs newly registered on Udyam in FY2025-26 | Ministry of MSME (Lok Sabha USQ 2479) |
| ⚙️ Production | manufacturing MSMEs registered on Udyam, FY2021-22 to FY2025-26 | Ministry of MSME (Lok Sabha USQ 2479) |
| 💰 Gold | gross value added by informal non-farm enterprises, ₹ a year | NSO, ASUSE 2025 district estimates |
| 🔬 Science | services MSMEs registered on Udyam | Ministry of MSME |
| 🎭 Culture | household-industry workers (weavers, potters, artisans) | Census of India 2011 |

- **Cities are districts.** There are 717 of them, named after their largest town. Delhi, Mumbai and Hyderabad merge
  several districts each. A banner shows the city's MSMEs registered on Udyam.
- **Top bar:** MSMEs registered, the five yields, and the women-owned share of informal firms.
- **Lenses (16):** MSME density, new MSMEs, momentum, makers' share, traders, small & medium; informal firms,
  productivity, wages, employers, formalised, women at work, women-owned; makers per 1,000 and leading industry (Udyam
  register); artisans.
- **Manufacturing depth (MSME-only):** what every district's MSMEs make, from the live Udyam register (4.6 crore
  units via the data.gov.in API, NIC 5-digit), as specialisations, badges, a leading-industry map and a "most
  specialised activities" table; jobs per maker by industry (May 2021 cohort); informal manufacturing by state
  (ASUSE 2025 via the MoSPI API); cluster facility centres (MSE-CDP); Census 2011 as a 2011 comparison. See
  [docs/MANUFACTURING_DEPTH.md](docs/MANUFACTURING_DEPTH.md). Rebuilding the Udyam data needs a free data.gov.in API
  key in `DATA_GOV_IN_API_KEY`.
- **Resources:** 512 SFURTI artisan clusters and 227 MSE-CDP cluster facility centres (Ministry of MSME), and 239
  GI-tagged crafts, handloom, foods and manufactured goods (GI Registry) placed in their districts.
- **Advisors:** MSMEs (Master of Guilds), Manufacturing (Master of Works), Informal economy (Treasurer), Workforce,
  Clusters & crafts, Explorer.

## Run it

```bash
python3 -m http.server 8791 --directory web     # then open http://127.0.0.1:8791
```

The built data (`web/data/`, about 3.6 MB) is included. To rebuild it from the publishers you need Python 3.11+
(standard library only) and poppler's `pdftotext` (`brew install poppler`), which reads the PDF tables:

```bash
python3 -m pipeline all          # fetch (cached in data/raw) → process → build web/data → check
python3 -m pipeline list         # sources and builders
python3 -m unittest discover -s tests
```

## Pages for search engines and readers without JavaScript

The map is drawn by JavaScript, which most crawlers and AI assistants do not run. `python3 -m pipeline seo` (also run
by `pipeline all`, after `build`) writes plain HTML from `web/data`, standard library only:

- `web/index.html`: an "About this map" section (findings, how to read the lenses, sources, licence; a dialog in the
  app, opened from the footer or `#about`, and the whole page without JavaScript) and JSON-LD (`Dataset`,
  `WebApplication`);
- `web/states/<slug>/`: every state and union territory; `web/districts/<slug>/`: the 150 districts with the most
  Udyam registrations that pass a completeness rule (`pipeline/seo/model.py`);
- `web/rankings/<slug>/` with CSVs in `web/downloads/`, an index at `web/explore/`, and `web/sitemap.xml`.

Ranking, state and district pages carry short answers to the questions people ask of these figures (which districts
have the most MSMEs, where registrations grow fastest, what a district's small manufacturers make, which clusters are
around it, a state's GI products and their districts): 40–80 words each, with the leading figures, the source and its
years, and links to the full table. A district's neighbours are the districts that share a hex edge with it on the map.
Each page's one `FAQPage` JSON-LD carries the same words.

Every figure is read from `web/data`, and the output is deterministic; `pipeline check` warns when the pages are older
than the data.

One file can't be fetched by script: `www.udyamregistration.gov.in` serves a certificate for a different host name.
The pipeline keeps TLS checks on and accepts the annexure PDF saved by hand at
`data/raw/udyam_districts/RSQ_2479_10082026.pdf` if its sha256 matches the pinned value.

## Live site

**https://saarthios.com/msme-india-map/** · made by [SaarthiOS](https://saarthios.com) · made in India. The deployment (a
hardened static container behind the edge proxy) is described in [deploy/README.md](deploy/README.md).

## Launch trailer

`http://127.0.0.1:8791/dev/trailer.html` renders the 36-second 1080p launch trailer frame by frame, in the browser,
with the app's own renderer and data (WebCodecs H.264 + AAC and a small MP4 writer; nothing to install). Press
**Render**, then **Download MP4**. `?format=vertical` gives the 1080×1920 cut for Reels and Shorts: the same shots, music and timing, re-framed for a tall screen with every line of text inside the platforms' safe area (clear of the top bar, the caption over the bottom and the buttons on the right). Rendered copies: `docs/launch/india-msme-trailer.mp4` (16:9) and `docs/launch/india-msme-trailer-vertical.mp4` (9:16).

The trailer is adapted from usaciv's (MIT): the same eight-shot structure and its score, composed and synthesised in
code (`web/dev/trailer/score.js`) and timed to the cuts. The shots, retold for India's MSMEs
(`web/dev/trailer/storyboard.js`): the title as districts light up, fastest-growing first; the momentum headline
(new MSMEs up 1.7× in three years; Meghalaya, Arunachal Pradesh, Telangana); the district with the most MSMEs (Pune);
three lenses (women-owned, formalised, artisans); SFURTI clusters, facility centres and GI products in Tamil Nadu's
Kongu belt; Varanasi's City View (16 GI products, silk); the top five states; the end card. Every number is read
from `web/data` at render time. Set `CONFIG.url` at the top of the storyboard once the site is live, and render
again. `web/dev` is left out of the deploy package.

**Daily Reels.** `dev/trailer.html?reel=<id>` renders one of 12 short vertical Reels (15–22 s, 1080×1920) for the
launch calendar, one region or theme a day:
- the Northeast surge;
- Uttar Pradesh;
- how it was built;
- women owners;
- guess the state;
- Maharashtra and Gujarat;
- Telangana and Andhra Pradesh;
- crafts and GI;
- the East;
- the South;
- the informal economy;
- the centre and north.

The storyboards are in `web/dev/trailer/reels.js`. Each opens on its hook number, flies to the places it names and ends on the site's address. The Reels use the trailer's renderer, data and score, and every number is read from `web/data`. A Reel whose claim ("the most of any state") no longer holds in the data refuses to build.

## Status

The **MVP** is done:
- terrain, states, rivers and neighbours on the official outline;
- 717 district cities with yields;
- 16 lenses;
- city panel, City View, state panel and the top-bar reports;
- Almanac with sources;
- the quality gate (`pipeline check`: 40 pass, 0 fail).

Phase 2 so far:
- ODOP-based city specialisations and badges ("Lock & Hardware town", "Chikankari town");
- MSME figure rows in the City View (activity, hiring, formalisation, owners);
- five MSME advisors;
- SFURTI clusters and GI products as resources;
- highways and railways as base-map texture.

On 2026-11-29 everything that was not an MSME measure was removed (population, literacy, castes, farm work, GSDP,
power plants, land cover lenses, wonders, airports): see [docs/MSME_FOCUS_AUDIT.md](docs/MSME_FOCUS_AUDIT.md).

Next steps are in [docs/PLAN.md](docs/PLAN.md):
- MSE-CDP clusters, and MSME credit (MUDRA, PMEGP) and delayed payments (Samadhaan) if their data can be read;
- more GI products placed in districts;
- India-specific capital art.

## Data and credits

The sources are listed with URLs, checksums and caveats in the in-app Almanac (`web/data/sources.json`) and in
[docs/INDIA_SOURCES.md](docs/INDIA_SOURCES.md):
- Ministry of MSME (Udyam, MSME Dashboard, SFURTI, MSE-CDP, ODOP via DPIIT);
- NSO / MoSPI (ASUSE 2025: district report and the eSankhyiki API);
- GI Registry (IP India);
- Census of India 2011 (B-18 manufacturing workers by industry; household industry; population as the per-1,000
  denominator);
- geoBoundaries and DataMeet (boundaries, ODbL / CC BY);
- Natural Earth (India point of view);
- NOAA ETOPO 2022;
- NASA MODIS land cover;
- GeoNames (CC BY 4.0).

The map follows India's official boundary. The code is MIT (see [LICENSE](LICENSE)); the data keeps its publishers'
terms. The look is inspired by 4X strategy games, but every glyph is drawn in code. The project is not affiliated
with any game publisher or with the Government of India.
