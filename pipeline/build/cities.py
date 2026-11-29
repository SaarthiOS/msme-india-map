"""Cities (cities.json) and the national profile (nation.json).

India fork. India has no metro delineation like the US CBSAs, so a city on this map is a **district**, the unit every
Indian statistic is published for, named after and placed at its largest town (GeoNames). A few metros that span
several districts are merged (`METROS`, published in nation.json as `city_rule`). Like a CBSA, a city's footprint is
the hexes its districts hold.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from ..core.store import load_interim, write_web
from ..sources.india_boundaries import STATES, norm
from .economy import GI_KINDS, MFG_FAMILIES, YIELDS, add, blank, national_acc, national_register, profile
from .india import World, dnorm

REQUIRES = ["_world", "_districts", "geonames", "census2011", "udyam_districts", "asuse_districts", "india_boundaries",
            "sfurti", "gi_registry", "census2011_b18", "mse_cdp", "asuse_states",
            "udyam_live_districts", "udyam_units_2021", "udyam_register"]
PRODUCES = ["cities.json", "nation.json"]

PEERS = 5
CAPITAL = "DL-delhi"
# Metros merged from several districts: id → (name, state, [normalised geoBoundaries district names] or "*" = all).
METROS = {
    "DL-delhi": ("Delhi", "DL", "*"),
    "MH-mumbai": ("Mumbai", "MH", ["mumbai", "mumbaisuburban"]),
    "TG-hyderabad": ("Hyderabad", "TG", ["hydrabad", "medchal", "rangareddy"]),
    # The Udyam annexure reports Puducherry's Mahe and Yanam inside "Pondicherry" (Karaikal is listed on its own)
    "PY-puducherry": ("Puducherry", "PY", ["puducherry", "mahe", "yanam"]),
}
CITY_RULE = (
    "A city is a district (the 735 districts of 2021 on the map), named after and placed at the most populous town "
    "inside it (GeoNames), or after the district itself when that town holds under 10% of its people. Four cities span several districts: Delhi (all 11 districts of the NCT), Mumbai (Mumbai and "
    "Mumbai Suburban), Hyderabad (Hyderabad, Medchal-Malkajgiri and Rangareddy) and Puducherry (Puducherry, Mahe and "
    "Yanam, which the Udyam figures report together). A union territory's district smaller than a hex (Chandigarh, "
    "Puducherry's districts, Daman and Diu, Lakshadweep) takes the hex nearest its centre, so every UT is on the map. "
    "A district smaller than a hex takes the hex that holds most of it, so it is still a city of its own (Kolkata, "
    "Chennai), unless that hex is its neighbour's only one, in which case it joins the neighbour."
)
RANK_KEYS = ["msmes"] + [y["key"] for y in YIELDS]
RURAL_TOWN_SHARE = 0.10  # a district whose largest town holds less than this share of its people is named after itself
# Display names: geoBoundaries spellings, and towns whose GeoNames entry is outranked by a sub-district of the city.
DISTRICT_DISPLAY = {"North Twenty Four Parganas": "North 24 Parganas", "South Twenty Four Parganas": "South 24 Parganas",
                    "Hydrabad": "Hyderabad"}
NAME_OVERRIDE = {"KL-ernakulam": "Kochi"}
# District headquarters of the official-map districts the 2021 file does not draw (see build/world.py), lon/lat.
OFFICIAL_HQ = {"JK-muzaffarabad": ("Muzaffarabad", 73.4711, 34.3700), "JK-mirpur": ("Mirpur", 73.7304, 33.1478),
               # GeoNames gives a Puducherry suburb (Gundupalaiyam) 3 lakh people, which made it the district's
               # largest town: the city is the district headquarters instead
               "TN-viluppuram": ("Viluppuram", 79.4930, 11.9390),
               # UT districts whose hex also holds a bigger town of the neighbouring state (Vapi, Gujarat): the city is
               # the district headquarters, drawn at its own size (Census 2011 town population)
               "DH-daman": ("Daman", 72.8328, 20.4140, 44282),
               "PY-puducherry": ("Puducherry", 79.8083, 11.9416, 244377),  # not Cuddalore (Tamil Nadu), in its hex
               "LD-lakshadweep": ("Kavaratti", 72.6369, 10.5626, 11221)}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def add_ranks(cities: list[dict]) -> None:
    def value(c, key):
        return (c.get("udyam") or {}).get("total") if key == "msmes" else c["yields"].get(key)

    for c in cities:
        c["ranks"] = {}
    for key in RANK_KEYS:
        have = sorted((c for c in cities if value(c, key) is not None), key=lambda c: -value(c, key))
        for r, c in enumerate(have, 1):
            c["ranks"][key] = r
        for c in cities:
            c["ranks"].setdefault(key, None)
    size = [max(((c.get("udyam") or {}).get("total") or 1), 1) for c in cities]  # peers: cities with as many MSMEs
    for i, c in enumerate(cities):
        lp = math.log(size[i])
        near = sorted((abs(math.log(size[j]) - lp), j) for j in range(len(cities)) if j != i)
        c["peers"] = [cities[j]["id"] for _, j in near[:PEERS]]


def build() -> None:
    w = World()
    dd = load_interim("_districts")
    districts = dd["districts"]
    geo = load_interim("geonames")
    names_by_abbr = {abbr: name for abbr, _, name in STATES}

    # --- groups of districts ------------------------------------------------------------------------------------
    group_of: dict[int, str] = {}
    meta: dict[str, dict] = {}
    for mid, (mname, st, members) in METROS.items():
        for d, rec in enumerate(districts):
            if rec["state"] == st and (members == "*" or dnorm(rec["name"]) in members):
                group_of[d] = mid
        meta[mid] = {"name": mname, "metro_merge": True, "state": st}
    for d, rec in enumerate(districts):
        if d in group_of or rec["state"] is None or rec["name"].upper() == "DATA NOT AVAILABLE":
            continue
        cid = f"{rec['state']}-{slug(rec['name'])}"
        group_of[d] = cid
        meta[cid] = {"name": None, "metro_merge": False, "state": rec["state"]}

    # footprint: hexes whose own district is in the group
    footprint: dict[str, list[int]] = {}
    for i in w.land:
        d = w.county[i]
        if d in group_of:
            footprint.setdefault(group_of[d], []).append(i)
    # A district too small to own a hex takes the hex holding most of its samples (a city of its own, like Kolkata),
    # unless that hex is its neighbour's only one; then it joins that neighbour.
    for d, cid in sorted(group_of.items(), key=lambda kv: -(districts[kv[0]]["census"].get("pop") or 0)):
        if cid in footprint:
            continue
        hits = Counter(i for i in w.land for k in w.samples[i] if k == d)
        if not hits:
            group_of.pop(d)
            continue
        cell = hits.most_common(1)[0][0]
        host = next((g for g, cells in footprint.items() if cell in cells), None)
        if host is not None and len(footprint[host]) > 1:
            footprint[host].remove(cell)
            footprint[cid] = [cell]
        elif host is not None:
            group_of[d] = host
        else:
            group_of.pop(d)
    members: dict[str, list[int]] = {}
    for d, cid in group_of.items():
        members.setdefault(cid, []).append(d)

    # --- banner position: the most populous GeoNames place inside the footprint ----------------------------------
    places_by_cell: dict[int, list[dict]] = {}
    for p in geo["places"]:
        if p["code"] == "PPLX":  # a section of a city (a neighbourhood), not a town
            continue
        c = w.cell_of(p["lon"], p["lat"])
        if c >= 0 and w.owner[c] < 0:  # a coastal town whose point falls in a sea hex: its nearest land neighbour
            x, y = w.proj(p["lon"], p["lat"])
            land = [j for j in w.grid.neighbours(c) if w.owner[j] >= 0]
            c = min(land, key=lambda j: math.dist(w.grid.center(*w.grid.col_row(j)), (x, y))) if land else -1
        if c >= 0 and w.owner[c] >= 0:
            places_by_cell.setdefault(c, []).append(p)

    cities, cands = [], {}
    for cid, ds in members.items():
        fp = sorted(footprint.get(cid, []))
        if not fp:
            continue
        acc = blank()
        for d in ds:
            add(acc, districts[d])
        prof = profile(acc)
        cand = [p for c in fp for p in places_by_cell.get(c, [])]
        cands[cid] = cand
        top = max(cand, key=lambda p: (p["pop"], p["code"] in ("PPLC", "PPLA", "PPLA2")), default=None)
        # Prefer the town that gives the district its name (Chennai, Kolkata), or else the district seat (PPLA2), if
        # it is at least a third the size of the biggest town; look one ring beyond the footprint for the namesake.
        if top and len(ds) == 1:
            near = set(fp) | {j for i in fp for j in w.grid.neighbours(i)}
            dn = dnorm(districts[ds[0]]["name"])
            namesake = [p for c in near for p in places_by_cell.get(c, []) if dnorm(p["ascii"]) == dn]
            seat = [p for p in cand if p["code"] in ("PPLA", "PPLA2")]
            for pool in (namesake, seat):
                best = max(pool, key=lambda p: p["pop"], default=None)
                if best and best["pop"] * 3 >= top["pop"]:
                    top = best
                    break
        if cid == CAPITAL:
            top = next((p for p in cand if p["code"] == "PPLC"), top)
        dnames = sorted(districts[d]["name"] for d in ds)
        if meta[cid]["metro_merge"]:
            name = meta[cid]["name"]
            shown = [DISTRICT_DISPLAY.get(n, n) for n in dnames]
            full = f"{name}: {len(ds)} districts ({', '.join(shown)})" if len(ds) > 1 else f"{name} district"
        else:
            main = next((d for d in ds if dnorm(districts[d]["name"]) == dnorm(cid.split("-", 1)[1])), ds[0])
            dname = DISTRICT_DISPLAY.get(districts[main]["name"], districts[main]["name"])
            rural = not top or not prof["population"] or (top["pop"] or 0) < RURAL_TOWN_SHARE * prof["population"]
            name = NAME_OVERRIDE.get(cid) or (dname if rural else top["ascii"])
            others = sorted(DISTRICT_DISPLAY.get(districts[d]["name"], districts[d]["name"]) for d in ds if d != main)
            full = f"{dname} district" + (f" (with {', '.join(others)})" if others else "")
        if top:
            x, y = w.proj(top["lon"], top["lat"])
            cell = w.grid.cell_at(x, y)
        else:
            mx = sum(w.grid.center(*w.grid.col_row(i))[0] for i in fp) / len(fp)
            my = sum(w.grid.center(*w.grid.col_row(i))[1] for i in fp) / len(fp)
            cell = min(fp, key=lambda i: math.dist(w.grid.center(*w.grid.col_row(i)), (mx, my)))
            x, y = w.grid.center(*w.grid.col_row(cell))
        st = meta[cid]["state"]
        cities.append({
            "id": cid, "name": name, "full": f"{full}, {names_by_abbr.get(st, st)}", "states": [st],
            "metro": bool(top and top["pop"] >= 1_000_000) or meta[cid]["metro_merge"],
            "capital": cid == CAPITAL, "x": round(x, 1), "y": round(y, 1), "cell": cell,
            "town": {"name": top["ascii"], "population": top["pop"] or None, "geonames": top["id"]} if top else None,
            # India fork: the size the map art draws (skyline, spill into neighbouring hexes): the town's people, not
            # the whole district's (which is mostly rural); a merged metro is urban throughout.
            "art_population": prof["population"] if meta[cid]["metro_merge"] else (top["pop"] if top else 0) or 0,
            "districts": dnames, "counties": sorted(districts[d]["geoid"] for d in ds), "footprint": fp,
            **prof, "growth": None, "growth_years": None,
            # the SFURTI clusters and GI products of the city's districts, for the city panel
            "cluster_list": sorted(({k: r[k] for k in ("name", "sector", "artisans", "status")} for d in ds
                                    for r in districts[d].get("sfurti") or []), key=lambda r: -(r["artisans"] or 0)) or None,
            "gi_list": sorted(({"name": g["name"], "kind": g["kind"]} for d in ds for g in districts[d].get("gi") or []),
                              key=lambda g: g["name"]) or None,
            "cfc_list": [{k: r[k] for k in ("cluster", "status", "nic")} for d in ds for r in districts[d].get("cfc") or []] or None,
        })
    for c in cities:  # official-map districts (and a GeoNames error): named and placed at their headquarters
        if c["id"] in OFFICIAL_HQ:
            name, lon, lat, *pop = OFFICIAL_HQ[c["id"]]
            x, y = w.proj(lon, lat)
            cell = w.grid.cell_at(x, y)
            if cell not in c["footprint"]:
                cell = min(c["footprint"], key=lambda i: math.dist(w.grid.center(*w.grid.col_row(i)), (x, y)))
            # "full" stays the builder's: it names the district(s), which the town need not share (Kavaratti, Lakshadweep)
            c.update({"name": name, "x": round(x, 1), "y": round(y, 1),
                      "cell": cell, "town": {"name": name, "population": pop[0] if pop else None, "geonames": None}})
            if pop:
                c["art_population"] = pop[0]
    cities.sort(key=lambda c: -((c.get("udyam") or {}).get("total") or 0))  # banners: most MSMEs first

    # Two cities can pick the same town when a town's point falls in a neighbouring district's hex (Ghaziabad in
    # Gautam Buddha Nagar). The town's namesake district (else the bigger city) keeps it; the other takes its next
    # biggest town that no city uses and that passes the rural rule, else its district's name.
    names = Counter(c["name"] for c in cities)
    for name in [n for n, k in names.items() if k > 1]:
        group = [c for c in cities if c["name"] == name]
        keeper = next((c for c in group if any(dnorm(d) == dnorm(name) for d in c["districts"])), group[0])
        for c in group:
            if c is keeper or c["id"] in METROS or any(dnorm(d) == dnorm(name) for d in c["districts"]):
                continue  # same-named districts in different states (Aurangabad, Bilaspur …) keep their names
            taken_names = {x["name"] for x in cities}
            alt = next((q for q in sorted(cands.get(c["id"], []), key=lambda q: -q["pop"])
                        if q["ascii"] not in taken_names and (q["pop"] or 0) >= RURAL_TOWN_SHARE * (c["population"] or 0)), None)
            if alt:
                c["name"] = alt["ascii"]
                x, y = w.proj(alt["lon"], alt["lat"])
                c["x"], c["y"] = round(x, 1), round(y, 1)
                cell = w.grid.cell_at(x, y)
                if cell in c["footprint"]:
                    c["cell"] = cell
                c["town"] = {"name": alt["ascii"], "population": alt["pop"] or None, "geonames": alt["id"]}
                c["art_population"] = alt["pop"] or 0
            else:
                main = c["full"].split(" district")[0]
                c["name"] = main
                c["town"] = None
                c["art_population"] = 0
    dup = [n for n, k in Counter(c["name"] for c in cities).items() if k > 1]
    if dup:
        print(f"    names shared by districts in different states: {dup}")

    # one banner per hex where possible: a later (smaller) city whose cell is taken moves to its nearest free hex
    taken = set()
    for c in cities:
        if c["cell"] in taken or c["cell"] not in c["footprint"]:
            free = [i for i in c["footprint"] if i not in taken]
            if free:
                c["cell"] = min(free, key=lambda i: math.dist(w.grid.center(*w.grid.col_row(i)), (c["x"], c["y"])))
        taken.add(c["cell"])
    add_ranks(cities)
    write_web("cities.json", cities)

    # --- nation ----------------------------------------------------------------------------------------------------
    udyam = load_interim("udyam_districts")
    nat = national_acc()
    years = udyam["years"]
    write_web("nation.json", {
        "vintage": "Udyam FY" + years[0] + "–FY" + years[-1] + "; ASUSE 2025; SFURTI; GI Registry; Census 2011",
        "year": 2025,
        "gdp_vintage": "ASUSE 2025 (NSO), gross value added of informal non-farm enterprises",
        "country": "India",
        "nation": {**profile(nat), "growth": None, "growth_years": None},
        "yields": YIELDS,
        "gi_kinds": GI_KINDS,
        "mfg_families": MFG_FAMILIES,
        "nic5_names": (national_register() or {}).get("names", {}),
        "makers_vintage": "Udyam register (data.gov.in), " + str(load_interim("udyam_register").get("vintage", "")),
        "udyam_now_vintage": load_interim("udyam_live_districts").get("vintage"),
        "cohort_vintage": "Udyam registrations of May 2021 (1,06,834 units; data.gov.in)",
        "informal_mfg": load_interim("asuse_states")["national"],
        "informal_mfg_divisions": load_interim("asuse_states")["divisions"],
        "informal_mfg_vintage": load_interim("asuse_states").get("vintage") if isinstance(load_interim("asuse_states"), dict) else None,
        "nic_names": load_interim("census2011_b18")["names"],
        "mfg_vintage": "Census of India 2011, table B-18 (all manufacturing workers, MSMEs and large factories alike)",
        "city_rule": CITY_RULE,
        "udyam_years": years,
    })
    multi = [c["name"] for c in cities if len(c["districts"]) > 1]
    print(f"    {len(cities)} cities ({sum(c['metro'] for c in cities)} with a million-plus town); "
          f"multi-district: {multi[:12]}; largest: {[c['name'] for c in cities[:8]]}")
