// India fork: the Indian numbering system (thousand K, lakh L = 1e5, crore Cr = 1e7, lakh crore L Cr = 1e12),
// rupees and en-IN digit grouping (12,34,567). Upstream used K/M/B/T, "$" and en-US. Every module formats money
// through `money`/`rupees` and counts through `compact`, so the currency lives in one place.
export const LOCALE = "en-IN";
export const CURRENCY = "₹";
export const isMoneyUnit = (u) => u === "inr" || u === "usd" || u === "money";

// [size, suffix, digits(a) → decimals, the value (in units) at which the next suffix takes over]
const STEPS = [
  [1e12, " L Cr", (q) => (q >= 100 ? 0 : q >= 10 ? 1 : 2), Infinity],
  [1e7, " Cr", (q) => (q >= 100 ? 0 : 1), 1e5],
  [1e5, "L", (q) => (q >= 10 ? 0 : 1), 100],
  [1e3, "K", (q) => (q >= 10 ? 0 : 1), 100],
];

/** 1.2K, 45L, 3.4 Cr, 12,345 Cr, 3.31 L Cr. A value that would round up to the next unit's threshold moves up. */
export function compact(n) {
  if (n == null || Number.isNaN(n)) return "–";
  const a = Math.abs(n);
  for (let k = 0; k < STEPS.length; k++) {
    const [size, suf, dig, next] = STEPS[k];
    if (a < size) continue;
    const q = a / size, d = dig(q);
    const r = Number((n / size).toFixed(d));
    if (Math.abs(r) >= next && k > 0) return compact(Math.sign(n) * STEPS[k - 1][0]);
    return r.toLocaleString(LOCALE, { minimumFractionDigits: 0, maximumFractionDigits: d }) + suf;
  }
  return String(Math.round(n));
}

export const money = (n) => (n == null ? "–" : CURRENCY + compact(n));
export const rupees = (n) => (n == null ? "–" : CURRENCY + Math.round(n).toLocaleString(LOCALE));
export const dollars = rupees; // upstream name, kept so forked modules keep working
export const int = (n) => (n == null ? "–" : Math.round(n).toLocaleString(LOCALE));
export const pct = (x, d = 1) => (x == null ? "–" : (x * 100).toFixed(d) + "%");

export function yieldValue(y, v) {
  return isMoneyUnit(y.unit) ? money(v) : compact(v);
}

/** Banner population: 80K, 1.2L, 45L, 2.4 Cr, 18 Cr (Indian numbering; same rules as compact). */
export const popShort = (n) => compact(n);

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
