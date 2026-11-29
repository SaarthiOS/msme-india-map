"""Census of India 2011, table B-18: workers by industry (NIC-2008 division, group and class) in every district.

India fork, manufacturing depth. B-18 counts main and marginal workers other than cultivators and agricultural
labourers, by sex and by NIC-2008 section, division (2-digit), group (3-digit) and class (4-digit), for India, each
state and each 2011 district. It is the closest Indian equivalent of usaciv's BLS QCEW industry counts, and the only
public district table of manufacturing by sub-sector. Only manufacturing (divisions 10-33) is kept.

It counts **all** manufacturing workers where they live in 2011: those in large factories as well as in MSMEs and
household industry. The map labels it so.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from ._resource_util import download_checked, xlsx_rows

NADA = "https://censusindia.gov.in/nada/index.php/catalog"
FIRST, STATES = 43235, 35  # catalog ids of PC11_B18-01 … PC11_B18-35 (state code = id − 43234)
MFG = {f"{d:02d}" for d in range(10, 34)}
# Columns (xlsx letters): B state, C district, D area name, E division, F group, G class, H NIC name,
# I/J/K main workers persons/males/females, R/S/T marginal workers persons/males/females.


def _n(v: str) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def parse_b18(path) -> tuple[dict, dict]:
    """({district code: {"div": {d: [workers, women]}, "grp": {g: workers}, "cls": {c: workers}}}, {nic: name})."""
    out, names = {}, {}
    for row in xlsx_rows(path):
        div, grp, cls = row.get("E", ""), row.get("F", ""), row.get("G", "")
        if div not in MFG or not re.fullmatch(r"\d{3}", row.get("C", "")):
            continue
        dist = row["C"]
        if dist == "000":
            continue  # the state's own rows
        workers = _n(row.get("I")) + _n(row.get("R"))
        women = _n(row.get("K")) + _n(row.get("T"))
        rec = out.setdefault(dist, {"div": {}, "grp": {}, "cls": {}})
        name = (row.get("H") or "").strip()
        if grp in ("", "000") and cls in ("", "0000"):
            rec["div"][div] = [workers, women]
            names.setdefault(div, name)
        elif cls in ("", "0000"):
            rec["grp"][grp] = workers
            names.setdefault(grp, name)
        else:
            rec["cls"][cls] = workers
            names.setdefault(cls, name)
    return out, names


class Census2011B18(Source):
    info = SourceInfo(
        id="census2011_b18",
        title="Census of India 2011, B-18: workers by industry (NIC-2008) in each district",
        publisher="Office of the Registrar General & Census Commissioner, India",
        homepage="https://censusindia.gov.in/nada/index.php/catalog/43234",
        license="Government of India",
        description="Main and marginal workers (other than cultivators and agricultural labourers) by NIC-2008 "
        "division, group and class, by sex, for every 2011 district: 35 state tables. Only manufacturing (divisions "
        "10-33) is used. It counts all manufacturing workers, in MSMEs and large factories alike, where they lived in "
        "2011, carried over to today's districts by area.",
        used_for=["Manufacturing specialisations (city districts)", "Makers by industry (lenses, panels, City View)"],
    )

    def _file(self, k):
        return f"B18_{k:02d}.xlsx"

    def fetch(self, force=False):
        link = re.compile(r'title="[^"]*\.xlsx"\s+href="(https://censusindia\.gov\.in/nada/index\.php/catalog/\d+/download/\d+)"', re.I)
        for k in range(1, STATES + 1):
            cid = FIRST + k - 1
            page = self.download(f"{NADA}/{cid}/related-materials", f"pages/{cid}.html", force=force)
            m = link.search(page.read_text(encoding="utf-8", errors="replace"))
            if not m:
                print(f"      no xlsx link for catalog {cid}")
                continue
            download_checked(self, m.group(1), self._file(k), force=force, magic=b"PK", binary=True, skip_errors=True)

    def process(self):
        districts, names, files = {}, {}, []
        for k in range(1, STATES + 1):
            p = self.raw_dir / self._file(k)
            if not p.exists():
                print(f"    ! state {k:02d}: no file")
                continue
            files.append(self._file(k))
            d, n = parse_b18(p)
            for code, rec in d.items():
                districts[code] = {**rec, "state_code": f"{k:02d}"}
            for key, v in n.items():
                names.setdefault(key, v)
        tot = sum(w for r in districts.values() for w, _ in r["div"].values())
        print(f"    {len(districts)} districts; {tot:,} manufacturing workers; {sum(len(k) == 4 for k in names)} classes named")
        return {"vintage": "Census of India 2011, table B-18", "_files": files, "districts": districts, "names": names}
