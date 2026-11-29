"""Shared helpers for the India builders (no build(): not a builder).

* `World`: the `_world` interim with the hex grid, projection and the two district geographies.
* `spread_2011`: a Census 2011 district figure spread over hexes in proportion to the district's sample points
  (usaciv's area-weighting rule), so totals are kept.
* `by_district`: hex values attributed to the 2021 districts through each hex's seven sample points.
* `DistrictMatcher`: a publisher's (state, district name) → the 2021 district it falls in. Exact name first, then a
  rename table, then close spellings, then GeoNames (a district created after 2021 is filed under the 2021 district
  that holds its headquarters).
"""

from __future__ import annotations

import difflib
import re
from collections import Counter, defaultdict

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim
from ..sources.india_boundaries import norm

# Renamed or re-spelt districts, and districts created after 2021 (filed under the 2021 district they were carved
# from): (state abbr, normalised publisher name) → normalised geoBoundaries (2021) name. Checked by hand against the
# Udyam (2026) and ASUSE (2025) district lists; `check` reports any name that still finds no district.
RENAMES = {
    # MSE-CDP cluster towns filed as districts
    ("GA", "margoa"): "southgoa", ("KA", "hubli"): "dharwad", ("AP", "rajamundry"): "eastgodavari",
    ("TN", "paramakudi"): "ramanathapuram", ("TN", "vridhachalam"): "cuddalore", ("BR", "pareb"): "patna",
    ("KA", "jalalpurraibagbelgavi"): "belgaum", ("WB", "burdwan"): "barddhaman",
    # SFURTI dashboard spellings
    ("JH", "eastsinghbum"): "purbisinghbhum", ("WB", "medinipurwest"): "paschimmedinipur",
    ("WB", "southparaganas"): "southtwentyfourparganas",
    # Andhra Pradesh (2022 reorganisation: 13 → 26 districts, more since)
    ("AP", "ysr"): "kadapaysr", ("AP", "ysrkadapa"): "kadapaysr", ("AP", "spsrnellore"): "sripottisriramulunellore",
    ("AP", "ananthapur"): "anantapur", ("AP", "ananthapuramu"): "anantapur", ("AP", "chitoor"): "chittoor",
    ("AP", "markapuram"): "prakasam", ("AP", "allurisitaramaraju"): "visakhapatnam", ("AP", "nandyala"): "kurnool", ("AP", "drbrambedkarkonaseema"): "eastgodavari", ("AP", "konaseema"): "eastgodavari",
    # Arunachal Pradesh
    ("AR", "bichom"): "westkameng", ("AR", "keyipanyor"): "lowersubansiri",
    # Assam
    ("AS", "southsalmaramancachar"): "dhubri", ("AS", "southsalmaramankachar"): "dhubri", ("AS", "sribhumi"): "karimganj",
    ("AS", "bajali"): "nalbari", ("AS", "tamulpur"): "baksa", ("AS", "westkarbianglong"): "karbianglongwest",
    ("AS", "karbiangelong"): "karbianglongeast", ("AS", "karbianglong"): "karbianglongeast",
    ("AS", "kamrupmetro"): "kamrupmetropolitan", ("AS", "marigaon"): "morigaon",
    # Bihar
    ("BR", "kaimurbhabua"): "kaimur", ("BR", "purbichamparan"): "purbachamparan", ("BR", "eastchamparan"): "purbachamparan",
    ("BR", "westchamparan"): "pashchimchamparan",
    # Chhattisgarh (2022 new districts)
    ("CT", "korea"): "koriya", ("CT", "kabirdham"): "kabeerdham", ("CT", "kawardha"): "kabeerdham",
    ("CT", "khairagarhchhuikhadangandai"): "rajnandgaon", ("CT", "khairagarhchhuikhad"): "rajnandgaon",
    ("CT", "manendragarhchirmiribharatpur"): "koriya", ("CT", "mohlamanpurambagarhchouki"): "rajnandgaon",
    ("CT", "mohlamanpurambagar"): "rajnandgaon", ("CT", "manpurmohlaambagadchowki"): "rajnandgaon", ("CT", "sakti"): "janjgirchampa", ("CT", "sarangarhbilaigarh"): "raigarh",
    ("CT", "balodabazarbhatapara"): "balodabazar", ("CT", "balrampurramanujganj"): "balrampur",
    ("CT", "dantewada"): "dakshinbastardantewada", ("CT", "kanker"): "uttarbastarkanker",
    # Gujarat
    ("GJ", "mehsana"): "mahesana", ("GJ", "vavtharad"): "banaskantha", ("GJ", "ahmedabad"): "ahmadabad",
    ("GJ", "dahod"): "dohad", ("GJ", "kutch"): "kachchh", ("GJ", "botad"): "batod", ("GJ", "panchmahal"): "panchmahals",
    ("GJ", "dang"): "thedangs", ("GJ", "dangs"): "thedangs", ("GJ", "chhotaudepur"): "chhotaudaipur",
    # Haryana
    ("HR", "gurugram"): "gurgaon", ("HR", "nuh"): "mewat", ("HR", "charkidadri"): "bhiwani", ("HR", "charkdadri"): "bhiwani",
    ("HR", "hansi"): "hisar", ("HR", "charkhidadri"): "bhiwani", ("HR", "nuhmewat"): "mewat",
    # Himachal Pradesh, Jammu & Kashmir, Ladakh
    ("HP", "lahaulspiti"): "lahulandspiti", ("HP", "lahaulandspiti"): "lahulandspiti",
    ("JK", "poonch"): "punch", ("JK", "budgam"): "badgam", ("JK", "shopian"): "shupiyan", ("JK", "bandipora"): "bandipore",
    ("LA", "lehladakh"): "leh",
    # Jharkhand
    ("JH", "eastsinghbhum"): "purbisinghbhum", ("JH", "westsinghbhum"): "pashchimisinghbhum",
    # Karnataka
    ("KA", "bengaluruurban"): "bangalore", ("KA", "bengalururural"): "bangalorerural", ("KA", "ballari"): "bellary",
    ("KA", "belagavi"): "belgaum", ("KA", "kalaburagi"): "gulbarga", ("KA", "mysuru"): "mysore",
    ("KA", "shivamogga"): "shimoga", ("KA", "tumakuru"): "tumkur", ("KA", "vijayapura"): "bijapur",
    ("KA", "chikkamagaluru"): "chikmagalur", ("KA", "bagalkote"): "bagalkot", ("KA", "vijayanagara"): "bellary",
    ("KA", "vijayanagar"): "bellary", ("KA", "bengalurusouth"): "ramanagara", ("KA", "kalburgi"): "gulbarga",
    # Madhya Pradesh
    ("MP", "narmadapuram"): "hoshangabad", ("MP", "narsinghpur"): "narsimhapur", ("MP", "niwari"): "tikamgarh",
    ("MP", "maihar"): "satna", ("MP", "mauganj"): "rewa", ("MP", "pandhurna"): "chhindwara", ("MP", "agarmalwa"): "agar",
    ("MP", "eastnimar"): "khandwaeastnimar", ("MP", "khandwa"): "khandwaeastnimar", ("MP", "khargone"): "khargonewestnimar",
    ("MP", "westnimar"): "khargonewestnimar", ("MP", "badhwani"): "barwani", ("MZ", "siaha"): "saiha",
    ("ML", "easternwestkhasihills"): "westkhasihills",
    # Maharashtra
    ("MH", "chhatrapatisambhajinagar"): "aurangabad", ("MH", "ahilyanagar"): "ahmadnagar",
    ("MH", "ahmednagar"): "ahmadnagar", ("MH", "dharashiv"): "osmanabad", ("MH", "raigad"): "raigarh",
    ("MH", "mumbaicity"): "mumbai", ("MH", "beed"): "bid",
    # Nagaland (new districts)
    ("NL", "meluri"): "phek", ("NL", "niuland"): "dimapur", ("NL", "shamator"): "tuensang", ("NL", "chumukedima"): "dimapur",
    ("NL", "tseminyu"): "kohima", ("NL", "noklak"): "tuensang",
    # Odisha
    ("OR", "boudh"): "baudh", ("OR", "angul"): "anugul", ("OR", "deogarh"): "debagarh", ("OR", "jajpur"): "jajapur",
    ("OR", "keonjhar"): "kendujhar", ("OR", "nabarangpur"): "nabarangapur", ("OR", "sonepur"): "subarnapur",
    ("OR", "balasore"): "baleshwar", ("OR", "khurda"): "khordha", ("AS", "southsalamaramankachar"): "dhubri",
    ("CT", "raigarhbilaigarh"): "raigarh", ("RJ", "deedwanakuchaman"): "nagaur",
    # Punjab
    ("PB", "sasnagar"): "sahibzadaajitsinghnagar", ("PB", "mohali"): "sahibzadaajitsinghnagar",
    ("PB", "nawanshahr"): "shahidbhagatsinghnagar", ("PB", "srimuktsarsahib"): "muktsar", ("PB", "malerkotla"): "sangrur",
    # Rajasthan (2023 new districts; some since folded back)
    ("RJ", "deeg"): "bharatpur", ("RJ", "didwanakuchaman"): "nagaur", ("RJ", "khairthaltijara"): "alwar",
    ("RJ", "kotputlibehror"): "jaipur", ("RJ", "dudu"): "jaipur", ("RJ", "gangapurcity"): "sawaimadhopur",
    ("RJ", "salumber"): "udaipur", ("RJ", "sanchore"): "jalor", ("RJ", "balotra"): "barmer", ("RJ", "beawar"): "ajmer",
    ("RJ", "phalodi"): "jodhpur", ("RJ", "anupgarh"): "ganganagar", ("RJ", "jhunjhunu"): "jhunjhunun",
    ("RJ", "dholpur"): "dhaulpur", ("RJ", "chittorgarh"): "chittaurgarh",
    # Telangana (geoBoundaries short names, and its "Hydrabad")
    ("TG", "hyderabad"): "hydrabad", ("TG", "hanumakonda"): "warangalu", ("TG", "warangalurban"): "warangalu",
    ("TG", "warangal"): "warangalr", ("TG", "warangalrural"): "warangalr", ("TG", "yadadribhuvanagiri"): "yadadribhongiri",
    ("TG", "bhadradrikothagudem"): "bhadradri", ("TG", "jayashankarbhupalpally"): "jayashankar",
    ("TG", "jayashankarbhupalapally"): "jayashankar", ("TG", "jogulambagadwal"): "jogulamba",
    ("TG", "komarambheemasifabad"): "komarambheem", ("TG", "medchalmalkajgiri"): "medchal",
    ("TG", "rajannasircilla"): "rajannasircilla", ("TG", "jayashankerbhupalpally"): "jayashankar",
    ("TG", "kumarambheemasifabad"): "komarambheem",
    # Sikkim (2021 outlines: East/West/North/South District; renamed after their seats, and two new districts)
    ("SK", "gangtok"): "east", ("SK", "pakyong"): "east", ("SK", "namchi"): "south",
    ("SK", "mangan"): "north", ("SK", "gyalshing"): "west", ("SK", "soreng"): "west",
    ("SK", "westsikkim"): "west", ("SK", "eastsikkim"): "east", ("SK", "northsikkim"): "north",
    ("SK", "southsikkim"): "south", ("SK", "geyzing"): "west",
    # Tamil Nadu
    ("TN", "thoothukudi"): "thoothukkudi", ("TN", "tuticorin"): "thoothukkudi", ("TN", "thenilgiris"): "nilgiris",
    # Uttar Pradesh
    ("UP", "prayagraj"): "allahabad", ("UP", "ayodhya"): "faizabad", ("UP", "bhadohi"): "santravidasnagar",
    ("UP", "santravidasnagarbhadohi"): "santravidasnagar", ("UP", "shrawasti"): "shravasti",
    ("UP", "lakhimpurkheri"): "kheri", ("UP", "amroha"): "jyotibaphulenagar", ("UP", "hathras"): "mahamayanagar",
    ("UP", "kasganj"): "kanshiramnagar",
    # Union territories whose districts are enclaves inside a neighbouring state's hexes
    ("PY", "pondicherry"): "puducherry", ("LD", "lakshadweep"): "lakshadweep",
    # Uttarakhand
    ("UT", "haridwar"): "hardwar", ("UT", "pauri"): "garhwal", ("UT", "paurigarhwal"): "garhwal",
    ("UT", "paurigarwal"): "garhwal",
    # West Bengal
    ("WB", "eastmedinipur"): "purbamedinipur", ("WB", "westmedinipur"): "paschimmedinipur",
    ("WB", "northpraganas"): "northtwentyfourparganas", ("WB", "northparganas"): "northtwentyfourparganas",
    ("WB", "southpraganas"): "southtwentyfourparganas", ("WB", "southparganas"): "southtwentyfourparganas",
    ("WB", "purbabardhaman"): "barddhaman", ("WB", "paschimbardhaman"): "paschimbarddhaman",
    ("WB", "coochbehar"): "kochbihar", ("WB", "howrah"): "haora", ("WB", "hooghly"): "hugli",
    ("WB", "darjeeling"): "darjiling", ("WB", "purulia"): "puruliya",
}

