// Top-bar reports: click a national stat (MSMEs, a yield, the women-owned share) for a Civ-style dropdown with its
// definition, what makes it up, and state / city leaderboards.
//
// The first half is pure data (statDefs, buildReport): plain objects from nation.json, states.json, cities.json and
// lenses.json, no DOM, so it is easy to check from the console (`window.__app.reports`). The second half renders.
import { compact, dollars, esc, int, money, pct } from "../format.js";
import { icon, glyph } from "./icon.js";
import { grow, countUp } from "./motion.js";

// India fork: a "metro" here is a district city (see cities.json); districts average ~1.7 million people (2011).
export const METRO_MIN = 1000000; // cities in growth / specialisation / per-person rankings
export const BIG_METRO_MIN = 1000000; // cities in the rate rankings
const TOP = 8;
// A related map lens for some reports (shown only when lenses.json has it). These are related measures, not the
// report's own total, and the button says so.
const LENS_FOR = { msmes: "msme_density", gold: "productivity", food: "new_msmes", women_owned: "women_owned",
  production: "manufacturing", science: "msme_density", culture: "artisans" };
// The advisor dashboard (ext/advisors) that explores each report further. Buttons show only when the advisors
// extension is installed.
const ADVISOR_FOR = {
  msmes: [{ id: "msme", label: "Master of Guilds (MSMEs)" }],
  food: [{ id: "msme", label: "Master of Guilds (momentum)" }],
  production: [{ id: "manufacturing", label: "Master of Works (manufacturing)" }, { id: "msme", label: "Master of Guilds" }],
  science: [{ id: "msme", label: "Master of Guilds" }],
  gold: [{ id: "economy", label: "Treasurer (informal economy)" }],
  culture: [{ id: "crafts", label: "Clusters & crafts" }],
  women_owned: [{ id: "workforce", label: "Workforce" }],
};
const advisorApp = () => (typeof window !== "undefined" && window.__app?.hasMode?.("advisor") ? window.__app : null);

const fin = Number.isFinite;
const ratio = (a, b) => (fin(a) && fin(b) && b > 0 ? a / b : null);
export const signedPct = (g, d = 1) => (fin(g) ? `${g >= 0 ? "+" : "−"}${Math.abs(g * 100).toFixed(d)}%` : "–");

// Counts to three significant figures (leaderboards: 1.12 L vs 1.11 L rather than 1.1 L twice), Indian units.
export function count3(n) {
  if (!fin(n)) return "–";
  const a = Math.abs(n);
  const sig = (d, unit) => (n / d).toFixed(a / d >= 100 ? 0 : a / d >= 10 ? 1 : 2) + unit;
  if (a >= 1e12) return sig(1e12, " L Cr");
  if (a >= 1e7) return sig(1e7, " Cr");
  if (a >= 1e5) return sig(1e5, " L");
  if (a >= 1e4) return sig(1e3, "K");
  return int(n);
}

// Formats a value of a stat ("inr" → ₹, "rate" → %, anything else → compact count).
export function fmtStat(def, v) {
  if (!fin(v)) return "–";
  if (def.unit === "usd" || def.unit === "inr") return money(v);
  if (def.unit === "rate") return pct(v);
  return compact(v);
}

// Every top-bar stat in display order: MSMEs registered, the five yields, the women-owned share.
export function statDefs(nation) {
  const n = nation?.nation || {};
  const yrs = nation?.udyam_years || [];
  const yields = (nation?.yields || []).map((y) => ({
    key: y.key,
    label: y.label,
    name: y.key === "gold" ? `${y.label} (informal GVA)` : y.key === "food" ? `${y.label} (new MSMEs)` : y.label,
    color: y.color,
    yield: y,
    unit: y.unit,
    description: y.description || "",
    source: y.key === "gold" ? nation.gdp_vintage || nation.vintage || "" : nation.vintage || "",
    value: n.yields?.[y.key] ?? null,
  }));
  return [
    {
      key: "msmes", label: "MSMEs", name: "MSMEs registered", color: "#e8dcc0", iconId: "l-msme", emoji: "🏭", unit: "enterprises",
      description: `Micro, small and medium enterprises registered on Udyam, FY${yrs[0] || ""} to FY${yrs.at(-1) || ""} (Ministry of MSME). Registration is voluntary and free; informal micro enterprises on the Udyam Assist Platform are counted separately.`,
      source: nation?.vintage || "", value: n.udyam?.total ?? null,
    },
    ...yields,
    {
      key: "women_owned", label: "Women-owned", name: "Women-owned enterprises", color: "#e8dcc0", iconId: "l-women-owned", emoji: "👩‍💼",
      unit: "rate", description: "Share of proprietary informal non-farm enterprises owned by a woman (NSO ASUSE 2025).",
      source: "ASUSE 2025 (NSO)", value: n.asuse?.female_owned ?? null,
    },
  ];
}

