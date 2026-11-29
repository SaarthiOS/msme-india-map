"""The game metaphor for India × MSME: what each yield is, and the economic profile of a city, state or the nation.

Helper (no build()). Plays the role of usaciv's yields.py. Every profile is built from one additive record
(`blank()` → `add()`), so a city (one or more districts), a state and the nation are summed the same way and the
shares and rates derived from them in `profile()` are consistent.
"""

from __future__ import annotations

YIELDS = [
    {"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Food", "color": "#7fbf3f", "unit": "enterprises",
     "description": "Growth: MSMEs newly registered on Udyam in the latest financial year, FY2025-26 (Ministry of MSME). "
     "As food grows a city in a strategy game, new registrations grow its enterprise base."},
    {"key": "production", "icon": "y-production", "emoji": "⚙️", "label": "Production", "color": "#d9823b",
     "unit": "enterprises",
     "description": "Manufacturing MSMEs: micro, small and medium manufacturing enterprises registered on Udyam in "
     "FY2021-22 to FY2025-26 (Ministry of MSME, Lok Sabha USQ 2479). Registration is voluntary, so this counts "
     "registered enterprises, not all of them."},
    {"key": "gold", "icon": "y-gold", "emoji": "💰", "label": "Gold", "color": "#f2c94c", "unit": "inr",
     "description": "Gross value added in a year by informal non-farm enterprises (market establishments run by "
     "individuals, families and partnerships), in rupees: India's MSME economy outside registered companies "
     "(NSO ASUSE 2025, district estimates). Delhi, Chandigarh and Lakshadweep have no district estimates."},
    {"key": "science", "icon": "y-science", "emoji": "🔬", "label": "Science", "color": "#4fa3e0",
     "unit": "enterprises",
     "description": "Services MSMEs: micro, small and medium service enterprises (IT, repair, transport, health, "
     "education, professional services …) registered on Udyam in FY2021-22 to FY2025-26 (Ministry of MSME)."},
    {"key": "culture", "icon": "y-culture", "emoji": "🎭", "label": "Culture", "color": "#b07ce0", "unit": "workers",
     "description": "Household-industry workers: weavers, potters, artisans and others making goods at home with "
     "family labour, main and marginal (Census of India 2011)."},
]

# India × MSME: only what MSME measures need from the Census: population (the per-1,000 denominator), workers and
# household-industry workers (artisans running household enterprises: the Culture yield).
INDUSTRIES = {"household_industry": "Household industry (artisans)"}

CENSUS_FIELDS = {  # record key → PCA columns summed
    "pop": ["TOT_P"], "workers": ["TOT_WORK_P"], "household_industry": ["MAIN_HH_P", "MARG_HH_P"],
    "household_industry_f": ["MAIN_HH_F", "MARG_HH_F"],
}
UDYAM_KEYS = ["micro", "small", "medium", "total", "manufacturing", "services", "trading"]
ASUSE_KEYS = ["establishments", "workers", "market_est", "gva", "female_workers", "hiring_est", "registered_est",
              "proprietary_est", "female_owned_est", "wage_bill_index", "sample_size"]
LATEST_FY = "2025-26"

