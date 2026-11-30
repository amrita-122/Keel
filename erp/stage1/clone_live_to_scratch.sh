#!/usr/bin/env bash
# Stage-1 probe P01/P12/P20: clone the live Harrison site into a new site on the SCRATCH bench, timing each step.
#
#   erp/stage1/clone_live_to_scratch.sh harrison-clone.localhost
#   erp/stage1/clone_live_to_scratch.sh big-clone.localhost --from-scratch harrison-big.localhost
#
# --from-scratch takes the backup from a site on the SCRATCH bench instead of live (P01: time a clone of a
# seeded site without ever seeding live). Everything else is identical.
#
# Live is only read: `bench backup` writes a backup file inside the live container. The live
# backup's site_config_backup.json (live DB credentials) is never copied. Only the .sql.gz moves,
# through a private temp dir on the Mac, which is deleted on exit. Access used: the Docker socket
# (docker exec / docker cp), which is root over both benches (setup-guide.md, ADR index D-06).
#
# After restore, the clone gets scratch hygiene (brief §7, CLAUDE.md):
#   - email: site config mute_emails=1 and DB default suspend_email_queue=1
#   - scheduler: System Settings enable_scheduler=0 (in the DB, so set after restore) and pause_scheduler=1 (site config)
#   - credentials: Administrator set to the scratch password; every other user's password and every
#     API secret deleted from __Auth and api_key cleared, so no live credential works on the clone
# Timings and checks are written to erp/stage1/evidence/clone-<site>.json.
set -euo pipefail

clone="${1:?usage: clone_live_to_scratch.sh <clone-site>.localhost [--from-scratch <site>.localhost]}"
[[ "$clone" == *.localhost && "$clone" != harrison.localhost ]] || { echo "clone must be a *.localhost name other than harrison.localhost" >&2; exit 2; }
src_bench=live; live_site=harrison.localhost
if [[ "${2:-}" == --from-scratch ]]; then
  src_bench=scratch; live_site="${3:?--from-scratch needs a site}"
  [[ "$live_site" != "$clone" ]] || { echo "source and clone must differ" >&2; exit 2; }
fi
here="$(cd "$(dirname "$0")" && pwd)"; repo="$(cd "$here/../.." && pwd)"; b="$repo/compose/bench.sh"
ev="$here/evidence/clone-${clone%%.localhost}.json"
tmp="$(mktemp -d)"; chmod 700 "$tmp"
trap 'rm -rf "$tmp"; docker exec -u root keel-scratch-backend-1 rm -rf /home/frappe/keel-restore 2>/dev/null || true' EXIT

now() { python3 -c 'import time; print(f"{time.time():.3f}")'; }
declare -a steps=()
step() { local name="$1"; shift; local t0; t0=$(now); "$@"; steps+=("\"$name\": $(python3 -c "print(round($(now)-$t0,2))")"); echo "  $name done"; }

# Scratch credentials only, exported for docker exec -e NAME (values never on a command line).
set -a; # shellcheck disable=SC1091
source "$repo/compose/scratch/.env"; set +a
export DB_PASSWORD ADMIN_PASSWORD

