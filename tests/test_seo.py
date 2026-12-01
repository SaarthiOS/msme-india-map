"""pipeline.seo: the crawlable pages render from web/data, their numbers match it, nothing is empty, titles and
descriptions fit, every link resolves and the sitemap lists every page."""

import csv
import html
import io
import json
import re
import unittest
from html.parser import HTMLParser

from pipeline import seo
from pipeline.core.paths import WEB
from pipeline.seo import html as H
from pipeline.seo import model, pages
from pipeline.seo.fmt import group, ratio, strip_tags, word_count, words


class Links(HTMLParser):
    """Collects hrefs, the title, meta tags, JSON-LD blocks and empty elements of one page."""

    def __init__(self):
        super().__init__()
        self.hrefs, self.meta, self.jsonld, self.empty = [], {}, [], []
        self.title = None
        self._stack, self._buf = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and "href" in a:
            self.hrefs.append(a["href"])
        if tag == "link" and a.get("rel") == "stylesheet":
            self.hrefs.append(a["href"])
        if tag == "link" and a.get("rel") == "canonical":
            self.meta["canonical"] = a["href"]
        if tag == "meta":
            key = a.get("name") or a.get("property")
            if key:
                self.meta[key] = a.get("content")
        if tag in ("title", "td", "li", "p", "a", "h1", "h2", "h3", "script"):
            self._stack.append((tag, a, len(self._buf)))

    def handle_endtag(self, tag):
        if self._stack and self._stack[-1][0] == tag:
            _, a, start = self._stack.pop()
            text = "".join(self._buf[start:])
            if tag == "title":
                self.title = text
            elif tag == "script" and a.get("type") == "application/ld+json":
                self.jsonld.append(text)
            elif not text.strip() and tag != "script":
                self.empty.append(tag)

    def handle_data(self, data):
        self._buf.append(data)


def parse(text):
    p = Links()
    p.feed(text)
    return p