# Manufacturing families: NIC-2008 divisions grouped into ten families for lenses, badges and districts (Census 2011
# B-18 counts all manufacturing workers, in MSMEs and large factories alike).
MFG_FAMILIES = [
    {"id": "food", "name": "Food & drink", "divisions": ["10", "11"], "color": "#d9a23b", "badge": "Food-processing town"},
    {"id": "tobacco", "name": "Bidi & tobacco", "divisions": ["12"], "color": "#6b4a2f", "badge": "Bidi town"},
    {"id": "textiles", "name": "Textiles", "divisions": ["13"], "color": "#b0478f", "badge": "Textile town"},
    {"id": "apparel", "name": "Apparel & leather", "divisions": ["14", "15"], "color": "#d65d8a", "badge": "Garment & leather town"},
    {"id": "wood", "name": "Wood, paper & print", "divisions": ["16", "17", "18"], "color": "#8a6a3a", "badge": "Wood & paper town"},
    {"id": "chemicals", "name": "Chemicals, pharma & plastics", "divisions": ["19", "20", "21", "22"], "color": "#4fb3a0", "badge": "Chemicals town"},
    {"id": "minerals", "name": "Stone, glass & ceramics", "divisions": ["23"], "color": "#a8a39a", "badge": "Stone & ceramics town"},
    {"id": "metals", "name": "Metals & metal goods", "divisions": ["24", "25"], "color": "#7a8aa0", "badge": "Metalworking town"},
    {"id": "engineering", "name": "Machinery & electricals", "divisions": ["26", "27", "28", "33"], "color": "#4a7bd0", "badge": "Engineering town"},
    {"id": "vehicles", "name": "Vehicles & parts", "divisions": ["29", "30"], "color": "#c46a3a", "badge": "Auto town"},
    {"id": "crafts", "name": "Furniture, jewellery & crafts", "divisions": ["31", "32"], "color": "#8a6bbf", "badge": "Crafts town"},
    # NIC 3290 "other manufacturing n.e.c." (≈10% of Census 2011 manufacturing workers, unspecified products): shown in
    # breakdowns, never a specialisation, a badge or a leading industry.
    {"id": "other", "name": "Other / not specified", "divisions": [], "classes": ["3290"], "color": "#6d665a", "badge": None},
]
UNSPECIFIED = {"other"}
FAMILY_OF = {d: f["id"] for f in MFG_FAMILIES for d in f["divisions"]}  # NIC division → family (3290 → "crafts")


def census_values(row: dict) -> dict:
    out = {}
    for key, cols in CENSUS_FIELDS.items():
        vals = [row.get(c) for c in cols]
        out[key] = None if any(v is None for v in vals) else sum(vals)
    return out


def asuse_values(r: dict) -> dict:
    """Additive ASUSE figures for one district row (shares turned into counts so they can be summed)."""
    est, wk = r.get("establishments"), r.get("workers")
    pct = lambda k: (r.get(k) or 0) / 100  # noqa: E731
    market = est * pct("pct_market") if est is not None else None
    return {
        "establishments": est, "workers": wk, "market_est": market,
        # GVA per establishment covers market establishments only
        "gva": market * r["gva_per_establishment"] if market is not None and r.get("gva_per_establishment") else None,
        "female_workers": wk * pct("pct_female_workers") if wk is not None else None,
        "hiring_est": est * pct("pct_hiring") if est is not None else None,
        "registered_est": est * pct("pct_registered") if est is not None else None,
        "proprietary_est": est * pct("pct_proprietary") if est is not None else None,
        "female_owned_est": est * pct("pct_proprietary") * pct("pct_female_owned") if est is not None else None,
        # emoluments per hired worker, weighted by hiring establishments (the report gives no hired-worker count):
        # Σ(wage × hiring establishments) ÷ Σ(hiring establishments) is the aggregate's approximate wage
        "wage_bill_index": (r["emoluments_per_hired_worker"] * est * pct("pct_hiring"))
        if est is not None and r.get("emoluments_per_hired_worker") else None,
        "sample_size": r.get("sample_size"),
    }


def blank() -> dict:
    return {"census": None, "udyam": None, "udyam_years": None, "asuse": None, "sfurti": [], "gi": [], "cfc": [], "mfg": None,
            "udyam_now": None, "udyam_units": None, "udyam_reg": None,
            "districts": 0}


def _add_dict(a: dict | None, b: dict | None) -> dict | None:
    """Sum two {key: number|None} dicts; a key is None if it is None in either (missing stays missing)."""
    if b is None:
        return a
    if a is None:
        return dict(b)
    return {k: (None if a.get(k) is None or b.get(k) is None else a[k] + b[k]) for k in set(a) | set(b)}


