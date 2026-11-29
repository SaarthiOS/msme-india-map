import { css } from "../color.js";
import { esc } from "../format.js";
import { isCapital } from "../world.js";
import { yieldGrid, registered, informal, manufacturing, crafts, msmeLine, showPanel, hidePanel } from "./infoPanel.js";

// One line at the end of the panel, for the people who run these firms (the map's maker; no tracking on this page).
const SAARTHI_URL = "https://saarthios.com/for-msmes/?utm_source=msme-india-map&utm_medium=referral&utm_campaign=city-panel";

/**
 * ctx: {w, nation, onClose, onPedia, onState(stateIndex)}
 */
export function openCityPanel(city, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const owner = city.cell != null ? w.raw.owner[city.cell] : -1;
  const col = css(w.stateColor[owner] || [190, 190, 190]);

  // The city's states as links to their state panels.
  const states = (city.states || [])
    .map((abbr) => ({ abbr, i: w.raw.states.findIndex((s) => s.abbr === abbr) }))
    .map(({ abbr, i }) => (i >= 0 && ctx.onState
      ? `<button class="chip" data-state="${i}" title="Open ${esc(w.raw.states[i].name)}">${esc(abbr)}</button>`
      : `<span class="chip">${esc(abbr)}</span>`))
    .join("");

  showPanel({
    kind: "city",
    stripe: col,
    title: city.name,
    titleHtml: `${isCapital(city) ? `<span class="cap" title="National capital">★</span> ` : ""}${esc(city.name)}`,
    sub: `${esc(city.full || "")}${states ? `<div class="chips">${states}</div>` : ""}`,
    headExtra: msmeLine(city),
    sections: [
      { title: "Yields", html: `<div class="yield-grid">${yieldGrid(nation, city.yields)}</div>` },
      { title: "Registered MSMEs · Udyam", html: registered(city, n) },
      { title: "Informal enterprises · ASUSE 2025", html: informal(city, n) },
      { title: "Manufacturing", html: manufacturing(city, nation) },
      { title: "Clusters & crafts", html: crafts(city, n) },
    ],
    after: `<p class="cp-saarthi"><a href="${SAARTHI_URL}" target="_blank" rel="noopener">Run an MSME in ${esc(city.name)}? SaarthiOS builds AI co-workers for Tally and WhatsApp businesses →</a></p>`,
    foot: `A city here is ${city.districts?.length > 1 ? `${city.districts.length} districts` : "a district"}, named after its largest town.
      Sources: Udyam registrations FY${esc((nation.udyam_years || [])[0] || "")}–FY${esc((nation.udyam_years || []).at(-1) || "")} (Ministry of MSME);
      ASUSE 2025 (NSO); SFURTI and MSE-CDP (Ministry of MSME); GI Registry; Census 2011 (manufacturing workers by industry, table B-18,
      all manufacturing including large factories; household industry; the per-1,000 population). ×N = share vs India's.`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => ctx.onState(+b.dataset.state)));
    },
  });
}

export const closeCityPanel = hidePanel;
