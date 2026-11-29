"""Validate web/data/*.json against docs/DATA_CONTRACTS.md (India fork) and report data quality.

    python -m pipeline check

India fork of usaciv's check.py. The framework (PASS / NOTE / WARN / FAIL lines, exit code 1 on any FAIL, and the
builder check() discovery of part 3) is upstream's; the contract and quality checks are rewritten for the India
files: the 15 km grid with two district geographies, district cities, Udyam / ASUSE / Census 2011 profiles.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from .core.paths import INTERIM, WEB_DATA

REQUIRED = ["world.json", "cities.json", "states.json", "nation.json", "lenses.json", "sources.json"]
OPTIONAL = ["resources.json"]
YIELD_KEYS = ["food", "production", "gold", "science", "culture"]
LENS_FORMATS = {"int", "inr", "usd", "pct", "float", "minutes", "years", "category"}
LENS_SCALES = {"log", "linear"}
HIGHER_IS = {"good", "bad", "neutral"}
COLOR = re.compile(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?([0-9a-fA-F]{2})?$")
POP_KEPT_MIN = 0.995  # cities' Census 2011 population ÷ India's
STATES_EXPECTED = 36


class Report:
    """Collects PASS/WARN/FAIL/NOTE lines and prints them as they come."""

    def __init__(self, quiet: bool = False):
        self.lines: list[tuple[str, str]] = []
        self.quiet = quiet

    def _add(self, level: str, msg: str) -> None:
        self.lines.append((level, msg))
        if not self.quiet:
            print(f"  {level:4}  {msg}")

    def ok(self, msg):
        self._add("PASS", msg)

    def warn(self, msg):
        self._add("WARN", msg)

    def fail(self, msg):
        self._add("FAIL", msg)

    def note(self, msg):
        self._add("NOTE", msg)

    def section(self, title):
        if not self.quiet:
            print(f"\n[{title}]")

    def count(self, level: str) -> int:
        return sum(1 for lv, _ in self.lines if lv == level)

    @property
    def failed(self) -> bool:
        return self.count("FAIL") > 0


def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _sample(items, n=5) -> str:
    items = list(items)
    more = f" … (+{len(items) - n})" if len(items) > n else ""
    return ", ".join(str(x) for x in items[:n]) + more


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _sample(items, n=5) -> str:
    items = list(items)
    more = f" … (+{len(items) - n})" if len(items) > n else ""
    return ", ".join(str(x) for x in items[:n]) + more


def check_world(r: Report, w: dict) -> dict | None:
    g = w.get("grid") or {}
    try:
        n = g["cols"] * g["rows"]
    except (KeyError, TypeError):
        r.fail("world.json: grid {radius, cols, rows} missing")
        return None
    bad = [k for k in ("owner", "county", "elev", "water", "relief", "cover") if len(w.get(k) or []) != n]
    (r.fail if bad else r.ok)(f"world.json: per-cell arrays of length {n}" + (f"; wrong: {bad}" if bad else ""))
    p = w.get("projection") or {}
    (r.ok if all(k in p for k in ("min_x", "max_y", "margin", "lat1", "lat2", "lat0", "lon0")) else r.fail)(
        "world.json: projection carries offsets and Albers parameters (the terrain art needs them)")
    states, counties = w.get("states") or [], w.get("counties") or []
    (r.ok if len(states) == STATES_EXPECTED else r.warn)(f"world.json: {len(states)} states/UTs (expected {STATES_EXPECTED})")
    owner = w["owner"]
    bad_owner = [i for i, o in enumerate(owner) if o < -2 or o >= len(states)]
    (r.fail if bad_owner else r.ok)("world.json: owner in -2..states-1" + (f"; bad cells {_sample(bad_owner)}" if bad_owner else ""))
    bad_cty = [i for i, c in enumerate(w["county"]) if c < -1 or c >= len(counties) or (c >= 0 and owner[i] < 0)]
    (r.fail if bad_cty else r.ok)("world.json: county index valid and only on Indian land" + (f"; bad {_sample(bad_cty)}" if bad_cty else ""))
    land = sum(o >= 0 for o in owner)
    no_cty = sum(1 for i, o in enumerate(owner) if o >= 0 and w["county"][i] < 0)
    r.note(f"world.json: {land:,} Indian land hexes, {sum(o == -2 for o in owner):,} foreign, {len(counties)} districts; "
           f"{no_cty} land hexes without a district")
    return {"n": n, "owner": owner, "states": states, "counties": counties, "grid": g}


def check_profile(r: Report, what: str, rows: list, ctx: dict | None) -> None:
    missing = [o.get("id") or o.get("abbr") for o in rows if not isinstance(o.get("yields"), dict)
               or any(k not in o["yields"] for k in YIELD_KEYS)]
    (r.fail if missing else r.ok)(f"{what}: every row has the five yields" + (f"; missing in {_sample(missing)}" if missing else ""))
    zeros = [f"{o.get('id') or o.get('abbr')}.{k}" for o in rows for k, v in (o.get("yields") or {}).items() if v == 0]
    if zeros:
        r.note(f"{what}: zero yields (real zeros, e.g. no registrations): {_sample(zeros)}")
    for k in YIELD_KEYS:
        nulls = sum(1 for o in rows if (o.get("yields") or {}).get(k) is None)
        (r.note if nulls else r.ok)(f"{what}: {k} null in {nulls} of {len(rows)}")


def check_cities(r: Report, cities: list, ctx: dict | None) -> None:
    ids = [c.get("id") for c in cities]
    dup = [k for k, n in Counter(ids).items() if n > 1]
    (r.fail if dup else r.ok)(f"cities.json: {len(ids)} unique ids" + (f"; duplicates {dup}" if dup else ""))
    sizes = [(c.get("udyam") or {}).get("total") or 0 for c in cities]
    (r.ok if sizes == sorted(sizes, reverse=True) else r.fail)("cities.json: sorted by MSMEs (Udyam), descending (banners rely on it)")
    caps = [c["name"] for c in cities if c.get("capital")]
    (r.ok if len(caps) == 1 else r.warn)(f"cities.json: one national capital ({_sample(caps)})")
    if ctx:
        owner = ctx["owner"]
        off = [c["id"] for c in cities if not (0 <= (c.get("cell") or -1) < ctx["n"]) or owner[c["cell"]] < 0]
        (r.fail if off else r.ok)("cities.json: every banner cell is Indian land" + (f"; not: {_sample(off)}" if off else ""))
        fp_bad = [c["id"] for c in cities if not c.get("footprint") or any(owner[i] < 0 for i in c["footprint"])]
        (r.fail if fp_bad else r.ok)("cities.json: footprints are non-empty and on land" + (f"; bad: {_sample(fp_bad)}" if fp_bad else ""))
        seen = Counter(i for c in cities for i in c.get("footprint", []))
        shared = [i for i, n in seen.items() if n > 1]
        (r.warn if shared else r.ok)(f"cities.json: no hex in two footprints" + (f"; {len(shared)} shared" if shared else ""))
        cells = Counter(c["cell"] for c in cities)
        r.note(f"cities.json: {sum(1 for n in cells.values() if n > 1)} banner cells shared by two cities")
    check_profile(r, "cities.json", cities, ctx)


def check_lenses(r: Report, doc: dict, ctx: dict | None, source_ids: set | None) -> None:
    lenses = doc.get("lenses") or []
    groups = {g.get("id") for g in doc.get("groups") or []}
    for L in lenses:
        lid = L.get("id")
        probs = []
        if ctx and len(L.get("values") or []) != ctx["n"]:
            probs.append("values length")
        if L.get("format") not in LENS_FORMATS:
            probs.append(f"format {L.get('format')}")
        if L.get("scale") not in LENS_SCALES:
            probs.append("scale")
        if L.get("higher_is") not in HIGHER_IS:
            probs.append("higher_is")
        if L.get("group") not in groups:
            probs.append("group")
        dom = L.get("domain")
        if not (isinstance(dom, list) and len(dom) == 2 and all(is_num(v) for v in dom) and dom[0] < dom[1]):
            probs.append("domain")
        if not all(isinstance(c, str) and COLOR.match(c) for c in L.get("ramp") or [None]):
            probs.append("ramp")
        if source_ids is not None and L.get("source") not in source_ids:
            probs.append(f"source {L.get('source')!r} not in sources.json")
        if ctx and len(L.get("values") or []) == ctx["n"]:
            off = sum(1 for i, v in enumerate(L["values"]) if v is not None and ctx["owner"][i] < 0)
            land = [v for i, v in enumerate(L["values"]) if ctx["owner"][i] >= 0]
            if off:
                probs.append(f"{off} values off India")
            nulls = sum(v is None for v in land) / max(len(land), 1)
            if nulls > 0.05:
                r.note(f"lenses.json: {lid} null on {nulls:.1%} of Indian hexes")
        (r.fail if probs else r.ok)(f"lenses.json: {lid}" + (f": {', '.join(probs)}" if probs else ""))


def check_resources(r: Report, doc: dict, ctx: dict | None) -> None:
    types = {t.get("id") for t in doc.get("types") or []}
    items = doc.get("items") or []
    bad = [it.get("name") for it in items if it.get("type") not in types
           or (ctx and not (0 <= (it.get("cell") or -1) < ctx["n"] and ctx["owner"][it["cell"]] >= 0))]
    (r.fail if bad else r.ok)(f"resources.json: {len(items)} items on Indian land, typed" + (f"; bad: {_sample(bad)}" if bad else ""))


def check_sources(r: Report, doc) -> set | None:
    if not isinstance(doc, list):
        r.fail("sources.json: not a list")
        return None
    ids = {s.get("id") for s in doc}
    nofiles = [s.get("id") for s in doc if not s.get("files")]
    (r.warn if nofiles else r.ok)(f"sources.json: {len(ids)} sources with their files" + (f"; none for {nofiles}" if nofiles else ""))
    manual = [f"{s['id']}/{f['file']}" for s in doc for f in s.get("files") or [] if f.get("manual")]
    if manual:
        r.note(f"sources.json: saved by hand (checksum-pinned): {_sample(manual)}")
    return ids | {"landcover"}


def quality(r: Report, docs: dict, interim_dir: Path) -> None:
    nat = (docs.get("nation.json") or {}).get("nation") or {}
    cities = docs.get("cities.json") or []
    if nat.get("population") and cities:
        kept = sum(c.get("population") or 0 for c in cities) / nat["population"]
        (r.ok if kept >= POP_KEPT_MIN else r.warn)(f"Census 2011 population in cities: {kept:.2%} of India's")
    p = interim_dir / "_districts.json"
    if p.exists():
        m = json.loads(p.read_text())["data"].get("matching") or {}
        un = m.get("udyam_unmatched") or []
        (r.ok if len(un) <= 2 else r.warn)(f"Udyam districts matched to the map: {m.get('udyam')}; unmatched {un}")
        ua = m.get("asuse_unmatched") or []
        (r.ok if len(ua) <= 15 else r.warn)(f"ASUSE districts matched: {m.get('asuse')}; unmatched {len(ua)}: {_sample(ua, 8)}")
        us = [x for x in (m.get("sfurti_unmatched") or []) if not x.endswith(": ")]  # rows with no district named
        (r.ok if len(us) <= 2 else r.warn)(f"SFURTI clusters matched to districts: {m.get('sfurti')}; unmatched {_sample(us) if us else 'none'}")
        ul = m.get("udyam_lgd_unmatched") or []
        (r.ok if len(ul) <= 3 else r.warn)(f"Udyam LGD district codes matched to the map: {m.get('udyam_lgd')}; unmatched {_sample(ul) if ul else 'none'}")
        raw = interim_dir.parent / "raw"
        reg = len(list((raw / "udyam_register" / "agg").glob("*.json"))) if (raw / "udyam_register" / "agg").exists() else 0
        codes = len(json.loads((interim_dir / "udyam_live_districts.json").read_text())["data"]["districts"]) if (interim_dir / "udyam_live_districts.json").exists() else 0
        (r.ok if codes and reg >= codes else r.warn)(f"Udyam register aggregated for {reg} of {codes} LGD districts" + ("" if reg >= codes else " (pull incomplete: run `pipeline fetch udyam_register`)"))
        uc = m.get("cfc_unmatched") or []
        (r.ok if len(uc) <= 3 else r.warn)(f"MSE-CDP facility centres matched to districts: {m.get('cfc')}; unmatched {_sample(uc) if uc else 'none'}")
        g = m.get("gi") or {}
        if g:
            r.note(f"GI products placed in districts by name: {g.get('district', 0)}; state level only: {g.get('state only', 0)}")
    st = docs.get("states.json") or []
    if st and nat.get("udyam"):
        tot = sum((s.get("udyam") or {}).get("total") or 0 for s in st)
        r.note(f"Udyam registrations placed in states: {tot:,} of {nat['udyam']['total']:,} ({tot / nat['udyam']['total']:.2%})")


def _load(r: Report, web_dir: Path, name: str, required: bool):
    p = web_dir / name
    if not p.exists():
        (r.fail if required else r.note)(f"{name}: missing" + ("" if required else " (optional, skipped)"))
        return None
    try:
        return json.loads(p.read_text())
    except ValueError as exc:
        r.fail(f"{name}: invalid JSON ({exc})")
        return None


LEVELS = ("PASS", "NOTE", "WARN", "FAIL")


def builder_checks() -> list[tuple[str, object]]:
    """(builder module name, check function) for every pipeline/build module that defines check(web_dir).

    Helpers without build() count too, so a module can check a file another builder writes.
    """
    import importlib
    import pkgutil

    from . import build as build_pkg

    out = []
    for m in sorted(pkgutil.iter_modules(build_pkg.__path__), key=lambda m: m.name):
        mod = importlib.import_module(f"{build_pkg.__name__}.{m.name}")
        fn = getattr(mod, "check", None)
        if callable(fn):
            out.append((m.name, fn))
    return out


def run_builder_checks(r: Report, web_dir: Path, checks=None) -> None:
    """Run each builder's check(web_dir) and add its lines to the report (prefixed with the builder name)."""
    checks = builder_checks() if checks is None else checks
    if not checks:
        return
    r.section("builder checks")
    for name, fn in checks:
        try:
            lines = fn(web_dir) or []
        except Exception as exc:  # a broken check must not hide the rest of the report
            r.fail(f"{name}: check() raised {type(exc).__name__}: {exc}")
            continue
        for item in lines:
            try:
                level, msg = item
            except (TypeError, ValueError):
                r.fail(f"{name}: check() returned {item!r}, expected (level, message)")
                continue
            level = str(level).upper()
            if level not in LEVELS:
                r.fail(f"{name}: unknown level {level!r} for: {msg}")
                continue
            r._add(level, f"{name}: {msg}")


