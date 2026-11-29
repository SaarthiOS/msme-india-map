// The Almanac: what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" }; // base-map art only
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { cluster: "Clusters and facility centres", gi: "GI-tagged products" };

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;

  const pages = {
    "About this map": () => `
      ${h2("pedia", "📖", "About this map")}
      <p>This is the real India, drawn like a strategy game and seen only through its micro, small and medium enterprises
      (MSMEs): every number, lens, report and advisor is an MSME measure. Nothing is invented: every tile, city and number
      comes from public data, listed under <i>Sources</i>.</p>
      <p>The land itself (relief, land cover, rivers, highways and railways) is the base map: it gives the tiles their
      look and carries no statistics. People appear only as the denominator of "per 1,000 people" rates.</p>
      <p><b>What a district manufactures</b> comes from the live Udyam register (data.gov.in): every registered MSME's
      main NIC activity, aggregated by district. The Census 2011 table of workers by industry (B-18), which counts all
      manufacturing workers in MSMEs and large factories alike, appears only as a labelled 2011 comparison.</p>
      <h4>How it's built</h4>
      <p>India, on its official outline (Survey of India), is projected (Albers equal-area, 12° and 32°N, centred on 82.5°E)
      and cut into ${data.world.grid.cols}×${data.world.grid.rows} hexes, each ${data.world.grid.radius * 2} km corner to
      corner. Each hex belongs to the state and district under most of its seven sample points. Terrain comes from elevation
      samples inside each hex. Jammu and Kashmir and Ladakh are drawn as on India's official map of 2 November 2019:
      Leh district includes Gilgit, Gilgit Wazarat, Chilhas and the Tribal Territory, and Aksai Chin; Jammu and
      Kashmir includes the districts of Muzaffarabad and Mirpur.</p>
      <p><b>Cities</b> are districts, the unit every Indian statistic is published for: ${esc(data.nation.city_rule || "")}</p>
      <h4>Controls</h4>
      <p>Drag or arrow keys / WASD to pan · scroll, +/– or double-click to zoom · click a city or a state to open it ·
      / or ⌘K to search · L to cycle lenses · R to show or hide resources · ? for all shortcuts · Esc to close.</p>
      <p>The address bar always holds a link to what you're looking at (lens, selection and view); use <i>Share</i> to copy it
      or to download a picture.</p>
      <p class="muted">Forked from <a href="https://karpathy.ai/usaciv/" target="_blank" rel="noopener">usaciv</a> by
      Andrej Karpathy (MIT): the United States drawn the same way.</p>`,
    Yields: () => `
      ${h2("y-production", "⚙️", "Yields")}
      <p>Civilization's yields mapped onto India's MSMEs. <b>Food</b> is growth: MSMEs newly registered on Udyam in the latest
      year. <b>Production</b> and <b>Science</b> count MSMEs registered on Udyam (manufacturing and services). <b>Gold</b> is
      the gross value added of informal non-farm enterprises (ASUSE 2025), the MSME economy outside registered companies.
      <b>Culture</b> counts household-industry artisans (Census of India 2011).</p>
      <table>${data.nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}${y.key === "gold" ? " (informal GVA)" : ""}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      <h4>Reading the numbers honestly</h4>
      <p>Udyam counts <i>registrations</i>: registration is free and voluntary, so a district's count also reflects outreach
      drives. Census 2011 is the latest census, so the per-1,000 denominator and artisan counts are from 2011, carried over
      to today's districts by area. ASUSE district figures are survey estimates with standard errors often around 10–30%.</p>
      <p><b>City banners</b> show each city's MSMEs registered on Udyam (FY2021-22 to FY2025-26); the biggest MSME bases
      get their banners first.</p>`,
    States: () => `
      ${h2("terrain", "🗺️", "States")}
      <p>Click any land hex without a city to open its state or union territory. A state's numbers are the sums of its
      districts (${esc(data.nation.vintage)}), plus the live Udyam and Udyam Assist totals from the MSME Dashboard and the GI
      products named after the whole state.</p>
      <p><b>Ranks</b> ("#3 of 36") compare the 28 states and 8 union territories; 1 is the largest. Chandigarh, Puducherry
      and Lakshadweep are smaller than one hex, so they have no hexes of their own (like Washington DC in usaciv).</p>
      ${data.states ? "" : `<p class="muted">This data build has no states.json, so state panels show names and cities only.</p>`}`,
    Terrain: () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", "Terrain")}
      <p>Each hex averages the ETOPO 2022 elevation samples inside it. Relief comes from the mean elevation and roughness
      (standard deviation) of those samples; shading comes from elevation differences with neighbouring hexes, lit from the
      north-west.</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} Land cover</h4>
      ${hasCover
        ? `<p>The base colour of each hex is its dominant land-cover group: the largest group among the land samples inside it.
           Small symbols show the mix: trees scale with the forest share, and fields, reeds, shrubs and grass tufts mark farmland,
           wetland, scrub and grassland.</p>
           <table>${t.cover.filter((x) => x.id > 0).map(row).join("")}</table>`
        : `<p class="muted">This data build has no land-cover layer yet; land is coloured by elevation.</p>`}
      <h4>Relief</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>💧 Water</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <h4>Beyond the borders</h4>
      <p class="muted">Neighbouring countries are drawn under a light fog: they are shown for context and not mapped in detail.</p>
      <h4>Highways and railways</h4>
      <p class="muted">Natural Earth's generalised road and rail lines, drawn between hex centres as base-map texture
      (switch them off in the Map menu). They carry no statistics.</p>`;
    },
    Lenses: () => `
      ${h2("layers", "▤", "Lenses")}
      <p>Lenses recolour the map by one MSME measure (${esc(data.lenses.vintage)}). Each hex is sampled at 7 points and takes
      the mean of the values of the districts under them, so district borders blur by at most one hex. The artisans lens is
      built from Census 2011 counts spread over each district's hexes.</p>
      <p>The legend shows how many hexes fall at each value. Hover or drag on it to show only that range on the map.</p>
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((g) => {
        const ls = data.lenses.lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.name ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(g.name)}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${esc(l.description)}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
          <span class="muted">Scale: ${esc(l.scale)}, ${l.domain[0].toLocaleString()}–${l.domain[1].toLocaleString()} ${esc(l.unit)}${
            l.higher_is === "good" ? " · higher is better" : l.higher_is === "bad" ? " · higher is worse" : ""}${l.source ? " · " + esc(srcName(l.source)) : ""}</span></p></div></div>`).join("")}`;
      }).join("")}`,
    Resources: () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", "Resources")}<p class="muted">This data build has no resources layer.</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((t) => t.category || "other"))];
      return `
      ${h2("resources", "⛏️", "Resources")}
      <p>Resources mark India's artisan enterprises: every SFURTI traditional-industry cluster (Ministry of MSME) and the
      GI-tagged craft, handloom, food and manufactured products whose name places them in a district. A district's items
      are spread over its hexes, so a tile shows where in India they are, not the exact village. When zoomed out, a hex shows
      its highest-ranked resource; zoom in to see more. Press <b>R</b> to show or hide them.</p>
      ${cats.map((c) => `<h4>${esc(CATEGORY[c] || c)}</h4><table class="res-table">
        <tr><th></th><th>Type</th><th>What counts</th><th>Sites</th></tr>
        ${r.types.filter((t) => (t.category || "other") === c).map((t) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(t.color || "#24384f")};color:${inkOn(t.color)}">${glyph(t, 20)}</span></td>
          <td class="nm"><b>${esc(t.name)}</b>${t.unit ? `<br><span class="muted">value in ${esc(t.unit)}</span>` : ""}</td>
          <td>${esc(t.description || "")}<br><span class="muted">Source: ${esc(srcName(t.source))}</span></td>
          <td class="num">${count.get(t.id) || 0}</td></tr>`).join("")}</table>`).join("")}`;
    },
    Sources: () => `
      ${h2("pedia", "📖", "Sources")}
      ${data.sources.map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${esc(s.publisher)} · ${esc(s.license)}${s.vintage ? " · " + esc(s.vintage) : ""} ·
        <a href="${esc(s.homepage)}" target="_blank" rel="noopener">homepage</a></span></p>
        <table>${(s.files || []).map((f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${((f.bytes || 0) / 1e6).toFixed(1)} MB</td></tr>`).join("")}</table>`).join("")}`,
  };

  const show = (name) => {
    if (!pages[name]) name = "About this map";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">Almanac</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(p)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "About this map") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
