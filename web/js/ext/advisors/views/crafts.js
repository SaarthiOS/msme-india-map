// Clusters & crafts (India × MSME): India's artisan enterprises. SFURTI traditional-industry clusters (Ministry of
// MSME), GI-tagged handicraft, handloom, food and manufactured products (GI Registry), and household-industry
// artisans (Census 2011). The map shows the clusters and GI products as resources.
import { esc, fin } from "../core/util.js";
import { int, count3, money, pct } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { section, tiles, segmented, mapPicker, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";

const GI_LABEL = { textile: "Handloom & textile", craft: "Handicraft", food: "Foodstuff", manufactured: "Manufactured" };
const GI_COLOR = { textile: "#d65d8a", craft: "#c98a3c", food: "#e07a3c", manufactured: "#7fa7c9" };
const SECTOR_COLOR = ["#e0a03c", "#c46a4f", "#6e9a3c", "#4fa3e0", "#9a7bc9", "#d65d8a", "#3d9a92", "#c9a43a", "#8a8a8a"];

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const cl = n.clusters || {}, gi = n.gi || {}, art = n.artisans || {};
  const { states, metros } = data.levels;
  ctx.setShowResources(true);

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "SFURTI clusters", value: int(cl.count), sub: `${int(cl.functional)} functional · ${money(cl.grant_inr)} central grant` },
    { label: "Artisans in clusters", value: count3(cl.artisans), sub: `${count3(art.workers)} household artisans (2011)` },
    { label: "GI craft & food products", value: int(gi.count), sub: Object.entries(gi.kinds || {}).map(([k, v]) => `${v} ${(GI_LABEL[k] || k).toLowerCase()}`).join(" · ") },
  ]));

  // --- the map: resources filtered by kind, over a lens ---------------------------------------------------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  mapPicker(ctx, mapRow, {
    value: "terrain",
    options: [{ value: "terrain", label: "Terrain", lens: () => null }, { value: "artisans", label: "Artisans", lens: () => "artisans" },
      { value: "msme", label: "MSME density", lens: () => "msme_density" }],
  });
  const fRow = document.createElement("div");
  fRow.className = "adv-row";
  mapRow.appendChild(fRow);
  const KINDS = { all: null, clusters: ["cluster"], gi: ["gi_textile", "gi_craft", "gi_food", "gi_manufactured"] };
  segmented(fRow, {
    label: "Show", value: "all",
    options: [{ value: "all", label: "Clusters & GI" }, { value: "clusters", label: "Clusters" }, { value: "gi", label: "GI products" }],
    onChange: (v) => ctx.setResourceFilter(KINDS[v] ? { types: new Set(KINDS[v]) } : null),
  });

  // --- clusters by sector ------------------------------------------------------------------------------------------
  const items = data.items || [];
  const clusters = items.filter((it) => it.type === "cluster");
  const bySector = new Map();
  for (const it of clusters) {
    const k = it.sector || "Other";
    if (!bySector.has(k)) bySector.set(k, []);
    bySector.get(k).push(it);
  }
  const cityRows = (list) => [...new Set(list.map((it) => it.cbsa).filter(Boolean))].map((id) => metros.byKey.get(id)).filter(Boolean);
  const sBody = section(el, { title: "SFURTI clusters by sector", note: "Traditional-industry clusters approved under SFURTI, by sector (count, artisans). Hover a sector to light up its cities; click to show only clusters on the map." });
  const secRows = [...bySector.entries()].sort((a, b) => b[1].length - a[1].length).map(([sec, list], k) => ({
    key: sec, label: sec, value: list.length, text: `${list.length} · ${count3(list.reduce((s, it) => s + (it.value || 0), 0))} artisans`, color: SECTOR_COLOR[k % SECTOR_COLOR.length], list,
  }));
  barList(sBody, {
    rows: secRows, ariaLabel: "Clusters by sector",
    onHover: (row) => link.hover(row ? rowsHighlight(metros, cityRows(row.list), { dim: true }) : null),
    onClick: (row) => { ctx.setResourceFilter({ types: new Set(["cluster"]) }); link.base(rowsHighlight(metros, cityRows(row.list), { dim: true }), { frame: true }); },
  });

  // --- where: states and cities --------------------------------------------------------------------------------------
  let level = "states", measure = "sfurti_artisans";
  const wBody = section(el, { title: "Where the craft economy is", note: "Clusters and their artisans (SFURTI), GI products placed in the area, and household-industry artisans (Census 2011). A state's GI count includes GIs named after the whole state." });
  const wCtl = document.createElement("div");
  wCtl.className = "adv-row";
  wBody.appendChild(wCtl);
  segmented(wCtl, { label: "Areas", value: level, options: [{ value: "states", label: "States" }, { value: "metros", label: "Cities" }], onChange: (v) => { level = v; draw(); } });
  segmented(wCtl, {
    label: "Measure", value: measure,
    options: [{ value: "sfurti_artisans", label: "Cluster artisans" }, { value: "sfurti_clusters", label: "Clusters" }, { value: "gi_products", label: "GI products" }, { value: "artisan_share", label: "Artisan share" }],
    onChange: (v) => { measure = v; draw(); },
  });
  const wHost = document.createElement("div");
  wBody.appendChild(wHost);
  function draw() {
    wHost.innerHTML = "";
    const lv = level === "metros" ? metros : states;
    const top = topBy(lv.rows, (r) => (r.v[measure] > 0 ? r.v[measure] : null), { n: 14 });
    const fmt = measure === "artisan_share" ? (v) => pct(v, 1) : count3;
    barList(wHost, {
      rows: top.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: fmt(x.v), row: x.r })),
      ariaLabel: "Areas", onHover: (r) => link.hover(r ? rowsHighlight(lv, [r.row]) : null), onClick: (r) => lv.focus(r.row),
    });
  }
  draw();

  // --- GI products ----------------------------------------------------------------------------------------------------
  const gBody = section(el, { title: "GI-tagged products", note: "Registered Geographical Indications for goods that artisans and small producers make (agricultural and natural GIs are left out). Click a kind to show only it on the map." });
  const kinds = Object.entries(gi.kinds || {}).sort((a, b) => b[1] - a[1]);
  barList(gBody, {
    rows: kinds.map(([k, v]) => ({ key: k, label: GI_LABEL[k] || k, value: v, text: int(v), color: GI_COLOR[k] })),
    ariaLabel: "GI products by kind",
    onClick: (row) => ctx.setResourceFilter({ types: new Set([`gi_${row.key}`]) }),
  });
  const placed = items.filter((it) => it.type.startsWith("gi_")).length;
  gBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${int(placed)} of ${int(gi.count)} are on the map: the rest are named after a whole state or a community, and are listed in each state's panel.</p>`);

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["sfurti", "gi_registry", "census2011"], [
    "SFURTI lists clusters approved since 2014, with the artisans each was designed for; a cluster's status is as the dashboard showed it on the day it was fetched.",
    "A GI is placed in a district when its name names the district or a town in it (\"Moradabad Metal Craft\"); a GI can be made across a wider area.",
    `Household-industry workers are ${pct(art.share, 1)} of India's workers (Census 2011, the latest census).`,
  ]));
  void app; void esc; void fin;
  return {};
}
