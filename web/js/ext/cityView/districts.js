// City View "Products": the city's specialisations (districts.json) as strategy-game districts, built from ODOP
// products (one district per sector) and Udyam activity shares (pipeline/build/specialisations.py).
//
//   cityDistricts(ddata, id) → [district]        the city's districts, strongest first, each with what the dock and
//                                                the map plaques need ({id, name, short, color, icon, lq, emp, …})
//   badgeOf(ddata, id) → {label, text, color, icon, district} | null | undefined   the city-type badge
//   districtsHtml(m, ddata) → HTML               the section body
//   badgeHtml(m, ddata) → HTML                   the header badge
import { esc, int, pct } from "../../format.js";
import { compact, money } from "./fmt.js";
import { icon } from "../../ui/icon.js";
import { hasIcon } from "../../icons.js";

// Icons the district catalog names (d-*) are not drawn yet; until they are, a near icon from the set stands in,
// and canvas plaques without any icon get the letter in `mark`.
const FALLBACK = {
  campus: ["y-science", "🛠️"], commercial_hub: ["i-retail", "🏪"], industrial_zone: ["i-manufacturing", "🏭"],
  harbor: ["i-transportation", "⚓"], theater_square: ["i-arts", "🎭"], entertainment_complex: ["i-accommodation", "🎡"],
  loom_quarter: ["i-arts", "🧵"], artisan_quarter: ["i-arts", "🏺"], food_works: ["i-accommodation", "🫙"],
  farmstead: ["i-agriculture", "🌾"],
};
const SHORT = {
  campus: "Services", commercial_hub: "Market", industrial_zone: "Industry", harbor: "Harbor", theater_square: "Theater",
  entertainment_complex: "Tourism",
  loom_quarter: "Looms", artisan_quarter: "Crafts", food_works: "Food", farmstead: "Farms",
};

const catCache = new WeakMap();
function catalog(ddata) {
  let m = catCache.get(ddata);
  if (!m) catCache.set(ddata, (m = new Map((ddata?.catalog || []).map((c) => [c.id, c]))));
  return m;
}

export function iconFor(id, cat) {
  if (cat?.icon && hasIcon(cat.icon)) return cat.icon;
  const f = FALLBACK[id]?.[0];
  return f && hasIcon(f) ? f : null;
}

/** The city's districts: districts.json entries, strongest first. */
export function cityDistricts(ddata, id) {
  const cat = catalog(ddata);
  const row = ddata?.cities?.[id] || null;
  const out = [];
  for (const d of row?.districts || []) {
    const c = cat.get(d.id) || {};
    const spec = d.via === "specialty" && d.sub;
    out.push({
      ...d, name: c.name || d.id, color: c.color || "#5a6a7a", icon: iconFor(d.id, c), emoji: FALLBACK[d.id]?.[1] || "◆",
      cat: c, subName: d.sub ? c.sub?.[d.sub] || ddata.industries?.[d.sub]?.title || d.sub : null,
      // The map plaque: a speciality-qualified district is labelled by that speciality (its own LQ is the reason).
      short: spec ? c.sub?.[d.sub] || SHORT[d.id] : SHORT[d.id] || c.name || d.id,
      mapLq: spec ? d.sub_lq : d.lq,
    });
  }
  return out;
}

/** The city-type badge; undefined while districts.json is loading, null when there is none. */
export function badgeOf(ddata, id) {
  if (!ddata) return ddata; // undefined (loading) or null (missing)
  const row = ddata.cities?.[id];
  if (!row) return null;
  if (!row.badge) return { label: "Diversified", text: "No district passes the rule: no industry group stands out.", color: "#6a7484", icon: null, district: null };
  const c = catalog(ddata).get(row.badge.district) || {};
  return { ...row.badge, color: c.color || "#6a7484", icon: iconFor(row.badge.district, c), emoji: FALLBACK[row.badge.district]?.[1] };
}

export function badgeHtml(m, ddata) {
  const b = badgeOf(ddata, m.city.id);
  if (!b) return "";
  return `<span class="cv-type${b.district ? "" : " plain"}" style="--tc:${esc(b.color)}" title="City type: ${esc(b.text || b.label)} (${esc(ddata.vintage || "")})">
    <span class="cv-type-ic">${icon(b.icon, b.emoji || "◆", { size: 13 })}</span>${esc(b.label)}</span>`;
}

const ge = (lb) => (lb ? "≥" : "");
const signed = (x) => (x == null ? "–" : `${x >= 0 ? "+" : "−"}${Math.abs(x * 100).toFixed(1)}%`);

