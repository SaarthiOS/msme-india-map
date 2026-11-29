// Manufacturing advisor (India × MSME, "Master of Works"): what India's small manufacturers make, where, and how
// they fare. MSME-only first:
//   * the live Udyam register (data.gov.in): manufacturing MSMEs by industry family and NIC 5-digit activity in every
//     district, as location quotients against India's makers, and registrations by year;
//   * the May 2021 Udyam cohort: jobs per unit and women-owned share by NIC division (India);
//   * ASUSE 2025 via the MoSPI API: informal manufacturing by state and by NIC division (India);
//   * MSE-CDP common facility centres.
// Census 2011 table B-18 (all manufacturing workers, MSMEs and large factories alike) closes as a 2011 comparison.
import { esc, fin } from "../core/util.js";
import { pct, int, count3, money } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { section, tiles, segmented, selectBox, mapPicker, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";

const MIN_MAKERS = 300; // a city counts for a family's ranking with at least this many makers in it

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const nation = app.data.nation || {};
  const n = data.nat;
  const mk = n.makers || {};
  const c21 = n.makers_2021 || {};
  const im = nation.informal_mfg || {};
  const fams = (nation.mfg_families || []).filter((f) => f.id !== "other");
  const famById = Object.fromEntries((nation.mfg_families || []).map((f) => [f.id, f]));
  const names5 = nation.nic5_names || {};
  const divName = (code) => String((nation.nic_names || {})[code] || `NIC ${code}`).replace(/^Manufacture of /, "");
  const { states, metros } = data.levels;
  const cfcTotal = (app.data.states || []).reduce((a, s) => a + (s.cfc?.count || 0), 0);

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Makers on the register", value: count3(mk.units), sub: `${pct(mk.share, 0)} of MSMEs on Udyam` },
    { label: "Jobs per maker", value: fin(c21.jobs_per_unit) ? c21.jobs_per_unit.toFixed(1) : "–", sub: `May 2021 cohort · ${pct(c21.women_owned, 0)} women-owned` },
    { label: "Informal manufacturing", value: count3(im.workers), sub: `${money(im.gva_per_worker)} GVA per worker` },
  ]));

  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  mapPicker(ctx, mapRow, {
    value: "leading",
    options: [{ value: "leading", label: "Leading industry", lens: () => "mfg_leading" },
      { value: "makers", label: "Makers / 1,000", lens: () => "makers_density" },
      { value: "share", label: "Makers' share", lens: () => "manufacturing" }, { value: "terrain", label: "Terrain", lens: () => null }],
  });

  // --- what India's makers make, and the cities that specialise ------------------------------------------------------
  const fBody = section(el, { title: "What India's MSMEs make", note: "Manufacturing MSMEs on the live Udyam register by industry family (main, first-listed activity). Pick a family to see the cities most specialised in it." });
  barList(fBody, {
    rows: (mk.families || []).map(([id, v]) => ({ key: id, label: famById[id]?.name || id, value: v, text: `${count3(v)} · ${pct(v / mk.units, 0)}`, color: famById[id]?.color })),
    ariaLabel: "Manufacturing MSMEs by family",
    onClick: (r) => { if (r.key === "other") return; fam = r.key; famSel.set(fam); drawFam(); },
  });
  let fam = (mk.families || []).find((f) => f[0] !== "other")?.[0] || "textiles", famMeasure = "lq";
  const fCtl = document.createElement("div");
  fCtl.className = "adv-row";
  fBody.appendChild(fCtl);
  const famSel = selectBox(fCtl, { label: "Family", value: fam, options: fams.map((f) => ({ value: f.id, label: f.name })), onChange: (v) => { fam = v; drawFam(); } });
  segmented(fCtl, { label: "Rank by", value: famMeasure, options: [{ value: "lq", label: "Specialisation" }, { value: "count", label: "Makers" }], onChange: (v) => { famMeasure = v; drawFam(); } });
  const fHost = document.createElement("div");
  fBody.appendChild(fHost);
  const famOf = (r) => (r.ref?.makers?.families || []).find((x) => x[0] === fam) || null;
  function drawFam() {
    fHost.innerHTML = "";
    const top = topBy(metros.rows, (r) => {
      const f = famOf(r);
      if (!f || f[1] < MIN_MAKERS) return null;
      return famMeasure === "lq" ? f[2] : f[1];
    }, { n: 12 });
    barList(fHost, {
      rows: top.map((x) => {
        const f = famOf(x.r);
        const act = (x.r.ref.makers.top_nic5 || []).find((a) => a[0].slice(0, 2) && famById[fam]?.divisions.includes(a[0].slice(0, 2)));
        return { key: x.r.key, label: x.r.name, sub: `${x.r.sub} · ${count3(f[1])} makers${act ? ` · ${names5[act[0]] || ""}` : ""}`, value: x.v, text: famMeasure === "lq" ? `×${x.v.toFixed(1)}` : count3(x.v), row: x.r, color: famById[fam]?.color };
      }),
      ariaLabel: "Cities", onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null), onClick: (r) => metros.focus(r.row),
    });
    fHost.insertAdjacentHTML("beforeend", `<p class="adv-note">×N: the family's share of the city's makers ÷ India's share. Cities with at least ${int(MIN_MAKERS)} makers in the family.</p>`);
  }
  drawFam();

  // --- registrations by year ------------------------------------------------------------------------------------------
  const fy = Object.entries(mk.by_fy || {}).filter(([y]) => /^\d{4}-\d{2}$/.test(y));
  if (fy.length) {
    const yBody = section(el, { title: "Makers registering, by year", note: "Manufacturing MSMEs on the live register by the financial year they registered on Udyam (the scheme began in July 2020; units that have since left the register are not counted)." });
    barList(yBody, { rows: fy.map(([y, v]) => ({ key: y, label: `FY${y}`, value: v, text: count3(v), color: "#7a8aa0" })), ariaLabel: "Makers by registration year" });
  }

  // --- jobs and ownership by industry (May 2021 cohort) ---------------------------------------------------------------
  const dj = Object.entries(c21.div_jobs || {}).filter(([, v]) => v[0] >= 150);
  if (dj.length) {
    let jKey = "jobs";
    const jBody = section(el, { title: "Jobs per maker, by industry", note: `Manufacturing MSMEs registered on Udyam in May 2021 (${int(c21.units)} of them): average employment per unit by NIC division. One month's cohort, the only Udyam table with each unit's employment.` });
    segmented(jBody, { label: "Measure", value: jKey, options: [{ value: "jobs", label: "Jobs per unit" }, { value: "units", label: "Units" }], onChange: (v) => { jKey = v; drawJ(); } });
    const jHost = document.createElement("div");
    jBody.appendChild(jHost);
    function drawJ() {
      jHost.innerHTML = "";
      const rows = dj.map(([d, [u, e]]) => ({ d, u, per: e / u })).sort((a, b) => (jKey === "jobs" ? b.per - a.per : b.u - a.u)).slice(0, 14);
      barList(jHost, { rows: rows.map((r) => ({ key: r.d, label: divName(r.d), sub: `NIC ${r.d}`, value: jKey === "jobs" ? r.per : r.u, text: jKey === "jobs" ? r.per.toFixed(1) : int(r.u) })), ariaLabel: "Divisions" });
      jHost.insertAdjacentHTML("beforeend", `<p class="adv-note">India: ${esc(c21.jobs_per_unit?.toFixed(1))} jobs per manufacturing unit; ${esc(pct(c21.women_owned, 0))} women-owned; ${esc(pct(c21.small_medium, 0))} small or medium.</p>`);
    }
    drawJ();
  }

  // --- informal manufacturing by state (ASUSE 2025) ------------------------------------------------------------------
  const IM = [
    { value: "im_gva_per_worker", label: "GVA / worker", fmt: money, nat: im.gva_per_worker },
    { value: "im_wage", label: "Wage", fmt: money, nat: im.wage },
    { value: "im_fixed_assets", label: "Assets / firm", fmt: money, nat: im.fixed_assets_per_est },
    { value: "im_loans", label: "Loans / firm", fmt: money, nat: im.loan_per_est },
    { value: "im_hired", label: "Hired", fmt: (v) => pct(v, 0), nat: im.hired_share },
    { value: "im_gva_growth", label: "Growth", fmt: (v) => `${v >= 0 ? "+" : "−"}${pct(Math.abs(v), 0)}`, nat: im.gva_trend?.["2021-22"] ? im.gva_trend["2025"] / im.gva_trend["2021-22"] - 1 : null },
  ];
  let imKey = "im_gva_per_worker";
  const trend = Object.entries(im.gva_trend || {}).map(([y, v]) => `${esc(y)} ${esc(money(v))}`).join(" → ");
  const sBody = section(el, { title: "Informal manufacturers by state", note: `Informal manufacturing establishments (ASUSE 2025, proprietary and partnership: nearly all micro enterprises). India's GVA per worker: ${trend}. Survey estimates.` });
  segmented(sBody, { label: "Measure", value: imKey, options: IM.map(({ value, label }) => ({ value, label })), onChange: (v) => { imKey = v; drawIm(); } });
  const sHost = document.createElement("div");
  sBody.appendChild(sHost);
  function drawIm() {
    sHost.innerHTML = "";
    const spec = IM.find((x) => x.value === imKey);
    const top = topBy(states.rows, (r) => r.v[imKey], { n: 14 });
    barList(sHost, {
      rows: top.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: Math.abs(x.v), text: spec.fmt(x.v), row: x.r })),
      ariaLabel: "States", onHover: (r) => link.hover(r ? rowsHighlight(states, [r.row]) : null), onClick: (r) => states.focus(r.row),
    });
    if (fin(spec.nat)) sHost.insertAdjacentHTML("beforeend", `<p class="adv-note">India: ${esc(spec.fmt(spec.nat))}.</p>`);
  }
  drawIm();

  // --- cluster facility centres -------------------------------------------------------------------------------------
  const cfcRows = metros.rows.filter((r) => (r.ref?.cfc_list || []).length);
  if (cfcRows.length) {
    const byFam = new Map();
    for (const r of cfcRows) {
      for (const c of r.ref.cfc_list) {
        const fid = Object.entries(famById).find(([, f]) => (f.divisions || []).includes(c.nic))?.[0] || "other";
        if (!byFam.has(fid)) byFam.set(fid, { n: 0, rows: new Set() });
        byFam.get(fid).n += 1;
        byFam.get(fid).rows.add(r);
      }
    }
    const cBody = section(el, { title: `Cluster facility centres (${int(cfcTotal)})`, note: "Common facility centres (shared machinery, testing, design, tool rooms) built or being built for clusters of small firms under the MSE Cluster Development Programme, by the industry their cluster name points to. Hover to see the cities." });
    barList(cBody, {
      rows: [...byFam.entries()].sort((a, b) => b[1].n - a[1].n).map(([fid, x]) => ({ key: fid, label: famById[fid]?.name || "Other / unclassified", value: x.n, text: `${x.n} centres`, color: famById[fid]?.color || "#8a8a8a", list: [...x.rows] })),
      ariaLabel: "Facility centres by family",
      onHover: (row) => link.hover(row ? rowsHighlight(metros, row.list, { dim: true }) : null),
      onClick: (row) => link.base(rowsHighlight(metros, row.list, { dim: true }), { frame: true }),
    });
  }

  // --- Census 2011 comparison -------------------------------------------------------------------------------------------
  const m = n.manufacturing || {};
  if (m.families?.length) {
    const kBody = section(el, { title: "Census 2011 comparison", note: "Manufacturing workers by family in the Census of India 2011 (table B-18): all manufacturing, MSMEs and large factories alike, where workers lived. The latest district count of manufacturing workers by industry." });
    barList(kBody, { rows: m.families.map(([id, w]) => ({ key: id, label: famById[id]?.name || id, value: w, text: `${count3(w)} · ${pct(w / m.workers, 0)}`, color: famById[id]?.color })), ariaLabel: "Census 2011 manufacturing workers by family" });
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["udyam_register", "udyam_units_2021", "udyam_live_districts", "asuse_states", "mse_cdp", "census2011_b18"], [
    "The Udyam register counts registered MSMEs (registration is voluntary and free); a unit's first listed NIC activity is taken as its main one.",
    "The May 2021 cohort is one month of registrations, the only Udyam list with each unit's employment.",
    "ASUSE covers informal (unincorporated) establishments only; its state and industry figures are survey estimates.",
    "Census 2011 counts every manufacturing worker, in MSMEs and large factories alike.",
  ]));
  return {};
}
