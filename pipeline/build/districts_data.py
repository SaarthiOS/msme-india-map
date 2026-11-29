"""Every figure joined onto the map's 735 districts (2021), plus per-hex spreads of the Census 2011 counts.

India fork builder. Produces the `_districts` interim that cities, states and lenses read:

* Census 2011 counts, spread from the 640 Census 2011 districts to hexes (in proportion to each district's sample
  points, for the lenses) and to today's 2021 districts through an area crosswalk: a 3 km lattice over every Indian
  hex is located in both district layers, and a 2011 district's count is shared out in proportion to its lattice
  points in each 2021 district (uniform density inside a 2011 district is the one assumption);
* Udyam registrations (FY2021-22 … FY2025-26), whose 781 districts of 2026 are matched to the 2021 districts by name,
  rename table, spelling or GeoNames (a district created after 2021 is filed under the one it was carved from);
* ASUSE 2025 district estimates, matched the same way.
"""

from __future__ import annotations


import math
import re
from collections import Counter, defaultdict

from ..core.geo import Shape, ShapeIndex
from ..core.store import load_interim, save_interim
from ..sources.india_boundaries import STATES
from .economy import CENSUS_FIELDS, UDYAM_KEYS, asuse_values, census_values
from .india import DistrictMatcher, World, dnorm
from .nic import classify
from .economy import add_register

REQUIRES = ["_world", "census2011", "geonames", "udyam_districts", "asuse_districts", "india_boundaries", "odop",
            "sfurti", "gi_registry", "census2011_b18", "mse_cdp", "udyam_live_districts", "udyam_units_2021",
            "udyam_register"]
LATTICE_KM = 3.0
PRODUCES = ["_districts"]


def crosswalk(w: World) -> dict[int, dict[int, float]]:
    """{2011 district index: {2021 district index: share of its area}} from a LATTICE_KM lattice over Indian hexes.

    A 2011 district too small to catch a lattice point goes wholly to the 2021 district at its outline's mean point.
    """
    bounds = load_interim("india_boundaries")
    proj = w.proj
    shape = lambda rings: Shape([[proj(lon, lat) for lon, lat in r] for r in rings])  # noqa: E731
    d21 = sorted(bounds["districts"], key=lambda c: c["geoid"])
    d11 = sorted(bounds["districts_2011"], key=lambda c: (c["code"] is None, c["code"] or ""))
    assert [c["geoid"] for c in d21] == w.geoids and [c["code"] for c in d11] == w.codes2011
    idx21 = ShapeIndex([shape(c["rings"]) for c in d21], cell_km=60)
    idx11 = ShapeIndex([shape(c["rings"]) for c in d11], cell_km=60)
    r, step = w.grid.radius, LATTICE_KM
    n = int(r / step) + 1
    lattice = [((ix + 0.5) * step, (iy + 0.5) * step) for ix in range(-n, n) for iy in range(-n, n)
               if abs((ix + 0.5) * step) <= math.sqrt(3) / 2 * r and abs((iy + 0.5) * step) <= r - abs((ix + 0.5) * step) / math.sqrt(3)]
    counts: dict[int, Counter] = defaultdict(Counter)
    for i in w.land:
        cx, cy = w.grid.center(*w.grid.col_row(i))
        for ox, oy in lattice:
            a = idx11.locate(cx + ox, cy + oy)
            if a >= 0:
                b = idx21.locate(cx + ox, cy + oy)
                if b >= 0:
                    counts[a][b] += 1
    out = {a: {b: n / sum(c.values()) for b, n in c.items()} for a, c in counts.items()}
    for a, c in enumerate(d11):
        if a in out or not c["rings"]:
            continue
        ring = c["rings"][0]
        b = idx21.locate(*proj(sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)))
        if b >= 0:
            out[a] = {b: 1.0}
    print(f"    crosswalk: {len(lattice)} lattice points per hex; {len(out)} of {len(d11)} Census 2011 districts placed")
    return out


