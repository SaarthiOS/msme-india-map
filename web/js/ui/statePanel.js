import { css } from "../color.js";
import { esc, popShort } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, registered, informal, manufacturing, crafts, msmeLine, statRow, showPanel } from "./infoPanel.js";

/**
 * Opens the panel for state `idx` (index into world.json states / states.json).
 * ctx: {w, nation, states (states.json or null), cities, onClose, onPedia, onCity(city)}
 */
export function openStatePanel(idx, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const geo = w.raw.states[idx] || {};
  // states.json is in the same order as world.json states; fall back to matching by fips.
  let st = ctx.states?.[idx];
  if (st && geo.fips && st.fips && st.fips !== geo.fips) st = ctx.states.find((s) => s.fips === geo.fips);
  st = st || { ...geo };
  const name = st.name || geo.name || "State";
  const abbr = st.abbr || geo.abbr || "";
  const count = ctx.states?.length || w.raw.states.length;

  const cities = (ctx.cities || []).filter((c) => (c.states || []).includes(abbr)).slice(0, 8); // most MSMEs first
  const cityRows = cities.length
    ? `<div class="city-list">${cities
        .map((c) => {
          const multi = (c.states || []).length > 1 ? `<span class="muted"> · ${esc(c.states.join("–"))}</span>` : "";
          return `<button class="city-row" data-city="${esc(c.id)}" title="${esc(c.full || c.name)}">
            <span class="cr-name">${isCapital(c) ? "★ " : ""}${esc(c.name)}${multi}</span>
            <span class="cr-pop" title="MSMEs on Udyam">${popShort(c.udyam?.total)}</span><span class="cr-go" aria-hidden="true">›</span></button>`;
        })
        .join("")}</div>`
    : `<p class="muted">No district cities in this state/UT on the map (it is smaller than a hex).</p>`;

  const hasEcon = st.udyam != null || st.yields;
  showPanel({
    kind: "state",
    stripe: css(w.stateColor[idx] || [190, 190, 190]),
    title: name,
    sub: `${esc(abbr)}${geo.fips ? ` · LGD code ${esc(geo.fips)}` : ""}`,
    headExtra: hasEcon ? msmeLine(st) : "",
    sections: [
      st.yields && { title: "Yields · rank among states", html: `<div class="yield-grid">${yieldGrid(nation, st.yields, st.ranks, count)}</div>` },
      hasEcon && { title: "Registered MSMEs · Udyam", html: registered(st, n) + (st.udyam_live ? statRow("l-msme", "🏭", "On Udyam today (all years)", st.udyam_live.udyam, null, popShort, null)
        + statRow("l-msme", "🛖", "+ informal micro (Udyam Assist)", st.udyam_live.ime, null, popShort, null) : "") },
      hasEcon && { title: "Informal enterprises · ASUSE 2025", html: informal(st, n) },
      hasEcon && { title: "Manufacturing", html: manufacturing(st, nation) },
      hasEcon && { title: "Clusters & crafts", html: crafts(st, n, 12) },
      { title: "Cities with the most MSMEs", html: cityRows },
      !hasEcon && { title: "Data", html: `<p class="muted">State statistics are not in this data build (states.json is missing).</p>` },
    ],
    foot: `Sources: ${esc(nation.vintage)}; live Udyam and Udyam Assist totals: MSME Dashboard. Ranks are among the ${count} states and union territories (1 = largest).`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-city]").forEach((b) => {
        b.onclick = () => {
          const c = ctx.cities.find((x) => x.id === b.dataset.city);
          if (c) ctx.onCity(c);
        };
      });
    },
  });
}
