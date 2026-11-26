#!/usr/bin/env bash
# Run docker compose for one Keel bench with the pinned frappe_docker files.
#
#   compose/bench.sh live up -d          start the live bench
#   compose/bench.sh live ps             any other docker compose command
#   compose/bench.sh live new-site harrison.localhost
#
# Passwords are read from compose/<bench>/.env into this process only. They are never printed
# and never put on the host command line (they reach the container as environment variables).
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
bench="${1:?usage: bench.sh <live|scratch> <compose args... | new-site SITE>}"
shift
case "$bench" in live|scratch) ;; *) echo "unknown bench: $bench (use live or scratch)" >&2; exit 2 ;; esac

env_file="$here/$bench/.env"
[[ -f "$env_file" ]] || { echo "missing $env_file (copy $bench/env.example and fill it in)" >&2; exit 2; }

files=(
  -f "$here/frappe_docker/compose.yaml"
  -f "$here/frappe_docker/overrides/compose.mariadb.yaml"
  -f "$here/frappe_docker/overrides/compose.redis.yaml"
  -f "$here/keel-arm64.yaml"
)
# Only the live bench publishes the frontend port directly. The scratch bench is reached through its gateway.
[[ "$bench" == live ]] && files+=(-f "$here/frappe_docker/overrides/compose.noproxy.yaml")
[[ -f "$here/$bench/compose.override.yaml" ]] && files+=(-f "$here/$bench/compose.override.yaml")

compose() { docker compose --project-name "keel-$bench" --env-file "$env_file" "${files[@]}" "$@"; }

if [[ "${1:-}" == "new-site" ]]; then
  site="${2:?usage: bench.sh $bench new-site SITE}"
  set -a; # shellcheck disable=SC1090
  source "$env_file"; set +a
  : "${DB_PASSWORD:?DB_PASSWORD not set in $env_file}" "${ADMIN_PASSWORD:?ADMIN_PASSWORD not set in $env_file}"
  # -e NAME (no value) copies the variable from this process, so the secret never appears in argv or ps output.
  compose exec -T -e DB_PASSWORD -e ADMIN_PASSWORD backend bash -c \
    'bench new-site --mariadb-user-host-login-scope=% --db-root-password "$DB_PASSWORD" --admin-password "$ADMIN_PASSWORD" --install-app erpnext "$0"' \
    "$site"
else
  compose "$@"
fi
