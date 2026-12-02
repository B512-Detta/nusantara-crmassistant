#!/usr/bin/env bash
# Pasang / perbarui aplikasi di VPS Ubuntu 24.04. Jalankan sebagai root dari folder aplikasi:
#   cd /opt/nusantara-crm && bash deploy/install.sh
# Prasyarat (lihat deploy/README.md): repo sudah di-clone ke /opt/nusantara-crm dan file .env sudah ada di sana.
# Aman dijalankan berulang.
set -euo pipefail

APP_DIR=/opt/nusantara-crm
APP_USER=crm

[ "$(id -u)" -eq 0 ] || { echo "Jalankan sebagai root (sudo)."; exit 1; }
[ -f "$APP_DIR/backend/main.py" ] || { echo "Repo belum ada di $APP_DIR."; exit 1; }
[ -f "$APP_DIR/.env" ] || { echo "$APP_DIR/.env belum ada. Salin dulu (lihat deploy/README.md)."; exit 1; }

echo "== Paket sistem"
apt-get update -q
DEBIAN_FRONTEND=noninteractive apt-get install -y -q python3-venv python3-pip nginx git ufw

echo "== User aplikasi"
id "$APP_USER" >/dev/null 2>&1 || useradd -m -s /bin/bash "$APP_USER"
chown -R "$APP_USER:$APP_USER" "$APP_DIR"

echo "== Virtualenv & dependensi"
sudo -u "$APP_USER" -H bash -c "cd $APP_DIR && { [ -d .venv ] || python3 -m venv .venv; } \
  && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -r requirements.txt gunicorn"

echo "== Cek .env"
python3 "$APP_DIR/deploy/prepare_env.py" "$APP_DIR/.env"
chown "$APP_USER:$APP_USER" "$APP_DIR/.env"
chmod 600 "$APP_DIR/.env"

echo "== Service systemd"
cp "$APP_DIR/deploy/crm-backend.service" "$APP_DIR/deploy/crm-frontend.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q crm-backend crm-frontend
systemctl restart crm-backend crm-frontend

echo "== Nginx"
# jangan timpa konfigurasi yang sudah diberi domain/HTTPS oleh https.sh
[ -f /etc/nginx/sites-available/nusantara-crm ] || cp "$APP_DIR/deploy/nginx.conf" /etc/nginx/sites-available/nusantara-crm
ln -sf /etc/nginx/sites-available/nusantara-crm /etc/nginx/sites-enabled/nusantara-crm
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

echo "== Firewall (SSH, HTTP, HTTPS)"
ufw allow OpenSSH >/dev/null
ufw allow 'Nginx Full' >/dev/null
ufw --force enable >/dev/null

echo "== Cek hasil"
sleep 8
systemctl --no-pager --lines=0 status crm-backend crm-frontend | grep -E "●|Active" || true
curl -fsS http://127.0.0.1:8000/health && echo
curl -fsS -o /dev/null -w "web: HTTP %{http_code}\n" http://127.0.0.1/crm-assistant/login
echo "Selesai. Buka: http://<IP-VPS>/crm-assistant/"
