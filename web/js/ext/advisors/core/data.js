// The advisors' data model: three "levels" (states, cities, districts) of MSME rows with typed fields, plus the links
// between rows and the hex map (row → highlight, cell → row). Built once from app.data (counties.json optional).
//
//   level = {id, label, noun, rows: [row], fields: [field], field(key), value(row, key),
//            highlight(rows, opts) → app.state.highlight, rowAtCell(cell) → row | null, focus(row), byKey: Map}
//   row   = {key, name, sub, level, ref, v: {fieldKey: value}}
//   field = {key, label, format, unit, higher_is, source, description, lens?, group, derived?}
import { isMoneyUnit } from "../../../format.js";
import { fin } from "./util.js";
import { frameBox } from "./frame.js";

// India × MSME: district columns (pipeline/build/counties.py) → lenses.json ids.
const COUNTY_LENS = {
  msme_per_1000: "msme_density", new_per_1000: "new_msmes", momentum: "momentum", manufacturing_share: "manufacturing",
  trading_share: "trading", small_medium_share: "small_medium", informal_per_1000: "informal_density",
  gva_per_worker: "productivity", wage: "wage", hiring: "hiring", registered: "registered",
  women_workers: "women_workers", women_owned: "women_owned", artisan_share: "artisans",
  makers_per_1000: "makers_density",
};

/** The family most over-represented against India among those with ≥ 10% of the area's manufacturing workers
 * (pipeline/build/economy.py leading_family). */
export function leadingFamily(m, minCount = 500) {
  if (!m?.families?.length) return null;
  const fams = m.families.filter((f) => f[0] !== "other");
  const ok = fams.filter((f) => f[1] >= Math.max(minCount, 0.1 * m.workers) && f[2] != null);
  return ok.length ? ok.reduce((a, b) => (b[2] > a[2] ? b : a))[0] : fams[0]?.[0] ?? null;
}

