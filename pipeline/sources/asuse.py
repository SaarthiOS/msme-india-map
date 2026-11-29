"""NSO's Annual Survey of Unincorporated Sector Enterprises (ASUSE) 2025: district-level estimates.

India fork. "Unincorporated Sector at the District Level" (released 10 September 2026) is the first official estimate
of India's informal non-farm enterprises (manufacturing, trade and services run by individuals, families and
partnerships: the bulk of India's micro enterprises) for every district. Its appendix gives, per district: sample
size, establishments, share that sell to the market, share proprietary or partnership, share hiring workers,
workers, share of women workers, share registered under some act, share of proprietary enterprises owned by women,
emoluments per hired worker, and gross value added (GVA) per market establishment and per worker.

Not in it: Delhi, Chandigarh and Lakshadweep (the survey did not stratify them by district).
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ._pdf import pdf_text, split_trailing_numbers
from .india_boundaries import norm, state_row

URL = ("https://www.mospi.gov.in/uploads/publications_reports/publications_reports1789035226607_"
       "451d53da-f89d-45b1-aa73-b04d9e05f790_Full_Report_District_Level_(1).pdf")
FILE = "ASUSE_2025_district_level_report.pdf"
COLS = ["sample_size", "establishments", "pct_market", "pct_proprietary", "pct_hiring", "workers",
        "pct_female_workers", "pct_registered", "pct_female_owned", "emoluments_per_hired_worker",
        "gva_per_establishment", "gva_per_worker"]
NOISE = re.compile(r"Table|Appendix|pertains|^A\d+$|^_+$")


def _fragment(line: str) -> str | None:
    """A wrapped piece of a district name (text with no digits), or None. Lower-case pieces are kept too: a name can
    wrap mid-word ("Ananthapura" / "mu"); only combinations that spell a known name are ever used."""
    s = line.strip()
    if not s or NOISE.search(s) or len(s) > 40:
        return None
    if re.search(r"\d", s) and not re.fullmatch(r"[A-Z][a-z]+ \d{1,2}", s):  # keep "North 24" (24 Parganas)
        return None
    return s


def _join(parts: list[str]) -> str:
    """Join wrapped pieces: a piece starting in lower case continues the previous word."""
    out = ""
    for p in parts:
        out = f"{out}{p}" if out and p[:1].islower() else f"{out} {p}".strip()
    return out


def parse_asuse_districts(text: str) -> tuple[dict[str, list[dict]], list[str]]:
    """{state abbr: [{district, ...COLS}]} in report order, and the names that needed the fallback rule.

    Rows look like "District  12 numbers", but a long name wraps onto the lines above and below its numbers
    ("North &" / "Middle 641 6,593 …" / "Andaman"). Each state's indicator table is followed by a table of relative
    standard errors that prints the full names on one line; a row's name is the longest symmetric combination of
    wrapped lines above, the inline text and the lines below that spells one of those names.
    """
    blocks: list[tuple[str, list[tuple[str, object]]]] = []  # per state: sequence of ('frag', s) / ('row', (text, vals))
    names: dict[str, set[str]] = {}
    state = None
    for line in text.splitlines():
        s = line.strip()
        if s and not re.search(r"\d", s) and (row := state_row(s)) and row[0] != state:
            state = row[0]
            blocks.append((state, []))
            continue
        if state is None:
            continue
        hit = split_trailing_numbers(line, len(COLS))
        if hit:
            blocks[-1][1].append(("row", (hit[0].strip(), hit[1])))
            continue
        rse = split_trailing_numbers(line, 5)
        if rse and rse[0].strip() and not split_trailing_numbers(line, 6):
            names.setdefault(state, set()).add(norm(rse[0]))
            blocks[-1][1].append(("rse", None))
            continue
        frag = _fragment(line)
        if frag:
            blocks[-1][1].append(("frag", frag))
    out: dict[str, list[dict]] = {}
    fallback = []
    for state, seq in blocks:
        known = names.get(state, set())
        # fragments between consecutive rows (an RSE line ends a run: the indicator table is over)
        idx = [k for k, (kind, _) in enumerate(seq) if kind == "row"]
        for n, k in enumerate(idx):
            above = []
            j = k - 1
            while j >= 0 and seq[j][0] == "frag" and len(above) < 3:
                above.insert(0, seq[j][1])
                j -= 1
            below = []
            j = k + 1
            while j < len(seq) and seq[j][0] == "frag" and len(below) < 3:
                below.append(seq[j][1])
                j += 1
            inline, vals = seq[k][1]
            # pdftotext centres a wrapped name on its number line: a 2-line name has its numbers between the two
            # lines (no inline text), a 3-line name on the middle line. So a row takes as many wrapped lines above
            # as below; the longest such name that the error table also prints wins.
            best = None
            combos = [(n, n) for n in range(min(len(above), len(below)), -1, -1)]  # centred: as many above as below
            combos += sorted(((x, y) for x in range(len(above) + 1) for y in range(len(below) + 1) if (x, y) not in combos),
                             key=lambda c: -(c[0] + c[1]))  # then any other split, longest first
            for x, y in combos:
                cand = _join(above[len(above) - x:] + ([inline] if inline else []) + below[:y])
                if cand and norm(cand) in known:
                    best = cand
                    break
            if best is None:  # names the error table also wrapped: the layout rules alone
                if not inline and above and below:
                    best = _join([above[-1], below[0]])  # 2 lines, numbers between them
                elif inline and above and not below:
                    best = _join(above + [inline])  # wrapped above only, numbers on the last line
                elif (inline and above and below and above[-1][:1].isupper() and below[0][:1].isupper()
                      and norm(above[-1]) not in known and norm(below[0]) not in known):
                    best = _join([above[-1], inline, below[0]])  # 3 lines, numbers on the middle one
                else:
                    best = inline or _join([f for f in above[-1:] + below[:1] if f[:1].isupper()])
                fallback.append(f"{state}: {best}")
            row = {"district": re.sub(r"\s+", " ", best), **dict(zip(COLS, vals))}
            # Charts elsewhere in the report also print runs of numbers: keep only rows that look like a district
            # (shares within 0-100, a name without long digit runs).
            pcts = [row[k] for k in COLS if k.startswith("pct_")]
            if any(v is None or v > 100 for v in pcts) or re.search(r"\d{3}", row["district"]):
                fallback.append(f"{state}: dropped {row['district'][:30]!r}")
                continue
            out.setdefault(state, []).append(row)
    return out, fallback


class AsuseDistricts(Source):
    info = SourceInfo(
        id="asuse_districts",
        title="Unincorporated non-farm enterprises by district (ASUSE 2025)",
        publisher="National Statistics Office, Ministry of Statistics and Programme Implementation",
        homepage="https://www.mospi.gov.in/",
        license="Government of India Open Data (GODL-India)",
        description="Survey estimates for each district (January-December 2025): establishments, workers, women "
        "workers, women-owned enterprises, hiring, registration and gross value added (GVA) of India's informal "
        "non-farm enterprises: the shops, workshops, eateries and service providers run by individuals, families "
        "and partnerships. GVA per establishment covers market establishments only. District estimates rest on "
        "samples of a few hundred enterprises each; the report prints their relative standard errors (often 10-30%). "
        "Delhi, Chandigarh and Lakshadweep have no district estimates.",
        used_for=["Gold yield (GVA of informal enterprises)", "Informal-enterprise lenses (productivity, wages, "
                  "hiring, formalisation, women workers and owners)", "City and state panels"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        states, fallback = parse_asuse_districts(pdf_text(self.raw_dir / FILE))
        n = sum(len(v) for v in states.values())
        est = sum(r["establishments"] or 0 for v in states.values() for r in v)
        print(f"    {n} district rows in {len(states)} states; {est:,} establishments; "
              f"{len(fallback)} names by the fallback rule: {fallback[:8]}")
        return {"vintage": "ASUSE 2025 (January-December 2025), district-level estimates", "_files": [FILE],
                "columns": COLS, "states": states, "unmatched_names": fallback}
