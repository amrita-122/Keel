#!/usr/bin/env bash
# Set a bench's MariaDB root password to DB_PASSWORD from compose/<bench>/.env, when the old one is lost.
# Stops the bench's db, starts a temporary MariaDB on the same data volume with --skip-grant-tables and
# --skip-networking (no network at all, so nothing can connect while checks are off), runs ALTER USER for
# every root account, removes the temporary container and starts db again. The password is passed as an
# environment variable and never printed.
#
#   compose/reset-db-root.sh scratch
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
bench="${1:?usage: reset-db-root.sh <live|scratch>}"
case "$bench" in live|scratch) ;; *) echo "unknown bench: $bench" >&2; exit 2 ;; esac
set -a; # shellcheck disable=SC1090
source "$here/$bench/.env"; set +a
: "${DB_PASSWORD:?DB_PASSWORD not set}"
# RESET_TO (test use only) sets a different value than .env, to prove the reset really changes the password.
new="${RESET_TO:-$DB_PASSWORD}"
[[ "$new" =~ ^[A-Za-z0-9]+$ ]] || { echo "password must be alphanumeric (it is placed inside SQL)" >&2; exit 2; }

volume="keel-${bench}_db-data"
image="$(docker inspect --format '{{.Config.Image}}' "keel-${bench}-db-1")"
tmp="keel-${bench}-dbfix"
docker volume inspect "$volume" >/dev/null

"$here/bench.sh" "$bench" stop db
trap 'docker rm -f "$tmp" >/dev/null 2>&1 || true; "$here/bench.sh" "$bench" start db' EXIT
docker run -d --name "$tmp" --network none -v "$volume:/var/lib/mysql" "$image" \
  --skip-grant-tables --skip-networking >/dev/null
ok=0; for _ in $(seq 1 60); do docker exec "$tmp" mariadb -uroot -e "select 1" >/dev/null 2>&1 && { ok=1; break; }; sleep 1; done
[[ $ok == 1 ]] || { echo "temporary MariaDB did not become ready" >&2; exit 1; }
# Accounts verified on MariaDB 11.8 (frappe_docker): 'root'@'%' and 'root'@'localhost'.
export NEWPW="$new"  # -e NEWPW (no value) keeps it off the host command line
docker exec -i -e NEWPW "$tmp" bash -c 'printf "FLUSH PRIVILEGES;\nALTER USER IF EXISTS \x27root\x27@\x27%%\x27 IDENTIFIED BY \x27%s\x27;\nALTER USER IF EXISTS \x27root\x27@\x27localhost\x27 IDENTIFIED BY \x27%s\x27;\n" "$NEWPW" "$NEWPW" | mariadb -uroot'
echo "root password reset for $bench"
