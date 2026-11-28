#!/usr/bin/env bash
# Installer natwatch (Debian/Ubuntu/CentOS/Alpine, butuh python3)
set -e
[ "$(id -u)" -eq 0 ] || { echo "Jalankan sebagai root"; exit 1; }
command -v python3 >/dev/null || { echo "python3 belum terpasang"; exit 1; }

DIR=/opt/natwatch
mkdir -p "$DIR"
cp natwatch.py "$DIR/"
[ -f "$DIR/config.json" ] || cp config.example.json "$DIR/config.json"
chmod 600 "$DIR/config.json"

if command -v systemctl >/dev/null && [ -d /run/systemd/system ]; then
  cat > /etc/systemd/system/natwatch.service <<UNIT
[Unit]
Description=natwatch
After=network-online.target

[Service]
WorkingDirectory=$DIR
Environment=NATWATCH_CONFIG=$DIR/config.json
ExecStart=$(command -v python3) $DIR/natwatch.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  systemctl enable natwatch
  echo "Selesai. Edit $DIR/config.json lalu: systemctl restart natwatch"
else
  echo "systemd tidak ada. Edit $DIR/config.json lalu jalankan:"
  echo "  cd $DIR && nohup python3 natwatch.py > natwatch.log 2>&1 &"
  echo "Agar jalan setelah reboot, tambahkan ke crontab: @reboot cd $DIR && python3 natwatch.py >> natwatch.log 2>&1 &"
fi
