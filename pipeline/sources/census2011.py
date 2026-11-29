"""Census of India 2011, Primary Census Abstract (PCA) by district.

India fork (stands in for usaciv's ACS). The PCA is the last complete headcount of India: population, literacy,
scheduled castes and tribes, and workers by category (cultivators, agricultural labourers, household-industry
workers, other workers; main and marginal). District codes are Census 2011 (MDDS) codes, the same codes that the
DataMeet 2011 district outlines carry, so each figure is spread over the map through the outline it was counted in.
"""

from __future__ import annotations

from ..core.source import Source, SourceInfo
from ._resource_util import xlsx_rows
from .india_boundaries import state_row

PCA_DISTRICT = "https://censusindia.gov.in/nada/index.php/catalog/6191/download/9268/DDW_PCA0000_2011_Indiastatedist.xlsx"
FILE = "DDW_PCA0000_2011_Indiastatedist.xlsx"

# PCA columns kept (persons). Workers = main + marginal of each category.
# India × MSME: only what MSME measures need. Population is the denominator of the per-1,000 rates; household-industry
# workers (artisans in household enterprises, and the women among them) are the Culture yield.
COLS = ["TOT_P", "TOT_WORK_P", "MAIN_HH_P", "MARG_HH_P", "MAIN_HH_F", "MARG_HH_F"]


def _int(v: str):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


class Census2011(Source):
    info = SourceInfo(
        id="census2011",
        title="Census of India 2011, Primary Census Abstract (districts)",
        publisher="Office of the Registrar General & Census Commissioner, India",
        homepage="https://censusindia.gov.in/census.website/data/census-tables",
        license="Government of India open data (Census of India)",
        description="Population and household-industry workers (weavers, potters and other artisans working at home "
        "with family labour, main + marginal) for India, its states and its 640 districts as counted on 1 March 2011, "
        "the latest census. Population is used only as the denominator of per-1,000 MSME rates.",
        used_for=["Culture yield (household-industry artisans)", "Artisans lens", "Per-1,000 MSME rates (denominator)"],
    )

    def fetch(self, force=False):
        self.download(PCA_DISTRICT, FILE, force=force, expect_binary=True)

    def process(self):
        header, nation, states, districts = None, None, {}, {}
        for row in xlsx_rows(self.raw_dir / FILE):
            if header is None:
                if row.get("K") == "TOT_P":
                    header = {v: k for k, v in row.items()}
                continue
            if row.get(header["TRU"]) != "Total":
                continue
            rec = {c: _int(row.get(header[c])) for c in COLS}
            level, name = row.get(header["Level"]), row.get(header["Name"])
            st, dt = row.get(header["State"]), row.get(header["District"])
            if level == "India":
                nation = rec
            elif level == "STATE":
                states[st] = {"name": name, **rec}
            elif level == "DISTRICT":
                districts[dt] = {"name": name, "state_code": st, **rec}
        if nation is None or len(districts) < 600:
            raise RuntimeError(f"PCA: national row {'found' if nation else 'missing'}, {len(districts)} districts")
        # Map Census 2011 state codes to today's state rows (Telangana, Ladakh did not exist in 2011: their districts
        # are filed under Andhra Pradesh and Jammu & Kashmir, which is how the 2011 outlines are drawn too).
        for code, s in states.items():
            row = state_row(s["name"])
            s["abbr"] = row[0] if row else None
        print(f"    India {nation['TOT_P']:,}; {len(states)} states; {len(districts)} districts")
        return {"vintage": "Census of India 2011, PCA", "_files": [FILE], "nation": nation, "states": states,
                "districts": districts}
