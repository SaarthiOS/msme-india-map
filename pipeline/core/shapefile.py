"""A minimal ESRI shapefile reader (standard library only): polygons (.shp) and their attributes (.dbf).

India fork addition. Upstream read Census KML and GeoJSON only; DataMeet publishes the Census 2011 district
outlines as a shapefile. Supports shape types 5 (Polygon), 15 (PolygonZ) and 25 (PolygonM): rings come back as
lists of (lon, lat) rounded to 5 dp, like core.geo's GeoJSON readers.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Iterator

POLYGON_TYPES = {5, 15, 25}


def read_dbf(path: Path, encoding: str = "latin-1") -> list[dict]:
    """Every record of a dBASE III table as {field: value}; N/F fields become int/float (None when blank)."""
    b = Path(path).read_bytes()
    n_rec = struct.unpack("<I", b[4:8])[0]
    hdr_len, rec_len = struct.unpack("<HH", b[8:12])
    fields, o = [], 32
    while b[o] != 0x0D:
        name = b[o : o + 11].split(b"\0")[0].decode("ascii")
        fields.append((name, chr(b[o + 11]), b[o + 16], b[o + 17]))
        o += 32
    out = []
    for r in range(n_rec):
        base = hdr_len + r * rec_len
        if b[base : base + 1] == b"*":  # deleted record
            continue
        pos, rec = base + 1, {}
        for name, typ, size, dec in fields:
            raw = b[pos : pos + size].decode(encoding, "replace").strip()
            pos += size
            if typ in "NF":
                if not raw or set(raw) <= {"*", "."}:
                    rec[name] = None
                else:
                    v = float(raw)
                    rec[name] = int(v) if dec == 0 and v.is_integer() else v
            else:
                rec[name] = raw
        out.append(rec)
    return out


def read_shp_polygons(path: Path) -> Iterator[list[list[tuple[float, float]]]]:
    """Yield each record's rings (one list per record, possibly empty for a null shape), in file order."""
    b = Path(path).read_bytes()
    if struct.unpack(">I", b[0:4])[0] != 9994:
        raise ValueError(f"{path} is not a shapefile")
    o = 100
    while o + 8 <= len(b):
        content_len = struct.unpack(">I", b[o + 4 : o + 8])[0] * 2
        rec = b[o + 8 : o + 8 + content_len]
        o += 8 + content_len
        stype = struct.unpack("<i", rec[0:4])[0]
        if stype == 0:
            yield []
            continue
        if stype not in POLYGON_TYPES:
            raise ValueError(f"unsupported shape type {stype} in {path}")
        n_parts, n_pts = struct.unpack("<ii", rec[36:44])
        parts = list(struct.unpack(f"<{n_parts}i", rec[44 : 44 + 4 * n_parts]))
        p0 = 44 + 4 * n_parts
        coords = struct.unpack(f"<{2 * n_pts}d", rec[p0 : p0 + 16 * n_pts])
        pts = [(round(coords[2 * k], 5), round(coords[2 * k + 1], 5)) for k in range(n_pts)]
        rings = [pts[a:z] for a, z in zip(parts, parts[1:] + [n_pts])]
        yield [r for r in rings if len(r) >= 3]


def read_shapefile(shp_path: Path, encoding: str = "latin-1") -> list[tuple[dict, list[list[tuple[float, float]]]]]:
    """(attributes, rings) per record, joining <name>.shp with <name>.dbf."""
    shp_path = Path(shp_path)
    attrs = read_dbf(shp_path.with_suffix(".dbf"), encoding)
    shapes = list(read_shp_polygons(shp_path))
    if len(attrs) != len(shapes):
        raise ValueError(f"{shp_path}: {len(shapes)} shapes but {len(attrs)} dbf records")
    return list(zip(attrs, shapes))