# GI goods classes made by artisans and small producers. Agricultural and natural GIs (Darjeeling tea, Basmati,
# Makrana marble) are farm and quarry products, not MSME goods, and are left out.
GI_GOODS = ("Handicraft", "Manufactured", "Food Stuff")
TEXTILE = re.compile(r"sar(ee|i)s?\b|silk|textile|fabric|weav|handloom|shawl|carpet|rug|durr?ie|dhurr?ie|embroider|"
                     r"khadi|cotton|ikat|kalamkari|chikan|phulkari|jamdani|tussar|tussah|muga|\beri\b|patola|bandhani|"
                     r"bandhej|ajrakh|block print|mekhela|chadar|chaddar|phanek|puan|shawl|kasuti|lungi|dupatta|"
                     r"pochampally|paithani|chanderi|maheshwari|baluchari|tangail|dhaniakhali|kantha|zari|zardozi|"
                     r"applique|toda|wool|pashmina|tweed|gamcha|mat\b|mats\b", re.I)
# Words in GI names that are crafts or goods, not places (never matched against district and town names).
GI_STOP = {"art", "arts", "craft", "crafts", "work", "works", "metal", "brass", "bell", "silver", "gold", "wood", "wooden",
           "stone", "clay", "toys", "toy", "paintings", "painting", "silk", "sarees", "saree", "sari", "saris", "cotton",
           "handloom", "handlooms", "textile", "textiles", "fabric", "fabrics", "shawl", "shawls", "carpet", "carpets",
           "pottery", "terracotta", "products", "product", "the", "and", "of", "with", "logo", "black", "white", "red",
           "blue", "green", "golden", "royal", "traditional", "hand", "made", "handmade", "ware", "lacquer", "lac", "jute",
           "bamboo", "cane", "leather", "mat", "mats", "embroidery", "dolls", "doll", "masks", "mask", "jewellery",
           "sweet", "sweets", "halwa", "laddu", "rasgulla", "peda", "mithai", "pickle", "papad", "chikki", "bidi",
           "india", "indian", "temple", "copper", "iron", "glass", "bangles", "agarbatti", "incense", "rice", "tea",
           "coffee", "honey", "tribal", "folk", "kerala", "kashmir", "tamil", "nadu", "andhra", "bengal", "odisha",
           "orissa", "pradesh", "gujarat", "rajasthan", "assam", "punjab", "haryana", "bihar", "manipur", "mizo",
           "naga", "sikkim", "tripura", "goa", "karnataka", "maharashtra", "telangana", "uttarakhand", "himachal",
           "jharkhand", "chhattisgarh", "ladakh", "meghalaya", "arunachal", "kangra", "central", "south", "north",
           "east", "west", "new", "old", "great", "small"}


# Place names a GI spells differently from the district (old names, adjectives).
GI_ALIAS = {"banaras": "varanasi", "banarasi": "varanasi", "benarasi": "varanasi", "bardhaman": "purbabardhaman",
            "burdwan": "purbabardhaman", "kutch": "kachchh", "kachchhi": "kachchh", "mysore": "mysuru",
            "bikaneri": "bikaner", "jaipuri": "jaipur", "lucknowi": "lucknow", "kannauji": "kannauj",
            "payyannur": "kannur", "miraj": "sangli", "sawantwadi": "sindhudurg", "molakalmuru": "chitradurga",
            "thirubuvanam": "thanjavur", "udangudi": "thoothukkudi", "vilachery": "madurai", "kuchai": "saraikelakharsawan",
            "kani": "budgam", "kushmandi": "dakshindinajpur", "chanderi": "ashoknagar", "maheshwari": "khargone",
            "maheshwar": "khargone", "paithani": "chhatrapatisambhajinagar", "paithan": "chhatrapatisambhajinagar",
            "pochampally": "yadadribhuvanagiri", "bhavani": "erode", "arani": "tiruvannamalai",
            "kancheepuram": "kanchipuram", "kanchipuram": "kanchipuram", "srikalahasthi": "tirupati",
            "dharmavaram": "anantapur", "venkatagiri": "tirupatti"}


def gi_kind(r: dict) -> str:
    """Map type of a GI product: textile (handloom and textile crafts), craft, food or manufactured."""
    if r["goods"] == "Food Stuff":
        return "food"
    if r["goods"] == "Manufactured":
        return "textile" if TEXTILE.search(r["name"]) else "manufactured"
    return "textile" if TEXTILE.search(r["name"]) else "craft"


