// Number formatting for the City View. India fork: web/js/format.js now handles the roll-over itself (a value that
// rounds up to the next unit reads "1.0L" rather than "100K"), so these are thin re-exports kept for the old imports.
import { compact as baseCompact, popShort as basePopShort, money as baseMoney, isMoneyUnit } from "../../format.js";

export const compact = (n) => baseCompact(n);
export const money = (n) => baseMoney(n);
export const yieldValue = (y, v) => (isMoneyUnit(y.unit) ? money(v) : compact(v));
export const popShort = (n) => basePopShort(n);