// Areas the leaderboards rank: states (index into states.json = world.json states) and district cities.
function areas(states, cities) {
  const st = (Array.isArray(states) ? states : [])
    .map((o, i) => (o ? { kind: "state", ref: i, name: o.name || o.abbr || "?", sub: o.abbr || "", o } : null))
    .filter(Boolean);
  const metros = (Array.isArray(cities) ? cities : [])
    .filter((c) => c && c.metro !== false)
    .map((c) => ({ kind: "city", ref: c.id, name: c.name, sub: (c.states || []).join("–"), o: c }));
  return { st, metros };
}

// Top TOP rows by valueOf(o); null values are skipped. opts: {asc, min (population, for per-person rates), fmt,
// exact (full-precision text for the row's tooltip), subOf}
function rank(list, valueOf, { asc = false, min = 0, fmt = count3, exact = int, subOf = null } = {}) {
  return list
    .filter((r) => !min || (r.o.population ?? 0) >= min)
    .map((r) => ({ r, v: valueOf(r.o) }))
    .filter((x) => fin(x.v))
    .sort((a, b) => (asc ? a.v - b.v : b.v - a.v))
    .slice(0, TOP)
    .map(({ r, v }, i) => ({ rank: i + 1, kind: r.kind, ref: r.ref, name: r.name, sub: subOf ? subOf(r.o) : r.sub, value: v, text: fmt(v), exact: exact ? exact(v) : "" }));
}

// India has no states off the map: every state and UT is ranked.
function stateScope() {
  return { label: "States & UTs", note: "" };
}

// Sorted [{r, v}] of every area with a value (for extremes and medians).
function sorted(list, valueOf, min = 0) {
  return list
    .filter((r) => !min || (r.o.population ?? 0) >= min)
    .map((r) => ({ r, v: valueOf(r.o) }))
    .filter((x) => fin(x.v))
    .sort((a, b) => b.v - a.v);
}

/**
 * The report for one stat, as plain data:
 * {key, def, total, totalText, context: [str], definition, source,
 *  breakdown: {title, note, groups: [{title, rows: [{label, full, iconId, emoji, value, text, sub, tone, strong}]}],
 *              collapseAfter} | null,
 *  boards: {note, modes: [{id, label, hint, states: [row], metros: [row]}]},   row: {rank, kind, ref, name, sub, value, text}
 *  lens: {id, name} | null}
 */
export function buildReport(key, { nation, states, cities, lenses, lensVintage } = {}) {
  const def = statDefs(nation).find((d) => d.key === key);
  if (!def) return null;
  const n = nation.nation || {};
  const { st, metros } = areas(states, cities);
  const scope = stateScope();
  const fmt = (v) => fmtStat(def, v);
  const rep = {
    key, def, total: def.value, totalText: fmt(def.value), context: [], definition: def.description, source: def.source,
    breakdown: null, boards: { note: "", statesNote: scope.note, modes: [] }, lens: null, scope,
  };
  const lensId = LENS_FOR[key];
  const lens = lensId && Array.isArray(lenses) ? lenses.find((l) => l.id === lensId) : null;
  if (lens) rep.lens = { id: lens.id, name: lens.name || lens.id, unit: lens.unit || "", vintage: "" };

  if (key === "msmes") reportMsmes(rep, nation, n, st, metros, states);
  else if (key === "women_owned") reportRate(rep, n, st, metros, (o) => o.asuse?.female_owned, true, nation.country || "India");
  else if (key === "gold") reportGold(rep, n, st, metros);
  else if (key === "culture") reportArtisans(rep, n, st, metros);
  else reportEnterprises(rep, def, nation, n, st, metros);
  return rep;
}

