"""ASUSE (NSO): informal manufacturing by state, and by manufacturing division for India, via the MoSPI eSankhyiki API.

India fork, manufacturing depth. The Annual Survey of Unincorporated Sector Enterprises covers non-farm
proprietary and partnership establishments: nearly all micro enterprises (India 2025: 2.14 crore micro, 5,294 small,
9 medium manufacturing establishments). The public API (https://api.mospi.gov.in, documented at
/layout/swagger_user_asuse.yaml, no key) serves its tables. This source keeps manufacturing ("broad activity
category" 1), rural + urban combined, for each state: workers (by sex, owners vs hired, formal vs informal hired),
GVA per worker and per establishment, emoluments per hired worker, fixed assets and loans per establishment, and
GVA per worker for each survey year; and for India the key characteristics of each manufacturing division.
"""

from __future__ import annotations

import json

from ..core.source import Source, SourceInfo
from .india_boundaries import state_row

API = "https://api.mospi.gov.in/api/asuse/getAsuseRecords"
LATEST = "2025"
YEARS = ["2021-22", "2022-23", "2023-24", "2025"]
MFG, COMBINED = 1, 3  # broad_activity_category_code, sector_code
# indicator codes (the order of the API's indicator list): 29 workers by type, 31 emoluments per hired worker,
# 33 GVA per worker, 35 GVA per establishment, 37 fixed assets and loans per establishment (all by state); 28 workers
# and 32 GVA per worker by activity category (India; fetched without the activity filter). Indicator 39 ("key
# characteristics by number of workers") is not used: its activity labels do not match its rows (they run down a
# worker-size ladder).
LATEST_ONLY = [29, 31, 35, 37]
BY_ACTIVITY = [28, 32]
DIVISION = [("Cotton Ginning", "01"), ("Food Products", "10"), ("Beverages", "11"), ("Tobacco", "12"),
            ("Manufacture of Textiles", "13"), ("Wearing Apparel", "14"), ("Leather", "15"), ("Wood and Products", "16"),
            ("Paper", "17"), ("Printing", "18"), ("Coke", "19"), ("Chemicals and Chemical", "20"), ("Pharmaceutical", "21"),
            ("Rubber", "22"), ("Non-metallic", "23"), ("Basic Metals", "24"), ("Fabricated Metal", "25"),
            ("Computer, Electronic", "26"), ("Electrical Equipment", "27"), ("Machinery and Equipment", "28"),
            ("Motor Vehicles", "29"), ("Other Transport", "30"), ("Furniture", "31"), ("Other Manufacturing", "32"),
            ("Repair and Installation", "33")]


def division_of(name: str) -> str | None:
    """NIC division of a manufacturing activity category ("Manufacture of …", "Other Manufacturing", "Printing …",
    "Cotton Ginning …", "Repair and Installation of Machinery …"); None for trade and services ("Maintenance and
    Repair of Motor Vehicles" is a service)."""
    n = (name or "").lower()
    if not n.startswith(("manufacture of", "other manufacturing", "printing", "cotton ginning", "repair and installation")):
        return None
    return next((code for key, code in DIVISION if key.lower() in n), None)


