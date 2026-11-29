"""India's states and districts, drawn on the official outline.

India fork (replaces usaciv's census_boundaries). Three layers, all of which follow the boundary of India as shown by
the Survey of India (the whole of Jammu & Kashmir and Ladakh, Arunachal Pradesh):

* states   – geoBoundaries IND ADM1 (from DataMeet), 36 states and union territories;
* districts – geoBoundaries IND ADM2 (Pathways Data / Local Government Directory, 2021), 735 districts: the map's
  "counties" for current data (Udyam, ODOP);
* districts_2011 – DataMeet's Census 2011 district outlines (640 + one "Data Not Available" area): the geography of
  every Census 2011 table, so 2011 figures are spread through the outlines they were counted in (no crosswalk).
"""

from __future__ import annotations

import re

from ..core.geo import geojson_rings, load_geojson
from ..core.shapefile import read_shapefile
from ..core.source import Source, SourceInfo

GB_SNAPSHOT = "1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc"
GB = f"https://www.geoboundaries.org/data/snapshots/{GB_SNAPSHOT}/gbOpen/IND"
ADM1 = f"{GB}/ADM1/geoBoundaries-IND-ADM1_simplified.geojson"
ADM2 = f"{GB}/ADM2/geoBoundaries-IND-ADM2_simplified.geojson"
DATAMEET_SHA = "b3fbbde595310b397a55d718e0958ce249a4fa1f"
DM = f"https://raw.githubusercontent.com/datameet/maps/{DATAMEET_SHA}/Districts/Census_2011/2011_Dist"

# Districts on India's official map that the 2021 district file does not draw (Jammu and Kashmir).
OFFICIAL_EXTRA_DISTRICTS = [("IND-JK-MUZAFFARABAD", "Muzaffarabad"), ("IND-JK-MIRPUR", "Mirpur")]

# The 36 states/UTs: ISO 3166-2:IN suffix (the map's short code), LGD state code (the map's "fips"), display name.
# Keyed by a normalised name so the slightly different spellings of each publisher resolve to one row.
STATES = [
    ("AN", "35", "Andaman and Nicobar Islands"), ("AP", "28", "Andhra Pradesh"), ("AR", "12", "Arunachal Pradesh"),
    ("AS", "18", "Assam"), ("BR", "10", "Bihar"), ("CH", "04", "Chandigarh"), ("CT", "22", "Chhattisgarh"),
    ("DH", "38", "Dadra and Nagar Haveli and Daman and Diu"), ("DL", "07", "Delhi"), ("GA", "30", "Goa"),
    ("GJ", "24", "Gujarat"), ("HR", "06", "Haryana"), ("HP", "02", "Himachal Pradesh"), ("JK", "01", "Jammu and Kashmir"),
    ("JH", "20", "Jharkhand"), ("KA", "29", "Karnataka"), ("KL", "32", "Kerala"), ("LA", "37", "Ladakh"),
    ("LD", "31", "Lakshadweep"), ("MP", "23", "Madhya Pradesh"), ("MH", "27", "Maharashtra"), ("MN", "14", "Manipur"),
    ("ML", "17", "Meghalaya"), ("MZ", "15", "Mizoram"), ("NL", "13", "Nagaland"), ("OR", "21", "Odisha"),
    ("PY", "34", "Puducherry"), ("PB", "03", "Punjab"), ("RJ", "08", "Rajasthan"), ("SK", "11", "Sikkim"),
    ("TN", "33", "Tamil Nadu"), ("TG", "36", "Telangana"), ("TR", "16", "Tripura"), ("UP", "09", "Uttar Pradesh"),
    ("UT", "05", "Uttarakhand"), ("WB", "19", "West Bengal"),
]
ALIASES = {  # normalised spelling → normalised canonical name
    "andamanandnicobar": "andamanandnicobarislands", "andamannicobarisland": "andamanandnicobarislands",
    "andamannicobarislands": "andamanandnicobarislands", "arunanchalpradesh": "arunachalpradesh",
    "nctofdelhi": "delhi", "orissa": "odisha", "uttaranchal": "uttarakhand", "pondicherry": "puducherry",
    "jammuandkashmir": "jammuandkashmir", "jammukashmir": "jammuandkashmir",
    "dadranagarhaveli": "dadraandnagarhavelianddamananddiu", "dadaranagarhavelli": "dadraandnagarhavelianddamananddiu",
    "damananddiu": "dadraandnagarhavelianddamananddiu", "damandiu": "dadraandnagarhavelianddamananddiu",
    "dadraandnagarhaveli": "dadraandnagarhavelianddamananddiu",
    "dadranagarhavelidamandiu": "dadraandnagarhavelianddamananddiu",
    "thedadraandnagarhavelianddamananddiu": "dadraandnagarhavelianddamananddiu",
}


