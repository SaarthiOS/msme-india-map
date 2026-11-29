"""Udyam Registration: India's MSME register, by district and by state.

India fork. Udyam (since July 2020) is the Ministry of MSME's online register of micro, small and medium enterprises;
registration is free, voluntary and self-declared (PAN- and Aadhaar-linked). Two public tables are read:

* `udyam_districts` – the annexure to Lok Sabha Unstarred Question 2479 (answered 10 August 2026): enterprises
  registered in each district in each financial year from 2021-22 to 2025-26, by size (micro, small, medium) and by
  activity (manufacturing, services, trading). Districts are as of 2026: one created after a year shows "-" for it.
* `udyam_states` – the MSME Dashboard's live state table: cumulative Udyam registrations by size, plus informal
  micro enterprises on the Udyam Assist Platform.
"""

from __future__ import annotations

import re
import ssl
import urllib.error
from html.parser import HTMLParser

from ..core import fetch
from ..core.source import Source, SourceInfo
from ._pdf import chunks, pdf_text, split_trailing_numbers
from .india_boundaries import ALIASES, STATES, norm, state_row

LS_URL = "https://www.udyamregistration.gov.in/docs/RSQ_2479_10082026.pdf"
LS_FILE = "RSQ_2479_10082026.pdf"
# On 2026-11-28 the www host presented the certificate of the bare domain (udyamregistration.gov.in), so a script
# with normal TLS checks cannot download it, and the bare domain does not serve /docs/. The pipeline keeps TLS checks
# on: when the download fails, a copy saved by hand from a browser is accepted if it matches this sha256 (the
# annexure as published on 10 August 2026).
LS_SHA256 = "e1a85c01c289781402011b12b7a22711036680489cae38366ef5c9c99c2b319d"
COLS = ["micro", "small", "medium", "total", "manufacturing", "services", "trading"]
YEAR_RE = re.compile(r"Detail on Udyam\s+for\s+(?:the\s+Year|FY)\s+(\d{4}-\d{2})", re.I)
STATE_NORMS = {norm(n) for _, _, n in STATES} | set(ALIASES)


def _is_state_prefix(s: str) -> bool:
    return bool(s) and any(k.startswith(s) for k in STATE_NORMS)