def gi_place(matcher, state: str, name: str) -> int | None:
    """The 2021 district a GI's name places it in ("Moradabad Metal Craft" → Moradabad), or None (a state-wide or
    tribal name). Phrases of 1-3 words are tried longest first: a district name in the state, else a GeoNames town of
    5,000+ people (or a district point) inside the state. Craft and goods words are never tried as places."""
    words = [x for x in re.split(r"[^A-Za-z]+", name) if x]
    table = matcher.by_state.get(state, {})
    for n in (3, 2, 1):
        for i in range(len(words) - n + 1):
            phrase = words[i:i + n]
            if any(x.lower() in GI_STOP for x in phrase) or sum(len(x) for x in phrase) < 4:
                continue
            key = dnorm(" ".join(phrase))
            for k in (key, GI_ALIAS.get(key)):
                if k and k in table:
                    return table[k]
            alias = GI_ALIAS.get(key)
            if alias:  # an alias that is a 2021 district name in another spelling ("mysuru" for Mysore)
                close = [v for kk, v in table.items() if kk.startswith(alias[:6])]
                if len(close) == 1:
                    return close[0]
            hits = [v for kk, v in table.items() if len(key) >= 6 and (kk.endswith(key) or kk.startswith(key))]
            if len(hits) == 1:  # "Bardhaman" → Purba Bardhaman when only one district holds the name
                return hits[0]
            for lon, lat, pop in sorted(matcher.points.get(key, []), key=lambda p: -p[2]):
                if pop < 5000:
                    break
                c = matcher.w.cell_of(lon, lat)
                if c >= 0 and matcher.w.owner[c] >= 0 and matcher.w.county[c] >= 0:
                    d = matcher.w.county[c]
                    if matcher.abbr_of_code.get(matcher.w.dstate[d]) == state:
                        return d
    return None


