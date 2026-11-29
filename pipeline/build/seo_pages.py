"""`pipeline check` lines for the crawlable pages (pipeline/seo): present, listed in the sitemap, and up to date with
web/data. A helper, not a builder: the pages are written by `python -m pipeline seo`, which runs after `build`."""

from __future__ import annotations

from pathlib import Path


def check(web_dir: Path) -> list[tuple[str, str]]:
    from .. import seo

    return seo.check(Path(web_dir).parent)
