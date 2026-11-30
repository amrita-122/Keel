#!/usr/bin/env bash
# Stage-1 probe P08: create an EMPTY ERPNext site on the SCRATCH bench (setup wizard not run), timing it.
#
#   erp/stage1/new_empty_site.sh company-probe.localhost
#
# Scratch only: refuses the live site name and only ever runs `compose/bench.sh scratch`. An existing site of the
# same name is dropped first. Email muted and scheduler paused/disabled, as for clones. Scratch credentials only.
set -euo pipefail

site="${1:?usage: new_empty_site.sh <site>.localhost}"
[[ "$site" == *.localhost && "$site" != harrison.localhost ]] || { echo "site must be a *.localhost name other than harrison.localhost" >&2; exit 2; }
here="$(cd "$(dirname "$0")" && pwd)"; repo="$(cd "$here/../.." && pwd)"; b="$repo/compose/bench.sh"
set -a; # shellcheck disable=SC1091
source "$repo/compose/scratch/.env"; set +a
export DB_PASSWORD ADMIN_PASSWORD

t0=$(python3 -c 'import time; print(time.time())')
if "$b" scratch exec -T backend test -d "sites/$site"; then
  "$b" scratch exec -T -e DB_PASSWORD backend bash -c 'bench drop-site "$0" --db-root-password "$DB_PASSWORD" --no-backup >/dev/null && rm -rf "archived/sites/$0"' "$site"
fi
"$b" scratch exec -T -e DB_PASSWORD -e ADMIN_PASSWORD backend bash -c '
  set -e
  bench new-site --mariadb-user-host-login-scope=% --db-root-password "$DB_PASSWORD" --admin-password "$ADMIN_PASSWORD" --install-app erpnext "$0" >/dev/null
  bench --site "$0" set-config mute_emails 1 >/dev/null
  bench --site "$0" scheduler pause >/dev/null
  bench --site "$0" scheduler disable >/dev/null
  bench --site "$0" execute frappe.db.set_default --args "[\"suspend_email_queue\", 1]" >/dev/null
  bench --site "$0" execute frappe.db.commit >/dev/null' "$site"
python3 -c "import time; print(f'seconds={time.time()-$t0:.1f}')"
