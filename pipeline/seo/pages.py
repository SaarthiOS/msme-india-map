"""Renderers for the crawlable pages: districts, states, rankings (with CSVs), the explore index, the sitemap and the
home page's no-JavaScript "About this map" section and JSON-LD. Every figure comes from model.Data."""

from __future__ import annotations

import csv
import io
import math
import re
from collections import Counter

from . import html as H
from .fmt import (clip, day, esc, fy, group, join_list, nobreak, ordinal, pct, possessive, ratio, rupees, short,
                  word_count, words)
from .model import (DISTRICT_MIN_EXTRAS, DISTRICT_PAGE_CAP, FY_BASE, FY_LAST, MOMENTUM_MIN_BASE, NORTHEAST,
                    RANK_MIN_BASE, STAT_SOURCES, Data, District, State)

TITLE_MAX = 60
DESC_MIN, DESC_MAX = 120, 160
TABLE_ROWS = 100  # rows shown on a ranking page; the CSV has them all

RANKINGS = [
    ("msme-registrations-by-district", "MSME registrations by district"),
    ("fastest-growing-msme-districts", "Fastest-growing MSME districts"),
    ("msme-registrations-by-state", "MSME registrations by state"),
    ("gi-products-by-state", "GI-tagged products by state"),
    ("sfurti-clusters-by-state", "SFURTI artisan clusters by state"),
    ("mse-cdp-centres-by-state", "MSE-CDP cluster facility centres by state"),
]


# --- small helpers ---------------------------------------------------------------------------------------------------
def pick_title(options: list[str]) -> str:
    for t in options:
        if len(t) <= TITLE_MAX:
            return t
    return clip(options[-1], TITLE_MAX)


def fit_description(first: list[str], extras: list[str]) -> str:
    """The first of `first` that fits DESC_MAX, then each extra sentence that still fits, in order."""
    text = next((s for s in first if len(s) <= DESC_MAX), clip(first[-1], DESC_MAX))
    for e in extras:
        if len(text) >= DESC_MIN:
            break
        if len(text) + 1 + len(e) <= DESC_MAX:
            text = f"{text} {e}"
    return text


def compare(v: float, ref: float) -> str:
    if abs(v / ref - 1) < 0.03:
        return "in line with"
    return "faster than" if v > ref else "slower than"


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{group(n)} {one if n == 1 else (many or one + 's')}"


def cell(v, f=group) -> str:
    return "–" if v is None else esc(f(v))


