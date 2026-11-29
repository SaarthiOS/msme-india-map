// The legal disclaimer: a modal opened from the top bar (#btn-legal). Plain text, no data: it states where the
// information comes from, that it is presented in good faith, and the usual no-advice,
// no-warranty and no-liability terms. Keep the source list in step with web/data/sources.json (the Almanac).
import { icon } from "../ui/icon.js";

const UPDATED = "29 November 2026";

const SECTIONS = [
  ["About this map", `<p><b>India × MSME</b> is an independent, informational visualisation of publicly available data on
    India's micro, small and medium enterprises, made and maintained by SaarthiOS
    (<a href="https://saarthios.com" target="_blank" rel="noopener">saarthios.com</a>; "the builder"). The map is <b>not an official
    publication</b> of the Government of India, of any State or Union Territory government, or of any ministry,
    department, agency or statutory body, and it is not endorsed by, sponsored by or affiliated with any of them,
    including the Ministry of Micro, Small and Medium Enterprises and the Ministry of Statistics and Programme
    Implementation.</p>`],
  ["Sources of information", `<p>All information on this map is taken from publicly available sources, chiefly:</p>
    <ul>
      <li>open data published by the Government of India under the Government Open Data License – India and the
        National Data Sharing and Accessibility Policy (data.gov.in, and MoSPI's eSankhyiki portal);</li>
      <li>replies to questions in Parliament, dashboards and scheme lists of the Ministry of MSME, the One District One
        Product list (DPIIT) and the register of the Geographical Indications Registry;</li>
      <li>the Census of India 2011 and the National Statistics Office's Annual Survey of Unincorporated Sector
        Enterprises (ASUSE) 2025;</li>
      <li>open geographic data: Natural Earth and NOAA ETOPO (public domain), NASA MODIS land cover, GeoNames
        (CC BY 4.0), and DataMeet and geoBoundaries boundaries (CC BY 2.5 IN, ODbL 1.0).</li>
    </ul>
    <p>The <b>Almanac</b> credits every dataset with its publisher, date and licence. Each dataset remains subject to
    its publisher's licence, and names, marks and geographical indications belong to their respective owners.</p>`],
  ["Accuracy: good faith, best of knowledge", `<p>The information has been compiled, processed and presented in good
    faith, to the best of the builder's knowledge and with the sole intent of representing the published data
    accurately. To show it on one map, the data is matched to districts, aggregated, classified (for example, products
    to industry codes) and drawn on hexagonal cells, and different sources describe different years. Figures here may
    therefore differ from official releases and do not replace them: <b>where they differ, the official publication
    prevails</b>. No representation or warranty is made that the information is accurate, complete or up to date.</p>`],
  ["Not advice", `<p>The map is provided for general information, research and education. It is not financial,
    investment, legal, tax, policy or business advice and should not be the sole basis for any decision. Please verify
    any figure with its original source before relying on it.</p>`],
  ["No warranty, no liability", `<p>The map and its contents are provided "as is" and "as available", without
    warranties of any kind, express or implied, including warranties of accuracy, completeness, fitness for a particular
    purpose and non-infringement. To the fullest extent permitted by law, the builder shall not be liable for any loss
    or damage, whether direct, indirect, incidental, special or consequential, arising from the use of or reliance on
    this map or its contents, or from any error or omission in them.</p>`],
  ["Enterprises and your privacy", `<p>The map shows counts and aggregates only. No individual enterprise, owner or
    person is named or can be identified, and no names, addresses or contact details from the Udyam register are used.
    This page sets no cookies, runs no analytics or advertising and collects no personal data; it keeps only your view
    preferences (such as recently used lenses) in your own browser's storage, which you can clear at any time.</p>`],
  ["Corrections", `<p>If you find an error, an omission or anything that appears misrepresented, please tell the
    builder through <a href="https://saarthios.com" target="_blank" rel="noopener">saarthios.com</a>, with the source
    where possible. It will be reviewed and corrected promptly.</p>`],
  ["Software", `<p>The software is open source under the MIT License
    (<a href="https://github.com/SaarthiOS/msme-india-map" target="_blank" rel="noopener">github.com/SaarthiOS/msme-india-map</a>) and is forked from
    <a href="https://karpathy.ai/usaciv/" target="_blank" rel="noopener">usaciv</a> by Andrej Karpathy. The MIT License
    covers the code only; the data remain under their publishers' licences.</p>`],
  ["Changes and governing law", `<p>This disclaimer may be updated without notice; the version shown here applies. It
    is governed by the laws of India. By using this map you accept this disclaimer.</p>`],
];

export function initLegal() {
  const modal = document.getElementById("legal");
  if (!modal) return { open() {}, close() {}, toggle() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".legal-card");
  let restore = null;
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="Close the disclaimer">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="legal-title">${icon("legal", "⚖", { size: 22 })}<span>Legal disclaimer</span></h2>
    <p class="legal-lead">Please read this before relying on anything shown on this map.</p>
    ${SECTIONS.map(([h, body]) => `<section><h3>${h}</h3>${body}</section>`).join("")}
    <p class="help-foot">Last updated ${UPDATED}.</p>`;

  const focusables = () => [...card.querySelectorAll("button, a[href]")];
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = focusables();
    const i = f.indexOf(document.activeElement);
    const next = e.shiftKey ? (i <= 0 ? f.length - 1 : i - 1) : (i < 0 || i === f.length - 1 ? 0 : i + 1);
    e.preventDefault(); // keep focus inside the dialog
    f[next]?.focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.scrollTop = 0;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
