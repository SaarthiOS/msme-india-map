"""Base map: highways and railways on hex links (infrastructure.json).

India fork of usaciv's infrastructure.py. The hex-link rasterisation (sample every 4 km, fill gaps with a hex walk,
drop corner clips) is upstream's, unchanged. Roads and rail are Natural Earth 1:10m line work around India, kept on
links that touch Indian land and no foreign land. India × MSME: roads and rail are drawn as base-map texture (like
rivers), with no statistics; airports and ports are not mapped.
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "natural_earth_roads"]
PRODUCES = ["infrastructure.json"]

SAMPLE_KM = 4.0
MAJOR_MAX_SCALERANK = 5
RAIL_MAX_SCALERANK = 8
RAIL_MAIN_SCALERANK = 6
SITE_RINGS = 2
ROAD_CLASSES = [{"id": "interstate", "name": "Expressway / major highway"}, {"id": "major", "name": "Highway"}]
RAIL_TIERS = [{"id": "main", "name": "Main line"}, {"id": "secondary", "name": "Secondary line"}]
RULES = {
    "roads": (f"Natural Earth 1:10m roads in India: class 0 = segments typed 'Major Highway' (expressway-grade), class 1 = "
              f"other roads of scale rank ≤ {MAJOR_MAX_SCALERANK}. Lines are sampled every {SAMPLE_KM:g} km onto hex links."),
    "rail": (f"Natural Earth 1:10m railways of scale rank ≤ {RAIL_MAX_SCALERANK}: main lines ≤ {RAIL_MAIN_SCALERANK}, "
             "the rest secondary. Map art, not the full Indian Railways network."),
}

def _axial(grid: HexGrid, cell: int) -> tuple[int, int]:
    col, row = grid.col_row(cell)
    return col - (row - (row & 1)) // 2, row


def _from_axial(grid: HexGrid, q: int, r: int) -> int:
    col = q + (r - (r & 1)) // 2
    if 0 <= col < grid.cols and 0 <= r < grid.rows:
        return grid.index(col, r)
    return -1


def hex_distance(grid: HexGrid, a: int, b: int) -> int:
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    return (abs(q1 - q2) + abs(r1 - r2) + abs((q1 + r1) - (q2 + r2))) // 2


def hex_walk(grid: HexGrid, a: int, b: int) -> list[int]:
    """Cells on the hex line from a to b, both included (cube lerp with a tiny nudge to break ties)."""
    n = hex_distance(grid, a, b)
    if n <= 1:
        return [a, b] if a != b else [a]
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    out = []
    for i in range(n + 1):
        t = i / n
        x = q1 + (q2 - q1) * t + 1e-6
        z = r1 + (r2 - r1) * t + 1e-6
        y = -x - z
        rx, ry, rz = round(x), round(y), round(z)
        dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
        if dx > dy and dx > dz:
            rx = -ry - rz
        elif dy <= dz:
            rz = -rx - ry
        c = _from_axial(grid, rx, rz)
        if c >= 0 and (not out or out[-1] != c):
            out.append(c)
    return out


def sample_cells(grid: HexGrid, pts: list[tuple[float, float]], keep=None) -> list[list[int]]:
    """Runs of distinct consecutive cells along a projected line, sampled every SAMPLE_KM. `keep(x, y)` False
    breaks the run (the sample is dropped)."""
    runs, run = [], []

    def add(x, y):
        nonlocal run
        if keep is not None and not keep(x, y):
            if len(run) > 1:
                runs.append(run)
            run = []
            return
        c = grid.cell_at(x, y)
        if c < 0:
            return
        if not run or run[-1] != c:
            run.append(c)

    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / SAMPLE_KM))
        for i in range(steps):
            t = i / steps
            add(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    if pts:
        add(*pts[-1])
    if len(run) > 1:
        runs.append(run)
    return runs


def straighten(grid: HexGrid, run: list[int]) -> list[int]:
    """Drop detour cells: where the cells before and after a cell are neighbours themselves, the line only clipped
    that cell's corner. Without this, a road running along a row boundary zigzags between two rows."""
    out = []
    for c in run:
        while len(out) >= 2 and c in grid.neighbours(out[-2]):
            out.pop()
        if not out or out[-1] != c:
            out.append(c)
    return out


def links_of(grid: HexGrid, run: list[int]) -> list[tuple[int, int]]:
    out = []
    run = straighten(grid, [c for path in ([run[0]], *(hex_walk(grid, a, b)[1:] for a, b in zip(run, run[1:])))
                            for c in path])
    for a, b in zip(run, run[1:]):
        path = hex_walk(grid, a, b)
        for u, v in zip(path, path[1:]):
            if u != v:
                out.append((u, v) if u < v else (v, u))
    return out


# ------------------------------------------------------------------ roads and rail




def build_roads(grid, proj, owner, ne):
    cls_of = {}
    for f in ne["roads"]:
        sr = f["scalerank"] if f["scalerank"] is not None else 99
        cls = 0 if f["type"] == "Major Highway" else 1 if sr <= MAJOR_MAX_SCALERANK else None
        if cls is None:
            continue
        for line in f["lines"]:
            pts = [proj(lon, lat) for lon, lat in line]
            for run in sample_cells(grid, pts):
                for a, b in links_of(grid, run):
                    if owner[a] < 0 or owner[b] < 0:
                        continue  # Indian land at both ends (no foreign roads, no sea crossings)
                    cls_of[(a, b)] = min(cls, cls_of.get((a, b), 9))
    return [[a, b, c, None] for (a, b), c in sorted(cls_of.items())]


def build_rail(grid, proj, owner, ne):
    tier_of = {}
    for f in ne["rail"]:
        sr = f["scalerank"] if f["scalerank"] is not None else 99
        if sr > RAIL_MAX_SCALERANK:
            continue
        tier = 0 if sr <= RAIL_MAIN_SCALERANK else 1
        for line in f["lines"]:
            pts = [proj(lon, lat) for lon, lat in line]
            for run in sample_cells(grid, pts):
                for a, b in links_of(grid, run):
                    if owner[a] < 0 or owner[b] < 0:
                        continue
                    tier_of[(a, b)] = min(tier, tier_of.get((a, b), 9))
    return [[a, b, t] for (a, b), t in sorted(tier_of.items())]


def build() -> None:
    world = load_interim("_world")
    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    owner = world["owner"]
    ne = load_interim("natural_earth_roads")
    roads = build_roads(grid, proj, owner, ne)
    rail = build_rail(grid, proj, owner, ne)
    write_web("infrastructure.json", {
        "version": 1,
        "vintage": {"roads": "Natural Earth 1:10m", "rail": "Natural Earth 1:10m"},
        "sources": ["natural_earth_roads"],
        "rules": RULES, "road_classes": ROAD_CLASSES, "rail_tiers": RAIL_TIERS, "hubs": {},
        "roads": roads, "rail": rail, "ports": [], "airports": [],
    })
    print(f"    {len(roads)} road links ({sum(r[2] == 0 for r in roads)} major), {len(rail)} rail links")
