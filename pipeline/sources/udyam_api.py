"""Udyam data from the Open Government Data platform (data.gov.in) API: live district tables, the June 2021 unit
snapshot, and the full live Udyam register, all aggregated to districts.

India fork, manufacturing depth. Needs a free data.gov.in API key in the environment variable DATA_GOV_IN_API_KEY.
The key travels only in the request (the API takes it in the query string): printed lines, errors and the manifest
(hence the Almanac) carry URLs without it; see core/fetch.download_secret.

Privacy: the unit lists name enterprises and give their addresses. Requests ask only for the fields aggregated here
(`fields=`), so names and addresses are never downloaded, and only district aggregates are written to disk.

* udyam_live_districts: three tables (manufacturing, services, all MSMEs) of Udyam registrations to date in each of
  788 districts by size, updated daily. They also map LGD district codes to state and district names.
* udyam_units_2021: the platform's "List of MSME Registered Units under UDYAM - <state> - <month>" resources (445 of
  them) are all copies of one India-wide list: the 1,06,834 units registered on Udyam in May 2021 (probed: 4,426 on
  1 May, 4,590 on 15 May, none on 1 June; manufacturing and services only, as trading could register only from
  July 2021). It is the only Udyam table with each unit's employment, size, gender and social category, so it is
  kept as a one-month cohort, aggregated by district and NIC, and used for India and the states only (a district
  has about 150 of these units).
* udyam_register: every unit on the live register (4.6 crore), with its NIC 5-digit activities and registration date,
  aggregated by district, NIC and financial year. About 4,700 requests (roughly nine hours); resumable, one district
  aggregate file at a time.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections import Counter, defaultdict

from ..core import fetch
from ..core.source import Source, SourceInfo

API = "https://api.data.gov.in/resource"
LISTS = "https://api.data.gov.in/lists?format=json&filters%5Btitle%5D=udyam&limit=600"
PAGE = 10000
LIVE = {"manufacturing": "ae789703-638a-4942-b79e-17868103dec8", "services": "c3dfe7e6-0cfd-4ddb-8f79-9cb3695d9866",
        "total": "f8cd85a1-f9b8-4ff1-b195-9f75c10eb338"}
REGISTER = "8b68ae56-84cf-4728-a0a6-1be11028dea7"
MFG = {f"{d:02d}" for d in range(10, 34)}


def api_key() -> dict:
    key = os.environ.get("DATA_GOV_IN_API_KEY", "").strip()
    if not key:
        raise RuntimeError("set DATA_GOV_IN_API_KEY (a free data.gov.in API key) to fetch Udyam data from the API")
    return {"api-key": key}


def nic_codes(text: str) -> list[str]:
    """' 1) 66190; 2) 56103' → ['66190', '56103'] (the 2021 unit lists' format)."""
    return re.findall(r"\b(\d{5})\b", text or "")


def activities(text: str) -> list[tuple[str, str]]:
    """The live register's Activities field, a JSON list of {NIC5DigitId, Description} → [(code, description)]."""
    try:
        return [(str(a.get("NIC5DigitId", "")).zfill(5), (a.get("Description") or "").strip())
                for a in json.loads(text or "[]") if a.get("NIC5DigitId")]
    except (ValueError, TypeError, AttributeError):
        return [(c, "") for c in nic_codes(text)]


def activity_codes(text: str) -> list[str]:
    return [c for c, _ in activities(text)]


def fiscal_year(date: str) -> str | None:
    """'17/08/2020' → '2020-21' (Indian financial year, April–March)."""
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", date or "")
    if not m:
        return None
    month, year = int(m.group(2)), int(m.group(3))
    start = year if month >= 4 else year - 1
    return f"{start}-{str(start + 1)[2:]}"


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


def _pages(url: str, secret: dict, total_hint: int | None = None):
    """Yield the records of every page of a resource query (offset paging, PAGE records a page)."""
    offset, total = 0, total_hint
    while total is None or offset < total:
        for attempt in range(6):  # patient: this runs for hours; the platform answers 502 now and then
            try:
                d = fetch.get_json_secret(f"{url}&offset={offset}&limit={PAGE}", secret)
                if isinstance(d, dict) and d.get("status") != "error" and "records" in d:
                    break
                raise RuntimeError(f"API error at offset {offset}: {str(d.get('message') if isinstance(d, dict) else d)[:200]}")
            except Exception as exc:  # noqa: BLE001
                if attempt == 5:
                    raise
                print(f"      {exc.__class__.__name__}: {str(exc)[:120]}; waiting {30 * (attempt + 1)}s")
                time.sleep(30 * (attempt + 1))
        total = int(d.get("total") or 0)
        recs = d.get("records") or []
        yield from recs
        if not recs:
            return
        offset += len(recs)


class UdyamLiveDistricts(Source):
    info = SourceInfo(
        id="udyam_live_districts",
        title="Udyam registrations to date by district: manufacturing, services, all (data.gov.in API)",
        publisher="Ministry of MSME, via the Open Government Data Platform India (data.gov.in)",
        homepage="https://www.data.gov.in/",
        license="Government Open Data License – India",
        description="MSMEs registered on Udyam since July 2020, to the day the table was fetched, in each of 788 "
        "districts by size (micro, small, medium), for manufacturing, services and all MSMEs. Updated daily.",
        used_for=["Udyam to date by district (panels, MSME advisor)", "LGD district codes for the Udyam register"],
    )

    def fetch(self, force=False):
        key = api_key()
        for name, rid in LIVE.items():
            fetch.download_secret(self.id, f"{API}/{rid}?format=json&limit=2000", f"{name}.json", key, force=force)

    def process(self):
        rows: dict[str, dict] = {}
        updated = []
        for name in LIVE:
            d = json.loads((self.raw_dir / f"{name}.json").read_text())
            updated.append(d.get("updated_date"))
            for r in d.get("records") or []:
                code = str(r.get("lg_dt_code") or "").strip()
                if not code:
                    continue
                row = rows.setdefault(code, {"state": r.get("state_name"), "state_id": r.get("state_id"),
                                             "district": r.get("district_name")})
                row[name] = {k: int(_num(r.get(k))) for k in ("micro", "small", "medium", "total")}
        tot = sum((r.get("total") or {}).get("total", 0) for r in rows.values())
        mfg = sum((r.get("manufacturing") or {}).get("total", 0) for r in rows.values())
        print(f"    {len(rows)} districts; {tot:,} MSMEs on Udyam to date, {mfg:,} in manufacturing; updated {max(u for u in updated if u)}")
        return {"vintage": f"Udyam to date, data.gov.in tables updated {max(u for u in updated if u)[:10]}",
                "_files": [f"{n}.json" for n in LIVE], "districts": rows}


class UdyamUnits2021(Source):
    info = SourceInfo(
        id="udyam_units_2021",
        title="Udyam registrations of May 2021: one month's units with jobs, size, gender (data.gov.in API)",
        publisher="Ministry of MSME, via the Open Government Data Platform India (data.gov.in)",
        homepage="https://www.data.gov.in/",
        license="Government Open Data License – India",
        description="The 1,06,834 MSMEs registered on Udyam in May 2021 (the platform's 445 state-month lists are "
        "copies of this one list), with each unit's NIC 5-digit activities, size, employment, and the owner's gender "
        "and social category. Only district and NIC aggregates are kept; names and addresses are never requested. "
        "Used for India and the states only.",
        used_for=["Manufacturing MSMEs by industry: jobs per unit, women-owned share (India, states)"],
    )

    FIELDS = "LG_DT_Code,State,District,NIC5DigitCode,MajorActivity,EnterpriseType,TotalEmp,InvestmentCost,NetTurnover,Gender,SocialCategory"

    def _states(self, force) -> dict:
        p = fetch.download(self.id, LISTS, "lists.json", force=force)
        out = {}
        for r in json.loads(p.read_text())["records"]:
            m = re.match(r"List of MSME Registered Units under UDYAM - (.+?) - (\w+ \d{4})$", r.get("title", ""))
            if m:
                out.setdefault(m.group(1), r["index_name"])  # the monthly lists of a state are one snapshot
        return out

    def fetch(self, force=False):
        key = api_key()
        # every state-month resource is a copy of the same list: aggregate one of them
        for state, rid in sorted(self._states(force).items())[:1]:
            rel = "agg/may2021.json"
            if (self.raw_dir / rel).exists() and not force:
                continue
            url = f"{API}/{rid}?format=json&fields={self.FIELDS}"
            print(f"    ↓ {state}")
            agg = aggregate_units(_pages(url, key))
            agg["state"] = state
            dest = self.raw_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(agg))
            fetch.record_derived(self.id, rel, f"{API}/{rid}?format=json&fields={self.FIELDS}",
                                 f"{agg['units']:,} units aggregated by district and NIC on the fly")
            print(f"      {agg['units']:,} units")

    def process(self):
        files = sorted(p for p in (self.raw_dir / "agg").glob("*.json"))
        districts: dict[str, dict] = {}
        for p in files:
            agg = json.loads(p.read_text())
            for code, rec in agg["districts"].items():
                districts[code] = merge(districts.get(code), rec)
        units = sum(r["units"] for r in districts.values())
        mfg = sum(r["activity"].get("Manufacturing", [0])[0] for r in districts.values())
        print(f"    {len(files)} list, {len(districts)} districts, {units:,} units ({mfg:,} manufacturing)")
        return {"vintage": "Udyam registrations of May 2021 (data.gov.in unit list)",
                "_files": [f"agg/{p.name}" for p in files], "districts": districts}


