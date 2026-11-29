"""MODIS land cover (IGBP classes) for the map window, as rendered by NASA GIBS.

India fork (replaces usaciv's NLCD, which covers the US only). NASA's Global Imagery Browse Services serve the MODIS
Combined (Terra + Aqua) annual land-cover product, MCD12Q1, classified with the IGBP scheme. The pipeline asks GIBS
for one PNG of the map window in plain lon/lat (EPSG:4326), about 1.25 km per pixel. Each colour is one IGBP class,
as listed in GIBS's published colour map. No Earthdata login is needed.

Each IGBP class is translated to the NLCD-style code that usaciv's land-cover rules use (see `IGBP`), so the world
builder's groups (forest, scrub, grassland, pasture, cropland, wetland, urban, barren, ice) work unchanged.
"""

from __future__ import annotations

from ..core.png import decode_png
from ..core.source import Source, SourceInfo

YEAR = 2023
LAT, LON = (1.0, 42.0), (60.0, 105.0)
W, H = 3600, 3280  # 0.0125° × 0.0125° pixels (≈1.4 km × 1.25 km at 20°N)
URL = (
    "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap"
    f"&LAYERS=MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual&CRS=EPSG:4326&BBOX={LAT[0]:g},{LON[0]:g},{LAT[1]:g},{LON[1]:g}"
    f"&WIDTH={W}&HEIGHT={H}&FORMAT=image/png&TIME={YEAR}-01-01"
)
FILE = f"modis_igbp_{YEAR}_lat{LAT[0]:g}_{LAT[1]:g}_lon{LON[0]:g}_{LON[1]:g}_{W}x{H}.png"
COLORMAP_URL = "https://gibs.earthdata.nasa.gov/colormaps/v1.3/MODIS_IGBP_Land_Cover_Type.xml"

# GIBS colour → (IGBP class, name, NLCD-style code used by the world builder). From the colour map above.
IGBP = {
    (33, 138, 33): (1, "Evergreen needleleaf forest", 42),
    (49, 204, 49): (2, "Evergreen broadleaf forest", 42),
    (152, 204, 49): (3, "Deciduous needleleaf forest", 41),
    (150, 250, 150): (4, "Deciduous broadleaf forest", 41),
    (141, 186, 141): (5, "Mixed forest", 43),
    (186, 141, 141): (6, "Closed shrubland", 52),
    (245, 222, 179): (7, "Open shrubland", 52),
    (218, 235, 157): (8, "Woody savanna", 41),  # India's dry deciduous woodland is mostly classed here
    (255, 213, 0): (9, "Savanna", 71),
    (240, 185, 103): (10, "Grassland", 71),
    (71, 131, 181): (11, "Permanent wetland", 95),
    (250, 239, 115): (12, "Cropland", 82),
    (255, 0, 0): (13, "Urban and built-up", 23),
    (153, 147, 86): (14, "Cropland / natural vegetation mosaic", 81),
    (255, 255, 255): (15, "Snow and ice", 12),
    (191, 191, 189): (16, "Barren", 31),
    (134, 202, 227): (17, "Water", 11),
}
# One character per NLCD-style code, so each image row is a compact string in the interim (as upstream's NLCD).
LEGEND = {"0": 0, "a": 11, "b": 12, "c": 23, "d": 31, "e": 41, "f": 42, "g": 43, "h": 52, "i": 71, "j": 81,
          "k": 82, "l": 95}
CHAR = {code: ch for ch, code in LEGEND.items()}


class Landcover(Source):
    info = SourceInfo(
        id="landcover",
        title=f"MODIS land cover type, IGBP classes ({YEAR})",
        publisher="NASA (MODIS MCD12Q1 via Global Imagery Browse Services)",
        homepage="https://www.earthdata.nasa.gov/data/catalog/lpcloud-mcd12q1-061",
        license="NASA open data (no restrictions on use; credit NASA)",
        description="Forest, shrubland, savanna, grassland, cropland, wetland, built-up and barren land from the "
        f"MODIS Terra + Aqua annual land-cover product ({YEAR}, 500 m, IGBP scheme), read as a ~1.3 km image of the "
        "map window. Woody savanna (India's dry deciduous woodland) counts as deciduous forest; the cropland and "
        "natural-vegetation mosaic counts as 'farm and woodland mosaic'.",
        used_for=["Terrain art only (forest, farmland, desert, marsh, snow): base map, no statistics"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)
        self.download(COLORMAP_URL, "MODIS_IGBP_Land_Cover_Type.xml", force=force)

    def process(self):
        w, h, ch, rows, _ = decode_png(self.raw_dir / FILE)
        if (w, h) != (W, H) or ch != 4:
            raise RuntimeError(f"unexpected image {w}×{h}×{ch}")
        unknown = 0
        out = []
        for r in rows:
            chars = []
            for i in range(0, len(r), 4):
                if r[i + 3] == 0:
                    chars.append("0")  # transparent: no data
                    continue
                hit = IGBP.get((r[i], r[i + 1], r[i + 2]))
                if hit is None:
                    unknown += 1
                    chars.append("0")
                else:
                    chars.append(CHAR[hit[2]])
            out.append("".join(chars))
        if unknown > w * h * 0.001:
            raise RuntimeError(f"{unknown} pixels have colours outside the IGBP colour map")
        return {
            "vintage": f"MODIS MCD12Q1 IGBP land cover, {YEAR}",
            "_files": [FILE],
            # pixel (col, row) covers lon LON0 + col·dlon .. +dlon, lat LAT1 − row·dlat .. −dlat
            "lon0": LON[0], "lat1": LAT[1], "dlon": (LON[1] - LON[0]) / W, "dlat": (LAT[1] - LAT[0]) / H,
            "cols": W, "legend": LEGEND, "rows": out,
            "classes": [{"igbp": k, "name": n, "code": c} for k, n, c in sorted(IGBP.values())],
        }