GENERIC = {"nagar", "north", "south", "east", "west", "central", "rural", "urban", "city", "district"}
_PLAIN = re.compile(r"\b(district|dist|dt)\b", re.I)


def dnorm(name: str) -> str:
    return norm(_PLAIN.sub("", name or ""))


class World:
    def __init__(self):
        w = load_interim("_world")
        self.raw = w
        self.grid = HexGrid(**w["grid"])
        self.proj = MapProjection(**w["projection"])
        self.owner, self.county = w["owner"], w["county"]
        self.samples, self.samples2011 = w["county_samples"], w["county2011_samples"]
        self.states = w["states"]  # LGD codes in world order
        self.geoids, self.names, self.dstate = w["counties"], w["county_names"], w["county_state"]
        self.codes2011 = w["counties2011"]
        self.state_index = {code: k for k, code in enumerate(self.states)}
        self.land = [i for i, o in enumerate(self.owner) if o >= 0]

    def cell_of(self, lon: float, lat: float) -> int:
        return self.grid.cell_at(*self.proj(lon, lat))

    def spread_2011(self, values: dict[str, float]) -> list[float | None]:
        """Per-hex share of each Census 2011 district's value, ∝ the district's sample points in the hex.

        A hex all of whose samples fall in districts without a value is None; hexes off India are None.
        """
        count = Counter(k for i in self.land for k in self.samples2011[i] if k >= 0)
        out: list[float | None] = [None] * self.grid.size
        for i in self.land:
            tot, known = 0.0, False
            for k in self.samples2011[i]:
                if k < 0 or not count[k]:
                    continue
                v = values.get(self.codes2011[k])
                if v is None:
                    continue
                tot += v / count[k]
                known = True
            out[i] = tot if known else None
        return out

    def by_district(self, cell_values: list[float | None]) -> list[float | None]:
        """2021-district totals of per-hex values: each hex's value is split over its 7 samples' districts (a sample
        outside every district goes to the hex's own district)."""
        out: list[float | None] = [None] * len(self.geoids)
        for i in self.land:
            v = cell_values[i]
            if v is None:
                continue
            for k in self.samples[i]:
                d = k if k >= 0 else self.county[i]
                if d >= 0:
                    out[d] = (out[d] or 0.0) + v / 7
        return out