backup_live() {
  "$b" "$src_bench" exec -T backend bench --site "$live_site" backup >/dev/null
  sql="$("$b" "$src_bench" exec -T backend bash -c "ls -t sites/$live_site/private/backups/*-database.sql.gz | head -1")"
  docker cp "keel-$src_bench-backend-1:/home/frappe/frappe-bench/$sql" "$tmp/db.sql.gz" >/dev/null
  echo "$sql" > "$tmp/name"
}
copy_to_scratch() {
  docker exec -u root keel-scratch-backend-1 bash -c "mkdir -p /home/frappe/keel-restore && chown frappe /home/frappe/keel-restore"
  docker cp "$tmp/db.sql.gz" keel-scratch-backend-1:/home/frappe/keel-restore/db.sql.gz >/dev/null
  docker exec -u root keel-scratch-backend-1 chown frappe /home/frappe/keel-restore/db.sql.gz
}
drop_old_clone() {
  if "$b" scratch exec -T backend test -d "sites/$clone"; then
    "$b" scratch exec -T -e DB_PASSWORD backend bash -c 'bench drop-site "$0" --db-root-password "$DB_PASSWORD" --no-backup >/dev/null && rm -rf "archived/sites/$0"' "$clone"
  fi
}
new_site() {  # `bench restore` needs an existing site (v16), so create an empty frappe-only one with its own DB user
  "$b" scratch exec -T -e DB_PASSWORD -e ADMIN_PASSWORD backend bash -c \
    'bench new-site --mariadb-user-host-login-scope=% --db-root-password "$DB_PASSWORD" --admin-password "$ADMIN_PASSWORD" "$0" >/dev/null' "$clone"
}
restore() {
  "$b" scratch exec -T -e DB_PASSWORD backend bash -c \
    'bench --site "$0" restore /home/frappe/keel-restore/db.sql.gz --db-root-password "$DB_PASSWORD" >/dev/null' "$clone"
}
hygiene() {
  "$b" scratch exec -T -e ADMIN_PASSWORD backend bash -c '
    set -e
    bench --site "$0" set-config mute_emails 1 >/dev/null
    bench --site "$0" scheduler pause >/dev/null
    bench --site "$0" scheduler disable >/dev/null
    bench --site "$0" set-admin-password "$ADMIN_PASSWORD" >/dev/null
    bench --site "$0" execute frappe.db.set_default --args "[\"suspend_email_queue\", 1]" >/dev/null
    bench --site "$0" execute frappe.db.sql --args "[\"delete from __Auth where doctype=\x27User\x27 and (fieldname=\x27api_secret\x27 or (fieldname=\x27password\x27 and name!=\x27Administrator\x27))\"]" >/dev/null
    bench --site "$0" execute frappe.db.sql --args "[\"update tabUser set api_key=NULL\"]" >/dev/null
    bench --site "$0" execute frappe.db.commit >/dev/null
    bench --site "$0" clear-cache >/dev/null' "$clone"
}

echo "cloning $live_site -> $clone (scratch)"
t_all=$(now)
step backup_live backup_live
step copy_to_scratch copy_to_scratch
step drop_old_clone drop_old_clone
step new_site new_site
step restore restore
step hygiene hygiene
total=$(python3 -c "print(round($(now)-$t_all,2))")

# ---- checks (each prints one JSON value) ----
login() { printf '%s' "$2" | curl -s -o /dev/null -w "%{http_code}" --max-time 15 -H "Host: $1" \
  --data-urlencode "usr=Administrator" --data-urlencode "pwd@-" "http://127.0.0.1:$3/api/method/login"; }
live_admin="$(set -a; source "$repo/compose/live/.env"; set +a; printf '%s' "$ADMIN_PASSWORD")"
c_live_pw=$(login "$clone" "$live_admin" 8081); unset live_admin
c_scratch_pw=$(login "$clone" "$ADMIN_PASSWORD" 8081)
q() { "$b" scratch exec -T backend bench --site "$clone" execute "$@" 2>/dev/null | tail -1; }
sched=$("$b" scratch exec -T backend bench --site "$clone" scheduler status --format json | tail -1)
muted=$(q frappe.are_emails_muted)
suspended=$(q frappe.db.get_default --args '["suspend_email_queue"]')
user_pw_rows=$(q frappe.db.sql --args "[\"select count(*) from __Auth where doctype='User' and fieldname='password' and name!='Administrator'\"]")
api_keys=$(q frappe.db.sql --args '["select count(*) from tabUser where api_key is not null"]')
wf=$(q frappe.db.get_value --args '["Workflow","PO order","document_type"]')
company=$(q frappe.db.get_value --args '["Company","Town of Harrison","abbr"]')
live_ping=$(curl -s --max-time 10 -H "Host: harrison.localhost" http://127.0.0.1:8080/api/method/ping)
size=$(wc -c < "$tmp/db.sql.gz" | tr -d ' ')

mkdir -p "$here/evidence"
cat > "$ev" <<EOF
{
  "evidence_id": "clone-${clone%%.localhost}@$(date -u +%Y%m%dT%H%M%SZ)",
  "probes": ["P01", "P12", "P20"],
  "source": "$live_site ($src_bench bench)", "target": "$clone (scratch bench)",
  "backup_file": "$(cat "$tmp/name")", "backup_bytes": $size,
  "seconds": { $(IFS=,; echo "${steps[*]}"), "total": $total },
  "checks": {
    "clone_admin_login_with_LIVE_password_http": $c_live_pw,
    "clone_admin_login_with_scratch_password_http": $c_scratch_pw,
    "scheduler_status": $sched,
    "are_emails_muted": "$muted",
    "suspend_email_queue": "$suspended",
    "other_user_password_rows": "$user_pw_rows",
    "users_with_api_key": "$api_keys",
    "workflow_PO_order_doctype": "$wf",
    "company_abbr": "$company",
    "live_still_up": $live_ping
  }
}
EOF
python3 -m json.tool "$ev" >/dev/null
cat "$ev"
