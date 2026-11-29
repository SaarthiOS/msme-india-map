// The city screen (India × MSME): a docked dashboard (a bottom sheet on phones) with the header (and its city-type
// badge), Enterprises (figure rows from citizens.json), Districts (ODOP products, districts.json), MSMEs (Udyam),
// Informal firms (ASUSE 2025), Crafts (SFURTI clusters and GI products) and Compare. Plain HTML strings + inline SVG
// charts; render(el, model, handlers) fills `el`. The citizens and districts files load on demand (h.loadData).
import { esc, int, pct } from "../../format.js";
import { compact, money, popShort, yieldValue } from "./fmt.js";
import { icon, glyph } from "../../ui/icon.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { sparkline, meter, bar } from "./charts.js";
import { rankCount, resourceValue, LAND } from "./model.js";
import { citizensHtml, mountCitizens } from "./citizens.js";
import { badgeHtml, cityDistricts, districtsHtml } from "./districts.js";

const TABS = [
  ["citizens", "Firms", "pop"],
  ["districts", "Products", "l-developed"],
  ["economy", "MSMEs", "y-production"],
  ["workforce", "Informal", "y-gold"],
  ["resources", "Crafts", "resources"],
  ["compare", "Compare", "layers"],
];

const rankCache = new WeakMap();
function countOf(cities, key) {
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  if (!m.has(key)) m.set(key, rankCount(cities, key));
  return m.get(key);
}

function rankBadge(rank, of, label, tip) {
  if (rank == null) return "";
  const tier = rank <= 10 ? "gold" : rank <= 50 ? "silver" : "bronze";
  return `<div class="cv-rank ${tier}" title="${esc(tip || `${label}: #${rank} of ${of} cities (districts; 1 = highest)`)}">
    <span class="cv-medal">#${rank}</span><span class="cv-rank-l">${esc(label)}</span></div>`;
}

function lqBadge(lq) {
  if (lq == null) return "";
  const tip = `Location quotient: this share is ${lq.toFixed(2)}× India's share`;
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip)}">×${lq.toFixed(1)}</span>`;
}

const mom = (y) => (y && y["2022-23"] >= 50 && Number.isFinite(y["2025-26"]) ? y["2025-26"] / y["2022-23"] : null);

