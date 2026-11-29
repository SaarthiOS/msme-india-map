// MSME advisor (India fork, new): where India's micro, small and medium enterprises register, what they make, how
// fast registrations grow, and who runs the informal firms. Data: Udyam (cities.json / states.json `udyam`,
// nation.json), ASUSE 2025 (`asuse`), ODOP (districts.json, loaded on demand) and the district table. Who runs the
// firms is the Workforce advisor; what they add and pay is the Treasurer's.
import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { pct, int, count3 } from "../core/fmt.js";
import { barList, rampLegend } from "../core/charts.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";

const CITY_MIN = 1000000; // cities (districts) of 10 lakh+ people in the rankings
const FY = (y) => `FY${y.slice(2, 4)}-${y.slice(5)}`;

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const nu = n.udyam || {};
  const { states, metros, counties } = data.levels;
  const live = app.data.states?.reduce((a, s) => a + (s.udyam_live?.udyam || 0), 0) || null;
  const ime = app.data.states?.reduce((a, s) => a + (s.udyam_live?.ime || 0), 0) || null;

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Registered FY22–26", value: count3(nu.total), sub: `${nu.per_1000?.toFixed(1) ?? "–"} per 1,000 people` },
    { label: "All Udyam to date", value: count3(live), sub: ime ? `+ ${count3(ime)} on Udyam Assist` : "MSME Dashboard" },
    { label: "Makers", value: pct(nu.total ? nu.manufacturing / nu.total : null, 0), sub: `services ${pct(nu.total ? nu.services / nu.total : null, 0)} · trade ${pct(nu.total ? nu.trading / nu.total : null, 0)}` },
  ]));

  // --- the map ----------------------------------------------------------------------------------------------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const lens = (value, label, id) => ({ value, label, lens: () => id });
  const picker = mapPicker(ctx, mapRow, {
    value: "density",
    options: [lens("density", "Density", "msme_density"), lens("new", "New", "new_msmes"), lens("momentum", "Momentum", "momentum"),
      lens("makers", "Makers", "manufacturing"), lens("sm", "S&M", "small_medium"),
      { value: "terrain", label: "Terrain", lens: () => null }],
  });

  // --- where MSMEs register ---------------------------------------------------------------------------------------
  let level = "metros", measure = "msme_per_1000";
  const rBody = section(el, { title: "Where MSMEs register", note: `Udyam registrations ${FY((app.data.nation?.udyam_years || ["2021-22"])[0])} to ${FY((app.data.nation?.udyam_years || []).at(-1) || "2025-26")}. Cities are districts (or merged metros) of 10 lakh+ people. Registration is voluntary, so outreach drives show up here too.` });
  const rCtl = document.createElement("div");
  rCtl.className = "adv-row";
  rBody.appendChild(rCtl);
  segmented(rCtl, { label: "Areas", value: level, options: [{ value: "metros", label: "Cities" }, { value: "states", label: "States" }], onChange: (v) => { level = v; drawRank(); } });
  segmented(rCtl, { label: "Measure", value: measure, options: [{ value: "msme_per_1000", label: "Per 1,000" }, { value: "msmes", label: "Count" }, { value: "new_per_1000", label: "New / 1,000" }, { value: "manufacturing_share", label: "Makers %" }, { value: "small_medium_share", label: "S&M %" }], onChange: (v) => { measure = v; drawRank(); } });
  const rHost = document.createElement("div");
  rBody.appendChild(rHost);
  function drawRank() {
    rHost.innerHTML = "";
    const lv = level === "metros" ? metros : states;
    const top = topBy(lv.rows, (r) => r.v[measure], { n: 12, min: level === "metros" ? CITY_MIN : 0 });
    const fmt = measure === "msmes" ? count3 : measure === "manufacturing_share" ? (v) => pct(v, 0) : measure === "small_medium_share" ? (v) => pct(v, 1) : measure === "new_per_1000" ? (v) => v.toFixed(2) : (v) => v.toFixed(1);
    barList(rHost, {
      rows: top.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: fmt(x.v), row: x.r })),
      ariaLabel: "Leaders", onHover: (r) => link.hover(r ? rowsHighlight(lv, [r.row]) : null), onClick: (r) => lv.focus(r.row),
    });
  }
  drawRank();

  // --- registrations by year --------------------------------------------------------------------------------------
  const yrs = Object.entries(n.udyam_years || {});
  const yBody = section(el, { title: "Registrations by year", note: "New Udyam registrations in each financial year, all of India. Hover a city's bar below to compare its own momentum: FY2025-26 registrations ÷ FY2022-23." });
  if (yrs.length) {
    barList(yBody, { rows: yrs.map(([y, v]) => ({ key: y, label: FY(y), value: v, text: count3(v), color: "#d9823b" })), ariaLabel: "Registrations by financial year" });
  }
  yBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Fastest-rising cities</h4>`);
  const fast = topBy(metros.rows, (r) => r.v.momentum, { n: 8, min: CITY_MIN });
  barList(yBody, {
    rows: fast.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: `×${x.v.toFixed(2)}`, row: x.r, tone: "good" })),
    ariaLabel: "Fastest-rising cities", onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null), onClick: (r) => metros.focus(r.row),
  });

  // --- what cities are known for (ODOP) ---------------------------------------------------------------------------
  const oBody = section(el, { title: "What cities are known for", note: "Each city's flagship ODOP product (One District One Product, V33): the badge on its banner. Hover a sector to see its cities on the map." });
  const odHost = document.createElement("div");
  oBody.appendChild(odHost);
  odHost.innerHTML = `<p class="adv-note">Loading ODOP…</p>`;
  app.loadData("districts").then((dd) => {
    if (!dd?.cities) { odHost.innerHTML = `<p class="adv-empty">districts.json is not built.</p>`; return; }
    const cat = new Map((dd.catalog || []).map((c) => [c.id, c]));
    const bySector = new Map();
    for (const r of metros.rows) {
      const flag = (dd.cities[r.key]?.products || []).find((p) => p.category === "Primary");
      if (!flag) continue;
      if (!bySector.has(flag.sector)) bySector.set(flag.sector, []);
      bySector.get(flag.sector).push({ r, flag });
    }
    const SECTOR_DISTRICT = { Manufacturing: "industrial_zone", Textile: "loom_quarter", Handloom: "loom_quarter", Handicraft: "artisan_quarter", "Food Processing": "food_works", Dairy: "food_works", Agriculture: "farmstead", Marine: "harbor", Tourism: "entertainment_complex" };
    const rows = [...bySector.entries()].sort((a, b) => b[1].length - a[1].length).map(([sec, list]) => ({
      key: sec, label: sec, value: list.length, text: `${list.length} cities`, color: cat.get(SECTOR_DISTRICT[sec])?.color || "#8a8a8a", list,
    }));
    odHost.innerHTML = "";
    barList(odHost, {
      rows, ariaLabel: "Flagship ODOP products by sector",
      onHover: (row) => link.hover(row ? rowsHighlight(metros, row.list.map((x) => x.r), { dim: true }) : null),
      onClick: (row) => {
        link.base(rowsHighlight(metros, row.list.map((x) => x.r), { dim: true }), { frame: true });
        odInfo.innerHTML = `<b>${esc(row.label)}</b>: ${row.list.slice(0, 14).map((x) => `${esc(x.r.name)} <span class="sub">(${esc(x.flag.product)})</span>`).join(" · ")}${row.list.length > 14 ? ` … +${row.list.length - 14}` : ""} <button type="button" class="adv-mini" data-clear>Clear</button>`;
      },
    });
    const odInfo = document.createElement("div");
    odInfo.className = "adv-brushinfo";
    odHost.appendChild(odInfo);
    odInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { link.base(null); odInfo.innerHTML = ""; } });
  }, () => { odHost.innerHTML = `<p class="adv-empty">ODOP data could not be loaded.</p>`; });

  // --- registered vs informal (districts) -------------------------------------------------------------------------
  let scatter = null;
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  if (counties) {
    const sBody = section(el, { title: "How much of the informal base registers", note: "Each dot is a district: informal non-farm establishments per 1,000 people across (ASUSE 2025), MSMEs registered on Udyam per 1,000 up (FY2021-22 to FY2025-26), both log scale; size = informal establishments, colour = share of informal firms registered under any act. High and left: registrations run ahead of the informal base. Drag a rectangle to select districts." });
    const rows = counties.rows.filter((r) => fin(r.v.informal_per_1000) && fin(r.v.msme_per_1000) && r.v.msme_per_1000 > 0);
    const rDom = robustDomain(rows.map((r) => r.v.registered), 0.02, false) || [0.2, 0.8];
    const rColor = colorScale({ type: "seq", domain: rDom, ramp: RAMPS.seq });
    const big = topBy(rows, (r) => r.v.msmes, { n: 6 }).map((x) => x.r.key);
    scatter = createScatter(sBody, {
      height: 300,
      points: rows.map((r) => ({ key: r.key, x: r.v.informal_per_1000, y: r.v.msme_per_1000, s: r.v.informal_est, c: r.v.registered, label: r.name, sub: r.sub, row: r })),
      x: { label: "Informal establishments per 1,000 people", fmt: (v) => v.toFixed(0), log: true },
      y: { label: "Udyam MSMEs per 1,000 people", fmt: (v) => v.toFixed(0), log: true },
      size: { label: "Informal establishments", fmt: count3, max: 13, min: 1.4 },
      color: (c) => rColor(c), colorLabel: "Registered", colorFmt: (v) => pct(v, 0),
      labels: big,
      refY: fin(nu.per_1000) ? [{ v: nu.per_1000, label: "India" }] : [],
      onHover: (p) => link.hover(p ? rowsHighlight(counties, [p.row]) : null),
      onClick: (p) => counties.focus(p.row),
      onBrush: (set) => {
        const sel = set ? counties.rows.filter((r) => set.has(r.key)) : [];
        link.base(sel.length ? rowsHighlight(counties, sel, { dim: true }) : null, { frame: sel.length > 1 });
        selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> districts · ${count3(sel.reduce((a, r) => a + (r.v.msmes || 0), 0))} MSMEs<br><span class="sub">${sel.slice(0, 6).map((r) => `${esc(r.name)}, ${esc(r.sub)}`).join(" · ")}</span> ${frameBtn()}<button type="button" class="adv-mini" data-clear>Clear</button>` : "";
      },
    });
    sBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: rDom, fmt: (v) => pct(v, 0), label: "Registered share of informal firms (ASUSE 2025)" }));
    sBody.appendChild(selInfo);
    selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; } });
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["udyam_districts", "udyam_states", "asuse_districts", "odop"], [
    "Udyam counts <b>registrations</b>: registration is free and voluntary, so a high count also reflects outreach (and the Census 2011 denominator understates today's population).",
    "Registrations FY2021-22 to FY2025-26 are new registrations in those years; the MSME Dashboard total also includes the scheme's first months (from July 2020) and informal micro enterprises on the Udyam Assist Platform.",
    "ASUSE district figures are survey estimates with relative standard errors often around 10–30%. Delhi, Chandigarh and Lakshadweep have none.",
    "ODOP products name what a district is known for and promotes, not how much of it is produced.",
  ]));
  void picker;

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
