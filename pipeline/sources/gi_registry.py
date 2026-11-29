"""Geographical Indications registered in India (GI Registry, IP India).

India fork. A GI protects a product made in a place by its producers: Kanchipuram silk, Moradabad metal craft,
Channapatna toys. Most handicraft, manufactured and foodstuff GIs are made by artisan micro enterprises. The registry
publishes the list of registered GIs with their goods class and state as a PDF.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ._pdf import pdf_text
from .india_boundaries import state_row

URL = "https://ipindia.gov.in/storage/uploads/docs-operator/d15963f9-69c6-4e66-8f8f-3004991c6db8.pdf"
FILE = "gi_registered_2026-10-31.pdf"
GOODS = ("Agricultural", "Handicraft", "Manufactured", "Food Stuff", "Natural", "Textile")
# Sl, application number(s) ("381 & 413"), name, status, filing date (dots or dashes, sometimes mistyped or blank),
# goods class, state.
ROW = re.compile(r"^\s*(\d{1,4})\s+(\d{1,5}(?:\s*[,&]\s*\d{1,5})*)\s+(.*?)\s+(Registered)\s+([\d.\-/ ]{0,14}?)\s*("
                 + "|".join(GOODS) + r")\s+(.+?)\s*$", re.I)
NOISE = re.compile(r"Registered|\d{2}[.\-]\d{2}[.\-]\d{4}| India$")


def parse_gi(text: str) -> list[dict]:
    """Rows of the registered-GI table. A long GI name wraps onto the lines above and below its row (vertically
    centred): a row whose own name cell is empty takes the wrapped lines around it."""
    lines = text.split("\n")
    rows, by_line = [], {}
    for k, line in enumerate(lines):
        m = ROW.match(line.replace("\f", ""))
        if m:
            r = {"sl": int(m.group(1)), "app": m.group(2).replace(" ", ""), "name": m.group(3).strip(),
                 "goods": next(g for g in GOODS if g.lower() == m.group(6).lower()), "state": m.group(7).strip(),
                 "filed": m.group(5).strip() or None, "_k": k}
            rows.append(r)
            by_line[k] = r
    idx = sorted(by_line)
    for k, line in enumerate(lines):
        s = line.replace("\f", "").strip()
        if k in by_line or not s or s.startswith(("Sl.No", "Details of GI")) or s.isdigit() or NOISE.search(s):
            continue  # also the multi-state GIs ("(Kerala & Tamilnadu) India"), which no single district holds
        prev = max((i for i in idx if i < k), default=None)
        nxt = min((i for i in idx if i > k), default=None)
        if prev is None and nxt is None:
            continue
        cands = [i for i in (prev, nxt) if i is not None]
        empty = [i for i in cands if not by_line[i]["name"] or by_line[i].get("_wrap")]
        target = min(empty or cands, key=lambda i: abs(i - k))
        r = by_line[target]
        r["_wrap"] = True
        r["name"] = (f"{s} {r['name']}" if target > k else f"{r['name']} {s}").strip()
    for r in rows:
        r.pop("_k")
        r.pop("_wrap", None)
        r["name"] = re.sub(r"\s+", " ", r["name"]).strip()
    return [r for r in rows if len(r["name"]) <= 90 and not NOISE.search(r["name"])]


class GiRegistry(Source):
    info = SourceInfo(
        id="gi_registry",
        title="Registered Geographical Indications",
        publisher="Geographical Indications Registry, Office of the Controller General of Patents, Designs and "
        "Trade Marks (IP India)",
        homepage="https://ipindia.gov.in/",
        license="Government of India",
        description="Every Geographical Indication registered in India (as on 31 October 2026): the product's name, "
        "goods class (handicraft, manufactured, foodstuff, agricultural, natural) and state. Handicraft, manufactured "
        "and foodstuff GIs, made by artisans and small producers, are mapped to the district their name places them "
        "in.",
        used_for=["GI products on the map (luxury resources)", "Clusters & crafts advisor"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        rows = parse_gi(pdf_text(self.raw_dir / FILE))
        for r in rows:
            name = re.sub(r"\((UT|U\.T\.)\)", "", r["state"]).strip()
            st = state_row(name) or state_row(name.split(",")[0])
            r["abbr"] = st[0] if st else None  # None: a GI shared by several states ("… India")
        # A product's logo is registered as its own GI ("Mysore Silk (Logo)"): one product, so the logo entry is
        # dropped when the product itself is registered, and otherwise kept under the product's name.
        logo = re.compile(r"\s*\(\s*logo\s*\)\s*", re.I)
        names = {(r["abbr"], r["name"].lower()) for r in rows if not logo.search(r["name"])}
        out = []
        for r in rows:
            if logo.search(r["name"]):
                base = logo.sub(" ", r["name"]).strip()
                if (r["abbr"], base.lower()) in names:
                    continue
                r["name"] = base
                names.add((r["abbr"], base.lower()))
            out.append(r)
        print(f"    {len(rows) - len(out)} logo registrations folded into their products")
        rows = out
        bad = [r["sl"] for r in rows if not r["abbr"]]
        print(f"    {len(rows)} registered GIs; {len(bad)} with a state outside the 36 (multi-state or foreign) "
              f"{bad[:8]}")
        return {"vintage": "Registered GIs as on 31 October 2026", "_files": [FILE], "gis": rows}
