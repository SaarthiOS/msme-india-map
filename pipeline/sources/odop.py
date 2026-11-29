"""One District One Product (ODOP): the products chosen for every district.

India fork. ODOP (DPIIT and Invest India, with the states) names, for each district, the products it is known for
and promotes: a brassware town, a carpet belt, a mango district. The V33 list (31 December 2025) has 1,243 products
for 773 districts, each with a category (Primary = the district's flagship; then Secondary, Tertiary, Others) and a
sector (Agriculture, Food Processing, Handicraft, Handloom, Textile, Manufacturing, Marine, Dairy, Others).
"""

from __future__ import annotations

import re
from collections import Counter

from ..core.source import Source, SourceInfo
from ._pdf import pdf_text
from .india_boundaries import STATES, norm, state_row

URL = "https://static.investindia.gov.in/s3fs-public/2026-02/odop_product_list.pdf"
FILE = "odop_product_list_V33_2025-12-31.pdf"
CATEGORIES = ("Primary", "Secondary", "Tertiary", "Others")
SECTORS = ("Food Processing", "Agriculture", "Handicraft", "Handloom", "Textile", "Manufacturing", "Marine", "Dairy",
           "Tourism", "Others")
# The Dadra & Nagar Haveli and Daman & Diu rows carry their (long) state name on wrapped lines only.
DISTRICT_STATE = {"dadranagarhaveli": "DH", "dadraandnagarhaveli": "DH", "daman": "DH", "diu": "DH"}
ROW = re.compile(r"^\s*(\d{1,4})\s+(.*?)\s{2,}(" + "|".join(CATEGORIES) + r")\s{2,}(" + "|".join(SECTORS) + r")\s*$")
STATE_SPELLINGS = sorted({n for _, _, n in STATES} | {"Andaman & Nicobar Islands", "Jammu & Kashmir",
                         "Dadra and Nagar Haveli and Daman and Diu", "The Dadra And Nagar Haveli And Daman And Diu",
                         "Dadra & Nagar Haveli and Daman & Diu", "NCT of Delhi"}, key=len, reverse=True)


def _split_state(text: str):
    """(state abbr, rest) for text that starts with a state's name, or (None, text)."""
    for name in STATE_SPELLINGS:
        if text.lower().startswith(name.lower() + " ") or text.lower() == name.lower():
            row = state_row(name)
            return (row[0] if row else None), text[len(name):].strip()
    return None, text


