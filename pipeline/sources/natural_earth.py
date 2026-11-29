from ..core.geo import bbox_intersects, geojson_lines, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

# Pinned to a release tag so the content (and sha256) cannot change under the same URL.
TAG = "v5.1.2"
BASE = f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson"
BBOX = (58.0, 0.0, 106.0, 42.0)  # lon/lat window around India and the map margin

# India fork: the *India point-of-view* countries file. Natural Earth's default file draws de-facto lines; this one
# draws India's neighbours as India's official map does (Pakistan without Gilgit-Baltistan, China without Aksai Chin).
COUNTRIES = "ne_10m_admin_0_countries_ind"


class NaturalEarth(Source):
    info = SourceInfo(
        id="natural_earth",
        title="Natural Earth 1:10m (countries from India's point of view, lakes, rivers)",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="Public domain",
        description="Neighbouring countries (shown fogged), drawn from India's point of view, plus large lakes and "
        f"major rivers. Files are pinned to the natural-earth-vector release {TAG}.",
        used_for=["Neighbouring countries", "Lakes", "Rivers"],
    )

    FILES = [COUNTRIES, "ne_10m_lakes", "ne_10m_rivers_lake_centerlines"]

    def _path(self, name):
        return f"{TAG}/{name}.geojson"

    def fetch(self, force=False):
        for name in self.FILES:
            self.download(f"{BASE}/{name}.geojson", self._path(name), force=force)

    def _features(self, name):
        return load_geojson(self.raw_dir / self._path(name))

    def process(self):
        # Every country but India with land in the window, keeping only its rings there, so foreign coasts inside
        # the map are land rather than sea.
        countries = []
        for f in self._features(COUNTRIES):
            p = f["properties"]
            if p.get("ADM0_A3") == "IND" or p.get("ISO_A3") == "IND":
                continue
            rings = [r for r in geojson_rings(f["geometry"]) if bbox_intersects(r, BBOX)]
            if rings:
                countries.append({"name": p.get("NAME_EN") or p.get("ADMIN"), "rings": rings})
        lakes = []
        for f in self._features("ne_10m_lakes"):
            rings = geojson_rings(f["geometry"])
            if rings and bbox_intersects(rings[0], BBOX):
                lakes.append({"name": f["properties"].get("name"), "rings": rings})
        rivers = []
        for f in self._features("ne_10m_rivers_lake_centerlines"):
            p = f["properties"]
            for line in geojson_lines(f["geometry"]):
                if bbox_intersects(line, BBOX):
                    rivers.append({"name": p.get("name_en") or p.get("name"), "rank": p.get("scalerank", 10),
                                   "featurecla": p.get("featurecla"), "line": line})
        print(f"    {len(countries)} neighbouring countries, {len(lakes)} lakes, {len(rivers)} river lines in the window")
        return {
            "vintage": f"Natural Earth {TAG} (1:10m, India point of view)",
            "_files": [self._path(n) for n in self.FILES],
            "countries": countries,
            "lakes": lakes,
            "rivers": rivers,
        }


ROAD_BOX = (66.0, 5.0, 99.0, 38.0)  # India and a margin; lines are clipped to Indian hexes by the builder


class NaturalEarthRoads(Source):
    """Natural Earth 1:10m roads and railroads around India (tile improvements). A separate source from the 1:10m
    physical set so the map's land and water do not depend on these two ~45 MB files."""

    info = SourceInfo(
        id="natural_earth_roads",
        title="Natural Earth 1:10m roads and railroads",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="Public domain",
        description="Major highways and roads, and main and secondary railways, as 1:10m line work. Shown as map art "
        "(roads and rail between hex centres), not as statistics: Natural Earth's India network is generalised and "
        f"older than today's expressways. Files are pinned to the natural-earth-vector release {TAG}.",
        used_for=["Highways and railways drawn on the base map (texture, no statistics)"],
    )

    FILES = ["ne_10m_roads", "ne_10m_railroads"]

    def _path(self, name):
        return f"{TAG}/{name}.geojson"

    def fetch(self, force=False):
        for name in self.FILES:
            self.download(f"{BASE}/{name}.geojson", self._path(name), force=force)

    def process(self):
        roads, rail = [], []
        for f in load_geojson(self.raw_dir / self._path("ne_10m_roads")):
            p = f["properties"]
            if p.get("featurecla") == "Ferry" or p.get("type") in ("Ferry Route", "Track"):
                continue
            lines = [ln for ln in geojson_lines(f["geometry"]) if bbox_intersects(ln, ROAD_BOX)]
            if lines:
                roads.append({"type": p.get("type") or None, "expressway": 1 if p.get("expressway") == 1 else 0,
                              "scalerank": p.get("scalerank"),
                              "lines": [[(round(x, 4), round(y, 4)) for x, y in ln] for ln in lines]})
        for f in load_geojson(self.raw_dir / self._path("ne_10m_railroads")):
            p = f["properties"]
            lines = [ln for ln in geojson_lines(f["geometry"]) if bbox_intersects(ln, ROAD_BOX)]
            if lines:
                rail.append({"scalerank": p.get("scalerank"),
                             "lines": [[(round(x, 4), round(y, 4)) for x, y in ln] for ln in lines]})
        print(f"    {len(roads)} road and {len(rail)} rail features around India")
        return {"vintage": f"Natural Earth {TAG} (1:10m)", "_files": [self._path(n) for n in self.FILES],
                "roads": roads, "rail": rail}
