// Shared building blocks for the city and state panels (both render into #city-panel).
// India × MSME: every section is an MSME measure (Udyam, ASUSE, SFURTI clusters, GI products, artisans).
import { compact, esc, int, money, pct, yieldValue } from "../format.js";
import { icon, glyph } from "./icon.js";
import { enterPanel } from "./motion.js";

const panelEl = () => document.getElementById("city-panel");

// Yield tiles; `ranks` (optional) adds "#3 of 36" under each.
export function yieldGrid(nation, yields, ranks = null, rankOf = 0) {
  return nation.yields
    .map((y) => {
      const v = yields?.[y.key];
      const r = ranks?.[y.key];
      const label = y.key === "gold" ? "GVA" : y.key === "food" ? "New" : y.label;
      return `<div class="yield-tile" title="${esc(y.label)}${y.key === "gold" ? " (informal GVA)" : ""}: ${esc(y.description || "")}">
        <div class="ico" style="color:${esc(y.color)}">${glyph(y, 20)}</div>
        <div class="val" style="color:${esc(y.color)}">${yieldValue(y, v)}</div>
        <div class="lbl">${esc(label)}</div>
        ${r ? `<div class="rank" title="Rank among the ${rankOf} states and UTs (1 = largest)">#${r} of ${rankOf}</div>` : ""}</div>`;
    })
    .join("");
}

// One "value ▲ India value" row. higherIsGood: true / false / null (neutral).
export function statRow(ic, fallback, label, v, nv, fmt, higherIsGood) {
  let cmp = "";
  if (v != null && nv != null && nv !== 0) {
    const ratio = v / nv;
    const cls = Math.abs(ratio - 1) < 0.03 || higherIsGood == null ? "" : (higherIsGood ? ratio >= 1 : ratio <= 1) ? "good" : "bad";
    // Within 3% of the national value reads as level: no arrow, no colour (the colour uses the same band).
    const arrow = Math.abs(ratio - 1) < 0.03 ? "≈" : ratio > 1 ? "▲" : "▼";
    cmp = `<span class="cmp ${cls}">${arrow} India ${fmt(nv)}</span>`;
  }
  return `<div class="stat-row"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label)}</span><span><b>${fmt(v)}</b>${cmp}</span></div>`;
}

// A stacked share bar: parts [{label, value, color}] of their total.
function mixBar(parts) {
  const tot = parts.reduce((a, x) => a + (x.value || 0), 0);
  if (!tot) return "";
  const segs = parts.map((x) => `<i style="width:${((x.value || 0) / tot) * 100}%;background:${x.color}" title="${esc(x.label)}: ${int(x.value)} (${pct((x.value || 0) / tot)})"></i>`).join("");
  const keys = parts.map((x) => `<span><b style="background:${x.color}"></b>${esc(x.label)} ${pct((x.value || 0) / tot, tot && x.value / tot < 0.01 ? 1 : 0)}</span>`).join("");
  return `<div class="mix"><div class="mix-bar">${segs}</div><div class="mix-keys">${keys}</div></div>`;
}

const f1 = (x) => (x == null ? "–" : x.toFixed(1));
const f2 = (x) => (x == null ? "–" : x.toFixed(2));
const p0 = (x) => pct(x);