def parse_odop(text: str) -> list[dict]:
    """[{sl, state, district, product, category, sector}] from `pdftotext -layout` text of the ODOP list.

    A row is "Sl  State  District  Product  Category  Sector". Long district and product names wrap onto the lines
    above and below their row (vertically centred), and a district shared by several rows may be printed only in a
    wrapped cell. Columns decide where text belongs: text starting left of the product column is district text.
    The layout shifts from page to page, so the product column is re-learnt from each row that shows both cells.
    """
    lines = text.split("\n")  # not splitlines(): it would also split on the form feeds that mark pages
    # The product column of each page (pdftotext starts a page with a form feed): the most common start column of
    # the product cell among rows that show both district and product.
    page_of, page, parsed = [], 0, {}
    for k, line in enumerate(lines):
        page += line.count("\f")
        page_of.append(page)
        m = ROW.match(line.replace("\f", ""))
        if m:
            state, rest = _split_state(m.group(2).strip())
            rest_col = line.replace("\f", "").index(rest, m.start(2)) if rest else m.start(2)
            parsed[k] = (m, state, [(rest_col + mm.start(), mm.group()) for mm in re.finditer(r"\S+(?: \S+)*", rest)])
    page_pcol = {}
    for k, (_, _, parts) in parsed.items():
        if len(parts) >= 2:
            page_pcol.setdefault(page_of[k], Counter())[parts[1][0]] += 1
    page_pcol = {pg: c.most_common(1)[0][0] for pg, c in page_pcol.items()}
    rows, by_line, last_district = [], {}, None
    for k, (m, state, parts) in parsed.items():
        line = lines[k].replace("\f", "")
        pcol = page_pcol.get(page_of[k])
        district, product, pc = "", "", pcol
        if len(parts) >= 2:
            district, product = parts[0][1], " ".join(t for _, t in parts[1:])
        elif len(parts) == 1:
            col, t = parts[0]
            if pcol is not None and abs(col - pcol) <= 6:
                product = t  # the district cell is empty on this line (it is printed in wrapped lines)
            elif pcol is not None and col < pcol - 2 and col + len(t) > pcol + 1:
                # district and product only one space apart: split at the word nearest the product column
                cut = min((mm.start() for mm in re.finditer(r"(?<= )\S", t)), key=lambda i: abs(col + i - pcol), default=None)
                district, product = (t[:cut].strip(), t[cut:].strip()) if cut else (t, "")
            else:
                district = t
        r = {"sl": int(m.group(1)), "state": state, "district": district, "product": product,
             "category": m.group(3), "sector": m.group(4), "_line": k, "_pcol": pc,
             "_empty_p": not product, "_empty_d": not district}
        r["state"] = r["state"] or DISTRICT_STATE.get(norm(district))
        rows.append(r)
        by_line[k] = r
        if district:
            last_district = district
    hit_idx = sorted(by_line)
    header = next((k for k, l in enumerate(lines) if "S. No." in l), 0)  # the summary tables above are not rows
    for k, line in enumerate(lines):
        if k <= header or k in by_line or not line.strip():
            continue
        s = line.strip()
        if re.search(r"ODOP Product List|S\. No\.|Summary|Grand Total|Total Districts|Awaiting", s) or s.isdigit():
            continue
        prev = max((i for i in hit_idx if i < k), default=None)
        nxt = min((i for i in hit_idx if i > k), default=None)
        if prev is None and nxt is None:
            continue
        col = len(line) - len(line.lstrip())
        def wants(i):  # does row i have an empty cell this fragment can fill?
            r = by_line[i]
            is_district = r["_pcol"] is not None and col < r["_pcol"] - 2
            return r["_empty_d"] if is_district else r["_empty_p"]
        if prev is None or nxt is None:
            target = nxt if prev is None else prev
        elif nxt - k != k - prev:
            target = nxt if nxt - k < k - prev else prev
        else:  # equidistant: a row with an empty cell is vertically centred on its wrapped text
            target = prev if wants(prev) or not wants(nxt) else nxt
        r = by_line[target]
        if re.fullmatch(r"(The\s+)?(Dadra\s*(&|and)\s*Nagar\s*Haveli(\s*(&|and))?|Daman\s*(&|and)\s*Diu)", s, re.I):
            continue  # a wrapped piece of the state name "Dadra & Nagar Haveli and Daman & Diu"
        key = "district" if r["_pcol"] is not None and col < r["_pcol"] - 2 else "product"
        r[key] = (f"{s} {r[key]}" if target > k else f"{r[key]} {s}").strip()
    for r in rows:
        for x in ("_line", "_pcol", "_empty_p", "_empty_d"):
            r.pop(x)
        r["product"] = re.sub(r"\s+", " ", r["product"]).strip()
        r["district"] = re.sub(r"\s+", " ", r["district"]).strip()
        if r["state"] == "DH":  # strip that state name's wrapped pieces
            r["product"] = re.sub(r"\s*(The\s+)?(Dadra\s*(and|&)\s*Nagar\s*Haveli\s*(and|&)\s*)?Daman\s*(and|&)\s*Diu\s*$",
                                  "", r["product"], flags=re.I).strip() or r["product"]
    # a district cell printed once for several rows: an empty district takes the nearest named row's in the state
    for k, r in enumerate(rows):
        if not r["district"]:
            near = [x for x in rows[max(0, k - 3):k + 4] if x["district"] and x["state"] == r["state"]]
            if near:
                r["district"] = min(near, key=lambda x: abs(x["sl"] - r["sl"]))["district"]
    return rows


class Odop(Source):
    info = SourceInfo(
        id="odop",
        title="One District One Product (ODOP) list, V33",
        publisher="Department for Promotion of Industry and Internal Trade (DPIIT) and Invest India",
        homepage="https://www.investindia.gov.in/one-district-one-product",
        license="Government of India",
        description="The products each district is known for and that the ODOP initiative promotes (V33, 31 December "
        "2025): 1,243 products for 773 districts, each with a category (Primary is the district's flagship) and a "
        "sector (agriculture, food processing, handicraft, handloom, textile, manufacturing, marine, dairy).",
        used_for=["City specialisations (districts) and city-type badges", "City View: district products"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        rows = parse_odop(pdf_text(self.raw_dir / FILE))
        no_state = [r for r in rows if not r["state"]]
        districts = {(r["state"], norm(r["district"])) for r in rows}
        print(f"    {len(rows)} products in {len(districts)} districts; {len(no_state)} rows without a state "
              f"{[r['sl'] for r in no_state[:8]]}")
        if len(rows) < 1150:
            raise RuntimeError(f"ODOP: only {len(rows)} rows parsed")
        return {"vintage": "ODOP V33, 31 December 2025", "_files": [FILE], "rows": rows}
