#!/usr/bin/env bash
# Aktifkan HTTPS (Let's Encrypt) untuk domain yang sudah mengarah ke IP VPS, mis. subdomain DuckDNS.
#   cd /opt/nusantara-crm && bash deploy/https.sh namamu.duckdns.org
set -euo pipefail

DOMAIN="${1:-}"
[ -n "$DOMAIN" ] || { echo "Pakai: bash deploy/https.sh <domain>"; exit 1; }
[ "$(id -u)" -eq 0 ] || { echo "Jalankan sebagai root (sudo)."; exit 1; }

DEBIAN_FRONTEND=noninteractive apt-get install -y -q certbot python3-certbot-nginx
sed -i -E "s/server_name [^;]+;/server_name $DOMAIN;/" /etc/nginx/sites-available/nusantara-crm
nginx -t && systemctl reload nginx
certbot --nginx -d "$DOMAIN" --redirect   # akan meminta email dan persetujuan
echo "Selesai. Buka: https://$DOMAIN/crm-assistant/"
