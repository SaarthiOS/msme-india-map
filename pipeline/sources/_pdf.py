"""PDF tables as text, via poppler's `pdftotext -layout` (the one non-Python tool the pipeline uses).

Not a source itself (no Source subclass), so the registry ignores it. Indian ministries publish most MSME tables only
as PDFs (Parliament answers, ODOP lists, NSO district reports). `pdftotext -layout` keeps each table row on one text
line with its columns spaced out, which the sources then parse. The text is cached next to the PDF (`<name>.txt`); the
PDF itself stays the cited raw file, with its URL and sha256 in the manifest.

Install poppler if `pdftotext` is missing: `brew install poppler` (macOS) or `apt install poppler-utils` (Debian).
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

NUM = re.compile(r"^(?:-|–|\d[\d,]*(?:\.\d+)?)$")


def pdf_text(pdf: Path) -> str:
    """The PDF's text with its layout kept (cached as <pdf>.txt; regenerated if the PDF is newer)."""
    pdf = Path(pdf)
    txt = pdf.with_suffix(".txt")
    if not txt.exists() or txt.stat().st_mtime < pdf.stat().st_mtime:
        exe = shutil.which("pdftotext")
        if exe is None:
            raise RuntimeError("pdftotext (poppler) is needed to read PDF tables: brew install poppler")
        subprocess.run([exe, "-layout", "-enc", "UTF-8", str(pdf), str(txt)], check=True)
    return txt.read_text(encoding="utf-8", errors="replace")


def chunks(line: str) -> list[tuple[int, str]]:
    """(start column, text) of each run of text separated by 2+ spaces."""
    return [(m.start(), m.group().strip()) for m in re.finditer(r"\S+(?: \S+)*", line)]


def to_num(tok: str):
    """'12,34,567' → 1234567; '-' or '–' (nil in Indian tables) → 0; anything else → None."""
    tok = tok.strip()
    if tok in ("-", "–"):
        return 0
    try:
        v = float(tok.replace(",", ""))
    except ValueError:
        return None
    return int(v) if v.is_integer() else v


def split_trailing_numbers(line: str, n: int) -> tuple[str, list] | None:
    """(text before, values) when the line ends with exactly ≥ n numeric tokens (the last n are returned)."""
    toks = line.split()
    if len(toks) < n or not all(NUM.match(t) for t in toks[-n:]):
        return None
    # cut the line just before the n-th token from the end
    pos = len(line)
    for t in reversed(toks[-n:]):
        pos = line.rindex(t, 0, pos)
    return line[:pos], [to_num(t) for t in toks[-n:]]