def _v(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


class AsuseStates(Source):
    info = SourceInfo(
        id="asuse_states",
        title="ASUSE: informal manufacturing by state and by division (MoSPI API)",
        publisher="National Statistics Office, MoSPI (eSankhyiki API)",
        homepage="https://esankhyiki.mospi.gov.in/",
        license="Government of India",
        description="Annual Survey of Unincorporated Sector Enterprises, manufacturing only, rural and urban "
        "combined: workers by sex and type, GVA per worker and per establishment, emoluments per hired worker, fixed "
        "assets and loans per establishment for each state (2025), GVA per worker for 2021-22 to 2025, and India's "
        "key characteristics for each manufacturing division. Survey estimates.",
        used_for=["State panel: informal manufacturing", "Manufacturing advisor"],
    )

    def _path(self, code, year, page):
        return f"i{code}_{year}_p{page}.json"

    def _get(self, code, year, force, activity=True):
        page = 1
        while True:
            act = f"&broad_activity_category_code={MFG}" if activity else ""
            url = (f"{API}?indicator_code={code}&frequency_code=1&year={year}{act}"
                   f"&sector_code={COMBINED}&Format=JSON&limit=200&page={page}")
            p = self.download(url, self._path(code, year, page), force=force)
            meta = json.loads(p.read_text()).get("meta_data") or {}
            if page >= (meta.get("totalPages") or 1):
                return
            page += 1

    def fetch(self, force=False):
        for y in YEARS:
            self._get(33, y, force)
        for code in LATEST_ONLY:
            self._get(code, LATEST, force)
        for code in BY_ACTIVITY:
            self._get(code, LATEST, force, activity=False)

    def _rows(self, code, year):
        out, page = [], 1
        while (p := self.raw_dir / self._path(code, year, page)).exists():
            out += json.loads(p.read_text()).get("data") or []
            page += 1
        return out

    def process(self):
        states: dict[str, dict] = {}
        files = sorted(p.name for p in self.raw_dir.glob("i*_p*.json"))

        def st(name):
            if name == "All India":
                return "IN"
            row = state_row(name)
            return row[0] if row else None

        def put(name, key, val):
            ab = st(name)
            if ab and val is not None:
                states.setdefault(ab, {})[key] = val

        for y in YEARS:
            for r in self._rows(33, y):
                if r.get("establishment_type", "").startswith("All"):
                    ab = st(r["state/UT"])
                    if ab:
                        states.setdefault(ab, {}).setdefault("gva_trend", {})[y] = _v(r["value"])
        for r in self._rows(33, LATEST):
            et = r.get("establishment_type", "")
            key = {"All": "gva_per_worker", "Hired": "gva_per_worker_hwe", "Own": "gva_per_worker_oae"}.get(et.split()[0])
            put(r["state/UT"], key, _v(r["value"]))
        for r in self._rows(35, LATEST):
            if r.get("establishment_type", "").startswith("All"):
                put(r["state/UT"], "gva_per_est", _v(r["value"]))
        hired = {}
        for r in self._rows(31, LATEST):
            if r.get("hired_worker") == "All" and r.get("sub_indicator", "").startswith("Annual Emoluments"):
                put(r["state/UT"], "wage", _v(r["value"]))
            if r.get("sub_indicator", "").startswith("Estimated Number"):
                hired.setdefault(r["state/UT"], {})[r.get("hired_worker")] = _v(r["value"])
        for name, h in hired.items():
            if h.get("All"):
                put(name, "formal_hired_share", round((h.get("Formal") or 0) / h["All"], 4))
        work = {}
        for r in self._rows(29, LATEST):
            if r.get("establishment_type", "").startswith("All"):
                work.setdefault(r["state/UT"], {})[(r.get("gender"), r.get("type_of_worker"))] = _v(r["value"])
        for name, w in work.items():
            tot = w.get(("All", "Total"))
            if not tot:
                continue
            put(name, "workers", round(tot))
            put(name, "women_share", round((w.get(("Female", "Total")) or 0) / tot, 4))
            hired_w = (w.get(("All", "Formal Hired Workers")) or 0) + (w.get(("All", "Informal Hired Workers")) or 0)
            put(name, "hired_share", round(hired_w / tot, 4))
        for r in self._rows(37, LATEST):
            if not r.get("establishment_type", "").startswith("All"):
                continue
            sub, fa = r.get("sub_indicator", ""), r.get("fixed_assets")
            if sub.startswith("Market Value (Rs.) of Fixed Assets") and fa in ("All", None):
                put(r["state/UT"], "fixed_assets_per_est", _v(r["value"]))
            elif sub.startswith("Outstan"):
                put(r["state/UT"], "loan_per_est", _v(r["value"]))
        divisions: dict[str, dict] = {}
        for r in self._rows(32, LATEST):
            div = division_of(r.get("activity_category"))
            if div:
                key = {"All": "gva_per_worker", "Hired": "gva_per_worker_hwe", "Own": "gva_per_worker_oae"}.get(
                    r.get("establishment_type", "").split()[0])
                divisions.setdefault(div, {"name": r["activity_category"]})[key] = _v(r["value"])
        dw = {}
        for r in self._rows(28, LATEST):
            div = division_of(r.get("activity_category"))
            if div and r.get("type_of_worker") == "Total" and r.get("establishment_type", "").startswith("All"):
                dw.setdefault(div, {})[r.get("gender")] = _v(r["value"])
        for div, g in dw.items():
            tot = g.get("All") or ((g.get("Male") or 0) + (g.get("Female") or 0)) or None
            if tot:
                d = divisions.setdefault(div, {})
                d["workers"] = round(tot)
                d["women_share"] = round((g.get("Female") or 0) / tot, 4)
        nat = states.pop("IN", {})
        print(f"    {len(states)} states with informal manufacturing figures; India GVA/worker {nat.get('gva_per_worker')}, "
              f"workers {nat.get('workers')}; {len(divisions)} manufacturing activity categories")
        return {"vintage": f"ASUSE {LATEST} (and GVA per worker 2021-22 to {LATEST}), MoSPI eSankhyiki API",
                "_files": files, "states": states, "national": nat, "divisions": divisions}
