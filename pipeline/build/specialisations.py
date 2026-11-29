"""City specialisations as strategy-game districts, and city-type badges (districts.json).

India fork of usaciv's districts.py, which used BLS QCEW location quotients. Here a city's districts come from:

* ODOP (One District One Product): each sector of the city's ODOP products is a district, e.g. a Loom quarter for
  handloom saris or an Industrial zone for locks and hardware, led by the city's flagship (Primary) product;
* the Udyam register (manufacturing depth, MSME-only): a manufacturing family (textiles, metals, vehicles …) whose
  share of the city's manufacturing MSMEs is at least 1.5× India's (with at least 300 of them) is a district,
  labelled by the family; the city's most over-represented NIC 5-digit activities fill the "most specialised"
  table, as upstream's QCEW industries did. Census 2011 B-18 (all manufacturing workers) stands in only for a city
  the register has no makers for, and gives a second, 2011 table (`top_census`);
* Udyam: an activity whose share of the city's registered MSMEs is at least 1.25× India's share (with at least 1,000
  MSMEs) is a district too: Industrial zone (manufacturing), Market (trading), Service quarter (services).

The badge is the flagship ODOP product's nickname ("Glassware town", "Hosiery Garments town"), or, without ODOP, the
leading Census manufacturing family ("Auto town"), or else the strongest Udyam speciality. The file keeps upstream's shape, so the City View, the map plaques and the banner tabs
work unchanged.
"""

from __future__ import annotations

import json
import re

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ..sources.india_boundaries import norm
from .economy import MFG_FAMILIES, national_register

REQUIRES = ["_districts", "cities.json", "nation.json", "census2011_b18", "udyam_register"]
PRODUCES = ["districts.json"]

MIN_LQ, MIN_COUNT, MAX_PER_CITY = 1.25, 1000, 5
CATEGORY_RANK = {"Primary": 0, "Secondary": 1, "Tertiary": 2, "Others": 3}
SECTOR_DISTRICT = {"Manufacturing": "industrial_zone", "Textile": "loom_quarter", "Handloom": "loom_quarter",
                   "Handicraft": "artisan_quarter", "Food Processing": "food_works", "Dairy": "food_works",
                   "Agriculture": "farmstead", "Marine": "harbor", "Tourism": "entertainment_complex"}
UDYAM_DISTRICT = {"manufacturing": "industrial_zone", "trading": "commercial_hub", "services": "campus"}
FAMILY_DISTRICT = {"food": "food_works", "tobacco": "artisan_quarter", "textiles": "loom_quarter", "apparel": "loom_quarter", "wood": "artisan_quarter",
                   "crafts": "artisan_quarter", "chemicals": "industrial_zone", "minerals": "industrial_zone",
                   "metals": "industrial_zone", "engineering": "industrial_zone", "vehicles": "industrial_zone"}
FAMILY = {f["id"]: f for f in MFG_FAMILIES}
CENSUS_LQ, CENSUS_MIN = 1.5, 2000
UDYAM_LQ, UDYAM_MIN = 1.5, 300  # a manufacturing family on the Udyam register: ≥ 1.5× India's share, ≥ 300 MSMEs


def _cat(id, name, color, description, badge):
    return {"id": id, "name": name, "icon": f"d-{id}", "color": color, "description": description,
            "badge": {"id": id, "label": badge}, "caveat": None}


CATALOG = [
    _cat("industrial_zone", "Industrial zone", "#c46a3a",
         "Manufacturing: ODOP manufacturing products, or manufacturing MSMEs well above India's share.", "Factory town"),
    _cat("loom_quarter", "Loom quarter", "#b0478f", "Weaving and garments: ODOP handloom and textile products.",
         "Weaver town"),
    _cat("artisan_quarter", "Artisan quarter", "#8a6bbf", "Crafts: ODOP handicraft products (metal, wood, clay, "
         "stone, embroidery …).", "Craft town"),
    _cat("food_works", "Food works", "#d9a23b", "Food processing and dairy: ODOP products.", "Food town"),
    _cat("farmstead", "Farmstead", "#7fbf3f", "Farm produce: ODOP agricultural products.", "Farm country"),
    _cat("harbor", "Harbor", "#3f8fd6", "Fisheries and marine products (ODOP).", "Port town"),
    _cat("entertainment_complex", "Tourist quarter", "#e0a03a", "Tourism (ODOP).", "Tourist town"),
    _cat("commercial_hub", "Market", "#3d9a92", "Trading: shops and wholesalers registered on Udyam, well above "
         "India's share.", "Market town"),
    _cat("campus", "Service quarter", "#4a7bd0", "Services MSMEs registered on Udyam (repair, IT, transport, "
         "health …), well above India's share.", "Service town"),
]
RULE_TEXT = (
    "A city's districts are its ODOP products, one district per sector (handloom and textile → Loom quarter, "
    "handicraft → Artisan quarter, manufacturing → Industrial zone, food processing and dairy → Food works, "
    "agriculture → Farmstead, marine → Harbor, tourism → Tourist quarter), led by the flagship (Primary) product; "
    f"plus each Udyam activity whose share of the city's registered MSMEs is at least {MIN_LQ}× India's share, with "
    f"at least {MIN_COUNT:,} MSMEs (manufacturing → Industrial zone, trading → Market, services → Service quarter); "
    f"plus each manufacturing family whose share of the city's manufacturing MSMEs on the Udyam register is at least "
    f"{UDYAM_LQ}× India's, with at least {UDYAM_MIN:,} of them (food → Food works, textiles and apparel → Loom quarter, "
    "bidi, wood and crafts → Artisan quarter, the rest → Industrial zone). "
    f"At most {MAX_PER_CITY} per city. The city-type badge is the flagship ODOP product's nickname, or else the "
    "leading manufacturing family on the Udyam register, or else the strongest Udyam activity speciality."
)
TRIM = {"based", "products", "product", "goods", "items", "and", "&", "its"}