def add(acc: dict, rec: dict) -> dict:
    acc["census"] = _add_dict(acc["census"], rec.get("census"))
    acc["udyam"] = _add_dict(acc["udyam"], rec.get("udyam"))
    acc["udyam_years"] = _add_dict(acc["udyam_years"], rec.get("udyam_years"))
    acc["asuse"] = _add_dict(acc["asuse"], rec.get("asuse"))
    acc["sfurti"] = acc["sfurti"] + (rec.get("sfurti") or [])
    acc["gi"] = acc["gi"] + (rec.get("gi") or [])
    acc["cfc"] = acc["cfc"] + (rec.get("cfc") or [])
    acc["mfg"] = add_mfg(acc["mfg"], rec.get("mfg"))
    acc["udyam_now"] = add_nested(acc["udyam_now"], rec.get("udyam_now"))
    if rec.get("udyam_units"):
        from ..sources.udyam_api import merge as merge_units  # noqa: PLC0415
        acc["udyam_units"] = merge_units(acc["udyam_units"], rec["udyam_units"])
    acc["udyam_reg"] = add_register(acc["udyam_reg"], rec.get("udyam_reg"))
    acc["districts"] += rec.get("districts", 1)
    return acc


def add_mfg(a: dict | None, b: dict | None) -> dict | None:
    """Sum two B-18 records {"div": {d: [workers, women]}, "grp": {g: workers}, "cls": {c: workers}}."""
    if b is None:
        return a
    out = {"div": {k: list(v) for k, v in (a or {}).get("div", {}).items()}, "grp": dict((a or {}).get("grp", {})),
           "cls": dict((a or {}).get("cls", {}))}
    for k, (w, f) in b["div"].items():
        cur = out["div"].setdefault(k, [0, 0])
        cur[0] += w
        cur[1] += f
    for lvl in ("grp", "cls"):
        for k, w in b[lvl].items():
            out[lvl][k] = out[lvl].get(k, 0) + w
    return out


def add_nested(a: dict | None, b: dict | None) -> dict | None:
    """Sum two {kind: {key: number}} dicts (Udyam-to-date tables)."""
    if b is None:
        return a
    out = {k: dict(v) for k, v in (a or {}).items()}
    for kind, vals in b.items():
        for k, v in vals.items():
            out.setdefault(kind, {})[k] = out.get(kind, {}).get(k, 0) + v
    return out


def add_register(a: dict | None, b: dict | None) -> dict | None:
    """Sum two Udyam-register aggregates (sources/udyam_api.aggregate_register)."""
    if b is None:
        return a
    if a is None:
        a = {"units": 0, "mfg_units": 0, "any_mfg": 0, "no_activity": 0, "fy": {}, "div": {}, "div_fy": {},
             "nic5": {}, "mfg_fy": {}, "names": {}}
    out = {k: a[k] + b.get(k, 0) for k in ("units", "mfg_units", "any_mfg", "no_activity")}
    for k in ("fy", "div", "nic5", "mfg_fy"):
        out[k] = dict(a[k])
        for kk, v in (b.get(k) or {}).items():
            out[k][kk] = out[k].get(kk, 0) + v
    out["div_fy"] = {d: dict(v) for d, v in a["div_fy"].items()}
    for d, fys in (b.get("div_fy") or {}).items():
        cur = out["div_fy"].setdefault(d, {})
        for fy, v in fys.items():
            cur[fy] = cur.get(fy, 0) + v
    out["names"] = {**(b.get("names") or {}), **a["names"]}
    return out


def _register_families(r: dict) -> dict:
    fam = {f["id"]: sum(r["div"].get(d, 0) for d in f["divisions"]) for f in MFG_FAMILIES}
    nec = sum(v for c, v in r["nic5"].items() if c.startswith("3290"))
    fam["crafts"] = max(0, fam["crafts"] - nec)
    fam["other"] = nec
    return fam


