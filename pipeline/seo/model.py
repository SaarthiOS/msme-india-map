"""What the crawlable pages say, computed from the built data in web/data (and nothing else).

Every figure on a generated page is read or derived here: ratios and ranks are computed from the same rows the map
draws, so a page and the map never disagree. Missing data stays None and is left off the page, never shown as 0.
"""

from __future__ import annotations

import json
import re
from functools import cached_property
from pathlib import Path

from ..core.hexgrid import HexGrid
from . import fmt

# The eight states of the North Eastern Region, for the ranking pages' answers about the Northeast.
NORTHEAST = ("AR", "AS", "MN", "ML", "MZ", "NL", "SK", "TR")

# Momentum = new Udyam registrations in FY2025-26 ÷ FY2022-23, as in the Momentum lens and the city panel.
FY_BASE, FY_LAST = "2022-23", "2025-26"
MOMENTUM_MIN_BASE = 50  # the lens's floor: at least 50 registrations in FY2022-23 (build/lenses.py, ui/infoPanel.js)
# The "fastest-growing districts" ranking asks for a bigger base, so a district going from 95 to 1,000 does not lead.
RANK_MIN_BASE = 1000

# District pages: the districts with the most Udyam registrations that pass the completeness rule below, at most this
# many. Each page must answer "how many", "how fast" and "what they make" from the data, and carry at least
# DISTRICT_MIN_EXTRAS of the four extras (Udyam to date, an ODOP product, an ASUSE estimate, clusters or GI products).
DISTRICT_PAGE_CAP = 150
DISTRICT_MIN_EXTRAS = 3

# Statistical sources (sources.json ids) cited by the pages; base-map sources (relief, land cover, rivers, roads,
# GeoNames) carry no statistics and are credited on the map's Almanac and in the licence section.
# Union territories whose districts the map would draw inside a neighbouring state, as {UT: [city ids]}: the pages then
# say so on both sides. Empty: pipeline/build/world.py gives every UT district smaller than a hex (Chandigarh,
# Puducherry's four, Daman and Diu, Lakshadweep) a hex of its own UT, so each UT's figures are its own.
DRAWN_IN_NEIGHBOUR: dict[str, list[str]] = {}

STAT_SOURCES = ["udyam_districts", "udyam_live_districts", "udyam_states", "udyam_register", "udyam_units_2021",
                "asuse_districts", "asuse_states", "census2011", "census2011_b18", "odop", "sfurti", "mse_cdp",
                "gi_registry", "india_boundaries"]


def momentum(years: dict | None, floor: int = MOMENTUM_MIN_BASE) -> float | None:
    if not years:
        return None
    a, b = years.get(FY_BASE), years.get(FY_LAST)
    if a is None or b is None or a < floor:
        return None
    return b / a


def _load(data_dir: Path, name: str):
    return json.loads((data_dir / f"{name}.json").read_text(encoding="utf-8"))


