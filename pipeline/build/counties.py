"""The district table (counties.json): one row per map district (2021), column-oriented, for the Explorer and the
advisors' district charts. India × MSME: MSME columns only (Udyam, ASUSE, Census household industry, SFURTI, GI, ODOP).

India fork of usaciv's counties.py (ACS 5-year county columns). The contract's name and shape are kept ("counties"
are districts). Every column is computed exactly as the cities' profiles (economy.profile) and the lenses.
"""

from __future__ import annotations

import json
from collections import Counter

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from .economy import MFG_FAMILIES, add, blank, leading_family, national_register, profile

FAMILY_NAME = {f["id"]: f["name"] for f in MFG_FAMILIES}
NIC_NAMES: dict = {}
REG_NAMES: dict = {}

REQUIRES = ["_world", "_districts", "cities.json", "sfurti", "gi_registry", "census2011_b18", "udyam_register"]
PRODUCES = ["counties.json"]

C2011, UD, AS, OD, SF, GI, B18 = "census2011", "udyam_districts", "asuse_districts", "odop", "sfurti", "gi_registry", "census2011_b18"
REG = "udyam_register"


def F(key, label, fmt, unit, source, description, higher_is="neutral"):
    return {"key": key, "label": label, "format": fmt, "unit": unit, "higher_is": higher_is, "source": source,
            "description": description}