const fmt1 = (v) => v.toFixed(1);
const per1k = (v, o) => (fin(v) && o.population ? (v / o.population) * 1000 : null);

function reportMsmes(rep, nation, n, st, metros, states) {
  const u = n.udyam || {};
  const yrs = nation.udyam_years || [];
  if (fin(u.per_1000)) rep.context.push(`${u.per_1000.toFixed(1)} per 1,000 residents`);
  if (fin(u.new)) rep.context.push(`${compact(u.new)} newly registered in FY${yrs.at(-1) || ""}`);
  const live = (Array.isArray(states) ? states : []).reduce((a, s) => ({
    udyam: a.udyam + (s?.udyam_live?.udyam || 0), ime: a.ime + (s?.udyam_live?.ime || 0) }), { udyam: 0, ime: 0 });
  if (live.udyam) rep.context.push(`${compact(live.udyam)} on Udyam today, plus ${compact(live.ime)} informal micro enterprises on the Udyam Assist Platform (MSME Dashboard)`);
  const groups = [];
  const part = (title, keys, labels, icons) => {
    const rows = keys.filter((k) => fin(u[k])).map((k, i) => ({ label: labels[i], emoji: icons[i], value: u[k], text: compact(u[k]), sub: pct(u[k] / u.total, u[k] / u.total < 0.01 ? 1 : 0) }));
    if (rows.length) groups.push({ title, rows });
  };
  part("By activity", ["manufacturing", "services", "trading"], ["Manufacturing", "Services", "Trading"], ["⚙️", "🔬", "🏪"]);
  part("By size", ["micro", "small", "medium"], ["Micro", "Small", "Medium"], ["🛖", "🏭", "🏗️"]);
  const years = Object.entries(n.udyam_years || {}).map(([y, v]) => ({ label: `FY${y}`, value: v, text: compact(v) }));
  if (years.length) groups.push({ title: "New registrations by year", rows: years });
  if (groups.length) rep.breakdown = { title: "What the MSMEs are", groups };
  const tot = (o) => o.udyam?.total;
  rep.boards.modes = [
    { id: "abs", label: "Most MSMEs", states: rank(st, tot), metros: rank(metros, tot) },
    {
      id: "rel", label: "Per 1,000 people", hint: `Registrations per 1,000 residents (Census 2011); cities of ${compact(METRO_MIN)}+ people.`,
      states: rank(st, (o) => o.udyam?.per_1000, { fmt: fmt1, exact: (v) => v.toFixed(2) }),
      metros: rank(metros, (o) => o.udyam?.per_1000, { fmt: fmt1, exact: (v) => v.toFixed(2), min: METRO_MIN }),
    },
  ];
}

// Upstream's unemployment report, generalised to any rate (`higherGood` sets the colours).
function reportRate(rep, n, st, metros, u, higherGood, country) {
  const nv = u(n);
  if (fin(nv)) rep.context.push(`${pct(nv)} across ${country}`);
  const ss = sorted(st, u);
  if (ss.length >= 2) rep.context.push(`${rep.scope.label} range from ${pct(ss.at(-1).v)} to ${pct(ss[0].v)}`);

  const tone = (v) => (!fin(nv) || Math.abs(v / nv - 1) < 0.03 ? null : (v > nv) === higherGood ? "good" : "bad");
  const row = (label, x) => ({ label: `${label}: ${x.r.name}`, sub: x.r.kind === "city" ? x.r.sub : "", value: x.v, text: pct(x.v), tone: tone(x.v) });
  const spread = (list) => (list.length >= 3 ? [row("Highest", list[0]), row("Median", list[Math.floor(list.length / 2)]), row("Lowest", list.at(-1))] : []);
  const groups = [];
  if (fin(nv)) groups.push({ rows: [{ label: country, value: nv, text: pct(nv), strong: true }] });
  const sRows = spread(ss), mRows = spread(sorted(metros, u, BIG_METRO_MIN));
  if (sRows.length) groups.push({ title: rep.scope.label, rows: sRows });
  if (mRows.length) groups.push({ title: `Cities of ${compact(BIG_METRO_MIN)}+ people`, rows: mRows });
  if (groups.length) rep.breakdown = { title: "Spread", note: rep.scope.note, groups };

  const hint = `Cities (districts) of ${compact(BIG_METRO_MIN)}+ people. Survey estimates (ASUSE 2025).`;
  const o = { fmt: pct, exact: (v) => pct(v, 2) };
  rep.boards.modes = [
    { id: "abs", label: "Highest", hint, states: rank(st, u, o), metros: rank(metros, u, { ...o, min: BIG_METRO_MIN }) },
    { id: "rel", label: "Lowest", hint, states: rank(st, u, { ...o, asc: true }), metros: rank(metros, u, { ...o, asc: true, min: BIG_METRO_MIN }) },
  ];
}

