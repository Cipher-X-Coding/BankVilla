#!/usr/bin/env bash
set -Eeuo pipefail

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="/opt/bankvilla"
PROJECT_NAME="$(basename "$SOURCE_DIR" | tr '[:upper:]' '[:lower:]' | sed 's/[^a-z0-9_-]//g')"

if [[ ${EUID} -ne 0 ]]; then
  echo "Run with sudo: sudo ./install-native.sh" >&2
  exit 1
fi
if [[ ! -x /usr/bin/python3 ]]; then
  echo "Python 3.10+ is required. Install it with: apt-get update && apt-get install -y python3" >&2
  exit 1
fi
if ! /usr/bin/python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Python 3.10 or newer is required by this application." >&2
  exit 1
fi
if ! /usr/bin/python3 -c 'import PIL' >/dev/null 2>&1; then
  apt-get update
  apt-get install -y python3-pil
fi
if ! command -v systemctl >/dev/null 2>&1; then
  echo "This installer requires a systemd-based Debian/Ubuntu VPS." >&2
  exit 1
fi

# Stop/remove any previous Compose containers before the application binds port 80.
if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  (cd "$SOURCE_DIR" && docker compose down --remove-orphans)
fi

if ! getent group bankvilla >/dev/null 2>&1; then
  groupadd --system bankvilla
fi
if ! id bankvilla >/dev/null 2>&1; then
  useradd --system --gid bankvilla --home-dir "$APP_DIR" --no-create-home --shell /usr/sbin/nologin bankvilla
fi

install -d -o root -g root -m 0755 "$APP_DIR"
# Deploy the application code but never overwrite persistent local data or secrets.
tar -C "$SOURCE_DIR" \
  --exclude='./.git' --exclude='./.git/*' \
  --exclude='./.env' \
  --exclude='./data' --exclude='./data/*' \
  --exclude='./assets/uploads' --exclude='./assets/uploads/*' \
  --exclude='./backups' --exclude='./backups/*' \
  -cf - . | tar -C "$APP_DIR" -xf -

install -d -o bankvilla -g bankvilla -m 0750 "$APP_DIR/data" "$APP_DIR/assets/uploads"

copy_compose_volume_if_empty() {
  local logical_name="$1" target="$2" volume mountpoint
  [[ -d "$target" ]] || return 0
  if [[ -n "$(find "$target" -mindepth 1 -print -quit)" ]]; then
    return 0
  fi
  volume="$(docker volume ls -q \
    --filter "label=com.docker.compose.project=$PROJECT_NAME" \
    --filter "label=com.docker.compose.volume=$logical_name" | head -n 1 || true)"
  [[ -n "$volume" ]] || return 0
  mountpoint="$(docker volume inspect -f '{{.Mountpoint}}' "$volume")"
  if [[ -d "$mountpoint" ]]; then
    cp -a "$mountpoint"/. "$target"/
    echo "Copied existing Docker volume $volume into $target"
  fi
}

if command -v docker >/dev/null 2>&1; then
  copy_compose_volume_if_empty bankvilla_data "$APP_DIR/data"
  copy_compose_volume_if_empty bankvilla_uploads "$APP_DIR/assets/uploads"
fi

if [[ -f "$SOURCE_DIR/.env" ]]; then
  install -o root -g root -m 0600 "$SOURCE_DIR/.env" "$APP_DIR/.env"
elif [[ ! -f "$APP_DIR/.env" ]]; then
  ADMIN_PASSWORD="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
  printf 'ADMIN_PASSWORD=%s\n' "$ADMIN_PASSWORD" > "$APP_DIR/.env"
  chmod 0600 "$APP_DIR/.env"
  echo "Generated administrator password (save it securely): $ADMIN_PASSWORD"
fi

ADMIN_PASSWORD="$(sed -n 's/^ADMIN_PASSWORD=//p' "$APP_DIR/.env" | head -n 1)"
if [[ ${#ADMIN_PASSWORD} -lt 12 || "$ADMIN_PASSWORD" == replace-* ]]; then
  echo "ADMIN_PASSWORD in $APP_DIR/.env must be a real secret of at least 12 characters." >&2
  exit 1
fi
chown root:root "$APP_DIR/.env"
chmod 0600 "$APP_DIR/.env"
chown -R root:root "$APP_DIR"
chown -R bankvilla:bankvilla "$APP_DIR/data" "$APP_DIR/assets/uploads"
chmod 0750 "$APP_DIR/data" "$APP_DIR/assets/uploads"

cat > /etc/systemd/system/bankvilla.service <<EOF
[Unit]
Description=BankVilla website and booking service
After=network.target

[Service]
Type=simple
User=bankvilla
Group=bankvilla
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
Environment=HOST=0.0.0.0
Environment=PORT=80
ExecStart=/usr/bin/python3 $APP_DIR/server.py
Restart=on-failure
RestartSec=3
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=$APP_DIR/data $APP_DIR/assets/uploads

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now bankvilla.service
systemctl restart bankvilla.service

printf '\nBankVilla service is installed and listening on HTTP port 80.\n'
printf 'Open: http://SERVER_IP/\nAdmin: http://SERVER_IP/admin\n'
printf 'Service status: systemctl status bankvilla --no-pager\n'
printf 'Logs: journalctl -u bankvilla -f\n'
printf 'Persistent files: %s/data and %s/assets/uploads\n' "$APP_DIR" "$APP_DIR"
