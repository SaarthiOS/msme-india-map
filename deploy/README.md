# Deploying India × MSME

The site is the static `web/` folder (no build step; `web/dev/` is left out). In production it runs as one small
container behind an edge [Caddy](https://caddyserver.com/) that terminates TLS and serves it at
`https://saarthios.com/msme-india-map/`.

## The container

`deploy/Dockerfile` copies `web/` into `nginx-unprivileged` with `deploy/nginx.conf`:

- runs as a non-root user, read-only filesystem, all Linux capabilities dropped, `no-new-privileges`, memory, CPU
  and process limits (`deploy/compose.gcp.yaml`);
- answers only `GET` and `HEAD`; dotfiles, server scripts, backups and admin-panel paths are 404;
- per-visitor rate limit (20 requests/s, burst 200; a first visit is about 70 requests) and at most 40 open
  connections per visitor, both answered with 429 past the limit; the visitor address comes from the edge proxy's
  `X-Forwarded-For`;
- vulnerability scanners and requests without a user agent are refused (403);
- slow-client timeouts and small header and body limits;
- security headers (`deploy/security-headers.conf`): a strict Content Security Policy (scripts, data and styles
  from the site itself only), Permissions-Policy, Cross-Origin-Opener-Policy and Cross-Origin-Resource-Policy, nosniff,
  Referrer-Policy; HSTS comes from the edge;
- no server version in responses.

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
# the address it first had, kept as a redirect
redir /msme /msme-india-map/ 308
handle_path /msme/* {
	redir * /msme-india-map{uri} 308
}
handle {
	reverse_proxy saarthios-website:5000   # the rest of the site, as before
}
```

Check it: `https://saarthios.com/msme-india-map/` loads; `curl -I` shows the security headers; `/msme-india-map/.env` is 404.

To host your own copy elsewhere, change `https://saarthios.com/msme-india-map/` in `web/index.html` (social cards),
`SITE_URL` in `web/js/app/share.js` and `CONFIG.url` in `web/dev/trailer/storyboard.js`.