def walk(o, path="$"):
    """Yield (path, value) for every leaf of a JSON document."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield from walk(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, o


class SeoPagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (WEB / "data" / "cities.json").exists():
            raise unittest.SkipTest("web/data not built")
        cls.out = seo.render_all(WEB)
        cls.data = model.Data(WEB / "data")
        cls.pages = {p: t for p, t in cls.out.items() if p.endswith("index.html")}
        cls.parsed = {p: parse(t) for p, t in cls.pages.items()}

    # --- what is generated --------------------------------------------------------------------------------------
    def test_page_counts_and_district_rule(self):
        n = lambda prefix: sum(1 for p in self.pages if p.startswith(prefix))  # noqa: E731
        self.assertEqual(n("states/"), len(self.data.states))
        self.assertEqual(n("rankings/"), len(pages.RANKINGS))
        self.assertEqual(sum(1 for p in self.out if p.endswith(".csv")), len(pages.RANKINGS))
        paged = self.data.paged_districts
        self.assertEqual(n("districts/"), len(paged))
        self.assertLessEqual(len(paged), model.DISTRICT_PAGE_CAP)
        self.assertGreaterEqual(len(paged), 100, "fewer district pages than the brief's 100-150")
        self.assertTrue(all(d.eligible for d in paged))
        # Every district ranked above the last paged one but left out fails the completeness rule.
        last = self.data.districts.index(paged[-1])
        skipped = [d for d in self.data.districts[:last] if not d.has_page]
        self.assertTrue(all(not d.eligible for d in skipped), [d.id for d in skipped if d.eligible])
        # Most registrations first.
        totals = [d.total for d in paged]
        self.assertEqual(totals, sorted(totals, reverse=True))

    def test_slugs_unique_and_clean(self):
        paths = [p for p in self.pages if p != "index.html"]
        self.assertEqual(len(paths), len(set(paths)))
        for p in paths:
            self.assertRegex(p, r"^(states|districts|rankings|explore)/([a-z0-9-]+/)?index\.html$")

    def test_deterministic(self):
        self.assertEqual(seo.render_all(WEB), self.out)

    # --- numbers come from the data ----------------------------------------------------------------------------
    def test_district_numbers_match_data(self):
        im = self.data.india_momentum
        for d in self.data.paged_districts:
            text = strip_tags(self.pages[d.path + "index.html"])
            c = self.data.city_by_id[d.id]
            u, y = c["udyam"], c["udyam_years"]
            self.assertIn(group(u["total"]), text, d.id)
            self.assertIn(group(u["new"]), text, d.id)
            self.assertEqual(u["new"], y[model.FY_LAST])
            self.assertIn(ratio(y[model.FY_LAST] / y[model.FY_BASE]), text, d.id)
            self.assertIn(ratio(im), text)
            self.assertIn(f"{c['ranks']['msmes']}", text)
            if c.get("asuse"):
                self.assertIn(f"{c['asuse']['female_owned'] * 100:.1f}%", text, d.id)
            self.assertIn(f'href="../../#city={d.id}"', self.pages[d.path + "index.html"])
            graph = json.loads(self.parsed[d.path + "index.html"].jsonld[0])["@graph"]
            place = next(g for g in graph if g["@type"] == "AdministrativeArea")
            props = {p["name"]: p["value"] for p in place["additionalProperty"]}
            self.assertEqual(props["MSMEs registered on Udyam, FY2021-22 to FY2025-26"], u["total"])
            faq = next(g for g in graph if g["@type"] == "FAQPage")
            self.assertGreaterEqual(len(faq["mainEntity"]), 3)
            how_many = next(q for q in faq["mainEntity"] if q["name"].startswith("How many MSMEs"))
            self.assertIn(group(u["total"]), how_many["acceptedAnswer"]["text"])

    def test_state_numbers_match_data(self):
        for st in self.data.states:
            path = next(s.path for s in self.data.state_pages if s.abbr == st["abbr"])
            text = strip_tags(self.pages[path + "index.html"])
            headline = st["udyam"]["total"] if st.get("udyam") else st["udyam_live"]["udyam"]
            self.assertIn(group(headline), text, st["name"])
            self.assertIn(f'href="../../#state={st["abbr"]}"', self.pages[path + "index.html"])
            for d in self.data.districts_in(st["abbr"]):
                self.assertIn(group(d.total), text, (st["name"], d.id))

    def test_csvs_match_data(self):
        def rows(name):
            return list(csv.DictReader(io.StringIO(self.out[f"downloads/{name}.csv"])))

        dist = rows("msme-registrations-by-district")
        self.assertEqual(len(dist), len(self.data.districts))
        for r in dist:
            c = self.data.city_by_id[r["city_id"]]
            self.assertEqual(int(r["msmes_registered_fy2021_22_to_fy2025_26"]), c["udyam"]["total"])
            self.assertEqual(int(r["fy2025_26"]), c["udyam_years"]["2025-26"])
        growth = rows("fastest-growing-msme-districts")
        self.assertTrue(all(int(r["fy2022_23"]) >= model.RANK_MIN_BASE for r in growth))
        moms = [float(r["momentum_fy2025_26_over_fy2022_23"]) for r in growth]
        self.assertEqual(moms, sorted(moms, reverse=True))
        st = rows("msme-registrations-by-state")
        self.assertEqual(len(st), len(self.data.states))
        by = {s["abbr"]: s for s in self.data.states}
        for r in st:
            u = by[r["state_code"]].get("udyam")
            self.assertEqual(r["msmes_registered_fy2021_22_to_fy2025_26"], str(u["total"]) if u else "")
        self.assertEqual(len(rows("gi-products-by-state")), sum((s.get("gi") or {}).get("count", 0) for s in self.data.states))
        self.assertEqual(len(rows("sfurti-clusters-by-state")),
                         sum((s.get("clusters") or {}).get("count", 0) for s in self.data.states))
        self.assertEqual(len(rows("mse-cdp-centres-by-state")),
                         sum((s.get("cfc") or {}).get("count", 0) for s in self.data.states))

    # --- answer-first blocks ------------------------------------------------------------------------------------
    def answers_on(self, path):
        """{question: answer text} of the answer-first blocks on one page (those followed by a line of links)."""
        out = {}
        for m in re.finditer(r'<div class="qa"><h3>(.*?)</h3><p>(.*?)</p><p class="note">.*?</p></div>',
                             self.pages[path]):
            out[html.unescape(m.group(1))] = html.unescape(re.sub(r"<[^>]+>", "", m.group(2)))
        return out

    def test_answer_blocks_fit_and_match_the_faq(self):
        for path in self.pages:
            graph = json.loads(self.parsed[path].jsonld[0])["@graph"]
            faqs = [g for g in graph if g["@type"] == "FAQPage"]
            self.assertLessEqual(len(faqs), 1, path)
            ld = {q["name"]: q["acceptedAnswer"]["text"] for f in faqs for q in f["mainEntity"]}
            for q, a in self.answers_on(path).items():
                self.assertTrue(pages.ANSWER_MIN_WORDS <= word_count(a) <= pages.ANSWER_MAX_WORDS,
                                (path, q, word_count(a)))
                self.assertEqual(ld.get(q), a, (path, q))

    def test_answer_blocks_where_asked(self):
        d, n = self.data, self.data.n
        top = d.districts[0]
        women = max((x for x in d.districts if x.informal), key=lambda x: x.informal["female_owned"])
        fast = d.state_growth_ranking[0]
        ne = next(s for s in d.state_growth_ranking if s.abbr in model.NORTHEAST)
        up = d.state_page_by_abbr["UP"]
        want = {
            "rankings/msme-registrations-by-district/": [
                ("Which districts in India have the most MSMEs registered on Udyam?", [top.place, group(top.total)]),
                ("Which districts in India have the highest share of women-owned small businesses?",
                 [women.place, f"{women.informal['female_owned'] * 100:.1f}%"])],
            "rankings/msme-registrations-by-state/": [
                ("Which Indian states have the fastest growth in new MSME registrations in the last three years?",
                 [fast.name, ratio(fast.momentum)])],
            "rankings/fastest-growing-msme-districts/": [
                ("Where are MSME registrations growing fastest in the Northeast of India?",
                 [ne.name, ratio(ne.momentum)])],
            "rankings/sfurti-clusters-by-state/": [
                ("Where are the SFURTI artisan clusters and MSE-CDP common facility centres in India?",
                 [group(n["clusters"]["count"])])],
            "rankings/mse-cdp-centres-by-state/": [("Where are the MSE-CDP common facility centres in India?", [])],
            up.path: [(f"What are the GI-tagged products of {up.name}, and which districts do they come from?",
                       [group(len(up.gi_names))])],
        }
        for slug in ("tiruppur", "ludhiana", "moradabad", "varanasi"):
            x = next((x for x in d.paged_districts if x.slug == slug), None)
            if x:
                want[x.path] = [(f"What do the small manufacturers in {x.place} mostly make?",
                                 [group(x.c["makers"]["units"])]),
                                (f"Which industrial clusters for small businesses are there around {x.place}?", [])]
        for path, qs in want.items():
            got = self.answers_on(path + "index.html")
            for q, figures in qs:
                self.assertIn(q, got, path)
                for f in figures:
                    self.assertIn(f, got[q], (path, q))

    def test_neighbours_are_mutual(self):
        nb = self.data.neighbours
        self.assertGreater(len(nb), 600)
        for a, others in nb.items():
            for b in others:
                self.assertIn(a, nb.get(b, []), (a, b))

    # --- metadata, emptiness, links ----------------------------------------------------------------------------
    def test_titles_descriptions_canonicals(self):
        titles = []
        for path, p in self.parsed.items():
            self.assertTrue(p.title, path)
            self.assertLessEqual(len(p.title), pages.TITLE_MAX, (path, p.title))
            desc = p.meta.get("description") or ""
            self.assertTrue(pages.DESC_MIN <= len(desc) <= pages.DESC_MAX, (path, len(desc), desc))
            want = H.url(path[: -len("index.html")])
            self.assertEqual(p.meta.get("canonical"), want, path)
            if path != "index.html":
                self.assertEqual(p.meta.get("og:url"), want, path)
            self.assertEqual(p.meta.get("og:site_name"), "SaarthiOS", path)
            titles.append(p.title)
        self.assertEqual(len(titles), len(set(titles)), "duplicate titles")

    def test_no_empty_fields(self):
        for path, text in self.pages.items():
            body = text if path != "index.html" else text[text.index("<!-- seo:about"):]
            visible = strip_tags(body)
            for bad in ("None", "nan", "undefined", "NaN", "{", "}"):
                self.assertNotRegex(visible, rf"(?<![\w-]){re.escape(bad)}(?![\w-])", (path, bad))
            p = self.parsed[path]
            self.assertEqual([e for e in p.empty if e != "title"], [], path)
            for block in p.jsonld:
                for where, v in walk(json.loads(block)):
                    self.assertIsNotNone(v, (path, where))
                    if isinstance(v, str):
                        self.assertTrue(v.strip(), (path, where))

    def test_links_resolve(self):
        files = set(self.out) | {p.relative_to(WEB).as_posix() for p in WEB.rglob("*") if p.is_file()}
        cities = {c["id"] for c in self.data.cities}
        abbrs = {s["abbr"] for s in self.data.states}
        for path, p in self.parsed.items():
            base = path.rsplit("/", 1)[0] + "/" if "/" in path else ""
            for href in p.hrefs:
                if href.startswith(("https://", "http://", "data:")):
                    continue
                target, _, frag = href.partition("#")
                parts = (base + target).split("/")
                stack = []
                for part in parts:
                    if part == "..":
                        self.assertTrue(stack, (path, href))
                        stack.pop()
                    elif part not in ("", "."):
                        stack.append(part)
                resolved = "/".join(stack)
                if target == "" or target.endswith("/"):
                    resolved = (resolved + "/" if resolved else "") + "index.html"
                self.assertIn(resolved, files, (path, href))
                for key, val in re.findall(r"(city|state)=([^&]+)", frag):
                    self.assertIn(val, cities if key == "city" else abbrs, (path, href))

    def test_sitemap_lists_every_page(self):
        locs = re.findall(r"<loc>([^<]+)</loc>", self.out["sitemap.xml"])
        want = {H.url(p[: -len("index.html")]) for p in self.pages}
        self.assertEqual(set(locs), want)
        self.assertEqual(len(locs), len(want))
        self.assertTrue(all(u.startswith("https://saarthios.com/msme-india-map/") for u in locs))

    # --- the home page -----------------------------------------------------------------------------------------
    def test_home_page(self):
        index = self.out["index.html"]
        p = self.parsed["index.html"]
        self.assertEqual(p.meta.get("og:site_name"), "SaarthiOS")
        self.assertEqual(p.meta.get("canonical"), "https://saarthios.com/msme-india-map/")
        graph = json.loads(p.jsonld[0])["@graph"]
        types = {g["@type"]: g for g in graph}
        self.assertTrue({"Dataset", "WebApplication", "WebSite"} <= set(types))
        ds = types["Dataset"]
        self.assertEqual(ds["creator"]["@id"], "https://saarthios.com/#org")
        self.assertEqual(ds["creator"]["name"], "SaarthiOS")
        self.assertTrue(ds["isAccessibleForFree"])
        csvs = sorted(H.url(p) for p in self.out if p.endswith(".csv"))
        self.assertEqual(sorted(d["contentUrl"] for d in ds["distribution"]), csvs)
        self.assertEqual(types["WebApplication"]["offers"]["price"], "0")
        about = index[index.index("<!-- seo:about"):index.index("<!-- /seo:about")]
        self.assertGreater(word_count(strip_tags(about)), 600)
        self.assertIn(words(self.data.n["udyam"]["total"]), strip_tags(about))
        for st in self.data.state_pages:
            self.assertIn(f'href="{st.path}"', about)
        # The section is a closed dialog for the app, shown as the page without JavaScript.
        self.assertRegex(about, r'<div id="about" class="modal[^"]*" hidden>')
        self.assertIn("#about[hidden] { display: block !important;", index[: index.index("</head>")])

    def test_soft_links(self):
        for path, text in self.pages.items():
            if path.startswith("districts/"):
                self.assertIn("utm_campaign=district-page", text)
            if path.startswith("states/"):
                self.assertIn("utm_campaign=state-page", text)
        self.assertIn("utm_campaign=city-panel", (WEB / "js/ui/cityPanel.js").read_text())

    def test_committed_pages_are_current(self):
        lines = seo.check(WEB)
        self.assertFalse([m for lvl, m in lines if lvl in ("WARN", "FAIL")], lines)


class FormatTest(unittest.TestCase):
    def test_indian_grouping_and_words(self):
        self.assertEqual(group(999), "999")
        self.assertEqual(group(100000), "1,00,000")
        self.assertEqual(group(44713357), "4,47,13,357")
        self.assertEqual(words(44713357), "4.47 crore")
        self.assertEqual(words(264166), "2.64 lakh")
        self.assertEqual(words(55585), "55,585")

    def test_html_escaping_and_apostrophes(self):
        self.assertEqual(seo.P.esc("Makers' share <b>"), "Makers’ share &lt;b&gt;")
        self.assertEqual(seo.P.esc("https://x.test/?a='b'"), "https://x.test/?a=&#x27;b&#x27;")
        self.assertEqual(html.unescape(seo.P.esc("a & b")), "a & b")


if __name__ == "__main__":
    unittest.main()