export function buildData(app) {
  const { cities = [], states = [], nation = {}, counties, resources, sources = [] } = app.data;
  const w = app.w;
  const grid = w.grid;
  const owner = w.raw.owner;
  const countyOf = w.raw.county || [];
  const n = grid.size;

  // --- cell indexes ---------------------------------------------------------------------------------------------
  const stateCells = new Map();
  const countyCells = new Map();
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (!(o >= 0)) continue;
    if (!stateCells.has(o)) stateCells.set(o, []);
    stateCells.get(o).push(i);
    const c = countyOf[i];
    if (c >= 0) {
      if (!countyCells.has(c)) countyCells.set(c, []);
      countyCells.get(c).push(i);
    }
  }
  // cell → metro: footprints, smaller metros first so a bigger metro's majority wins; then every city's own cell.
  const cellMetro = new Map();
  for (let k = cities.length - 1; k >= 0; k--) for (const cell of cities[k].footprint || []) cellMetro.set(cell, cities[k]);
  for (const c of cities) if (c.cell != null) cellMetro.set(c.cell, c);

  const srcTitle = new Map(sources.map((s) => [s.id, s]));
  const nat = nation.nation || {};
  const vintage = nation.vintage || "Census 2011";
  const countyVintage = counties?.vintage || "Census 2011";

  // --- fields ---------------------------------------------------------------------------------------------------
  const F = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || "MSMEs", derived: !!o.derived });
  // India × MSME: the MSME profile of a city / state (pipeline/build/economy.py profile()). Population is kept on
  // each row (r.v.population) only as the per-1,000 denominator and the "cities of 10 lakh+" floor, not as a field.
  const C11 = "census2011", UD = "udyam_districts", AS = "asuse_districts", SF = "sfurti", GI = "gi_registry";
  const B18 = "census2011_b18", AST = "asuse_states", CDP = "mse_cdp", REG = "udyam_register", U21 = "udyam_units_2021";
  const FAMS = nation.mfg_families || [];
  const famName = Object.fromEntries(FAMS.map((f) => [f.id, f.name]));
  const MFGNOTE = "All manufacturing workers, MSMEs and large factories alike (Census 2011, table B-18).";
  const econFields = () => [
    F("msmes", "MSMEs", "int", { unit: "Udyam registrations", higher_is: "good", source: UD, group: "MSMEs", description: "MSMEs registered on Udyam, FY2021-22 to FY2025-26 (Ministry of MSME)." }),
    F("msme_per_1000", "MSMEs / 1,000", "float", { unit: "registrations per 1,000 people", higher_is: "good", source: UD, group: "MSMEs", description: "Udyam registrations FY2021-22 to FY2025-26 per 1,000 residents (Census 2011 population).", lens: "msme_density" }),
    F("new_msmes", "New MSMEs", "int", { unit: "registrations in FY2025-26", higher_is: "good", source: UD, group: "MSMEs", description: "MSMEs newly registered on Udyam in FY2025-26 (the Food yield)." }),
    F("new_per_1000", "New / 1,000", "float", { unit: "FY2025-26 registrations per 1,000 people", higher_is: "good", source: UD, group: "MSMEs", description: "New Udyam registrations in FY2025-26 per 1,000 residents.", lens: "new_msmes" }),
    F("momentum", "Momentum", "float", { unit: "FY2025-26 ÷ FY2022-23 registrations", higher_is: "good", source: UD, group: "MSMEs", description: "New Udyam registrations in FY2025-26 ÷ those in FY2022-23 (areas with at least 50 in FY2022-23).", lens: "momentum" }),
    F("manufacturing_share", "Makers", "pct", { unit: "of Udyam MSMEs", source: UD, group: "MSMEs", description: "Manufacturing share of Udyam registrations.", lens: "manufacturing" }),
    F("services_share", "Services", "pct", { unit: "of Udyam MSMEs", source: UD, group: "MSMEs", description: "Services share of Udyam registrations." }),
    F("trading_share", "Traders", "pct", { unit: "of Udyam MSMEs", source: UD, group: "MSMEs", description: "Trading share of Udyam registrations.", lens: "trading" }),
    F("small_medium_share", "Small & medium", "pct", { unit: "of Udyam MSMEs", higher_is: "good", source: UD, group: "MSMEs", description: "Small and medium enterprises' share of Udyam registrations (the rest are micro).", lens: "small_medium" }),
    F("informal_est", "Informal firms", "int", { unit: "establishments", higher_is: "good", source: AS, group: "Informal enterprises", description: "Informal non-farm establishments (ASUSE 2025)." }),
    F("informal_per_1000", "Informal / 1,000", "float", { unit: "establishments per 1,000 people", source: AS, group: "Informal enterprises", description: "Informal non-farm establishments per 1,000 residents (ASUSE 2025; Census 2011 population).", lens: "informal_density" }),
    F("informal_workers", "Informal workers", "int", { unit: "workers", higher_is: "good", source: AS, group: "Informal enterprises", description: "Workers in informal non-farm establishments (ASUSE 2025)." }),
    F("workers_per_firm", "Workers / firm", "float", { unit: "workers per establishment", source: AS, group: "Informal enterprises", description: "Informal workers ÷ informal establishments (ASUSE 2025)." }),
    F("informal_gva", "Informal GVA", "money", { unit: "₹ a year", higher_is: "good", source: AS, group: "Informal enterprises", description: "Gross value added by informal non-farm market establishments (NSO ASUSE 2025): the Gold yield." }),
    F("gva_per_worker", "GVA / worker", "inr", { unit: "₹ a year", higher_is: "good", source: AS, group: "Informal enterprises", description: "Informal GVA ÷ informal workers (ASUSE 2025).", lens: "productivity" }),
    F("gva_per_firm", "GVA / firm", "inr", { unit: "₹ a year", higher_is: "good", source: AS, group: "Informal enterprises", description: "Informal GVA ÷ market establishments (ASUSE 2025)." }),
    F("wage", "Wage / hired worker", "inr", { unit: "₹ a year", higher_is: "good", source: AS, group: "Informal enterprises", description: "Emoluments per hired worker in informal establishments (ASUSE 2025).", lens: "wage" }),
    F("hiring", "Hiring", "pct", { unit: "of informal firms", higher_is: "good", source: AS, group: "Informal enterprises", description: "Share of informal firms that hire workers (ASUSE 2025).", lens: "hiring" }),
    F("registered", "Registered", "pct", { unit: "of informal firms", higher_is: "good", source: AS, group: "Informal enterprises", description: "Share of informal firms registered under some act or authority (ASUSE 2025).", lens: "registered" }),
    F("women_workers", "Women at work", "pct", { unit: "of informal workers", higher_is: "good", source: AS, group: "Workforce", description: "Women's share of informal workers (ASUSE 2025).", lens: "women_workers" }),
    F("women_owned", "Women-owned", "pct", { unit: "of proprietary firms", higher_is: "good", source: AS, group: "Workforce", description: "Share of proprietary informal firms owned by a woman (ASUSE 2025).", lens: "women_owned" }),
    F("artisans", "Artisans", "int", { unit: "household-industry workers", source: C11, group: "Crafts", description: "Household-industry workers: artisans making goods at home with family labour (Census 2011)." }),
    F("artisan_share", "Artisan share", "pct", { unit: "of workers", source: C11, group: "Crafts", description: "Household-industry workers ÷ all workers (Census 2011).", lens: "artisans" }),
    F("artisan_women", "Women artisans", "pct", { unit: "of household-industry workers", source: C11, group: "Crafts", description: "Women's share of household-industry workers (Census 2011)." }),
    F("sfurti_clusters", "SFURTI clusters", "int", { unit: "clusters", higher_is: "good", source: SF, group: "Crafts", description: "Traditional-industry clusters approved under SFURTI (Ministry of MSME)." }),
    F("sfurti_artisans", "Cluster artisans", "int", { unit: "artisans", higher_is: "good", source: SF, group: "Crafts", description: "Artisans in the area's SFURTI clusters." }),
    F("sfurti_grant", "Cluster grants", "money", { unit: "₹ (central assistance)", source: SF, group: "Crafts", description: "Government of India assistance sanctioned to the area's SFURTI clusters." }),
    F("gi_products", "GI products", "int", { unit: "registered GIs", higher_is: "good", source: GI, group: "Crafts", description: "Handicraft, manufactured and foodstuff GIs placed in the area (states also count GIs named after the whole state)." }),
    F("makers", "Makers", "int", { unit: "manufacturing MSMEs on Udyam", higher_is: "good", source: REG, group: "Manufacturing", description: "MSMEs on the live Udyam register whose main (first listed) activity is manufacturing, NIC 10-33." }),
    F("makers_per_1000", "Makers / 1,000", "float", { unit: "per 1,000 people", higher_is: "good", source: REG, group: "Manufacturing", description: "Manufacturing MSMEs on the Udyam register per 1,000 residents (Census 2011 population).", lens: "makers_density" }),
    F("makers_share", "Makers' share", "pct", { unit: "of the area's MSMEs on Udyam", source: REG, group: "Manufacturing", description: "Manufacturing main activity as a share of the area's MSMEs on the Udyam register." }),
    F("makers_leading", "Leading industry", "text", { source: REG, group: "Manufacturing", description: "The manufacturing family most over-represented among the area's manufacturing MSMEs against India's, among families with at least 10% of them (Udyam register).", lens: "mfg_leading" }),
    ...FAMS.filter((f) => f.id !== "other").map((f) => F(`makers_lq_${f.id}`, `${f.name} ×IN`, "float", { unit: "× India's share", source: REG, group: "Manufacturing", description: `${f.name}: share of the area's manufacturing MSMEs on the Udyam register ÷ India's share (location quotient).` })),
    F("makers_now", "Makers on Udyam today", "int", { unit: "manufacturing MSMEs, all years", source: "udyam_live_districts", group: "Manufacturing", description: "Manufacturing MSMEs registered on Udyam to date (data.gov.in district table, updated daily)." }),
    F("mfg_workers", "Mfg workers (2011)", "int", { unit: "manufacturing workers", source: B18, group: "Census 2011 (all manufacturing)", description: MFGNOTE }),
    F("mfg_per_1000", "Mfg workers / 1,000 (2011)", "float", { unit: "per 1,000 people (2011)", source: B18, group: "Census 2011 (all manufacturing)", description: `Manufacturing workers per 1,000 residents. ${MFGNOTE}` }),
    F("mfg_women", "Women in manufacturing (2011)", "pct", { unit: "of manufacturing workers", higher_is: "good", source: B18, group: "Census 2011 (all manufacturing)", description: `Women's share of manufacturing workers. ${MFGNOTE}` }),
    F("mfg_leading", "Leading industry (2011)", "text", { source: B18, group: "Census 2011 (all manufacturing)", description: `The family most over-represented against India's mix, among families with at least 10% of the area's manufacturing workers. ${MFGNOTE}` }),
    F("cfc_count", "Facility centres", "int", { unit: "MSE-CDP CFCs", higher_is: "good", source: CDP, group: "Manufacturing", description: "Common facility centres built (or being built) for clusters of small firms under the MSE Cluster Development Programme." }),
    ...(nation.yields || []).map((y) => F(`y_${y.key}`, y.label, isMoneyUnit(y.unit) ? "money" : "int", { unit: y.unit, source: "", group: "Yields", description: y.description })),
  ];
  // State-only: informal manufacturing (ASUSE 2025 via the MoSPI API).
  const stateFields = () => [
    F("im_workers", "Informal mfg workers", "int", { unit: "workers (2025)", source: AST, group: "Informal manufacturing", description: "Workers in informal manufacturing establishments (ASUSE 2025)." }),
    F("im_gva_per_worker", "Informal mfg GVA / worker", "inr", { unit: "₹ a year", higher_is: "good", source: AST, group: "Informal manufacturing", description: "GVA per worker in informal manufacturing (ASUSE 2025)." }),
    F("im_gva_growth", "GVA / worker growth", "pct", { unit: "2021-22 → 2025", higher_is: "good", source: AST, group: "Informal manufacturing", description: "Change in informal manufacturing GVA per worker from ASUSE 2021-22 to ASUSE 2025 (current prices)." }),
    F("im_wage", "Informal mfg wage", "inr", { unit: "₹ per hired worker a year", higher_is: "good", source: AST, group: "Informal manufacturing", description: "Emoluments per hired worker in informal manufacturing (ASUSE 2025)." }),
    F("im_fixed_assets", "Fixed assets / firm", "inr", { unit: "₹ market value", source: AST, group: "Informal manufacturing", description: "Market value of fixed assets per informal manufacturing establishment (ASUSE 2025)." }),
    F("im_loans", "Loans / firm", "inr", { unit: "₹ outstanding", source: AST, group: "Informal manufacturing", description: "Outstanding loans per informal manufacturing establishment (ASUSE 2025)." }),
    F("im_hired", "Hired workers", "pct", { unit: "of informal mfg workers", source: AST, group: "Informal manufacturing", description: "Hired workers (formal and informal) as a share of informal manufacturing workers (ASUSE 2025)." }),
    F("im_women", "Women (informal mfg)", "pct", { unit: "of informal mfg workers", higher_is: "good", source: AST, group: "Informal manufacturing", description: "Women's share of informal manufacturing workers (ASUSE 2025)." }),
  ];

  const cRows = counties ? counties.rows.map((r, i) => ({ r, i })) : [];

  const mom = (y) => (y && y["2022-23"] >= 50 && fin(y["2025-26"]) ? y["2025-26"] / y["2022-23"] : null);
  const econValues = (o) => {
    const u = o.udyam || {}, a = o.asuse || {}, art = o.artisans || {}, cl = o.clusters || {}, tot = u.total;
    const mf = o.manufacturing, im = o.informal_mfg, mk = o.makers;
    const sh = (k) => (tot ? (u[k] ?? 0) / tot : null);
    return {
      population: o.population ?? null, // the denominator only (not a field)
      msmes: tot ?? null, msme_per_1000: u.per_1000 ?? null, new_msmes: u.new ?? null, new_per_1000: u.new_per_1000 ?? null,
      momentum: mom(o.udyam_years),
      manufacturing_share: sh("manufacturing"), services_share: sh("services"), trading_share: sh("trading"),
      small_medium_share: tot ? ((u.small ?? 0) + (u.medium ?? 0)) / tot : null,
      informal_est: a.establishments ?? null, informal_per_1000: a.per_1000 ?? null, informal_workers: a.workers ?? null,
      workers_per_firm: a.workers_per_firm ?? null, informal_gva: a.gva ?? null, gva_per_worker: a.gva_per_worker ?? null,
      gva_per_firm: a.gva_per_firm ?? null, wage: a.wage ?? null, hiring: a.hiring ?? null, registered: a.registered ?? null,
      women_workers: a.female_workers ?? null, women_owned: a.female_owned ?? null,
      artisans: art.workers ?? null, artisan_share: art.share ?? null, artisan_women: art.women_share ?? null,
      sfurti_clusters: cl.count ?? 0, sfurti_artisans: cl.artisans ?? 0, sfurti_grant: cl.grant_inr ?? 0, gi_products: o.gi?.count ?? 0,
      makers: mk?.units ?? null, makers_per_1000: mk?.per_1000 ?? null, makers_share: mk?.share ?? null,
      makers_leading: mk ? famName[leadingFamily({ workers: mk.units, families: mk.families }, 100)] ?? null : null,
      ...Object.fromEntries(FAMS.map((f) => [`makers_lq_${f.id}`, (mk?.families || []).find((x) => x[0] === f.id)?.[2] ?? null])),
      makers_now: o.udyam_now?.manufacturing?.total ?? null,
      mfg_workers: mf?.workers ?? null, mfg_per_1000: mf?.per_1000 ?? null, mfg_women: mf?.women_share ?? null,
      mfg_leading: famName[leadingFamily(mf)] ?? null,
      cfc_count: o.cfc?.count ?? 0,
      im_workers: im?.workers ?? null, im_gva_per_worker: im?.gva_per_worker ?? null,
      im_gva_growth: im?.gva_trend?.["2021-22"] && im?.gva_trend?.["2025"] ? im.gva_trend["2025"] / im.gva_trend["2021-22"] - 1 : null,
      im_wage: im?.wage ?? null, im_fixed_assets: im?.fixed_assets_per_est ?? null, im_loans: im?.loan_per_est ?? null,
      im_hired: im?.hired_share ?? null, im_women: im?.women_share ?? null,
      ...Object.fromEntries((nation.yields || []).map((y) => [`y_${y.key}`, o.yields?.[y.key] ?? null])),
    };
  };

  // --- resources (SFURTI clusters and GI products on the map) -----------------------------------------------------
  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((t) => [t.id, t]));

  // --- states ---------------------------------------------------------------------------------------------------
  const stateRows = (Array.isArray(states) ? states : []).map((s, idx) => ({
    key: s.abbr, name: s.name, sub: s.abbr, level: "states", ref: idx,
    v: { name: s.name, abbr: s.abbr, ...econValues(s) },
  }));
  const states_ = makeLevel({
    id: "states", label: "States", noun: "state",
    rows: stateRows,
    fields: [F("name", "State", "text", { group: "Name" }), ...econFields(), ...stateFields()],
    highlight: (rows) => ({ states: new Set(rows.map((r) => r.ref)) }),
    rowAtCell: (cell) => (owner[cell] >= 0 ? stateRows[owner[cell]] || null : null),
    focus: (row) => app.selectState(row.ref, { fly: true }),
    cellsOf: (row) => stateCells.get(row.ref) || [],
  });

  // --- metros ---------------------------------------------------------------------------------------------------
  const metroRows = cities.map((c) => ({
    key: c.id, name: c.name, sub: (c.states || []).join("–"), level: "metros", ref: c,
    v: {
      name: c.name, states: (c.states || []).join("–"), kind: (c.districts || []).length > 1 ? "Merged metro" : c.metro ? "Million-plus town" : "District",
      ...econValues(c),
    },
  }));
  const metroByCity = new Map(metroRows.map((r) => [r.ref, r]));
  const metros = makeLevel({
    id: "metros", label: "Cities", noun: "city",
    rows: metroRows,
    fields: [F("name", "City", "text", { group: "Name" }), F("states", "State", "text", { group: "Name" }), F("kind", "Type", "text", { group: "Name", description: "A district city; a million-plus town (GeoNames); or a metro merged from several districts (Delhi, Mumbai, Hyderabad)." }), ...econFields()],
    highlight: (rows, o = {}) => {
      const cells = new Set();
      for (const r of rows) for (const c of r.ref.footprint || [r.ref.cell]) cells.add(c);
      return { cells, cities: rows.length <= (o.ringMax ?? 30) ? new Set(rows.map((r) => r.key)) : undefined };
    },
    rowAtCell: (cell) => { const c = cellMetro.get(cell); return c ? metroByCity.get(c) : null; },
    focus: (row) => app.selectCity(row.ref, { fly: true }),
    cellsOf: (row) => row.ref.footprint || [row.ref.cell],
  });

  // --- counties ---------------------------------------------------------------------------------------------------
  let counties_ = null;
  if (counties) {
    const cols = counties.columns;
    const cityName = new Map(cities.map((c) => [c.id, c.name]));
    const countyRows = cRows.map(({ r, i }) => {
      const v = {};
      cols.forEach((k, j) => (v[k] = r[j]));
      v.metro = v.cbsa ? cityName.get(v.cbsa) || null : null;
      return { key: v.geoid, name: shortCounty(v.name), full: v.name, sub: v.state, level: "counties", ref: i, v };
    });
    // counties.json rows follow world.json counties; map by geoid anyway in case they ever diverge.
    const worldIdx = new Map((w.raw.counties || []).map((c, k) => [c.geoid, k]));
    for (const row of countyRows) row.ref = worldIdx.get(row.key) ?? row.ref;
    const rowByWorld = new Map(countyRows.map((r) => [r.ref, r]));
    // Counties smaller than a hex own no cell: counties.json `cell` (the hex nearest the county's centre) stands in.
    const cellsOfRow = (r) => countyCells.get(r.ref) || (Number.isInteger(r.v.cell) ? [r.v.cell] : []);
    const fields = counties.fields.filter((f) => f.key !== "cbsa" && f.key !== "geoid" && f.key !== "cell").map((f) => ({
      ...F(f.key, f.key === "name" ? "District" : f.label, f.format, { unit: f.unit, higher_is: f.higher_is, source: f.source, description: f.description, lens: COUNTY_LENS[f.key], group: groupOf(f.key) }),
    }));
    fields.splice(2, 0, F("metro", "City", "text", { group: "Name", description: "The map city the district belongs to." }));
    counties_ = makeLevel({
      id: "counties", label: "Districts", noun: "district",
      rows: countyRows, fields,
      highlight: (rows) => {
        const cells = new Set();
        for (const r of rows) for (const c of cellsOfRow(r)) cells.add(c);
        return { cells };
      },
      rowAtCell: (cell) => (countyOf[cell] >= 0 ? rowByWorld.get(countyOf[cell]) || null : null),
      focus: (row) => {
        let cells = cellsOfRow(row);
        // A county smaller than a hex owns no cell: frame its metro instead, or open its state.
        if (!cells.length && row.v.cbsa) cells = cities.find((c) => c.id === row.v.cbsa)?.footprint || [];
        if (!cells.length) return app.selectState(row.v.state, { fly: true });
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const c of cells) {
          const x = grid.cx(c), y = grid.cy(c);
          x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        }
        const R = grid.R * 6;
        frameBox(app, { x0: x0 - R, y0: y0 - R, x1: x1 + R, y1: y1 + R }, { pad: 24, maxScale: 2.4 });
      },
      cellsOf: (row) => cellsOfRow(row),
    });
  }

  const countiesOffMap = counties_ ? counties_.rows.filter((r) => !counties_.cellsOf(r).length).length : 0; // no hex, not even a stand-in
  return {
    app, nation, nat, vintage, countyVintage, countiesOffMap,
    levels: { states: states_, metros, counties: counties_ },
    stateCells, countyCells, cellMetro, metroByCity,
    items, typeById,
    source: (id) => srcTitle.get(id) || null,
  };
}