def csv_text(header: list[str], rows: list[list]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    for r in rows:
        w.writerow(["" if v is None else v for v in r])
    return buf.getvalue()


def r3(x):
    return None if x is None else round(x, 3)


def share_pct(x):
    return None if x is None else round(x * 100, 1)


def year_cols(data: Data) -> list[str]:
    return [f"fy{y.replace('-', '_')}" for y in data.years]


def page_link(d: District, root: str) -> str:
    """A district's page if it has one, else the district on the map."""
    href = f"{root}{d.path}" if d.has_page else f"{root}{d.hash}"
    return f'<a href="{href}">{esc(d.place)}</a>'


def state_link(s: State, root: str) -> str:
    return f'<a href="{root}{s.path}">{esc(s.name)}</a>'


# --- answer-first blocks ---------------------------------------------------------------------------------------------
# Short, direct answers to the questions people ask of these figures: the question as a heading, then the leading items
# with their figures, the source and its years, then links to the full table. Each also goes in the page's FAQPage.
ANSWER_MIN_WORDS, ANSWER_MAX_WORDS = 40, 80


def full(qa: tuple[str, str, str] | None) -> tuple[str, str, str] | None:
    """An answer long enough to be worth its block; a thinner one is left to the page's other sections."""
    return qa if qa and word_count(qa[1]) >= ANSWER_MIN_WORDS else None


def fill(required: list[str], optional: list[str], limit: int = ANSWER_MAX_WORDS) -> str:
    """The required sentences, then each optional one, in order, that keeps the answer within `limit` words."""
    text = " ".join(required)
    for s in optional:
        if s and word_count(f"{text} {s}") <= limit:
            text = f"{text} {s}"
    return text


def top_groups(counts: Counter, n: int = 2) -> list[tuple[int, list[str]]]:
    """The `n` highest counts, each with every name that has it: [(9, ["Mayurbhanj, Odisha"]), (7, [...])]."""
    by: dict[int, list[str]] = {}
    for name, k in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        by.setdefault(k, []).append(name)
    return list(by.items())[:n]


NIC5_NAME_CUT = 160  # nic5_names longer than this are cut off in the register
SPECIALISED_LQ = 1.5  # a share this many times India's is "high" in the map's city panel (web/js/ui/infoPanel.js)


def times_share(lq: float) -> str:
    """A location quotient as the map's city panel shows it (JS toFixed(1) rounds half up): "19.3× India’s share"."""
    return f"{math.floor(lq * 10 + 0.5) / 10:.1f}× India’s share"


def nic5_label(data: Data, code: str | None) -> str | None:
    """An NIC 5-digit activity as prose ("textile garments and clothing accessories"); None for an "n.e.c." catch-all,
    which says nothing about what a district makes."""
    name = (data.nation.get("nic5_names") or {}).get(code or "") or ""
    if not name or "n.e.c" in name:
        return None
    if len(name) >= NIC5_NAME_CUT:  # the register cuts long descriptions off mid-word: keep the part before the detail
        detail = re.search(r" \(| \[| including | su\w{1,2}s? as |[;:]", name)  # "such as", also misspelt
        name = name[: detail.start()] if detail else name[: name.rfind(", ")]
    name = re.sub(r"'([^']+)'", r"‘\1’", name.replace("*", "").strip().rstrip(".,"))  # 'gur' → ‘gur’
    name = re.sub(r"^Weaving, manufactur(e|ing) of ", "weaving of ", name)
    name = re.sub(r"^Manufacture of (all types of )?", "", name)
    return name[:1].lower() + name[1:] if name[1:2].islower() else name


def makers_answer(data: Data, d: District, root: str) -> tuple[str, str, str] | None:
    """District page: what its manufacturing MSMEs make, from the Udyam register's main activities."""
    mk = d.c.get("makers") or {}
    units = mk.get("units")
    fams = [(data.fam(f[0]).lower(), f[1]) for f in mk.get("families") or [] if f[0] != "other" and f[1]]
    if not units or not fams:
        return None
    src = f"Udyam register, data.gov.in, as fetched on {day(data.retrieved('udyam_register'))}"

    def mix(k):
        return join_list([f"{pct(v / units, 0)} in {name} ({group(v)})" for name, v in fams[:k]])

    largest = (mk.get("largest_nic5") or [[None, 0]])[0]
    big = nic5_label(data, largest[0])
    spec = next(((c, lq) for c, _, lq in mk.get("top_nic5") or [] if lq >= SPECIALISED_LQ and nic5_label(data, c)),
                None)
    odop = [p["product"] for p in d.odop]
    opt = []
    if big and spec and spec[0] == largest[0]:
        opt.append(f"Its largest single activity, {big} ({group(largest[1])} MSMEs), is also the one it is most "
                   f"specialised in compared with India ({times_share(spec[1])}).")
        spec = None
    elif big:
        opt.append(f"The largest single activity is {big} ({group(largest[1])} MSMEs).")
    if odop:
        opt.append(f"Its One District One Product (DPIIT) is {odop[0]}"
                   + (f", with {join_list(odop[1:3])}" if len(odop) > 1 else "") + ".")
    if spec:
        opt.append(f"Compared with India, it is most specialised in {nic5_label(data, spec[0])} "
                   f"({times_share(spec[1])}).")
    # The industry mix (three families, or two if that leaves room for more of the rest), then the rest in order,
    # always ending with the source.
    room = ANSWER_MAX_WORDS - word_count(f"Source: {src}.")
    tries = [fill([f"{d.place} has {group(units)} manufacturing MSMEs on the Udyam register: {mix(k)}."], opt, room)
             for k in (3, 2)]
    text = max(tries, key=lambda t: sum(o in t for o in opt))
    return (f"What do the small manufacturers in {d.place} mostly make?", f"{text} Source: {src}.",
            f'<a href="#makes">What {esc(possessive(d.place))} MSMEs make, in full</a> · '
            f'<a href="{root}#lens=mfg_leading">Leading industry by district on the map</a>')


def cluster_answer(data: Data, d: District, root: str) -> tuple[str, str, str] | None:
    """District page: MSE-CDP centres, SFURTI clusters and GI products in the district and the districts around it."""
    def name_of(cid):
        x = data.district_by_id.get(cid)
        return x.place if x else data.city_by_id[cid]["name"]

    def nm(s):  # a few names in the scheme lists end in a stray "·"
        return s.strip().rstrip("·").strip()

    def listed(xs, key, noun, cap=2):
        names = [nm(x[key]) for x in xs[:cap]] + ([f"{len(xs) - cap} more"] if len(xs) > cap else [])
        return f"{'one' if len(xs) == 1 else group(len(xs))} {noun}{'' if len(xs) == 1 else 's'} ({'; '.join(names)})"

    def gi_bit(gis):
        if len(gis) <= 2:
            return f"{join_list([g['name'] for g in gis])} (GI)"
        return f"{group(len(gis))} GI-tagged products"

    c = d.c
    cf, sf, gi = c.get("cfc_list") or [], c.get("cluster_list") or [], c.get("gi_list") or []
    around = []
    for cid in data.neighbours.get(d.id, []):
        o = data.city_by_id[cid]
        ocf, osf, ogi = o.get("cfc_list") or [], o.get("cluster_list") or [], o.get("gi_list") or []
        if ocf or osf or ogi:
            around.append((-(len(ocf) + len(osf)), -len(ogi), name_of(cid), cid, ocf, osf, ogi))
    around.sort()
    if not (cf or sf or gi or around):
        return None
    have = []
    if cf:
        have.append(listed(cf, "cluster", "MSE-CDP common facility centre"))
    if sf:
        have.append(listed(sf, "name", "SFURTI artisan cluster"))
    if have:
        s1 = f"In {d.label} the Ministry of MSME lists {join_list(have)}"
    else:
        s1 = f"The Ministry of MSME lists no MSE-CDP common facility centre or SFURTI artisan cluster in {d.label}"
    if gi:
        s1 += (f"; its GI-tagged product{'s are' if len(gi) > 1 else ' is'} {join_list([g['name'] for g in gi])}"
               if len(gi) <= 2 else f"; {group(len(gi))} GI-tagged products come from the district")
    s1 += "."
    cf_when = data.sources["mse_cdp"]["vintage"].split("updated ")[-1]
    gi_when = data.sources["gi_registry"]["vintage"].split("as on ")[-1]
    src = (f"Sources: MSE-CDP lists ({cf_when}), SFURTI dashboard ({day(data.retrieved('sfurti'))}), "
           f"GI Registry ({gi_when}).")
    clauses = []
    for _, _, place, _, ocf, osf, ogi in around:
        # One cluster or centre by name, then counts, so that more neighbours fit.
        named = [f"{nm(x['cluster'])} (MSE-CDP)" for x in ocf[:1]] or [f"{nm(x['name'])} (SFURTI)" for x in osf[:1]]
        more = len(ocf) + len(osf) - len(named)
        bits = named + ([f"{more} more cluster{'s' if more > 1 else ''}"] if more else [])
        if ogi:
            bits.append(gi_bit(ogi) if not named or len(ogi) == 1 else plural(len(ogi), "GI product"))
        clauses.append(f"{place} has {join_list(bits)}")
    budget = ANSWER_MAX_WORDS - word_count(f"{s1} {src}")
    used = []
    for cl in clauses:
        if word_count("Around it: " + "; ".join(used + [cl]) + ".") <= budget:
            used.append(cl)
    s2 = f"Around it: {'; '.join(used)}." if used else ""
    links = [f'<a href="#makes">Clusters and GI products in {esc(d.place)}</a>']
    if around:  # every neighbour with a listing, also those the answer had no room for
        links.append("around it: " + ", ".join(page_link(data.district_by_id[x[3]], root) if x[3] in data.district_by_id
                                                else esc(x[2]) for x in around))
    links.append(f'<a href="{root}rankings/mse-cdp-centres-by-state/">MSE-CDP centres</a> and '
                 f'<a href="{root}rankings/sfurti-clusters-by-state/">SFURTI clusters</a> by state')
    return (f"Which industrial clusters for small businesses are there around {d.place}?",
            " ".join(x for x in (s1, s2, src) if x), " · ".join(links))


def gi_answer(data: Data, st: State, root: str) -> tuple[str, str, str] | None:
    """State page: its GI-tagged products and the districts they are placed in (by the place in their name)."""
    gis = st.gi_names
    if not gis:
        return None
    n = len(gis)
    counts = [len(x.gi_names) for x in data.state_pages]
    most = n == max(counts) and counts.count(n) == 1
    gi_src = data.sources["gi_registry"]["vintage"]
    head = (f"{st.name} has {plural(n, 'GI-tagged craft, textile, food or manufactured product')}"
            f"{', the most of any state' if most else ''} (GI Registry, {gi_src[:1].lower() + gi_src[1:]})")
    q = f"What are the GI-tagged products of {st.name}, and which districts do they come from?"
    placed: dict[str, list[str]] = {}
    for name, _, _ in gis:
        cid = data.gi_placed.get((st.abbr, name))
        if cid:
            placed.setdefault(cid, []).append(name)
    links = (f'<a href="#gi-list">All {n}{" with their districts" if placed else ""}</a> · '
             f'<a href="{root}rankings/gi-products-by-state/">GI-tagged products by state</a>')

    def place(cid):
        x = data.district_by_id.get(cid)
        return x.place if x else data.city_by_id[cid]["name"]

    def size(cid):
        x = data.district_by_id.get(cid)
        return x.total if x else 0

    def tagged(g):
        """"Chunar Glaze Pottery (Mirzapur)"; no bracket when the name already says where ("Agra Durrie") or the
        product is not tied to one district."""
        cid = data.gi_placed.get((st.abbr, g))
        if not cid:
            return g
        words_in = [w for w in re.split(r"[^A-Za-z]+", place(cid)) if len(w) >= 4]
        return g if any(w.lower() in g.lower() for w in words_in) else f"{g} ({place(cid)})"

    # Every product with its district, when that fits; else the districts with the most and a sample of the rest.
    every = f"{head}: {join_list([tagged(g[0]) for g in gis])}."
    if word_count(every) <= ANSWER_MAX_WORDS:
        return q, every, links
    if not placed:
        return q, (f"{head}, including {join_list([g[0] for g in gis[:4]])}; none of them is linked to a single "
                   f"district by the place in its name."), links
    p = sum(len(v) for v in placed.values())
    order = sorted(placed, key=lambda cid: (-len(placed[cid]), -size(cid), place(cid)))
    req = [f"{head}.", f"{'All' if p == n else group(p)} {'is' if p == 1 else 'are'} linked to "
                       f"{plural(len(placed), 'district')} by the place in {'its' if p == 1 else 'their'} name."]
    opt = []
    top = order[0]
    if len(placed[top]) > 1:
        lead = [cid for cid in order if len(placed[cid]) == len(placed[top])]
        if len(lead) == 1:
            opt.append(f"{place(top)} has the most, {len(placed[top])}, including {join_list(placed[top][:2])}.")
        else:
            opt.append(f"{join_list([place(c) for c in lead])} have {len(placed[top])} each.")
        for k in sorted({len(v) for v in placed.values() if 1 < len(v) < len(placed[top])}, reverse=True):
            ds = [place(c) for c in order if len(placed[c]) == k]
            opt.append(f"{join_list(ds)} {'has' if len(ds) == 1 else 'have'} {k}{' each' if len(ds) > 1 else ''}.")
    base = fill(req, opt)
    # Then as many single products, largest MSME districts first, as fit.
    head2 = "Single products include " if len(placed[top]) > 1 else "They include "
    names: list[str] = []
    for cid in [c for c in order if len(placed[c]) == 1]:
        if word_count(f"{base} {head2}{join_list(names + [tagged(placed[cid][0])])}.") > ANSWER_MAX_WORDS:
            break
        names.append(tagged(placed[cid][0]))
    return q, (f"{base} {head2}{join_list(names)}." if names else base), links


def ranking_answers(data: Data, slug: str, root: str, csv_href: str) -> list[tuple[str, str, str]]:
    """The answer-first questions of each ranking page."""
    n = data.n
    im = data.india_momentum
    out = []
    udyam_src = "Ministry of MSME, Lok Sabha Unstarred Question 2479"
    if slug == "msme-registrations-by-district":
        top, nxt = data.districts[:5], data.districts[5:7]
        out.append((
            "Which districts in India have the most MSMEs registered on Udyam?",
            f"{join_list([f'{d.place} ({group(d.total)}{merged(d)})' for d in top])} have the most MSMEs registered on "
            f"Udyam from FY2021-22 to FY2025-26 ({udyam_src}). "
            f"{join_list([f'{d.place} ({group(d.total)})' for d in nxt])} come next. India’s total is "
            f"{group(n['udyam']['total'])} across {data.ranked_cities} districts.",
            f'<a href="#table">The top {TABLE_ROWS}</a> · <a href="{csv_href}" download>CSV of all '
            f'{data.ranked_cities} districts</a>'))
        rows = sorted([d for d in data.districts if d.informal], key=lambda d: (-d.informal["female_owned"], d.id))
        by_state: dict[str, list[str]] = {}
        for d in rows[:5]:
            by_state.setdefault(d.state_name, []).append(f"{d.place} ({pct(d.informal['female_owned'])})")
        sts = sorted([s for s in data.state_pages if (s.s.get("asuse") or {}).get("female_owned") is not None],
                     key=lambda s: (-s.s["asuse"]["female_owned"], s.name))[:2]
        st_lead = join_list([f"{s.name} ({pct(s.s['asuse']['female_owned'])})" for s in sts])
        out.append((
            "Which districts in India have the highest share of women-owned small businesses?",
            f"By the NSO’s ASUSE 2025 survey (January to December 2025), women own the largest shares of proprietary "
            f"informal non-farm enterprises in "
            + "; ".join(f"{join_list(v)} in {k}" for k, v in by_state.items())
            + f", against {pct(n['asuse']['female_owned'])} for India. Among states, "
            f"{st_lead} lead. District figures "
            f"are survey estimates, often with relative standard errors of 10–30%.",
            f'<a href="{root}#lens=women_owned">Women-owned lens on the map</a> · <a href="{csv_href}" download>'
            f'District CSV</a> (all {len(rows)} estimates, column women_owned_share_pct_asuse_2025)'))
    elif slug == "msme-registrations-by-state":
        fast = data.state_growth_ranking
        f = fast[0]
        out.append((
            "Which Indian states have the fastest growth in new MSME registrations in the last three years?",
            f"Comparing new Udyam registrations in {fy(FY_LAST)} with {fy(FY_BASE)}, three years earlier, {f.name} "
            f"grew fastest, from {group(f.years[FY_BASE])} to {group(f.years[FY_LAST])} ({ratio(f.momentum)}). "
            f"{join_list([f'{x.name} ({ratio(x.momentum)})' for x in fast[1:5]])} follow, then "
            f"{join_list([f'{x.name} ({ratio(x.momentum)})' for x in fast[5:8]])}. India as a whole registered "
            f"{ratio(im)} as many ({words(n['udyam_years'][FY_BASE])} to {words(n['udyam_years'][FY_LAST])}). "
            f"Source: {udyam_src} (FY2021-22 to FY2025-26).",
            f'<a href="#table">All states and union territories</a> · '
            f'<a href="{root}rankings/fastest-growing-msme-districts/">Fastest-growing districts</a>'))
    elif slug == "fastest-growing-msme-districts":
        ne = [s for s in data.state_growth_ranking if s.abbr in NORTHEAST]
        base = sum(s.years[FY_BASE] for s in ne)
        last = sum(s.years[FY_LAST] for s in ne)
        lead = ne[0]
        dists = [d for d in data.growth_ranking if d.abbr in NORTHEAST]
        first = dists[0]
        where = "leads India" if first.growth_rank == 1 else f"ranks {ordinal(first.growth_rank)} in India"
        req = [f"{lead.name}: new Udyam registrations in {fy(FY_LAST)} were {ratio(lead.momentum)} those of "
               f"{fy(FY_BASE)} ({group(lead.years[FY_BASE])} to {group(lead.years[FY_LAST])})"
               + (", the fastest of any state." if data.state_growth_ranking[0] is lead else "."),
               f"{join_list([f'{s.name} ({ratio(s.momentum)})' for s in ne[1:4]])} follow; the "
               f"{'eight' if len(ne) == 8 else group(len(ne))} northeastern states together grew "
               f"{ratio(last / base)}, against India’s {ratio(im)}.",
               f"Among districts with at least {group(RANK_MIN_BASE)} registrations in {fy(FY_BASE)}, "
               f"{first.place}, {first.state_name} {where} at {ratio(first.momentum)} "
               f"({group(first.years[FY_BASE])} to {group(first.years[FY_LAST])})."]
        ahead = [f"{d.place}, {d.state_name} ({ratio(d.momentum)})" for d in dists[1:3]]
        src = f"Source: {udyam_src}."
        if ahead and word_count(" ".join(req + [src])) + 3 + word_count(join_list(ahead)) <= ANSWER_MAX_WORDS:
            req[-1] = req[-1][:-1] + f", ahead of {join_list(ahead)}."
        out.append((
            "Where are MSME registrations growing fastest in the Northeast of India?",
            " ".join(req + [src]),
            " · ".join([state_link(s, root) for s in ne[:3]] + [f'<a href="#table">Fastest-growing districts in '
                                                                 f'India</a>'])))
    elif slug in ("sfurti-clusters-by-state", "mse-cdp-centres-by-state"):
        def by_state(key):
            return sorted([x for x in data.state_pages if x.s.get(key)], key=lambda x: (-x.s[key]["count"], x.name))

        def leaders(groups):
            return "; ".join(f"{join_list(names)} ({k}{' each' if len(names) > 1 else ''})" for k, names in groups)

        sf_st = by_state("clusters")
        sf_d = top_groups(Counter(f"{r[2]}, {r[0]}" for r in cluster_rows(data) if r[2]), 1)
        cf_rows = cfc_rows(data)
        cf_st = by_state("cfc")
        cf_d = top_groups(Counter(f"{r[2]}, {r[0]}" for r in cf_rows), 2)
        done = sum(1 for r in cf_rows if r[4] == "completed")
        cf_when = data.sources["mse_cdp"]["vintage"].split("updated ")[-1]
        sf_when = day(data.retrieved("sfurti"))
        if slug == "sfurti-clusters-by-state":
            out.append((
                "Where are the SFURTI artisan clusters and MSE-CDP common facility centres in India?",
                f"The Ministry of MSME’s SFURTI scheme lists {group(n['clusters']['count'])} traditional-industry "
                f"artisan clusters, most in "
                + join_list([f"{x.name} ({group(x.s['clusters']['count'])})" for x in sf_st[:4]])
                + f"; {leaders(sf_d)} has the most of any district. Its MSE Cluster Development Programme lists "
                f"{group(len(cf_rows))} common facility centres placed in districts, most in "
                + join_list([f"{x.name} ({group(x.s['cfc']['count'])})" for x in cf_st[:3]])
                + f"; {leaders(cf_d[:1])} has the most. Sources: SFURTI dashboard (as fetched on {sf_when}), MSE-CDP "
                f"lists (updated {cf_when}).",
                f'<a href="#table">SFURTI clusters by state</a> · <a href="{root}rankings/mse-cdp-centres-by-state/">'
                f'MSE-CDP centres by state</a> · <a href="{csv_href}" download>CSV of every cluster</a>'))
        else:
            inds = top_groups(Counter(r[6] for r in cf_rows if r[6]), 3)
            out.append((
                "Where are the MSE-CDP common facility centres in India?",
                f"The Ministry of MSME’s MSE Cluster Development Programme lists {group(len(cf_rows))} common "
                f"facility centres placed in districts ({group(done)} completed, {group(len(cf_rows) - done)} "
                f"ongoing), most in "
                + join_list([f"{x.name} ({group(x.s['cfc']['count'])})" for x in cf_st[:4]])
                + f". By district, {leaders(cf_d)} lead. The largest groups by industry are "
                + join_list([f"{join_list([nm.lower() for nm in names])} ({k})" for k, names in inds])
                + f". Source: MSE-CDP lists, updated {cf_when}.",
                f'<a href="#table">Centres by state</a> · <a href="{root}rankings/sfurti-clusters-by-state/">SFURTI '
                f'artisan clusters by state</a> · <a href="{csv_href}" download>CSV of every centre</a>'))
    return out


# --- district pages --------------------------------------------------------------------------------------------------
def district_page(data: Data, d: District) -> tuple[str, dict]:
    n, u, c = data.n, d.u, d.c
    root = "../../"
    page_url = H.url(d.path)
    st = data.state_page_by_abbr[d.abbr]
    im = data.india_momentum
    new = u.get("new")
    base = d.years.get(FY_BASE)
    srank, scount = d.state_rank
    irank = d.india_rank

    # Summary: registrations and ranks; momentum; what it makes and who owns it.
    in_state = f"the most in {d.state_name}" if srank == 1 else f"{ordinal(srank)} of {scount} in {d.state_name}"
    s1 = (f"{d.label}, {d.state_name} has {group(d.total)} MSMEs registered on Udyam from FY2021-22 to FY2025-26, "
          f"{in_state} and {ordinal(irank)} of {data.ranked_cities} districts in India; {group(new)} registered in "
          f"{fy(FY_LAST)} alone.")
    s2 = (f"New registrations in {fy(FY_LAST)} were {ratio(d.momentum)} those of {fy(FY_BASE)} ({group(base)}), "
          f"{compare(d.momentum, im)} India’s {ratio(im)}.")
    bits = []
    odop = d.odop
    if odop:
        more = [p["product"] for p in odop[1:3]]
        bits.append(f"its One District One Product is {odop[0]['product']}"
                    + (f", with {join_list(more)}" if more else ""))
    elif d.udyam_families:
        bits.append(f"its manufacturing MSMEs on the Udyam register lean to {d.udyam_families[0][0].lower()}")
    elif d.census_families:
        bits.append(f"its largest manufacturing workforce in the 2011 Census was in {d.census_families[0][0].lower()}")
    have = []
    if c.get("cfc"):
        have.append(plural(c["cfc"]["count"], "MSE-CDP cluster facility centre"))
    if c.get("clusters"):
        have.append(plural(c["clusters"]["count"], "SFURTI artisan cluster"))
    if c.get("gi"):
        have.append(plural(c["gi"]["count"], "GI-tagged product"))
    if have:
        bits.append(f"it has {join_list(have)}")
    a = d.informal
    if a:
        bits.append(f"women own {pct(a['female_owned'])} of its proprietary informal enterprises (ASUSE 2025; "
                    f"India {pct(n['asuse']['female_owned'])})")
    s3 = ""
    if bits:
        s3 = "; ".join(bits) + "."
        s3 = s3[0].upper() + s3[1:]
    summary = " ".join(x for x in (s1, s2, s3) if x)

    title = pick_title([
        f"MSMEs in {d.place}, {d.state_name}: {short(d.total)} on Udyam",
        f"MSMEs in {d.place}, {d.state_name}",
        f"MSMEs in {d.place}: {short(d.total)} on Udyam",
        f"MSMEs in {d.place}",
    ])
    desc = fit_description(
        [f"{d.place}, {d.state_name}: {group(d.total)} MSMEs registered on Udyam in FY2021-22 to FY2025-26, "
         f"{group(new)} new in {fy(FY_LAST)} ({ratio(d.momentum)} {fy(FY_BASE)}).",
         f"{d.place}, {d.state_name}: {group(d.total)} MSMEs on Udyam (FY2021-22 to FY2025-26), {group(new)} new in "
         f"{fy(FY_LAST)}.",
         f"{d.place}: {group(d.total)} MSMEs on Udyam (FY2021-22 to FY2025-26), {group(new)} new in {fy(FY_LAST)}."],
        ["Ranks, products, clusters and sources.", "Ranks and sources.", "With sources."])

    crumbs, crumb_ld = H.breadcrumbs([(H.SITE_NAME, ""), (d.state_name, st.path), (d.place, None)], root)

    # Key figures: district, state, India.
    s, sn = d.state, data.n
    su, nu = s.get("udyam") or {}, sn["udyam"]

    def mix(x):
        if not x or not x.get("total"):
            return None
        t = x["total"]
        return f"{pct(x['manufacturing'] / t, 0)} / {pct(x['services'] / t, 0)} / {pct(x['trading'] / t, 0)}"

    def micro(x):
        return None if not x or not x.get("total") else pct(x["micro"] / x["total"])

    def now(o):
        return ((o.get("udyam_now") or {}).get("total") or {}).get("total")

    def asu(o, k):
        return (o.get("asuse") or {}).get(k)

    # Clusters, centres and GI products come from complete lists: none listed is a real "none", not missing data.
    def gi_count(o):
        x = o.get("gi")
        return "none listed" if not x else group(x["count"])

    def cl(o):
        x = o.get("clusters")
        return "none listed" if not x else f"{group(x['count'])} ({group(x['artisans'])} artisans)"

    def cfc(o):
        x = o.get("cfc")
        return "none listed" if not x else f"{group(x['count'])} ({group(x['completed'])} completed)"

    sm, nm = st.momentum, im
    rows = [
        ["MSMEs registered on Udyam, FY2021-22 to FY2025-26", cell(d.total), cell(su.get("total")), cell(nu["total"])],
        ["Manufacturing / services / trading", cell(mix(u), str), cell(mix(su), str), cell(mix(nu), str)],
        ["Micro enterprises (share)", cell(micro(u), str), cell(micro(su), str), cell(micro(nu), str)],
        [f"New registrations in {fy(FY_LAST)}", cell(new), cell(su.get("new")), cell(nu["new"])],
        [f"Momentum: {fy(FY_LAST)} ÷ {fy(FY_BASE)}", cell(d.momentum, ratio), cell(sm, ratio), cell(nm, ratio)],
        ["Registered per 1,000 people (Census 2011 population)", cell(u.get("per_1000"), str),
         cell(su.get("per_1000"), str), cell(nu.get("per_1000"), str)],
        [f"On Udyam to date ({day(data.udyam_now_date)})", cell(now(c)), cell(now(s)), cell(now(sn))],
    ]
    if a:
        rows += [
            ["Informal non-farm establishments (ASUSE 2025)", cell(a["establishments"]), cell(asu(s, "establishments")),
             cell(asu(sn, "establishments"))],
            ["Workers per informal establishment", cell(a.get("workers_per_firm"), str),
             cell(asu(s, "workers_per_firm"), str), cell(asu(sn, "workers_per_firm"), str)],
            ["GVA per worker in informal firms, a year", cell(a.get("gva_per_worker"), rupees),
             cell(asu(s, "gva_per_worker"), rupees), cell(asu(sn, "gva_per_worker"), rupees)],
            ["Women-owned share of proprietary informal firms", cell(a["female_owned"], pct),
             cell(asu(s, "female_owned"), pct), cell(asu(sn, "female_owned"), pct)],
            ["Informal firms registered under any act", cell(a.get("registered"), pct),
             cell(asu(s, "registered"), pct), cell(asu(sn, "registered"), pct)],
        ]
    rows += [
        ["SFURTI artisan clusters", cell(cl(c), str), cell(cl(s), str), cell(cl(sn), str)],
        ["MSE-CDP cluster facility centres", cell(cfc(c), str), cell(cfc(s), str), cell(cfc(sn), str)],
        ["GI-tagged products (district: placed by name)", cell(gi_count(c), str), cell(gi_count(s), str),
         cell(gi_count(sn), str)],
    ]
    figures = H.table(["Measure", esc(d.place), esc(d.state_name), "India"], [[nobreak(esc(r[0]))] + r[1:] for r in rows],
                      cls="figs")

    # Ranks.
    ranks = [f"<li><b>{ordinal(irank)}</b> of {data.ranked_cities} districts in India by MSMEs registered</li>",
             f"<li><b>{ordinal(srank)}</b> of {scount} districts in {esc(d.state_name)}</li>"]
    if d.growth_rank:
        ranks.append(f"<li><b>{ordinal(d.growth_rank)}</b> of {len(data.growth_ranking)} districts in India by "
                     f"momentum (<a href=\"{root}rankings/fastest-growing-msme-districts/\">ranking</a>)</li>")
        sg = d.state_growth_rank
        if sg:
            ranks.append(f"<li><b>{ordinal(sg[0])}</b> of {sg[1]} in {esc(d.state_name)} by momentum</li>")

    # Registrations by year, as CSS bars.
    top = max(v for v in d.years.values() if v is not None)
    bars = "".join(
        f'<li><span class="y">{esc(fy(y))}</span><span class="bar"><i style="width:{(v / top) * 100:.1f}%"></i></span>'
        f'<b>{group(v)}</b></li>' for y, v in d.years.items() if v is not None)

    # What it makes.
    make = []
    if odop:
        prim = [p for p in odop if p.get("category") == "Primary"] or odop[:1]
        rest = [p for p in odop if p not in prim]
        make.append(f"<p><b>One District One Product</b> (DPIIT): {esc(join_list([p['product'] for p in prim]))}"
                    + (f"; also {esc(join_list([p['product'] for p in rest]))}" if rest else "") + ".</p>")
    badge = (d.info.get("badge") or {}).get("label")
    if badge:
        make.append(f"<p>On the map its banner reads <b>{esc(badge)}</b>.</p>")
    if d.udyam_families:
        fams = join_list([f"{esc(f[0].lower())} ({group(f[1])}, {pct(f[2], 0)})" for f in d.udyam_families])
        make.append(f"<p><b>Manufacturing MSMEs on the Udyam register</b> (data.gov.in): {group(c['makers']['units'])}, "
                    f"led by {fams}.</p>")
    if c.get("cfc_list"):
        li = "".join(f"<li>{esc(x['cluster'])} <span class=\"muted\">{esc(x['status'])}</span></li>" for x in c["cfc_list"])
        make.append(f"<p><b>MSE-CDP cluster facility centres</b> (shared machinery, testing or design for a cluster of "
                    f"small firms):</p><ul class=\"list\">{li}</ul>")
    if c.get("cluster_list"):
        li = "".join(f"<li>{esc(x['name'])} <span class=\"muted\">{esc(x.get('sector') or '')}"
                     + (f" · {group(x['artisans'])} artisans" if x.get("artisans") else "")
                     + f" · {esc((x.get('status') or '').lower())}</span></li>" for x in c["cluster_list"])
        make.append(f"<p><b>SFURTI clusters</b> (traditional industries):</p><ul class=\"list\">{li}</ul>")
    if c.get("gi_list"):
        li = "".join(f"<li>{esc(g['name'])} <span class=\"muted\">{esc(data.gi_kinds.get(g.get('kind'), ''))}</span></li>"
                     for g in c["gi_list"])
        make.append(f"<p><b>GI-tagged products</b> named after places in the district:</p><ul class=\"list\">{li}</ul>")
    if d.census_families:
        mw = (c.get("manufacturing") or {}).get("workers")
        fams = join_list([f"{esc(f[0].lower())} ({group(f[1])})" for f in d.census_families])
        make.append(f"<p><b>Census 2011</b>: {group(mw)} manufacturing workers lived here, most in {fams}. This counts "
                    f"all manufacturing, large factories as well as MSMEs.</p>")

    # Questions, answered from the same numbers.
    qas = []
    by = u
    qas.append((f"How many MSMEs are registered in {d.place}?",
                f"{group(d.total)} MSMEs in {d.label}, {d.state_name} registered on Udyam from FY2021-22 to "
                f"FY2025-26 (Ministry of MSME, Lok Sabha Unstarred Question 2479): {group(by['manufacturing'])} in "
                f"manufacturing, {group(by['services'])} in services and {group(by['trading'])} in trading; "
                f"{pct(by['micro'] / by['total'])} are micro enterprises."
                + (f" The live Udyam tables on data.gov.in counted {group(now(c))} registrations to date on "
                   f"{day(data.udyam_now_date)}." if now(c) else "")))
    yrs = "; ".join(f"{fy(y)}: {group(v)}" for y, v in d.years.items() if v is not None)
    qas.append((f"How fast are MSME registrations growing in {d.place}?",
                f"{group(new)} MSMEs registered in {fy(FY_LAST)}, {ratio(d.momentum)} the {group(base)} of "
                f"{fy(FY_BASE)}, {compare(d.momentum, im)} India’s {ratio(im)}. By year: {yrs}."))
    ans = []
    if odop:
        ans.append(f"{possessive(d.place)} One District One Product is {odop[0]['product']}"
                   + (f", with {join_list([p['product'] for p in odop[1:3]])}" if len(odop) > 1 else "")
                   + " (DPIIT, ODOP list V33).")
    if d.udyam_families:
        ans.append(f"On the Udyam register its manufacturing MSMEs lean to "
                   f"{join_list([f[0].lower() for f in d.udyam_families])}.")
    if c.get("cfc_list"):
        k = len(c["cfc_list"])
        ans.append(f"It has {plural(k, 'MSE-CDP cluster facility centre')}: "
                   + "; ".join(x["cluster"] for x in c["cfc_list"][:4]) + (f"; and {k - 4} more." if k > 4 else "."))
    if c.get("gi_list"):
        ans.append(f"GI-tagged products: {join_list([g['name'] for g in c['gi_list'][:4]])}"
                   + (f" and {len(c['gi_list']) - 4} more" if len(c["gi_list"]) > 4 else "") + ".")
    if d.census_families:
        ans.append(f"In the 2011 Census its largest manufacturing workforces (all firm sizes) were in "
                   f"{join_list([f[0].lower() for f in d.census_families])}.")
    qas.append((f"What do {possessive(d.place)} MSMEs make?", " ".join(ans)))
    if a:
        qas.append((f"What share of small businesses in {d.place} are owned by women?",
                    f"Women own {pct(a['female_owned'])} of {possessive(d.place)} proprietary informal non-farm "
                    f"enterprises, by the NSO’s ASUSE 2025 survey estimate (India: {pct(n['asuse']['female_owned'])}). "
                    f"The survey estimates {group(a['establishments'])} informal establishments in the district, "
                    f"{pct(a['registered'])} of them registered under some act."))
    lead_qas = [x for x in (full(makers_answer(data, d, root)), full(cluster_answer(data, d, root))) if x]
    faq_html, faq_ld = H.faq(qas, page_url, first=[(q, a) for q, a, _ in lead_qas])
    answers_html = H.answers(lead_qas) if lead_qas else ""

    related = d.related()
    rel = "".join(f'<li><a href="{root}{r.path}">{esc(r.place)}</a> <span class="muted">{esc(r.state_name)} · '
                  f'{group(r.total)} MSMEs</span></li>' for r in related)

    src = [data.source_line(x) for x in ["udyam_districts", "udyam_live_districts", "asuse_districts", "odop",
                                         "census2011", "census2011_b18", "sfurti", "mse_cdp", "gi_registry"]]
    if d.udyam_families:
        src.insert(2, data.source_line("udyam_register"))
    src = [x for x in src if x]

    on_map = "" if d.map_name == d.place else (f' <span class="muted">(labelled {esc(d.map_name)} on the map, after '
                                               f'its largest town)</span>')
    note = f'<p class="muted">{esc(d.place)} here is {esc(d.note)}.</p>' if d.note else ""
    body = f"""{crumbs}
<header class="hero">
<p class="kicker">District · {esc(d.state_name)}</p>
<h1>MSMEs in {esc(d.label)}, {esc(d.state_name)}</h1>
<p class="lead">{nobreak(esc(summary))}</p>{note}
<p class="cta"><a class="btn" href="{root}{d.hash}">Open {esc(d.place)} on the map <span aria-hidden="true">→</span></a>{on_map}</p>
</header>
{answers_html}
<section aria-labelledby="figures"><h2 id="figures">Key figures</h2>
{figures}
<p class="note">Udyam counts registrations, which are free, voluntary and self-declared: a count measures registered enterprises, not all enterprises, and rises with outreach drives. ASUSE figures are survey estimates (relative standard errors are often 10–30% for a district). Per-1,000 rates use the Census 2011 population, the latest count.</p>
</section>
<section aria-labelledby="ranks"><h2 id="ranks">Ranks</h2><ul class="ranks">{"".join(ranks)}</ul></section>
<section aria-labelledby="years"><h2 id="years">New registrations by year</h2><ol class="bars">{bars}</ol></section>
<section aria-labelledby="makes"><h2 id="makes">What {esc(possessive(d.place))} MSMEs make</h2>{"".join(make)}</section>
{faq_html}
<section aria-labelledby="related"><h2 id="related">Related districts</h2><ul class="list">{rel}</ul>
<p><a href="{root}{st.path}">All districts of {esc(d.state_name)}</a> · <a href="{root}rankings/msme-registrations-by-district/">India’s top districts</a></p></section>
{H.saarthi_line(d.place, "district-page")}
{H.sources_list(src)}
"""
    place_ld = {
        "@type": "AdministrativeArea", "@id": page_url + "#place", "name": f"{d.label}, {d.state_name}",
        "containedInPlace": {"@type": "AdministrativeArea", "@id": H.url(st.path) + "#place", "name": d.state_name,
                             "containedInPlace": {"@type": "Country", "name": "India"}},
        "additionalProperty": [
            {"@type": "PropertyValue", "name": "MSMEs registered on Udyam, FY2021-22 to FY2025-26", "value": d.total},
            {"@type": "PropertyValue", "name": f"New Udyam registrations, {fy(FY_LAST)}", "value": new},
            {"@type": "PropertyValue", "name": f"Udyam registrations {fy(FY_LAST)} ÷ {fy(FY_BASE)}",
             "value": round(d.momentum, 2)},
        ],
    }
    graph = [
        {"@type": "WebPage", "@id": page_url, "url": page_url, "name": title, "description": desc,
         "inLanguage": "en-IN", "isPartOf": {"@id": H.url() + "#website"}, "about": {"@id": page_url + "#place"},
         "publisher": {"@id": H.ORG["@id"]}, "dateModified": data.build_date},
        crumb_ld, place_ld, faq_ld]
    return H.page(path=d.path, title=title, description=desc, body=body, graph=graph), {
        "title": title, "description": desc, "summary": summary, "faq": qas}


# --- state pages -----------------------------------------------------------------------------------------------------
def state_page(data: Data, st: State) -> tuple[str, dict]:
    n, s = data.n, st.s
    root = "../../"
    page_url = H.url(st.path)
    u, live = st.u, st.live
    im = data.india_momentum
    dists = st.districts
    qas = []

    if u:
        g = st.growth_rank
        s1 = (f"{st.name} has {group(u['total'])} MSMEs registered on Udyam from FY2021-22 to FY2025-26, "
              f"{ordinal(st.rank)} of {data.ranked_states} states and union territories; {group(u['new'])} registered in "
              f"{fy(FY_LAST)}.")
        s2 = (f"New registrations in {fy(FY_LAST)} were {ratio(st.momentum)} those of {fy(FY_BASE)}, "
              f"{compare(st.momentum, im)} India’s {ratio(im)} ({ordinal(g)} of {len(data.state_growth_ranking)} by "
              f"this momentum).") if st.momentum else ""
        lead = [d for d in dists[:3]]
        s3 = (f"Its districts with the most MSMEs are {join_list([f'{x.place} ({group(x.total)})' for x in lead])}."
              if lead else "")
        summary = " ".join(x for x in (s1, s2, s3) if x)
        headline = u["total"]
        qas.append((f"How many MSMEs are registered in {st.name}?",
                    f"{group(u['total'])} MSMEs in {st.name} registered on Udyam from FY2021-22 to FY2025-26 "
                    f"(Ministry of MSME, Lok Sabha Unstarred Question 2479): {group(u['manufacturing'])} in "
                    f"manufacturing, {group(u['services'])} in services and {group(u['trading'])} in trading."
                    + (f" The MSME Dashboard showed {group(live['udyam'])} Udyam registrations to date, plus "
                       f"{group(live['ime'])} informal micro enterprises on the Udyam Assist Platform, on "
                       f"{day(data.retrieved('udyam_states'))}." if live else "")))
        if lead:
            qas.append((f"Which districts of {st.name} have the most MSMEs?",
                        "By Udyam registrations from FY2021-22 to FY2025-26: "
                        + "; ".join(f"{x.place} {group(x.total)}" for x in dists[:5]) + "."))
        if st.momentum:
            yrs = "; ".join(f"{fy(y)}: {group(v)}" for y, v in st.years.items() if v is not None)
            qas.append((f"How fast are MSME registrations growing in {st.name}?",
                        f"{group(u['new'])} MSMEs registered in {fy(FY_LAST)}, {ratio(st.momentum)} the "
                        f"{group(st.years[FY_BASE])} of {fy(FY_BASE)} (India: {ratio(im)}). By year: {yrs}."))
    else:
        summary = (f"{st.name} has {group(live['udyam'])} MSMEs registered on Udyam to date and "
                   f"{group(live['ime'])} informal micro enterprises on the Udyam Assist Platform, by the Ministry of "
                   f"MSME’s dashboard on {day(data.retrieved('udyam_states'))}.")
        drawn = st.drawn_in
        if drawn:
            by_host: dict[str, list[str]] = {}
            for c in drawn:
                by_host.setdefault(data.state_by_abbr[c["states"][0]]["name"], []).append(c["name"])
            where = join_list([f"{join_list(names)} inside {host}" for host, names in by_host.items()])
            summary += (f" The boundary file the map uses draws {where}, so the map counts "
                        f"{'their' if len(drawn) > 1 else 'its'} district figures there and this page has none of its "
                        f"own.")
        else:
            summary += (" The union territory is smaller than one of the map’s hexes, so the map has no district "
                        "city for it and shows no district figures.")
        headline = live["udyam"]
        qas.append((f"How many MSMEs are registered in {st.name}?",
                    f"The Ministry of MSME’s dashboard showed {group(live['udyam'])} Udyam registrations in "
                    f"{st.name} on {day(data.retrieved('udyam_states'))} ({group(live['micro'])} micro, "
                    f"{group(live['small'])} small and {group(live['medium'])} medium), plus {group(live['ime'])} "
                    f"informal micro enterprises on the Udyam Assist Platform."))

    gis = st.gi_names
    cl = s.get("clusters")
    if gis or cl:
        parts = []
        if gis:
            parts.append(f"{st.name} has {plural(len(gis), 'GI-tagged craft, textile, food or manufactured product')}"
                         f", including {join_list([g[0] for g in gis[:4]])}.")
        if cl:
            parts.append(f"{plural(cl['count'], 'SFURTI artisan cluster')} ({group(cl['functional'])} functional) "
                         f"support {group(cl['artisans'])} artisans.")
        if s.get("cfc"):
            parts.append(f"{plural(s['cfc']['count'], 'MSE-CDP cluster facility centre')} "
                         f"({group(s['cfc']['completed'])} completed).")
        qas.append((f"What GI products and artisan clusters does {st.name} have?", " ".join(parts)))

    title = pick_title([f"MSMEs in {st.name}: {short(headline)} on Udyam, by district",
                        f"MSMEs in {st.name}: {short(headline)} on Udyam", f"MSMEs in {st.name}"])
    if u:
        first = [f"{st.name}: {group(u['total'])} MSMEs registered on Udyam in FY2021-22 to FY2025-26, "
                 f"{group(u['new'])} new in {fy(FY_LAST)}" + (f" ({ratio(st.momentum)} {fy(FY_BASE)})." if st.momentum else "."),
                 f"{st.name}: {group(u['total'])} MSMEs on Udyam (FY2021-22 to FY2025-26), {group(u['new'])} new in "
                 f"{fy(FY_LAST)}."]
    else:
        first = [f"{st.name}: {group(live['udyam'])} MSMEs registered on Udyam to date and {group(live['ime'])} "
                 f"informal micro enterprises on Udyam Assist (MSME Dashboard)."]
    desc = fit_description(first, ["Districts, growth, clusters, GI products and sources.", "Districts and sources.",
                                   "With sources.", "Figures and sources from the Ministry of MSME."])

    crumbs, crumb_ld = H.breadcrumbs([(H.SITE_NAME, ""), ("States", "explore/#states"), (st.name, None)], root)

    # Key figures: state and India.
    nu = n["udyam"]
    if u:
        fig = [
            ["MSMEs registered on Udyam, FY2021-22 to FY2025-26", cell(u["total"]), cell(nu["total"])],
            ["Manufacturing", cell(u["manufacturing"]), cell(nu["manufacturing"])],
            ["Services", cell(u["services"]), cell(nu["services"])],
            ["Trading", cell(u["trading"]), cell(nu["trading"])],
            ["Micro / small / medium", f"{group(u['micro'])} / {group(u['small'])} / {group(u['medium'])}",
             f"{group(nu['micro'])} / {group(nu['small'])} / {group(nu['medium'])}"],
            [f"New registrations in {fy(FY_LAST)}", cell(u["new"]), cell(nu["new"])],
            [f"Momentum: {fy(FY_LAST)} ÷ {fy(FY_BASE)}", cell(st.momentum, ratio), cell(im, ratio)],
            ["Registered per 1,000 people (Census 2011 population)", cell(u.get("per_1000"), str),
             cell(nu.get("per_1000"), str)],
        ]
    else:
        fig = []
    if live:
        lt = data.live_total
        fig.append([f"On Udyam to date (MSME Dashboard, {day(data.retrieved('udyam_states'))})", cell(live["udyam"]),
                    cell(lt["udyam"])])
        fig.append(["Informal micro enterprises on the Udyam Assist Platform", cell(live["ime"]), cell(lt["ime"])])
    a, na = s.get("asuse"), n["asuse"]
    if a:
        fig += [
            ["Informal non-farm establishments (ASUSE 2025)", cell(a["establishments"]), cell(na["establishments"])],
            ["Workers in them", cell(a["workers"]), cell(na["workers"])],
            ["GVA per worker in informal firms, a year", cell(a["gva_per_worker"], rupees), cell(na["gva_per_worker"], rupees)],
            ["Women-owned share of proprietary informal firms", cell(a["female_owned"], pct), cell(na["female_owned"], pct)],
            ["Informal firms registered under any act", cell(a["registered"], pct), cell(na["registered"], pct)],
        ]
    im_ = s.get("informal_mfg")
    nim = data.nation.get("informal_mfg") or {}
    if im_:
        fig += [
            ["Workers in informal manufacturing (ASUSE 2025)", cell(im_.get("workers")), cell(nim.get("workers"))],
            ["… GVA per worker, a year", cell(im_.get("gva_per_worker"), rupees), cell(nim.get("gva_per_worker"), rupees)],
            ["… women’s share of workers", cell(im_.get("women_share"), pct), cell(nim.get("women_share"), pct)],
        ]
    if cl:
        fig.append(["SFURTI artisan clusters (artisans)", f"{group(cl['count'])} ({group(cl['artisans'])})",
                    f"{group(n['clusters']['count'])} ({group(n['clusters']['artisans'])})"])
    if s.get("cfc"):
        fig.append(["MSE-CDP cluster facility centres", cell(s["cfc"]["count"]), cell(n["cfc"]["count"])])
    if s.get("gi"):
        fig.append(["GI-tagged products", cell(s["gi"]["count"]), cell(n["gi"]["count"])])
    figures = H.table(["Measure", esc(st.name), "India"], [[nobreak(esc(r[0]))] + r[1:] for r in fig], cls="figs")

    # Districts another UT's figures sit in (the boundary file draws them inside this state), and the reverse.
    border = ""
    if st.hosted:
        named = join_list([f"{x.place} ({group(x.total)} MSMEs, "
                           + (f"the union territory of {ut.name})" if x.place == ut.name and len(ut.drawn_in) == 1
                              else f"a district of {ut.name})")
                           for ut, x in st.hosted])
        border = (f'<p class="note">The boundary file the map uses draws {esc(named)} inside {esc(st.name)}, so the '
                  f'map’s {esc(st.name)} totals above include {"them" if len(st.hosted) > 1 else "it"}. The MSME '
                  f'Dashboard rows count each state and union territory separately.</p>')
    if st.drawn_in:
        links = []
        for c in st.drawn_in:
            dd = next((x for x in data.districts if x.id == c["id"]), None)
            host = data.state_by_abbr[c["states"][0]]["name"]
            if dd:
                links.append(f'{page_link(dd, root)} <span class="muted">(drawn in {esc(host)}, {group(dd.total)} MSMEs '
                             f'registered FY2021-22 to FY2025-26)</span>')
            else:
                links.append(f'<a href="{root}#city={esc(c["id"])}">{esc(c["name"])}</a> <span class="muted">(drawn in '
                             f'{esc(host)}, no Udyam figures matched)</span>')
        border = f'<p class="note">On the map: {"; ".join(links)}.</p>'

    # Districts table.
    dist_html = ""
    if dists:
        drows = [[page_link(x, root), cell(x.total), cell(x.u.get("new")), cell(x.momentum, ratio)] for x in dists]
        dist_html = ('<section aria-labelledby="districts"><h2 id="districts">Districts by MSMEs registered</h2>'
                     + H.table(["District", "MSMEs, FY2021-22 to FY2025-26", f"New in {fy(FY_LAST)}",
                                f"{fy(FY_LAST)} ÷ {fy(FY_BASE)}"], drows, cls="rank")
                     + f'<p class="note">Districts with a page are linked to it; the others open on the map. Momentum '
                       f'is blank where fewer than {MOMENTUM_MIN_BASE} MSMEs registered in {fy(FY_BASE)}.</p></section>')

    # GI products and clusters: the short answer first, then every product with the district it is placed in.
    def gi_where(name):
        cid = data.gi_placed.get((st.abbr, name))
        if not cid:
            return ""
        x = data.district_by_id.get(cid)
        return " · " + (page_link(x, root) if x else esc(data.city_by_id[cid]["name"]))

    gi_qa = full(gi_answer(data, st, root))
    crafts = [H.answer_qa(*gi_qa)] if gi_qa else []
    if gis:
        li = "".join(f"<li>{esc(g[0])} <span class=\"muted\">{esc(data.gi_kinds.get(g[1], ''))}"
                     + (f" · listed {g[2]} times" if g[2] > 1 else "") + gi_where(g[0]) + "</span></li>" for g in gis)
        crafts.append(f"<h3 id=\"gi-list\">GI-tagged products ({len(gis)})</h3><ul class=\"list cols\">{li}</ul>")
    if cl:
        secs = ", ".join(f"{esc(k.lower())} {v}" for k, v in sorted(cl["sectors"].items(), key=lambda kv: -kv[1]))
        crafts.append(f"<h3>SFURTI clusters</h3><p>{plural(cl['count'], 'cluster')} ({group(cl['functional'])} "
                      f"functional), {group(cl['artisans'])} artisans, {rupees(cl['grant_inr'])} in central grants. "
                      f"By sector: {secs}.</p>")
    crafts_html = (f'<section aria-labelledby="crafts"><h2 id="crafts">Clusters and crafts</h2>{"".join(crafts)}'
                   f'<p><a href="{root}rankings/gi-products-by-state/">GI products by state</a> · '
                   f'<a href="{root}rankings/sfurti-clusters-by-state/">SFURTI clusters by state</a></p></section>'
                   if crafts else "")

    faq_html, faq_ld = H.faq(qas, page_url, first=[gi_qa[:2]] if gi_qa else [])
    src_ids = (["udyam_districts", "udyam_states", "udyam_live_districts", "asuse_districts", "asuse_states", "census2011",
                "sfurti", "mse_cdp", "gi_registry"] if u else ["udyam_states", "asuse_states", "gi_registry"])
    src = [x for x in (data.source_line(i) for i in src_ids) if x]
    others = [x for x in data.state_pages if x.abbr != st.abbr]
    if st.rank:
        nearby = sorted([x for x in others if x.rank], key=lambda x: (abs(x.rank - st.rank), x.rank))[:6]
    else:
        nearby = sorted([x for x in others if x.rank], key=lambda x: x.rank)[:6]
    near = " · ".join(state_link(x, root) for x in nearby)
    body = f"""{crumbs}
<header class="hero">
<p class="kicker">State / union territory · LGD code {esc(st.fips)}</p>
<h1>MSMEs in {esc(st.name)}</h1>
<p class="lead">{nobreak(esc(summary))}</p>
<p class="cta"><a class="btn" href="{root}{st.hash}">Open {esc(st.name)} on the map <span aria-hidden="true">→</span></a></p>
</header>
<section aria-labelledby="figures"><h2 id="figures">Key figures</h2>
{figures}
<p class="note">Udyam counts registrations, which are free, voluntary and self-declared. The FY2021-22 to FY2025-26 figures come from a Parliament answer and leave out the scheme’s first nine months (July 2020 to March 2021); “to date” figures include them. ASUSE figures are survey estimates. The India column’s dashboard figures are the sum over states and union territories.</p>
{border}
</section>
{dist_html}
{crafts_html}
{faq_html}
<section aria-labelledby="more"><h2 id="more">Other states</h2><p>{near} · <a href="{root}rankings/msme-registrations-by-state/">all states ranked</a></p></section>
{H.saarthi_line(st.name, "state-page")}
{H.sources_list(src)}
"""
    place_ld = {"@type": "AdministrativeArea", "@id": page_url + "#place", "name": st.name,
                "containedInPlace": {"@type": "Country", "name": "India"},
                "additionalProperty": [{"@type": "PropertyValue", "name": "MSMEs registered on Udyam, FY2021-22 to FY2025-26",
                                        "value": u["total"]}] if u else
                [{"@type": "PropertyValue", "name": "MSMEs registered on Udyam to date (MSME Dashboard)",
                  "value": live["udyam"]}]}
    graph = [{"@type": "WebPage", "@id": page_url, "url": page_url, "name": title, "description": desc,
              "inLanguage": "en-IN", "isPartOf": {"@id": H.url() + "#website"}, "about": {"@id": page_url + "#place"},
              "publisher": {"@id": H.ORG["@id"]}, "dateModified": data.build_date},
             crumb_ld, place_ld, faq_ld]
    return H.page(path=st.path, title=title, description=desc, body=body, graph=graph), {
        "title": title, "description": desc, "summary": summary, "faq": qas}


# --- rankings and CSVs -----------------------------------------------------------------------------------------------
def district_csv(data: Data) -> str:
    head = (["rank_india", "city_id", "district", "name_on_map", "districts_included", "state", "state_code",
             "msmes_registered_fy2021_22_to_fy2025_26", "manufacturing", "services", "trading", "micro", "small",
             "medium"] + year_cols(data)
            + ["momentum_fy2025_26_over_fy2022_23", "registered_per_1000_people", "udyam_to_date_total",
               "udyam_to_date_manufacturing", "informal_establishments_asuse_2025", "women_owned_share_pct_asuse_2025",
               "sfurti_clusters", "mse_cdp_centres", "gi_products_placed", "page_url", "map_url"])
    rows = []
    for d in data.districts:
        c, u = d.c, d.u
        nw = c.get("udyam_now") or {}
        rows.append([d.india_rank, d.id, d.place, d.map_name, "; ".join(c.get("districts") or []), d.state_name, d.abbr,
                     u["total"], u.get("manufacturing"), u.get("services"), u.get("trading"), u.get("micro"),
                     u.get("small"), u.get("medium")] + [d.years.get(y) for y in data.years]
                    + [r3(d.momentum), u.get("per_1000"), (nw.get("total") or {}).get("total"),
                       (nw.get("manufacturing") or {}).get("total"), (c.get("asuse") or {}).get("establishments"),
                       share_pct((c.get("asuse") or {}).get("female_owned")), (c.get("clusters") or {}).get("count"),
                       (c.get("cfc") or {}).get("count"), (c.get("gi") or {}).get("count"),
                       H.url(d.path) if d.has_page else None, H.url(d.hash)])
    return csv_text(head, rows)


def growth_csv(data: Data) -> str:
    head = ["rank", "city_id", "district", "state", "state_code"] + year_cols(data) + [
        "momentum_fy2025_26_over_fy2022_23", "msmes_registered_fy2021_22_to_fy2025_26", "page_url", "map_url"]
    rows = [[i + 1, d.id, d.place, d.state_name, d.abbr] + [d.years.get(y) for y in data.years]
            + [r3(d.momentum), d.total, H.url(d.path) if d.has_page else None, H.url(d.hash)]
            for i, d in enumerate(data.growth_ranking)]
    return csv_text(head, rows)


def state_csv(data: Data) -> str:
    head = (["rank", "state", "state_code", "lgd_code", "msmes_registered_fy2021_22_to_fy2025_26", "manufacturing",
             "services", "trading", "micro", "small", "medium"] + year_cols(data)
            + ["momentum_fy2025_26_over_fy2022_23", "registered_per_1000_people", "udyam_to_date_msme_dashboard",
               "udyam_assist_informal_micro_enterprises", "page_url"])
    rows = []
    for st in sorted(data.state_pages, key=lambda x: (x.rank is None, x.rank or 0, x.name)):
        u, live = st.u or {}, st.live or {}
        rows.append([st.rank, st.name, st.abbr, st.fips, u.get("total"), u.get("manufacturing"), u.get("services"),
                     u.get("trading"), u.get("micro"), u.get("small"), u.get("medium")]
                    + [st.years.get(y) for y in data.years]
                    + [r3(st.momentum), u.get("per_1000"), live.get("udyam"), live.get("ime"), H.url(st.path)])
    return csv_text(head, rows)


def gi_rows(data: Data) -> list[list]:
    placed = {}
    for i in data.items("gi"):
        placed.setdefault((i["state"], i["name"]), i.get("district"))
    rows = []
    for st in data.state_pages:
        for g in st.s.get("gi_list") or []:
            rows.append([st.name, st.abbr, g["name"], data.gi_kinds.get(g.get("kind"), g.get("kind")),
                         placed.get((st.abbr, g["name"]))])
    return rows


def cluster_rows(data: Data) -> list[list]:
    status = {}
    for c in data.cities:
        for x in c.get("cluster_list") or []:
            status[(c["id"], x["name"])] = x.get("status")
    rows = []
    for i in sorted(data.items("cluster"), key=lambda i: (data.state_by_abbr[i["state"]]["name"], i.get("district") or "", i["name"])):
        rows.append([data.state_by_abbr[i["state"]]["name"], i["state"], i.get("district"), i["name"], i.get("sector"),
                     i.get("value"), status.get((i.get("cbsa"), i["name"]))])
    return rows


def cfc_rows(data: Data) -> list[list]:
    rows = []
    for c in data.cities:
        st = data.state_by_abbr[c["states"][0]]
        district = next((d.place for d in data.districts if d.id == c["id"]), c["name"])
        for x in c.get("cfc_list") or []:
            rows.append([st["name"], st["abbr"], district, x["cluster"], x.get("status"), x.get("nic"),
                         data.nic_division(x.get("nic"))])
    return sorted(rows, key=lambda r: (r[0], r[2], r[3]))


def ranking_page(data: Data, slug: str, name: str) -> tuple[str, str, dict]:
    """(page HTML, CSV text, meta) for one ranking."""
    root = "../../"
    path = f"rankings/{slug}/"
    page_url = H.url(path)
    csv_name = f"{slug}.csv"
    csv_href = f"{root}downloads/{csv_name}"
    n = data.n
    im = data.india_momentum

    if slug == "msme-registrations-by-district":
        rows = [[f"{d.india_rank}", page_link(d, root), state_link(data.state_page_by_abbr[d.abbr], root), cell(d.total),
                 cell(d.u.get("new")), cell(d.momentum, ratio), cell(d.u.get("per_1000"), str)]
                for d in data.districts[:TABLE_ROWS]]
        table = H.table(["Rank", "District", "State", "MSMEs, FY2021-22 to FY2025-26", f"New in {fy(FY_LAST)}",
                         f"{fy(FY_LAST)} ÷ {fy(FY_BASE)}", "Per 1,000 people"], rows, cls="rank", num_from=3)
        top = data.districts[:3]
        h1 = "MSME registrations by district"
        lead = (f"{join_list([f'{d.place} ({group(d.total)})' for d in top])} have the most MSMEs registered on "
                f"Udyam from FY2021-22 to FY2025-26 of India’s {data.ranked_cities} districts on the map; India’s total "
                f"is {group(n['udyam']['total'])}. The table shows the top {TABLE_ROWS}; the CSV has all "
                f"{data.ranked_cities}, with registrations by year, activity and size.")
        csv_body = district_csv(data)
        count = len(data.districts)
        title = "MSME registrations by district: India’s top 100"
        desc_first = [f"India’s districts ranked by MSMEs registered on Udyam, FY2021-22 to FY2025-26: "
                      f"{top[0].place} leads with {group(top[0].total)}. Top {TABLE_ROWS} and a CSV of all "
                      f"{data.ranked_cities}."]
        hosted = [(ut, x) for s in data.state_pages for ut, x in s.hosted]
        notes = ("Mumbai, Hyderabad and Delhi each merge several districts, as on the map. Per-1,000 rates use the "
                 "Census 2011 population."
                 + (" The boundary file draws " + join_list([State.ut_label(ut, x) for ut, x in hosted])
                    + " inside neighbouring states, and their rows carry those states, as on the map." if hosted else ""))
        src_ids = ["udyam_districts", "udyam_live_districts", "census2011"]
    elif slug == "fastest-growing-msme-districts":
        rk = data.growth_ranking
        rows = [[f"{i + 1}", page_link(d, root), state_link(data.state_page_by_abbr[d.abbr], root),
                 cell(d.years.get(FY_BASE)), cell(d.years.get(FY_LAST)), cell(d.momentum, ratio)]
                for i, d in enumerate(rk[:TABLE_ROWS])]
        table = H.table(["Rank", "District", "State", f"New in {fy(FY_BASE)}", f"New in {fy(FY_LAST)}",
                         f"{fy(FY_LAST)} ÷ {fy(FY_BASE)}"], rows, cls="rank", num_from=3)
        h1 = "Fastest-growing MSME districts in India"
        lead = (f"Among the {len(rk)} districts with at least {group(RANK_MIN_BASE)} new Udyam registrations in "
                f"{fy(FY_BASE)}, {rk[0].place}, {rk[0].state_name} grew fastest: {group(rk[0].years[FY_LAST])} new "
                f"MSMEs in {fy(FY_LAST)}, {ratio(rk[0].momentum)} its {group(rk[0].years[FY_BASE])} of {fy(FY_BASE)}. "
                f"Next come {join_list([f'{d.place} ({ratio(d.momentum)})' for d in rk[1:4]])}. India as a whole "
                f"registered {ratio(im)} as many.")
        csv_body = growth_csv(data)
        count = len(rk)
        title = "Fastest-growing MSME districts in India"
        desc_first = [f"Districts ranked by new Udyam registrations in {fy(FY_LAST)} ÷ {fy(FY_BASE)}: {rk[0].place} "
                      f"{ratio(rk[0].momentum)}, India {ratio(im)}. Top {TABLE_ROWS} and a CSV of all {len(rk)}."]
        notes = (f"Momentum = new Udyam registrations in {fy(FY_LAST)} ÷ {fy(FY_BASE)}. Districts with fewer than "
                 f"{group(RANK_MIN_BASE)} registrations in {fy(FY_BASE)} are left out, so a small base cannot lead the "
                 f"list (the map’s Momentum lens uses a floor of {MOMENTUM_MIN_BASE}). Registration drives and new "
                 f"district offices can raise a district’s count without new enterprises.")
        src_ids = ["udyam_districts"]
    elif slug == "msme-registrations-by-state":
        sts = sorted(data.state_pages, key=lambda x: (x.rank is None, x.rank or 0, -(x.live or {}).get("udyam", 0)))
        rows = [[cell(x.rank, str), state_link(x, root), cell(x.total), cell((x.u or {}).get("new")), cell(x.momentum, ratio),
                 cell((x.live or {}).get("udyam")), cell((x.live or {}).get("ime"))] for x in sts]
        table = H.table(["Rank", "State / UT", "MSMEs, FY2021-22 to FY2025-26", f"New in {fy(FY_LAST)}",
                         f"{fy(FY_LAST)} ÷ {fy(FY_BASE)}", "On Udyam to date", "Udyam Assist"], rows, cls="rank",
                        num_from=2)
        top = sorted([x for x in data.state_pages if x.rank], key=lambda x: x.rank)[:3]
        fast = data.state_growth_ranking[:3]
        h1 = "MSME registrations by state and union territory"
        lead = (f"{join_list([f'{x.name} ({group(x.total)})' for x in top])} have the most MSMEs registered on Udyam "
                f"from FY2021-22 to FY2025-26. Registrations grew fastest in "
                f"{join_list([f'{x.name} ({ratio(x.momentum)})' for x in fast])}, against {ratio(im)} for India.")
        csv_body = state_csv(data)
        count = len(data.state_pages)
        title = "MSME registrations by state in India"
        desc_first = [f"All 36 states and UTs by MSMEs registered on Udyam (FY2021-22 to FY2025-26), new registrations, "
                      f"growth and Udyam Assist totals. {top[0].name} leads. CSV."]
        blank = [x.name for x in data.state_pages if not x.u]
        hosted = [(s, ut, x) for s in data.state_pages for ut, x in s.hosted]
        notes = (f"“On Udyam to date” and “Udyam Assist” are the Ministry of MSME dashboard’s totals on "
                 f"{day(data.retrieved('udyam_states'))}; the other columns sum the map’s districts. "
                 f"{join_list(blank)} have no district city of their own on the map, so those columns are blank for "
                 f"them."
                 + (" The boundary file draws " + join_list([f"{State.ut_label(ut, x)} in {s.name}" for s, ut, x in hosted])
                    + ", so those districts count in that state’s columns." if hosted else ""))
        src_ids = ["udyam_districts", "udyam_states"]
    elif slug == "gi-products-by-state":
        sts = sorted([x for x in data.state_pages if x.s.get("gi")], key=lambda x: (-x.s["gi"]["count"], x.name))
        kinds = list(data.gi_kinds)
        rows = [[state_link(x, root), cell(x.s["gi"]["count"])] + [cell(x.s["gi"]["kinds"].get(k, 0)) for k in kinds]
                for x in sts]
        table = H.table(["State / UT", "GI products"] + [esc(data.gi_kinds[k]) for k in kinds], rows, cls="rank")
        lists = "".join(
            f"<h3>{state_link(x, root)} <span class=\"muted\">{len(x.gi_names)}</span></h3><p>"
            + esc("; ".join(g[0] + (f" (listed {g[2]} times)" if g[2] > 1 else "") for g in x.gi_names)) + "</p>"
            for x in sts)
        table += f'<h2 id="lists">Products by state</h2>{lists}'
        tot = n["gi"]
        h1 = "GI-tagged products by state"
        lead = (f"India has {group(tot['count'])} registered Geographical Indications for handicrafts, handloom and "
                f"textiles, prepared foods and manufactured goods: "
                + join_list([f"{group(tot['kinds'][k])} {data.gi_kinds[k].lower()}" for k in kinds if tot['kinds'].get(k)])
                + f". {sts[0].name} has the most ({group(sts[0].s['gi']['count'])}), then "
                + join_list([f"{x.name} ({group(x.s['gi']['count'])})" for x in sts[1:3]]) + ".")
        rows_csv = gi_rows(data)
        csv_body = csv_text(["state", "state_code", "gi_product", "kind", "district_on_map"], rows_csv)
        count = len(rows_csv)
        title = "GI-tagged products by state in India"
        desc_first = [f"India’s {group(tot['count'])} registered GI products for crafts, handloom, food and manufactured "
                      f"goods, counted and listed by state. {sts[0].name} leads. CSV of every product."]
        notes = ("Agricultural and natural-goods GIs are left out, as on the map. A product named after a place is "
                 "placed in that district; one named after a whole state or a community stays at state level. A few "
                 "names appear more than once in the registry list and are counted as listed.")
        src_ids = ["gi_registry"]
    elif slug == "sfurti-clusters-by-state":
        sts = sorted([x for x in data.state_pages if x.s.get("clusters")],
                     key=lambda x: (-x.s["clusters"]["count"], x.name))
        rows = [[state_link(x, root), cell(x.s["clusters"]["count"]), cell(x.s["clusters"]["functional"]),
                 cell(x.s["clusters"]["artisans"]), cell(x.s["clusters"]["grant_inr"], rupees)] for x in sts]
        table = H.table(["State / UT", "Clusters", "Functional", "Artisans", "Central grant"], rows, cls="rank")
        tot = n["clusters"]
        placed = sum(x.s["clusters"]["count"] for x in sts)
        h1 = "SFURTI artisan clusters by state"
        lead = (f"The Ministry of MSME’s SFURTI scheme has approved {group(tot['count'])} traditional-industry clusters "
                f"({group(tot['functional'])} functional) with {group(tot['artisans'])} artisans and "
                f"{rupees(tot['grant_inr'])} in central grants. {sts[0].name} has the most "
                f"({group(sts[0].s['clusters']['count'])}), then "
                + join_list([f"{x.name} ({group(x.s['clusters']['count'])})" for x in sts[1:3]]) + ".")
        rows_csv = cluster_rows(data)
        csv_body = csv_text(["state", "state_code", "district", "cluster", "sector", "artisans", "status"], rows_csv)
        count = len(rows_csv)
        title = "SFURTI artisan clusters by state in India"
        desc_first = [f"India’s {group(tot['count'])} SFURTI clusters of khadi, coir, handloom, handicraft and food "
                      f"artisans by state: {group(tot['artisans'])} artisans. CSV of every cluster."]
        gap = tot["count"] - placed
        notes = ("SFURTI is the Scheme of Fund for Regeneration of Traditional Industries."
                 + (f" {plural(gap, 'cluster')} could not be matched to a district and {'is' if gap == 1 else 'are'} "
                    f"not in the table." if gap > 0 else ""))
        src_ids = ["sfurti"]
    elif slug == "mse-cdp-centres-by-state":
        sts = sorted([x for x in data.state_pages if x.s.get("cfc")], key=lambda x: (-x.s["cfc"]["count"], x.name))
        rows = [[state_link(x, root), cell(x.s["cfc"]["count"]), cell(x.s["cfc"]["completed"]),
                 cell(x.s["cfc"]["count"] - x.s["cfc"]["completed"])] for x in sts]
        table = H.table(["State / UT", "Centres", "Completed", "Ongoing"], rows, cls="rank")
        rows_csv = cfc_rows(data)
        placed = len(rows_csv)
        done = sum(1 for r in rows_csv if r[4] == "completed")
        h1 = "MSE-CDP cluster facility centres by state"
        lead = (f"Under the MSE Cluster Development Programme, the Ministry of MSME lists {group(placed)} common "
                f"facility centres (shared machinery, testing, design or tool rooms for clusters of small firms) placed "
                f"in a district: {group(done)} completed and {group(placed - done)} ongoing. {sts[0].name} has the most "
                f"({group(sts[0].s['cfc']['count'])}), then "
                + join_list([f"{x.name} ({group(x.s['cfc']['count'])})" for x in sts[1:3]]) + ".")
        csv_body = csv_text(["state", "state_code", "district", "cluster", "status", "nic_division", "industry"],
                            rows_csv)
        count = placed
        title = "MSE-CDP cluster facility centres by state"
        desc_first = [f"India’s {group(placed)} MSE-CDP common facility centres for small-firm clusters, completed and "
                      f"ongoing, by state and district. CSV of every centre."]
        gap = n["cfc"]["count"] - placed
        notes = (f"Lists as on {data.sources['mse_cdp']['vintage'].split('updated ')[-1]}."
                 + (f" {plural(gap, 'centre')} could not be placed in a district and {'is' if gap == 1 else 'are'} "
                    f"not in the table." if gap > 0 else ""))
        src_ids = ["mse_cdp"]
    else:
        raise KeyError(slug)

    desc = fit_description(desc_first, ["From public data, with sources.", "With sources."])
    crumbs, crumb_ld = H.breadcrumbs([(H.SITE_NAME, ""), ("Rankings", "explore/#rankings"), (name, None)], root)
    src = [x for x in (data.source_line(i) for i in src_ids) if x]
    others = " · ".join(f'<a href="{root}rankings/{s}/">{esc(nm)}</a>' for s, nm in RANKINGS if s != slug)
    lead_qas = [x for x in (full(qa) for qa in ranking_answers(data, slug, root, csv_href)) if x]
    answers_html = H.answers(lead_qas) if lead_qas else ""
    body = f"""{crumbs}
<header class="hero">
<p class="kicker">Ranking · {group(count)} rows in the CSV</p>
<h1>{esc(h1)}</h1>
<p class="lead">{nobreak(esc(lead))}</p>
<p class="cta"><a class="btn" href="{csv_href}" download>Download the CSV <span aria-hidden="true">↓</span></a> <a class="btn ghost" href="{root}">Open the map</a></p>
</header>
{answers_html}
<section aria-labelledby="table"><h2 id="table">{esc(name)}</h2>
{table}
<p class="note">{esc(notes)}</p>
</section>
<section aria-labelledby="more"><h2 id="more">More rankings</h2><p>{others}</p></section>
{H.sources_list(src)}
"""
    dataset = {"@type": "Dataset", "@id": page_url + "#dataset", "name": f"{name} (India)", "description": lead,
               "url": page_url, "creator": {"@id": H.ORG["@id"]}, "publisher": {"@id": H.ORG["@id"]},
               "isAccessibleForFree": True, "isPartOf": {"@id": H.url() + "#dataset"},
               "spatialCoverage": {"@type": "Country", "name": "India"}, "license": LICENCE,
               "isBasedOn": [x["url"] for x in src], "dateModified": data.build_date,
               "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv",
                                 "contentUrl": H.url(f"downloads/{csv_name}"), "name": csv_name}]}
    graph = [{"@type": "WebPage", "@id": page_url, "url": page_url, "name": title, "description": desc,
              "inLanguage": "en-IN", "isPartOf": {"@id": H.url() + "#website"}, "publisher": {"@id": H.ORG["@id"]},
              "dateModified": data.build_date}, crumb_ld, dataset]
    if lead_qas:
        graph.append(H.faq_ld([(q, a) for q, a, _ in lead_qas], page_url))
    return (H.page(path=path, title=pick_title([title]), description=desc, body=body, graph=graph), csv_body,
            {"title": pick_title([title]), "description": desc, "csv": csv_name, "rows": count, "lead": lead})


