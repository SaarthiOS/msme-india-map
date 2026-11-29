"""ETOPO 2022 relief (land elevation and ocean depth) for the map window, via NOAA NCEI's OPeNDAP server.

India fork: upstream read ETOPO1 through the CoastWatch ERDDAP, which was not answering on 2026-11-28; NCEI's own
THREDDS server serves the newer ETOPO 2022 (60 arc-second) as plain-text OPeNDAP, which parses with the standard
library. The grid is cell-centred: index = (lat + 90) · 60, (lon + 180) · 60.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo

STRIDE = 3  # every 3rd arc-minute ≈ 5.5 km: ~20 samples per 15 km hex
LAT, LON = (1.0, 42.0), (60.0, 105.0)  # the whole map rectangle: India plus a ~200 km margin


def _index(v: float, offset: float) -> int:
    return int(round((v + offset) * 60))


I0, I1 = _index(LAT[0], 90), _index(LAT[1], 90)
J0, J1 = _index(LON[0], 180), _index(LON[1], 180)
URL = (
    "https://www.ngdc.noaa.gov/thredds/dodsC/global/ETOPO2022/60s/60s_surface_elev_netcdf/"
    f"ETOPO_2022_v1_60s_N90W180_surface.nc.ascii?z%5B{I0}:{STRIDE}:{I1}%5D%5B{J0}:{STRIDE}:{J1}%5D"
)
FILE = f"etopo2022_60s_lat{LAT[0]:g}_{LAT[1]:g}_lon{LON[0]:g}_{LON[1]:g}_stride{STRIDE}.ascii"


def parse_opendap_ascii(text: str) -> tuple[list[float], list[float], list[list[float]]]:
    """(lats, lons, rows) from an OPeNDAP .ascii Grid response: rows[i][j] is z at lats[i], lons[j]."""
    _, _, body = text.partition("---------------------------------------------")
    rows, lats, lons, mode = [], None, None, None
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("z.z["):
            mode = "z"
        elif line.startswith("z.lat["):
            mode = "lat"
        elif line.startswith("z.lon["):
            mode = "lon"
        elif mode == "z" and line.startswith("["):
            rows.append([float(v) for v in line.split(",")[1:]])
        elif mode == "lat":
            lats = [float(v) for v in line.split(",")]
        elif mode == "lon":
            lons = [float(v) for v in line.split(",")]
    if lats is None or lons is None or len(rows) != len(lats) or any(len(r) != len(lons) for r in rows):
        raise ValueError("unexpected OPeNDAP ASCII layout")
    return lats, lons, rows


class Etopo(Source):
    info = SourceInfo(
        id="etopo",
        title="ETOPO 2022 global relief model (60 arc-second)",
        publisher="NOAA National Centers for Environmental Information (via THREDDS OPeNDAP)",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="Public domain (U.S. Government work)",
        description="Land elevation and ocean depth, sampled every ~5.5 km. Each hex's relief (flat, hills, "
        "mountains, peaks) comes from the mean and roughness (standard deviation) of the land samples inside it.",
        used_for=["Relief (hills, mountains)", "Hill-shading", "Ocean depth", "Snow on the high Himalaya"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        text = (self.raw_dir / FILE).read_text()
        lats, lons, rows = parse_opendap_ascii(text)
        lat, lon, alt = [], [], []
        for la, row in zip(lats, rows):
            for lo, z in zip(lons, row):
                if z != z or abs(z) > 1e6:  # NaN / fill
                    continue
                lat.append(round(la, 4))
                lon.append(round(lo, 4))
                alt.append(int(round(z)))
        print(f"    {len(alt)} samples ({len(lats)} × {len(lons)}), max {max(alt)} m, min {min(alt)} m")
        return {"vintage": "ETOPO 2022, 60 arc-second, sampled every ~5.5 km", "_files": [FILE],
                "lat": lat, "lon": lon, "alt": alt}