class Data:
    """The built data, plus lookups the pages share."""

    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.nation = _load(self.dir, "nation")
        self.n = self.nation["nation"]
        self.cities = _load(self.dir, "cities")
        self.states = _load(self.dir, "states")
        self.lenses = _load(self.dir, "lenses")
        self.sources = {s["id"]: s for s in _load(self.dir, "sources")}
        self.resources = _load(self.dir, "resources")
        self.district_info = _load(self.dir, "districts").get("cities", {})
        self.years = list(self.nation.get("udyam_years") or [])
        self.state_by_abbr = {s["abbr"]: s for s in self.states}
        self.city_by_id = {c["id"]: c for c in self.cities}
        self.families = {f["id"]: f["name"] for f in self.nation.get("mfg_families") or []}
        self.gi_kinds = self.nation.get("gi_kinds") or {}
        self.nic_names = self.nation.get("nic_names") or {}

    # --- dates ------------------------------------------------------------------------------------------------------
    def retrieved(self, sid: str) -> str | None:
        files = self.sources.get(sid, {}).get("files") or []
        dates = sorted(f["retrieved"][:10] for f in files if f.get("retrieved"))
        return dates[-1] if dates else None

    @cached_property
    def build_date(self) -> str:
        """The newest retrieval date of any source: the pages' dateModified and the sitemap's lastmod."""
        dates = [self.retrieved(s) for s in self.sources]
        return max(d for d in dates if d)

    @cached_property
    def udyam_now_date(self) -> str:
        """The day the data.gov.in "Udyam to date" tables were updated (from the source's vintage), else fetched."""
        v = self.sources.get("udyam_live_districts", {}).get("vintage", "")
        m = re.search(r"\d{4}-\d{2}-\d{2}", v)
        return m.group(0) if m else self.retrieved("udyam_live_districts")

    def source_line(self, sid: str) -> dict | None:
        s = self.sources.get(sid)
        if not s:
            return None
        vintage = s.get("vintage") or ""
        got = self.retrieved(sid)
        if got and "as fetched" in vintage:
            vintage = vintage.replace("as fetched", f"as fetched on {fmt.day(got)}")
        return {"id": sid, "title": s["title"], "publisher": s.get("publisher") or "", "vintage": vintage,
                "url": s.get("homepage") or (s.get("files") or [{}])[0].get("url"), "licence": s.get("license") or "",
                "retrieved": got}

    # --- national figures -------------------------------------------------------------------------------------------
    @cached_property
    def n_cities(self) -> int:
        """District cities with statistics: the map's 717 (Muzaffarabad and Mirpur, districts of Jammu and Kashmir
        on the official map, have no figures in these sources, so they are not counted)."""
        return sum(1 for c in self.cities if c.get("population") is not None)

    @cached_property
    def ranked_cities(self) -> int:
        return sum(1 for c in self.cities if (c.get("ranks") or {}).get("msmes") is not None)

    @cached_property
    def ranked_states(self) -> int:
        return sum(1 for s in self.states if (s.get("ranks") or {}).get("msmes") is not None)

    @cached_property
    def live_total(self) -> dict[str, int]:
        """The MSME Dashboard's Udyam and Udyam Assist totals, summed over the states and UTs."""
        rows = [s["udyam_live"] for s in self.states if s.get("udyam_live")]
        return {k: sum(r[k] for r in rows) for k in ("udyam", "ime", "micro", "small", "medium")}

    @cached_property
    def india_momentum(self) -> float:
        return momentum(self.n.get("udyam_years"))

    # --- districts --------------------------------------------------------------------------------------------------
    @cached_property
    def districts(self) -> list["District"]:
        """Every district city with Udyam figures, most registrations first (cities.json order)."""
        rows = [District(self, c) for c in self.cities if (c.get("udyam") or {}).get("total") is not None]
        slug_count: dict[str, int] = {}
        for d in rows:
            slug_count[d.base_slug] = slug_count.get(d.base_slug, 0) + 1
        for d in rows:
            d.slug = d.base_slug if slug_count[d.base_slug] == 1 else f"{d.base_slug}-{fmt.slugify(d.state['name'])}"
        return rows

    @cached_property
    def paged_districts(self) -> list["District"]:
        out = []
        for d in self.districts:
            if len(out) >= DISTRICT_PAGE_CAP:
                break
            if d.eligible:
                out.append(d)
        return out

    @cached_property
    def paged_ids(self) -> set[str]:
        return {d.id for d in self.paged_districts}

    @cached_property
    def growth_ranking(self) -> list["District"]:
        """Districts with at least RANK_MIN_BASE registrations in FY2022-23, fastest momentum first."""
        rows = [d for d in self.districts if momentum(d.c.get("udyam_years"), RANK_MIN_BASE) is not None]
        return sorted(rows, key=lambda d: (-d.momentum, -d.total, d.id))

    @cached_property
    def growth_rank(self) -> dict[str, int]:
        return {d.id: i + 1 for i, d in enumerate(self.growth_ranking)}

    def districts_in(self, abbr: str) -> list["District"]:
        return [d for d in self.districts if d.abbr == abbr]

    @cached_property
    def district_by_id(self) -> dict[str, "District"]:
        return {d.id: d for d in self.districts}

    @cached_property
    def neighbours(self) -> dict[str, list[str]]:
        """{city id: ids of the cities whose districts share a hex edge with it on the map}: what "around" a district
        means on the district pages. Read from world.json's hex grid, the same cells the map draws."""
        world = _load(self.dir, "world")
        grid = HexGrid(**world["grid"])
        by_geoid = {g: c["id"] for c in self.cities for g in c.get("counties") or []}
        cell_city = [by_geoid.get(world["counties"][k]["geoid"]) if k >= 0 else None for k in world["county"]]
        out: dict[str, set[str]] = {}
        for i, cid in enumerate(cell_city):
            if cid is None:
                continue
            for j in grid.neighbours(i):
                other = cell_city[j]
                if other and other != cid:
                    out.setdefault(cid, set()).add(other)
        return {k: sorted(v) for k, v in out.items()}

    # --- states -----------------------------------------------------------------------------------------------------
    @cached_property
    def state_pages(self) -> list["State"]:
        return [State(self, s) for s in self.states]

    @cached_property
    def state_page_by_abbr(self) -> dict[str, "State"]:
        return {s.abbr: s for s in self.state_pages}

    @cached_property
    def state_growth_ranking(self) -> list["State"]:
        rows = [s for s in self.state_pages if s.momentum is not None]
        return sorted(rows, key=lambda s: (-s.momentum, s.name))

    # --- resources --------------------------------------------------------------------------------------------------
    def items(self, kind: str) -> list[dict]:
        if kind == "gi":
            return [i for i in self.resources.get("items", []) if i["type"].startswith("gi_")]
        return [i for i in self.resources.get("items", []) if i["type"] == kind]

    @cached_property
    def gi_placed(self) -> dict[tuple[str, str], str]:
        """{(state abbr, GI name): city id} for the GI products placed in a district (resources.json, as on the map)."""
        out: dict[tuple[str, str], str] = {}
        for i in self.items("gi"):
            if i.get("cbsa"):
                out.setdefault((i["state"], i["name"]), i["cbsa"])
        return out

    def fam(self, fid: str) -> str:
        return self.families.get(fid, fid)

    def nic_division(self, nic: str | None) -> str | None:
        """An NIC 2-digit code's manufacturing family name ("14" → "Apparel & leather")."""
        if not nic:
            return None
        for f in self.nation.get("mfg_families") or []:
            if str(nic)[:2] in f.get("divisions", []):
                return f["name"]
        return None


