#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo "Docker Engine with the Docker Compose plugin is required." >&2
  echo "Install Docker on this server, then run this script again." >&2
  exit 1
fi

validate_domain() {
  local value="$1"
  local domain_re='^([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$'
  [[ "$value" =~ $domain_re ]]
}

if [[ ! -f .env ]]; then
  DOMAIN="${1:-}"
  if [[ -z "$DOMAIN" ]]; then
    read -r -p "دامنه‌ای که DNS آن به این سرور اشاره می‌کند (مثلاً villa.example.com): " DOMAIN
  fi
  if ! validate_domain "$DOMAIN"; then
    echo "Enter a valid domain name without https:// or a path." >&2
    exit 1
  fi
  if [[ "$DOMAIN" == "example.com" || "$DOMAIN" == "villa.example.com" || "$DOMAIN" == *".example."* ]]; then
    echo "Replace the example domain with your real domain." >&2
    exit 1
  fi

  ADMIN_PASSWORD="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
  umask 077
  printf 'DOMAIN=%s\nADMIN_PASSWORD=%s\n' "$DOMAIN" "$ADMIN_PASSWORD" > .env
  chmod 600 .env
  printf '\n.env was created with a unique administrator password. Save it somewhere secure:\n%s\n\n' "$ADMIN_PASSWORD"
else
  DOMAIN="$(sed -n 's/^DOMAIN=//p' .env | head -n 1)"
  ADMIN_PASSWORD="$(sed -n 's/^ADMIN_PASSWORD=//p' .env | head -n 1)"
  if ! validate_domain "$DOMAIN"; then
    echo "DOMAIN in .env is missing or invalid. Edit .env and use a domain without https:// or a path." >&2
    exit 1
  fi
  if [[ ${#ADMIN_PASSWORD} -lt 12 || "$ADMIN_PASSWORD" == replace-* ]]; then
    echo "ADMIN_PASSWORD in .env must be a real, unique secret of at least 12 characters." >&2
    exit 1
  fi
  if [[ "$DOMAIN" == "example.com" || "$DOMAIN" == "villa.example.com" || "$DOMAIN" == *".example."* ]]; then
    echo "Replace the example domain in .env with your real domain." >&2
    exit 1
  fi
fi

chmod 600 .env

# The deployment only accepts publicly served domains and redirects TLS through Caddy.
docker compose config --quiet
docker compose up -d --build

printf '\nBank Villa is starting at: https://%s\n' "$DOMAIN"
printf 'Admin dashboard: https://%s/admin\n' "$DOMAIN"
printf 'Check services with: docker compose ps\n'
