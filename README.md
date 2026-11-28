# natwatch

Monitor ringan untuk **VPS NAT**: cek uptime situs/port, pantau CPU/RAM/disk, kirim alert ke Telegram, dan bisa dikontrol lewat bot.

- Hanya butuh **Python 3.8+**, tanpa dependency (`pip install` tidak perlu)
- **Tidak butuh port masuk**: bot memakai long polling, semua koneksi outbound
- RAM kecil (~15 MB), cocok untuk VPS 128-512 MB
- Bisa jalan dengan systemd, Docker, atau `nohup`

## Fitur

| Fitur | Keterangan |
|---|---|
| Check HTTP | Cek URL, down jika error/status >= 400 |
| Check TCP | Cek `host:port` terbuka atau tidak |
| Resource | Alert jika CPU/RAM/disk melewati batas |
| Anti false alarm | Alert baru dikirim setelah `retries` kali gagal berturut-turut |
| Bot Telegram | `/status`, `/stats`, `/ping`, `/help` (hanya untuk chat_id kamu) |
| Web status | Opsional, JSON di port pilihanmu |

## Instalasi

```bash
git clone https://github.com/hf7509317-commits!
/natwatch.git
cd natwatch
sudo ./install.sh
sudo nano /opt/natwatch/config.json
sudo systemctl restart natwatch
```

### Membuat bot Telegram
1. Chat **@BotFather**, kirim `/newbot`, simpan token.
2. Kirim pesan apa saja ke bot kamu, lalu buka `https://api.telegram.org/bot<TOKEN>/getUpdates` untuk melihat `chat.id`.
3. Isi `token` dan `chat_id` di `config.json` (atau lewat env `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`).

## Tanpa systemd / tanpa root

```bash
cp config.example.json config.json
nano config.json
nohup python3 natwatch.py > natwatch.log 2>&1 &
```

## Docker

```bash
docker build -t natwatch .
docker run -d --name natwatch --restart always \
  -v $(pwd)/config.json:/app/config.json:ro natwatch
```

## Konfigurasi

| Key | Default | Keterangan |
|---|---|---|
| `interval` | 60 | Jeda antar siklus (detik) |
| `retries` | 2 | Gagal berapa kali sebelum alert |
| `thresholds` | 90/90/90 | Batas `cpu`, `mem`, `disk` dalam persen |
| `web.enabled` | false | Aktifkan halaman JSON status |
| `web.port` | 8080 | Pakai port publik NAT yang kamu punya |
| `checks[]` | - | `name`, `type` (`http`/`tcp`), `target`, `timeout` |

## Catatan VPS NAT
- Bot dan alert **tidak** perlu port publik.
- Kalau mau aktifkan `web`, gunakan salah satu port yang di-forward provider, dan sebaiknya bind ke `127.0.0.1` lalu lewatkan Cloudflare Tunnel.
- Jangan commit `config.json` (sudah ada di `.gitignore`).

## Lisensi
MIT