class DistrictMatcher:
    """(state abbr, name) → index of the 2021 district (world order), or None; `how` tells which rule matched."""

    def __init__(self, world: World, state_abbr_by_code: dict[str, str], geonames: dict | None):
        self.w = world
        self.by_state: dict[str, dict[str, int]] = defaultdict(dict)
        for k, (name, code) in enumerate(zip(world.names, world.dstate)):
            ab = state_abbr_by_code.get(code)
            if ab:
                self.by_state[ab][dnorm(name)] = k
        self.abbr_of_code = state_abbr_by_code
        self.points: dict[str, list[tuple[float, float, int]]] = defaultdict(list)  # name → [(lon, lat, pop)]
        if geonames:
            for p in geonames["districts"]:
                self.points[dnorm(p["name"])].append((p["lon"], p["lat"], 10**9))
                self.points[dnorm(p["ascii"])].append((p["lon"], p["lat"], 10**9))
            for p in geonames["places"]:
                self.points[dnorm(p["ascii"])].append((p["lon"], p["lat"], p["pop"]))

    def match(self, state: str, name: str) -> tuple[int | None, str]:
        d, how = self._match(state, name)
        if d is None and "(" in name:  # "Ananthpuram (Anantapur)", "Dhar (Pithampur)": try each part
            for part in re.split(r"[()]", name):
                if part.strip():
                    d, how = self._match(state, part)
                    if d is not None:
                        return d, how
        return d, how

    def _match(self, state: str, name: str) -> tuple[int | None, str]:
        table = self.by_state.get(state, {})
        n = dnorm(name)
        if n in table:
            return table[n], "name"
        r = RENAMES.get((state, n))
        if r and r in table:
            return table[r], "rename"
        n = r or n
        close = difflib.get_close_matches(n, list(table), n=1, cutoff=0.82)
        if close:
            return table[close[0]], "spelling"
        for key, k in table.items():  # one name starts or ends the other ("Agar Malwa" / "Agar")
            short, long_ = sorted((key, n), key=len)
            if (len(short) >= 4 and short not in GENERIC and len(short) >= 0.5 * len(long_)
                    and (long_.startswith(short) or long_.endswith(short))):
                return k, "contains"
        hits = [t[n] for st, t in self.by_state.items() if n in t]  # a UT enclave filed under its neighbour (Daman, Yanam)
        if len(hits) == 1:
            return hits[0], "other state"
        # GeoNames: the district's (or its headquarters town's) point, inside this state on the map
        for lon, lat, _ in sorted(self.points.get(n, []), key=lambda p: -p[2]):
            c = self.w.cell_of(lon, lat)
            if c >= 0 and self.w.owner[c] >= 0 and self.w.county[c] >= 0:
                d = self.w.county[c]
                if self.abbr_of_code.get(self.w.dstate[d]) == state:
                    return d, "geonames"
        return None, "unmatched"