// Registered MSMEs (Udyam): totals, per 1,000, new registrations and momentum, activity and size mix.
export function registered(o, n) {
  const u = o.udyam, nu = n.udyam || {};
  if (!u) return `<p class="muted">No Udyam registrations matched to this area.</p>`;
  const y = o.udyam_years || {}, ny = n.udyam_years || {};
  const yrs = Object.keys(y).sort();
  const mom = (yy) => (yy["2022-23"] >= 50 && yy["2025-26"] != null ? yy["2025-26"] / yy["2022-23"] : null);
  return [
    statRow("l-msme", "🏭", "MSMEs registered", u.total, null, int, null),
    statRow("l-msme", "📊", "per 1,000 people", u.per_1000, nu.per_1000, f1, true),
    statRow("l-growth", "🌱", `New in FY${yrs.at(-1) || "2025-26"}`, u.new, null, int, null),
    statRow("l-growth", "📈", "Momentum (FY26 ÷ FY23)", mom(y), mom(ny), f2, true),
    mixBar([{ label: "Manufacturing", value: u.manufacturing, color: "#d9823b" },
      { label: "Services", value: u.services, color: "#4fa3e0" }, { label: "Trading", value: u.trading, color: "#3d9a92" }]),
    mixBar([{ label: "Micro", value: u.micro, color: "#c9a45c" }, { label: "Small", value: u.small, color: "#8a6bbf" },
      { label: "Medium", value: u.medium, color: "#d9534f" }]),
  ].join("");
}

// Informal enterprises (ASUSE 2025): the MSMEs outside the registers as well as in them.
export function informal(o, n) {
  const a = o.asuse, na = n.asuse || {};
  if (!a) return `<p class="muted">No ASUSE district estimate for this area (Delhi, Chandigarh and Lakshadweep have none).</p>`;
  return [
    statRow(null, "🛖", "Establishments", a.establishments, null, int, null),
    statRow(null, "📊", "per 1,000 people", a.per_1000, na.per_1000, f1, null),
    statRow(null, "👷", "Workers per establishment", a.workers_per_firm, na.workers_per_firm, f2, true),
    statRow("l-income", "💰", "GVA per worker / yr", a.gva_per_worker, na.gva_per_worker, money, true),
    statRow("l-income", "💵", "Wage per hired worker / yr", a.wage, na.wage, money, true),
    statRow(null, "🤝", "Hire workers", a.hiring, na.hiring, p0, true),
    statRow(null, "📝", "Registered (any act)", a.registered, na.registered, p0, true),
    statRow("l-women", "👩‍🏭", "Women workers", a.female_workers, na.female_workers, p0, true),
    statRow("l-women-owned", "👩‍💼", "Women-owned", a.female_owned, na.female_owned, p0, true),
  ].join("");
}

const GI_COLOR = { textile: "#d65d8a", craft: "#c98a3c", food: "#e07a3c", manufactured: "#7fa7c9" };
const GI_ICON = { textile: "r-gi_textile", craft: "r-gi_craft", food: "r-gi_food", manufactured: "r-gi_manufactured" };
const GI_EMOJI = { textile: "🧶", craft: "🏺", food: "🍬", manufactured: "🧴" };