class District:
    """A district city (a district, or a metro of several) with Udyam figures."""

    def __init__(self, data: Data, c: dict):
        self.data, self.c = data, c
        self.id = c["id"]
        self.abbr = c["states"][0]
        self.state = data.state_by_abbr[self.abbr]
        self.base_slug = self.id.split("-", 1)[1]
        self.slug = self.base_slug
        full = c["full"]
        suffix = ", " + self.state["name"]
        rest = full[: -len(suffix)] if full.endswith(suffix) else full
        if ":" in rest:  # "Mumbai: 2 districts (Mumbai, Mumbai Suburban)"
            place, note = rest.split(":", 1)
            self.place, self.label, self.note = place.strip(), place.strip(), note.strip()
        else:  # "Ludhiana district", "Imphal East district (with Thoubal)"
            m = re.match(r"^(.*?) district\b", rest)
            self.place = m.group(1) if m else rest
            self.label, self.note = rest, None
        self.map_name = c["name"]
        u = c["udyam"]
        self.u = u
        self.total = u["total"]
        self.years = c.get("udyam_years") or {}
        self.momentum = momentum(self.years)
        self.info = data.district_info.get(self.id) or {}

    # Where it sits in the site and on the map.
    @property
    def path(self) -> str:
        return f"districts/{self.slug}/"

    @property
    def hash(self) -> str:
        return f"#city={self.id}"

    @property
    def state_name(self) -> str:
        return self.state["name"]

    @property
    def has_page(self) -> bool:
        return self.id in self.data.paged_ids

    # What the district makes.
    @property
    def odop(self) -> list[dict]:
        seen, out = set(), []
        order = {"Primary": 0, "Secondary": 1, "Tertiary": 2}
        for p in sorted(self.info.get("products") or [], key=lambda p: order.get(p.get("category"), 3)):
            name = (p.get("product") or "").strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                out.append(p)
        return out

    @property
    def census_families(self) -> list[tuple[str, int]]:
        m = self.c.get("manufacturing") or {}
        rows = [(self.data.fam(f[0]), f[1]) for f in m.get("families") or [] if f[0] != "other" and f[1]]
        return rows[:3]

    @property
    def udyam_families(self) -> list[tuple[str, int, float]]:
        mk = self.c.get("makers") or {}
        units = mk.get("units") or 0
        return [(self.data.fam(f[0]), f[1], f[1] / units) for f in (mk.get("families") or [])[:3] if units and f[1]]

    @property
    def informal(self) -> dict | None:
        a = self.c.get("asuse")
        return a if a and a.get("female_owned") is not None else None

    @property
    def crafts(self) -> bool:
        return bool(self.c.get("clusters") or self.c.get("cfc") or self.c.get("gi"))

    # The completeness rule (see DISTRICT_PAGE_CAP).
    @property
    def extras(self) -> dict[str, bool]:
        return {"udyam_now": bool(self.c.get("udyam_now")), "odop": bool(self.odop),
                "asuse": self.informal is not None, "clusters_or_gi": self.crafts}

    @property
    def eligible(self) -> bool:
        makes = bool(self.odop or self.census_families or self.udyam_families)
        return self.momentum is not None and makes and sum(self.extras.values()) >= DISTRICT_MIN_EXTRAS

    # Ranks.
    @property
    def india_rank(self) -> int | None:
        return (self.c.get("ranks") or {}).get("msmes")

    @property
    def state_rank(self) -> tuple[int, int]:
        rows = self.data.districts_in(self.abbr)
        return [d.id for d in rows].index(self.id) + 1, len(rows)

    @property
    def growth_rank(self) -> int | None:
        return self.data.growth_rank.get(self.id)

    @property
    def state_growth_rank(self) -> tuple[int, int] | None:
        rows = [d for d in self.data.growth_ranking if d.abbr == self.abbr]
        ids = [d.id for d in rows]
        return (ids.index(self.id) + 1, len(ids)) if self.id in ids else None

    def related(self, limit: int = 5) -> list["District"]:
        """Paged districts of the same state nearest in registrations, then the map's peers (similar MSME count)."""
        same = [d for d in self.data.districts_in(self.abbr) if d.has_page and d.id != self.id]
        same.sort(key=lambda d: (abs(d.total - self.total), d.id))
        out = same[:3]
        for pid in self.c.get("peers") or []:
            d = next((x for x in self.data.paged_districts if x.id == pid), None)
            if d and d not in out and d.id != self.id:
                out.append(d)
        return out[:limit]


