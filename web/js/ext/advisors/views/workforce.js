// Workforce (India × MSME): who works in and owns India's small enterprises. ASUSE 2025 (NSO): women's share of
// workers and of proprietors, the share of firms that hire, workers per firm; Census 2011: women among
// household-industry artisans.
import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { pct, int, count3 } from "../core/fmt.js";
import { barList, rampLegend } from "../core/charts.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";

const CITY_MIN = 1000000;
const MEASURES = [
  { value: "women_owned", label: "Women-owned", fmt: (v) => pct(v, 0) },
  { value: "women_workers", label: "Women at work", fmt: (v) => pct(v, 0) },
  { value: "hiring", label: "Hiring", fmt: (v) => pct(v, 1) },
  { value: "workers_per_firm", label: "Workers / firm", fmt: (v) => v.toFixed(2) },
];

export function mount(ctx) {
  const { data, el, link } = ctx;
  const n = data.nat;
  const a = n.asuse || {}, art = n.artisans || {};
  const { states, metros, counties } = data.levels;

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Informal workers", value: count3(a.workers), sub: `${a.workers_per_firm?.toFixed(2) ?? "–"} per establishment` },
    { label: "Women at work", value: pct(a.female_workers, 0), sub: `women own ${pct(a.female_owned, 0)} of proprietary firms` },
    { label: "Firms that hire", value: pct(a.hiring, 1), sub: "the rest: owner and family alone" },
  ]));

  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  mapPicker(ctx, mapRow, {
    value: "women_owned",
    options: [{ value: "women_owned", label: "Women-owned", lens: () => "women_owned" },
      { value: "women_workers", label: "Women at work", lens: () => "women_workers" },
      { value: "hiring", label: "Employers", lens: () => "hiring" }, { value: "terrain", label: "Terrain", lens: () => null }],
  });

  // --- rankings ---------------------------------------------------------------------------------------------------
  let level = "states", measure = "women_owned", asc = false;
  const rBody = section(el, { title: "Who runs and works in small enterprises", note: `Informal non-farm establishments (ASUSE 2025). Cities are districts of 10 lakh+ people. Survey estimates: relative standard errors are often 10–30%.` });
  const rCtl = document.createElement("div");
  rCtl.className = "adv-row";
  rBody.appendChild(rCtl);
  segmented(rCtl, { label: "Areas", value: level, options: [{ value: "states", label: "States" }, { value: "metros", label: "Cities" }], onChange: (v) => { level = v; draw(); } });
  segmented(rCtl, { label: "Measure", value: measure, options: MEASURES.map(({ value, label }) => ({ value, label })), onChange: (v) => { measure = v; draw(); } });
  segmented(rCtl, { label: "Order", value: "top", options: [{ value: "top", label: "Highest" }, { value: "bottom", label: "Lowest" }], onChange: (v) => { asc = v === "bottom"; draw(); } });
  const rHost = document.createElement("div");
  rBody.appendChild(rHost);
  function draw() {
    rHost.innerHTML = "";
    const lv = level === "metros" ? metros : states;
    const m = MEASURES.find((x) => x.value === measure);
    const top = topBy(lv.rows, (r) => r.v[measure], { n: 14, asc, min: level === "metros" ? CITY_MIN : 0 });
    barList(rHost, {
      rows: top.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: m.fmt(x.v), row: x.r })),
      ariaLabel: "Areas", onHover: (r) => link.hover(r ? rowsHighlight(lv, [r.row]) : null), onClick: (r) => lv.focus(r.row),
    });
    const nv = { women_owned: a.female_owned, women_workers: a.female_workers, hiring: a.hiring, workers_per_firm: a.workers_per_firm }[measure];
    if (fin(nv)) rHost.insertAdjacentHTML("beforeend", `<p class="adv-note">India: ${esc(m.fmt(nv))}.</p>`);
  }
  draw();

  // --- women owners and women workers (districts) -----------------------------------------------------------------
  let scatter = null;
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  if (counties) {
    const sBody = section(el, { title: "Women owners and women workers", note: "Each dot is a district: women's share of proprietary informal firms across, women's share of their workers up, size = establishments, colour = share of firms that hire. Drag a rectangle to select districts." });
    const rows = counties.rows.filter((r) => fin(r.v.women_owned) && fin(r.v.women_workers));
    const dom = robustDomain(rows.map((r) => r.v.hiring), 0.02, true) || [0.03, 0.3];
    const color = colorScale({ type: "seq", domain: dom, ramp: RAMPS.seq, log: true });
    const big = topBy(rows, (r) => r.v.informal_est, { n: 6 }).map((x) => x.r.key);
    scatter = createScatter(sBody, {
      height: 300,
      points: rows.map((r) => ({ key: r.key, x: r.v.women_owned, y: r.v.women_workers, s: r.v.informal_est, c: r.v.hiring, label: r.name, sub: r.sub, row: r })),
      x: { label: "Women-owned share of proprietary firms", fmt: (v) => pct(v, 0) },
      y: { label: "Women's share of workers", fmt: (v) => pct(v, 0) },
      size: { label: "Informal establishments", fmt: count3, max: 13, min: 1.4 },
      color: (c) => color(c), colorLabel: "Hiring", colorFmt: (v) => pct(v, 1),
      labels: big,
      refY: fin(a.female_workers) ? [{ v: a.female_workers, label: "India" }] : [],
      onHover: (p) => link.hover(p ? rowsHighlight(counties, [p.row]) : null),
      onClick: (p) => counties.focus(p.row),
      onBrush: (set) => {
        const sel = set ? counties.rows.filter((r) => set.has(r.key)) : [];
        link.base(sel.length ? rowsHighlight(counties, sel, { dim: true }) : null, { frame: sel.length > 1 });
        selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> districts · ${count3(sel.reduce((s, r) => s + (r.v.informal_workers || 0), 0))} workers<br><span class="sub">${sel.slice(0, 6).map((r) => `${esc(r.name)}, ${esc(r.sub)}`).join(" · ")}</span> ${frameBtn()}<button type="button" class="adv-mini" data-clear>Clear</button>` : "";
      },
    });
    sBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: dom, fmt: (v) => pct(v, 1), label: "Share of firms that hire (ASUSE 2025)", log: true }));
    sBody.appendChild(selInfo);
    selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; } });
  }

  // --- artisans (Census 2011) ---------------------------------------------------------------------------------------
  const aBody = section(el, { title: "Women among household artisans", note: `Household-industry workers (weavers, potters, artisans working at home with family labour), Census 2011. India: ${pct(art.women_share, 0)} are women. Cities of 10 lakh+ people.` });
  const aTop = topBy(metros.rows, (r) => (fin(r.v.artisans) && r.v.artisans >= 5000 ? r.v.artisan_women : null), { n: 10, min: CITY_MIN });
  barList(aBody, {
    rows: aTop.map((x) => ({ key: x.r.key, label: x.r.name, sub: `${x.r.sub} · ${count3(x.r.v.artisans)} artisans`, value: x.v, text: pct(x.v, 0), row: x.r })),
    ariaLabel: "Cities by women's share of artisans", onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null), onClick: (r) => metros.focus(r.row),
  });

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["asuse_districts", "census2011"], [
    "ASUSE counts informal non-farm establishments: women-owned is the share of proprietary establishments whose owner is a woman.",
    "Household-industry workers are from the Census 2011 Primary Census Abstract, the latest census.",
  ]));
  return {
    onMapHover(h) {
      const r = h.cell >= 0 && counties ? counties.rowAtCell(h.cell) : null;
      scatter?.setHot(r ? r.key : null);
    },
    onEscape() {
      if (scatter?.selected) { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; return true; }
      return false;
    },
  };
}
