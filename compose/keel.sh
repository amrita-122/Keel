#!/usr/bin/env bash
# Run docker compose for Keel's own Postgres.
#
#   compose/keel.sh up -d       start it
#   compose/keel.sh ps          any other docker compose command
#
# On first run, creates compose/keel/.env with a random password (mode 600). The password is never printed.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
env_file="$here/keel/.env"
if [[ ! -f "$env_file" ]]; then
  umask 077
  { echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)"; echo "KEEL_PG_PORT=5433"; } > "$env_file"
  echo "created $env_file with a random password" >&2
fi
docker compose --env-file "$env_file" -f "$here/keel/compose.yaml" "$@"
