#!/usr/bin/env bash
# Ambil versi terbaru dari GitHub lalu pasang ulang.   cd /opt/nusantara-crm && bash deploy/update.sh
set -euo pipefail
cd /opt/nusantara-crm
sudo -u crm -H git pull --ff-only
exec bash deploy/install.sh
