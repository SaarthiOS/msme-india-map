# usaciv — map engine & art spec (render.md)

Source: `src/usaciv/web/` (byte-identical to https://karpathy.ai/usaciv/). All paths below are relative to `web/`.
Every constant is quoted from code; `file:line` refs are to that tree. Scope: `index.html`, `js/main.js`, `camera.js`,
`hex.js`, `world.js`, `terrain.js`, `color.js`, `format.js`, `icons.js`, `render/{map,banners,overlays,snapshot}.js`,
`render/art/{terrain,water,city,improvements,sites,people,sprites,lod}.js`, `css/style.css` (visual language only).

---------------------------------------------------------------------------------------------------------------------

## 0. Conventions and units (read first)

| Quantity | Meaning |
|---|---|
| world units | **km**, origin top-left of the world rectangle, **y down**. World size from `world.json` (`width` 5002.0, `height` 3301.7, `margin` 200). |
| `R` | hex radius in km (`world.grid.radius` = **25**). Grid is 117 cols × 90 rows = 10 530 cells. |
| `W`, `H` | `W = √3·R` (column pitch ≈ 43.3 km), `H = 1.5·R` (row pitch 37.5 km). |
| `s`, `cam.scale` | css px per km. |
| `Rpx` | hex radius in css px = `R·s`. **Every zoom threshold in the code is an `Rpx` value.** |
| `dpr` | `window.devicePixelRatio`. Device px = css px × dpr. |
| `upx` | (art sprites) device px per art unit; terrain art unit = 1 R. |
| world transform | `ctx.setTransform(dpr*s, 0, 0, dpr*s, -x0*dpr*s, -y0*dpr*s)` for a canvas whose top-left is world `(x0,y0)` (map.js:104); on the main canvas `(dpr*s, 0,0, dpr*s, dpr*(w/2 - camX*s), dpr*(h/2 - camY*s))` (main.js:238). |
| screen transform | `setTransform(dpr,0,0,dpr,0,0)` → css px. |

Real numbers for intuition (computed from shipped world.json): land bbox ≈ 4597 × 2863 km. Home fit on a 1440×900
laptop: `s ≈ 0.273`, **Rpx ≈ 6.8**; 1920×1080: Rpx ≈ 8.6; portrait phone 390×844: Rpx ≈ 1.7 (×1.3 portrait zoom ≈ 2.2).
`cam.maxScale = 6` → max **Rpx = 150**. So at home view the map is in LOD "far" with almost no glyphs; the art is
designed to bloom as you zoom.

Cell data used by the renderer (`world.json` v2): `owner[]` (state index ≥ 0, `-1` = WATER, `-2` = FOREIGN land),
`elev[]` (m mean), `elev_max[]` (m, highest sample), `water[]` (0 land, 1 ocean, 2 coast, 3 lake), `relief[]`
(0 flat, 1 hills, 2 mountains, 3 peaks), `cover[]` (0..11, see §4.1), `pct{forest,crop,pasture,grass,shrub,wetland,
developed}[]` (0..100 shares), `tables`, `states[{fips,abbr,name}]`, `rivers[{name,rank,pts:[x,y,...]}]` (60 rivers),
optional `projection{min_x,max_y,margin}` (**absent in the shipped file**; see §12).

---------------------------------------------------------------------------------------------------------------------

## 1. Boot sequence

### 1.1 HTML shell (`index.html`)
* `<head>`: title/description/OG/Twitter meta (all "United States"), inline SVG data-URI favicon (dark disc `#120d06`,
  gold ring `#c9a45c`, blue face `#2a4d8f`, cream 5-point star `#f8f0d8`) (index.html:9), `theme-color #131e2a`,
  one stylesheet `css/style.css`. No fonts are loaded (system serif/sans stacks only).
* `<body>` static DOM (index.html:30-84): `header#topbar` (`.brand` ★ + "United States", `#yields`, `.spacer`,
  `.search` combobox, `#turn`, buttons `#btn-share`, `#btn-help`, `#btn-pedia`), **`canvas#map`** (the only map
  canvas, full-screen fixed), `#tooltip`, `aside#city-panel.panel`, `#lens-area` (`#lens-picker`, `#legend`,
  `#lens-dock` with `#btn-res`, `#lens-quick`, `#btn-lenses`), `#minimap-wrap > canvas#minimap`, `#btn-minimap`,
  `#search-results`, `#share-pop`, `#yield-report`, `#toast`, `#announce` (sr-only live region), modals `#pedia`,
  `#help`, and **`#loading`** ("Surveying the land…").
* One script: `<script type="module" src="js/main.js">` (deferred by module semantics; DOM is ready).

### 1.2 Module load (main.js:1-23, 42)
Static imports pull the whole engine synchronously: camera, world, render/map (→ art/terrain, art/city, art/water,
art/lod, art/sprites, icons), render/banners (→ **ext/cityView/fmt.js**), render/overlays, ui/* (topbar, tooltip,
lenses, cityPanel, statePanel, infoPanel, pedia, yieldReport, minimap, icon), app/* (search, api, share, help),
ext/index.js (loader only). Not statically imported: `render/snapshot.js` — kicked off at module evaluation as
`const snapshotModule = import("./render/snapshot.js").catch(() => null)` (main.js:42) so it downloads in parallel with
the data; awaited inside `main()` after `prepareWorld`.

### 1.3 `main()` (main.js:52-1271), in order
1. **Data fetch** (main.js:53-56): one `Promise.all` of `loadJSON(name)` = `fetch("data/<name>.json")`:
   required `world`, `cities`, `nation`; optional (`optional=true` → `null` on any error) `lenses`, `sources`,
   `resources`, `states`. A required failure rejects → error screen (1.5).
2. `lensFile = lenses?.lenses ? lenses : {vintage:"", groups:[], lenses:[]}`.
3. **`w = prepareWorld(world, cities, {resources})`** (world.js:13-111) — all derived render data, once (see §4.2).
4. `state` object (main.js:59-63): `{cities, lens:null, band:null, hoverCell:-1, selectedCity:null,
   selectedState:null, showResources:!!w.resources, highlight:null, resourceFilter:null}` (+ later
   `bannerBounds`, and extension-set `bannerFocus`, `cityBadges`).
5. `await snapshotModule`.
6. `canvas#map` 2D ctx; `cam = new Camera(world.width, world.height)`; Minimap, Pedia, Help constructed.
7. Static cache objects (main.js:105-121), warm-up state (155-202), draw/frame functions, home view helpers, dock
   logic, lens dock (`initLensDock`), URL hash state (`createHashState`, main.js:609-655), search, toast, `createUi`,
   share (`initShare`), yield reports, resource/minimap toggles, map-toggle menu, pointer/wheel/keyboard listeners,
   `window resize` + `visibilitychange → resize`.
8. **Extension API** object `app` filled (main.js:1169-1253) and exposed as `window.__app`.
9. **Go** (main.js:1257-1270):
   ```
   renderTopbar(nation);
   resize();            // dpr, canvas size, cam.resize, home() fit, requestDraw()
   setLens(null);       // applyLens(w, null) → w.colors = terrain colours; dock render; minimap rebuild
   dock.render(null, null);
   url.applyCurrent(true);   // #lens= / #city= / #state= / #at= applied AFTER the home fit (at.z is relative to it)
   document.getElementById("loading").remove();
   requestAnimationFrame(() => setTimeout(kickEager, 0)); setTimeout(kickEager, 400);  // eager data
   installExtensions(app);   // not awaited
   ```
   The first frame paints on the rAF queued by `resize()`/`setLens()`.
10. **Eager data** after first frame: `EAGER_DATA = ["infrastructure", "military", "wonders", "trade"]`
    (main.js:38), each via `app.loadData(name)` (memoised promise, emits `"data"` event, fills `app.data[name]`).
    The 400 ms timer backs up rAF (which never fires in a background tab). Everything else (`counties`, `districts`,
    `citizens`, `disasters`…) is lazy: `app.loadData(name)` on demand; names must match `/^[a-z0-9_-]+$/`.
11. **Extensions** (`ext/index.js`): `MODULES = ["./cityView/index.js", "./advisors/index.js", "./layers/index.js"]`,
    all `import()`ed in parallel, `install(app)` awaited **in list order**; a missing folder logs `console.info`
    and is skipped; a throwing install logs an error and the rest continue; then `app.extensions = [...]` and
    `app.emit("extensions", installed)`. `ext/layers` registers the static layers in §2.3.

### 1.4 Loading screen
`#loading` (style.css:435-438): `position:fixed; inset:0; display:grid; place-items:center; z-index:50;
background:#0c2238; font: 22px serif stack; letter-spacing:.2em; text-transform:uppercase; color:#ecd08e`.
Removed (not hidden) once the first view is set up.

### 1.5 Error
`main().catch` (main.js:1273-1279): `#loading.error` (15px, no letterspacing/uppercase, padding 40px) with text
`Could not load the map data (<msg>). Run "uv run python -m pipeline all" and serve web/ over HTTP.`

---------------------------------------------------------------------------------------------------------------------

## 2. Render architecture

### 2.1 Two layers
1. **Static layer** (`render/map.js drawStatic`, map.js:96-225): everything that depends only on view, lens, band and
   toggles — ocean, tiles, terrain art, shore, rivers, borders, city tiles, ext static layers, edge fog, resource
   icons, state names. Rendered into an **offscreen canvas cache** and blitted.
2. **Per-frame overlay** (main.js `draw`, main.js:209-251): selection/hover (map.js `drawOverlay`), highlight
   (overlays.js), registered overlays, **city banners** (screen space, each banner is itself a cached sprite), minimap.

### 2.2 The static cache (main.js:102-149, 209-235)
* `cache = {cv: <canvas>, key, vp, hits:{resources:[]}}`.
* `CACHE_MARGIN = 160` css px rendered beyond **each** viewport edge (so short pans are pure blits).
  `vp = {x0: v.x0 - m + ox, y0, x1, y1, s, dpr, cssW: cam.w + 320, cssH: cam.h + 320}` with `m = 160/s` km.
  Canvas size `ceil(cssW*dpr) × ceil(cssH*dpr)` (only reallocated when the size changes).
* **Cache key** (main.js:119-121):
  ```
  `${lens?.id ?? "terrain"}|${band?band.join(","):""}|${showResources?1:0}|${dpr}|${cam.w}x${cam.h}`
  + `|${selectedCity?.id ?? ""}|${resourceFilterSig(resourceFilter)}|${layersSig()}`
  layersSig = staticLayers.map(l => `${l.id}:${visible?1:0}:${visible && l.sig ? l.sig() : ""}`).join(";")
  ```
  Camera position/zoom is **not** in the key; coverage + zoom ratio are tested separately.
  `app.invalidate()` / (un)registering a static layer sets `cache.key = null`.
* **Re-render rule** (main.js:213-225), every frame:
  ```
  covers  = sameKey && view ⊂ cache.vp
  ratio   = cam.scale / cache.vp.s
  settling = cam.moving || gestureZoom
  if (!covers || (!settling && |ratio-1| > 1e-3) || ratio > 2) renderStatic(pan)
  ```
  i.e. while zooming (wheel ease, flight, pinch) the old cache is blitted **scaled** (`drawImage(cache.cv, dx, dy,
  cssW*k, cssH*k)`, `imageSmoothingEnabled = true`) and only re-rendered when the zoom settles, the view leaves the
  cache, or a zoom-in exceeds 2× (too blurry).
* **Pan lead** (`PAN_LEAD = 0.6`, main.js:47, 129-131, 221-223): a pure pan (same key, same scale, no pinch) that ran
  off the cache passes `lead = [-1|0|1, -1|0|1]` (direction it ran off); the new cache is shifted `0.6·margin`
  that way (same size), so steady pans re-render less often.
* After a non-settling re-render → `scheduleWarm()` (2.6).
* Blit (main.js:229-235): clear to `OCEAN_BG` in identity transform, then `setTransform(dpr,…)`, `drawImage` of the
  cache at `cam.toScreen(vp.x0, vp.y0)`.
* Hit data from the static pass is stored in **km** (`cache.hits.resources = [{item, x, y, r(css px)}]`) so hit tests
  and highlight rings stay correct while the cache is blitted panned/scaled (main.js:860-869 multiplies `r` by
  `cam.scale / cache.vp.s`).

### 2.3 Static z-steps (map.js:35-37, 96-225)
`Z = {WATER:10, LAND:20, GRID:30, GLYPHS:40, RIVERS_BORDERS:50, CITIES:60, FOG:70, RESOURCES:80, LABELS:90}`.
Registered static layers (`{id, z, draw(ctx, vp, w, o), visible?, sig?, minRpx?, maxRpx?, warm?, hit?, tooltip?,
click?, snapshot?}`) are sorted by z (stable) and drawn by `upTo(z)` = "all not-yet-drawn layers with `layer.z < z`",
called before each step. Hence **a layer with z == step draws right after that step**. Each layer draw runs in
`ctx.save()`, world transform, try/catch (first error per layer logged once via WeakSet, then skipped), `restore()`.
Layer `o` = `{Rpx, s, dpr, lod, lens, selectedCity, showResources, snapshot, app, cells, range, world(), screen(),
toScreen(x,y)}` (map.js:61-74). `layerActive(l, Rpx)`: `minRpx <= Rpx < maxRpx` and `visible() !== false`.

Exact sequence of `drawStatic`:

| # | Step | What (details in §4–§7) |
|---|---|---|
| 0 | clear | identity transform, fill `OCEAN_BG = #0d2a47` whole canvas; world transform. `cells` = all cells in `grid.range(vp)` row-major. |
| – | `upTo(10)` | |
| 1 | WATER | water tiles (filled hexes, colour `w.colors[i]`), then `drawWater` (tile blending, ocean texture, lakes, shelf, crests, glints) — **queues** the shore pass |
| – | `upTo(20)` | |
| 2 | LAND | land tiles; if `w.dim` (lens band) → `drawBandEdge` |
| – | `upTo(30)` | |
| 3 | GRID | hex grid lines, land only, if `Rpx > 11` |
| – | `upTo(40)` | |
| 4 | GLYPHS | `drawTerrainGlyphs` if `!lens && Rpx > GLYPHS_MIN_RPX (7)` |
| – | `upTo(50)` | |
| 5 | RIVERS_BORDERS | `save; clip(rect 0,0,W,H)`; `drawRivers` (first runs the **queued shore pass**), `drawBorders`; `restore` |
| – | `upTo(60)` | ext: roads 55, rail 56, protected 57, restricted 58 |
| 6 | CITIES | `drawCityTiles` (city tiles/dots + metro spill tiles) |
| – | `upTo(70)` | ext: hubs (ports/airports) 65, forts 66, wonders 67, plates 68 |
| 7 | FOG | `drawEdgeFog` (unless `opts.edgeFog === false`) |
| – | `upTo(80)` | |
| 8 | RESOURCES | screen transform; `drawResources` if `showResources && w.resources`; returns hits |
| – | `upTo(90)` | ext: trade routes 85 |
| 9 | LABELS | screen transform; `drawStateLabels` (unless `opts.labels === false`) |
| – | `upTo(∞)` | |

Ext layer registrations (ext/layers/layers.js:45-155): `roads z55 minRpx 10`, `rail z56 minRpx 10`, `protected z57
minRpx 3`, `restricted z58 minRpx 3`, `hubs z65 minRpx 10`, `forts z66 minRpx 8`, `wonders z67 minRpx 2.4`, `plates
z68 minRpx 30`, `trade z85 minRpx 2`. (Their art lives in `render/art/improvements.js` and `sites.js`, §5.6.)

### 2.4 LOD tiers (render/art/lod.js)
`lodFor(Rpx) = Rpx < 10 ? "far" : Rpx < 22 ? "mid" : Rpx < 44 ? "near" : "close"`; `LOD_MIN_RPX = {far:0, mid:10,
near:22, close:44}`; `atLeast(lod, min)` by order `[far, mid, near, close]`. Many modules also use raw Rpx thresholds:

| Rpx threshold | Effect (file:line) |
|---|---|
| `< 2.4 / 2 / 3` | ext wonders / trade / protected+restricted hidden |
| `< 2.5` | no resource icons at all (map.js:356) |
| `< 4` | coast drawn as hex-edge stroke `rgba(240,226,180,.5)` 1.1px; shore lobes off (map.js:338, water.js:561) |
| `< 5` / `< 8` / `< 14` / `< 24` / `< 40` / `< 70` | banner population floor 2e6 / 7e5 / 2.5e5 / 1.5e5 / 1e5 / 4e4 / else 0 (banners.js:560-562) |
| `< 6` | no water-tile blending; ocean waves alpha .55 (`<10`: .75) |
| `< 6` / `< 9` | city tiles hidden unless pop ≥ 1e6 / ≥ 2.5e5 (city.js:81) |
| `≤ 7` | no terrain textures/fields/stamps (`GLYPHS_MIN_RPX = 7`) |
| `< 8` | compact banner layout |
| `8` | ext forts on |
| `< 9` | all cities are dots; `<18` dots if pop < 2.5e5; `<26` dots if pop < 1e5 (city.js:50-51) |
| `10` | LOD mid; roads + main rail + ports/airports on |
| `< 11` | resource "overview" mode (2 per state); `> 11` grid lines on, alpha `min(.14,(Rpx-11)*.012)` |
| `13→22` | state names fade out: `alpha = smoothstep(8,13,labelPx)·(1 - smoothstep(13,22,Rpx))` |
| `18` | major highways, secondary rail |
| `22` | LOD near |
| `> 24` | banner yield row; resource `+N` badges (`>= 24`) |
| `< 26 / < 42 / else` | 1 / 2 / 3 resource icons per cell |
| `30` | road/rail detail (cobbles, sleepers); ext name plates |
| `< 34 / < 56` | village house count 6 / 8 / else 10 |
| `44` | LOD close |

### 2.5 Sprite caches (four independent ones)
| Cache | File | Key / bucket | Budget |
|---|---|---|---|
| Art sprites (terrain stamps, water depth blob, ext sites/improvements) | art/sprites.js | `${key}@${upx}`; `upx = bucketPx(v,{min,max}) = 2^(round(log2(clamp(v))·4)/4)` → **quarter-octave buckets**, so a sprite is never rescaled > ~9% | `BUDGET_PX = 24e6` device px (~96 MB); LRU (Map order), evicts down to 80% |
| Pattern tiles | art/sprites.js `makePattern` | tile canvas by `${key}\|${sizePx}\|${dpr}`; `CanvasPattern` per ctx (WeakMap) | unbounded (few) |
| City tiles | art/city.js:1485-1547 | `${seed}\|${class}\|${rgb}\|${capital}\|${RpxB}\|${detail}\|${kS}\|${R}`; `RpxB = bucket(Rpx,4)`, `kB = bucket(kDev,6)` with `bucket(v,steps) = 2^(ceil(log2 v·steps − 1e-9)/steps)` (rounds **up**, ≤ 12% downscale) | main `14e6` px; "big" (R·k > 220 device px) separate `12e6` px with 500 ms keep-alive; > 480 device px painted directly, no cache |
| Banners | banners.js:502-532 | `${id}\|${layout}\|${tiered}\|${selected}\|${scale}\|${rgb}\|${width}\|${ptr}\|${badge}`; scale = `max(.5, round(hypot(a,b)·4)/4)` | 500 entries LRU |
| Icons | icons.js:1272-1306 | `${key}\|${size}\|${scale}\|${medallion}\|${shadow}\|${bg}\|${ring}\|${color}\|${pips}`; size bucket 0.5 px, scale bucket 0.25; > 256 device px painted directly | 1200 entries LRU |

`getSprite(key, upx, box, paint)` (sprites.js:49-75): canvas `ceil((x1-x0)·upx) × ceil((y1-y0)·upx)`, transform
`(upx,0,0,upx,-x0·upx,-y0·upx)`, `lineCap/lineJoin = "round"`, `paint(g, upx)` draws in art units; returns
`{canvas, x0, y0, w, h, px}`. `drawSprite(ctx, spr, x, y, k)` = `drawImage(canvas, x + x0·k, y + y0·k, w·k, h·k)`
(k = user units per art unit; terrain uses `k = R·scaleJitter`). `rng(seed)` = mulberry32 (sprites.js:120-128).

### 2.6 Idle sprite warm-up (main.js:151-202, map.js:263-294)
`WARM_STEPS = [1.25, 0.8]`, `WARM_STRIPS = 6`. After each settled re-render: for each step `s' = clampScale(scale·f)`
(skip if within 5% = at a limit), split the would-be cached viewport (view + margin at `s'`) into 6 horizontal strips →
job list. `requestIdleCallback(run, {timeout: 2000})` (fallback `setTimeout(…,250)` with `timeRemaining = 12`). Each
idle slice runs `warmSprites(scratchCtx, vp, w, opts)` on an **8×8 scratch canvas** (every stamp lands off-canvas;
only the sprite caches get painted) while `deadline.timeRemaining() > 6`. It paints terrain glyph sprites (unless
lens), city tile sprites, and calls `layer.warm()` for registered layers. Abandoned if the document is hidden, the
camera moves, a pinch is active, or `warmSig = "${x},${y},${scale}|${cacheKey()}"` changed. Terrain stamp *plans*
for those zooms are cached too (§4.4), so the next wheel notch is mostly blits.

### 2.7 Culling
* Cells: `grid.range(x0,y0,x1,y1)` → rows `floor(y0/H)-1 .. ceil(y1/H)+1`, cols `floor(x0/W)-1 .. ceil(x1/W)+1`
  (hex.js:42-47), over the cached (margin-inflated) viewport.
* Terrain stamps: skipped when the sprite rect is outside the canvas in user units (`visibleBounds` from inverse
  transform, terrain.js:132-141).
* City tiles: only cities within `3R` of the vp (map.js:232-238); big city tiles also skipped if wholly off-canvas.
* Shore: loops are chunked into ≤ `CHUNK = 48` points with bboxes, culled with `1.5R` pad; rivers by bbox with
  `2·mouthWidth` pad; roads/rail in ~300 km tiles; trade routes by bbox + 40 px.
* State labels: skipped if anchor is beyond `-600..cssW+600` × `-200..cssH+200` px.
* Banners: skipped if `sx < -200 || sy < -80 || sx > w+200 || sy > h+100` (css px).

### 2.8 DPR handling
* `resize()` (main.js:349-360): `dpr = devicePixelRatio || 1`; `canvas.width = round(innerWidth·dpr)`, same for height;
  css size via CSS (`#map {position:fixed; inset:0; width:100%; height:100%}`). Called on `resize` and on
  `visibilitychange` (when shown). dpr is part of the cache key.
* All world drawing multiplies the transform by dpr; css-px line widths are given as `px/s` in world units.
* Sprites are sized from `ctx.getTransform()` (device scale), never from dpr directly; banners, icons and city tiles
  snap their top-left to the device pixel grid: `dx = (round(a·dx + e) − e)/a` (banners.js:661-664,
  icons.js:1342-1346, city.js:1594-1596).
* Texture/field patterns are built at dpr and power-of-two zoom buckets (§4.3).

### 2.9 "No continuous animation" rule
* Frames are **only on demand**: `requestDraw()` queues one rAF (main.js:283-288). `frame(now)`: `dt = lastFrame ?
  (now-lastFrame)/1000 : 1/60`; `moving = cam.step(dt)`; `draw(moving)`; if moving → next rAF.
* The only time-based effect is the **selected state's border pulse**: runs for `SELECT_ANIM_MS (map.js:648) =
  round(420·(3π − asin(0.2))) ≈ 3874 ms` after selection, then rests on a still frame (pulse value 0.6 = the
  reduced-motion value, so the hand-off is seamless). While it runs main re-draws via `setTimeout(…, 33)`
  (`SELECT_ANIM_MS = 33` in **main.js:49 — same name, different meaning**: frame interval ≈ 30 fps). Disabled under
  `prefers-reduced-motion: reduce`. An idle map draws nothing. Trade routes, water, etc. are static.
* `"camera"` events throttled to ≥ 100 ms apart plus a trailing one 120 ms after settling (main.js:899-915).

---------------------------------------------------------------------------------------------------------------------

## 3. Camera (`camera.js`, main.js view code)

### 3.1 Model
`Camera(worldW, worldH)`: `x, y` = world km at screen centre; `scale` (css px/km); `w, h` css viewport; `minScale = 0.05`,
`maxScale = 6`; `zoomTarget {scale, sx, sy}`; `flight {path, x1, y1, s1, t, ms}`; `pan {x, y}` (px/s);
`fitScale` (home fit scale, URL zoom is `log2(scale/fitScale)`).
* `toScreen(x,y) = ((x−cx)·s + w/2, (y−cy)·s + h/2)`; `toWorld` inverse; `view()` = world rect of the screen.
* `clampScale(s) = min(maxScale, max(minScale, max(1e-4, s)))`.
* `clamp()`: centre clamped to `[0,worldW] × [0,worldH]` (the view may show off-world fog).
* `moving = !!(zoomTarget || flight || pan.x || pan.y)`.
* `fit(x0,y0,x1,y1,pad=40)` exists (sets `minScale = s·0.6`) but main.js uses its own home framing (3.2).

### 3.2 Home fit & zoom limits (main.js:290-347)
* `landBox` = bbox of all cells with `owner ≥ 0` (cell centres ± R); fallback `HOME_M = 190` km inset.
* `visibleArea(panelOpen, docks)`: desktop `{x0: min(dockL, x1−100), y0: TOPBAR_H=40, x1: w − dockR − (panel && w>760 ?
  PANEL_W=394 : 0), y1: h}`; mobile (`max-width:700px`) `{0, 40, w, sheet ? h·0.45 : h−56}`.
* `fitIn(a, padFrac=.1)`: `padX = min(HOME_PAD_X=92, width·padFrac)`; `s = min((aw − 2padX)/landW, (ah − 2·HOME_PAD_Y=26)/landH)`.
  `HOME_PAD_X` leaves room for ~120 px coastal banners.
* `homeView()`: `fs = fitIn(visibleArea(false,false))`; portrait phone (`w ≤ 700 && h > 1.15w`) → `s = fs·1.3`
  (`PORTRAIT_ZOOM`); centre the land bbox in the *visible area* (not the canvas).
* `updateMinScale`: `minScale = min(fs·(portrait ? 0.9 : 0.6), docksOpen ? fitIn(visibleArea(false,docks),0.08)·0.9 : ∞)`.
* Until the user moves the map, every resize re-runs `home()`.
* `focusCity`: fly to city cell at `min(maxScale, max(scale, 0.8))` (Rpx ≥ 20). `focusState`: state bbox fit with
  36 px pad, `min(2.2, max(fitScale, s·0.85))`. `fitBounds(...)`: default 24 px pads, `s ≥ 20 px` box, clamped.

### 3.3 Input (main.js:916-1133)
| Input | Behaviour |
|---|---|
| Drag (1 pointer) | `pointerdown` → `cam.stop()`; moves accumulate `\|dx\|+\|dy\|`; once > 4 px: `.dragging` cursor, `cam.panBy(dx,dy)` (immediate, **no inertia/momentum** on release). |
| Pinch (2 pointers) | immediate `cam.zoomAt(midpoint, dist/prevDist)` + `panBy(midpoint delta)`; `gestureZoom = true` (cache blitted scaled; re-render on release). Never a tap. |
| Wheel | `delta = deltaMode 1 ? dy·30 : deltaMode 2 ? dy·400 : dy`; `factor = exp(−clamp(delta, −300, 300)·0.0022)`; `cam.zoomBy(pointer, factor)` (eased). One mouse notch (≈100) ≈ ×1.25. `passive:false`, `preventDefault`. |
| Double click / tap | two taps < `DOUBLE_MS = 260` ms and < 12 px apart → `zoomBy(point, 2)`; single taps resolve after 260 ms (click priority: static-layer `click()` → `"mapclick"` handlers → mode-layer click → city (banner or city cell) → state → clear). |
| Keys | arrows/WASD held → `cam.pan` = ±`PAN_SPEED = 750` px/s (constant, in `step`, dt capped 0.1 s); `+`/`=` ×1.5, `-`/`_` ÷1.5 eased around centre; `/` or Ctrl/Cmd-K search; `?` help; `l`/`L` cycle lens; `r` resources; Esc closes the topmost thing. |

### 3.4 Easing
* **Eased zoom** (`zoomBy` + `step`): factors accumulate into `zoomTarget.scale`; each step `k = 1 − exp(−dt·14)`
  ("~90% of the way in 160 ms"), `zoomAt(anchor, ratio^k)`; snaps when `|ln ratio| < 0.002`. Anchor = pointer, so the
  world point under the cursor stays fixed.
* **flyTo(x, y, scale, ms=700)** (camera.js:91-97, 157-184): van Wijk & Nuij "smooth and efficient zooming and
  panning" in (centre, view-width) space with `RHO = 1.3` (< √2: zooms out a little less than optimal). Path length
  `S`; duration `dur = min(max(ms, 2400), max(ms, S·520))` (long trips up to ~2.4 s). Time warp:
  `easeInOut(t) = t<.5 ? 4t³ : 1 − (−2t+2)³/2` (cubic). Scale during flight = `max(minScale·0.85, w / pathWidth)`.
  Degenerate (same centre) case: pure exponential zoom. App defaults: `app.flyTo` 750 ms, URL changes 650 ms, dock
  reframes 350–450 ms.
* Any drag/pinch/wheel/key cancels a flight (`panBy`/`zoomBy` null the flight; pointerdown `stop()`s everything).

---------------------------------------------------------------------------------------------------------------------

## 4. Terrain: world prep, tile colours, terrain art

### 4.1 Tables (`terrain.js`)
`DEFAULT_TABLES` (merged under `world.tables` by id via `resolveTables`):
| water id | name | colour |
|---|---|---|
| 0 | Land | – |
| 1 | Ocean | `#1b4266` |
| 2 | Coast | `#2d6d97` |
| 3 | Lake | `#3a80b0` (then repainted `LAKE_RGB [64,146,202]`, §4.6) |

| cover id | key | colour |
|---|---|---|
| 0 | none (Unknown; also all FOREIGN land) | – (→ elevation ramp) |
| 1 | forest_deciduous | `#4f7a35` |
| 2 | forest_evergreen | `#2f5f3a` |
| 3 | forest_mixed | `#436d36` |
| 4 | scrub (Scrub & desert) | `#b8a26a` |
| 5 | grassland | `#9fb35a` |
| 6 | pasture (Pasture & hay) | `#a8b862` |
| 7 | cropland | `#c2b65c` |
| 8 | wetland | `#4f7f68` |
| 9 | urban | `#8c8780` |
| 10 | barren | `#b9ab94` |
| 11 | ice (Ice & snow) | `#e8eef2` |

Relief: 0 Flat, 1 Hills, 2 Mountains, 3 Peaks. `COVER` enum names fixed by the data contract (terrain.js:42-45).
Elevation ramp for cover 0 / foreign / v1 (`elevColor`, terrain.js:59-75), piecewise linear:
`-100 #5d8a39 · 250 #7c9744 · 700 #a39c58 · 1400 #b09366 · 2200 #9a8068 · 3000 #8c8078 · 3800 #d8dde0`.
`OCEAN_DEEP = #0d2a47` (also the page/canvas background).

### 4.2 `prepareWorld` (world.js:13-111) — computed once
1. `grid = makeGrid(world.grid)`; v1 `terrain` codes normalised to v2 `water/relief` arrays.
2. **Hill-shade** `shadeK[i]` (light from NW): with `e(j) = elev[j]` (or own elev if j is off-grid or water)
   ```
   dzx   = e(E) − e(W)
   north = (e(NW)+e(NE))/2 ; south = (e(SE)+e(SW))/2
   illum = dzx/(2W) + (south − north)/(3R)          // m per km
   shadeK = clamp(illum·0.03, −0.32, 0.32)           // used as shade(c, k): +lighten / −darken
   ```
3. **State colours** (greedy graph colouring): adjacency from directions 0..2 (symmetric); order states by degree desc;
   start at palette index `(s·5) % 12`, step +1 until not used by a neighbour. `STATE_PALETTE` (color.js:29-32):
   `#d8483f #3b7dd8 #e2b23a #3aa865 #9a58d0 #e57c32 #2fb3b0 #d9549b #8cb83a #5b6fd8 #b8653a #56c1e6`.
4. **Border segments** (world.js:62-95): for every owned cell edge whose neighbour has a different owner (incl. water,
   foreign, off-grid): `bands[state]` gets an 8-number quad `[outer edge a→b, inner edge at 1−INSET]` with
   `INSET = 0.16`; plus line lists: `stateLines` (both owners ≥ 0, emitted once by `j > i`), `nationLines` (neighbour
   FOREIGN), `coastLines` (neighbour water/off-grid). `foreignCoast` (foreign↔water) is computed but only for foam.
5. `cityByCell` (first city per cell), `coverRGB`, `waterRGB`, `terrainColors`, `stateLabels`, `resources`.

### 4.3 Flat tile colour (world.js:117-164) — `w.terrainColors[i]`
```
landRGB(i):
  c = cover>0 && coverRGB[cover] ? coverRGB[cover] : elevColor(elev)
  if cover>0 && pct: c = mix(c, weightedMean(coverRGB[PCT_COVER[k]] by pct[k][i]), 0.3)
      PCT_COVER = {forest:3, crop:7, pasture:6, grass:5, shrub:4, wetland:8, developed:9}
  if cover>0: t = clamp((elev−300)/2800); c = mix(c, [176,160,128], t·0.28)      // high country dustier
  relief≥2: c = mix(c, relief==3 ? [200,204,208] : [128,116,102], relief==3 ? .45 : .32)
  relief==1: c = shade(c, −0.05)
terrainRGB(i):
  ocean(1): mix(#1b4266, OCEAN_DEEP, clamp(−elev/4000))
  coast(2): shade(#2d6d97, clamp((elev+100)/1500, −0.08, 0.06))
  lake(3):  #3a80b0
  land:     c = shade(landRGB, (hash01(i,7) − 0.5)·0.08 + shadeK[i])        // ±4% per-cell jitter + hillshade
            FOREIGN: c = mix(shade(desaturate(c,0.6), −0.3), [70,82,96], 0.25)  // "fog of war"
```
Colour helpers (color.js): `mix` lerp; `shade(c,k)` k>0 toward white, k<0 toward black; `desaturate(c,t)` toward
luma `0.3r+0.59g+0.11b`; `luminance` = WCAG relative luminance; `smoothstep`.

Tile fill (map.js:146-155): hexes grown by `0.7 px` (`grow = (R + 0.7/s)/R`) so neighbours overlap with no seams;
water tiles first, land tiles after the water art.

Grid lines (map.js:170-184): one path; each land cell strokes corners 5→0→1→2 (NE, E, SE edges — every edge once);
`rgba(0,0,0, min(.14,(Rpx−11)·.012))`, 1 css px, miter/butt. Water has no grid.

### 4.4 Terrain art pipeline (`render/art/terrain.js`)
`drawTerrainGlyphs(ctx, cells, w, {Rpx, s, lod, bridges})` (terrain.js:69-110), called only when terrain view and
`Rpx > 7`:
1. `drawTextures` — one world-anchored repeating pattern per texture family, filled through one Path2D per family.
2. `drawFields` — cropland patchwork pattern.
3. Stamps: for each cell a cached **plan** `{g: ground stamps, u: upright stamps}`; all ground stamps drawn first
   (plan order), then all upright stamps **sorted by `z` (base line y)** across cells (nearer overlap farther).
   `globalAlpha` = 0.4 for FOREIGN cells (`FOREIGN_ALPHA`), else 1 (set only when it changes).
* Sprite unit = R; `upx = bucketPx(R·deviceScale, {min 6, max 256})`. Stamp = `{spr, x: cx + px·R, y: cy + py·R,
  k: R·f, a, z: cy + z·R}`.
* **Plan cache** (terrain.js:117-129): `WeakMap(world → Map(key → Map(cell → plan)))`, key `${lod}|${upx}|${Rpx}|${bridges}`,
  `PLAN_CACHE_ZOOMS = 3` (LRU), `PLAN_CACHE_CELLS = 40000` per zoom.
* **Determinism**: all choices come from `hash01(cell, salt)` (hex.js:52-56) and sprite variants from `rng(seed)`
  (mulberry32); sprites are never mirrored (light always upper-left). No per-frame randomness.
  ```js
  hash01(i, salt=0): h = (i*374761393 + salt*668265263)|0; h = imul(h ^ (h>>>13), 1274126177);
                     return ((h ^ (h>>>16))>>>0) / 4294967296
  ```

#### 4.4.1 Textures (terrain.js:145-369)
`TEX_SIZE = 200` css px tile, painted procedurally from fixed rng seeds (wrap-drawn 3×3 for seamless edges);
`TEX_ALPHA = {far:.55, mid:.8, near:1, close:1}` **baked into the tile** (`bakedAlpha`: `destination-in` fill) because
pattern fills at `globalAlpha < 1` are slow in Chrome. Pattern transform `scale 1/(sb·dpr)` with
`sb = 2^round(log2 s)` → strokes keep ~constant screen size between power-of-two zoom steps but stay anchored to the
ground. Fields cells get no texture. Family per cell (`texFamily`):
ICE → `snow`; relief≥2 → `snowrock` if relief 3 or elev > 2600 else `rock`; forests → `canopy`; scrub → `sand`;
wetland → `marsh`; urban → `grass`; barren → `rock`; cover 0 → `rock` if elev > 1500 else `grass`; else `grass`.

| family | rng seed | content |
|---|---|---|
| grass | 11 | 26 blotches (r 10–26, light `rgba(255,250,210,.05)`/dark `rgba(20,40,0,.05)`), 260 strokes len 3–7 at angle −1.1±.35, alternating `rgba(255,252,200,.13)` / `rgba(25,45,5,.13)` |
| canopy | 23 | 30 blotches; 170 dapples r 2–5.5: dark disc `rgba(5,25,5,.13)` + offset highlight `rgba(220,240,150,.09)` |
| sand | 37 | 22 blotches; 70 ripple arcs pale `rgba(255,244,210,.16)` over dark `rgba(110,70,25,.12)`; 220 speckles |
| rock | 41 | 26 blotches; 320 speckles; 16 crack polylines `rgba(35,25,15,.12)` |
| snowrock | 43 | rock + 18 blotches `rgba(255,255,255,.08)` / `rgba(80,100,140,.05)` |
| marsh | 53 | 30 blotches; 120 horizontal streaks `rgba(185,225,230,.12)` / `rgba(15,40,25,.14)` |
| snow | 61 | 24 blotches; 60 drift arcs `rgba(120,150,195,.12)` |

`hexRunsPath` (terrain.js:198-223): consecutive same-row cells merged into one polygon (fewer edges/contours).

#### 4.4.2 Cropland patchwork (terrain.js:437-622)
* Field cells: cover CROP, relief ≤ 1, land, not under a full city tile.
* One seamless tile of `FIELD_T = 256` km (≈ six hexes) painted in km: lanes `#a18f5d`; columns 13–28 km wide,
  rows 9–28 km tall (last one absorbs a remainder < 9/8 km), 28% split into two strips, each field a weighted crop
  colour + a diagonal lit gradient + top/left light rim `rgba(255,246,210,.3)` and bottom/right dark rim
  `rgba(70,50,20,.3)`; furrows (`dpx ≥ 1.6` device px/km) along the long side (80%), stroke `shade(c,−.28)` α .38;
  windbreak tree lines (`dpx ≥ 1.2`) on ~7% of lanes horizontally / 20% of columns vertically (`treeLine`: shadow,
  `#2b4520` body, `#3a5e27` crowns, `#6a9440` lit, `rgba(176,206,112,.7)` dabs).
  `CROPS` (weight): `#7f9f3c 3, #94b04a 2.5, #6c8c36 2, #d8b84f 2.5, #e2c86c 1.5, #c9a446 1.2, #d9cc98 1, #a97f50 1,
  #8d6a45 .8, #b4bf62 1.2` (corn, soy, wheat, stubble, ploughed, hay).
* Pattern px/km `sb = 2^round(log2 s)`, halved while `256·sb·dpr > FIELD_TILE_MAX_PX (2048)`; `FIELD_ALPHA =
  {far:.6, mid:.9, near:1, close:1}` baked.
* **Orientation region** (`fieldRegion`): if lon < −82.5° (township-and-range): band `floor((lon+130)/3)`, angle
  `−n·(lonMid − lon0)` rad (Albers meridian convergence), offset `(band·37.3, band·23.9)` km. Else (metes-and-bounds or
  no projection): 280 km blocks, angle from `[-0.42,-0.2,0.12,0.3,0.52,-0.08][floor(hash01(id,5)·6)]`, random offset.
  Each group filled with `pat.setTransform(translate(ox,oy)·rotate(ang)·scale(1/dpx))`.

#### 4.4.3 Per-cell stamp planning (`planCell`, terrain.js:650-815)
Flags: `isForest` (cover 1/2/3); `forestPct = pct.forest[i]` (or 70 if forest, 0 otherwise); `desert` (scrub|barren);
`emax = elev_max ?? elev`; **`snowy = ICE || relief 3 || (desert ? elev > 3000 || emax > 3200 : elev > 2400 || emax > 3000)`**;
**`alpine = relief 3 || (relief 2 && emax > 3500)`**.
Order of rules:
1. Water → nothing. Cell under a full city tile (or metro-spill tile) → only `suburbGround` if cover URBAN and ≥ mid.
2. **Great Basin basin** (relief ≥ 2, desert, !snowy, no city, `inGreatBasin`, `h(61) < 0.32`): flat `cracks`
   (playa) + (≥mid) 2/4/6 (mid/near/close) `sage` (80%) or `rocks`. Return.
3. relief ≥ 2 → `planMountains`. relief 1 → `planHills` (returns hill-top spots). A city-dot cell or a wooded ridge
   stops here.
4. **Flat forest** (forest, pct ≥ 20): clumps by LOD & density `d = pct/100`: far `d≥.45 ? 1 : 0`; mid `d≥.6 ? 3 : 2`;
   near `d≥.6 ? 4 : d≥.4 ? 3 : 2`; close `d≥.6 ? 5 : 3`; layouts `CLUMPS[n]`; kind `decid` (1), `conif` (2; `conifsnow`
   if elev > 2200), `mixed` (3); far clumps ×1.3; close adds 3 single trees + (deciduous) 2 tufts. Return.
5. Far LOD stops here (texture, fields, relief, forests only).
6. Ground cover:
   * CROP: centre pivots if `pivotCountry` (lon < −98°) & not on hill & `h(105) < (elev>700 ? .5 : .3)` (35% two);
     near: barn 30% (on hill top if hilly).
   * PASTURE: `pasture` ground sprite; near: barn 22%.
   * WETLAND: `marsh`. ICE: `ice`. URBAN: `suburbGround` + `suburbBuild` (hill: small build, near).
   * BARREN: `cracks` + 1 / 3 / 4 `rocks`.
   * SCRUB: low (< 800 m) 35% `dune`; 3/5/8 spots: `cactus` (low & t<.3), `sage` (t<.82), `rocks`.
   * GRASS: near: `meadow` underlay ("n"/"c"); tuft groups 2/3/5 (1–3 tufts each), `flowers` tufts at close.
7. Scattered trees in non-forest cells with forestPct ≥ 20 (`conif` if scrub or elev > 1500 else `decid`).
Candidate spots `SPOTS` = centre `(0,.05)` + inner ring r(.38,.34)+.08 + outer ring r(.6,.46)+.1, shuffled by hash.

**Mountains** (`planMountains`, terrain.js:818-860): `hf = clamp(0.8 + (elev−1200)/6000, .82, 1.14)`.
* Colorado Plateau (`desert && !snowy && onPlateau`) & `h(3) < .34` → `mesa` (+50% `butte` beside it).
* Else `style = mtnStyle(...)`: alpine → `peak` (snowy) / `arid`; desert → `rocksnow` / `desert` (plateau) / `arid`;
  forest|grass|pasture|crop|wetland → `greensnow` / `green`; else `rocksnow` / `rock`.
  Main massif (variant of `NV_MTN = 12`), 0–2 extra massifs (far 0; `h(8)<.3` 0, `<.78` 1, else 2), and **bridge**
  stamps at the E/SE/SW shared-edge midpoints `BRIDGE = [[√3/2,0],[√3/4,.75],[−√3/4,.75]]` toward neighbours with
  relief ≥ 2 (80%), so ranges run across hexes. Great Basin: massifs line up N–S, wider size range.
* near+, no city: foothills (forest clumps or sage + rocks).
**Hills** (`planHills`): wooded (`isForest ? pct≥20 : pct≥40`) → `planWoodedHills`; plateau desert `h(3)<.34` → butte;
else 1 mound + 0–2 extras + bridges toward relief ≥ 1 (65%), tinted by `hillTone` = cover colour.
**Wooded hills** (`planWoodedHills`): 1–3 earthy mounds strung along the local ridge direction
(`ridgeAngle`: smoothed elevation gradient, rotated 90°, foreshortened ×0.62, blended toward `RIDGE_BIAS = −0.45`
rad (SW–NE "Appalachian" trend) with weight `min(.65, |grad|/8)`, snapped to `RIDGE_ANG = [−.9,−.72,−.54,−.37,−.2,
−.04,.12]`), ±10° tilt per cell; trees on mound profiles (far 4, mid 8, near 11, close 15 × density), plus 2/4 trees
at the foot.

#### 4.4.4 Sprite painters (all in R units, light from the upper left, soft elliptical ground shadows)
`SPRITES` registry boxes (terrain.js:1006-1028): clump, tree, mtn, mesa, hill, ridge (registered, **not used by
planCell**), tuft, sage, cactus, rocks, dune, barn, pivot, pasture/meadow/marsh/ice/cracks (whole-hex `HEX_BOX`),
suburbGround/suburbBuild (from city.js). Key `terrain:${name}:${arg}:${variant}`.
* **Trees**: deciduous palettes `DECID` (5 incl. autumn ochre/rust) `{deep,dark,mid,light,hi}`; e.g. first
  `#203a17 #2f5220 #4f7d2e #80ab49 #bcd77d`. Conifer `CONIF` (3), e.g. `#0d2318 #163423 #25523a #3e7650 #6e9e6e`.
  `decidTree`: trunk `#4a3622`/`#2a1e12`, 6 overlapping lobes with radial gradients (lit side brighter), dark
  underside, highlight dabs when > 18 device px. `conifTree`: 3 stacked tiers, horizontal gradient light→deep,
  optional snow caps `rgba(245,249,253,.92)`. `clump`: 5–7 trees in an ellipse.
* **Mountains** `MTN` palettes `{lit, lit2, sh, sh2, line, snow, h}`:
  `rock #b9a990/#8d7d68/#5f5246/#43392f snow 0 h .95`; `rocksnow … snow .42 h 1.02`; `peak #b3aea7… snow .6 h 1.24`;
  `arid #c3b296… h .84 +sage`; `desert #cf9a6c/#a8754e/#7b4c34/#583626 h .82 +strata +sage`; `green #a59b85/#6c7a4a…
  +trees`; `greensnow … snow .36 +trees`. A massif = optional hazy shoulder behind (mixed toward `HAZE [150,170,190]`)
  + main peak + optional low spur; each peak = jittered silhouette, lit left face / shaded right face gradients,
  gullies, **snow cap** = jagged polygon above `sy + h·snow` (white `#f6f9fc` on lit face, `#aebfd4` in shade);
  scree darkening at the foot; sage dots (`upx > 24`); conifer belts on `green*`.
* **Mesas/buttes** (Colorado Plateau only): caprock + banded cliff (`STRATA` cream `#efd3a2`, rust `#c8693c`, ochre
  `#d8975a`, `#b9583a`) on a concave talus apron (`#a85f3a → #c48a5c → transparent`).
* **Hills**: `hillPalette` pulls the cover colour 38% toward olive `[100,116,54]` (or ochre `[170,128,72]` if dry),
  darkens 10%, highlights warmed toward `WARM [255,241,196]`, shadows cooled toward `COOL [38,52,86]`; bezier mound,
  terminator shadow, sage dots on dry hills / grass strokes on green ones, sunlit crest.
* Small stamps: `tuft` (11 blades `#3f5a22/#6f9238/#a8c660`, flowers `#f4dc5c #fbf6ea #c79ade #f0a04a`), `sage`
  (`#d2d6a4→#97a06d→#5c6743`), `cactus` (saguaro, `#9cc777→#5f8f46→#365a2b`), `rocks` (`#71675a`/`#b9ad99`),
  `dune` (`#f2e1b0→#d3b37a`), `barn` (red `#d0563c→#a63a28`, white house, grey roofs).
* Ground sprites (hex-clipped 0.92–0.97): `pivot` (circle r .3 R, green `#a8cc5e→#5f8f35` or ripe `#e6cd72→#c19c45`,
  concentric rings + white arm), `meadow`, `pasture` (half-plane patches of 4 greens, hedgerow, fence, hay bales or
  cattle; edges feathered with a radial `destination-in` so neighbouring pastures blend), `marsh` (pools
  `#2c6170→#4a8c98`, reeds, cattails), `ice` (white drifts, crevasses), `cracks` (playa: random-walk cracks).

#### 4.4.5 Region tests (geo of a cell) (terrain.js:373-433)
lon/lat of a cell via the pipeline's **spherical Albers** (`RE = 6371.0088`, φ1 29.5°, φ2 45.5°, φ0 37.5°, λ0 −96°)
and world projection `{min_x, max_y, margin}` from `world.json.projection`, else the hard-coded `SHIPPED_PROJ =
{min_x: -2350.109311515341, max_y: 1559.2228881834299, margin: 200, grid: [25,117,90]}` (only if margin and grid match).
`X = cx + min_x − margin; Y = max_y + margin − cy`, inverse Albers → lon/lat, cached per cell.
* `onPlateau`: 1400 ≤ elev ≤ 2400 **and** 35.8 < lat < 38.6 **and** −112.6 < lon < −107.8 (no projection: `hash01(i,97)<.5`).
* `inGreatBasin`: 36.2 < lat < 43.6, −120.3 < lon < −111.8 (no projection: false).
* `pivotCountry`: lon < −98 (no projection: **true** everywhere).

### 4.5 Water (`render/art/water.js`)
`drawWater(ctx, vp, w, cells, {Rpx,s,lod})` (water.js:48-58), drawn right after the water tiles:
1. `blendWaterTiles` (Rpx ≥ 6): each sea cell (not lake) whose colour differs (> 3 summed RGB) from a sea neighbour
   paints a radial gradient of its own colour, α .6 at `0.45R` → 0 at `1.25R` (hides depth steps).
2. `drawOceanTexture`: two **screen-space** repeating patterns anchored at world (0,0) (pattern px = device px):
   `WAVE_TILE = 128` css px (15 wave marks: crescent / double hump / stacked swell, dark trough `rgba(4,22,40,a·.9)`
   offset 1.1 px under pale crest `rgba(196,230,252,a)`, `a = .07–.16`) and `MOTTLE_TILE = 211` (14 soft radial blobs
   `rgba(120,190,230,.025–.055)` / `rgba(0,10,25,…)`). Sizes coprime-ish so repeats hide. Waves α .55 (Rpx<6), .75
   (<10), else 1. Filled over the whole canvas; land tiles later cover it.
3. `drawWaterGlyphs`: lakes refilled in one colour `LAKE_RGB [64,146,202]` (hexes grown ×1.03), mottle α .7 + waves
   (.35/.45/.6) re-applied clipped to lakes, depth blobs (sprite `rgba(14,52,96)` radial r 1.6R) at α .13 (dist 2) /
   .22 (dist ≥ 3); **shelf glow** on coast↔ocean edges (two strokes `rgba(110,185,220,.06)` 0.55R and
   `rgba(130,200,230,.06)` 0.25R); **crests** (near+, dist ≥ 2, prob .42/.62 close) pale `rgba(205,236,252,.42)` over
   offset dark `rgba(3,20,38,.32)`; **glints** (close; 10% ocean, 22% lake) 4-point sparkle `rgba(240,250,255,.75)`.
   `dist` = BFS hex steps to land, capped at 4 (`shoreInfo`, cached per world).
4. Queues `pendingShore` — the shore pass runs at the start of `drawRivers` (i.e. **after land tiles and terrain
   glyphs**, inside the world-rect clip).

**Shore smoothing** (`shoreGeom`, water.js:395-504, cached per world): every water/land hex edge (off-grid counts as
water; grid-edge land edges marked `A_VIRTUAL`) chained into closed loops with water on the right; the loop's
**edge midpoints** form a polygon (removes the hex zigzag), then `CHAIKIN_ITERS = 3` rounds of Chaikin corner
cutting (¼/¾); water-side unit normals per point; points tagged lake (`A_LAKE`). `waterRegion` = even-odd(big rect +
all loops); `landRegion` = waterRegion + rect again.
**`drawShore`** (water.js:543-708):
1. Lobes (Rpx ≥ 4): for each shore cell edge a wedge (centre → edge corners ×1.03) in the **neighbour's** colour,
   clipped to the smoothed region it belongs to → the colour boundary follows the smooth line.
2. Water side (clip waterRegion). Lens mode: only `rgba(225,240,245,.45)` 2.2 px waterline. Else sea: shallows
   strokes `[1.3R rgba(70,170,180,.07)], [0.85R rgba(80,185,190,.085)], [0.48R rgba(110,205,205,.11)]` (each ≥ 4 px),
   foam `rgba(225,245,248,.24)` max(0.22R, 3px), waterline `rgba(242,252,252,.62)` max(0.075R, 2px). Lakes:
   `rgba(140,210,230,.16)` 0.7R, `rgba(170,225,236,.2)` 0.3R, `rgba(236,248,246,.7)` 0.07R. near: dashed surf line
   offset 0.17R (`[.55R,.24R]`, `rgba(235,250,252,.4)`); close: 2nd at 0.34R, lake ripples at 0.15R.
3. Land side (clip landRegion): beach `rgba(226,208,156,.55)` max(0.13R, 2.6px) + `rgba(246,232,190,.5)`; lake edge
   `rgba(214,206,160,.42)`.
`shoreRegions(w)` is exported so layers can clip to the smoothed coast.

**Rivers** (`drawRivers`, water.js:805-872): `world.rivers[{rank, pts}]`, re-oriented source→mouth (the end with
higher terrain is the source; water counts −1e4). Mouth width css px:
`mouthPx(rank) = min(max(0.8, (10 − rank)·0.24·√(s/0.25)), Rpx·0.3)`. Taper `= min(1, len/450 km)`;
half width at vertex k `max(.35, Wm·frac/2)` with `frac = 1 − taper·(1 − (0.32 + 0.68·√(cum/len)))`. Each river is
its own filled **ribbon** Path2D (mitered, capped 1/0.55; rounded mouth) — separate paths so overlapping ribbons of
opposite winding don't cancel at confluences. Paint: bank ribbon (`hw·1.25 + 0.75` px) `rgba(38,52,30,.42)`, body
`#3f8cc4`, centre line (≥ mid, `Wm ≥ 2.2`, starting 30%·taper down) `rgba(150,210,240,.55)` width
`clamp(Rpx·.035, .6, 2.2)` px. Lens mode: one constant line `rgba(120,170,210,.45)`, width `mouthPx·0.8`.

### 4.6 Borders & state colours (map.js:322-341)
Inside the world-rect clip, after rivers:
* Inner colour band per state (Civ-style): fill all quads of `bands[state]` (outer hex edge → 16% inset) with
  `css(stateColor, lens ? .45 : .62)`. The band also runs along coasts and the national border.
* Coast stroke (only Rpx < 4): `rgba(240,226,180,.5)`, 1.1 px.
* State lines: `rgba(15,10,5,.55)`, width `clamp(Rpx·0.08, 0.8, 2)` px.
* National (US↔foreign) border: `rgba(255,232,160,.85)`, width `clamp(Rpx·0.12, 1.2, 3)` px.
All strokes batched via `strokeSegs` (one path per class).

### 4.7 Edge fog (map.js:296-319)
`band = 260` km. Skipped when the vp is > 260 km inside every world edge. Outside the world rect: solid
`rgba(24,48,74,.92)` ("misty deep ocean, not grey"); along each inner edge a linear gradient `.92 → .3 @30% → 0`
over 260 km. No cloud puffs (deliberately). Foreign land is separately "fogged" by tile colour (§4.3) and 40% art.

### 4.8 State name labels
Placement precomputed (world.js:216-364): anchor = hex with max BFS distance from the state border (ties → nearest
to the state centroid). PCA over the connected component containing the anchor (Michigan's Lower Peninsula alone);
angle = principal axis, `0` if `λ1/λ2 < 1.6`, clamped ±35°. Candidates `[angle, 0, angle/2]` (deduped < .03 rad);
for each, `fitAlong` walks the baseline and ±0.36·size parallels in `0.25H` steps until leaving the state, re-centres,
`size = min(cap, 0.92·len/em)` (4 iterations), `cap = min(0.62·across(ang), 0.75·depth, 150)` km where
`across = 3.46σ + W`, `depth = (dist + 0.7)·2H`; score = size × 1.1 for the PCA angle. If best size < 18 km and the state
has an abbr → use the postal code, size capped 40. Width per em measured with `LABEL_FONT` at 100px plus
`LABEL_SPACING = 0.32` em per gap.
Drawing (map.js:560-633), screen space, biggest first, AABB-of-rotated-box collision → drop:
* `px = min(size·s, 110)`; alpha `smoothstep(8,13,px) · (1 − smoothstep(13,22,Rpx))` (skip < .02).
* Abbr (≤ 3 chars): `px = min(px, 15, 0.42·√cells·Rpx·1.6)`, skip < 9 px, alpha ≤ smoothstep(9,11,px), **bold**,
  spacing 0.12 em.
* Font `${px}px "Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif`, uppercase names, letterSpacing
  `0.32·px` (canvas `letterSpacing`, shifted by half a gap to stay centred; per-glyph fallback otherwise).
* Halo stroke `rgba(25,18,10, .45a)` (abbr .6), width `max(1.5 (abbr 2.5), px·.07)`; fill `rgba(255,246,222, .72a)`
  (abbr .8). Round joins.

---------------------------------------------------------------------------------------------------------------------

## 5. Cities

### 5.1 Visibility, dot vs tile (render/art/city.js)
* `cityTileVisible(city, Rpx) = !(Rpx < 9 && pop < (Rpx < 6 ? 1e6 : 2.5e5))`.
* `cityIsDot(city, Rpx) = Rpx < 9 || (Rpx < 18 && pop < 2.5e5) || (Rpx < 26 && pop < 1e5)`.
* `drawCityTiles` (map.js:227-251): for every `cityByCell` entry within `3R` of vp: `drawCityTile(ctx, city, cx, cy, R,
  {Rpx, s, lod, stateColor, seed: cell, selected})` (`selected` is passed but unused by the art; the selected city's
  ring is the per-frame overlay). Then metro-spill tiles.
* Terrain art skips cells under a full tile (keeps relief under dots).

### 5.2 Size classes (city.js:93-106) — the village → skyline progression
| class | min pop | extent | lot (R) | core | mid | height (R) | park | ragged | grey | fringe | civic |
|---|---|---|---|---|---|---|---|---|---|---|---|
| village | 0 | – (village painter) | | | | | | | | | |
| town | 1.5e5 | .66 | .20 | .90 | .55 | .20 | .05 | .40 | .08 | ✓ | ✓ |
| city | 4e5 | .80 | .18 | .66 | .33 | .44 | .06 | .32 | .14 | ✓ | ✓ |
| metropolis | 1.5e6 | .90 | .16 | .50 | .18 | .58 | .06 | .25 | .20 | ✓ | – |
| megalopolis | 5e6 | .96 | .145 | .36 | .08 | .68 | .05 | .12 | .26 | – | – |
`extent` = paved-pad reach as a fraction of the apothem; `lot` = block pitch (≥ `LOT_MIN_PX = 5.5` css px);
`core`/`mid` = centrality above which blocks get towers / mid-rise; `ragged` = chance an outer block is dropped.
(Shipped data: 524 metros, smallest 58 571 → many villages; 293 ≥ town, 138 ≥ city, 42 ≥ 1.5M, 11 ≥ 5M.)

**Metro spill across hexes** (`metroSpill`, city.js:54-78): each city ≥ `1.5e6` claims 1 (≥ 5e6: 2) neighbouring
URBAN, non-water, non-city hexes, picked by highest `pct.developed`; each becomes a pseudo-city `{id:"spill-<cell>",
of: city, population: (pop ≥ 5e6 ? 9e5 : 5e5)/(k+1)}` → drawn as a "city"-class tile (needs both it and its parent to
be full tiles). So a big metro reads as a 2–3 hex cluster.

### 5.3 Tile painting (`paintTile` / `paintGrid`, city.js:834-1046)
Pseudo-isometric ground axes: `iso(u, v) = ((u − v)·0.866, (u + v)·0.5)`; up = −y. Light from upper left; boxes have a
lit top (`shade(base,.2)`), half-lit SW face, shaded SE face (`shade(base,−.34)`; glass −.38), vertical gradients on
tall boxes, crisp edge lines at detail ≥ 1. Cast shadows to lower right `(+h·.62, +h·.26)` hull, **all collected first
by a dry run against a no-op Proxy context and filled once** `rgba(22,18,12,.3)` (no double darkening). Items are
depth-sorted by base y. `detail` = 2 close, 1 near, 0 otherwise.
* **Village** (pop < 150k): one main road (+70% a cross road), 6/8/10 houses (Rpx < 34 / < 56 / else) nearest the
  crossroads, a landmark: 62% white **church with steeple** (spire in state colour, gold finial `#f0d27a`) else
  **water tower** (white tank, state-colour band), garden trees, striped crop fields (near+), trodden ground patch.
  Unpaved, within ~45% of the hex.
* **Town+**: (1) lawn base `mix(mix(lawn,[96,128,66],.4), concrete, grey·.6)` radial, opaque centre feathered to 0 at
  .88R (no rim; blends into surrounding land); (2) paved pad = union of block cells: kerb `[182,176,160]` with soft
  dark feather + asphalt `[74,72,70]` (lighter per class); (3) blocks with sidewalks: concrete / lawn (res) / park /
  plaza; (4) close & class ≥ city: dashed yellow lane markings on the two main avenues; (5) standing items:
  * `core`: stone podium (shop-front band) + 1 tower (35% twin when blocks ≥ 7 px), height
    `max(7px, hMax·(.3 + .7·c^1.4·(.55 + .45·rnd)))`, `hMax = R·class.height` (capital: `min(height, .24)`);
    65% glass (`P.glass`) else stone; 45% setback if h > .3R; **crown band in the state colour** (40%, always on the
    tallest); **spire + gold ball `#ffe08a` on the tallest** if h > .3R; rooftop boxes; windows at close.
  * `mid`: 1/2/3/4 parcels of stone blocks, some green roofs.
  * `res`: 1 or 4 gabled houses (20% roofs tinted toward the state colour) + a tree.
  * `park` (pond at close), `plaza` (fountain, accent colour at detail 0), `civic` (church) — one each by hash.
  * fringe (outside the pad, `rho ≤ .86`): houses/trees.
  * detail 2: faint hex hairline `shade(stateColor,.1)` α .25.
* **Capital** (`isCapital`, §5.5): blocks reserved for a **capitol complex**: stone plaza, a lawn mall with gravel walks
  and tree rows, reflecting pool, **obelisk** at the far end, marble capitol (wings, portico with columns, drum, white
  dome with ribs, lantern, gold statue `#c9a45c`). `capitolExtent`: `q = R·.1·clamp(26/Rpx, 1, 1.5)`.
* Palette `P` (city.js:109-121): asphalt `[74,72,70]`, kerb `[182,176,160]`, walk `[196,190,174]`, concrete
  `[168,162,148]`, lawn `[118,150,80]`, park `[96,146,70]`, pond `[92,160,206]`, trees `[60,108,50]/[82,132,60]/
  [128,170,82]`, conifer `[44,88,54]`, walls 5 creams, roofs `[170,78,56] [124,82,60] [92,98,112] [184,110,66]
  [70,82,100]`, stone 5, glass 5, marble `[240,236,224]`.
* **Suburbs** (`SUBURB_ART`, for URBAN cover cells via terrain.js): lawn edge-to-edge with feathered edge, a winding
  collector road with cul-de-sac loops, rows of houses (`SUB_ROOFS`, `SUB_WALLS`), tree clumps, 1 amenity (strip mall
  with parking lot or school with field/track). Plans cached per variant.
* Sprite: covers `x ∈ [−1·R, 1·R]`, `y ∈ [−1.55R, 1.0R]` (towers rise above), painted at bucketed device scale, blitted
  with the corner snapped to a device pixel.

### 5.4 City dot (city.js:1601-1637)
`r = max((big ? 2.8 : 2.1)/s, R·(Rpx < 9 ? (big ? .34 : .27) : .19))`, `big = pop ≥ 1.5e6`. Shadow disc
`rgba(0,0,0,.38)` offset (0.6, 0.9) px ×1.1; radial `#fff6dc → #e6d2a2 (.6) → #a9844a`; 1 px `rgba(28,20,10,.9)` rim;
big: inner dot `rgba(70,50,22,.75)` r·.42. Capital: 5-point star `#ffe08a`, stroke `rgba(60,40,0,.85)`, radius
`max(.84r, 3.2px)`. (Neutral cream/bronze on purpose: never state-coloured confetti or resource-like.)

### 5.5 Capital
`isCapital(city) = city.capital != null ? !!city.capital : city.id === "47900"` (world.js:113) — Washington DC's CBSA.

### 5.6 Other site art (drawn by ext/layers into the static cache)
* `improvements.js`: roads (class 0 "Interstate": kerb `rgba(52,40,26,.8)`, `#a98f63`, paving `#e6d6ad`, widths
  `clamp(Rpx·.095, 1.7, 9)` px; class 1 major: dirt `#c9ab78` `clamp(Rpx·.06,1.1,5.5)`, from Rpx 18), smooth quadratic
  through hex centres when exactly two links, rail (ballast, sleepers `#4a3424` from Rpx 16, steel `#2a2522`, offset
  0.2R beside a shared road), ports/airports (sprites), trade routes (quadratic arcs bowing ±(0.12+0.08·⌈i/2⌉) ≤ .42
  of the chord, parchment halo + dashed mode colour `MODE_STYLE`: truck `#ee8a1e`, rail `#d2402f`, water `#1f8ad2`,
  air `#18a99a`, multiple `#9b4fd0`, pipeline `#3a3430`+`#f0a830` dots, other `#7d7466`; top 10 wider/opaque; marker
  medallion every 240 px). Network bucketed in 300 km tiles.
* `sites.js`: forts per US service (`FORT_KINDS` army/navy/air/marines/guard/air_guard/reserve/other: star fort, sea
  wall + anchor, hangar + roundel, palisade), restricted ground (hatch pattern + dashed edge), protected land (green
  wash + dotted edge), wonders (round plinth with gold rim, `WONDER_KINDS` natural `#8fd07a`/university
  `#8fb8ec`/landmark `#ecc46a`, 27 motifs), `drawPlaque` (screen-space bronze name plate: gradient
  `rgba(46,34,20,.95)→rgba(22,16,8,.95)`, rim by kind, Palatino 600 10.5px `#f6e7bf`, sub 9px sans `#c9b98f`).
* `people.js`: citizen figures for the City View (24×24 path figures, one neutral skin `#d9a982`) — not used on the map.

### 5.7 Banners (`render/banners.js`) — per frame, screen space
Layout (two variants, banners.js:31-40):
| | h | name big / small-caps | pop font | capMin | spec | star | chev | yieldH | yieldIcon | yieldFont | yieldGap |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 22 | `600 12.5px serif` / `600 9.6px serif` | `700 10.5px sans` | 32 | 18 | 10 | 7 | 17 | 12 | `600 10px sans` | 13 |
| compact (Rpx < 8) | 18 | `600 11px` / `600 8.4px` | `700 9.5px` | 27 | 14 | 8.5 | 6 | 15 | 11 | `600 9px` | 11 |
`POINTER = 4`, `TAB_H = 11`, `TAB_FONT = 700 7.6px sans`, sprite `PAD = 6`.

Plate anatomy (left → right): **state-coloured cap** (`capW = ceil(max(capMin, popW + chevW + 14))`, vertical
gradient `shade(col,+.3) → col → shade(col,−.32)`, gloss on upper half `rgba(255,255,255,.28→.04)`, chevron edge
pointing right, depth `min(5, h·.24)`, dark seam + lit lip) holding the **population** (`popShort`: ≥10M "20M",
≥1M "4.9M", else "310K"; text `#17110a` if `luminance(col) > .36` else `#fffaf0`, 1 px drop/lift) and a **growth
mark** (`|g| < .005` flat diamond `#e8dcb4`; up `#8ff07c`/down `#ff8a72` chevron, double when `|g| ≥ .05`; outline
`rgba(10,8,4,.8)` 1.6px); then the **name in small caps** (`smallCapRuns`: capitals/digits at big size, lower case
uppercased at small size, shared baseline `ty + bigPx·.35`, colour `#f4e8c8`, selected `#ffeaa6`), preceded by a gold
**capital star** (gradient `#fff3b8 → #e6b23c → #a8761c` over a black offset copy) for the capital; when the yield row
shows and there is room, growth text `+9.0%` right-aligned (`#9be88f` / `#ff9a8a`); and at the right end a
**specialty medallion** (`spec` px icon) = the city's industry with the highest location quotient vs the nation
(share ≥ 2%, LQ ≥ 1.15; icon `i-<industry>` or `INDUSTRY_ICON` fallback map).
`plateW = capW + 8 + nameW + 8 + (spec ? spec + 3 : 0)`.

Frame: `bevelFrame` = rounded rect r 5 filled with a vertical metal gradient (`BRONZE ["#ecd08a","#a8833f","#4f3a1b"]`,
selected `GOLD ["#fff4c4","#e6bd55","#8d6418"]`), 1 px ink outline `rgba(6,8,12,.75)`, inner well inset 1.6 px with
gradient `["#2b3849","#18212d","#0e141b"]`, recess lines (`rgba(0,0,0,.55)` under top rim, `rgba(255,235,190,.12)` above
bottom). Soft drop shadow `rgba(0,0,0,.6)` blur 5 offY 2. Selected: glow `rgba(255,214,110,.95)` blur 7 +
`rgba(255,226,140,.9)` 2 px ring. Pointer triangle (±4.5 px, 4 px tall, metal gradient) at `ptr` (default centre).
**Yield row** (lower tier, tucked 4 px under the plate): width `tierW = ceil(yieldsW + 18)`, frame metal
`[metal[1], metal[2], metal[2]]`, well `["#0c1118","#121a24"]`; entries = `nation.yields` (food, production, gold,
science, culture): flat icon (`medallion:false`, yield colour), `compact(value)` text `#ece2c8`, separated by small
diamonds `rgba(201,164,92,.55)`. Tiered width `max(plateW, tierW + 12)`, height `h + yieldH − 2`.
**City-type tab** (only on tiered banners, only if `state.cityBadges` has the city, filled by the City View
extension): bronze-framed ribbon above the plate, colour gradient, uppercase label, letterSpacing .5px.

Declutter & selection (`drawBanners`, banners.js:577-676):
* `minPop = popFloor(Rpx)`; `showYields = Rpx > 24`; budget `max(6, round(w·h/unit·0.3))` with `unit = 170·50`
  (compact) or `320·90` (full); `tierMax = max(3, min(7, round(w·h/250000)))`.
* Iterate: **selected city first** (pinned, any size), then `state.cities` in **population order** (cities.json is
  sorted desc) until `pop < minPop` or `shown ≥ budget` (break).
* Yield tier allowed for selected, hovered (`hoverCell`'s city), focus cities (if `state.bannerFocus`), else the first
  `tierMax` tiered banners on screen.
* Position: `x = round(sx − width/2)`; `y = round(sy − max(10, Rpx·(dot ? .55 : .75)) − height)` (lifted above tall
  tiles). Edge rule: if the city is within the horizontal bounds ±24 px (bounds = screen, or `state.bannerBounds`
  beside an open dock) and there is room, clamp `x` to `[bx0 + 8, bx1 − 8 − width]` and aim the pointer at the city
  (`ptr = clamp(sx − x, 9, width − 9)`).
* Collision rect = plate + pointer + tab, inflated by `GAP_X = 5`, `GAP_Y = 4`; if a tiered banner collides, retry as
  one line; if still colliding → skip. Placed rects accumulate (greedy).
* Alpha: `FOCUS_FADE = .35` for non-focus banners while `bannerFocus` is set; `.5` if the city cell is band-dimmed.
* Returns hit list `[{x, y, w, h, city, specialty}]` (css px) used for hover/click.

---------------------------------------------------------------------------------------------------------------------

## 6. Resources and icons

### 6.1 `icons.js` structure
Single-source **vector** icon set: each icon `RAW[id] = {bg?: "#hex", paths: [...]}` in a **24×24 box**, each path an
**SVG path string** built from helpers (`circle`, `ellipse(cx,cy,rx,ry,deg)`, `poly`, `rot`, `rrect`, `gear`,
`star(cx,cy,r,inner=.45,n=5)`) or literal `d` strings; shared shapes `BOLT`, `DROP`, `FLAME`, `PERSON_A/B`, `HOUSE`.
Layer constructors (icons.js:77-83): `F(d)` main fill, `S(d, w=2.2)` main stroke, `T(d)` tone fill (secondary, drawn
first at `TONE_ALPHA = .55`), `TS(d, w)` tone stroke, `D(d, w=1.1)` engraved detail line (on top). Fills use
**even-odd** (inner sub-paths cut holes). Two stroke weights: 2.2 primary, 1.6 secondary. Paint order tone → main →
detail. All drawings original.
Groups (ids): yields `y-food #4f7a22, y-production #7a4a24 (gear), y-gold #9a7414 (coin stack), y-science #245d92
(flask), y-culture #6a3488 (mask)`; UI `pop, unemployment, pedia, search, share, help, close, resources, terrain,
layers`; lens groups `g-*`; lenses `l-*`; power `r-nuclear, r-hydro, r-pumped_storage, r-wind, r-solar, r-coal_plant,
r-gas_plant, r-geothermal, r-battery`; extraction `r-coal_mine, r-gold, r-silver, r-copper, r-iron, r-platinum,
r-molybdenum, r-lead_zinc, r-rare_earths, r-uranium, r-oil, r-gas`; industries `i-*` (NAICS sectors); districts
`d-*` (Civ-style: campus, commercial-hub, industrial-zone, harbor, theater-square, entertainment-complex, aerodrome,
government-plaza, encampment, aqueduct); military `m-army, m-navy, m-air-force, m-marines, m-guard, m-range`;
wonders `w-park, w-university, w-landmark`; `t-road, t-rail, t-trade`; county lenses. `ALIASES` (icons.js:908-946)
map data-file id variants (`r-coal → r-coal_mine`, `i-agriculture → y-food`, `t-port → d-harbor`, …).
API: `svgIcon(id, {size, title})` → inline `<svg viewBox="0 0 24 24">` with `currentColor` (details dropped < 16 px,
tone `opacity=.55`, details `stroke="#000" stroke-opacity=.38`); `drawIcon(ctx, id, x, y, size, opts)`; `hasIcon(id)`.

Canvas rendering (icons.js:1035-1349):
* `paintGlyph`: scale to `gs/24`; main/tone fill = vertical gradient `shade(+.3) → base @.55 → shade(−.16)` when
  `gs ≥ 11` and not flat; optional opaque drop shadow (offset `shadowOff`, ×1.3 vertically) or halo blur; details
  stroked with `ink` when `gs ≥ 10`, never thinner than ~0.9 device px.
* `drawIcon` defaults `{medallion: true, shadow: true, bg: icon.bg || "#24384f", ring: "#c9a45c", color: auto, pips: 0}`.
* **Medallion ≥ 15 px**: cast shadow (blur `max(1.5, .12·size)`), metal rim lit upper-left (`shade(ring,.6) → ring →
  shade(ring,−.55)`), recessed inner bevel, face radial gradient of `bg` (bg deepened by −.32 if its luminance > .3),
  glyph at `size·(size<20 ? .64 : .6)` in `GLYPH_LIGHT #f8f0d8` (or `GLYPH_DARK #1c1710` on light faces, lum > .36)
  with engraved ink and drop shadow, glass sheen on the upper face, specular glint arc on the rim, **value pips**: 5
  studs along the bottom of the rim (size ≥ 16), the first `pips` lit `#fff1b0`.
* **Small medallion < 15 px**: disk + thin rim, large flat single-colour glyph (`.72·size`, no details), clipped.
* Non-medallion: bare glyph with optional halo (`max(2, .15·size)` blur `rgba(0,0,0,.85)`).
* Sprite cached (1200 LRU), size bucketed to 0.5 px and device scale to 0.25; pixel-snapped.

### 6.2 Resource icon placement (map.js:353-526)
Prepared in world.js:372-397: `types` with `rank` (file order), `rgb`, `cat` (`energy 0, mineral 1, agri 2`), `max`
(largest site value of the type); `norm(item) = value/max` (so MW and tonnes compare); `byCell` lists sorted by
category, then norm desc, then type rank.
* `Rpx < 2.5`: none. **Overview mode** `Rpx < 11` (`overviewItems`): per state, best item per type; then 2 rounds
  (`RESOURCE_OVERVIEW_PER_STATE = 2`) over states in index order picking the highest `norm · 0.8^(times this type
  already picked nationally)` (> .02), one per cell → a national "headline sites" layer. Cached by filter sig.
* Normal mode: per visible cell up to `perCell = Rpx < 26 ? 1 : Rpx < 42 ? 2 : 3` items in slot positions (R units)
  `RES_SLOTS.free = [[0,.08]] / [[−.36,.12],[.36,.12]] / [[−.4,.22],[.4,.22],[0,−.34]]`; city cells use
  `RES_SLOTS.city` pushed to the lower edge (`[.46,.4]`, `[−.46,.4]`, `[0,.66]`) off the skyline.
* Cells processed best-first (`cat·2 − norm`; overview: `−norm`); screen-space declutter: an icon is skipped if its
  circle comes within `(r1+r2)·√gap` of a placed one, `gap = overview ? 1.6² : (1.3 − .45·smoothstep(13,30,Rpx))²`.
* Size (`resourceIconSize`): overview `11 + 3·smoothstep(2.5,11,Rpx) + 3·smoothstep(.6,1,norm)`; else
  `clamp(16 + (Rpx−11)·.2, 16, 24) + 5·smoothstep(.45,1,norm)` css px.
* Drawn lowest priority first (important on top); medallion with `bg = type.color`, `pips = max(1, round(norm·5))`;
  band-dimmed cells α .45; fallback disc in type colour with `#c9a45c` ring.
* `+N` badges (Rpx ≥ 24, not overview) for hidden extra items: pill 12 px tall, `rgba(18,14,8,.92)` fill, `#c9a45c`
  stroke, `700 9px sans` `#f6e7bf`.
* `resourceFilter {types?: Set, minValue?}` filters items; its sig is in the cache key.
So: **one icon per cell below Rpx 26**, at most 2 per state below Rpx 11.

---------------------------------------------------------------------------------------------------------------------

## 7. Lens rendering

* Lens (lenses.json): `{id, name, values[cell] (null = no data), scale: "log"|"linear", domain [d0,d1] (2nd–98th
  pct), ramp ["#hex",...], format?, categories?}`.
* `lensScale` (world.js:169-176): log → `(ln(max(v,1e-9)) − ln d0)/(ln d1 − ln d0)`; linear → `(v − d0)/(d1 − d0)`.
* `applyLens(w, lens, band)` (world.js:180-210) recomputes `w.rgb`, `w.colors` (css strings), `w.dim`:
  * terrain (`lens = null`): `rgb = terrainColors`.
  * owner < 0: water keeps terrain colour; foreign → `shade(desaturate(base,.7), −.2)`.
  * owned: `c = v == null ? NO_DATA #55534d : rampColor(stops, t(v))` (`rampColor` clamps t to [0,1], piecewise-linear
    across n stops); **band dimming**: `band = [t0, t1]` in normalised units; out-of-band (or null) →
    `mix(desaturate(c,.92), DIM_RGB [36,42,52], .66)`, `dim[i] = 1`; finally `shade(c, shadeK·0.6)` (hill-shade kept).
* In the static pass with a lens: no terrain glyphs; state band α .45 (vs .62); rivers one quiet line; shore lobes +
  quiet waterline only; ocean texture, shelf etc. unchanged; **band edge** (`drawBandEdge`, map.js:531-556): along
  every in-band↔dimmed owned-cell edge, `rgba(10,8,4,.55)` 3 px under `rgba(255,236,170,.85)` 1.3 px (round caps).
  Banners on dimmed cells α .5; resources α .45.
* Lens or band change → `applyLens`, minimap rebuild, cache re-render (lens id and band are in the key).
* **Categorical lenses** (`format: "category"`): values are integer indices, `ramp` = category colours in order,
  `scale: "linear"`, `domain: [0, n−1]` → `t = k/(n−1)` lands exactly on stop k (exact colours, no interpolation).
  Legend swatch click sets band `catBand(k) = [k/(n−1) − .5/(n−1), k/(n−1) + .5/(n−1)]` (open-ended at the extremes)
  → "show only this category" via the same dimming. (ui/lenses.js:209-218.)

---------------------------------------------------------------------------------------------------------------------

## 8. Per-frame overlays

* `drawOverlay` (map.js:660-685), world transform:
  * **Selected state** (`drawSelectedState`): even-odd dim of everything outside (`rect ±1e5` + state outline loops
    from `stateOutline`, cached) `rgba(6,10,18,.4)`; then on the outline path: glow `rgba(255,200,90,.12+.1p)` 11 px,
    `rgba(255,214,120,.28+.14p)` 5.5 px, dark core `rgba(30,20,6,.85)` 3.2 px, **marching dashes** `#ffe7a3` 2 px
    `[9,6]` px, `lineDashOffset = −(t/1000·22)` px; `p = .5 + .5·sin(t/420)` during the ~3.87 s animation, else .6.
  * **Selected city**: hex outline `rgba(255,214,110,.5)` width `max(5px, .16R)` + `#ffe9a8` `max(2px, .05R)`.
  * **Hover cell**: hex outline `rgba(255,240,200,.9)` 2 px.
* **Highlight** (`state.highlight = {cells?, cities?, states?, resources?, dimOthers?, color? (#ffe08a)}`,
  overlays.js): group mask = cells ∪ cells of states; optional dim `rgba(6,10,18,.5)`; group outer edge
  `rgba(20,14,4,.8)` 4 px + colour 2 px; rings (4.5 px dark + 2.2 px colour) around cities (`max(.95R, 9px)`) and
  resource icons (from cached hits). Geometry cached per highlight object + version.
* **Registered overlays** `{id, z, space: "world"|"screen", draw(ctx, cam, app), hidden?, snapshot?}`: z < 100 drawn
  before banners, z ≥ 100 after; each try/catch'd (warn once).

---------------------------------------------------------------------------------------------------------------------

## 9. Snapshot, share image, og-image

* `render/snapshot.js renderToCanvas(target, cam, w, state, nation, opts)`: builds a temporary `Camera` sized to the
  target css size (`canvas/dpr`), `minScale 1e-4`, `maxScale ∞`; scale from `opts.scale` or `fit` ("contain" default:
  `cam.scale·min(kx,ky)`, "cover": max, "same"); calls `drawStatic` **directly into the target** (never touches the
  on-screen cache) with `snapshot: true` and `opts.staticLayers`; then `drawOverlay(…, now = 0)` (still frame; hover
  removed), highlight, overlays z < 100, banners (unless `banners:false`), overlays z ≥ 100. Returns `{cam, hits}`.
* Main's share renderer `renderShareMap(target, W, H)` (main.js:694-748):
  * Visible-area centre → world centre; frame laid out at about on-screen size and rendered at
    `k = clamp(W / visibleWidth, 1, 2)` pixel ratio (banners keep on-screen proportions).
  * Scale: `min(sCover, max(sContain, sNoFog))` with `sNoFog = min(cssW/(worldW·1.2), (cssH − 16)/landH)`; centre kept
    inside the world rect allowing 10% overhang; y nudged up 14 px (banners stand above cities).
  * `renderToCanvas(..., {banners:false, dpr:k, overlays: o.snapshot && z<100, staticLayers: l.snapshot !== false})`,
    then **`shareVignette`**: where the frame passes the world edge, a 70 px linear fade `rgba(9,24,42,.92 → 0)`;
    plus a radial vignette `rgba(9,24,42, 0 → .38)` from `0.55·min(W,H)` to the corner; then banners on top.
* `app/share.js composeImage` (adjacent, out of scope): `IMG_W 1600 × IMG_H 900`, `CAPTION_H 118` caption strip
  (gradient `#24364a → #111a25`, 3 px gold top rule `#c9a45c`, emblem: dark/gold/blue `#2a4d8f` disc + cream star,
  `bold 36px serif "UNITED STATES"` `#ecd08e`, italic subtitle "A strategy-map atlas of the real economy", lens icon +
  name + ramp, data credits). Accepts `{height}` for a shorter 1.91:1 social frame. File name
  `united-states-<lens|terrain>[-<selection-slug>].png`.
* **og-image.png** is a static 1200×630 asset (index.html:10-11: "a 1200x630 render of the home view"); no generator
  script exists in the repo. Its banners are an older style (a small bar under the name instead of growth chevrons)
  and its caption reads "civ-usa" — i.e. a one-off export from an earlier build of the same composer. For a clone,
  generate it with `composeImage(info, {height: 838})` (1600×838 ≈ 1.91:1) at the home view and downscale.

---------------------------------------------------------------------------------------------------------------------

## 10. Visual language (to keep or swap)

### 10.1 Palette
| Role | Value |
|---|---|
| Ocean / page background | `#0d2a47` (OCEAN_DEEP); loading bg `#0c2238`; theme-color `#131e2a` |
| Off-world sea mist | `rgba(24,48,74,.92)`; share vignette `rgba(9,24,42,…)` |
| Water table | ocean `#1b4266`, coast `#2d6d97`, lake `#3a80b0` → repainted `rgb(64,146,202)`; river `#3f8cc4` |
| Gold (primary accent) | `--gold #c9a45c`, `--gold-bright #ecd08e`; highlight `#ffe08a`, `#ffe7a3`, `#ffe9a8` |
| Ink (text) | `--ink #efe4c6`, `--ink-dim #b9ab88`; label fill `rgb(255,246,222)` |
| Panels | `--panel rgba(16,25,35,.98)`, `--panel-2 rgba(28,41,56,.98)`, `--line rgba(201,164,92,.55)` |
| Top bar | gradient `#24364a → #131e2a`, 1 px gold bottom border |
| Buttons | gradient `#3a5068 → #223244` (hover `#4a6584 → #2b4057`), active/pressed **bronze** `#5a4a24 → #3a2f15` |
| Banner metals | bronze `#ecd08a/#a8833f/#4f3a1b`, gold `#fff4c4/#e6bd55/#8d6418`, well `#2b3849/#18212d/#0e141b` |
| Medallions | default face `#24384f`, ring `#c9a45c`, glyph `#f8f0d8` / `#1c1710` |
| State "player colours" | the 12 `STATE_PALETTE` entries (§4.2) |
| Good / bad | `#9fd76a` / `#f08a6a` (CSS), growth `#8ff07c` / `#ff8a72` |
| Brand emblem | blue `#2a4d8f` disc, gold border, white ★ |

### 10.2 Typography
* Serif (all display: brand, state names, banner names, panel titles, buttons, plaques): `"Palatino Linotype",
  Palatino, "Book Antiqua", Georgia, serif` — uppercase + wide letter-spacing (.06–.22em) is the house style.
* Sans (numbers, UI body): `-apple-system, "Segoe UI", system-ui, sans-serif` (canvas: `-apple-system, system-ui,
  sans-serif`); `font-variant-numeric: tabular-nums` in the top bar.
* No web fonts are loaded.

### 10.3 Panel styling — the "bronze/parchment Civ" look (style.css)
`.panel` (style.css:27-34): `background: linear-gradient(180deg, var(--panel-2), var(--panel)); border: 1px solid
var(--line); box-shadow: 0 0 0 1px rgba(0,0,0,.6), 0 8px 24px rgba(0,0,0,.45), inset 0 1px 0 rgba(255,235,190,.08);
border-radius: 6px; backdrop-filter: blur(8px)`. I.e. dark navy glass + thin gold line + black outer hairline + warm
inner top highlight. Section headings: serif 12px, letter-spacing .18em, uppercase, gold, followed by a fading gold
rule (`h3::after` gradient). Rows: `rgba(0,0,0,.22)` with `rgba(201,164,92,.2)` border, gold on hover. Rank badges:
radial gold discs. Round icon wells (`.yr-ic`, `.lp-ic`, `.lg-ic`): dark radial `#2a3c52 → #121b26` with 2 px gold
border. Toast: pill, gold border, serif. Tooltip: `rgba(12,18,26,.96)`, gold line border, bold names serif gold.
`kbd`: gold text on `rgba(255,235,190,.08)` with 2 px bottom border. Mobile (≤ 700 px): panels become a bottom sheet,
minimap behind a toggle, modals full-screen.

---------------------------------------------------------------------------------------------------------------------

## 11. Theme coupling (everything US-specific in scope)

### 11.1 Must change for another country
| Where | What |
|---|---|
| index.html:6-26 | title, description, OG/Twitter titles, alt texts ("United States", "contiguous United States", Census/BEA/NOAA/USGS/EIA), canonical/og URLs `https://karpathy.ai/usaciv/` |
| index.html:9 | favicon: blue disc `#2a4d8f` + white 5-point star (US emblem) |
| index.html:31 | brand `★ United States` (and `title`) |
| index.html:36-37 | "Search cities & states" placeholder/aria |
| index.html:48, main.js:536 | canvas aria-label "Hex map of the contiguous United States" |
| index.html:84 | loading text (fine to keep) |
| style.css:52 | `.brand-emblem` blue `#2a4d8f` star disc |
| main.js:597-607 | `#state=` parsing: 2-digit **FIPS** or **postal code** or name; the app writes FIPS (`w.raw.states[i].fips`) |
| main.js:789 | share file name prefix `united-states-` |
| main.js:312 | `PORTRAIT_ZOOM = 1.3` tuned for a **wide** country ("country fills the width; Maine and Washington crop") — a tall country (India) needs the inverse logic (portrait fits naturally; landscape needs more width) |
| main.js:293-295 | `HOME_PAD_X = 92` (coastal banners at E/W edges), `HOME_PAD_Y = 26` — tune to the shape |
| main.js:712 | share framing `sNoFog` keeps the whole land height (assumes landscape land) |
| world.js:113 | `isCapital` fallback `city.id === "47900"` (Washington DC CBSA) |
| world.js:291-307 | state labels: uppercase full names, fallback to `abbr` (postal code) when < 18 km; size caps 150/40 km |
| world.js:402-413 | `stateIndex` resolves by `abbr`/`fips` |
| world.js:154, 193 | `FOREIGN` (owner −2) = Canada/Mexico "fog of war" colouring (concept reusable; data-defined) |
| terrain.js:58-62 | elevation ramp for foreign land (Canada/Mexico); fine but check range |
| map.js:340 | nation border colour (gold) between owned and FOREIGN — reusable concept |
| map.js:591-595 | small-state postal-code rule (DE, RI, CT, NJ, MD, DC) |
| map.js:355-357 | `RESOURCE_OVERVIEW_PER_STATE = 2` (tuned for 49 units) |
| art/terrain.js:373-382 | **Albers** constants (29.5°/45.5°/37.5°/−96°) and `SHIPPED_PROJ` (US grid). A new country must ship `world.json.projection` (and change the projection formula if not Albers), else lon/lat-based art degrades (pivots everywhere, random mesas) |
| art/terrain.js:411-419 | `onPlateau`: Colorado Plateau box (lat 35.8–38.6, lon −112.6…−107.8, 1400–2400 m) → mesas/buttes/red desert peaks |
| art/terrain.js:421-427, 683-692, 829-841 | `inGreatBasin` box (36.2–43.6, −120.3…−111.8): basin-and-range playas, N–S fault blocks |
| art/terrain.js:429-433, 733 | `pivotCountry` lon < −98 (High Plains centre-pivot irrigation) |
| art/terrain.js:449-463 | field orientation: township-and-range west of −82.5° (3° bands), metes-and-bounds east |
| art/terrain.js:648 | `RIDGE_BIAS = −0.45` (Appalachian SW–NE trend) |
| art/terrain.js:675-679, 716 | snow/alpine elevation thresholds (2400/3000/3200/3500 m; conifsnow > 2200 m) tuned to US ranges — Himalaya needs much higher |
| art/terrain.js:776-779, 1890 | saguaro `cactus` below 800 m in scrub (Sonoran desert) |
| art/terrain.js:495-498 | crop colours (corn/soy/wheat); red barns (`paintBarn`) |
| art/terrain.js:1251-1261 | MTN palettes `arid` (Great Basin), `desert` (Colorado Plateau) |
| art/city.js:383-465, 469-600 | village = New-England white **church with steeple** or Midwest **water tower** |
| art/city.js:662-830 | **capitol complex** = US Capitol dome, National Mall, reflecting pool, Washington Monument obelisk |
| art/city.js:1183-1481 | suburbs: cul-de-sacs, strip mall + parking lot, school field (US sprawl) |
| art/city.js:93-99 | class thresholds (150k/400k/1.5M/5M) tuned to US CBSA populations; India's cities are far larger/denser |
| banners.js:62-68 | `INDUSTRY_ICON` keyed by US NAICS/ACS sectors |
| banners.js:23 | imports `ext/cityView/fmt.js` (core → extension dependency; keep the file or inline it) |
| format.js:11-13, 20-24 | `$` money, `en-US` grouping, `popShort` K/M (India: ₹, lakh/crore, `en-IN`) |
| icons.js:750-788 | `m-army/navy/air-force/marines/guard/range` (US services); `y-gold` coin stack; `l-*`, `i-*` lens/industry glyphs mirror US data |
| art/sites.js:64-106 | `FORT_KINDS` = US armed-forces components; `isAirfieldName` US naming (NAS, MCAS, ALF, OLF) |
| art/sites.js:469-491, 1254-1269 | wonder motifs: carved (Mount Rushmore), gantry (launch tower), flight (First Flight), spike (Golden Spike), ballpark, mission, adobe pueblo, mound, statue… |
| art/improvements.js:29-32, 97, 135-187, 485-493 | road class 0 = **Interstate** (paved, kerbed), FAF freight modes |
| app/share.js (adjacent) | caption "UNITED STATES", star emblem, data credits |

### 11.2 Reuse as-is (theme-neutral engine)
hex.js (grid math), camera.js, sprites.js, lod.js, color.js (except palette choice), overlays.js, snapshot.js,
map.js pipeline (cache, z-steps, borders, fog, labels algorithm, resources declutter, selection animation),
world.js (hillshade, greedy colouring, label placement, lens colouring, outlines), water.js (all), terrain textures,
fields painter, forests/trees, hills, generic mountains (`rock`, `peak`, `green*`), pasture/meadow/marsh/ice, city
grid painter (towers/blocks/houses/parks), city dot, banner engine, icon engine (+ yields, UI, resource glyphs),
plaque, roads/rail/ports/airports/trade-route art, panel CSS. The "state" concept is generic (any first-level
admin unit with `fips`/`abbr`/`name`).

---------------------------------------------------------------------------------------------------------------------

## 12. Performance tricks and subtleties

1. **hex.js must mirror `pipeline/core/hexgrid.py` exactly**: pointy-top, odd-r offset (odd rows shifted right),
   `cx = W·(col + 0.5·(row&1))`, `cy = H·row`, neighbour order **E, SE, SW, W, NW, NE** with the even/odd offset tables
   (hex.js:7-10), corners at angles `60k − 30°` (k=0 upper-right … 5 top; edge d = corner d → d+1 faces neighbour d),
   `cellAt` cube rounding. Python uses `floor(v + 0.5)` to match JS `Math.round` on ties. Cell index `row·cols + col`.
   Every data file's `cell` depends on it.
2. Terrain-art Albers must match `pipeline/core/geo.py Albers + MapProjection` (`X = x + min_x − margin`,
   `Y = max_y + margin − y`). Ship `projection` in world.json.
3. Cache margin + pan lead + scaled blit during zoom → pans and zooms cost one `drawImage`; full re-render only on
   settle (static render 150–300 ms at a new zoom, mostly sprite painting, hence warm-up).
4. Quarter-octave / 1/6-octave sprite buckets: every zoom between buckets reuses canvases; LRU pixel budgets bound
   memory (~96 + 56 + 48 MB worst case).
5. Plan cache: per-cell stamp plans reused while panning at one zoom.
6. Patterns: textures and fields are single pattern fills per family through merged row-run polygons; alpha baked
   into tiles (Chrome is slow with pattern fill at globalAlpha < 1).
7. City-tile shadows collected by a dry run against a `Proxy` no-op context and filled once.
8. Rivers: one Path2D per river (avoid even-odd/winding cancellation); banks/body/centre in three batched passes.
9. Shore: Chaikin-smoothed loops cached per world, chunked (48 pts) for culling; the shore pass is **queued** by
   `drawWater` and executed by `drawRivers`, so it lands after land tiles + glyphs and before rivers/borders.
10. Hex tiles grown 0.7 px to hide seams; lakes repainted in one colour; sea depth steps blended radially.
11. Everything deterministic (`hash01`, mulberry32 with fixed seeds) → no shimmer across re-renders; sprites never
    mirrored (consistent upper-left light).
12. Device-pixel snapping of banners/icons/city sprites keeps them crisp at fractional positions.
13. Hit tests use data captured during rendering (banner rects in css px each frame; resource icons in km from the
    static pass); static layers expose `hit(x, y, Rpx)` in km, asked top-down only when active at the current zoom.
14. Per-world caches use `WeakMap` keyed by the prepared world (`shoreGeom`, `shoreInfo`, `metroSpill`, `geoTables`,
    plan caches, `stateOutlines` on `w`), so a new world invalidates naturally.
15. Gotchas: two different `SELECT_ANIM_MS` constants (main.js:49 = 33 ms frame interval; map.js:648 ≈ 3874 ms pulse
    length); `selectedCity` is in the cache key though the tile art ignores `selected`; `paintRidge`/`"ridge"` sprite
    is registered but unused by `planCell`; `Camera.fit` is unused by main (own home framing); `cities.json` **must be
    sorted by population desc** (banner loop `break`s at the floor); banners.js depends on `ext/cityView/fmt.js`.
16. Failure isolation: static layers, overlays and extension installs are each try/catch'd and logged once; the map
    keeps drawing.
17. Profiling hooks: `app.perf {static, frame, warm}` (last 60 ms samples), `app.stats()`, `drawStatic(opts.timings)`,
    `terrainArtStats()` / `spriteStats()`. Dev art gallery: `web/dev/art.html` (+ `gallery.js`) renders every art piece
    on synthetic worlds (no projection → hash-based region choices).