def parse_ls2479(text: str) -> list[dict]:
    """Rows {year, sl, state (abbr), district, micro, small, medium, total, manufacturing, services, trading}.

    Layout (pdftotext -layout): each table row is "Sl  [state fragment]  District  7 numbers"; long state and
    district names wrap onto the following lines, and a state's name may be spread over several rows ("Arunachal"
    on one row, "Pradesh" on the next) or split mid-word ("Lakshadwee" / "p"). District fragments on wrapped lines
    belong to the row above; state fragments accumulate until they spell a state, which then applies to the rows
    collected since it began.
    """
    rows, year = [], None
    cur_state, buf, pending = None, "", []
    dist_col = None
    last = None

    def take_state(frag: str):
        nonlocal cur_state, buf, pending
        f = norm(frag)
        if not f:
            return
        cand = buf + f
        if _is_state_prefix(cand):
            buf = cand
        elif _is_state_prefix(f):
            buf = f
        else:
            return
        row = state_row(buf) or (state_row(ALIASES[buf]) if buf in ALIASES else None)
        if row and not any(k != buf and k.startswith(buf) for k in STATE_NORMS):
            cur_state, buf = row[0], ""
            for r in pending:
                r["state"] = cur_state
            pending = []
        elif row:
            # a complete name that is also the start of a longer one (none today, but keep the rule safe)
            cur_state = row[0]

    for line in text.splitlines():
        m = YEAR_RE.search(line)
        if m:
            year, cur_state, buf, pending, last = m.group(1), None, "", [], None
            continue
        if not year or not line.strip() or "Total:-" in line or "TOTAL:-" in line or line.lstrip().startswith("Sl."):
            continue
        hit = split_trailing_numbers(line, len(COLS))
        lead = chunks(hit[0]) if hit else chunks(line)
        if hit and lead and lead[0][1].isdigit():
            sl = int(lead[0][1])
            text_chunks = lead[1:]
            if len(text_chunks) >= 2:
                state_frag, (dist_col, district) = text_chunks[0][1], (text_chunks[1][0], " ".join(t for _, t in text_chunks[1:]))
            elif len(text_chunks) == 1:
                state_frag, (dist_col, district) = None, text_chunks[0]
                # A state fragment only one space away from the district ("Andaman And Nikobars"): split off the
                # longest leading run of ≥ 2 words that starts a state name, keeping ≥ 1 word for the district.
                words = district.split()
                for k in range(len(words) - 1, 0, -1):
                    head = norm(" ".join(words[:k]))
                    if (k >= 2 and _is_state_prefix(head)) or (k == 1 and state_row(head) and len(head) > 4):
                        state_frag, district = " ".join(words[:k]), " ".join(words[k:])
                        dist_col += len(" ".join(words[:k])) + 1
                        break
            else:
                continue
            if state_frag:
                take_state(state_frag)
            rec = {"year": year, "sl": sl, "state": None, "district": district, **dict(zip(COLS, hit[1]))}
            if buf:  # a state name has started but is not complete yet
                pending.append(rec)
            else:
                rec["state"] = cur_state
            rows.append(rec)
            last = rec
        elif not hit and last is not None and dist_col is not None and lead:
            # a wrapped line: state fragments left of the district column, district fragments at or right of it
            for col, t in lead:
                if t.isdigit():
                    continue  # a page number that landed in the table's columns
                if col >= dist_col - 2:
                    last["district"] = f"{last['district']} {t}"
                else:
                    take_state(t)
                    if not buf and last["state"] is None:
                        last["state"] = cur_state
    for r in rows:
        r["district"] = re.sub(r"\s+", " ", re.sub(r"\s\d+$", "", r["district"])).strip()
    # The five tables list the same districts in the same order (same serial numbers), but a name can wrap mid-word
    # in one year ("Visakhapat nam"). Each serial gets one name: the spelling (letters only) most years agree on,
    # written as in the year with the fewest breaks.
    from collections import Counter, defaultdict
    by_sl = defaultdict(list)
    for r in rows:
        by_sl[(r["sl"], r["state"])].append(r["district"])
    for r in rows:
        names = by_sl[(r["sl"], r["state"])]
        best = Counter(norm(n) for n in names).most_common(1)[0][0]
        r["district"] = min((n for n in names if norm(n) == best), key=lambda n: (n.count(" "), n))
    return rows


class UdyamDistricts(Source):
    info = SourceInfo(
        id="udyam_districts",
        title="MSMEs registered on Udyam by district, size and activity, FY2021-22 to FY2025-26",
        publisher="Ministry of Micro, Small and Medium Enterprises (annexure to Lok Sabha Unstarred Question 2479, "
        "10 August 2026)",
        homepage="https://udyamregistration.gov.in/",
        license="Government of India (published in reply to a Parliament question)",
        description="Enterprises newly registered on Udyam in each district in each financial year, by size (micro, "
        "small, medium) and by activity (manufacturing, services, trading). Udyam registration is voluntary and "
        "self-declared, so a district's count measures registered enterprises, not all enterprises; it also reflects "
        "outreach campaigns. Registrations before April 2021 (the scheme's first nine months) are not in this table.",
        used_for=["Food yield (new registrations)", "Production yield (manufacturing MSMEs)",
                  "Science yield (services MSMEs)", "MSME lenses", "City and state panels", "City banners (MSME count)"],
    )

    def fetch(self, force=False):
        manual_note = "the server's TLS certificate does not match its host name; saved by hand from a browser"
        if (self.raw_dir / LS_FILE).exists() and not force:
            if LS_FILE not in fetch.read_manifest(self.id):
                fetch.register_manual(self.id, LS_URL, LS_FILE, LS_SHA256, manual_note)
            return
        try:
            self.download(LS_URL, LS_FILE, force=force, expect_binary=True)
        except (urllib.error.URLError, ssl.SSLError) as exc:
            print(f"      {exc}")
            fetch.register_manual(self.id, LS_URL, LS_FILE, LS_SHA256, manual_note)

    def process(self):
        rows = parse_ls2479(pdf_text(self.raw_dir / LS_FILE))
        years = sorted({r["year"] for r in rows})
        bad = [r for r in rows if r["state"] is None]
        mismatch = [r for r in rows if r["micro"] + r["small"] + r["medium"] != r["total"]]
        print(f"    {len(rows)} district-year rows, years {years}; {len(bad)} without a state; "
              f"{len(mismatch)} whose sizes do not add up to the total")
        if bad:
            raise RuntimeError(f"rows without a state, e.g. {bad[:3]}")
        return {"vintage": f"Udyam registrations FY{years[0]} to FY{years[-1]} (Lok Sabha USQ 2479)",
                "_files": [LS_FILE], "years": years, "columns": COLS, "rows": rows}