/** Short district labels for tables and charts (upstream shortened US "County" / "Parish"). */
export function shortCounty(name) {
  return String(name || "").replace(/ County$/, " Co.").replace(/ Parish$/, " Par.");
}

function groupOf(k) {
  if (["msmes", "msme_per_1000", "new_msmes", "new_per_1000", "manufacturing_share", "services_share", "trading_share", "small_medium_share", "momentum", "odop", "odop_sector"].includes(k)) return "MSMEs";
  if (["informal_est", "informal_per_1000", "informal_workers", "workers_per_firm", "informal_gva", "gva_per_worker", "gva_per_firm", "wage", "hiring", "registered"].includes(k)) return "Informal enterprises";
  if (["women_workers", "women_owned"].includes(k)) return "Workforce";
  if (["artisans", "artisan_share", "sfurti_clusters", "sfurti_artisans", "gi_products"].includes(k)) return "Crafts";
  if (k.startsWith("makers") || k === "cfc_count") return "Manufacturing";
  if (k.startsWith("mfg_")) return "Census 2011 (all manufacturing)";
  if (["name", "state", "metro"].includes(k)) return "Name";
  return "Other";
}

function makeLevel(def) {
  const fieldByKey = new Map(def.fields.map((f) => [f.key, f]));
  const byKey = new Map(def.rows.map((r) => [r.key, r]));
  return {
    ...def,
    byKey,
    field: (k) => fieldByKey.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    numericFields: () => def.fields.filter((f) => f.format !== "text"),
    /** Add fields after the fact (optional files that load on demand); a key already present is skipped. */
    addFields(list) {
      for (const f of list) {
        if (fieldByKey.has(f.key)) continue;
        def.fields.push(f);
        fieldByKey.set(f.key, f);
      }
    },
  };
}

