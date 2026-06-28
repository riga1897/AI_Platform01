#!/usr/bin/env python3
"""
check_readme_endpoints.py — verify that every path in openapi/schema.yml
is documented in a markdown table in README.md.

Usage:
    python scripts/check_readme_endpoints.py [--schema PATH] [--readme PATH]

Exit codes:
    0 — all schema paths appear in at least one README table row
    1 — one or more paths are missing (printed to stderr)

How it works:
    1. Parse openapi/schema.yml and collect every path.
    2. Normalise path parameters: /rfq/{id}/ and /org/{org_id}/invite/
       both normalise to use {id} so README can use any param name.
    3. Parse README.md and extract all URL-like strings that appear inside
       markdown table cells (lines of the form "| ... | /some/path/ | ... |").
       This avoids matching endpoints mentioned only in prose or code
       examples — only table rows count as documentation.
    4. Fail with a clear list of any schema paths not found in any table.

When this fails, add the missing endpoint(s) to the API section of
README.md (ideally in the '## 🔌 API-эндпоинты' section), then re-run.
"""

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("PyYAML not found. Install it with: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

# Match any {param_name} placeholder
_PARAM_RE = re.compile(r"\{[^}]+\}")

# Match a URL path inside a markdown table cell.
# Captures anything that starts with / and contains only path-safe chars.
# Designed to match both `/api/v1/foo/` and `/auth/login/` in table rows like:
#   | `POST` | `/auth/login/` | description |
_TABLE_PATH_RE = re.compile(r"(?:^|\|)\s*`?(/(?:[^|`\s`])+/?)(?:`|\s*(?:\||$))")


def normalise(path: str) -> str:
    """Replace every {param_name} with {id} for uniform comparison."""
    return _PARAM_RE.sub("{id}", path)


def extract_table_paths(readme_text: str) -> set[str]:
    """Return normalised paths found inside markdown table rows."""
    paths: set[str] = set()
    for line in readme_text.splitlines():
        # Only consider lines that look like markdown table rows
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        for match in _TABLE_PATH_RE.finditer(stripped):
            raw = match.group(1).rstrip("/") + "/"
            paths.add(normalise(raw))
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--schema",
        default="openapi/schema.yml",
        help="Path to OpenAPI schema YAML file (default: openapi/schema.yml)",
    )
    parser.add_argument(
        "--readme",
        default="README.md",
        help="Path to README file (default: README.md)",
    )
    args = parser.parse_args()

    schema_path = Path(args.schema)
    readme_path = Path(args.readme)

    if not schema_path.exists():
        print(f"ERROR: schema file not found: {schema_path}", file=sys.stderr)
        return 1

    if not readme_path.exists():
        print(f"ERROR: README file not found: {readme_path}", file=sys.stderr)
        return 1

    # ------------------------------------------------------------------
    # 1. Load all paths from OpenAPI schema
    # ------------------------------------------------------------------
    with schema_path.open(encoding="utf-8") as fh:
        schema = yaml.safe_load(fh)

    paths: list[str] = sorted(schema.get("paths", {}).keys())
    if not paths:
        print("ERROR: no paths found in schema — check schema format.", file=sys.stderr)
        return 1

    # ------------------------------------------------------------------
    # 2. Extract documented paths from README markdown tables
    # ------------------------------------------------------------------
    readme_text = readme_path.read_text(encoding="utf-8")
    documented = extract_table_paths(readme_text)

    # ------------------------------------------------------------------
    # 3. Check each schema path
    # ------------------------------------------------------------------
    missing: list[str] = []
    for path in paths:
        norm = normalise(path)
        if norm not in documented:
            missing.append(path)

    # ------------------------------------------------------------------
    # 4. Report
    # ------------------------------------------------------------------
    total = len(paths)
    found = total - len(missing)
    print(f"Checked {total} schema paths against README.md tables.")
    print(f"  In tables: {found}")
    print(f"  Missing:   {len(missing)}")

    if missing:
        print(
            "\nThe following paths from openapi/schema.yml are NOT in any"
            " README.md table row:",
            file=sys.stderr,
        )
        print("", file=sys.stderr)
        for p in missing:
            print(f"  {p}", file=sys.stderr)
        print("", file=sys.stderr)
        print(
            "To fix: add these endpoints to the '## 🔌 API-эндпоинты' section\n"
            "in README.md as table rows, then re-run this script to confirm.",
            file=sys.stderr,
        )
        print(
            f"\n::error::README tables are missing {len(missing)} endpoint(s) from"
            " the OpenAPI schema — see above for the list.",
            file=sys.stderr,
        )
        return 1

    print("OK — all schema paths are documented in README.md tables.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