function lqTag(lq, lb, tip) {
  if (lq == null) return "";
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip || `Location quotient: ${lq.toFixed(2)}× the national share of jobs`)}">×${ge(lb)}${lq.toFixed(1)}</span>`;
}

function districtCard(d, row, ddata) {
  const nat = ddata?.national || {};
  const c = d.cat || {};
  const lb = !!d.lower_bound;
  const supTip = lb ? ` BLS withheld part of this in ${d.suppressed} member count${d.suppressed === 1 ? "y" : "ies"}, so it is a lower bound.` : "";
  const facts = [];
  if (d.emp != null && d.via !== "udyam") {
    facts.push(`<div><span>MSMEs</span><b>${ge(lb)}${compact(d.emp)}</b><small>${d.share != null ? `${pct(d.share, 1)} of the city's` : ""}</small></div>`);
  }
  if (d.avg_pay != null) {
    facts.push(`<div><span>Avg pay</span><b>${money(d.avg_pay)}</b><small>${row?.avg_pay != null ? `metro ${money(row.avg_pay)}` : ""}</small></div>`);
  }
  if (d.census) {
    const reg = d.census.basis === "udyam";
    facts.push(`<div title="${reg ? "Manufacturing MSMEs on the Udyam register in this family" : "Census 2011, table B-18: manufacturing workers in this family where they lived"}"><span>${esc(d.census.family)}</span><b>${compact(d.census.count ?? d.census.workers)}</b><small>${reg ? "MSMEs" : "workers (2011)"} · ${d.census.lq.toFixed(1)}× India</small></div>`);
  }
  if (d.strength != null && d.via !== "census") {
    facts.push(`<div title="MSMEs above the national norm: MSMEs − MSMEs ÷ LQ (how districts are ranked)"><span>Above norm</span><b>${ge(lb)}${compact(Math.max(0, d.strength))}</b><small>MSMEs</small></div>`);
  }
  let spec = "";
  if (d.products?.length) {
    spec = `<ul class="cv-dc-prod">${d.products.map((p) => `<li><b>${esc(p.product)}</b> <small>${esc(p.category === "Primary" ? "flagship" : p.category.toLowerCase())} · ${esc(p.sector.toLowerCase())}${p.nic ? ` · NIC ${esc(p.nic)}${ddata.nic_divisions?.[p.nic] ? ` ${esc(ddata.nic_divisions[p.nic].replace(/^Manufacture of /, ""))}` : ""}` : ""}</small></li>`).join("")}</ul>`;
  } else if (d.via === "udyam" && d.census) {
    spec = `<p class="cv-dc-sub">Udyam register: <b>${int(d.census.count)}</b> of the city's manufacturing MSMEs make ${esc(d.census.family.toLowerCase())}, ${d.census.lq.toFixed(1)}× India's share.</p>`;
  } else if (d.via === "census" && d.census) {
    spec = `<p class="cv-dc-sub">Census 2011: <b>${esc(d.census.family)}</b> employ ${int(d.census.count ?? d.census.workers)} of the city's manufacturing workers, ${d.census.lq.toFixed(1)}× India's share.</p>`;
  } else if (d.sub && d.subName) {
    // the speciality's own withheld flag (districts.json sub_lower_bound; older files: the top-industries row)
    const slb = d.sub_lower_bound ?? !!(row?.top || []).find((t) => t.naics === d.sub)?.lower_bound;
    spec = `<p class="cv-dc-sub">${d.via === "specialty" ? "Qualifies through" : "Strongest speciality"}: <b>${esc(d.subName)}</b> ${lqTag(d.sub_lq, slb, slb ? `Location quotient: at least ${d.sub_lq.toFixed(2)}× the national share (BLS withheld part of it, so it is a lower bound)` : undefined)}${
      d.sub_emp != null ? ` <small>${ge(slb)}${compact(d.sub_emp)} jobs</small>` : ""}${
      d.via === "specialty" && d.lq != null ? `<br><small>The district's industries as a whole are ${d.lq.toFixed(2)}× the national share; this speciality alone passes the rule.</small>` : ""}</p>`;
  }
  const caveat = c.caveat ? `<p class="cv-dc-cav">${esc(c.caveat)}</p>` : "";
  const title = esc(d.name);
  return `<div class="cv-dc" style="--dc:${esc(d.color)}" title="${esc(c.description || "")}${esc(supTip)}">
    <div class="cv-dc-h"><span class="cv-dc-hex">${icon(d.icon, d.emoji, { size: 18 })}</span>
      <div class="cv-dc-t"><b>${title}</b><small>${esc(c.description || "")}</small></div>
      ${d.lq != null ? lqTag(d.lq, lb, `This activity's share of the city's registered MSMEs is ${d.lq.toFixed(2)}× India's share.${supTip}`) : ""}</div>
    ${facts.length ? `<div class="cv-dc-f">${facts.join("")}</div>` : ""}
    ${spec}${caveat}
  </div>`;
}

// The most over-represented activities: MSME-only from the Udyam register (`top`, NIC 5-digit, MSMEs), then the
// Census 2011 comparison (`top_census`, NIC 4-digit classes, all manufacturing workers).
function lqTable(rows, ddata, { title, sub, unit, note }) {
  if (!rows?.length) return "";
  const max = Math.max(...rows.map((t) => t.lq || 0), 1);
  return `<h4 class="cv-h4">${esc(title)} <span class="muted">${esc(sub)}</span></h4>
  <div class="cv-top cv-top-mfg" role="table" aria-label="${esc(title)}">
    <div class="cv-top-r cv-top-hd" role="row"><span role="columnheader">Activity</span><span role="columnheader">${esc(unit)}</span><span role="columnheader">×IN</span></div>
    ${rows.map((t) => {
      const name = ddata.industries?.[t.naics]?.title || ddata.industries?.[String(t.naics).slice(0, 4)]?.title || `NIC ${t.naics}`;
      return `<div class="cv-top-r" role="row" title="${esc(name)} (NIC ${esc(t.naics)}): ${int(t.emp)} ${esc(unit.toLowerCase())}, ${t.lq != null ? t.lq.toFixed(2) : "–"}× India's share">
        <span role="cell" class="cv-top-n">${esc(name)}<i style="width:${((Math.log(1 + (t.lq || 0)) / Math.log(1 + max)) * 100).toFixed(1)}%"></i></span>
        <span role="cell">${compact(t.emp)}</span>
        <span role="cell"><b>${t.lq != null ? t.lq.toFixed(1) : "–"}</b></span></div>`;
    }).join("")}
  </div>
  <p class="cv-note">${esc(note)}</p>`;
}

function topTable(row, ddata) {
  return lqTable(row?.top, ddata, {
    title: "Most specialised activities", sub: "NIC 5-digit, MSMEs on the Udyam register", unit: "MSMEs",
    note: "Manufacturing MSMEs on the live Udyam register by their main (first listed) activity. ×IN = the activity's share of the city's makers ÷ India's share.",
  }) + lqTable(row?.top_census, ddata, {
    title: "Census 2011 comparison", sub: "NIC 4-digit, all manufacturing workers", unit: "Workers",
    note: "All manufacturing workers where they lived in 2011, MSMEs and large factories alike (Census table B-18).",
  });
}

/** The Districts section body. ddata: districts.json (undefined while loading, null when missing). */
export function districtsHtml(m, ddata) {
  if (ddata === undefined) return `<p class="muted cv-note">Loading districts…</p>`;
  if (!ddata) return `<p class="muted cv-note">District data is not available.</p>`;
  const id = m.city.id;
  const row = ddata.cities?.[id] || null;
  const list = cityDistricts(ddata, id);
  const b = badgeOf(ddata, id);
  let lead;
  if (!row) {
    lead = `<p class="cv-lead">${esc(m.city.name)} has no ODOP products or Udyam figures on the map.</p>`;
  } else {
    lead = `<p class="cv-lead">${b?.district ? `<b class="cv-type-l" style="--tc:${esc(b.color)}">${esc(b.label)}</b> · ${esc(b.text || "")}. ` : ""}${
      row.emp != null ? `${int(row.emp)} MSMEs registered on Udyam (FY2021-22 to FY2025-26).` : ""}</p>`;
  }
  const cards = list.length
    ? `<div class="cv-dcs">${list.map((d) => districtCard(d, row, ddata)).join("")}</div>`
    : row ? `<p class="muted cv-note">No district passes the rule here: no ODOP product, and the city's MSMEs are spread like India's.</p>` : "";
  return `${lead}
    ${cards}
    ${topTable(row, ddata)}
    <div class="cv-schematic">
      <p><b>◆ On the map</b> each district stands as a plaque on a hex of the city. The positions are schematic: they show what the city specialises in, not where its workshops are.</p>
    </div>
    <details class="cv-more cv-rule"><summary>How districts are chosen</summary>
      <p>${esc(ddata.rule?.text || "")}</p>
      <p>ODOP products are chosen by the states with DPIIT: they name what a district is known for, not how much of it is made. Udyam counts voluntary registrations, not all enterprises.</p>
    </details>
    <p class="cv-note">${esc(ddata.vintage || "")}. ×N = the activity's share of the city's registered MSMEs compared with India's share.</p>`;
}
