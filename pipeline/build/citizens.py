"""Citizens: each city's enterprises as rows of small figures in the City View (citizens.json).

India fork of usaciv's citizens.py (ACS occupation, age, commute, education, origin). India × MSME: every row is a
count of MSMEs, each a share of a whole that sums exactly to its figures (largest-remainder rounding, as upstream):

* activity (Udyam FY2021-22 to FY2025-26): manufacturing, services, trading (size is not a row: about 99% of
  registrations are micro, so a row of figures would be all micro);
* informal establishments (ASUSE 2025): run by the owner alone, or hiring workers;
* informal establishments (ASUSE 2025): registered under some act or authority, or not;
* proprietors of informal establishments (ASUSE 2025): women, men.

Specialists (the up/down chevrons and the "great person" call-out) are categories at ≥ 1.5× or ≤ 0.67× India's
share, skipping categories under 1% both here and nationally, as upstream.
"""

from __future__ import annotations

import json

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from .economy import add, blank, national_acc

REQUIRES = ["_districts", "cities.json", "udyam_districts", "asuse_districts"]
PRODUCES = ["citizens.json"]

FIGURES = {"enterprise": 20, "informal": 10, "registered": 10, "owners": 10}
ROWS = {
    "enterprise": "MSMEs registered on Udyam by activity, FY2021-22 to FY2025-26",
    "informal": "Informal non-farm establishments: run by the owner alone, or hiring workers (ASUSE 2025)",
    "registered": "Informal non-farm establishments registered under some act or authority, or not (ASUSE 2025)",
    "owners": "Proprietary informal establishments by the owner's sex (ASUSE 2025)",
}
GROUPS = {
    "enterprise": [
        {"key": "manufacturing", "label": "Manufacturing", "icon": "c-builder", "lines": "Udyam: manufacturing"},
        {"key": "services", "label": "Services", "icon": "c-service", "lines": "Udyam: services"},
        {"key": "trading", "label": "Trading", "icon": "c-clerk", "lines": "Udyam: trading"},
    ],
    "informal": [
        {"key": "own_account", "label": "Run by the owner (and family) alone", "icon": "c-home", "lines": "ASUSE: establishments × (1 − share hiring)"},
        {"key": "hiring", "label": "Hiring workers", "icon": "c-executive", "lines": "ASUSE: establishments × share hiring"},
    ],
    "registered": [
        {"key": "registered", "label": "Registered (Udyam, GST, shops act …)", "icon": "c-clerk", "lines": "ASUSE: establishments × share registered"},
        {"key": "unregistered", "label": "Not registered anywhere", "icon": "c-home", "lines": "ASUSE: establishments × (1 − share registered)"},
    ],
    "owners": [
        {"key": "women", "label": "Owned by a woman", "icon": "c-healer", "lines": "ASUSE: proprietary × share women-owned"},
        {"key": "men", "label": "Owned by a man", "icon": "c-local", "lines": "ASUSE: proprietary × (1 − share women-owned)"},
    ],
}
RULE = {"specialist_high": 1.5, "specialist_low": 0.67, "min_share": 0.01, "max_high": 4, "max_low": 2,
        "text": "A category is a speciality when its share is at least 1.5× India's (up to 4) or at most 0.67× (up to "
        "2); categories under 1% both here and nationally are skipped."}


def largest_remainder(counts: dict, keys: list, n: int) -> dict | None:
    tot = sum(counts.get(k) or 0 for k in keys)
    if tot <= 0:
        return None
    raw = [(counts.get(k) or 0) / tot * n for k in keys]
    out = [int(v) for v in raw]
    order = sorted(range(len(keys)), key=lambda j: (-(raw[j] - out[j]), j))
    for j in order[: n - sum(out)]:
        out[j] += 1
    return dict(zip(keys, out))


def row_of(rid: str, counts: dict | None) -> dict | None:
    keys = [g["key"] for g in GROUPS[rid]]
    if not counts or any(counts.get(k) is None for k in keys):
        return None
    tot = sum(counts[k] for k in keys)
    if tot <= 0:
        return None
    return {"total": round(tot), "counts": {k: round(counts[k]) for k in keys},
            "shares": {k: round(counts[k] / tot, 3) for k in keys},
            "figures": largest_remainder(counts, keys, FIGURES[rid]), "_raw": {k: counts[k] / tot for k in keys}}


def counts_of(acc: dict) -> dict:
    u, a = acc.get("udyam"), acc.get("asuse")
    have = lambda *ks: a and all(a.get(k) is not None for k in ks)  # noqa: E731
    return {
        "enterprise": {k: u.get(k) for k in ("manufacturing", "services", "trading")} if u else None,
        "informal": ({"hiring": a["hiring_est"], "own_account": a["establishments"] - a["hiring_est"]}
                     if have("hiring_est", "establishments") else None),
        "registered": ({"registered": a["registered_est"], "unregistered": a["establishments"] - a["registered_est"]}
                       if have("registered_est", "establishments") else None),
        "owners": ({"women": a["female_owned_est"], "men": a["proprietary_est"] - a["female_owned_est"]}
                   if have("female_owned_est", "proprietary_est") else None),
    }


def specialists(row: dict, nat: dict) -> list:
    hi, lo = [], []
    for rid in FIGURES:
        r, n = row.get(rid), nat.get(rid)
        if not r or not n:
            continue
        for k, s in r["_raw"].items():
            ns = n["_raw"].get(k)
            if not ns or (s < RULE["min_share"] and ns < RULE["min_share"]):
                continue
            ratio = s / ns
            item = {"row": rid, "key": k, "share": round(s, 3), "national": round(ns, 3), "ratio": round(ratio, 2)}
            if ratio >= RULE["specialist_high"]:
                hi.append(item)
            elif ratio <= RULE["specialist_low"]:
                lo.append(item)
    hi.sort(key=lambda x: -x["ratio"])
    lo.sort(key=lambda x: x["ratio"])
    return hi[: RULE["max_high"]] + lo[: RULE["max_low"]]


def finish(row: dict) -> dict:
    return {k: ({kk: vv for kk, vv in v.items() if kk != "_raw"} if isinstance(v, dict) and "_raw" in v else v)
            for k, v in row.items()}


def build() -> None:
    dd = {d["geoid"]: d for d in load_interim("_districts")["districts"]}
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    nat = {rid: row_of(rid, cnt) for rid, cnt in counts_of(national_acc()).items()}
    out = {}
    for c in cities:
        acc = blank()
        for g in c.get("counties", []):
            if g in dd:
                add(acc, dd[g])
        row = {rid: row_of(rid, cnt) for rid, cnt in counts_of(acc).items()}
        row["specialists"] = specialists(row, nat)
        row["reliable"] = True
        out[c["id"]] = finish(row) if any(row[r] for r in FIGURES) else None
    write_web("citizens.json", {
        "version": 1, "vintage": "Udyam FY2021-22 to FY2025-26; ASUSE 2025", "year": 2025,
        "sources": ["udyam_districts", "asuse_districts"], "figures": FIGURES, "rows": ROWS,
        "groups": GROUPS, "rule": RULE, "national": finish({**nat, "specialists": []}), "cities": out,
    })
    sp = sum(len(v["specialists"]) for v in out.values() if v)
    print(f"    {len(out)} cities; {sp} specialists; national activity mix {nat['enterprise']['figures']}")
