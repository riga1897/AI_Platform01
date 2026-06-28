#!/usr/bin/env bash
# =============================================================================
# check-test-badge.sh — verify README test badge is within tolerance of actual count
#
# Usage:
#   bash scripts/check-test-badge.sh [--threshold N]
#
# Counts "def test_" in test source directories (no database required) and
# compares with the number embedded in the shields.io badge in README.md.
#
# Fails (exit 1) when |badge_count - actual_count| > THRESHOLD.
# Default THRESHOLD=100 (accounts for parametrize expansion).
#
# To fix a failing check: run   bash scripts/update-test-badge.sh
# =============================================================================
set -euo pipefail

THRESHOLD=100
README="README.md"

# Parse optional --threshold argument
while [[ $# -gt 0 ]]; do
    case "$1" in
        --threshold)
            THRESHOLD="${2:?--threshold requires a value}"
            shift 2
            ;;
        *)
            echo "Unknown argument: $1" >&2
            exit 1
            ;;
    esac
done

# --------------------------------------------------------------------------
# 1. Count "def test_" lines in known test directories
# --------------------------------------------------------------------------
TEST_DIRS=(
    network/
    ai_assistant/
    data_sync/
    marketplace_hub/
    payments/
    tests/
)

ACTUAL=0
for dir in "${TEST_DIRS[@]}"; do
    if [[ -d "$dir" ]]; then
        count=$(grep -r "def test_" --include="*.py" "$dir" 2>/dev/null | wc -l || true)
        ACTUAL=$((ACTUAL + count))
    fi
done

if [[ "$ACTUAL" -eq 0 ]]; then
    echo "ERROR: found 0 test functions — check TEST_DIRS in this script" >&2
    exit 1
fi

echo "Actual test count (grep 'def test_'): $ACTUAL"

# --------------------------------------------------------------------------
# 2. Extract badge count from README.md
# --------------------------------------------------------------------------
if [[ ! -f "$README" ]]; then
    echo "ERROR: $README not found" >&2
    exit 1
fi

BADGE_LINE=$(grep -oP '!\[Tests\]\(https://img\.shields\.io/badge/Tests-\K[0-9]+' "$README" || true)

if [[ -z "$BADGE_LINE" ]]; then
    echo "ERROR: could not extract a numeric test count from the Tests badge in $README" >&2
    echo "  Expected a line like: ![Tests](https://img.shields.io/badge/Tests-1843%2B...)" >&2
    exit 1
fi

BADGE_COUNT="$BADGE_LINE"
echo "Badge count (from README.md):        $BADGE_COUNT"

# --------------------------------------------------------------------------
# 3. Compare
# --------------------------------------------------------------------------
DIFF=$(( ACTUAL - BADGE_COUNT ))
ABS_DIFF=${DIFF#-}   # absolute value via strip leading minus

echo "Difference: $ABS_DIFF (threshold: $THRESHOLD)"

if [[ "$ABS_DIFF" -gt "$THRESHOLD" ]]; then
    echo ""
    echo "::error::Test badge is out of date: README says ${BADGE_COUNT}+, actual count is ${ACTUAL} (diff ${ABS_DIFF} > threshold ${THRESHOLD})."
    echo "         Run  bash scripts/update-test-badge.sh  to update, then commit README.md."
    exit 1
fi

echo "OK — badge is within tolerance (diff ${ABS_DIFF} ≤ ${THRESHOLD})."