FIELDS = [
    F("geoid", "District id", "text", None, "india_boundaries", "geoBoundaries shapeID of the 2021 district."),
    F("name", "District", "text", None, "india_boundaries", "District name (2021 outlines)."),
    F("state", "State", "text", None, "india_boundaries", "State or union territory."),
    F("msmes", "MSMEs", "int", "Udyam registrations", UD, "MSMEs registered on Udyam, FY2021-22 to FY2025-26.", "good"),
    F("msme_per_1000", "MSMEs / 1,000", "float", "registrations per 1,000 people", UD, "Udyam registrations FY2021-22 to FY2025-26 per 1,000 residents (Census 2011 population).", "good"),
    F("new_msmes", "New MSMEs", "int", "registrations in FY2025-26", UD, "MSMEs newly registered on Udyam in FY2025-26 (the Food yield).", "good"),
    F("new_per_1000", "New / 1,000", "float", "FY2025-26 registrations per 1,000 people", UD, "New Udyam registrations in FY2025-26 per 1,000 residents.", "good"),
    F("momentum", "Momentum", "float", "FY2025-26 ÷ FY2022-23 registrations", UD, "New Udyam registrations in FY2025-26 ÷ those in FY2022-23 (districts with at least 50 in FY2022-23).", "good"),
    F("manufacturing_share", "Makers", "pct", "of Udyam MSMEs", UD, "Manufacturing share of Udyam registrations."),
    F("services_share", "Services", "pct", "of Udyam MSMEs", UD, "Services share of Udyam registrations."),
    F("trading_share", "Traders", "pct", "of Udyam MSMEs", UD, "Trading share of Udyam registrations."),
    F("small_medium_share", "Small & medium", "pct", "of Udyam MSMEs", UD, "Small and medium enterprises' share of Udyam registrations (the rest are micro).", "good"),
    F("informal_est", "Informal firms", "int", "establishments", AS, "Informal non-farm establishments (ASUSE 2025).", "good"),
    F("informal_per_1000", "Informal / 1,000", "float", "establishments per 1,000 people", AS, "Informal non-farm establishments per 1,000 residents (ASUSE 2025; Census 2011 population).", "good"),
    F("informal_workers", "Informal workers", "int", "workers", AS, "Workers in informal non-farm establishments (ASUSE 2025).", "good"),
    F("workers_per_firm", "Workers / firm", "float", "workers per establishment", AS, "Informal workers ÷ informal establishments (ASUSE 2025)."),
    F("informal_gva", "Informal GVA", "money", "₹ a year", AS, "Gross value added by informal non-farm market establishments (ASUSE 2025).", "good"),
    F("gva_per_worker", "GVA / worker", "inr", "₹ a year", AS, "Informal GVA ÷ informal workers (ASUSE 2025).", "good"),
    F("gva_per_firm", "GVA / firm", "inr", "₹ a year", AS, "Informal GVA ÷ informal market establishments (ASUSE 2025).", "good"),
    F("wage", "Wage / hired worker", "inr", "₹ a year", AS, "Emoluments per hired worker in informal establishments (ASUSE 2025; districts summed weighted by hiring establishments).", "good"),
    F("women_workers", "Women at work", "pct", "of informal workers", AS, "Women's share of informal workers (ASUSE 2025).", "good"),
    F("women_owned", "Women-owned", "pct", "of proprietary firms", AS, "Share of proprietary informal firms owned by a woman (ASUSE 2025).", "good"),
    F("hiring", "Hiring", "pct", "of informal firms", AS, "Share of informal firms that hire workers (ASUSE 2025).", "good"),
    F("registered", "Registered", "pct", "of informal firms", AS, "Share of informal firms registered under some act (ASUSE 2025).", "good"),
    F("artisans", "Artisans", "int", "household-industry workers", C2011, "Household-industry workers: artisans making goods at home with family labour (Census 2011)."),
    F("artisan_share", "Artisan share", "pct", "of workers", C2011, "Household-industry workers ÷ all workers (Census 2011)."),
    F("sfurti_clusters", "SFURTI clusters", "int", "clusters", SF, "Traditional-industry clusters approved under SFURTI (Ministry of MSME).", "good"),
    F("sfurti_artisans", "Cluster artisans", "int", "artisans", SF, "Artisans in the district's SFURTI clusters.", "good"),
    F("gi_products", "GI products", "int", "registered GIs", GI, "Handicraft, manufactured and foodstuff GIs whose name places them in the district (GI Registry).", "good"),
    F("makers", "Makers", "int", "manufacturing MSMEs on Udyam", REG, "MSMEs on the live Udyam register whose main (first listed) activity is manufacturing, NIC 10-33.", "good"),
    F("makers_per_1000", "Makers / 1,000", "float", "per 1,000 people", REG, "Manufacturing MSMEs on the Udyam register per 1,000 residents (Census 2011 population).", "good"),
    F("makers_share", "Makers' share", "pct", "of the district's MSMEs on Udyam", REG, "Manufacturing main activity as a share of all the district's MSMEs on the Udyam register."),
    F("makers_leading", "Leading industry", "text", None, REG, "The manufacturing family most over-represented among the district's manufacturing MSMEs against India's, among families with at least 10% of them (Udyam register)."),
    F("makers_leading_lq", "Leading industry ×IN", "float", "× India's share", REG, "The leading family's share of the district's manufacturing MSMEs ÷ India's share."),
    F("makers_top_activity", "Most specialised activity", "text", None, REG, "The NIC 5-digit manufacturing activity most over-represented among the district's MSMEs against India's (at least 30 MSMEs and 2% of its makers; Udyam register)."),
    F("mfg_workers", "Manufacturing workers (2011)", "int", "workers (2011)", B18, "All manufacturing workers, main and marginal, in MSMEs and large factories alike (Census 2011 B-18, carried to 2021 districts by area)."),
    F("mfg_per_1000", "Mfg workers / 1,000", "float", "per 1,000 people (2011)", B18, "Manufacturing workers per 1,000 residents (Census 2011)."),
    F("mfg_women", "Women in manufacturing", "pct", "of manufacturing workers", B18, "Women's share of manufacturing workers (Census 2011)."),
    F("mfg_leading", "Leading industry (2011)", "text", None, B18, "The manufacturing family most over-represented against India's mix, among those with at least 10% of the district's manufacturing workers (Census 2011)."),
    F("mfg_leading_lq", "Leading industry LQ (2011)", "float", "× India's share", B18, "The leading family's share of the district's manufacturing workers ÷ India's share."),
    F("mfg_top_class", "Top specialised industry (2011)", "text", None, B18, "The NIC 4-digit class most over-represented against India (at least 300 workers and 2% of the district's manufacturing; Census 2011)."),
    F("odop", "ODOP flagship", "text", None, OD, "The district's flagship (Primary) ODOP product."),
    F("odop_sector", "ODOP sector", "text", None, OD, "Sector of the flagship ODOP product."),
    F("cbsa", "City id", "text", None, None, "The cities.json city the district belongs to."),
    F("cell", "Hex", "int", None, None, "A representative hex: the district's own, or the one holding most of its samples."),
]


