# The public site: the static web/ folder (no dev pages) behind a hardened nginx, run as a non-root user with a
# read-only filesystem. It sits behind an edge Caddy, which terminates TLS for saarthios.com and routes /msme/*
# here (see deploy/README.md).
FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY deploy/nginx.conf /etc/nginx/nginx.conf
COPY deploy/security-headers.conf /etc/nginx/security-headers.conf
COPY web/ /usr/share/nginx/html/
USER root
RUN rm -rf /usr/share/nginx/html/dev /etc/nginx/conf.d \
 && find /usr/share/nginx/html -type d -exec chmod 755 {} + \
 && find /usr/share/nginx/html -type f -exec chmod 644 {} +
USER 101
EXPOSE 8080
# Skip the image's entrypoint scripts: they try to rewrite configs, and the filesystem is read-only.
ENTRYPOINT []
CMD ["nginx", "-g", "daemon off;"]