def nickname(product: str, sector: str) -> str:
    """'Lock & Hardware' → 'Lock & Hardware town'; 'Coffee (Araku)' → 'Coffee country'."""
    p = re.sub(r"\([^)]*\)", "", product or "").strip()
    if len(p) > 20:
        p = re.split(r"\s*[/,;]\s*|\s+&\s+|\s+and\s+", p)[0].strip()
    words = p.split()
    if len(p) > 20:
        words = words[:2]
    while len(words) > 1 and words[-1].lower() in TRIM:
        words.pop()
    if len(" ".join(words)) > 18 and len(words) > 1:  # "Machilipatnam Kalamkari" → "Kalamkari": the craft, not the place
        words = words[-1:]
    p = " ".join(words) or product
    if p.lower() in ("tourism", "sightseeing"):
        return "Tourist town"
    suffix = {"Agriculture": "country", "Dairy": "country", "Marine": "coast"}.get(sector, "town")
    return f"{p[:1].upper()}{p[1:]} {suffix}"


def build() -> None:
    dd = {d["geoid"]: d for d in load_interim("_districts")["districts"]}
    names = load_interim("census2011_b18")["names"]
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    nation = json.loads((WEB_DATA / "nation.json").read_text())["nation"]
    nu = nation.get("udyam") or {}
    nat_share = {k: nu[k] / nu["total"] for k in UDYAM_DISTRICT if nu.get("total")}
    out = {}
    counts = {"badge_odop": 0, "badge_udyam": 0, "none": 0}
    for c in cities:
        members = [dd[g] for g in c.get("counties", []) if g in dd]
        # the city's own (namesake) district first, so its flagship product leads a merged metro
        members.sort(key=lambda d: -((d.get("census") or {}).get("pop") or 0))
        products = []
        for rank, d in enumerate(members):
            for p in d.get("odop") or []:
                # an ODOP district carved out after 2021 is filed under its parent; the parent's own list leads
                own = norm(p["district"]) == norm(d["name"]) or norm(d["name"]) in norm(p["district"])
                products.append({**p, "odop_district": p["district"], "district": d["name"], "_k": (rank, not own)})
        products.sort(key=lambda p: (CATEGORY_RANK.get(p["category"], 9), p["_k"]))
        for p in products:
            p.pop("_k")
        groups: dict[str, dict] = {}
        for p in products:
            did = SECTOR_DISTRICT.get(p["sector"])
            if did is None:
                continue
            g = groups.setdefault(did, {"id": did, "via": "odop", "products": [], "sub": p["product"],
                                        "lq": None, "emp": None, "share": None, "strength": None,
                                        "_rank": CATEGORY_RANK.get(p["category"], 9)})
            g["products"].append({"product": p["product"], "category": p["category"], "sector": p["sector"],
                                  "nic": p.get("nic")})
        u = c.get("udyam") or {}
        for key, did in UDYAM_DISTRICT.items():
            if not u.get("total") or key not in nat_share:
                continue
            share = u[key] / u["total"]
            lq = share / nat_share[key]
            if did in groups:  # an ODOP district that Udyam also shows: add its numbers
                groups[did].update({"lq": round(lq, 2), "emp": u[key], "share": round(share, 4)})
            elif lq >= MIN_LQ and u[key] >= MIN_COUNT:
                groups[did] = {"id": did, "via": "udyam", "products": [], "sub": None, "lq": round(lq, 2),
                               "emp": u[key], "share": round(share, 4), "strength": u[key] - u[key] / lq, "_rank": 5}
        mf = c.get("manufacturing") or {}
        mk = c.get("makers") or {}
        # MSME-only first: families of manufacturing MSMEs on the Udyam register; Census 2011 (all manufacturing)
        # only for a city the register has no makers for.
        if mk.get("families"):
            basis, fam_rows, total, min_n, min_lq = "udyam", mk["families"], mk["units"], UDYAM_MIN, UDYAM_LQ
        else:
            basis, fam_rows, total, min_n, min_lq = "census", mf.get("families", []), mf.get("workers"), CENSUS_MIN, CENSUS_LQ
        census_fams = sorted((f for f in fam_rows if f[0] in FAMILY_DISTRICT and (f[2] or 0) >= min_lq and f[1] >= min_n),
                             key=lambda f: -f[2])
        for fid, n_, flq in census_fams:
            did = FAMILY_DISTRICT[fid]
            info = {"family": FAMILY[fid]["name"], "lq": flq, "count": n_, "basis": basis}
            if did in groups:
                groups[did].setdefault("census", info)
            else:
                groups[did] = {"id": did, "via": basis, "products": [], "sub": FAMILY[fid]["name"], "lq": flq,
                               "emp": n_ if basis == "udyam" else None, "share": round(n_ / total, 4) if total else None,
                               "strength": n_ - n_ / flq, "census": info, "_rank": 4}
        ranked = sorted(groups.values(), key=lambda g: (g["_rank"], -(g["lq"] or 0)))[:MAX_PER_CITY]
        for g in ranked:
            g.pop("_rank")
            if g["strength"] is not None:
                g["strength"] = round(g["strength"])
        badge = None
        flagship = next((p for p in products if p["category"] == "Primary" and SECTOR_DISTRICT.get(p["sector"])), None)
        if flagship:
            badge = {"id": SECTOR_DISTRICT[flagship["sector"]], "label": nickname(flagship["product"], flagship["sector"]),
                     "district": SECTOR_DISTRICT[flagship["sector"]], "basis": "odop",
                     "text": f"ODOP flagship product: {flagship['product']} ({flagship['sector'].lower()})"
                     + (f", {flagship['odop_district']} district" if norm(flagship['odop_district']) != norm(c['name']) else "")}
            counts["badge_odop"] += 1
        elif census_fams:
            fid, n_, flq = census_fams[0]
            what = (f"India's share of manufacturing MSMEs on Udyam ({n_:,} MSMEs)" if basis == "udyam"
                    else f"India's share of manufacturing workers (Census 2011, {n_:,} workers)")
            badge = {"id": FAMILY_DISTRICT[fid], "label": FAMILY[fid]["badge"], "district": FAMILY_DISTRICT[fid],
                     "basis": basis, "text": f"{FAMILY[fid]['name']}: {flq:.1f}× {what}"}
            counts["badge_census"] = counts.get("badge_census", 0) + 1
        else:
            best = max((g for g in ranked if g["via"] == "udyam"), key=lambda g: g["lq"] or 0, default=None)
            if best:
                cat = next(x for x in CATALOG if x["id"] == best["id"])
                badge = {"id": best["id"], "label": cat["badge"]["label"], "district": best["id"], "basis": "udyam",
                         "text": f"{cat['name']}: {best['lq']:.1f}× India's share of registered MSMEs"}
                counts["badge_udyam"] += 1
            else:
                counts["none"] += 1
        top = [{"naics": k, "emp": n_, "lq": q, "avg_pay": None, "oty_pct": None} for k, n_, q in mk.get("top_nic5", [])]
        top_census = [{"naics": k, "emp": w_, "lq": q} for k, w_, q in mf.get("top_classes", [])]
        out[c["id"]] = {"emp": u.get("total"), "avg_pay": None, "counties": None, "top": top, "top_census": top_census,
                        "makers": mk.get("units"), "mfg_workers": mf.get("workers"),
                        "products": products, "districts": ranked, "badge": badge}
    write_web("districts.json", {
        "version": 1, "vintage": "ODOP V33 (31 December 2025); Udyam registrations FY2021-22 to FY2025-26; Census 2011 B-18", "year": 2025,
        "sources": ["odop", "udyam_districts", "udyam_register", "census2011_b18"],
        "rule": {"min_lq": MIN_LQ, "min_count": MIN_COUNT, "max_per_city": MAX_PER_CITY, "text": RULE_TEXT,
                 "county_note": ""},
        "catalog": CATALOG,
        "industries": {**{k: {"title": v} for k, v in names.items() if len(k) == 4},
                       **{k: {"title": v} for k, v in (national_register() or {}).get("names", {}).items()}},
        "nic_divisions": {k: v for k, v in names.items() if len(k) == 2}, "national": {"emp": nu.get("total"), "avg_pay": None, "shares": nat_share},
        "cities": out,
    })
    print(f"    {len(out)} cities: badges from ODOP {counts['badge_odop']}, from Census {counts.get('badge_census', 0)}, from Udyam {counts['badge_udyam']}, "
          f"none {counts['none']}; districts per city ≈ {sum(len(v['districts']) for v in out.values()) / max(len(out), 1):.1f}")


def check(web_dir):
    p = web_dir / "districts.json"
    if not p.exists():
        return [("NOTE", "districts.json missing (optional)")]
    d = json.loads(p.read_text())
    ids = {c["id"] for c in d["catalog"]}
    bad = [cid for cid, row in d["cities"].items() if any(x["id"] not in ids for x in row["districts"])]
    lines = [("FAIL" if bad else "PASS", f"every city district is in the catalog" + (f"; not: {bad[:5]}" if bad else ""))]
    nob = sum(1 for row in d["cities"].values() if not row["badge"])
    lines.append(("NOTE", f"{len(d['cities'])} cities, {nob} without a badge"))
    return lines