def build() -> None:
    w = load_interim("_world")
    dd = load_interim("_districts")["districts"]
    NIC_NAMES.update(load_interim("census2011_b18")["names"])
    REG_NAMES.update((national_register() or {}).get("names", {}))
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    city_of = {g: c["id"] for c in cities for g in c.get("counties", [])}
    owncell = {}
    for i, k in enumerate(w["county"]):
        owncell.setdefault(k, i)
    best_cell = {}
    for i, smp in enumerate(w["county_samples"]):
        for k, n in Counter(x for x in smp if x >= 0).items():
            if k not in best_cell or n > best_cell[k][1]:
                best_cell[k] = (i, n)
    rows = []
    for k, d in enumerate(dd):
        if d["name"].upper() == "DATA NOT AVAILABLE":
            continue  # the district file's unnamed polygon: its hexes belong to Leh, Muzaffarabad and Mirpur (build/world.py)
        acc = add(blank(), d)
        p = profile(acc)
        u, a = p.get("udyam") or {}, p.get("asuse") or {}
        tot = u.get("total")
        yrs = d.get("udyam_years") or {}
        mom = (yrs["2025-26"] / yrs["2022-23"]) if yrs.get("2022-23") and yrs.get("2025-26") is not None and yrs["2022-23"] >= 50 else None
        share = lambda x: round(u[x] / tot, 4) if tot else None  # noqa: E731
        flag = next((o for o in (d.get("odop") or []) if o["category"] == "Primary"), None)
        art, cl, gi = p.get("artisans") or {}, p.get("clusters") or {}, p.get("gi") or {}
        mf = p.get("manufacturing") or {}
        mk = p.get("makers") or {}
        mk_lead = leading_family({"workers": mk["units"], "families": mk["families"]}, min_workers=100) if mk else None
        mk_lead_row = next((f for f in mk.get("families", []) if f[0] == mk_lead), None)
        mk_top = (mk.get("top_nic5") or [None])[0]
        lead = leading_family(mf or None)
        lead_row = next((f for f in mf.get("families", []) if f[0] == lead), None)
        top_cls = (mf.get("top_classes") or [None])[0]
        rows.append([
            d["geoid"], d["name"].title() if d["name"].isupper() else d["name"], d["state"],
            tot, u.get("per_1000"), u.get("new"), u.get("new_per_1000"), round(mom, 2) if mom else None,
            share("manufacturing"), share("services"), share("trading"),
            round((u["small"] + u["medium"]) / tot, 4) if tot else None,
            a.get("establishments"), a.get("per_1000"), a.get("workers"), a.get("workers_per_firm"), a.get("gva"),
            a.get("gva_per_worker"), a.get("gva_per_firm"), a.get("wage"), a.get("female_workers"),
            a.get("female_owned"), a.get("hiring"), a.get("registered"),
            art.get("workers"), art.get("share"),
            cl.get("count", 0), cl.get("artisans", 0), gi.get("count", 0),
            mk.get("units"), mk.get("per_1000"), mk.get("share"), FAMILY_NAME.get(mk_lead),
            mk_lead_row[2] if mk_lead_row else None, REG_NAMES.get(mk_top[0]) if mk_top else None,
            mf.get("workers"), mf.get("per_1000"), mf.get("women_share"), FAMILY_NAME.get(lead),
            lead_row[2] if lead_row else None, NIC_NAMES.get(top_cls[0]) if top_cls else None,
            flag["product"] if flag else None, flag["sector"] if flag else None,
            city_of.get(d["geoid"]), owncell.get(k, best_cell.get(k, (None,))[0]),
        ])
    write_web("counties.json", {"vintage": "Udyam FY2021-22 to FY2025-26; ASUSE 2025; SFURTI; GI Registry; ODOP; Census 2011",
                                "fields": FIELDS, "columns": [f["key"] for f in FIELDS], "rows": rows})
    print(f"    {len(rows)} districts × {len(FIELDS)} columns")
