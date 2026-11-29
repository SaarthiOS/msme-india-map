"""Lenses: every hex coloured by one measure (lenses.json).

India fork of usaciv's lenses.py; the domain rule (2nd-98th percentile of hexes, rounded outward) and the colour ramps
are upstream's. Two kinds of lens:

* District figures (Udyam, ASUSE) give each hex the mean of the values of the districts under its seven sample
  points, so district borders blur by at most one hex.
* Census 2011 household-industry counts spread to hexes (see districts_data.py) give the artisans lens.

India × MSME: every lens is an MSME measure (registrations, informal enterprises, artisans).
"""

from __future__ import annotations

import math

from ..core.store import load_interim, write_web
from .economy import MFG_FAMILIES, UNSPECIFIED, leading_family, makers_summary, national_register
from .india import World

REQUIRES = ["_world", "_districts", "udyam_register"]
LATEST, BASE = "2025-26", "2022-23"
PRODUCES = ["lenses.json"]

GROUPS = [{"id": "msme", "name": "Registered MSMEs"}, {"id": "informal", "name": "Informal enterprises"},
          {"id": "manufacturing", "name": "Manufacturing MSMEs"}, {"id": "crafts", "name": "Crafts"}]
REG = "udyam_register"
DOMAIN_NOTE = " Colours span the 2nd–98th percentile of hexes; values beyond are drawn at the end colours."
CENSUS = "census2011"
UD = "udyam_districts"
AS = "asuse_districts"


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(0.02 * (len(vals) - 1))], vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


def _r(v, nd):
    return None if v is None else round(v, nd)