LICENCE = {"@type": "CreativeWork", "name": "Code: MIT License. Data: each source keeps its publisher’s licence "
           "(Government of India open data, including the Government Open Data License – India; boundaries ODbL 1.0 "
           "and CC BY 2.5 IN; GeoNames CC BY 4.0)", "url": H.url("explore/#licence")}


# --- explore index ---------------------------------------------------------------------------------------------------
def licence_html(data: Data, root: str) -> str:
    return f"""<section aria-labelledby="licence"><h2 id="licence">Licence and credit</h2>
<p>The code is open source under the <a href="{H.REPO}/blob/main/LICENSE" rel="noopener">MIT License</a> (<a href="{H.REPO}" rel="noopener">github.com/SaarthiOS/msme-india-map</a>). It is a fork of <a href="{H.USACIV}" rel="noopener">usaciv</a> by Andrej Karpathy (MIT), which draws the United States the same way; this India map is an independent project, not affiliated with or endorsed by him.</p>
<p>The MIT License covers the code only. The data keep their publishers’ licences: Government of India open data (the Government Open Data License – India for data.gov.in, and the terms of the Ministry of MSME, NSO, the Registrar General and Census Commissioner, DPIIT and the GI Registry); district boundaries ODbL 1.0 (geoBoundaries) and CC BY 2.5 IN (DataMeet); GeoNames CC BY 4.0; Natural Earth and NOAA ETOPO public domain; NASA MODIS land cover. The CSV downloads here are derived from those sources; cite the original publishers.</p>
<p>Made by <a href="https://saarthios.com" rel="noopener">SaarthiOS</a>, an Indian company building AI co-workers for businesses that run on Tally, SAP, Excel and WhatsApp. The map is an independent visualisation, not an official publication of the Government of India; read the <a href="{root}#legal">legal disclaimer</a>.</p>
</section>"""


