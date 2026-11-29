"""SFURTI: traditional-industry clusters funded by the Ministry of MSME.

India fork. SFURTI (Scheme of Fund for Regeneration of Traditional Industries) builds common facilities for clusters
of artisans in khadi, coir, handicrafts, handloom, agro and food processing, bamboo, honey and more. The scheme's
public dashboard lists every approved cluster with its sector, implementing agency, state, district, number of
artisans, project cost and government grant, and whether it is functional.
"""

from __future__ import annotations

from ..core import fetch
from ..core.source import Source, SourceInfo
from .india_boundaries import state_row
from .udyam import html_tables

URL = "https://sfurti.msme.gov.in/SFURTI/Reports/DPR.aspx"
FILE = "sfurti_DPR.html"


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


class Sfurti(Source):
    info = SourceInfo(
        id="sfurti",
        title="SFURTI traditional-industry clusters",
        publisher="Ministry of Micro, Small and Medium Enterprises (SFURTI dashboard)",
        homepage="https://sfurti.msme.gov.in/",
        license="Government of India",
        description="Every cluster approved under SFURTI (Scheme of Fund for Regeneration of Traditional Industries): "
        "name, sector (khadi, coir, handicraft, textile, agro and food processing …), district, number of artisans, "
        "project cost and government assistance (₹ lakh), year and status.",
        used_for=["Clusters on the map (resources)", "Clusters & crafts advisor", "City View: clusters"],
    )

    CA_URL = "http://secure.globalsign.com/cacert/gsgccr46ovtlsca2025.crt"

    def fetch(self, force=False):
        with fetch.with_intermediate(self.id, self.CA_URL, "tls/gsgccr46ovtlsca2025.crt"):
            self.download(URL, FILE, force=force)

    def process(self):
        tables = html_tables((self.raw_dir / FILE).read_text(encoding="utf-8", errors="replace"))
        best = max(tables, key=len)
        head = [h.lower() for h in best[0]]
        col = lambda word: next(i for i, h in enumerate(head) if word in h)  # noqa: E731
        ci = {k: col(w) for k, w in [("name", "name of cluster"), ("sector", "sector"), ("agency", "implementing"),
                                      ("state", "state"), ("district", "district"), ("artisans", "artisans"),
                                      ("cost", "project cost"), ("grant", "goi"), ("year", "financial year"),
                                      ("status", "status")]}
        out, unmatched = [], set()
        for r in best[1:]:
            if len(r) < len(head):
                continue
            row = state_row(r[ci["state"]])
            if row is None:
                unmatched.add(r[ci["state"]])
                continue
            out.append({"name": r[ci["name"]].strip(), "sector": r[ci["sector"]].strip() or None,
                        "agency": r[ci["agency"]].strip() or None, "state": row[0],
                        "district": r[ci["district"]].strip().title(), "artisans": _num(r[ci["artisans"]]),
                        "cost_inr": (_num(r[ci["cost"]]) or 0) * 1e5 or None, "grant_inr": (_num(r[ci["grant"]]) or 0) * 1e5 or None,
                        "year": r[ci["year"]].strip() or None, "status": r[ci["status"]].strip() or None})
        print(f"    {len(out)} clusters ({sum(1 for c in out if (c['status'] or '').lower() == 'functional')} functional), "
              f"{sum(c['artisans'] or 0 for c in out):,.0f} artisans; unmatched states {sorted(unmatched)}")
        return {"vintage": "SFURTI approved clusters, as fetched", "_files": [FILE], "clusters": out}