class State:
    """A state or union territory (all 36, in world.json order)."""

    def __init__(self, data: Data, s: dict):
        self.data, self.s = data, s
        self.abbr, self.name, self.fips = s["abbr"], s["name"], s["fips"]
        self.slug = fmt.slugify(self.name)
        self.u = s.get("udyam")
        self.years = s.get("udyam_years") or {}
        self.momentum = momentum(self.years)
        self.live = s.get("udyam_live")

    @property
    def path(self) -> str:
        return f"states/{self.slug}/"

    @property
    def hash(self) -> str:
        return f"#state={self.abbr}"

    @property
    def total(self) -> int | None:
        return (self.u or {}).get("total")

    @property
    def districts(self) -> list[District]:
        return self.data.districts_in(self.abbr)

    @property
    def rank(self) -> int | None:
        return (self.s.get("ranks") or {}).get("msmes")

    @property
    def growth_rank(self) -> int | None:
        ids = [x.abbr for x in self.data.state_growth_ranking]
        return ids.index(self.abbr) + 1 if self.abbr in ids else None

    @property
    def drawn_in(self) -> list[dict]:
        """Cities of this UT that the map draws inside a neighbouring state (DRAWN_IN_NEIGHBOUR)."""
        return [self.data.city_by_id[i] for i in DRAWN_IN_NEIGHBOUR.get(self.abbr, []) if i in self.data.city_by_id]

    @property
    def hosted(self) -> list[tuple["State", District]]:
        """(UT, district) pairs: other UTs' districts, with Udyam figures, that the map counts in this state."""
        by_id = {d.id: d for d in self.data.districts_in(self.abbr)}
        return [(self.data.state_page_by_abbr[ut], by_id[i]) for ut, ids in DRAWN_IN_NEIGHBOUR.items() for i in ids
                if i in by_id]

    @staticmethod
    def ut_label(ut: "State", d: District) -> str:
        """"Chandigarh", "Karaikal (Puducherry)": a hosted district named with its UT unless they share a name."""
        return d.place if d.place == ut.name else f"{d.place} ({ut.name})"

    @property
    def gi_names(self) -> list[tuple[str, str, int]]:
        """(name, kind, registrations) with repeated names folded: the GI list names a few products twice."""
        out: dict[tuple[str, str], int] = {}
        for g in self.s.get("gi_list") or []:
            key = (g["name"], g.get("kind") or "")
            out[key] = out.get(key, 0) + 1
        return [(n, k, c) for (n, k), c in out.items()]