// Gold: the informal enterprises' GVA (ASUSE 2025), ranked by total and by GVA per worker (productivity).
function reportGold(rep, n, st, metros) {
  const a = n.asuse || {};
  if (fin(a.gva_per_worker)) rep.context.push(`${money(a.gva_per_worker)} a year per worker`);
  if (fin(a.gva_per_firm)) rep.context.push(`${money(a.gva_per_firm)} a year per market establishment`);
  if (fin(a.wage)) rep.context.push(`hired workers earn ${money(a.wage)} a year`);
  const rows = [
    ["Establishments", a.establishments, "🛖"], ["Workers", a.workers, "👷"],
  ].filter(([, v]) => fin(v)).map(([label, v, emoji]) => ({ label, emoji, value: v, text: compact(v) }));
  if (rows.length) rep.breakdown = { title: "Who adds it", note: "Informal non-farm establishments (proprietary and partnership), ASUSE 2025.", groups: [{ rows }] };
  const gva = (o) => o.yields?.gold ?? null;
  const pw = (o) => o.asuse?.gva_per_worker ?? null;
  rep.boards.modes = [
    { id: "abs", label: "Largest GVA", states: rank(st, gva, { fmt: money, exact: dollars }), metros: rank(metros, gva, { fmt: money, exact: dollars }) },
    {
      id: "rel", label: "Per worker", hint: "GVA per worker in informal enterprises (productivity); survey estimates.",
      states: rank(st, pw, { fmt: money, exact: dollars }), metros: rank(metros, pw, { fmt: money, exact: dollars }),
    },
  ];
}

// Culture: household-industry artisans (Census 2011), by count and as a share of all workers.
function reportArtisans(rep, n, st, metros) {
  const art = n.artisans || {};
  if (fin(art.share)) rep.context.push(`${pct(art.share, 1)} of all workers`);
  if (fin(art.women_share)) rep.context.push(`${pct(art.women_share)} of them women`);
  const cl = n.clusters, gi = n.gi;
  if (cl) rep.context.push(`${int(cl.count)} SFURTI clusters with ${compact(cl.artisans)} artisans`);
  if (gi) rep.context.push(`${int(gi.count)} GI-tagged craft and food products`);
  const y = (o) => o.yields?.culture;
  const sh = (o) => o.artisans?.share;
  rep.boards.modes = [
    { id: "abs", label: "Most artisans", states: rank(st, y), metros: rank(metros, y) },
    {
      id: "rel", label: "Share of workers", hint: "Household-industry workers ÷ all workers (Census 2011).",
      states: rank(st, sh, { fmt: (v) => pct(v, 1), exact: (v) => pct(v, 2) }), metros: rank(metros, sh, { fmt: (v) => pct(v, 1), exact: (v) => pct(v, 2) }),
    },
  ];
}

