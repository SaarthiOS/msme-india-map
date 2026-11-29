"""Resources: MSME clusters, cluster facility centres and GI-tagged craft products on the map (resources.json).

India fork of usaciv's resources.py (power plants, mines, oil and gas). India × MSME: two kinds of resource tile, both
MSME:

* SFURTI clusters (Ministry of MSME): traditional-industry clusters of artisans with common facilities (khadi, coir,
  handloom, handicraft, food processing …). Value: the cluster's artisans.
* MSE-CDP common facility centres (Ministry of MSME): shared machinery, testing and design centres built for
  clusters of small firms (foundries, brassware, rice mills, printing …).
* GI products (GI Registry): registered Geographical Indications that artisans and small producers make, in four map
  types (handloom & textile, handicraft, foodstuff, manufactured). Agricultural and natural GIs are left out. Only
  GIs whose name places them in a district are drawn; the rest are listed at state level (states.json).

A district's items are spread over its hexes, nearest its city first, skipping the city's own hex while there is
room, so its banner does not hide them.
"""

from __future__ import annotations

import json
import math

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from .economy import FAMILY_OF, MFG_FAMILIES
from .india import World

FAMILY_NAME = {f["id"]: f["name"] for f in MFG_FAMILIES}

REQUIRES = ["_world", "_districts", "cities.json", "sfurti", "gi_registry", "mse_cdp"]
PRODUCES = ["resources.json"]

SRC_S, SRC_G = "sfurti", "gi_registry"


def _t(id, name, category, emoji, color, unit, description, source):
    return {"id": id, "name": name, "category": category, "emoji": emoji, "icon": f"r-{id}", "color": color,
            "unit": unit, "description": description, "source": source}


TYPES = [
    _t("cluster", "SFURTI cluster", "cluster", "🛖", "#4fb3a0", "artisans",
       "A traditional-industry cluster funded under SFURTI (Ministry of MSME): artisans sharing common facilities "
       "(khadi, coir, handloom, handicraft, food processing, bamboo, honey …). Value: the cluster's artisans.", SRC_S),
    _t("cfc", "Cluster facility centre", "cluster", "🏗️", "#e0a03c", None,
       "A common facility centre (shared machinery, testing, design or tool room) built for a cluster of micro and "
       "small enterprises under the MSE Cluster Development Programme (Ministry of MSME), completed or ongoing.",
       "mse_cdp"),
    _t("gi_textile", "GI handloom & textile", "gi", "🧶", "#d65d8a", None,
       "A registered Geographical Indication for a handloom or textile craft (sarees, shawls, embroidery, carpets) "
       "made by weavers and artisans of the place it names.", SRC_G),
    _t("gi_craft", "GI handicraft", "gi", "🏺", "#c98a3c", None,
       "A registered Geographical Indication for a handicraft (metalware, woodwork, pottery, toys, paintings) made by "
       "artisans of the place it names.", SRC_G),
    _t("gi_food", "GI foodstuff", "gi", "🍬", "#e07a3c", None,
       "A registered Geographical Indication for a prepared food (sweets, snacks, spirits) made by small producers of "
       "the place it names.", SRC_G),
    _t("gi_manufactured", "GI manufactured good", "gi", "🧴", "#7fa7c9", None,
       "A registered Geographical Indication in the 'manufactured goods' class (soaps, oils, liquor, musical "
       "instruments).", SRC_G),
]
RANK = {t["id"]: k for k, t in enumerate(TYPES)}
GI_TYPE = {"textile": "gi_textile", "craft": "gi_craft", "food": "gi_food", "manufactured": "gi_manufactured"}
SUMMARY_NOTE = ("Clusters are every SFURTI cluster and MSE-CDP common facility centre matched to a district. GI products are those whose name places them "
                "in a district; GIs named after a whole state or a community are counted at state level only.")


def _money(v):
    if not v:
        return None
    return f"₹{v / 1e7:.2f} Cr" if v >= 1e7 else f"₹{v / 1e5:.0f} L"


def build() -> None:
    w = World()
    dd = load_interim("_districts")["districts"]
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    city_of_geoid = {g: c for c in cities for g in c["counties"]}
    banner = {c["cell"] for c in cities}
    hexes: dict[int, list[int]] = {}
    for i in w.land:
        if w.county[i] >= 0:
            hexes.setdefault(w.county[i], []).append(i)

    items = []
    for k, d in enumerate(dd):
        mine = [("cluster", r) for r in sorted(d.get("sfurti") or [], key=lambda r: -(r["artisans"] or 0))]
        mine += [("cfc", r) for r in d.get("cfc") or []]
        mine += [(GI_TYPE[g["kind"]], g) for g in sorted(d.get("gi") or [], key=lambda g: g["name"])]
        if not mine:
            continue
        city = city_of_geoid.get(d["geoid"])
        cells = hexes.get(k) or ([city["cell"]] if city else [])
        if not cells:
            continue
        cx, cy = (city["x"], city["y"]) if city else w.grid.center(*w.grid.col_row(cells[0]))
        order = sorted(cells, key=lambda i: (i in banner, math.dist(w.grid.center(*w.grid.col_row(i)), (cx, cy))))
        for n, (t, r) in enumerate(mine):
            cell = order[n % len(order)]
            x, y = w.grid.center(*w.grid.col_row(cell))
            if t == "cluster":
                bits = [r["sector"], f"{int(r['artisans']):,} artisans" if r["artisans"] else None,
                        f"{_money(r['grant_inr'])} central grant" if r["grant_inr"] else None,
                        (r["status"] or "").lower() or None, f"approved {r['year']}" if r["year"] else None]
                items.append({"type": t, "name": r["name"], "value": round(r["artisans"]) if r["artisans"] else None,
                              "detail": " · ".join(b for b in bits if b), "sector": r["sector"]})
            elif t == "cfc":
                fam = FAMILY_NAME.get(FAMILY_OF.get(r["nic"])) if r.get("nic") else None
                items.append({"type": t, "name": r["cluster"], "value": None,
                              "detail": " · ".join(x for x in ("completed" if r["status"] == "completed" else "ongoing",
                                                             fam, "MSE-CDP common facility centre") if x)})
            else:
                items.append({"type": t, "name": r["name"], "value": None,
                              "detail": f"Registered GI ({r['goods'].lower()}), application {r['app']}"})
            items[-1].update({"x": round(x, 1), "y": round(y, 1), "cell": cell, "state": d["state"],
                              "cbsa": city["id"] if city else None, "district": d["name"]})
    items.sort(key=lambda it: (RANK[it["type"]], -(it["value"] or 0), it["name"]))
    present = {it["type"] for it in items}
    types = [t for t in TYPES if t["id"] in present]
    national = {t["id"]: {"count": 0, "value": 0, "unit": t["unit"]} for t in types}
    states: dict[str, dict] = {}
    for it in items:
        unit = national[it["type"]]["unit"]
        for row in (national[it["type"]],
                    states.setdefault(it["state"], {}).setdefault(it["type"], {"count": 0, "value": 0, "unit": unit})):
            row["count"] += 1
            row["value"] += it["value"] or 0
    write_web("resources.json", {"types": types, "items": items,
                                 "summary": {"note": SUMMARY_NOTE, "national": national,
                                             "states": dict(sorted(states.items()))}})
    print("    " + ", ".join(f"{t} {v['count']}" for t, v in national.items()))
