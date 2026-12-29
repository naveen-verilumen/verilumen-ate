FROM nginx:1.27-alpine

RUN apk add --no-cache apache2-utils curl

COPY default.conf /etc/nginx/conf.d/default.conf
COPY agent_proxy.conf /etc/nginx/snippets/agent_proxy.conf
COPY _vl_proxy_shim.js /etc/nginx/html/_vl_proxy_shim.js
COPY entrypoint.sh /usr/local/bin/nginx-entrypoint.sh

RUN sed -i 's/\r$//' /usr/local/bin/nginx-entrypoint.sh && chmod +x /usr/local/bin/nginx-entrypoint.sh

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -fsS http://127.0.0.1/nginx-health >/dev/null || exit 1

ENTRYPOINT ["/usr/local/bin/nginx-entrypoint.sh"]
