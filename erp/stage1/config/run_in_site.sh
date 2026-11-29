#!/usr/bin/env bash
# Run a one-off stage-1 config script inside a bench's backend container, with frappe connected to one site.
#
#   erp/stage1/config/run_in_site.sh scratch harrison-d14.localhost erp/stage1/config/d14_budget_checks.py
#   erp/stage1/config/run_in_site.sh live harrison.localhost erp/stage1/config/d14_budget_checks.py --live-write
#
# Live needs the extra --live-write flag, given only for a change Amrita approved for live (CLAUDE.md:
# live writes only when asked). The script is copied to a temp path in the container and removed afterwards.
set -euo pipefail

bench="${1:?usage: run_in_site.sh <live|scratch> <site> <script.py> [--live-write]}"; site="${2:?site}"; script="${3:?script}"
case "$bench" in
  scratch) [[ "$site" != harrison.localhost ]] || { echo "harrison.localhost is the live site name" >&2; exit 2; } ;;
  live) [[ "${4:-}" == --live-write ]] || { echo "refusing to write to live without --live-write" >&2; exit 2; } ;;
  *) echo "unknown bench: $bench" >&2; exit 2 ;;
esac
[[ -f "$script" ]] || { echo "no such script: $script" >&2; exit 2; }

container="keel-$bench-backend-1"
dest="/tmp/keel-$(basename "$script")"
docker cp "$script" "$container:$dest" >/dev/null
trap 'docker exec -u root "$container" rm -f "$dest"' EXIT
docker exec -w /home/frappe/frappe-bench/sites -e KEEL_SITE="$site" -e KEEL_SCRIPT="$dest" "$container" \
  /home/frappe/frappe-bench/env/bin/python -c '
import os, frappe
frappe.init(site=os.environ["KEEL_SITE"]); frappe.connect()
frappe.set_user("Administrator")
try:
    exec(compile(open(os.environ["KEEL_SCRIPT"]).read(), os.environ["KEEL_SCRIPT"], "exec"), {"__name__": "__keel__"})
finally:
    frappe.destroy()'