def _blank():
    return {"units": 0, "emp": 0.0, "investment": 0.0, "turnover": 0.0, "size": Counter(), "gender": Counter(),
            "social": Counter(), "activity": defaultdict(lambda: [0, 0.0]),
            "div": defaultdict(lambda: {"units": 0, "emp": 0.0, "women": 0, "micro": 0, "small": 0, "medium": 0,
                                        "investment": 0.0, "turnover": 0.0}),
            "nic5": defaultdict(lambda: [0, 0.0])}


def aggregate_units(records) -> dict:
    """Unit records → {"units", "districts": {LG code: aggregate}} with each unit's first NIC code as its main one."""
    by = defaultdict(_blank)
    n = 0
    for r in records:
        code = str(r.get("LG_DT_Code") or "").strip()
        if not code:
            continue
        n += 1
        a = by[code]
        emp, inv, turn = _num(r.get("TotalEmp")), _num(r.get("InvestmentCost")), _num(r.get("NetTurnover"))
        size = (r.get("EnterpriseType") or "NA").strip().title()
        gender = (r.get("Gender") or "NA").strip().title()
        a["units"] += 1
        a["emp"] += emp
        a["investment"] += inv
        a["turnover"] += turn
        a["size"][size] += 1
        a["gender"][gender] += 1
        a["social"][(r.get("SocialCategory") or "NA").strip()] += 1
        act = a["activity"][(r.get("MajorActivity") or "NA").strip().title()]
        act[0] += 1
        act[1] += emp
        codes = nic_codes(r.get("NIC5DigitCode"))
        if codes:
            div = codes[0][:2]
            dv = a["div"][div]
            dv["units"] += 1
            dv["emp"] += emp
            dv["investment"] += inv
            dv["turnover"] += turn
            dv["women"] += gender == "Female"
            if size.lower() in ("micro", "small", "medium"):
                dv[size.lower()] += 1
            if div in MFG:
                c5 = a["nic5"][codes[0]]
                c5[0] += 1
                c5[1] += emp
    return {"units": n, "districts": {k: _plain(v) for k, v in by.items()}}


