"""The HTML shell of the crawlable pages (no JavaScript), JSON-LD helpers and shared fragments."""

from __future__ import annotations

import json
import re

from .fmt import curly, esc, nobreak

# The published address. Canonicals, og:url, JSON-LD and the sitemap use it; links between pages are relative, so the
# pages also work from `python3 -m http.server --directory web`. Change it with web/index.html's canonical if you host
# your own copy (deploy/README.md).
SITE = "https://saarthios.com/msme-india-map/"
ORG = {"@type": "Organization", "@id": "https://saarthios.com/#org", "name": "SaarthiOS", "url": "https://saarthios.com"}
SITE_NAME = "MSME India Map"
OG_IMAGE = SITE + "og-image.png"
REPO = "https://github.com/SaarthiOS/msme-india-map"
USACIV = "https://karpathy.ai/usaciv/"
FOR_MSMES = "https://saarthios.com/for-msmes/"
FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Ccircle cx='32' "
           "cy='32' r='31' fill='%23120d06'/%3E%3Ccircle cx='32' cy='32' r='29' fill='%23c9a45c'/%3E%3Ccircle cx='32' "
           "cy='32' r='24' fill='%23e07b24'/%3E%3Cg fill='%23f8f0d8'%3E%3Ccircle cx='32' cy='32' r='11'/%3E%3Crect "
           "x='29' y='14' width='6' height='36' rx='1'/%3E%3Crect x='14' y='29' width='36' height='6' rx='1'/%3E%3Crect "
           "x='29' y='14' width='6' height='36' rx='1' transform='rotate(45 32 32)'/%3E%3Crect x='29' y='14' width='6' "
           "height='36' rx='1' transform='rotate(-45 32 32)'/%3E%3C/g%3E%3Ccircle cx='32' cy='32' r='5' "
           "fill='%23138808'/%3E%3C/svg%3E")


def url(path: str = "") -> str:
    return SITE + path


def saarthi_link(campaign: str) -> str:
    return f"{FOR_MSMES}?utm_source=msme-india-map&utm_medium=referral&utm_campaign={campaign}"


def jsonld(graph: list[dict]) -> str:
    doc = {"@context": "https://schema.org", "@graph": graph}
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'<script type="application/ld+json">{text}</script>'


def breadcrumbs(items: list[tuple[str, str | None]], root: str) -> tuple[str, dict]:
    """items: (name, site path or None for the current page). Returns (nav HTML, BreadcrumbList)."""
    lis = []
    for name, path in items:
        if path is None:
            lis.append(f'<li aria-current="page">{esc(name)}</li>')
        else:
            lis.append(f'<li><a href="{root}{path}">{esc(name)}</a></li>')
    nav = f'<nav class="crumbs" aria-label="Breadcrumb"><ol>{"".join(lis)}</ol></nav>'
    data = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name, **({"item": url(path)} if path is not None else {})}
        for i, (name, path) in enumerate(items)]}
    return nav, data


def faq_ld(qas: list[tuple[str, str]], page_url: str) -> dict:
    """The page's one FAQPage: every question shown on it, in page order, answers word for word (with the curly
    apostrophes esc() gives the visible text)."""
    return {"@type": "FAQPage", "@id": page_url + "#faq", "mainEntity": [
        {"@type": "Question", "name": curly(q), "acceptedAnswer": {"@type": "Answer", "text": curly(a)}}
        for q, a in qas]}


def faq(qas: list[tuple[str, str]], page_url: str, first: list[tuple[str, str]] = ()) -> tuple[str, dict]:
    """Visible questions and answers plus the FAQPage that mirrors them word for word. `first` are the questions an
    answers() block already shows higher up the page: they lead the same FAQPage and are not repeated here."""
    body = "".join(f'<div class="qa"><h3>{esc(q)}</h3><p>{nobreak(esc(a))}</p></div>' for q, a in qas)
    html = f'<section aria-labelledby="faq"><h2 id="faq">Questions</h2>{body}</section>'
    return html, faq_ld(list(first) + list(qas), page_url)


def answer_qa(q: str, a: str, links: str = "") -> str:
    """One answer-first question: the question, a short direct answer, then links to the full figures."""
    more = f'<p class="note">{links}</p>' if links else ""
    return f'<div class="qa"><h3>{esc(q)}</h3><p>{nobreak(esc(a))}</p>{more}</div>'