// Clusters & crafts: household-industry artisans, SFURTI clusters, GI products. `limit` caps the listed names.
export function crafts(o, n, limit = 8) {
  const art = o.artisans, nart = n.artisans || {};
  const parts = [];
  if (art) {
    parts.push(statRow("l-artisans", "🧵", "Household-industry artisans", art.workers, null, int, null));
    parts.push(statRow("l-artisans", "📊", "share of workers (2011)", art.share, nart.share, (x) => pct(x, 1), null));
  }
  const cl = o.clusters;
  if (cl) {
    parts.push(statRow("r-cluster", "🛖", "SFURTI clusters", cl.count, null, int, null));
    parts.push(statRow("r-cluster", "👐", "artisans in them", cl.artisans, null, int, null));
    if (cl.grant_inr) parts.push(statRow("r-cluster", "🏛️", "central grant", cl.grant_inr, null, money, null));
  }
  const list = (o.cluster_list || []).slice(0, limit);
  if (list.length) {
    parts.push(`<div class="sub-h">Clusters</div><ul class="cp-list">${list.map((c) =>
      `<li>${icon("r-cluster", "🛖", { size: 13 })}<span>${esc(c.name)}</span><span class="muted">${esc(c.sector || "")}${c.artisans ? ` · ${int(c.artisans)} artisans` : ""}</span></li>`).join("")}</ul>`);
    if ((o.cluster_list || []).length > limit) parts.push(`<p class="muted">+${o.cluster_list.length - limit} more clusters</p>`);
  }
  const gis = o.gi_list || [];
  if (gis.length) {
    parts.push(`<div class="sub-h">GI products (${gis.length})</div><ul class="cp-list">${gis.slice(0, limit).map((g) =>
      `<li><span style="color:${GI_COLOR[g.kind] || "#c9a45c"}">${icon(GI_ICON[g.kind], GI_EMOJI[g.kind] || "•", { size: 13 })}</span><span>${esc(g.name)}</span></li>`).join("")}</ul>`);
    if (gis.length > limit) parts.push(`<p class="muted">+${gis.length - limit} more GI products</p>`);
  }
  return parts.length ? parts.join("") : `<p class="muted">No artisan clusters or GI products recorded here.</p>`;
}

// Manufacturing. MSME-only first: the Udyam register's manufacturing MSMEs by industry family and NIC 5-digit
// activity, and the Udyam-to-date counts; for states, the May 2021 cohort (jobs per unit, women-owned). Then Census
// 2011 B-18 as a labelled 2011 comparison (all manufacturing workers), informal manufacturing (states) and MSE-CDP
// facility centres.
const famBars = (rows, total, fam, unit) => {
  const max = Math.max(1, ...rows.map((f) => f[1]));
  return rows.map(([id, w, lq]) => {
    const f = fam[id] || { name: id, color: "#c9a45c" };
    const hi = lq != null && lq >= 1.5;
    return `<div class="ind" title="${esc(f.name)}: ${int(w)} ${unit} (${pct(w / total, 1)}${lq != null ? `; ${lq.toFixed(2)}× India's share` : ""})">
      <span aria-hidden="true" style="color:${esc(f.color)}">■</span><span>${esc(f.name)}${lq != null ? ` <span class="lq ${hi ? "hi" : lq <= 0.6 ? "lo" : ""}">×${lq.toFixed(1)}</span>` : ""}</span>
      <span class="n">${compact(w)} · ${pct(w / total, 0)}</span>
      <div class="bar"><i style="width:${(w / max) * 100}%;background:${esc(f.color)}"></i></div></div>`;
  }).join("");
};

export function manufacturing(o, nation, limit = 5) {
  const nn = nation.nation || {};
  const fam = Object.fromEntries((nation.mfg_families || []).map((f) => [f.id, f]));
  const names5 = nation.nic5_names || {}, names = nation.nic_names || {};
  const parts = [];
  const mk = o.makers, nmk = nn.makers || {};
  if (mk) {
    parts.push(statRow("i-manufacturing", "🏭", "Manufacturing MSMEs (Udyam)", mk.units, null, int, null));
    parts.push(statRow("i-manufacturing", "📊", "per 1,000 people", mk.per_1000, nmk.per_1000, (x) => (x == null ? "–" : x.toFixed(1)), true));
    parts.push(statRow("i-manufacturing", "🧮", "share of its MSMEs", mk.share, nmk.share, (x) => pct(x), null));
    parts.push(`<div class="sub-h">What they make <span class="muted">×N = share vs India's</span></div>${famBars((mk.families || []).slice(0, limit), mk.units, fam, "MSMEs")}`);
    const acts = (mk.top_nic5 || []).slice(0, 4);
    if (acts.length) {
      parts.push(`<div class="sub-h">Most specialised activities</div><ul class="cp-list codes">${acts.map(([c, n, lq]) =>
        `<li><span class="code">${esc(c)}</span><span>${esc(names5[c] || names[c.slice(0, 4)] || `NIC ${c}`)}</span><span class="muted">${int(n)} MSMEs · ${lq.toFixed(1)}× India's share</span></li>`).join("")}</ul>`);
    }
    const fy = Object.entries(mk.by_fy || {}).filter(([y]) => /^\d{4}-\d{2}$/.test(y)).slice(-6);
    if (fy.length >= 2) parts.push(`<p class="muted cp-trend">Registered by year: ${fy.map(([y, v]) => `${y.slice(2)} ${compact(v)}`).join(" · ")}</p>`);
  }
  const now = o.udyam_now?.manufacturing;
  if (now) parts.push(statRow("i-manufacturing", "🗂️", "On Udyam today (all makers)", now.total, null, int, null));
  const c21 = o.makers_2021, nc21 = nn.makers_2021 || {};
  if (c21 && c21.units >= 300) {
    parts.push(`<div class="sub-h">Makers registered in May 2021 <span class="muted">one month's cohort</span></div>`);
    parts.push(statRow(null, "👷", "Jobs per unit", c21.jobs_per_unit, nc21.jobs_per_unit, (x) => x.toFixed(1), true));
    parts.push(statRow("l-women-owned", "👩‍💼", "Women-owned", c21.women_owned, nc21.women_owned, (x) => pct(x), true));
    parts.push(statRow(null, "🏗️", "Small & medium", c21.small_medium, nc21.small_medium, (x) => pct(x), null));
  }
  const m = o.manufacturing, n = nn.manufacturing || {};
  if (m) {
    parts.push(`<div class="sub-h">Census 2011 <span class="muted">all manufacturing workers, MSMEs and large factories alike</span></div>`);
    parts.push(statRow("i-manufacturing", "👷", "Manufacturing workers (2011)", m.workers, null, int, null));
    parts.push(statRow("l-women", "👩‍🏭", "Women among them", m.women_share, n.women_share, (x) => pct(x), true));
    parts.push(famBars((m.families || []).filter((f) => f[0] !== "other").slice(0, 3), m.workers, fam, "workers (2011)"));
  }
  const im = o.informal_mfg, nim = nation.informal_mfg || {};
  if (im) {
    parts.push(`<div class="sub-h">Informal manufacturing · ASUSE 2025</div>`);
    parts.push(statRow(null, "👷", "Workers", im.workers, null, int, null));
    parts.push(statRow("l-income", "💰", "GVA per worker / yr", im.gva_per_worker, nim.gva_per_worker, money, true));
    const tr = Object.entries(im.gva_trend || {}).filter(([, v]) => Number.isFinite(v));
    if (tr.length >= 2) parts.push(`<p class="muted cp-trend">GVA per worker ${tr.map(([y, v]) => `${y}: ${money(v)}`).join(" → ")}</p>`);
    parts.push(statRow("l-income", "🧾", "… in firms that hire", im.gva_per_worker_hwe, nim.gva_per_worker_hwe, money, true));
    parts.push(statRow("l-income", "🛖", "… in owner-run firms", im.gva_per_worker_oae, nim.gva_per_worker_oae, money, true));
    parts.push(statRow("l-income", "💵", "Wage per hired worker / yr", im.wage, nim.wage, money, true));
    parts.push(statRow(null, "🏗️", "Fixed assets per firm", im.fixed_assets_per_est, nim.fixed_assets_per_est, money, true));
    parts.push(statRow(null, "🏦", "Loans per firm", im.loan_per_est, nim.loan_per_est, money, null));
    parts.push(statRow(null, "🤝", "Hired workers", im.hired_share, nim.hired_share, (x) => pct(x), null));
    parts.push(statRow("l-women", "👩‍🏭", "Women workers", im.women_share, nim.women_share, (x) => pct(x), true));
  }
  const cfc = o.cfc_list || [];
  if (o.cfc) parts.push(statRow("r-cfc", "🏗️", "Cluster facility centres (MSE-CDP)", o.cfc.count, null, int, null));
  if (cfc.length) {
    parts.push(`<ul class="cp-list">${cfc.slice(0, limit).map((c) =>
      `<li>${icon("r-cfc", "🏗️", { size: 13 })}<span>${esc(c.cluster)}</span><span class="muted">${c.status === "completed" ? "completed" : "ongoing"}</span></li>`).join("")}</ul>`);
  }
  return parts.length ? parts.join("") : `<p class="muted">No manufacturing figures for this area.</p>`;
}

// The head line: MSMEs registered and informal establishments (people only as the per-1,000 denominator).
export const msmeLine = (o) => {
  const u = o.udyam?.total, a = o.asuse?.establishments;
  return `<div class="cp-pop">${icon("l-msme", "🏭", { size: 16 })} <b>${u != null ? compact(u) : "–"}</b> MSMEs on Udyam${
    a != null ? ` · ${compact(a)} informal establishments` : ""}</div>`;
};

/**
 * Fill and show the panel.
 * spec: {kind: "city"|"state", stripe, title, sub, headExtra, sections: [{title, html}], after (HTML before the foot),
 *        foot, onClose, onPedia, wire(panel)}
 */
export function showPanel(spec) {
  const panel = panelEl();
  // Motion only for new content: a re-render of the same city or state (a lens change, say) stays still.
  const subject = `${spec.kind}|${spec.title}`;
  const fresh = panel.dataset.subject !== subject;
  const wasHidden = panel.hidden;
  panel.dataset.subject = subject;
  panel.dataset.kind = spec.kind;
  panel.setAttribute("aria-label", `${spec.kind === "state" ? "State" : "City"}: ${spec.title}`);
  panel.innerHTML = `
    <div class="sheet-grip" aria-hidden="true"></div>
    <div class="cp-head">
      <div class="stripe" style="background:${spec.stripe}"></div>
      <button class="icon-btn cp-close" aria-label="Close panel (Esc)" title="Close (Esc)">${icon("close", "✕", { size: 13 })}</button>
      <div class="cp-kind">${spec.kind === "state" ? "State" : "City"}</div>
      <h2 class="cp-name">${spec.titleHtml ?? esc(spec.title)}</h2>
      ${spec.sub ? `<div class="cp-full">${spec.sub}</div>` : ""}
      ${spec.headExtra || ""}
    </div>
    ${spec.sections.filter(Boolean).map((s) => `<section class="cp-section"><h3>${s.title}</h3>${s.html}</section>`).join("")}
    ${spec.after || ""}
    <div class="cp-foot">${spec.foot || ""} <a href="#" data-pedia>Almanac ›</a></div>`;
  panel.hidden = false;
  panel.scrollTop = 0;
  panel.classList.remove("dragging-sheet");
  panel.style.transform = "";
  document.body.classList.add("panel-open");
  panel.querySelector(".cp-close").onclick = spec.onClose;
  panel.querySelector("[data-pedia]").onclick = (e) => {
    e.preventDefault();
    spec.onPedia?.();
  };
  spec.wire?.(panel);
  if (fresh) enterPanel(panel, { slide: wasHidden });
}

export function hidePanel() {
  const panel = panelEl();
  panel.hidden = true;
  panel.innerHTML = "";
  delete panel.dataset.kind;
  delete panel.dataset.subject;
  document.body.classList.remove("panel-open");
}

// Bottom-sheet swipe-down to close (mobile). Installed once.
export function installSheetSwipe(onClose) {
  const panel = panelEl();
  let start = null;
  panel.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !matchMedia("(max-width: 700px)").matches) return;
    // Only from the grip/head, or anywhere while the sheet is scrolled to the top.
    const fromHead = e.target.closest(".sheet-grip, .cp-head");
    if (!fromHead && panel.scrollTop > 0) return;
    if (e.target.closest("button, a, input")) return;
    start = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
  });
  panel.addEventListener("pointermove", (e) => {
    if (!start || e.pointerId !== start.id) return;
    start.dy = Math.max(0, e.clientY - start.y);
    if (start.dy > 6 && (start.head || panel.scrollTop <= 0)) {
      panel.classList.add("dragging-sheet");
      panel.style.transform = `translateY(${start.dy}px)`;
    }
  });
  const end = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dy = start.dy;
    start = null;
    panel.classList.remove("dragging-sheet");
    panel.style.transform = "";
    if (dy > 80) onClose();
  };
  panel.addEventListener("pointerup", end);
  panel.addEventListener("pointercancel", end);
}