// --- header --------------------------------------------------------------------------------------------------------
function header(m) {
  const c = m.city;
  const cities = m.cityList;
  const col = css(m.stateRGB);
  const chips = m.states.map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="Open ${esc(s.name)}">${esc(s.abbr)}</button>`
    : `<span class="chip">${esc(s.abbr)}</span>`)).join("");
  const u = c.udyam || {};
  const gva = c.yields?.gold ?? null;
  const r = c.ranks || {};
  const N = (k) => countOf(cities, k);
  const g = mom(c.udyam_years);
  const growth = g == null ? "" : `<span class="cv-growth ${g >= 1 ? "good" : "bad"}" title="Momentum: new Udyam registrations in FY2025-26 ÷ FY2022-23">${g >= 1 ? "▲" : "▼"} ×${g.toFixed(2)} <small>FY23→26</small></span>`;
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="Close the City View (Esc)" title="Back to the map (Esc)">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">City View · ${(c.districts || []).length > 1 ? `${c.districts.length} districts` : "District"}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true" title="MSMEs on Udyam"><span>${esc(popShort(u.total))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="National capital">★</span> ` : ""}${esc(c.name)}</h2>
        <div class="cv-full">${esc(c.full || "")}</div>
        <div class="cv-typeslot" data-ctype></div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"><span class="lbl">${icon("y-production", "🏭", { size: 13 })} MSMEs on Udyam</span><b>${int(u.total)}</b>${growth}</div>
      <div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} Informal GVA 2025</span><b>${money(gva)}</b>${
        c.asuse?.gva_per_worker != null ? `<span class="cv-sub">${money(c.asuse.gva_per_worker)} per worker</span>` : ""}</div>
    </div>
    <div class="cv-ranks" aria-label="Ranks among ${cities.length} cities">
      ${rankBadge(r.msmes, N("msmes"), "MSMEs")}
      ${rankBadge(r.food, N("food"), "New")}
      ${rankBadge(r.production, N("production"), "Makers")}
      ${rankBadge(r.gold, N("gold"), "GVA")}
    </div>
  </header>
  <nav class="cv-tabs" aria-label="City View sections">
    ${TABS.map(([id, label, ic]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${label}</span></button>`).join("")}
  </nav>`;
}

// --- enterprises (citizens rows) -----------------------------------------------------------------------------------
function citizens(m) {
  const c = m.city, n = m.nation.nation;
  const u = c.udyam || {}, nu = n.udyam || {}, a = c.asuse || {}, na = n.asuse || {};
  const row = (ic, fb, label, v, nv, fmt, better, max) => `
    <div class="cv-stat">
      <div class="cv-stat-top"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(label)}</span>
        <span class="sv"><b>${v == null ? "–" : fmt(v)}</b>${nv != null ? `<small>India ${fmt(nv)}</small>` : ""}</span></div>
      ${meter(v, nv, max ?? Math.max(v || 0, nv || 0) * 1.35, better)}
    </div>`;
  const f1 = (x) => x.toFixed(1), f2 = (x) => x.toFixed(2);
  const multi = m.tiles.length > 1;
  const tilesNote = multi
    ? `On the map each hex of the city shows its district's <b>MSMEs per 1,000 people</b> and the <b>makers' share</b> (manufacturing share of its MSMEs).`
    : `This city fits inside one map hex (about ${compact(m.hexArea)} km²).`;
  return `
  <section class="cv-sec" id="cv-citizens" data-sec="citizens" aria-labelledby="cv-h-citizens">
    <h3 id="cv-h-citizens">${icon("pop", "👥", { size: 15 })}Enterprises</h3>
    <div class="cv-citizens" data-citizens>${citizensHtml(m, undefined)}</div>
    <div class="cv-stats">
      ${row("l-msme", "🏭", "MSMEs per 1,000 people", u.per_1000, nu.per_1000, f1, "high")}
      ${row("l-growth", "🌱", "New per 1,000 (FY2025-26)", u.new_per_1000, nu.new_per_1000, f2, "high")}
      ${row(null, "🛖", "Informal firms per 1,000", a.per_1000, na.per_1000, f1, null)}
      ${row(null, "👷", "Workers per informal firm", a.workers_per_firm, na.workers_per_firm, f2, "high")}
    </div>
    <p class="cv-note">Per 1,000 people uses the Census 2011 population of ${(c.districts || []).length > 1 ? "these districts" : "this district"}, carried over to today's (2021) district outlines by area.</p>
    <div class="cv-legend-tiles">${tileLegend(m)}<p>${tilesNote}</p></div>
    <h4 class="cv-h4">Administrative districts <span class="muted">(${(c.districts || []).length})</span></h4>
    <p class="cv-note">${esc((c.districts || []).join(", "))}${c.town ? ` · largest town: ${esc(c.town.name)}` : ""}</p>
  </section>`;
}

function tileLegend(m) {
  const counts = new Map();
  for (const t of m.tiles) if (t.land) counts.set(t.land.key, (counts.get(t.land.key) || 0) + 1);
  return `<div class="cv-tl">${LAND.filter((g) => counts.has(g.key)).map((g) =>
    `<span class="cv-tl-i"><i style="background:${esc(m.landColor(g.key))}"></i>${esc(g.label)}</span>`).join("")}</div>`;
}

// --- districts (ODOP products) -------------------------------------------------------------------------------------
function districts(m) {
  return `
  <section class="cv-sec" id="cv-districts" data-sec="districts" aria-labelledby="cv-h-districts">
    <h3 id="cv-h-districts">${icon("l-developed", "🏙", { size: 15 })}Products · ODOP</h3>
    <div data-districts>${districtsHtml(m, undefined)}</div>
  </section>`;
}

// --- MSMEs (Udyam) ---------------------------------------------------------------------------------------------------
function economy(m) {
  const c = m.city, nat = m.nation, n = nat.nation;
  const r = c.ranks || {};
  const cities = m.cityList;
  const yields = nat.yields.map((y) => {
    const v = c.yields?.[y.key];
    const rk = r[y.key];
    return `<div class="cv-yield" style="--yc:${esc(y.color)}" title="${esc(y.label)}: ${esc(y.description || "")}">
      <div class="ico">${glyph(y, 20)}</div><div class="val">${yieldValue(y, v)}</div>
      <div class="lbl">${esc(y.key === "gold" ? "GVA" : y.key === "food" ? "New" : y.label)}</div>
      ${rk != null ? `<div class="rk">#${rk} <small>of ${countOf(cities, y.key)}</small></div>` : ""}</div>`;
  }).join("");
  const u = c.udyam, nu = n.udyam || {};
  const share = (x, tot) => (x != null && tot ? x / tot : null);
  const mixRow = (label, v, tot, nv, ntot, color) => {
    const s1 = share(v, tot), s0 = share(nv, ntot);
    const lq = s1 != null && s0 ? s1 / s0 : null;
    return `<div class="cv-ind" title="${esc(label)}: ${int(v)} (${pct(s1)}; India ${pct(s0)})">
      <span class="cv-ind-ic" style="--bg:${color}">•</span>
      <span class="cv-ind-n">${esc(label)}${lqBadge(lq)}</span>
      <span class="cv-ind-v">${compact(v)} <small>${pct(s1, s1 != null && s1 < 0.01 ? 1 : 0)}</small></span>
      ${bar(s1 || 0, lq != null && lq >= 1.25 ? "#9fd76a" : "#c9a45c", s0 || 0)}
    </div>`;
  };
  const years = Object.entries(c.udyam_years || {}).map(([y, v]) => ({ year: y.slice(0, 4), value: v }));
  const g = mom(c.udyam_years), ng = mom(n.udyam_years);
  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-production", "🏭", { size: 15 })}MSMEs · Udyam</h3>
    <div class="cv-gdp">
      <div><span class="lbl">Udyam MSMEs</span><b>${u ? compact(u.total) : "–"}</b><small>FY22–FY26 registrations</small></div>
      <div><span class="lbl">Per 1,000 people</span><b>${u?.per_1000 != null ? u.per_1000.toFixed(1) : "–"}</b>${
        nu.per_1000 ? `<small class="${(u?.per_1000 || 0) >= nu.per_1000 ? "good" : "bad"}">India ${nu.per_1000.toFixed(1)}</small>` : ""}</div>
      <div><span class="lbl">Momentum</span><b>${g != null ? `×${g.toFixed(2)}` : "–"}</b>${ng != null ? `<small class="${(g || 0) >= ng ? "good" : "bad"}">India ×${ng.toFixed(2)}</small>` : ""}</div>
    </div>
    <h4 class="cv-h4">Yields <span class="muted">rank among cities</span></h4>
    <div class="cv-yields">${yields}</div>
    ${u ? `<h4 class="cv-h4">By activity <span class="muted">tick = India's share</span></h4>
    <div class="cv-inds">
      ${mixRow("Manufacturing", u.manufacturing, u.total, nu.manufacturing, nu.total, "#d9823b")}
      ${mixRow("Services", u.services, u.total, nu.services, nu.total, "#4fa3e0")}
      ${mixRow("Trading", u.trading, u.total, nu.trading, nu.total, "#3d9a92")}
    </div>
    <h4 class="cv-h4">By size</h4>
    <div class="cv-inds">
      ${mixRow("Micro", u.micro, u.total, nu.micro, nu.total, "#c9a45c")}
      ${mixRow("Small", u.small, u.total, nu.small, nu.total, "#8a6bbf")}
      ${mixRow("Medium", u.medium, u.total, nu.medium, nu.total, "#d9534f")}
    </div>` : `<p class="muted cv-note">No Udyam figures for this city.</p>`}
    ${years.length >= 2 ? `<div class="cv-card"><div class="cv-card-h"><span>New registrations by financial year</span></div>
      ${sparkline(years, { fmt: (v) => compact(v), title: `Udyam registrations in ${c.name} by year` })}</div>` : ""}
    <p class="cv-note">Udyam: enterprises newly registered each financial year, FY2021-22 to FY2025-26 (Ministry of MSME, Lok Sabha USQ 2479).
      Registration is voluntary and free. ×N compares a share with India's.</p>
  </section>`;
}

// --- informal firms (ASUSE 2025) -------------------------------------------------------------------------------------
function workforce(m) {
  const c = m.city, n = m.nation.nation;
  const a = c.asuse, na = n.asuse || {};
  const rows = a ? [
    ["Establishments", int(a.establishments)], ["Workers", int(a.workers)],
    ["GVA per worker / yr", `${money(a.gva_per_worker)} <small>India ${money(na.gva_per_worker)}</small>`],
    ["GVA per firm / yr", `${money(a.gva_per_firm)} <small>India ${money(na.gva_per_firm)}</small>`],
    ["Wage per hired worker / yr", `${money(a.wage)} <small>India ${money(na.wage)}</small>`],
    ["Hire workers", `${pct(a.hiring)} <small>India ${pct(na.hiring)}</small>`],
    ["Registered under some act", `${pct(a.registered)} <small>India ${pct(na.registered)}</small>`],
    ["Women workers", `${pct(a.female_workers)} <small>India ${pct(na.female_workers)}</small>`],
    ["Women-owned", `${pct(a.female_owned)} <small>India ${pct(na.female_owned)}</small>`],
  ] : [];
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${icon("y-gold", "💰", { size: 15 })}Informal firms · ASUSE 2025</h3>
    ${rows.length ? `<div class="cv-asuse">${rows.map(([l, v]) => `<div class="stat-row"><span class="sl">${esc(l)}</span><span><b>${v}</b></span></div>`).join("")}</div>`
      : `<p class="muted cv-note">No district estimate (Delhi, Chandigarh and Lakshadweep are not published by district, and a few district names in the report could not be matched).</p>`}
    <p class="cv-note">NSO survey estimates for unincorporated non-farm enterprises (proprietary and partnership: nearly all micro
      enterprises), January–December 2025; GVA covers market establishments. Relative standard errors are often 10–30%.</p>
  </section>`;
}

// --- crafts: SFURTI clusters and GI products -------------------------------------------------------------------------
function resources(m) {
  const c = m.city;
  const list = m.sites.map((s, k) => {
    const t = s.type;
    const val = resourceValue(s.item, t, compact);
    return `<button type="button" class="cv-site" data-site="${k}" title="Fly to ${esc(s.item.name)}">
      <span class="cv-med" style="--bg:${esc(t?.color || "#3a4a5e")}">${glyph(t, 16)}</span>
      <span class="cv-site-t"><b>${esc(s.item.name)}</b><small>${esc(t?.name || s.item.type)}${s.item.district ? ` · ${esc(s.item.district)}` : ""}</small>
        ${s.item.detail ? `<small class="cv-site-d">${esc(s.item.detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const nCl = m.sites.filter((s) => s.type?.id === "cluster").length;
  const nCfc = m.sites.filter((s) => s.type?.id === "cfc").length;
  const nGi = m.sites.length - nCl - nCfc;
  const art = c.artisans;
  const summary = m.sites.length
    ? `<p class="cv-lead">${[nCl ? `${nCl} SFURTI cluster${nCl === 1 ? "" : "s"}` : "", nCfc ? `${nCfc} facility centre${nCfc === 1 ? "" : "s"}` : "", nGi ? `${nGi} GI product${nGi === 1 ? "" : "s"}` : ""].filter(Boolean).join(", ")}. Click one to fly there.</p>`
    : `<p class="muted cv-note">No SFURTI clusters or district-named GI products here.</p>`;
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${icon("r-cluster", "🛖", { size: 15 })}Clusters &amp; crafts</h3>
    ${art ? `<p class="cv-lead">${int(art.workers)} household-industry artisans in 2011: ${pct(art.share, 1)} of workers${art.women_share != null ? `, ${pct(art.women_share, 0)} of them women` : ""}.</p>` : ""}
    ${summary}
    <div class="cv-sites">${list}</div>
    <p class="cv-note">SFURTI: traditional-industry clusters funded by the Ministry of MSME. Facility centres: common facility centres built for clusters of small firms under the MSE Cluster Development Programme. GI: registered Geographical Indications for crafts, handloom, foods and manufactured goods whose name places them in the city's districts.</p>
  </section>`;
}

// --- compare -------------------------------------------------------------------------------------------------------
const COMPARE = {
  size: [
    ["MSMEs", (c) => c.udyam?.total ?? null, (v) => popShort(v)],
    ["MSMEs / 1,000", (c) => c.udyam?.per_1000 ?? null, (v) => v.toFixed(1)],
    ["Makers", (c) => (c.udyam?.total ? c.udyam.manufacturing / c.udyam.total : null), (v) => pct(v, 0)],
    ["Momentum", (c) => mom(c.udyam_years), (v) => `×${v.toFixed(2)}`],
  ],
  housing: [
    ["GVA / worker", (c) => c.asuse?.gva_per_worker ?? null, money],
    ["Wage", (c) => c.asuse?.wage ?? null, money],
    ["Women-owned", (c) => c.asuse?.female_owned ?? null, (v) => pct(v, 0)],
    ["Artisans", (c) => c.artisans?.share ?? null, (v) => pct(v, 1)],
  ],
};

export function compareTable(m, set = "size") {
  const rows = [m.city, ...m.peers];
  const cols = COMPARE[set] || COMPARE.size;
  const max = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0))) || 1);
  return `<div class="cv-cmp" role="table" aria-label="${esc(m.city.name)} and its peers">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">City</span>${cols.map(([l]) => `<span role="columnheader">${esc(l)}</span>`).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0 ? `<b class="cv-cmp-n">${esc(c.name)}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="Open ${esc(c.full || c.name)} in the City View">${esc(c.name)}</button>`}<small>${esc((c.states || []).join("–"))}</small></span>
      ${cols.map(([, f, fmt], j) => {
        const v = f(c);
        const col = v != null && v < 0 ? "#f08a6a" : k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"><em>${v == null ? "–" : esc(fmt(v))}</em>${bar(v == null ? 0 : Math.abs(v) / max[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div>`;
}

function compare(m) {
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}Compare</h3>
    <p class="cv-lead">The ${m.peers.length} cities closest in number of MSMEs. Click one to open it.</p>
    <div class="cv-seg" role="group" aria-label="Metrics">
      <button type="button" data-set="size" aria-pressed="true">Registered MSMEs</button>
      <button type="button" data-set="housing" aria-pressed="false">Informal firms &amp; crafts</button>
    </div>
    <div data-compare>${compareTable(m, "size")}</div>
  </section>`;
}

function footer(m) {
  const nat = m.nation;
  return `<div class="cv-foot">Sources: ${esc(nat.vintage)}; GVA: ${esc(nat.gdp_vintage || "ASUSE 2025")}.
    Ranks are among all ${m.cityList.length} cities (districts) on the map.
    <a href="#" data-pedia>Almanac ›</a></div>`;
}

/**
 * Fill the dock. handlers: {onClose, onState(idx), onPeer(id), onSite(site), onSiteHover(site|null), onPedia,
 * loadCounties() → Promise<counties.json|null>, loadData(name) → Promise<data|null>, onDistricts(list)} (the
 * metro's districts once districts.json is in, for the map plaques).
 */
/**
 * Scrolls the dock to a section (its tab id, e.g. "districts"). Citizens and districts arrive later and change the
 * heights above, so the section is re-aligned as they do, for up to 4 s or until the user scrolls themselves.
 */
export function goToSection(el, id) {
  const sec = el?.querySelector(`[data-sec="${id}"]`);
  if (!sec) return false;
  const align = () => {
    const nav = el.querySelector(".cv-tabs");
    el.scrollTop = Math.max(0, sec.offsetTop - (nav?.offsetHeight || 0) - 4);
    el.onscroll?.(); // the tab spy (a scroll event is not always sent for a programmatic jump)
  };
  align();
  let ro = null;
  const stop = () => {
    ro?.disconnect();
    ro = null;
    for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(t, stop);
  };
  for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(t, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  setTimeout(stop, 4000);
  return true;
}

export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + citizens(m) + districts(m) + economy(m) + workforce(m) + resources(m) + compare(m) + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  // Sites: hover lights the hex on the map, click flies there.
  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  // Compare: metric sets and peer links (delegated, the table is re-rendered).
  const cmp = el.querySelector("[data-compare]");
  el.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
    el.querySelectorAll("[data-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    cmp.innerHTML = compareTable(m, b.dataset.set);
  }));
  cmp.addEventListener("click", (e) => {
    const b = e.target.closest("[data-peer]");
    if (b) h.onPeer(b.dataset.peer);
  });

  // Tabs scroll to their section; the active tab follows the scroll position.
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secs = tabs.map((t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`));
  tabs.forEach((t, k) => (t.onclick = () => {
    const top = secs[k].offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    secs.forEach((s, j) => { if (s.offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = secs.length - 1;
    tabs.forEach((t, j) => t.classList.toggle("on", j === k));
  };
  el.onscroll = spy;
  spy();

  // Citizens and districts arrive with their files (each loaded once, on demand).
  const czHost = el.querySelector("[data-citizens]");
  Promise.resolve(h.loadData?.("citizens")).then((data) => {
    if (!czHost.isConnected) return;
    czHost.innerHTML = citizensHtml(m, data ?? null);
    mountCitizens(czHost, m, data);
  }, () => { if (czHost.isConnected) czHost.innerHTML = citizensHtml(m, null); });
  const dHost = el.querySelector("[data-districts]");
  const typeSlot = el.querySelector("[data-ctype]");
  Promise.resolve(h.loadData?.("districts")).then((dd) => {
    if (!dHost.isConnected) return;
    dHost.innerHTML = districtsHtml(m, dd ?? null);
    typeSlot.innerHTML = badgeHtml(m, dd ?? null);
    h.onDistricts?.(dd ? cityDistricts(dd, m.city.id) : []);
  }, () => { if (dHost.isConnected) dHost.innerHTML = districtsHtml(m, null); });

}