def answers(items: list[tuple[str, str, str]], anchor: str = "answers") -> str:
    """Answer-first block near the top of a page: (question, answer, links HTML) for each question."""
    title = "Short answer" if len(items) == 1 else "Short answers"
    body = "".join(answer_qa(*x) for x in items)
    return f'<section aria-labelledby="{anchor}"><h2 id="{anchor}">{title}</h2>{body}</section>'


def sources_list(lines: list[dict]) -> str:
    items = []
    for s in lines:
        bits = [f'<a href="{esc(s["url"])}" rel="noopener">{esc(s["title"])}</a>', esc(s["publisher"]), esc(s["vintage"])]
        items.append(f"<li>{'. '.join(b for b in bits if b)}.</li>")
    return (f'<section aria-labelledby="sources"><h2 id="sources">Sources</h2><ul class="sources">{"".join(items)}</ul>'
            f'<p class="note">Figures are the map’s own build of these files (matched to districts, summed and '
            f'divided as stated); where they differ from an official release, the official release prevails.</p>'
            f'</section>')


def saarthi_line(place: str, campaign: str) -> str:
    return (f'<p class="saarthi"><a href="{esc(saarthi_link(campaign))}" rel="noopener">Run an MSME in {esc(place)}? '
            f'SaarthiOS builds AI co-workers for Tally and WhatsApp businesses <span aria-hidden="true">→</span></a></p>')


def page(*, path: str, title: str, description: str, body: str, graph: list[dict], og_type: str = "article") -> str:
    """A complete page at web/<path>index.html. `path` is "" for the root or like "states/gujarat/"."""
    depth = path.count("/")
    root = "../" * depth
    canonical = url(path)
    head = f"""<!doctype html>
<html lang="en-IN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<meta name="theme-color" content="#131e2a">
<link rel="icon" type="image/svg+xml" href="{FAVICON}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="SaarthiOS">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{OG_IMAGE}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Hex map of India coloured by how fast MSME registrations are growing in each district">
<meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="{root}css/pages.css">
{jsonld(graph)}
</head>
<body>
<header class="top"><div class="top-in">
<a class="brand" href="{root}"><span class="cog" aria-hidden="true">⚙</span>{SITE_NAME}</a>
<nav aria-label="Site"><a href="{root}explore/">Explore</a><a href="{root}explore/#rankings">Rankings</a><a class="go" href="{root}">Open the map</a></nav>
</div></header>
<main class="wrap">
"""
    foot = f"""</main>
<footer class="foot"><div class="wrap">
<p>Made by <a href="https://saarthios.com" rel="noopener">SaarthiOS</a> · Made in India. An independent visualisation of public data, not an official publication of the Government of India; where a figure differs from the official release, the official release prevails. <a href="{root}#legal">Legal disclaimer</a> · <a href="{root}#about">About this map</a> · <a href="{root}explore/">All states, districts and rankings</a></p>
<p>Code under the MIT licence (<a href="{REPO}" rel="noopener">github.com/SaarthiOS/msme-india-map</a>), forked from <a href="{USACIV}" rel="noopener">usaciv</a> by Andrej Karpathy; an independent project, not affiliated with or endorsed by him. Data keep their publishers’ licences (<a href="{root}explore/#licence">licences</a>).</p>
</div></footer>
</body>
</html>
"""
    return head + body + foot


def table(head: list[str], rows: list[list[str]], *, cls: str = "", num_from: int = 1, caption: str = "") -> str:
    """rows hold ready-made HTML cells; the first cell of each row is its header. Columns from `num_from` are numbers."""
    num = ' class="num"'
    th = "".join(f'<th scope="col"{num if i >= num_from else ""}>{h}</th>' for i, h in enumerate(head))
    # data-label repeats the column header, for the stacked layout of narrow screens (pages.css).
    labels = [esc(re.sub(r"<[^>]+>", "", h)) for h in head]
    body = []
    for r in rows:
        cells = [f'<th scope="row">{r[0]}</th>'] + [
            f'<td{num if i + 1 >= num_from else ""} data-label="{labels[i + 1]}">{c}</td>' for i, c in enumerate(r[1:])]
        body.append(f"<tr>{''.join(cells)}</tr>")
    cap = f"<caption>{caption}</caption>" if caption else ""
    return (f'<div class="table-wrap"><table class="{cls}">{cap}<thead><tr>{th}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')