// Food, Production, Science count MSMEs (enterprises): rank by count and per 1,000 residents.
function reportEnterprises(rep, def, nation, n, st, metros) {
  const key = def.key;
  const y = (o) => o.yields?.[key];
  if (fin(rep.total) && n.population) rep.context.push(`${(rep.total / n.population * 1000).toFixed(key === "food" ? 2 : 1)} per 1,000 residents`);
  const u = n.udyam;
  const yrs = nation.udyam_years || [];
  if (u && fin(u.total)) rep.context.push(`${pct(rep.total / u.total)} of all ${compact(u.total)} Udyam registrations since FY${yrs[0] || ""}`);
  const rows = [];
  if (key === "food") {
    for (const [fy, v] of Object.entries(n.udyam_years || {})) rows.push({ label: `FY${fy}`, value: v, text: compact(v), strong: fy === yrs.at(-1) });
  }
  if (rows.length) rep.breakdown = { title: "New registrations by year", groups: [{ rows }] };
  const mk = n.makers;
  if (key === "production" && mk?.families?.length) {
    const fam = Object.fromEntries((nation.mfg_families || []).map((f) => [f.id, f.name]));
    rep.breakdown = {
      title: "What the makers make (Udyam register)",
      note: "Manufacturing MSMEs on the live Udyam register by industry family (main activity). The Production yield itself counts manufacturing registrations of FY2021-22 to FY2025-26.",
      groups: [{ rows: mk.families.map(([id, v]) => ({ label: fam[id] || id, value: v, text: compact(v), sub: pct(v / mk.units, 0) })) }],
    };
  }
  rep.boards.modes = [
    { id: "abs", label: "Most enterprises", states: rank(st, y), metros: rank(metros, y) },
    {
      id: "rel", label: "Per 1,000 people", hint: `Registrations per 1,000 residents (Census 2011); cities of ${compact(METRO_MIN)}+ people.`,
      states: rank(st, (o) => per1k(y(o), o), { fmt: fmt1, exact: (v) => v.toFixed(2) }),
      metros: rank(metros, (o) => per1k(y(o), o), { fmt: fmt1, exact: (v) => v.toFixed(2), min: METRO_MIN }),
    },
  ];
}

// ---------------------------------------------------------------------------------------------------------------
// DOM

const defIcon = (def, size) => (def.yield ? glyph(def.yield, size) : icon(def.iconId, def.emoji, { size }));

function barsHtml(bd, expanded) {
  const all = bd.groups.flatMap((g) => g.rows);
  const max = Math.max(0, ...all.map((r) => Math.abs(r.value)));
  let shown = 0;
  const limit = bd.collapseAfter && !expanded ? bd.collapseAfter : Infinity;
  const groups = bd.groups
    .map((g) => {
      const rows = g.rows
        .filter(() => shown++ < limit)
        .map((r) => {
          const w = max > 0 ? (Math.abs(r.value) / max) * 100 : 0;
          const ic = r.iconId || r.emoji ? `<span class="yr-bic" aria-hidden="true">${icon(r.iconId, r.emoji, { size: 15 })}</span>` : "";
          const tip = [r.full || r.label, r.sub, r.text].filter(Boolean).join(" · ");
          return `<div class="yr-bar${r.strong ? " strong" : ""}${ic ? "" : " noic"}" title="${esc(tip)}">
            ${ic}<span class="yr-bl">${esc(r.label)}${r.sub ? ` <span class="muted">${esc(r.sub)}</span>` : ""}</span>
            <span class="yr-bv${r.tone ? " " + r.tone : ""}">${esc(r.text)}</span>
            <span class="yr-track"><i class="${r.tone || ""}" style="width:${w.toFixed(1)}%"></i></span></div>`;
        })
        .join("");
      if (!rows) return "";
      return `${g.title ? `<h4>${esc(g.title)}</h4>` : ""}${rows}`;
    })
    .join("");
  const more = bd.collapseAfter && all.length > bd.collapseAfter
    ? `<button class="yr-more" data-more aria-expanded="${expanded}">${expanded ? "Show fewer" : `Show all ${all.length}`}</button>` : "";
  return groups + more;
}

function boardHtml(rows) {
  if (!rows?.length) return `<p class="muted yr-empty">No data.</p>`;
  const max = Math.max(0, ...rows.map((r) => Math.abs(r.value)));
  return `<ol class="yr-list">${rows
    .map((r) => {
      const w = max > 0 ? (Math.abs(r.value) / max) * 100 : 0;
      const tip = `Open ${r.name}${r.exact && r.exact !== r.text ? ` (${r.exact})` : ""}`;
      return `<li><button class="yr-row" data-kind="${r.kind}" data-ref="${esc(r.ref)}" title="${esc(tip)}">
        <span class="yr-rk">${r.rank}</span>
        <span class="yr-nm">${esc(r.name)}${r.sub ? ` <span class="muted">${esc(r.sub)}</span>` : ""}</span>
        <span class="yr-v">${esc(r.text)}</span>
        <span class="yr-track"><i style="width:${w.toFixed(1)}%"></i></span></button></li>`;
    })
    .join("")}</ol>`;
}