def makers_summary(r: dict | None, nat: dict | None, pop=None, top=8) -> dict | None:
    """Manufacturing MSMEs on the Udyam register (main activity in NIC 10-33): count, per 1,000 people, share of the
    area's MSMEs, the industry families and the most over-represented NIC 5-digit activities (location quotients
    against India's registered makers), and registrations by financial year."""
    if not r or not r.get("mfg_units"):
        return None
    tot = r["mfg_units"]
    fam = _register_families(r)
    nfam = _register_families(nat) if nat else {}
    ntot = nat["mfg_units"] if nat else None
    lq = lambda w, nw: round((w / tot) / (nw / ntot), 2) if nat and nw and ntot and w else None  # noqa: E731
    families = sorted(([k, v, lq(v, nfam.get(k))] for k, v in fam.items() if v), key=lambda f: -f[1])
    acts = []
    for c, v in r["nic5"].items():
        q = lq(v, (nat or {}).get("nic5", {}).get(c))
        if q is not None and v >= max(30, 0.02 * tot):
            acts.append([c, v, q])
    acts.sort(key=lambda a: -a[2])
    largest = sorted(r["nic5"].items(), key=lambda kv: -kv[1])[:5]
    return {
        "units": tot, "any": r.get("any_mfg"), "share": round(tot / r["units"], 4) if r["units"] else None,
        "per_1000": round(tot / pop * 1000, 2) if pop else None,
        "families": families, "divisions": {d: v for d, v in sorted(r["div"].items()) if d in FAMILY_OF},
        "top_nic5": acts[:top], "largest_nic5": [[c, v] for c, v in largest],
        "by_fy": dict(sorted(r.get("mfg_fy", {}).items())),
    }


def makers_2021(u: dict | None) -> dict | None:
    """Manufacturing MSMEs registered July 2020 – June 2021 (Udyam unit lists): jobs per unit, women-owned share, size,
    and the owners' social category across all the area's units of that year."""
    if not u:
        return None
    divs = {d: v for d, v in (u.get("div") or {}).items() if d in FAMILY_OF}
    units = sum(v["units"] for v in divs.values())
    if not units:
        return None
    emp = sum(v["emp"] for v in divs.values())
    women = sum(v["women"] for v in divs.values())
    sm = sum(v["small"] + v["medium"] for v in divs.values())
    soc, n = u.get("social") or {}, u.get("units") or 0
    share = lambda k: round(soc.get(k, 0) / n, 4) if n else None  # noqa: E731
    return {"units": units, "jobs": emp, "jobs_per_unit": round(emp / units, 2), "women_owned": round(women / units, 4),
            "small_medium": round(sm / units, 4), "sc": share("SC"), "st": share("ST"), "obc": share("OBC"),
            "div_jobs": {d: [v["units"], v["emp"]] for d, v in sorted(divs.items())}}


_NAT_REG = []


def national_register() -> dict | None:
    """India's Udyam-register aggregate (every LGD district code, matched to the map or not), loaded once."""
    if not _NAT_REG:
        from ..core.store import load_interim  # noqa: PLC0415
        tot = None
        try:
            for rec in load_interim("udyam_register")["districts"].values():
                tot = add_register(tot, rec)
        except FileNotFoundError:
            pass
        _NAT_REG.append(tot)
    return _NAT_REG[0]


def mfg_summary(m: dict | None, nat: dict | None, pop=None, top=8) -> dict | None:
    """Manufacturing workers (Census 2011 B-18) of an area: total, women's share, per 1,000 people, the ten
    families with location quotients against India, and the most specialised 4-digit classes."""
    if not m or not m.get("div"):
        return None
    tot = sum(w for w, _ in m["div"].values())
    if tot <= 0:
        return None
    ntot = sum(w for w, _ in nat["div"].values()) if nat else None
    def fam_workers(rec):
        out = {f["id"]: sum(rec["div"].get(d, [0, 0])[0] for d in f["divisions"]) for f in MFG_FAMILIES}
        nec = sum(rec["cls"].get(c, 0) for c in ("3290",))
        out["crafts"] = max(0.0, out["crafts"] - nec)
        out["other"] = nec
        return out

    fam = fam_workers(m)
    nfam = fam_workers(nat) if nat else {}
    lq = lambda w, nw: round((w / tot) / (nw / ntot), 2) if nat and nw and ntot and w else None  # noqa: E731
    families = sorted(([k, round(w), lq(w, nfam.get(k))] for k, w in fam.items() if w >= 0.5),
                      key=lambda r: -r[1])
    classes = []
    for c, w in m["cls"].items():
        nw = nat["cls"].get(c) if nat else None
        q = lq(w, nw)
        if q is not None and w >= max(300, 0.02 * tot):
            classes.append([c, round(w), q])
    classes.sort(key=lambda r: -r[2])
    divisions = {k: round(v[0]) for k, v in sorted(m["div"].items()) if v[0] >= 0.5}
    return {
        "workers": round(tot), "women_share": round(sum(f for _, f in m["div"].values()) / tot, 4),
        "per_1000": round(tot / pop * 1000, 1) if pop else None,
        "families": families, "divisions": divisions, "top_classes": classes[:top],
    }


