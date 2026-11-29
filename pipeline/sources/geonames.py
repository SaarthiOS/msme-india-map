"""GeoNames gazetteer for India: towns with coordinates and populations, and district (ADM2) points.

India fork (stands in for usaciv's Census Gazetteer). Used to name each map "city" after the biggest town in its
district(s), to place its banner, and to locate districts named in tables (Udyam) that were created after the
2021 district outlines, so their figures can be filed under the district they were carved from.
"""

from __future__ import annotations

import io
import zipfile

from ..core.source import Source, SourceInfo

URL = "https://download.geonames.org/export/dump/IN.zip"
FILE = "IN.zip"
# GeoNames feature codes kept: populated places (cities, towns, seats) and second-order divisions (districts).
PLACE_CODES = {"PPL", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLC", "PPLX", "PPLL"}


class GeoNames(Source):
    info = SourceInfo(
        id="geonames",
        title="GeoNames gazetteer, India",
        publisher="GeoNames",
        homepage="https://www.geonames.org/",
        license="CC BY 4.0",
        description="Coordinates and populations of Indian towns and cities, and points for districts. A city on the "
        "map is named after, and its banner placed on, the most populous GeoNames place inside its district(s). "
        "GeoNames populations are mostly Census 2011 city figures.",
        used_for=["City names and banner positions", "Locating districts created after 2021"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        places, districts = [], []
        with zipfile.ZipFile(self.raw_dir / FILE) as z, z.open("IN.txt") as f:
            for line in io.TextIOWrapper(f, encoding="utf-8"):
                p = line.rstrip("\n").split("\t")
                if len(p) < 19:
                    continue
                fclass, fcode = p[6], p[7]
                lat, lon = float(p[4]), float(p[5])
                if fclass == "P" and fcode in PLACE_CODES:
                    pop = int(p[14] or 0)
                    if pop >= 5000 or fcode in ("PPLA", "PPLA2", "PPLC"):
                        places.append({"id": int(p[0]), "name": p[1], "ascii": p[2], "lat": lat, "lon": lon,
                                       "code": fcode, "pop": pop, "admin1": p[10]})
                elif fclass == "A" and fcode == "ADM2":
                    districts.append({"id": int(p[0]), "name": p[1], "ascii": p[2], "alt": p[3], "lat": lat,
                                      "lon": lon, "admin1": p[10]})
        places.sort(key=lambda r: -r["pop"])
        print(f"    {len(places)} places, {len(districts)} district points")
        return {"vintage": "GeoNames IN dump", "_files": [FILE], "places": places, "districts": districts}
