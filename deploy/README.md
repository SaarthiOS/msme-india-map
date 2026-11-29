# Deploying India × MSME

The site is the static `web/` folder (no build step; `web/dev/` is left out). In production it runs as one small
container behind an edge [Caddy](https://caddyserver.com/) that terminates TLS and serves it at
`https://saarthios.com/msme-india-map/`.

## The container

`deploy/Dockerfile` copies `web/` into `nginx-unprivileged` with `deploy/nginx.conf`:

- runs as a non-root user, read-only filesystem, all Linux capabilities dropped, `no-new-privileges`, memory, CPU
  and process limits (`deploy/compose.gcp.yaml`);
- answers only `GET` and `HEAD`; dotfiles, server scripts, backups and admin-panel paths are 404;
- per-visitor rate limit (60 requests/s, burst 600; a first visit is about 70 requests) and at most 200 open
  connections per visitor, both answered with 429 past the limit. The limits are high enough for mobile carriers,
  which put many phones behind one shared address. The visitor address comes from the edge proxy's
  `X-Forwarded-For`;
- vulnerability scanners and requests without a user agent are refused with the same 404 as a missing page, and
  so are folders without a page: a probe can't tell what exists;
- slow-client timeouts and small header and body limits;
- the crawlable pages (`python -m pipeline seo`) are folders with an `index.html` (`/states/gujarat/`); a folder asked
  for without its slash gets a relative redirect (`Location: gujarat/`), so it stays under `/msme-india-map/` behind
  the edge proxy. `sitemap.xml` is `text/xml`, the CSVs in `/downloads/` are `text/csv; charset=utf-8` with
  `Content-Disposition: attachment` and revalidate on every visit (`no-cache` with ETag). The app, its data and the
  pages are kept 5 minutes by the browser (`max-age=300`), then revalidated, so a deploy reaches everyone within
  5 minutes;
- text files over 1 KB are gzipped (`-9`) when the image is built and sent as is (`gzip_static`): no compression work
  per request, and smaller than compressing on the fly;
- access logs capped at 3 files of 10 MB;
- security headers (`deploy/security-headers.conf`): a strict Content Security Policy (scripts, data and styles
  from the site itself only), Permissions-Policy, Cross-Origin-Opener-Policy and Cross-Origin-Resource-Policy, nosniff,
  Referrer-Policy; HSTS comes from the edge;
- no server name or version in responses: the error pages are plain text of our own (429 adds `Retry-After`, 405
  adds `Allow`).

## Deploy

From a commit on `main`:

```bash
git archive --format=tar.gz -o /tmp/msme-india-map.tar.gz HEAD
# copy it to the host, then there:
mkdir -p /opt/apps/msme-india-map && tar -xzf msme-india-map.tar.gz -C /opt/apps/msme-india-map
cd /opt/apps/msme-india-map/deploy && docker compose -f compose.gcp.yaml up -d --build
```

The edge Caddy's `saarthios.com` block routes the path to the container (`handle_path` strips `/msme-india-map`):

```caddyfile
redir /msme-india-map /msme-india-map/ 308
handle_path /msme-india-map/* {
	reverse_proxy msme-india-map:8080
}
handle {
	reverse_proxy saarthios-website:5000   # the rest of the site, as before
}
```

Check it: `https://saarthios.com/msme-india-map/` loads; `curl -I` shows the security headers; `/msme-india-map/.env` is 404;
`/msme-india-map/states/gujarat` redirects to `/msme-india-map/states/gujarat/`; `/msme-india-map/sitemap.xml` lists
the pages.

## Search engines

`web/sitemap.xml` lists the home page and every generated page with absolute `https://saarthios.com/msme-india-map/…`
URLs. The site's `robots.txt` belongs to the main saarthios.com app (the edge proxy routes `/robots.txt` there); once
this is deployed it should carry `Sitemap: https://saarthios.com/msme-india-map/sitemap.xml`. The pages need no
JavaScript, carry canonical links, Open Graph tags and JSON-LD, and the security headers do not block crawlers.

To host your own copy elsewhere, change `https://saarthios.com/msme-india-map/` in `web/index.html` (social cards),
`SITE` in `pipeline/seo/html.py` (then run `python -m pipeline seo`), `SITE_URL` in `web/js/app/share.js` and
`CONFIG.url` in `web/dev/trailer/storyboard.js`.
