"""`python -m keel_config diff <spec.yaml> --site <scratch site>`: read-only diff of a spec against a scratch site.

Exit codes: 0 the site matches (all "none", nothing blocked); 3 there are changes or blocked requirements;
1 the spec or the site could not be read, or the plan could not be made; 2 usage. Nothing is ever written.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from keel_config.plan import ErpReader, PlanError, compute_plan, render, resolve_implementation
from keel_config.settings import ScratchSettings
from keel_erpnext import ErpClient, ErpError, PasswordAuth, scratch
from keel_erpnext.mapping import map_requirements
from keel_spec import SpecLoadError, load_spec, requirements_hash


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m keel_config")
    sub = parser.add_subparsers(dest="command", required=True)
    diff = sub.add_parser("diff", help="read-only diff of a spec against a scratch site")
    diff.add_argument("spec", type=Path)
    diff.add_argument("--site", required=True, help="scratch site, e.g. scratch-test.localhost")
    args = parser.parse_args(argv)

    try:
        target = scratch(args.site)  # guard first: a refused target never reaches the credentials
        spec = load_spec(args.spec)
        mapping = map_requirements(spec.requirements)
        objects = resolve_implementation(spec, mapping.objects)
        settings = ScratchSettings()  # pyright: ignore[reportCallIssue]
        with ErpClient(target, PasswordAuth(settings.admin_user, settings.admin_password)) as client:
            plan = compute_plan(
                objects,
                ErpReader(client),
                site=args.site,
                requirements_hash=requirements_hash(spec),
                unsupported=mapping.unsupported,
                protected_roles=mapping.protected_roles,
            )
    except (SpecLoadError, OSError) as e:
        print(f"spec: {e}", file=sys.stderr)
        return 1
    except ValidationError as e:  # settings; pydantic never echoes a SecretStr value
        print(f"settings: {e.error_count()} error(s): " + "; ".join(str(x["msg"]) for x in e.errors()), file=sys.stderr)
        return 1
    except (ErpError, PlanError) as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print(render(plan))
    return 3 if plan.changes or plan.blocked else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