def _plain(a: dict) -> dict:
    return {"units": a["units"], "emp": round(a["emp"]), "investment": round(a["investment"]),
            "turnover": round(a["turnover"]), "size": dict(a["size"]), "gender": dict(a["gender"]),
            "social": dict(a["social"]), "activity": {k: [v[0], round(v[1])] for k, v in a["activity"].items()},
            "div": {k: {kk: round(vv) if isinstance(vv, float) else vv for kk, vv in v.items()} for k, v in a["div"].items()},
            "nic5": {k: [v[0], round(v[1])] for k, v in a["nic5"].items()}}


def merge(a: dict | None, b: dict) -> dict:
    """Sum two district aggregates (a district can appear in two state lists)."""
    if a is None:
        return b
    out = dict(a)
    for k in ("units", "emp", "investment", "turnover"):
        out[k] = a[k] + b[k]
    for k in ("size", "gender", "social"):
        c = Counter(a[k])
        c.update(b[k])
        out[k] = dict(c)
    out["activity"] = {k: [a["activity"].get(k, [0, 0])[0] + b["activity"].get(k, [0, 0])[0],
                           a["activity"].get(k, [0, 0])[1] + b["activity"].get(k, [0, 0])[1]]
                       for k in set(a["activity"]) | set(b["activity"])}
    out["div"] = {k: {kk: a["div"].get(k, {}).get(kk, 0) + b["div"].get(k, {}).get(kk, 0)
                      for kk in set(a["div"].get(k, {})) | set(b["div"].get(k, {}))}
                  for k in set(a["div"]) | set(b["div"])}
    out["nic5"] = {k: [a["nic5"].get(k, [0, 0])[0] + b["nic5"].get(k, [0, 0])[0],
                       a["nic5"].get(k, [0, 0])[1] + b["nic5"].get(k, [0, 0])[1]]
                   for k in set(a["nic5"]) | set(b["nic5"])}
    return out