// --- fields from files that load on demand ------------------------------------------------------------------------
// extendData(data, names) loads the named files (districts, citizens) through app.loadData and adds their
// columns to the levels once per data model. Missing files (null) add nothing. Returns the loaded files by name.
const F4 = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || "Other", derived: !!o.derived });

export async function extendData(data, names) {
  const app = data.app;
  const files = Object.fromEntries(await Promise.all(names.map(async (n) => [n, await app.loadData(n).catch(() => null)])));
  data.extended ??= new Set();
  for (const n of names) {
    if (data.extended.has(n) || !files[n]) continue;
    data.extended.add(n);
    try {
      if (n === "districts") extendDistricts(data, files[n]);
      if (n === "citizens") extendCitizens(data, files[n]);
    } catch (err) {
      console.error(`advisors: could not add the ${n} columns`, err);
    }
  }
  return files;
}

// India fork: districts.json = ODOP specialisations and badges (pipeline/build/specialisations.py).
function extendDistricts(data, d) {
  const { metros } = data.levels;
  const cat = new Map((d.catalog || []).map((c) => [c.id, c]));
  const vint = d.vintage || "ODOP";
  metros.addFields([
    F4("city_type", "City type", "text", { source: "odop", group: "Specialisations", description: `The city's badge: its flagship ODOP product's nickname, or its strongest Udyam speciality (${vint}).` }),
    F4("flagship", "ODOP flagship", "text", { source: "odop", group: "Specialisations", description: "The city's flagship (Primary) ODOP product." }),
    F4("specialisations", "Specialisations", "text", { source: "odop", group: "Specialisations", description: `The city's districts, strongest first. ${d.rule?.text || ""}` }),
    F4("n_specialisations", "Number of specialisations", "int", { source: "odop", group: "Specialisations", description: "How many districts the city has (up to 5)." }),
    F4("odop_products", "ODOP products", "int", { source: "odop", group: "Specialisations", description: "How many ODOP products the city's districts list." }),
  ]);
  for (const r of metros.rows) {
    const c = d.cities?.[r.key];
    const flag = (c?.products || []).find((p) => p.category === "Primary");
    Object.assign(r.v, {
      city_type: c?.badge?.label ?? null,
      flagship: flag ? flag.product : null,
      specialisations: c ? (c.districts || []).map((x) => cat.get(x.id)?.name || x.id).join(", ") || null : null,
      n_specialisations: c ? (c.districts || []).length : null,
      odop_products: c ? (c.products || []).length : null,
    });
  }
}

