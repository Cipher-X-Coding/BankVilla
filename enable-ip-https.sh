#!/usr/bin/env bash
set -Eeuo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "Run with sudo: sudo ./enable-ip-https.sh PUBLIC_IPV4" >&2
  exit 1
fi
if [[ $# -ne 1 ]]; then
  echo "Usage: sudo ./enable-ip-https.sh PUBLIC_IPV4" >&2
  exit 1
fi
if ! systemctl cat bankvilla.service >/dev/null 2>&1; then
  echo "Install the native service first with: sudo ./install-native.sh" >&2
  exit 1
fi
if ! command -v curl >/dev/null 2>&1 || ! command -v sha256sum >/dev/null 2>&1; then
  echo "curl and sha256sum are required. On Debian/Ubuntu: sudo apt install -y curl coreutils" >&2
  exit 1
fi

PUBLIC_IP="$1"
if ! python3 - "$PUBLIC_IP" <<'PY'
import ipaddress, sys
try:
    address = ipaddress.ip_address(sys.argv[1])
    valid = address.version == 4 and address.is_global
except ValueError:
    valid = False
raise SystemExit(0 if valid else 1)
PY
then
  echo "Provide the server's public IPv4 address (not a private/LAN IP)." >&2
  exit 1
fi

case "$(uname -m)" in
  x86_64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) echo "Unsupported CPU architecture: $(uname -m)" >&2; exit 1 ;;
esac

CADDY_VERSION=2.11.7
ASSET="caddy_${CADDY_VERSION}_linux_${ARCH}.tar.gz"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
BASE_URL="https://github.com/caddyserver/caddy/releases/download/v${CADDY_VERSION}"
curl -fsSL --retry 3 "$BASE_URL/$ASSET" -o "$TMP_DIR/$ASSET"
curl -fsSL --retry 3 "$BASE_URL/caddy_${CADDY_VERSION}_checksums.txt" -o "$TMP_DIR/checksums.txt"
CHECKSUM_LINE="$(grep -E "^[[:xdigit:]]{64}[[:space:]]+\*?${ASSET}$" "$TMP_DIR/checksums.txt" || true)"
if [[ -z "$CHECKSUM_LINE" ]]; then
  echo "Could not find the expected Caddy archive checksum." >&2
  exit 1
fi
printf '%s\n' "$CHECKSUM_LINE" | (cd "$TMP_DIR" && sha256sum --check --status -)
tar -xzf "$TMP_DIR/$ASSET" -C "$TMP_DIR" caddy
install -o root -g root -m 0755 "$TMP_DIR/caddy" /usr/local/bin/caddy

if ! getent group caddy >/dev/null 2>&1; then
  groupadd --system caddy
fi
if ! id caddy >/dev/null 2>&1; then
  useradd --system --gid caddy --home-dir /var/lib/bankvilla-caddy --no-create-home --shell /usr/sbin/nologin caddy
fi
install -d -o caddy -g caddy -m 0750 /var/lib/bankvilla-caddy /var/lib/bankvilla-caddy/config
install -d -o root -g root -m 0755 /etc/bankvilla

cat > /etc/bankvilla/Caddyfile <<EOF
{
  default_sni $PUBLIC_IP
}

$PUBLIC_IP {
  tls {
    issuer acme {
      profile shortlived
    }
  }
  reverse_proxy 127.0.0.1:4175
}
EOF
chmod 0644 /etc/bankvilla/Caddyfile

cat > /etc/systemd/system/bankvilla.service.d-https.tmp <<EOF
[Service]
Environment=HOST=127.0.0.1
Environment=PORT=4175
AmbientCapabilities=
CapabilityBoundingSet=
EOF
install -d -o root -g root -m 0755 /etc/systemd/system/bankvilla.service.d
install -o root -g root -m 0644 /etc/systemd/system/bankvilla.service.d-https.tmp /etc/systemd/system/bankvilla.service.d/https.conf
rm -f /etc/systemd/system/bankvilla.service.d-https.tmp

cat > /etc/systemd/system/bankvilla-caddy.service <<'EOF'
[Unit]
Description=Caddy HTTPS proxy for BankVilla IP address
After=network-online.target bankvilla.service
Wants=network-online.target

[Service]
Type=notify
User=caddy
Group=caddy
Environment=XDG_DATA_HOME=/var/lib/bankvilla-caddy
Environment=XDG_CONFIG_HOME=/var/lib/bankvilla-caddy/config
ExecStart=/usr/local/bin/caddy run --environ --config /etc/bankvilla/Caddyfile --adapter caddyfile
ExecReload=/usr/local/bin/caddy reload --config /etc/bankvilla/Caddyfile --adapter caddyfile
Restart=on-failure
RestartSec=3s
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
LimitNOFILE=1048576
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=/var/lib/bankvilla-caddy

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl restart bankvilla.service
systemctl enable --now bankvilla-caddy.service

mkdir -p /etc/bankvilla
printf '%s\n' "$PUBLIC_IP" > /etc/bankvilla/public-ip
chmod 0644 /etc/bankvilla/public-ip

cat <<EOF

Caddy is configured to obtain and automatically renew a short-lived public TLS certificate for $PUBLIC_IP.
Allow inbound TCP ports 80 and 443 in the VPS firewall/security group.
Open: https://$PUBLIC_IP/
Admin: https://$PUBLIC_IP/admin
Check certificate/service logs with: journalctl -u bankvilla-caddy -f
EOF