# --- the dashboard's state table --------------------------------------------------------------------------------

DASH_URL = "https://dashboard.msme.gov.in/Udyam_Statewise.aspx"


class _Tables(HTMLParser):
    """Every <table> as a list of rows of cell texts."""

    def __init__(self):
        super().__init__()
        self.tables, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self.tables:
            if self._row:
                self.tables[-1].append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def html_tables(html: str) -> list[list[list[str]]]:
    p = _Tables()
    p.feed(html)
    return p.tables


class UdyamStates(Source):
    info = SourceInfo(
        id="udyam_states",
        title="Udyam registrations by state (MSME Dashboard)",
        publisher="Ministry of Micro, Small and Medium Enterprises (MSME Dashboard, NIC)",
        homepage=DASH_URL,
        license="Government of India",
        description="Cumulative Udyam registrations in each state and union territory by size, and informal micro "
        "enterprises (IMEs) registered on the Udyam Assist Platform, as shown on the day the page was fetched.",
        used_for=["The national top bar", "State panels and leaderboards"],
    )

    # dashboard.msme.gov.in sends only its leaf certificate; its issuer, from the leaf's Authority Information Access:
    CA_URL = "http://secure.globalsign.com/cacert/gsgccr46ovtlsca2025.crt"

    def fetch(self, force=False):
        with fetch.with_intermediate(self.id, self.CA_URL, "tls/gsgccr46ovtlsca2025.crt"):
            self.download(DASH_URL, "Udyam_Statewise.html", force=force)

    def process(self):
        html = (self.raw_dir / "Udyam_Statewise.html").read_text(encoding="utf-8", errors="replace")
        best = max(html_tables(html), key=len)
        # Rows: Sl, State/UT, Micro, Small, Medium, Total Udyam, IMEs on Udyam Assist, Total (Indian digit grouping).
        states, total = {}, None
        for r in best:
            nums = [int(v.replace(",", "")) for v in r if v.replace(",", "").isdigit()]
            name = next((v for v in r if not v.replace(",", "").isdigit()), "")
            if len(nums) < 6 or not name:
                continue
            micro, small, medium, udyam, ime, grand = nums[-6:]
            out = {"micro": micro, "small": small, "medium": medium, "udyam": udyam, "ime": ime, "total": grand}
            if "total" in name.lower():
                total = out
                continue
            row = state_row(name)
            if row is None:
                print(f"      ! unmatched state {name!r}")
                continue
            states[row[0]] = out
        print(f"    {len(states)} states; India: {total}")
        if len(states) < 34 or total is None:
            raise RuntimeError("dashboard table not recognised")
        return {"vintage": "MSME Dashboard (Udyam), as fetched", "_files": ["Udyam_Statewise.html"],
                "columns": ["micro", "small", "medium", "udyam", "ime", "total"], "states": states, "national": total}
