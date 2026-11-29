// Micro-animations (India × MSME). Each one is short, runs once per action, never loops and never blocks input:
// it only changes how an element or a frame looks while the app keeps responding. All of them are off when the
// device asks for reduced motion. The map-canvas effects (opening reveal, lens cross-fade, resource pop-in, click
// ripple, banner lift) live in main.js and render/banners.js and use the easing helpers here.

const mq = (() => {
  try { return matchMedia("(prefers-reduced-motion: reduce)"); } catch { return { matches: false }; }
})();
export const reduced = () => mq.matches;

export const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
export const easeOut = (t) => 1 - (1 - t) ** 3;
export const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
export function easeOutBack(t) {
  const c1 = 1.5, c3 = c1 + 1;
  return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2;
}

/** Add `cls` for one run of its CSS animation, then take it off, so a later re-render doesn't replay it. */
export function flash(el, cls, ms = 1200) {
  if (!el || reduced()) return;
  el.classList.remove(cls);
  void el.offsetWidth; // restart the animation if it is already running
  el.classList.add(cls);
  const key = `__m_${cls}`;
  clearTimeout(el[key]);
  el[key] = setTimeout(() => el.classList.remove(cls), ms);
}

// "99,807", "₹4,446 Cr", "2.40", "8.5%", "1.9L", "4.5 Cr": a prefix, one number, and a suffix.
const NUM = /^(\D*?)(\d[\d,]*(?:\.\d+)?)(.*)$/s;

/**
 * Count the number in each element up from zero to the value it shows, keeping its prefix, suffix, decimals and
 * en-IN digit grouping, and ending on the exact original text. Only leaf elements (text only) take part.
 */
export function countUp(els, { ms = 700, stagger = 0 } = {}) {
  if (reduced()) return;
  const jobs = [];
  for (const el of els) {
    if (!el || el.children.length) continue;
    const text = el.textContent;
    const m = NUM.exec(text);
    if (!m) continue;
    const v = Number(m[2].replace(/,/g, ""));
    if (!Number.isFinite(v) || v === 0) continue;
    const dec = (m[2].split(".")[1] || "").length;
    jobs.push({ el, text, pre: m[1], suf: m[3], v, dec, grouped: m[2].includes(","), delay: jobs.length * stagger });
  }
  if (!jobs.length) return;
  const fmt = (j, x) => j.pre + (j.grouped
    ? x.toLocaleString("en-IN", { minimumFractionDigits: j.dec, maximumFractionDigits: j.dec })
    : x.toFixed(j.dec)) + j.suf;
  for (const j of jobs) j.el.textContent = fmt(j, 0);
  let t0 = null;
  const step = (now) => {
    if (t0 == null) t0 = now;
    let live = false;
    for (const j of jobs) {
      if (j.done) continue;
      const p = clamp01((now - t0 - j.delay) / ms);
      if (p >= 1 || !j.el.isConnected) {
        j.el.textContent = j.text;
        j.done = true;
      } else {
        j.el.textContent = fmt(j, j.v * easeOut(p));
        live = true;
      }
    }
    if (live) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// Bars that grow from zero when a panel, report or advisor opens (CSS: .m-grow in style.css).
const BAR_SEL = ".ind .bar i, .yr-track i, .adv-bar .tr i, .tbar, .mix-bar, .adv-share-bar, .adv-srow .st, .lp-ramp, svg .bin rect.bar";

/** Grow the bars in `root` (and stagger them a little) for one run. */
export function grow(root, ms = 1400) {
  if (!root || reduced()) return;
  root.querySelectorAll(BAR_SEL).forEach((b, i) => b.style.setProperty("--bi", Math.min(i, 14)));
  flash(root, "m-grow", ms);
}

/** A city or state panel with new content: slide in (when it was closed), sections fade up one after another,
 *  numbers count up and bars grow. */
export function enterPanel(panel, { slide = false } = {}) {
  if (!panel || reduced()) return;
  panel.querySelectorAll(":scope > .cp-head, :scope > .cp-section, :scope > .cp-foot")
    .forEach((el, i) => el.style.setProperty("--i", Math.min(i, 8)));
  flash(panel, "m-stagger", 1400);
  if (slide) flash(panel, "m-enter", 700);
  grow(panel);
  countUp(panel.querySelectorAll(".cp-pop b, .yield-tile .val, .stat-row > span:last-child > b"), { ms: 650 });
}
