"""States and union territories: the same MSME profile as a city, plus the live Udyam totals and a label anchor.

India fork of usaciv's states.py. The profile sums the state's districts (see districts_data.py), so figures follow
today's state lines (Telangana, Ladakh). Udyam's state table (cumulative, with the informal micro enterprises on the
Udyam Assist Platform) is added as published; GI products that no district name places are added at state level.
The label anchor algorithm is upstream's, unchanged.
"""

from __future__ import annotations

import math
from collections import deque

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from ..sources.india_boundaries import STATES
from .economy import YIELDS, add, blank, gi_summary, profile

REQUIRES = ["_world", "_districts", "udyam_states", "sfurti", "gi_registry", "census2011_b18", "mse_cdp", "asuse_states",
            "udyam_live_districts", "udyam_units_2021", "udyam_register"]
PRODUCES = ["states.json"]

MIN_LABEL_KM, MAX_LABEL_KM = 14.0, 110.0  # suggested font height range, map km


def label_anchor(grid: HexGrid, owner: list[int], s: int, name: str) -> dict | None:
    """{x, y, angle, size} for state index `s`, or None if it owns no hex (e.g. DC).

    angle: degrees, clockwise on screen (y down), in (-90, 90]. size: suggested font height in map km.
    """
    cells = [i for i, o in enumerate(owner) if o == s]
    if not cells:
        return None
    # Multi-source BFS from the border hexes inward.
    dist = {}
    queue = deque()
    for c in cells:
        nb = grid.neighbours(c)
        if len(nb) < 6 or any(owner[n] != s for n in nb):
            dist[c] = 0
            queue.append(c)
    while queue:
        c = queue.popleft()
        for n in grid.neighbours(c):
            if owner[n] == s and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)

    # Principal axis of the hex centres. Labels stay horizontal unless tilting them
    # along a clearly elongated state (at most 45°) allows a much bigger name.
    sxx = sum((p[0] - mx) ** 2 for p in pts.values())
    syy = sum((p[1] - my) ** 2 for p in pts.values())
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts.values())
    theta = 0.5 * math.atan2(2 * sxy, sxx - syy)  # (-90°, 90°], clockwise on screen
    angles = [0.0] + ([theta] if 1 <= abs(math.degrees(theta)) <= 45 else [])
    step = grid.radius / 4

    def reach(x: float, y: float, ux: float, uy: float) -> float:
        """Distance (km) from (x, y) along (ux, uy) before leaving the state's hexes."""
        t = 0.0
        while True:
            c = grid.cell_at(x + (t + step) * ux, y + (t + step) * uy)
            if c < 0 or owner[c] != s:
                return t + step / 2
            t += step

    def fit(c: int, t: float) -> float:
        """Font height (km) for a label centred on hex c at angle t: ~0.6 em per character
        over 90% of the local run through c, and no taller than 80% of the local breadth.
        The run is then re-measured along the label's top and bottom edges (twice), so the
        whole box, not just its centre line, stays inside the state."""
        (x, y), ux, uy = pts[c], math.cos(t), math.sin(t)
        across = 2 * min(reach(x, y, -uy, ux), reach(x, y, uy, -ux))
        h, offsets = 0.8 * across, [0.0]
        for _ in range(3):
            along = min(
                2 * min(reach(x - o * uy, y + o * ux, ux, uy), reach(x - o * uy, y + o * ux, -ux, -uy))
                for o in offsets
            )
            h = min(h, 0.9 * along / (0.6 * max(len(name), 4)))
            offsets = [0.0, h / 2, -h / 2]
        return h

    # Candidates: the pole of inaccessibility and hexes nearly as deep; pick the one (and angle)
    # that fits the biggest label, a tilted label only if it is 25% bigger than a flat one.
    far = max(dist.values())
    best = None
    for c in cells:
        if dist[c] < far - 1:
            continue
        for t in angles:
            size = fit(c, t) / (1.25 if t else 1.0)
            score = (round(size), -math.hypot(pts[c][0] - mx, pts[c][1] - my))
            if best is None or score > best[0]:
                best = (score, c, t, size * (1.25 if t else 1.0))
    _, pole, angle, size = best
    px, py = pts[pole]
    return {
        "x": round(px, 1),
        "y": round(py, 1),
        "angle": round(math.degrees(angle), 1),
        "size": round(max(MIN_LABEL_KM, min(MAX_LABEL_KM, size)), 1),
    }


PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]
ENERGY_NOTE = ("Only the power plants and wind/solar/battery clusters mapped as resources, each above its type's "
               "size threshold (e.g. gas plants of 1,500 MW or more), are counted: this is not the state's total "
               "generating capacity.")




def build() -> None:
    world = load_interim("_world")
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    data = load_interim("_districts")
    dd, state_gi = data["districts"], data["state_gi"]
    udyam = load_interim("udyam_states")
    informal_mfg = load_interim("asuse_states")["states"]
    meta = {code: (abbr, name) for abbr, code, name in STATES}
    states = []
    for i, code in enumerate(world["states"]):
        abbr, name = meta[code]
        acc = blank()
        for d in dd:
            if d["state"] == abbr:
                add(acc, d)
        acc["gi"] = acc["gi"] + state_gi.get(abbr, [])
        prof = profile(acc) if acc["districts"] else {**profile(blank()), "gi": gi_summary(acc["gi"])}
        states.append({
            "fips": code, "abbr": abbr, "name": name, **prof,
            "udyam_live": udyam["states"].get(abbr),
            "informal_mfg": informal_mfg.get(abbr),
            "gi_list": sorted(({"name": g["name"], "kind": g["kind"]} for g in acc["gi"]), key=lambda g: g["name"]) or None,
            "growth": None, "growth_years": None, "ranks": {},
            "label": label_anchor(grid, owner, i, name),
        })
    for key in ["msmes", *(y["key"] for y in YIELDS)]:
        val = (lambda s: (s.get("udyam") or {}).get("total")) if key == "msmes" else (lambda s, k=key: s["yields"][k])
        ranked = sorted((s for s in states if val(s) is not None), key=lambda s: -val(s))
        for r, s in enumerate(ranked, 1):
            s["ranks"][key] = r
        for s in states:
            s["ranks"].setdefault(key, None)
    write_web("states.json", states)
    no_label = [s["abbr"] for s in states if not s["label"]]
    print(f"    {len(states)} states/UTs; live Udyam totals for {sum(s['udyam_live'] is not None for s in states)}; "
          f"GI products {sum((s['gi'] or {}).get('count', 0) for s in states)}"
          + (f"; no hexes (no label anchor): {', '.join(no_label)}" if no_label else ""))
