#!/bin/sh
set -eu

AUTH_CONF="/etc/nginx/conf.d/auth.inc"
HTPASSWD_FILE="/etc/nginx/.htpasswd"

if [ -n "${VERILUMEN_BASIC_AUTH_USER:-}" ] && [ -n "${VERILUMEN_BASIC_AUTH_PASS:-}" ]; then
  htpasswd -bcB "$HTPASSWD_FILE" "$VERILUMEN_BASIC_AUTH_USER" "$VERILUMEN_BASIC_AUTH_PASS" >/dev/null 2>&1
  cat <<'EOF' > "$AUTH_CONF"
auth_basic "Verilumen ATE Suite";
auth_basic_user_file /etc/nginx/.htpasswd;
EOF
  echo "[proxy] Basic authentication enabled for user '${VERILUMEN_BASIC_AUTH_USER}'"
else
  echo "auth_basic off;" > "$AUTH_CONF"
  echo "[proxy] Basic authentication disabled (set VERILUMEN_BASIC_AUTH_USER & VERILUMEN_BASIC_AUTH_PASS to enable)"
fi

exec nginx -g "daemon off;"