def explore_page(data: Data, ranking_meta: dict) -> str:
    root = "../"
    path = "explore/"
    page_url = H.url(path)
    paged = data.paged_districts
    srows = [[state_link(x, root), cell(x.total), cell(x.momentum, ratio), cell(len(x.districts) or None)]
             for x in sorted(data.state_pages, key=lambda x: x.name)]
    states = H.table(["State / UT", "MSMEs, FY2021-22 to FY2025-26", f"{fy(FY_LAST)} ÷ {fy(FY_BASE)}",
                      "Districts on the map"], srows, cls="rank")
    by_state: dict[str, list[District]] = {}
    for d in paged:
        by_state.setdefault(d.state_name, []).append(d)
    dl = "".join(
        f"<h3>{esc(s)}</h3><p>" + " · ".join(f'<a href="{root}{d.path}">{esc(d.place)}</a>' for d in ds) + "</p>"
        for s, ds in sorted(by_state.items()))
    rk = "".join(
        f'<li><a href="{root}rankings/{slug}/">{esc(name)}</a> <span class="muted">· <a href="{root}downloads/{slug}.csv" '
        f'download>CSV</a>, {group(ranking_meta[slug]["rows"])} rows</span></li>' for slug, name in RANKINGS)
    title = "Explore India’s MSMEs by state, district and ranking"
    desc = fit_description(
        [f"Every state and union territory, the {len(paged)} districts with the most MSMEs, and rankings with CSV "
         f"downloads: Udyam registrations, growth, GI products and clusters."], ["With sources."])
    crumbs, crumb_ld = H.breadcrumbs([(H.SITE_NAME, ""), ("Explore", None)], root)
    src = [x for x in (data.source_line(i) for i in STAT_SOURCES) if x]
    body = f"""{crumbs}
<header class="hero">
<p class="kicker">Index</p>
<h1>Explore India’s MSMEs</h1>
<p class="lead">Readable pages for every state and union territory and for the {len(paged)} districts with the most MSMEs registered on Udyam, plus rankings you can download as CSV. Each page links back to the same place on the interactive map.</p>
<p class="cta"><a class="btn" href="{root}">Open the map <span aria-hidden="true">→</span></a> <a class="btn ghost" href="{root}#about">About this map</a></p>
</header>
<section aria-labelledby="rankings"><h2 id="rankings">Rankings and downloads</h2><ul class="list">{rk}</ul></section>
<section aria-labelledby="states"><h2 id="states">States and union territories</h2>{states}</section>
<section aria-labelledby="districts"><h2 id="districts">District pages</h2>
<p class="note">A district has a page when it is among the {DISTRICT_PAGE_CAP} with the most Udyam registrations (FY2021-22 to FY2025-26) that have registrations for {fy(FY_BASE)} and {fy(FY_LAST)}, an answer to what their MSMEs make, and at least {DISTRICT_MIN_EXTRAS} of these four: Udyam figures to date, a One District One Product entry, an ASUSE 2025 estimate, and clusters or GI products. Every other district is on the map and in the <a href="{root}downloads/msme-registrations-by-district.csv" download>district CSV</a>.</p>
{dl}</section>
{licence_html(data, root)}
{H.sources_list(src)}
"""
    graph = [{"@type": "CollectionPage", "@id": page_url, "url": page_url, "name": title, "description": desc,
              "inLanguage": "en-IN", "isPartOf": {"@id": H.url() + "#website"}, "publisher": {"@id": H.ORG["@id"]},
              "dateModified": data.build_date}, crumb_ld]
    return H.page(path=path, title=title, description=desc, body=body, graph=graph, og_type="website")


