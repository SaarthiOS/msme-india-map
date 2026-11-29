"""Text and number formatting for the crawlable pages: Indian digit grouping (12,34,567), lakh and crore, shares,
ratios, dates, slugs and HTML escaping. Prose uses curly apostrophes (’)."""

from __future__ import annotations

import html
import re
import unicodedata
from datetime import date

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def curly(s: str) -> str:
    """Straight apostrophes in names from the data ("Makers' share", "Women's Cluster") as curly ones."""
    return re.sub(r"(?<=\w)'(?=\w|\s|$|[,.;:)])", "’", s)


def esc(s) -> str:
    """HTML-escape; prose (not URLs) gets curly apostrophes."""
    s = str(s)
    return html.escape(s if s.startswith(("http://", "https://")) else curly(s), quote=True)


def group(n) -> str:
    """Indian digit grouping: 1234567 → 12,34,567."""
    v = int(round(n))
    s = str(abs(v))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if v < 0 else "") + s


def _trim(x: float, d: int) -> str:
    return f"{x:.{d}f}"


def words(n, d: int = 2) -> str:
    """4,47,13,357 → "4.47 crore"; 2,64,166 → "2.64 lakh"; smaller numbers grouped in full."""
    a = abs(n)
    if a >= 1e7:
        return f"{_trim(n / 1e7, d)} crore"
    if a >= 1e5:
        return f"{_trim(n / 1e5, d)} lakh"
    return group(n)


def short(n) -> str:
    """For titles: 2.6 lakh, 4.5 crore, 81,654."""
    return words(n, 1)


def rupees(n) -> str:
    return "₹" + words(n)


def pct(x, d: int = 1) -> str:
    return f"{x * 100:.{d}f}%"


def ratio(x) -> str:
    return f"{x:.2f}×"


def ordinal(n: int) -> str:
    n = int(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def possessive(name: str) -> str:
    return f"{name}’" if name.endswith("s") else f"{name}’s"


def day(iso: str) -> str:
    """"2026-11-28T18:07:13+00:00" or "2026-11-28" → "28 November 2026"."""
    d = date.fromisoformat(str(iso)[:10])
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = s.replace("&", " and ").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def join_list(items: list[str], conj: str = "and") -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    if len(items) == 2:
        return f"{items[0]} {conj} {items[1]}"
    return ", ".join(items[:-1]) + f" {conj} {items[-1]}"


def fy(key: str) -> str:
    """"2025-26" → "FY2025-26"."""
    return f"FY{key}"


def clip(s: str, limit: int) -> str:
    """Cut prose at a word boundary so it fits `limit` characters (used only as a last resort)."""
    if len(s) <= limit:
        return s
    cut = s[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9₹][\w’'.,%×₹-]*", text))


def nobreak(markup: str) -> str:
    """Keep "FY2025-26" on one line in already-escaped prose."""
    return re.sub(r"FY\d{4}-\d{2}", lambda m: f'<span class="nw">{m.group(0)}</span>', markup)


def strip_tags(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", markup)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))