def build() -> None:
    w = World()
    census = load_interim("census2011")
    abbr_of_code = {code: abbr for abbr, code, _ in STATES}
    matcher = DistrictMatcher(w, abbr_of_code, load_interim("geonames"))

    # --- Census 2011: per-hex spreads (lenses) and an area crosswalk to the 2021 districts -----------------------
    by2011 = {code: census_values(row) for code, row in census["districts"].items()}
    cell_fields = {}
    for key in CENSUS_FIELDS:
        cells = w.spread_2011({code: v[key] for code, v in by2011.items() if v[key] is not None})
        cell_fields[key] = [round(v, 1) if v is not None else None for v in cells]
    xwalk = crosswalk(w)
    dist_census = [dict() for _ in w.geoids]
    for k, shares in xwalk.items():
        vals = by2011.get(w.codes2011[k])
        if vals is None:
            continue
        for d, share in shares.items():
            for key, v in vals.items():
                if v is not None:
                    dist_census[d][key] = dist_census[d].get(key, 0.0) + v * share
    for d in range(len(w.geoids)):
        for key in CENSUS_FIELDS:
            dist_census[d].setdefault(key, None)
    kept = sum(v for v in cell_fields["pop"] if v)
    in_d = sum(c["pop"] or 0 for c in dist_census)
    print(f"    Census 2011 population: {kept / census['nation']['TOT_P']:.2%} on hexes, "
          f"{in_d / census['nation']['TOT_P']:.2%} in 2021 districts")

    # --- Udyam (FY2021-22 … FY2025-26) ------------------------------------------------------------------------
    udyam = load_interim("udyam_districts")
    dist_udyam: dict[int, dict] = {}
    dist_years: dict[int, dict] = {}
    how, unmatched = Counter(), set()
    for r in udyam["rows"]:
        d, h = matcher.match(r["state"], r["district"])
        how[h] += 1
        if d is None:
            unmatched.add(f"{r['state']}: {r['district']}")
            continue
        acc = dist_udyam.setdefault(d, {k: 0 for k in UDYAM_KEYS})
        for k in UDYAM_KEYS:
            acc[k] += r[k]
        yrs = dist_years.setdefault(d, {})
        yrs[r["year"]] = yrs.get(r["year"], 0) + r["total"]
    print(f"    Udyam rows matched: {dict(how)}; unmatched districts: {sorted(unmatched)}")

    # --- ASUSE 2025 ---------------------------------------------------------------------------------------------
    asuse = load_interim("asuse_districts")
    dist_asuse: dict[int, dict] = {}
    how_a, unmatched_a = Counter(), []
    for st, rows in asuse["states"].items():
        names = Counter(r["district"] for r in rows)
        for r in rows:
            d, h = (None, "duplicate name") if names[r["district"]] > 1 else matcher.match(st, r["district"])
            how_a[h] += 1
            if d is None:
                unmatched_a.append(f"{st}: {r['district']}")
                continue
            v = asuse_values(r)
            acc = dist_asuse.get(d)
            dist_asuse[d] = v if acc is None else {k: (None if acc[k] is None or v[k] is None else acc[k] + v[k])
                                                   for k in v}
    print(f"    ASUSE rows matched: {dict(how_a)}; unmatched: {unmatched_a}")

    # --- ODOP products (districts of 2025; several may fall in one 2021 district) -------------------------------
    dist_odop: dict[int, list] = {}
    how_o, unmatched_o = Counter(), set()
    for r in load_interim("odop")["rows"]:
        d, h = matcher.match(r["state"], r["district"])
        how_o[h] += 1
        if d is None:
            unmatched_o.add(f"{r['state']}: {r['district']}")
            continue
        dist_odop.setdefault(d, []).append({**{k: r[k] for k in ("product", "category", "sector", "district")},
                                            "nic": classify(r["product"], r["sector"])})
    print(f"    ODOP rows matched: {dict(how_o)}; unmatched: {sorted(unmatched_o)}")

    # --- Census 2011 B-18: manufacturing workers by NIC, carried to 2021 districts by the same area crosswalk ------
    from .economy import add_mfg  # noqa: PLC0415
    b18 = load_interim("census2011_b18")["districts"]
    dist_mfg: list = [None] * len(w.geoids)
    for k, shares in xwalk.items():
        rec = b18.get(w.codes2011[k])
        if rec is None:
            continue
        for d, share in shares.items():
            part = {"div": {c: [v[0] * share, v[1] * share] for c, v in rec["div"].items()},
                    "grp": {c: v * share for c, v in rec["grp"].items()}, "cls": {c: v * share for c, v in rec["cls"].items()}}
            dist_mfg[d] = add_mfg(dist_mfg[d], part)
    for d, m in enumerate(dist_mfg):
        if m:
            dist_mfg[d] = {"div": {c: [round(a, 1), round(b, 1)] for c, (a, b) in m["div"].items()},
                           "grp": {c: round(v, 1) for c, v in m["grp"].items() if v >= 0.5},
                           "cls": {c: round(v, 1) for c, v in m["cls"].items() if v >= 0.5}}
    mfg_tot = sum(sum(v[0] for v in m["div"].values()) for m in dist_mfg if m)
    print(f"    Census 2011 B-18 manufacturing workers in 2021 districts: {mfg_tot:,.0f} "
          f"({sum(1 for m in dist_mfg if m)} districts)")

    # --- Udyam via data.gov.in: LGD district codes → 2021 districts, then the three Udyam aggregates -------------
    from ..sources.india_boundaries import state_row  # noqa: PLC0415
    from ..sources.udyam_api import merge as merge_units  # noqa: PLC0415
    live = load_interim("udyam_live_districts")["districts"]
    lg_to_d: dict[str, int] = {}
    how_l, unmatched_l = Counter(), []
    for code, row in live.items():
        st = state_row(row.get("state") or "")
        d, h = matcher.match(st[0], row.get("district") or "") if st else (None, "no state")
        how_l[h] += 1
        if d is None:
            unmatched_l.append(f"{row.get('state')}: {row.get('district')} ({code})")
        else:
            lg_to_d[code] = d
    print(f"    Udyam LGD districts matched: {dict(how_l)}; unmatched: {unmatched_l[:12]}")
    dist_now: dict[int, dict] = {}
    for code, row in live.items():
        d = lg_to_d.get(code)
        if d is None:
            continue
        acc = dist_now.setdefault(d, {})
        for kind in ("total", "manufacturing", "services"):
            for k, v in (row.get(kind) or {}).items():
                acc.setdefault(kind, {}).setdefault(k, 0)
                acc[kind][k] += v
    dist_units: dict[int, dict] = {}
    for code, rec in load_interim("udyam_units_2021")["districts"].items():
        d = lg_to_d.get(code)
        if d is not None:
            dist_units[d] = merge_units(dist_units.get(d), rec)
    dist_reg: dict[int, dict] = {}
    for code, rec in load_interim("udyam_register")["districts"].items():
        d = lg_to_d.get(code)
        if d is not None:
            dist_reg[d] = add_register(dist_reg.get(d), rec)
    print(f"    Udyam to date for {len(dist_now)} districts; 2020-21 units for {len(dist_units)}; register for {len(dist_reg)}")

    # --- MSE-CDP common facility centres (Ministry of MSME) -------------------------------------------------------
    dist_cfc: dict[int, list] = {}
    how_c, unmatched_c = Counter(), []
    for r in load_interim("mse_cdp")["cfcs"]:
        if not r["cluster"]:
            continue
        d, h = matcher.match(r["state"], r["district"])
        if d is None:  # the "district" is sometimes the cluster's town: try the town in the cluster name
            for part in reversed(r["cluster"].split(",")[1:]):
                d, h = matcher.match(r["state"], part.strip())
                if d is not None:
                    break
        how_c[h] += 1
        if d is None:
            unmatched_c.append(f"{r['state']}: {r['district']}")
            continue
        dist_cfc.setdefault(d, []).append({"cluster": r["cluster"], "status": r["status"], "nic": classify(r["cluster"])})
    print(f"    MSE-CDP CFCs matched: {dict(how_c)}; unmatched: {unmatched_c}")

    # --- SFURTI clusters (Ministry of MSME) ------------------------------------------------------------------------
    dist_sfurti: dict[int, list] = {}
    how_s, unmatched_s = Counter(), set()
    for r in load_interim("sfurti")["clusters"]:
        d, h = matcher.match(r["state"], r["district"])
        how_s[h] += 1
        if d is None:
            unmatched_s.add(f"{r['state']}: {r['district']}")
            continue
        dist_sfurti.setdefault(d, []).append({k: r[k] for k in ("name", "sector", "artisans", "grant_inr", "cost_inr",
                                                                "year", "status", "agency")})
    print(f"    SFURTI clusters matched: {dict(how_s)}; unmatched: {sorted(unmatched_s)}")

    # --- GI products made by artisans and small producers (place named in the GI) ------------------------------
    dist_gi: dict[int, list] = {}
    state_gi: dict[str, list] = {}
    how_g = Counter()
    for r in load_interim("gi_registry")["gis"]:
        if r["goods"] not in GI_GOODS or not r["abbr"]:
            continue
        item = {"name": r["name"], "goods": r["goods"], "kind": gi_kind(r), "app": r["app"]}
        d = gi_place(matcher, r["abbr"], r["name"])
        how_g["district" if d is not None else "state only"] += 1
        if d is None:
            state_gi.setdefault(r["abbr"], []).append(item)
        else:
            dist_gi.setdefault(d, []).append(item)
    print(f"    GI products (handicraft, manufactured, foodstuff): {dict(how_g)}")

    districts = []
    for d, (geoid, name, scode) in enumerate(zip(w.geoids, w.names, w.dstate)):
        c = dist_census[d]
        districts.append({
            "geoid": geoid, "name": name, "state": abbr_of_code.get(scode),
            "census": {k: (round(v, 1) if v is not None else None) for k, v in c.items()},
            "udyam": dist_udyam.get(d), "udyam_years": dist_years.get(d), "asuse": dist_asuse.get(d),
            "odop": dist_odop.get(d), "sfurti": dist_sfurti.get(d), "gi": dist_gi.get(d), "mfg": dist_mfg[d], "cfc": dist_cfc.get(d),
            "udyam_now": dist_now.get(d), "udyam_units": dist_units.get(d), "udyam_reg": dist_reg.get(d),
        })
    save_interim("_districts", {
        "districts": districts,
        "state_gi": state_gi,
        "cells": cell_fields,
        "matching": {"udyam": dict(how), "udyam_unmatched": sorted(unmatched), "asuse": dict(how_a),
                     "asuse_unmatched": unmatched_a, "odop": dict(how_o), "odop_unmatched": sorted(unmatched_o),
                     "sfurti": dict(how_s), "sfurti_unmatched": sorted(unmatched_s), "gi": dict(how_g),
                     "cfc": dict(how_c), "cfc_unmatched": unmatched_c,
                     "udyam_lgd": dict(how_l), "udyam_lgd_unmatched": unmatched_l},
    })
    print(f"    {len(districts)} districts; Udyam for {len(dist_udyam)}, ASUSE for {len(dist_asuse)}")