# --- the home page ---------------------------------------------------------------------------------------------------
def merged(d: District) -> str:
    """", 11 districts" for a city that merges several districts (from cities.json `full`), else ""."""
    m = re.match(r"(\d+ districts)", d.note or "")
    return f", {m.group(1)}" if m else ""


def findings(data: Data) -> list[str]:
    n, u = data.n, data.n["udyam"]
    y = n["udyam_years"]
    im = data.india_momentum
    fast = data.state_growth_ranking[:3]
    top = data.districts[:3]
    topst = sorted([s for s in data.state_pages if s.rank], key=lambda s: s.rank)[0]
    g = data.growth_ranking[0]
    a = n["asuse"]
    t = u["total"]
    out = [
        f"<b>{words(t)} MSMEs</b> registered on Udyam from FY2021-22 to FY2025-26. {words(u['new'])} registered in "
        f"{fy(FY_LAST)} alone, against {words(y[FY_BASE])} in {fy(FY_BASE)}: {ratio(im)} as many.",
        f"<b>Fastest-growing states:</b> {join_list([f'{s.name} ({ratio(s.momentum)})' for s in fast])}, by new "
        f"registrations in {fy(FY_LAST)} against {fy(FY_BASE)}. Among districts with at least "
        f"{group(RANK_MIN_BASE)} registrations in {fy(FY_BASE)}, {g.place} ({g.state_name}) leads at {ratio(g.momentum)}.",
        f"<b>Most MSMEs:</b> {topst.name} has {words(topst.total)}; the districts with the most are "
        f"{join_list([f'{d.place} ({words(d.total)}{merged(d)})' for d in top])}.",
        f"<b>Almost all are micro:</b> {pct(u['micro'] / t)} of registrations. By activity, trading is "
        f"{pct(u['trading'] / t, 0)}, services {pct(u['services'] / t, 0)} and manufacturing "
        f"{pct(u['manufacturing'] / t, 0)}.",
        f"<b>The informal economy is bigger:</b> the NSO’s ASUSE 2025 estimates {words(a['establishments'])} informal "
        f"non-farm establishments with {words(a['workers'])} workers; {pct(a['registered'])} are registered under any "
        f"act, and women own {pct(a['female_owned'])} of the proprietary ones.",
        f"<b>Clusters and crafts:</b> {group(n['clusters']['count'])} SFURTI clusters with {words(n['clusters']['artisans'])} "
        f"artisans, {group(n['cfc']['count'])} MSE-CDP common facility centres and {group(n['gi']['count'])} GI-tagged "
        f"craft, textile, food and manufactured products.",
    ]
    return out