def run(web_dir: Path = WEB_DATA, interim_dir: Path = INTERIM, quiet: bool = False, builder_checks_=None) -> Report:
    r = Report(quiet)
    r.section("contracts (docs/DATA_CONTRACTS.md, India fork)")
    docs = {name: _load(r, web_dir, name, True) for name in REQUIRED}
    docs.update({name: _load(r, web_dir, name, False) for name in OPTIONAL})
    ctx = check_world(r, docs["world.json"]) if isinstance(docs["world.json"], dict) else None
    source_ids = check_sources(r, docs["sources.json"]) if docs["sources.json"] is not None else None
    if isinstance(docs["cities.json"], list):
        check_cities(r, docs["cities.json"], ctx)
    if isinstance(docs["states.json"], list):
        check_profile(r, "states.json", docs["states.json"], ctx)
        if ctx:
            order = [s.get("fips") for s in docs["states.json"]] == [s.get("fips") for s in ctx["states"]]
            (r.ok if order else r.fail)("states.json: same order as world.json states")
    if isinstance(docs["nation.json"], dict):
        keys = [y.get("key") for y in docs["nation.json"].get("yields") or []]
        (r.ok if keys == YIELD_KEYS else r.fail)(f"nation.json: yields {keys}")
    if isinstance(docs["lenses.json"], dict):
        check_lenses(r, docs["lenses.json"], ctx, source_ids)
    if isinstance(docs["resources.json"], dict):
        check_resources(r, docs["resources.json"], ctx)
    r.section("data quality")
    quality(r, docs, interim_dir)
    run_builder_checks(r, web_dir, builder_checks_)
    return r


def main(web_dir: Path = WEB_DATA, interim_dir: Path = INTERIM) -> int:
    r = run(web_dir, interim_dir)
    print(f"\ncheck: {r.count('PASS')} pass, {r.count('WARN')} warn, {r.count('FAIL')} fail")
    return 1 if r.failed else 0