def build() -> None:
    w = World()
    dd = load_interim("_districts")
    cells, districts = dd["cells"], dd["districts"]
    size = w.grid.size

    def cell_rate(num_keys, den_keys, nd=4, den_minus=None):
        out = [None] * size
        for i in w.land:
            num = [cells[k][i] for k in num_keys]
            den = [cells[k][i] for k in den_keys]
            sub = cells[den_minus][i] if den_minus else 0
            if None in num or None in den or sub is None:
                continue
            d = sum(den) - sub
            out[i] = round(sum(num) / d, nd) if d > 0 else None
        return out

    def district_lens(fn, nd=4):
        """Each hex: the mean over its 7 sample points of their districts' values (None if none has one)."""
        dv = [fn(d) for d in districts]
        out = [None] * size
        for i in w.land:
            vals = [dv[k if k >= 0 else w.county[i]] for k in w.samples[i] if (k if k >= 0 else w.county[i]) >= 0]
            vals = [v for v in vals if v is not None]
            out[i] = round(sum(vals) / len(vals), nd) if vals else None
        return out

    def ud(d, key):
        u = d.get("udyam")
        return u.get(key) if u else None

    def per1000(d):
        u, pop = d.get("udyam"), (d.get("census") or {}).get("pop")
        return u["total"] / pop * 1000 if u and pop else None

    def share(key, of="total"):
        return lambda d: (ud(d, key) / ud(d, of)) if ud(d, of) else None

    def asuse_rate(num, den):
        def f(d):
            a = d.get("asuse")
            return a[num] / a[den] if a and a.get(num) is not None and a.get(den) else None
        return f

    def momentum(d):
        y = d.get("udyam_years") or {}
        a, b = y.get(BASE), y.get(LATEST)
        return b / a if a and b is not None and a >= 50 else None

    def new_per1000(d):
        y, pop = d.get("udyam_years") or {}, (d.get("census") or {}).get("pop")
        return y.get(LATEST) / pop * 1000 if pop and y.get(LATEST) is not None else None

    def small_medium(d):
        u = d.get("udyam")
        return (u["small"] + u["medium"]) / u["total"] if u and u.get("total") else None

    def informal_per1000(d):
        a, pop = d.get("asuse"), (d.get("census") or {}).get("pop")
        return a["establishments"] / pop * 1000 if a and pop and a.get("establishments") is not None else None

    survey = "Survey estimates for each district; relative standard errors are often 10-30%."
    nat_reg = national_register()
    msum = [makers_summary(d.get("udyam_reg"), nat_reg, (d.get("census") or {}).get("pop")) for d in districts]
    lens_fams = [f for f in MFG_FAMILIES if f["id"] not in UNSPECIFIED]
    fam_index = {f["id"]: k for k, f in enumerate(lens_fams)}
    leading = [None] * size
    for i in w.land:
        k = w.county[i]
        if k >= 0 and msum[k]:
            lead = leading_family({"workers": msum[k]["units"], "families": msum[k]["families"]}, min_workers=100)
            leading[i] = fam_index.get(lead) if lead else None
    index_of = {id(d): k for k, d in enumerate(districts)}
    reg_note = "Udyam counts registered MSMEs; a unit's first listed NIC activity is taken as its main one."
    specs = [
        dict(id="msme_density", group="msme", name="MSME density", icon="l-msme", emoji="🏭",
             unit="Udyam registrations per 1,000 people", format="float", scale="log", higher_is="good", source=UD,
             values=district_lens(per1000, 1), ramp=["#1a0f05", "#4a2a0b", "#8a4f12", "#c98a24", "#ecc45a", "#fff2b8"],
             description="Micro, small and medium enterprises registered on Udyam in FY2021-22 to FY2025-26 per 1,000 "
             "residents (Census 2011 population).",
             note="Counts registrations, which are voluntary: outreach drives (and old populations) raise it."),
        dict(id="new_msmes", group="msme", name="New MSMEs", icon="l-growth", emoji="🌱",
             unit="FY2025-26 registrations per 1,000 people", format="float", scale="log", higher_is="good", source=UD,
             values=district_lens(new_per1000, 2), ramp=["#06140a", "#123d1c", "#23662e", "#4c9a3e", "#97cc5c", "#e9f7b8"],
             description="MSMEs newly registered on Udyam in FY2025-26 per 1,000 residents: where the enterprise base "
             "is growing now (the Food yield)."),
        dict(id="momentum", group="msme", name="Momentum", icon="l-growth", emoji="📈",
             unit="FY2025-26 registrations ÷ FY2022-23", format="float", scale="log", higher_is="good", source=UD,
             values=district_lens(momentum, 2), ramp=["#03051a", "#4c1d4b", "#a11a5b", "#e83f3f", "#f69c73", "#faebdd"],
             description="New Udyam registrations in FY2025-26 divided by those in FY2022-23 (districts with at least "
             "50 in FY2022-23). Above 1: registrations are speeding up."),
        dict(id="manufacturing", group="msme", name="Makers' share", icon="l-manufacturing", emoji="⚙️",
             unit="manufacturing share of Udyam registrations", format="pct", scale="linear", higher_is="neutral",
             source=UD, values=district_lens(share("manufacturing")),
             ramp=["#10141c", "#283447", "#4a5d78", "#7b8fa8", "#b5c2d3", "#eef2f7"],
             description="Manufacturing MSMEs as a share of all MSMEs registered on Udyam, FY2021-22 to FY2025-26."),
        dict(id="trading", group="msme", name="Traders", icon="l-trading", emoji="🏪",
             unit="trading share of Udyam registrations", format="pct", scale="linear", higher_is="neutral",
             source=UD, values=district_lens(share("trading")),
             ramp=["#0b1a1c", "#123f43", "#1f6b6c", "#3d9a92", "#86c9b6", "#dff4ea"],
             description="Trading MSMEs (shops and wholesalers) as a share of all Udyam registrations, FY2021-22 to "
             "FY2025-26. Trading enterprises could register on Udyam only from July 2021."),
        dict(id="small_medium", group="msme", name="Small & medium", icon="l-msme", emoji="🏗️",
             unit="small and medium share of Udyam registrations", format="pct", scale="log", higher_is="good",
             source=UD, values=district_lens(small_medium),
             ramp=["#0d0a1f", "#2a1f5c", "#4b3a99", "#7a62c9", "#b39be6", "#ece4ff"],
             description="Small and medium enterprises as a share of all Udyam registrations (the rest are micro): "
             "where firms grow past a micro unit."),
        dict(id="informal_density", group="informal", name="Informal firms", icon="l-trading", emoji="🛖",
             unit="informal establishments per 1,000 people", format="float", scale="linear", higher_is="neutral",
             source=AS, values=district_lens(informal_per1000, 1),
             ramp=["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"],
             description="Informal non-farm establishments (ASUSE 2025) per 1,000 residents (Census 2011 population): "
             "micro enterprises whether or not they are on Udyam.", note=survey),
        dict(id="productivity", group="informal", name="Productivity", icon="l-income", emoji="💰",
             unit="GVA per worker, ₹ a year", format="inr", scale="log", higher_is="good", source=AS,
             values=district_lens(asuse_rate("gva", "workers"), 0),
             ramp=["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
             description="Gross value added per worker in informal non-farm market enterprises (ASUSE 2025).",
             note=survey),
        dict(id="wage", group="informal", name="Wages", icon="l-income", emoji="💵",
             unit="emoluments per hired worker, ₹ a year", format="inr", scale="log", higher_is="good", source=AS,
             values=district_lens(asuse_rate("wage_bill_index", "hiring_est"), 0),
             ramp=["#04121f", "#0b3350", "#145a80", "#2a87ad", "#6bbbd0", "#d6f1f2"],
             description="What informal establishments pay a hired worker in a year (ASUSE 2025).", note=survey),
        dict(id="hiring", group="informal", name="Employers", icon="l-people", emoji="🤝",
             unit="share of informal establishments that hire", format="pct", scale="log", higher_is="good", source=AS,
             values=district_lens(asuse_rate("hiring_est", "establishments")),
             ramp=["#1f0d05", "#4f2208", "#86400d", "#c26a1b", "#eba552", "#fde3b0"],
             description="Informal establishments with at least one hired worker, as a share of all (ASUSE 2025); the "
             "rest are run by the owner and family alone.", note=survey),
        dict(id="registered", group="informal", name="Formalised", icon="l-msme", emoji="📝",
             unit="share of informal establishments registered", format="pct", scale="linear", higher_is="good",
             source=AS, values=district_lens(asuse_rate("registered_est", "establishments")),
             ramp=["#0a1a12", "#11402b", "#1b6b46", "#2f9a66", "#71c793", "#d4f2dc"],
             description="Informal establishments registered under any act or authority (Udyam, GST, shops and "
             "establishments …), as a share of all (ASUSE 2025).", note=survey),
        dict(id="women_workers", group="informal", name="Women at work", icon="l-women", emoji="👩‍🏭",
             unit="share of workers in informal enterprises", format="pct", scale="linear", higher_is="good",
             source=AS, values=district_lens(asuse_rate("female_workers", "workers")),
             ramp=["#1a0a2e", "#3f1d6b", "#6a3fa0", "#9a72c9", "#c9a9e6", "#f3e8ff"],
             description="Women as a share of all workers in informal non-farm enterprises (ASUSE 2025).", note=survey),
        dict(id="women_owned", group="informal", name="Women-owned", icon="l-women-owned", emoji="👩‍💼",
             unit="share of proprietary enterprises", format="pct", scale="linear", higher_is="good", source=AS,
             values=district_lens(asuse_rate("female_owned_est", "proprietary_est")),
             ramp=["#2b0b1e", "#5e1742", "#93275f", "#c84f7c", "#ea8fa8", "#fbd9e1"],
             description="Share of proprietary informal enterprises owned by a woman (ASUSE 2025).", note=survey),
        dict(id="makers_density", group="manufacturing", name="Makers per 1,000", icon="l-manufacturing", emoji="🏭",
             unit="manufacturing MSMEs per 1,000 people", format="float", scale="log", higher_is="good", source=REG,
             values=district_lens(lambda d: (msum[index_of[id(d)]] or {}).get("per_1000"), 2),
             ramp=["#120c1c", "#2c2147", "#4b3f7a", "#7a6bb0", "#b3a6dc", "#efe9ff"],
             description="MSMEs on the Udyam register whose main activity is manufacturing (NIC 10-33), per 1,000 "
             "residents (Census 2011 population).", note=reg_note),
        dict(id="mfg_leading", group="manufacturing", name="Leading industry", icon="l-manufacturing", emoji="🏷️",
             unit="most over-represented manufacturing family", format="category", scale="linear", higher_is="neutral",
             source=REG, values=leading, categories=[{k: f[k] for k in ("id", "name", "color")} for f in lens_fams],
             ramp=[f["color"] for f in lens_fams], domain=[0, len(lens_fams) - 1],
             description="The manufacturing family most over-represented among the district's manufacturing MSMEs on "
             "the Udyam register against India's (its share ÷ India's share), among families with at least 10% of "
             "them. Each hex shows its own district.", note=reg_note),
        dict(id="artisans", group="crafts", name="Artisans", icon="l-artisans", emoji="🧵",
             unit="household-industry share of workers", format="pct", scale="log", higher_is="neutral",
             source=CENSUS, values=cell_rate(["household_industry"], ["workers"]),
             ramp=["#1c0a24", "#47174f", "#7b2c74", "#b45088", "#e08aa2", "#fbd4d8"],
             description="Household-industry workers (weavers, potters, artisans working at home with family labour) "
             "as a share of all workers (Census 2011)."),
    ]
    lenses = []
    for sp in specs:
        fixed = sp.get("domain")  # a categorical lens: indices into its categories
        dom = fixed or percentile_domain(sp["values"], sp["scale"] == "log")
        if dom is None:
            print(f"    ! lens {sp['id']}: no values")
            continue
        lenses.append({**{k: v for k, v in sp.items() if k != "values"}, "domain": dom,
                       "description": sp["description"] + ("" if fixed else DOMAIN_NOTE), "values": sp["values"]})
    write_web("lenses.json", {"vintage": "Udyam FY2021-22 to FY2025-26 and the live Udyam register; ASUSE 2025; Census 2011", "groups": GROUPS,
                              "lenses": lenses})
    print("    " + ", ".join(f"{l['id']} {l['domain']}" for l in lenses))