_NAT_MFG = []


def national_mfg() -> dict | None:
    """India's B-18 record (the sum of every 2011 district), loaded once."""
    if not _NAT_MFG:
        from ..core.store import load_interim  # noqa: PLC0415
        tot = None
        for rec in load_interim("census2011_b18")["districts"].values():
            tot = add_mfg(tot, rec)
        _NAT_MFG.append(tot)
    return _NAT_MFG[0]


def leading_family(summary: dict | None, min_share=0.10, min_workers=500) -> str | None:
    """The family most over-represented against India's mix among those with at least `min_share` of the area's
    manufacturing workers (else the largest family)."""
    if not summary:
        return None
    tot = summary["workers"]
    fams = [f for f in summary["families"] if f[0] not in UNSPECIFIED]
    ok = [f for f in fams if f[1] >= max(min_workers, min_share * tot) and f[2] is not None]
    if ok:
        return max(ok, key=lambda f: f[2])[0]
    return fams[0][0] if fams else None


def _ratio(a, b, nd=4):
    return round(a / b, nd) if a is not None and b else None


GI_KINDS = {"textile": "Handloom & textile", "craft": "Handicraft", "food": "Foodstuff", "manufactured": "Manufactured"}


def clusters_summary(rows: list) -> dict | None:
    """SFURTI clusters of an area: counts, artisans, grant, and the clusters by sector."""
    if not rows:
        return None
    sectors: dict[str, int] = {}
    for r in rows:
        sectors[r["sector"] or "Other"] = sectors.get(r["sector"] or "Other", 0) + 1
    return {"count": len(rows), "functional": sum((r.get("status") or "").lower() == "functional" for r in rows),
            "artisans": round(sum(r.get("artisans") or 0 for r in rows)),
            "grant_inr": round(sum(r.get("grant_inr") or 0 for r in rows)),
            "sectors": dict(sorted(sectors.items(), key=lambda kv: -kv[1]))}


def gi_summary(rows: list) -> dict | None:
    if not rows:
        return None
    kinds = {k: sum(r["kind"] == k for r in rows) for k in GI_KINDS}
    return {"count": len(rows), "kinds": {k: v for k, v in kinds.items() if v}}