def about_section(data: Data) -> str:
    """The home page's "About this map" (index.html, between the seo:about markers): readable without JavaScript."""
    groups = {g["id"]: g["name"] for g in data.lenses.get("groups", [])}
    by_group: dict[str, list[dict]] = {}
    for l in data.lenses.get("lenses", []):
        by_group.setdefault(l["group"], []).append(l)
    lens_html = "".join(
        f"<dt>{esc(groups.get(gid, gid))}</dt><dd>"
        + "; ".join(f"<b>{esc(l['name'])}</b> ({esc(l.get('unit') or '')})" for l in ls) + ".</dd>"
        for gid, ls in by_group.items())
    n_lenses = len(data.lenses.get("lenses", []))
    states = " · ".join(f'<a href="{s.path}">{esc(s.name)}</a>' for s in sorted(data.state_pages, key=lambda s: s.name))
    tops = " · ".join(f'<a href="{d.path}">{esc(d.place)}</a>' for d in data.paged_districts[:24])
    rk = " · ".join(f'<a href="rankings/{slug}/">{esc(name)}</a>' for slug, name in RANKINGS)
    src = []
    for sid in STAT_SOURCES:
        s = data.source_line(sid)
        if s:
            src.append(f'<li><a href="{esc(s["url"])}" rel="noopener">{esc(s["title"])}</a>. {esc(s["publisher"])}. '
                       f'{esc(s["vintage"])}.</li>')
    finds = "".join(f"<li>{f}</li>" for f in findings(data))
    return f"""<div id="about" class="modal about-modal" hidden>
  <article class="help-card about-card panel" role="dialog" aria-modal="true" aria-labelledby="about-title">
    <button class="icon-btn help-close" data-close aria-label="Close About this map">✕</button>
    <h1 id="about-title">India’s MSMEs, district by district</h1>
    <noscript><p class="about-nojs">The interactive map needs JavaScript. Everything on this page, and the state, district and ranking pages it links to, reads without it.</p></noscript>
    <p class="about-lead">This is a map of India’s micro, small and medium enterprises (MSMEs) drawn like a turn-based strategy game: hex terrain on India’s official outline, {data.n_cities} district cities with MSME banners, {n_lenses} lenses that colour every district by one MSME measure, and artisan clusters, cluster facility centres and GI-tagged products as resources. Every number comes from public data: Udyam registrations from the Ministry of MSME, the NSO’s ASUSE 2025 survey of informal enterprises, the Census of India 2011, the SFURTI and MSE-CDP scheme lists and the GI Registry.</p>
    <h2>What the data shows</h2>
    <ul class="about-finds">{finds}</ul>
    <h2>How to read the map</h2>
    <p>Each district is a city named after its largest town; its banner shows the MSMEs registered there. The top bar’s yields are MSME measures: new registrations (food), manufacturing MSMEs (production), informal-sector gross value added (gold), services MSMEs (science) and household-industry artisans (culture). Pick a lens to colour the map; colours span the 2nd to 98th percentile of districts, and the legend lets you show only one range. Click a district for its panel, a state for its totals, and open the Almanac for every source.</p>
    <dl class="about-lenses">{lens_html}</dl>
    <h2>Read it without the map</h2>
    <p><a href="explore/">All states, districts and rankings</a>. Rankings with CSV downloads: {rk}.</p>
    <p><b>States and union territories:</b> {states}.</p>
    <p><b>Districts with the most MSMEs:</b> {tops} · <a href="explore/#districts">all {len(data.paged_districts)} district pages</a>.</p>
    <h2>Sources</h2>
    <ul class="about-sources">{"".join(src)}</ul>
    <p>Udyam registration is free, voluntary and self-declared, so a count measures registered enterprises, not all enterprises. ASUSE figures are survey estimates. Where a figure here differs from an official release, the official release prevails; see the <a href="#legal">legal disclaimer</a>.</p>
    <h2>Licence and credit</h2>
    <p>Code: MIT License (<a href="{H.REPO}" rel="noopener">github.com/SaarthiOS/msme-india-map</a>). Data: each dataset keeps its publisher’s licence, mostly Government of India open data. The map is a fork of <a href="{H.USACIV}" rel="noopener">usaciv</a> by Andrej Karpathy (MIT), an independent project not affiliated with or endorsed by him, and not an official publication of the Government of India.</p>
    <p class="about-made">Made by <a href="https://saarthios.com" rel="noopener">SaarthiOS</a>, which builds AI co-workers for Indian companies that run on Tally, SAP, Excel and WhatsApp (<a href="{esc(H.saarthi_link('about'))}" rel="noopener">for MSMEs</a>) · Made in India.</p>
  </article>
</div>"""