def norm(name: str) -> str:
    """Lower-case letters only, '&' read as 'and' (so 'Jammu & Kashmir' == 'Jammu and Kashmir')."""
    return re.sub(r"[^a-z]", "", (name or "").lower().replace("&", "and"))


STATE_BY_NORM = {norm(n): (abbr, code, n) for abbr, code, n in STATES}


def state_row(name: str):
    """(abbr, lgd code, display name) for any publisher's spelling of a state/UT, or None."""
    k = norm(name)
    return STATE_BY_NORM.get(ALIASES.get(k, k))


class IndiaBoundaries(Source):
    info = SourceInfo(
        id="india_boundaries",
        title="India state and district boundaries (official outline)",
        publisher="geoBoundaries (William & Mary geoLab) from DataMeet and the Local Government Directory; DataMeet",
        homepage="https://www.geoboundaries.org/countryDownloads.html",
        license="States: CC BY 2.5 IN (DataMeet). Districts: ODbL 1.0 (geoBoundaries ADM2). "
        "Census 2011 districts: CC BY 2.5 IN (DataMeet)",
        description="The 36 states and union territories and 735 districts (2021, Local Government Directory lineage) "
        "on India's boundary as shown by the Survey of India, plus the 640 Census 2011 district outlines that every "
        "Census 2011 figure on the map is spread through. Areas inside the boundary that Indian statistics do not "
        "cover are kept and shown without data.",
        used_for=["Land and the national outline", "State borders and labels", "District lookup for every hex",
                  "The geography of Census 2011 tables"],
    )

    def fetch(self, force=False):
        self.download(ADM1, "geoBoundaries-IND-ADM1_simplified.geojson", force=force)
        self.download(ADM2, "geoBoundaries-IND-ADM2_simplified.geojson", force=force)
        for ext in ("shp", "dbf", "prj"):
            self.download(f"{DM}.{ext}", f"datameet-{DATAMEET_SHA[:7]}/2011_Dist.{ext}", force=force,
                          expect_binary=ext != "prj")

    def process(self):
        states, missing = [], []
        for f in load_geojson(self.raw_dir / "geoBoundaries-IND-ADM1_simplified.geojson"):
            row = state_row(f["properties"]["shapeName"])
            if row is None:
                missing.append(f["properties"]["shapeName"])
                continue
            abbr, code, name = row
            states.append({"fips": code, "abbr": abbr, "name": name, "rings": geojson_rings(f["geometry"])})
        if missing or len(states) != len(STATES):
            raise RuntimeError(f"ADM1: unmatched states {missing}; got {len(states)} of {len(STATES)}")

        districts = []
        for k, f in enumerate(load_geojson(self.raw_dir / "geoBoundaries-IND-ADM2_simplified.geojson")):
            p = f["properties"]
            # geoBoundaries ADM2 carries a name and an opaque shapeID only; the builder finds each district's state
            # from the ADM1 outline that holds most of it. The map's district id is geoBoundaries' shapeID.
            districts.append({"geoid": p["shapeID"], "name": p["shapeName"].strip(), "rings": geojson_rings(f["geometry"])})
        # Districts of Jammu and Kashmir on India's official map (Survey of India, 2 November 2019) that the 2021
        # district file does not draw: the world builder gives them their hexes (see build/world.py).
        for geoid, name in OFFICIAL_EXTRA_DISTRICTS:
            districts.append({"geoid": geoid, "name": name, "rings": []})

        d2011 = []
        for attrs, rings in read_shapefile(self.raw_dir / f"datameet-{DATAMEET_SHA[:7]}/2011_Dist.shp"):
            code = attrs.get("censuscode")
            row = state_row(attrs.get("ST_NM") or "")
            d2011.append({
                "code": f"{code:03d}" if code else None,  # Census 2011 district code (MDDS), None for the no-data area
                "name": attrs.get("DISTRICT"),
                "state": row[0] if row else None,
                "rings": rings,
            })
        print(f"    {len(states)} states, {len(districts)} districts (2021), {len(d2011)} Census 2011 districts")
        return {
            "vintage": "geoBoundaries IND ADM1 (DataMeet) and ADM2 (LGD, 2021); DataMeet Census 2011 districts",
            "_files": ["geoBoundaries-IND-ADM1_simplified.geojson", "geoBoundaries-IND-ADM2_simplified.geojson",
                       f"datameet-{DATAMEET_SHA[:7]}/2011_Dist.shp", f"datameet-{DATAMEET_SHA[:7]}/2011_Dist.dbf"],
            "states": states,
            "districts": districts,
            "districts_2011": d2011,
        }
