# The public site: the static web/ folder (no dev pages) behind a hardened nginx, run as a non-root user with a
# read-only filesystem. It sits behind an edge Caddy, which terminates TLS for saarthios.com and routes /msme-india-map/*
# here (see deploy/README.md). Text files over 1 KB get a gzip -9 copy next to them (nginx gzip_static).
#
# Plain Alpine with Alpine's own nginx package: it gets security fixes as soon as Alpine ships them, and the image has
# nothing else in it (no curl, no XML or image libraries). Rebuild to pick up new fixes.
FROM alpine:3.24
RUN apk upgrade --no-cache && apk add --no-cache nginx \
 && rm -rf /etc/nginx/http.d /var/lib/nginx/html
COPY deploy/nginx.conf /etc/nginx/nginx.conf
COPY deploy/security-headers.conf /etc/nginx/security-headers.conf
COPY web/ /usr/share/nginx/html/
RUN rm -rf /usr/share/nginx/html/dev \
 && find /usr/share/nginx/html -type d -exec chmod 755 {} + \
 && find /usr/share/nginx/html -type f -size +1k \( -name '*.html' -o -name '*.js' -o -name '*.json' -o -name '*.css' \
      -o -name '*.xml' -o -name '*.csv' -o -name '*.svg' -o -name '*.txt' \) -exec gzip -9 -k -n {} + \
 && find /usr/share/nginx/html -type f -exec chmod 644 {} +
USER nginx
EXPOSE 8080
# -e: the error log goes to stderr from the start (the built-in path is on the read-only filesystem).
CMD ["nginx", "-e", "/dev/stderr", "-g", "daemon off;"]
