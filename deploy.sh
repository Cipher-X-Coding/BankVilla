#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo "Docker Engine with the Docker Compose plugin is required." >&2
  echo "Install Docker on this server, then run this script again." >&2
  exit 1
fi

if [[ ! -f .env ]]; then
  ADMIN_PASSWORD="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
  umask 077
  printf 'ADMIN_PASSWORD=%s\n' "$ADMIN_PASSWORD" > .env
  chmod 600 .env
  printf '\n.env was created with a unique administrator password. Save it somewhere secure:\n%s\n\n' "$ADMIN_PASSWORD"
else
  ADMIN_PASSWORD="$(sed -n 's/^ADMIN_PASSWORD=//p' .env | head -n 1)"
  if [[ ${#ADMIN_PASSWORD} -lt 12 || "$ADMIN_PASSWORD" == replace-* ]]; then
    echo "ADMIN_PASSWORD in .env must be a real, unique secret of at least 12 characters." >&2
    exit 1
  fi
fi

chmod 600 .env
docker compose config --quiet
docker compose up -d --build --remove-orphans

printf '\nBank Villa is starting over HTTP. Open http://SERVER_IP/ in your browser.\n'
printf 'Admin dashboard: http://SERVER_IP/admin\n'
printf 'Check services with: docker compose ps\n'
