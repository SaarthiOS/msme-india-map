"""MSE-CDP: common facility centres (CFCs) built for MSME clusters under the Cluster Development Programme.

India fork, manufacturing depth. The Ministry of MSME's Micro & Small Enterprises Cluster Development Programme funds
common facility centres (testing labs, tool rooms, design centres, shared machinery) for clusters of small firms:
foundries, brassware, rice mills, garments, printing … DC-MSME publishes the completed and ongoing CFCs (state,
cluster name with its product and town, district) as two PDFs.
"""

from __future__ import annotations

import re

from ..core import fetch
from ..core.source import Source, SourceInfo
from ._pdf import pdf_text
from .india_boundaries import state_row

BASE = "https://dcmsme.gov.in/schemes/"
FILES = {"completed": "Completed%20CFC%20under%20MSE-CDP22032024.pdf", "ongoing": "On-going%20CFC%20under%20MSE-CDP22032024.pdf"}
STATE_ALIAS = {"j&k": "Jammu and Kashmir", "jk": "Jammu and Kashmir", "a&n islands": "Andaman and Nicobar Islands"}
ROW = re.compile(r"^\s*(\d{1,3})\.\s+(\S.*)$")


def parse_cfc(text: str) -> list[dict]:
    """Rows {sl, state, cluster, district} of a CFC table. Long names wrap onto the next line(s); a wrapped piece
    belongs to the cluster or the district column by where it starts (the header gives the column positions)."""
    rows, cl_col, di_col = [], None, None
    for line in text.split("\n"):
        line = line.replace("\f", "")
        if "Name of the Cluster" in line and "District" in line:
            cl_col, di_col = line.index("Name of the Cluster"), line.index("Name of District")
            continue
        if cl_col is None or not line.strip() or line.strip() in ("****",) or "Updated:" in line or "Common Facility" in line:
            continue
        m = ROW.match(line)
        parts = [(mm.start(), mm.group()) for mm in re.finditer(r"\S+(?: \S+)*", line)]
        if m:
            cells = [p for p in parts if p[0] > m.start(2) - 1]
            state = next((t for s, t in cells if s < cl_col - 2), "")
            cluster = " ".join(t for s, t in cells if cl_col - 2 <= s < di_col - 3)
            district = " ".join(t for s, t in cells if s >= di_col - 3)
            if not cluster and len(cells) >= 3:  # columns shifted on this page
                state, cluster, district = cells[0][1], cells[1][1], " ".join(t for _, t in cells[2:])
            rows.append({"sl": int(m.group(1)), "state": state, "cluster": cluster, "district": district})
        elif rows:
            for s, t in parts:
                key = "district" if s >= di_col - 3 else "cluster"
                rows[-1][key] = f"{rows[-1][key]} {t}".strip()
    return rows


class MseCdp(Source):
    info = SourceInfo(
        id="mse_cdp",
        title="MSE-CDP common facility centres (completed and ongoing)",
        publisher="Office of the Development Commissioner (MSME), Ministry of MSME",
        homepage="https://dcmsme.gov.in/CLCS_TUS_Scheme/Cluster-Development-Programme/progress-glance.aspx",
        license="Government of India",
        description="Common facility centres built (or being built) for clusters of micro and small enterprises under "
        "the MSE Cluster Development Programme: state, cluster (product and town) and district, as on 20 March 2024.",
        used_for=["Cluster facility centres on the map (resources)", "Manufacturing advisor"],
    )

    # dcmsme.gov.in sends only its leaf certificate, from Let's Encrypt's 2025 hierarchy (YR1 under "ISRG Root YR").
    # Python's bundled CA file does not have that root yet (the macOS trust store does), so the two PDFs are fetched
    # by script when possible and otherwise accepted as saved by hand (curl with full verification against the
    # system trust store), pinned by sha256. TLS checks are never relaxed.
    SHA256 = {"completed": "8203cd87f22e78ee139121c2501d037279dddb3d683ff54ee78e46ec860bd2aa",
              "ongoing": "a5800c86525910fbb8c403662c5b30b7a14d4e0793121e50cc85bf86cafec6c8"}

    def fetch(self, force=False):
        manifest = fetch.read_manifest(self.id)
        for key, name in FILES.items():
            rel = f"{key}.pdf"
            if not force and (self.raw_dir / rel).exists() and rel not in manifest:
                fetch.register_manual(self.id, BASE + name, rel, self.SHA256[key],
                                      "Python's CA bundle lacks ISRG Root YR; saved with curl, verified against the "
                                      "system trust store")
                continue
            try:
                self.download(BASE + name, f"{key}.pdf", force=force, expect_binary=True)
            except Exception as e:  # noqa: BLE001 - certificate not verifiable with Python's CA file
                print(f"      {key}: {e.__class__.__name__}; using the copy saved by hand")
                fetch.register_manual(self.id, BASE + name, f"{key}.pdf", self.SHA256[key],
                                      "Python's CA bundle lacks ISRG Root YR; saved with curl, verified against the "
                                      "system trust store")

    def process(self):
        out, bad = [], []
        for status in FILES:
            for r in parse_cfc(pdf_text(self.raw_dir / f"{status}.pdf")):
                name = STATE_ALIAS.get(r["state"].lower().strip(), r["state"])
                st = state_row(name)
                if not st:
                    bad.append(r["state"])
                    continue
                cluster = re.sub(r"\s+", " ", r["cluster"]).strip(" ,")
                district = re.sub(r"\s+", " ", r["district"]).strip(" ,")
                out.append({"status": status, "state": st[0], "cluster": cluster, "district": district})
        print(f"    {len(out)} CFCs ({sum(r['status'] == 'completed' for r in out)} completed); unknown states {sorted(set(bad))}")
        return {"vintage": "MSE-CDP CFC lists, updated 20 March 2024", "_files": [f"{k}.pdf" for k in FILES], "cfcs": out}
