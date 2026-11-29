// Treasurer (India × MSME): the value India's informal enterprises add and what they pay. ASUSE 2025 (NSO) district
// estimates, summed to cities and states: gross value added (the Gold yield), GVA per worker and per establishment,
// and emoluments per hired worker.
import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { pct, int, count3, money } from "../core/fmt.js";
import { barList, rampLegend } from "../core/charts.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";

const CITY_MIN = 1000000;
const MEASURES = [
  { value: "informal_gva", label: "GVA", fmt: money },
  { value: "gva_per_worker", label: "Per worker", fmt: money },
  { value: "gva_per_firm", label: "Per firm", fmt: money },
  { value: "wage", label: "Wage", fmt: money },
];

export function mount(ctx) {
  const { data, el, link } = ctx;
  const n = data.nat;
  const a = n.asuse || {};
  const { states, metros, counties } = data.levels;

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Informal GVA", value: money(a.gva), sub: `${count3(a.establishments)} establishments` },
    { label: "GVA per worker", value: money(a.gva_per_worker), sub: `${money(a.gva_per_firm)} per firm` },
    { label: "Wage per hired worker", value: money(a.wage), sub: `${pct(a.hiring, 0)} of firms hire` },
  ]));

  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  mapPicker(ctx, mapRow, {
    value: "productivity",
    options: [{ value: "productivity", label: "GVA / worker", lens: () => "productivity" },
      { value: "wage", label: "Wages", lens: () => "wage" }, { value: "registered", label: "Formalised", lens: () => "registered" },
      { value: "informal", label: "Informal firms", lens: () => "informal_density" }, { value: "terrain", label: "Terrain", lens: () => null }],
  });

  // --- rankings ---------------------------------------------------------------------------------------------------
  let level = "states", measure = "informal_gva";
  const rBody = section(el, { title: "Where informal enterprises add most", note: `Gross value added by informal non-farm market establishments (ASUSE 2025): the Gold yield. Cities are districts of 10 lakh+ people. Delhi, Chandigarh and Lakshadweep have no district estimate.` });
  const rCtl = document.createElement("div");
  rCtl.className = "adv-row";
  rBody.appendChild(rCtl);
  segmented(rCtl, { label: "Areas", value: level, options: [{ value: "states", label: "States" }, { value: "metros", label: "Cities" }], onChange: (v) => { level = v; draw(); } });
  segmented(rCtl, { label: "Measure", value: measure, options: MEASURES.map(({ value, label }) => ({ value, label })), onChange: (v) => { measure = v; draw(); } });
  const rHost = document.createElement("div");
  rBody.appendChild(rHost);
  function draw() {
    rHost.innerHTML = "";
    const lv = level === "metros" ? metros : states;
    const m = MEASURES.find((x) => x.value === measure);
    const top = topBy(lv.rows, (r) => r.v[measure], { n: 14, min: level === "metros" ? CITY_MIN : 0 });
    barList(rHost, {
      rows: top.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: m.fmt(x.v), row: x.r })),
      ariaLabel: "Leaders", onHover: (r) => link.hover(r ? rowsHighlight(lv, [r.row]) : null), onClick: (r) => lv.focus(r.row),
    });
    const nv = { informal_gva: a.gva, gva_per_worker: a.gva_per_worker, gva_per_firm: a.gva_per_firm, wage: a.wage }[measure];
    rHost.insertAdjacentHTML("beforeend", `<p class="adv-note">India: ${esc(m.fmt(nv))}${measure === "informal_gva" ? " a year" : " a year"}.</p>`);
  }
  draw();

  // --- productivity and pay (districts) ----------------------------------------------------------------------------
  let scatter = null;
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  if (counties) {
    const sBody = section(el, { title: "Do productive districts pay more?", note: "Each dot is a district: GVA per worker in its informal enterprises across, emoluments per hired worker up (both log scale), size = establishments, colour = share of firms that are registered under some act. Drag a rectangle to select districts." });
    const rows = counties.rows.filter((r) => fin(r.v.gva_per_worker) && fin(r.v.wage));
    const dom = robustDomain(rows.map((r) => r.v.registered), 0.02, false) || [0.2, 0.8];
    const color = colorScale({ type: "seq", domain: dom, ramp: RAMPS.seq });
    const big = topBy(rows, (r) => r.v.informal_gva, { n: 6 }).map((x) => x.r.key);
    scatter = createScatter(sBody, {
      height: 300,
      points: rows.map((r) => ({ key: r.key, x: r.v.gva_per_worker, y: r.v.wage, s: r.v.informal_est, c: r.v.registered, label: r.name, sub: r.sub, row: r })),
      x: { label: "GVA per worker (₹ a year)", fmt: money, log: true },
      y: { label: "Wage per hired worker (₹ a year)", fmt: money, log: true },
      size: { label: "Informal establishments", fmt: count3, max: 13, min: 1.4 },
      color: (c) => color(c), colorLabel: "Registered", colorFmt: (v) => pct(v, 0),
      labels: big,
      refY: fin(a.wage) ? [{ v: a.wage, label: "India" }] : [],
      onHover: (p) => link.hover(p ? rowsHighlight(counties, [p.row]) : null),
      onClick: (p) => counties.focus(p.row),
      onBrush: (set) => {
        const sel = set ? counties.rows.filter((r) => set.has(r.key)) : [];
        link.base(sel.length ? rowsHighlight(counties, sel, { dim: true }) : null, { frame: sel.length > 1 });
        selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> districts · ${money(sel.reduce((s, r) => s + (r.v.informal_gva || 0), 0))} GVA<br><span class="sub">${sel.slice(0, 6).map((r) => `${esc(r.name)}, ${esc(r.sub)}`).join(" · ")}</span> ${frameBtn()}<button type="button" class="adv-mini" data-clear>Clear</button>` : "";
      },
    });
    sBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: dom, fmt: (v) => pct(v, 0), label: "Registered share of informal firms (ASUSE 2025)" }));
    sBody.appendChild(selInfo);
    selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; } });
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["asuse_districts"], [
    "ASUSE covers unincorporated non-farm enterprises: proprietary and partnership establishments, which are nearly all micro enterprises. Registered companies are not in it.",
    "GVA counts market establishments; district estimates have relative standard errors often around 10–30%.",
    "A city's or state's wage is the districts' emoluments per hired worker, weighted by their hiring establishments.",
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
