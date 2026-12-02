# Deploy ke VPS (Ubuntu 24.04)

```
browser -> Nginx (80/443) -> gunicorn/Flask (127.0.0.1:5000) -> uvicorn/FastAPI (127.0.0.1:8000) -> Postgres + Gemini
```
Hanya Nginx yang terbuka ke internet. WhatsApp tetap simulasi.

Ganti `IP_VPS` dengan IP server. Jangan membagikan password atau private key ke siapa pun.

## 1. Masuk ke server (dari laptop)
```bash
ssh root@IP_VPS
```
Bila penyedia VPS memberi user selain `root`, masuk dengan user itu lalu jalankan `sudo -i`.

## 2. Beri server akses baca ke repo private (di server)
```bash
apt-get update && apt-get install -y git
useradd -m -s /bin/bash crm
sudo -u crm -H ssh-keygen -t ed25519 -f /home/crm/.ssh/id_ed25519 -N ""
cat /home/crm/.ssh/id_ed25519.pub
```
Salin baris hasil `cat` (kunci **publik**). Di GitHub: repo → **Settings → Deploy keys → Add deploy key** → tempel, beri nama `vps`,
**jangan** centang *Allow write access*.

## 3. Clone
```bash
mkdir -p /opt/nusantara-crm && chown crm:crm /opt/nusantara-crm
sudo -u crm -H git clone git@github.com:B512-Detta/nusantara-crmassistant.git /opt/nusantara-crm
```
Saat ditanya `Are you sure you want to continue connecting`, cocokkan fingerprint dengan halaman
"GitHub's SSH key fingerprints" di dokumentasi GitHub, lalu ketik `yes`.

## 4. Salin `.env` (dari **laptop**, terminal baru, di folder repo)
```bash
scp .env root@IP_VPS:/opt/nusantara-crm/.env
```
`FRONTEND_SECRET_KEY`, `INTERNAL_API_KEY`, dan `BACKEND_URL` disesuaikan otomatis oleh skrip pemasangan.

## 5. Pasang (di server)
```bash
cd /opt/nusantara-crm
bash deploy/install.sh
```
Berhasil bila di akhir muncul `{"status":"ok",...}` dan `web: HTTP 200`.
Buka `http://IP_VPS/crm-assistant/`. Bila tidak terbuka, cek firewall di panel penyedia VPS (port 80 dan 443).

## 6. Sebelum alamat dibagikan
1. Login admin → **Maintenance User** → ganti password admin.
2. Buat akun **sales** per orang.

## 7. HTTPS tanpa membeli domain (disarankan)
1. Buat subdomain gratis di https://www.duckdns.org dan arahkan ke IP VPS.
2. Di server:
```bash
cd /opt/nusantara-crm
bash deploy/https.sh namamu.duckdns.org
```
Tanpa HTTPS, password login terkirim tanpa enkripsi.

## Perintah harian
| Keperluan | Perintah (di server, sebagai root) |
|---|---|
| Ambil update dari `main` | `cd /opt/nusantara-crm && bash deploy/update.sh` |
| Status | `systemctl status crm-backend crm-frontend` |
| Log error | `journalctl -u crm-backend -n 50 --no-pager` (ganti `crm-frontend` untuk web) |
| Restart | `systemctl restart crm-backend crm-frontend` |
| Matikan | `systemctl stop crm-backend crm-frontend` |
| Log WA simulasi | `tail /opt/nusantara-crm/data/output/wa_log.jsonl` |

## Catatan
- Server memakai database yang sama dengan laptop developer: user dan riwayat chat terlihat di keduanya.
- Kuota Gemini tier gratis terbatas; banyak pemakai bersamaan bisa memunculkan error kuota.
- Periksa masa aktif VPS sebelum hari demo.
