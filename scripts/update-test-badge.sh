#!/usr/bin/env bash
# =============================================================================
# update-test-badge.sh — counts tests and rewrites the badge in README.md
#
# Usage:
#   bash scripts/update-test-badge.sh
#
# The script runs `pytest --collect-only` (no test execution), parses the
# summary line "N tests collected", and updates the shields.io badge URL on
# the line that starts with "![Tests]" in README.md.
# =============================================================================
set -e

README="README.md"

if [[ ! -f "$README" ]]; then
    echo "ERROR: $README not found" >&2
    exit 1
fi

echo "=== update-test-badge: counting tests ==="

COLLECT_OUTPUT=$(poetry run python -m pytest --collect-only 2>&1) || true

SUMMARY_LINE=$(echo "$COLLECT_OUTPUT" | grep -oE '[0-9]+ tests? collected' | tail -1 || true)

if [[ -z "$SUMMARY_LINE" ]]; then
    echo "WARNING: could not find 'N tests collected' in pytest --collect-only output — badge not updated" >&2
    echo "Tail of output:" >&2
    echo "$COLLECT_OUTPUT" | tail -10 >&2
    exit 0
fi

COUNT=$(echo "$SUMMARY_LINE" | grep -oE '^[0-9]+')

if [[ -z "$COUNT" || ! "$COUNT" =~ ^[0-9]+$ ]]; then
    echo "WARNING: could not extract numeric count from: '$SUMMARY_LINE' — badge not updated" >&2
    exit 0
fi

echo "Test count: $COUNT"

ENCODED="${COUNT}%2B%20%E2%9C%85"

BEFORE=$(grep -c "!\[Tests\](https://img\.shields\.io/badge/Tests-" "$README" || true)

if [[ "$BEFORE" -eq 0 ]]; then
    echo "ERROR: Tests badge not found in $README — cannot update" >&2
    exit 1
fi

sed -i "s|!\[Tests\](https://img\.shields\.io/badge/Tests-[^)]*)|![Tests](https://img.shields.io/badge/Tests-${ENCODED}-brightgreen)|g" "$README"

AFTER=$(grep "!\[Tests\](https://img\.shields\.io/badge/Tests-${ENCODED}-brightgreen" "$README" || true)

if [[ -z "$AFTER" ]]; then
    echo "ERROR: sed ran but the expected badge was not found in $README after update" >&2
    exit 1
fi

echo "Badge updated: $AFTER"
echo "=== update-test-badge: done ==="