def profile(acc: dict) -> dict:
    """The MSME profile shared by cities, states and the nation (see docs/DATA_CONTRACTS.md, India fork)."""
    c, u, a = acc.get("census") or {}, acc.get("udyam"), acc.get("asuse")
    yrs = acc.get("udyam_years") or {}
    pop = c.get("pop")
    new = yrs.get(LATEST_FY)
    yields = {
        "food": new,
        "production": u["manufacturing"] if u else None,
        "gold": round(a["gva"]) if a and a.get("gva") is not None else None,
        "science": u["services"] if u else None,
        "culture": round(c["household_industry"]) if c.get("household_industry") is not None else None,
    }
    p1000 = lambda v: _ratio(v, pop / 1000, 1) if pop and v is not None else None  # noqa: E731
    return {
        "population": round(pop) if pop is not None else None,
        "employed": round(c["workers"]) if c.get("workers") is not None else None,
        "yields": yields,
        "artisans": {"workers": yields["culture"], "share": _ratio(c.get("household_industry"), c.get("workers")),
                     "women_share": _ratio(c.get("household_industry_f"), c.get("household_industry"))}
        if c.get("household_industry") is not None else None,
        "udyam": ({k: u.get(k) for k in UDYAM_KEYS} | {"per_1000": p1000(u.get("total")), "new": new,
                                                        "new_per_1000": p1000(new)}) if u else None,
        "udyam_years": dict(sorted(yrs.items())) if yrs else None,
        "asuse": {
            "establishments": round(a["establishments"]) if a.get("establishments") is not None else None,
            "per_1000": p1000(a.get("establishments")),
            "workers": round(a["workers"]) if a.get("workers") is not None else None,
            "workers_per_firm": _ratio(a.get("workers"), a.get("establishments"), 2),
            "gva": round(a["gva"]) if a.get("gva") is not None else None,
            "gva_per_worker": _ratio(a.get("gva"), a.get("workers"), 0),
            "gva_per_firm": _ratio(a.get("gva"), a.get("market_est"), 0),
            "wage": _ratio(a.get("wage_bill_index"), a.get("hiring_est"), 0),
            "market": _ratio(a.get("market_est"), a.get("establishments")),
            "female_workers": _ratio(a.get("female_workers"), a.get("workers")),
            "female_owned": _ratio(a.get("female_owned_est"), a.get("proprietary_est")),
            "hiring": _ratio(a.get("hiring_est"), a.get("establishments")),
            "registered": _ratio(a.get("registered_est"), a.get("establishments")),
            "sample_size": a.get("sample_size"),
        } if a else None,
        "manufacturing": mfg_summary(acc.get("mfg"), national_mfg(), pop),
        "makers": makers_summary(acc.get("udyam_reg"), national_register(), pop),
        "makers_2021": makers_2021(acc.get("udyam_units")),
        "udyam_now": acc.get("udyam_now"),
        "clusters": clusters_summary(acc.get("sfurti") or []),
        "cfc": {"count": len(acc["cfc"]), "completed": sum(r["status"] == "completed" for r in acc["cfc"])}
        if acc.get("cfc") else None,
        "gi": gi_summary(acc.get("gi") or []),
    }


def national_acc() -> dict:
    """The additive record for all of India: Census 2011 national counts, every Udyam row, every ASUSE district row
    (not the sum of the map's districts, which would turn None wherever one district lacks a figure)."""
    from ..core.store import load_interim  # noqa: PLC0415

    acc = blank()
    acc["census"] = census_values(load_interim("census2011")["nation"])
    u = {k: 0 for k in UDYAM_KEYS}
    yrs: dict[str, int] = {}
    for r in load_interim("udyam_districts")["rows"]:
        for k in UDYAM_KEYS:
            u[k] += r[k]
        yrs[r["year"]] = yrs.get(r["year"], 0) + r["total"]
    acc["udyam"], acc["udyam_years"] = u, yrs
    a = None
    for rows in load_interim("asuse_districts")["states"].values():
        for r in rows:
            v = asuse_values(r)
            a = v if a is None else {k: (a[k] + v[k] if a[k] is not None and v[k] is not None else a[k]) for k in v}
    acc["asuse"] = a
    b18 = load_interim("census2011_b18")["districts"]
    for rec in b18.values():
        acc["mfg"] = add_mfg(acc["mfg"], rec)
    acc["udyam_reg"] = national_register()
    from ..sources.udyam_api import merge as merge_units  # noqa: PLC0415
    for rec in load_interim("udyam_units_2021")["districts"].values():
        acc["udyam_units"] = merge_units(acc["udyam_units"], rec)
    for row in load_interim("udyam_live_districts")["districts"].values():
        acc["udyam_now"] = add_nested(acc["udyam_now"], {k: row[k] for k in ("total", "manufacturing", "services") if k in row})
    acc["sfurti"] = load_interim("sfurti")["clusters"]
    acc["cfc"] = [r for r in load_interim("mse_cdp")["cfcs"] if r["cluster"]]
    acc["gi"] = [g for g in load_interim("gi_registry")["gis"] if g["goods"] in ("Handicraft", "Manufactured", "Food Stuff")]
    from .districts_data import gi_kind  # noqa: PLC0415
    acc["gi"] = [{**g, "kind": gi_kind(g)} for g in acc["gi"]]
    return acc
