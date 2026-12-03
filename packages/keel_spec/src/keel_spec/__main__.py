"""`python -m keel_spec check <file>`: validate a spec file and print its requirements hash."""

from __future__ import annotations

import sys
from pathlib import Path

from keel_spec import SpecLoadError, load_spec, requirements_hash


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "check":
        print("usage: python -m keel_spec check <spec.yaml>", file=sys.stderr)
        return 2
    try:
        spec = load_spec(Path(argv[1]))
    except (SpecLoadError, OSError) as e:
        print(f"INVALID\n{e}", file=sys.stderr)
        return 1
    open_count = sum(q.status == "open" for q in spec.open_questions)
    print(f"OK spec_version {spec.spec_version}, {open_count} open question(s)")
    print(f"requirements hash {requirements_hash(spec)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