def home_jsonld(data: Data, csvs: list[str]) -> str:
    n = data.n
    src = [x for x in (data.source_line(i) for i in STAT_SOURCES) if x]
    variables = [f"{l['name']} ({l.get('unit')})" for l in data.lenses.get("lenses", [])] + [
        "MSMEs registered on Udyam by district, activity, size and financial year",
        "SFURTI traditional-industry clusters and artisans", "MSE-CDP common facility centres",
        "GI-tagged craft, textile, food and manufactured products"]
    dataset = {
        "@type": "Dataset", "@id": H.url() + "#dataset",
        "name": "India MSME map data: Udyam registrations, informal enterprises, clusters and GI products by district",
        "description": (f"District and state figures on India’s micro, small and medium enterprises, built from public "
                        f"data: {words(n['udyam']['total'])} MSMEs registered on Udyam from FY2021-22 to FY2025-26 by "
                        f"district, activity, size and year (Ministry of MSME, Lok Sabha Unstarred Question 2479); Udyam "
                        f"registrations to date (data.gov.in); informal non-farm enterprises by district (NSO, ASUSE "
                        f"2025); household-industry and manufacturing workers (Census of India 2011); SFURTI clusters "
                        f"and MSE-CDP common facility centres (Ministry of MSME); One District One Product (DPIIT); and "
                        f"{group(n['gi']['count'])} GI-tagged products (GI Registry)."),
        "url": H.url(), "sameAs": H.REPO, "creator": H.ORG, "publisher": {"@id": H.ORG["@id"]},
        "isAccessibleForFree": True, "inLanguage": "en-IN",
        "keywords": ["MSME", "Udyam", "India", "district", "small business", "ASUSE", "SFURTI", "MSE-CDP",
                     "Geographical Indication", "One District One Product"],
        "spatialCoverage": {"@type": "Country", "name": "India"},
        "temporalCoverage": f"2011/{data.build_date[:4]}",
        "variableMeasured": variables,
        "isBasedOn": [x["url"] for x in src],
        "license": LICENCE,
        "dateModified": data.build_date,
        "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "name": c,
                          "contentUrl": H.url(f"downloads/{c}")} for c in csvs],
    }
    app = {
        "@type": "WebApplication", "@id": H.url() + "#app", "name": H.SITE_NAME, "url": H.url(),
        "description": "India’s micro, small and medium enterprises in every district as a 4X strategy-game map, from "
                       "public data.",
        "applicationCategory": "ReferenceApplication", "operatingSystem": "Any (web browser)",
        "browserRequirements": "Requires JavaScript and a modern browser", "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "INR"},
        "image": H.OG_IMAGE, "creator": {"@id": H.ORG["@id"]}, "publisher": {"@id": H.ORG["@id"]},
        "license": f"{H.REPO}/blob/main/LICENSE", "isBasedOn": H.USACIV,
    }
    site = {"@type": "WebSite", "@id": H.url() + "#website", "url": H.url(), "name": H.SITE_NAME,
            "publisher": {"@id": H.ORG["@id"]}, "inLanguage": "en-IN"}
    return H.jsonld([site, dataset, app])


# --- sitemap ---------------------------------------------------------------------------------------------------------
def sitemap(data: Data, paths: list[str]) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for p in paths:
        lines.append(f"  <url><loc>{esc(H.url(p))}</loc><lastmod>{data.build_date}</lastmod></url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"