// India × MSME: citizens.json (pipeline/build/citizens.py): the most over-represented enterprise category.
function extendCitizens(data, cz) {
  const { metros } = data.levels;
  const label = new Map(Object.entries(cz.groups || {}).flatMap(([row, list]) => list.map((g) => [`${row}.${g.key}`, g.label])));
  metros.addFields([
    F4("cz_specialist", "Most over-represented", "text", { source: "asuse_districts", group: "Citizens", description: `The enterprise category most over-represented against India's share (at least 1.5×). ${cz.rule?.text || ""}` }),
  ]);
  for (const r of metros.rows) {
    const c = cz.cities?.[r.key];
    const sp = (c?.specialists || []).find((x) => x.ratio >= 1);
    r.v.cz_specialist = sp ? `${label.get(`${sp.row}.${sp.key}`) || sp.key} ×${sp.ratio.toFixed(1)}` : null;
  }
}

export function rowsHighlight(level, rows, opts = {}) {
  if (!level || !rows || !rows.length) return null;
  const one = rows.length === 1 ? rows[0] : null;
  const label = opts.label ?? (one ? (one.level === "states" ? one.name : `${one.full || one.name}${one.sub ? `, ${one.sub}` : ""}`) : "");
  return { ...level.highlight(rows, opts), dimOthers: !!opts.dim, color: opts.color, label };
}