/**
 * Wire the top-bar buttons (rendered by topbar.js with data-report="<key>") to the dropdown #yield-report.
 * opts: {nation, states, cities, lenses (array), lensVintage, onState(index), onCity(city), onLens(lensId)}
 */
export function initYieldReports(opts) {
  const bar = document.getElementById("yields");
  const pop = document.getElementById("yield-report");
  const none = { open() {}, close() {}, toggle() {}, get isOpen() { return false; }, build: () => null };
  if (!bar || !pop) return none;
  const data = { nation: opts.nation, states: opts.states, cities: opts.cities, lenses: opts.lenses, lensVintage: opts.lensVintage };
  const cityById = new Map((opts.cities || []).map((c) => [String(c.id), c]));
  const cache = new Map();
  const build = (key) => {
    if (!cache.has(key)) cache.set(key, buildReport(key, data));
    return cache.get(key);
  };
  let current = null; // {key, btn, rep}
  let tab = opts.states?.length ? "states" : "metros"; // remembered across reports
  let mode = "abs";
  let expanded = false;

  const buttons = () => [...bar.querySelectorAll("[data-report]")];
  const isMobile = () => matchMedia("(max-width: 700px)").matches;

  function position() {
    if (!current) return;
    const top = document.getElementById("topbar")?.getBoundingClientRect().bottom ?? 40;
    pop.style.top = Math.round(top) + (isMobile() ? 0 : 6) + "px";
    if (isMobile()) {
      pop.style.left = "";
      return;
    }
    const r = current.btn.getBoundingClientRect();
    const w = pop.offsetWidth || 440;
    const left = Math.max(8, Math.min(innerWidth - w - 8, r.left - 14));
    pop.style.left = Math.round(left) + "px";
  }

  function render() {
    const { rep } = current;
    const def = rep.def;
    const modes = rep.boards.modes;
    if (!modes.some((m) => m.id === mode)) mode = modes[0]?.id || "abs";
    const m = modes.find((x) => x.id === mode);
    const hasStates = modes.some((x) => x.states.length), hasMetros = modes.some((x) => x.metros.length);
    if (tab === "states" && !hasStates && hasMetros) tab = "metros";
    pop.style.setProperty("--yc", def.color || "var(--gold-bright)");
    pop.innerHTML = `
      <div class="yr-head">
        <span class="yr-ic" style="color:${esc(def.color)}">${defIcon(def, 26)}</span>
        <div class="yr-titles"><div class="yr-kind">National report</div><h2 id="yr-title">${esc(def.name)}</h2></div>
        <button class="icon-btn yr-close" aria-label="Close report (Esc)" title="Close (Esc)">${icon("close", "✕", { size: 12 })}</button>
      </div>
      <div class="yr-total"><b style="color:${esc(def.color)}">${esc(rep.totalText)}</b>
        ${rep.context.length ? `<ul class="yr-ctx">${rep.context.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}</div>
      ${rep.definition ? `<p class="yr-def">${esc(rep.definition)}</p>` : ""}
      ${rep.source ? `<div class="yr-src">Source: ${esc(rep.source)}</div>` : ""}
      ${rep.breakdown ? `<section class="yr-sec"><h3>${esc(rep.breakdown.title)}</h3>
        ${rep.breakdown.note ? `<p class="yr-note">${esc(rep.breakdown.note)}</p>` : ""}
        <div class="yr-bars">${barsHtml(rep.breakdown, expanded)}</div></section>` : ""}
      ${modes.length ? `<section class="yr-sec"><h3>Leaderboards</h3>
        <div class="yr-controls">
          <div class="yr-tabs" role="tablist" aria-label="Areas">
            <button role="tab" id="yr-tab-states" data-tab="states" aria-controls="yr-board" aria-selected="${tab === "states"}" tabindex="${tab === "states" ? 0 : -1}" ${hasStates ? "" : "disabled"}>States</button>
            <button role="tab" id="yr-tab-metros" data-tab="metros" aria-controls="yr-board" aria-selected="${tab === "metros"}" tabindex="${tab === "metros" ? 0 : -1}" ${hasMetros ? "" : "disabled"}>Metros</button>
          </div>
          ${modes.length > 1 ? `<div class="yr-modes" role="group" aria-label="Ranking">${modes
            .map((x) => `<button data-mode="${x.id}" aria-pressed="${x.id === mode}">${esc(x.label)}</button>`).join("")}</div>` : ""}
        </div>
        <p class="yr-note yr-hint">${esc(hintText(m))}</p>
        <div id="yr-board" role="tabpanel" aria-labelledby="yr-tab-${tab}">${boardHtml(m?.[tab])}</div></section>` : ""}
      ${rep.lens ? `<div class="yr-foot"><p class="yr-note yr-lens-note">Related measure, not this total: ${esc(rep.lens.unit || rep.lens.name)}${rep.lens.vintage ? ` (${esc(rep.lens.vintage)})` : ""}.</p>
        <button class="btn yr-lens" data-lens="${esc(rep.lens.id)}">${icon("layers", "🗺️", { size: 14 })}Related map: ${esc(rep.lens.name)} lens</button></div>` : ""}
      ${advisorButtons(rep.key)}`;
  }

  // "Open advisor" buttons (ext/advisors): a full dashboard on the report's subject.
  function advisorButtons(key) {
    const list = advisorApp() ? ADVISOR_FOR[key] || [] : [];
    if (!list.length) return "";
    return `<div class="yr-foot yr-adv">${list.map((a) => `<button class="btn yr-advisor" data-advisor="${esc(a.id)}"${a.industry ? ` data-industry="${esc(a.industry)}"` : ""}
      title="Open the ${esc(a.label.replace(/ \(.*\)$/, ""))} advisor: charts, tables and the map linked together">${icon("g-people", "👥", { size: 14 })}Open advisor: ${esc(a.label)}</button>`).join("")}</div>`;
  }

  // The ranking's hint, plus (on the States tab) which states are ranked.
  function hintText(m) {
    const parts = [m?.hint || ""];
    if (tab === "states" && current.rep.boards.statesNote) parts.push(current.rep.boards.statesNote);
    return parts.filter(Boolean).join(" ");
  }

  // Re-render the leaderboard only (keeps focus on the control that changed it).
  function renderBoard() {
    const m = current.rep.boards.modes.find((x) => x.id === mode);
    pop.querySelectorAll("[data-tab]").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    pop.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
    const hint = pop.querySelector(".yr-hint");
    if (hint) hint.textContent = hintText(m);
    const board = pop.querySelector("#yr-board");
    if (board) {
      board.setAttribute("aria-labelledby", `yr-tab-${tab}`);
      board.innerHTML = boardHtml(m?.[tab]);
    }
  }

  function open(key, btn) {
    const rep = build(key);
    if (!rep) return;
    if (current && current.btn !== btn) current.btn.setAttribute("aria-expanded", "false");
    if (!current || current.key !== key) {
      expanded = false;
      mode = "abs"; // each report opens on its main ranking; the States / Metros tab is remembered
    }
    const fresh = current?.key !== key;
    current = { key, btn, rep };
    for (const b of buttons()) b.classList.toggle("open", b === btn);
    btn.setAttribute("aria-expanded", "true");
    pop.setAttribute("aria-labelledby", "yr-title");
    render();
    if (fresh) {
      grow(pop);
      countUp(pop.querySelectorAll(".yr-total > b"), { ms: 700 });
    }
    pop.hidden = false;
    pop.scrollTop = 0;
    position();
    // Keep the anchor visible when the bar has scrolled (narrow screens).
    btn.scrollIntoView?.({ block: "nearest", inline: "nearest" });
    pop.focus({ preventScroll: true });
  }

  function close(restoreFocus = true) {
    if (!current) return;
    const { btn } = current;
    btn.setAttribute("aria-expanded", "false");
    btn.classList.remove("open");
    current = null;
    pop.hidden = true;
    pop.innerHTML = "";
    if (restoreFocus && document.contains(btn)) btn.focus();
  }

  bar.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-report]");
    if (!btn) return;
    if (current?.btn === btn) close();
    else open(btn.dataset.report, btn);
  });

  pop.addEventListener("click", (e) => {
    const t = e.target.closest("button");
    if (!t || !current) return;
    if (t.classList.contains("yr-close")) return close();
    if (t.dataset.tab) {
      tab = t.dataset.tab;
      return renderBoard();
    }
    if (t.dataset.mode) {
      mode = t.dataset.mode;
      return renderBoard();
    }
    if (t.hasAttribute("data-more")) {
      expanded = !expanded;
      const bars = pop.querySelector(".yr-bars");
      if (bars) bars.innerHTML = barsHtml(current.rep.breakdown, expanded);
      pop.querySelector("[data-more]")?.focus();
      return;
    }
    if (t.dataset.advisor) {
      const app = advisorApp();
      const params = { id: t.dataset.advisor, ...(t.dataset.industry ? { industry: t.dataset.industry } : {}) };
      close(false);
      return app?.setMode("advisor", params);
    }
    if (t.dataset.lens) {
      const id = t.dataset.lens;
      close();
      return opts.onLens?.(id);
    }
    if (t.dataset.kind === "state") {
      close(false);
      return opts.onState?.(Number(t.dataset.ref));
    }
    if (t.dataset.kind === "city") {
      const city = cityById.get(t.dataset.ref);
      if (!city) return close();
      close(false);
      return opts.onCity?.(city);
    }
  });

  // The report is a non-modal popover that logically follows its stat button: Shift+Tab from its first control
  // goes back to the button, Tab past its last control closes it and moves on to whatever follows the button.
  const FOCUSABLE = "button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";
  const visible = (el) => el.getClientRects().length > 0 && !el.closest("[hidden]");
  pop.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || e.altKey || e.ctrlKey || e.metaKey || !current) return;
    const inside = [...pop.querySelectorAll(FOCUSABLE)].filter(visible);
    const first = inside[0], last = inside.at(-1);
    if (e.shiftKey && (e.target === pop || e.target === first)) {
      e.preventDefault();
      current.btn.focus();
    } else if (!e.shiftKey && (e.target === last || !inside.length)) {
      const all = [...document.querySelectorAll(FOCUSABLE)].filter((el) => visible(el) && !pop.contains(el));
      const next = all[all.indexOf(current.btn) + 1];
      e.preventDefault();
      close(!next);
      next?.focus();
    }
  });
  // From the button, Tab goes into the open report rather than to the next stat.
  bar.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey || !current || e.target !== current.btn) return;
    const first = [...pop.querySelectorAll(FOCUSABLE)].find(visible);
    if (!first) return;
    e.preventDefault();
    first.focus();
  });
  // Focus moving anywhere else (search via "/" or Cmd+K, the share button, Tab elsewhere) closes the report, so
  // only one popover is ever open.
  document.addEventListener("focusin", (e) => {
    if (current && !pop.contains(e.target) && e.target !== current.btn) close(false);
  });

  // Tabs: arrow keys move between them (WAI-ARIA tabs pattern).
  pop.addEventListener("keydown", (e) => {
    const t = e.target.closest?.("[role=tab]");
    if (!t || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    const tabs = [...pop.querySelectorAll("[role=tab]:not([disabled])")];
    let i = tabs.indexOf(t);
    if (i < 0 || tabs.length < 2) return;
    i = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    e.preventDefault();
    tab = tabs[i].dataset.tab;
    renderBoard();
    tabs[i].focus();
  });

  document.addEventListener("pointerdown", (e) => {
    if (current && !pop.contains(e.target) && !e.target.closest?.("[data-report]")) close(false);
  });
  window.addEventListener("resize", position);
  bar.addEventListener("scroll", position, { passive: true });
  document.getElementById("topbar")?.addEventListener("scroll", position, { passive: true });

  return {
    open(key) {
      const btn = buttons().find((b) => b.dataset.report === key);
      if (btn) open(key, btn);
    },
    close,
    toggle(key) {
      if (current?.key === key) close();
      else this.open(key);
    },
    build,
    get isOpen() { return !!current; },
    get key() { return current?.key ?? null; },
  };
}