class UdyamRegister(Source):
    info = SourceInfo(
        id="udyam_register",
        title="Udyam register: every registered MSME, aggregated by district, NIC and year (data.gov.in API)",
        publisher="Ministry of MSME, via the Open Government Data Platform India (data.gov.in)",
        homepage="https://www.data.gov.in/",
        license="Government Open Data License – India",
        description="The live list of MSMEs registered on Udyam (about 4.6 crore, updated daily) with each unit's "
        "district, registration date and NIC 5-digit activities, aggregated by district, NIC division and class, "
        "and financial year of registration. A unit's first listed activity is taken as its main one. Names and "
        "addresses are never requested.",
        used_for=["What each district's MSMEs make (NIC 2- and 5-digit)", "Registrations by year and industry"],
    )

    FIELDS = "Activities,RegistrationDate"

    def fetch(self, force=False):
        key = api_key()
        codes = sorted(json.loads((self.raw_dir.parent / "udyam_live_districts" / "total.json").read_text())["records"],
                       key=lambda r: int(_num(r.get("lg_dt_code"))))
        todo = [str(r["lg_dt_code"]) for r in codes if r.get("lg_dt_code")]
        done = 0
        for code in todo:
            rel = f"agg/{code}.json"
            if (self.raw_dir / rel).exists() and not force:
                done += 1
                continue
            url = f"{API}/{REGISTER}?format=json&fields={self.FIELDS}&filters%5BLG_DT_Code%5D={code}"
            t0 = time.time()
            agg = aggregate_register(_pages(url, key))
            dest = self.raw_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(agg))
            fetch.record_derived(self.id, rel, url, f"{agg['units']:,} units aggregated on the fly")
            done += 1
            print(f"    district {code}: {agg['units']:,} units in {time.time() - t0:.0f}s ({done}/{len(todo)})", flush=True)

    def process(self):
        files = sorted((self.raw_dir / "agg").glob("*.json"))
        districts = {p.stem: json.loads(p.read_text()) for p in files}
        units = sum(d["units"] for d in districts.values())
        mfg = sum(d["mfg_units"] for d in districts.values())
        print(f"    {len(districts)} districts aggregated; {units:,} units, {mfg:,} with a manufacturing main activity")
        return {"vintage": "Udyam register (data.gov.in), as fetched", "_files": [f"agg/{p.name}" for p in files],
                "districts": districts}


def aggregate_register(records) -> dict:
    """Register records → {"units", "mfg_units", "any_mfg", "fy": {fy: units}, "div": {div: units},
    "div_fy": {div: {fy: units}}, "nic5": {code: units} (manufacturing main activities), "no_activity"}."""
    out = {"units": 0, "mfg_units": 0, "any_mfg": 0, "no_activity": 0, "fy": Counter(), "div": Counter(),
           "div_fy": defaultdict(Counter), "nic5": Counter(), "mfg_fy": Counter()}
    names: dict[str, str] = {}  # NIC 5-digit descriptions of manufacturing main activities (official NIC-2008 text)
    for r in records:
        out["units"] += 1
        fy = fiscal_year(r.get("RegistrationDate")) or "NA"
        out["fy"][fy] += 1
        acts = activities(r.get("Activities"))
        codes = [c for c, _ in acts]
        if not codes:
            out["no_activity"] += 1
            continue
        div = codes[0][:2]
        out["div"][div] += 1
        out["div_fy"][div][fy] += 1
        if div in MFG:
            out["mfg_units"] += 1
            out["mfg_fy"][fy] += 1
            out["nic5"][codes[0]] += 1
            if codes[0] not in names and acts[0][1]:
                names[codes[0]] = acts[0][1][:160]
        if any(c[:2] in MFG for c in codes):
            out["any_mfg"] += 1
    res = {k: (dict(v) if isinstance(v, Counter) else {kk: dict(vv) for kk, vv in v.items()} if isinstance(v, defaultdict) else v)
           for k, v in out.items()}
    res["names"] = names
    return res
