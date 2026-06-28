#!/usr/bin/env bash
# =============================================================================
# Smoke-tests for scripts/generate-preprod-env.sh
#
# Usage:
#   bash scripts/test-generate-preprod-env.sh
#
# Exit 0 — all tests passed.
# Exit 1 — one or more assertions failed.
# =============================================================================

set -euo pipefail

SCRIPT="scripts/generate-preprod-env.sh"
PASS=0
FAIL=0
FAILED_TESTS=()

# ── helpers ──────────────────────────────────────────────────────────────────

ok() {
    echo "  [PASS] $1"
    PASS=$((PASS + 1))
}

fail() {
    echo "  [FAIL] $1"
    FAIL=$((FAIL + 1))
    FAILED_TESTS+=("$1")
}

assert_exit_zero() {
    local label="$1"; shift
    if "$@" > /dev/null 2>&1; then
        ok "$label"
    else
        fail "$label (expected exit 0, got $?)"
    fi
}

assert_exit_nonzero() {
    local label="$1"; shift
    if ! "$@" > /dev/null 2>&1; then
        ok "$label"
    else
        fail "$label (expected non-zero exit, got 0)"
    fi
}

assert_contains() {
    local label="$1"
    local haystack="$2"
    local needle="$3"
    if echo "$haystack" | grep -qF "$needle"; then
        ok "$label"
    else
        fail "$label (expected to find: $needle)"
    fi
}

# ── setup ────────────────────────────────────────────────────────────────────

echo ""
echo "=== Smoke-tests: $SCRIPT ==="
echo ""

if [[ ! -f "$SCRIPT" ]]; then
    echo "ERROR: $SCRIPT not found. Run from project root."
    exit 1
fi

# Minimal required vars for normal runs
BASE_ENV=(
    PREPROD_SECRET_KEY="test-secret-key-for-smoke-test-at-least-50-chars-long"
    PREPROD_DB_URL="postgresql://user:pass@localhost:5432/preprod_db"
    PREPROD_DOMAIN="preprod.example.com"
    PREPROD_SUPERUSER_PASSWORD="s3cr3tP@ss"
)

# ── Test 1: Normal run exits 0 ───────────────────────────────────────────────

echo "--- Test 1: Normal run exits 0 ---"
assert_exit_zero "exit 0 with required vars set" \
    env "${BASE_ENV[@]}" bash "$SCRIPT"

# ── Test 2: Required variables present in output ──────────────────────────────

echo "--- Test 2: Required variables present ---"
OUTPUT=$(env "${BASE_ENV[@]}" bash "$SCRIPT" 2>/dev/null)

REQUIRED_VARS=(
    "SECRET_KEY="
    "DATABASE_URL="
    "DEBUG="
    "ALLOWED_HOSTS="
    "ENVIRONMENT="
    "DJANGO_SUPERUSER_USERNAME="
    "DJANGO_SUPERUSER_EMAIL="
    "DJANGO_SUPERUSER_PASSWORD="
    "JWT_ACCESS_TOKEN_MINUTES="
    "JWT_REFRESH_TOKEN_DAYS="
    "MAX_ACTIVE_SESSIONS="
    "CSRF_TRUSTED_ORIGINS="
    "AI_PROVIDER="
    "EMAIL_HOST="
    "EMAIL_PORT="
    "TIME_ZONE="
)
for var in "${REQUIRED_VARS[@]}"; do
    assert_contains "output contains $var" "$OUTPUT" "$var"
done

# ── Test 3: ENVIRONMENT=preprod in output ─────────────────────────────────────

echo "--- Test 3: ENVIRONMENT=preprod ---"
assert_contains "ENVIRONMENT=preprod" "$OUTPUT" "ENVIRONMENT=preprod"

# ── Test 4: DEBUG=False in output ─────────────────────────────────────────────

echo "--- Test 4: DEBUG=False ---"
assert_contains "DEBUG=False" "$OUTPUT" "DEBUG=False"

# ── Test 5: Required vars propagated correctly ────────────────────────────────

echo "--- Test 5: Required vars propagated ---"
OUTPUT2=$(env \
    PREPROD_SECRET_KEY="my-custom-secret-key-at-least-50-chars-long-here" \
    PREPROD_DB_URL="postgresql://myuser:mypass@myhost:5432/mydb" \
    PREPROD_DOMAIN="staging.mycompany.ru" \
    PREPROD_SUPERUSER_PASSWORD="SuperP@ss99" \
    bash "$SCRIPT" 2>/dev/null)

assert_contains "SECRET_KEY value propagated" \
    "$OUTPUT2" "SECRET_KEY=my-custom-secret-key-at-least-50-chars-long-here"
assert_contains "DATABASE_URL value propagated" \
    "$OUTPUT2" "DATABASE_URL=postgresql://myuser:mypass@myhost:5432/mydb"
assert_contains "ALLOWED_HOSTS value propagated" \
    "$OUTPUT2" "ALLOWED_HOSTS=staging.mycompany.ru"
assert_contains "CSRF_TRUSTED_ORIGINS contains domain" \
    "$OUTPUT2" "CSRF_TRUSTED_ORIGINS=https://staging.mycompany.ru"
assert_contains "DJANGO_SUPERUSER_PASSWORD propagated" \
    "$OUTPUT2" "DJANGO_SUPERUSER_PASSWORD=SuperP@ss99"

# ── Test 6: Optional superuser vars propagated ────────────────────────────────

echo "--- Test 6: Optional superuser vars propagated ---"
OUTPUT3=$(env \
    PREPROD_SECRET_KEY="test-secret-key-for-smoke-test-at-least-50-chars-long" \
    PREPROD_DB_URL="postgresql://user:pass@localhost:5432/preprod_db" \
    PREPROD_DOMAIN="preprod.example.com" \
    PREPROD_SUPERUSER_PASSWORD="s3cr3tP@ss" \
    PREPROD_SUPERUSER_USERNAME="devboss" \
    PREPROD_SUPERUSER_EMAIL="devboss@preprod.example.com" \
    bash "$SCRIPT" 2>/dev/null)

assert_contains "DJANGO_SUPERUSER_USERNAME propagated" \
    "$OUTPUT3" "DJANGO_SUPERUSER_USERNAME=devboss"
assert_contains "DJANGO_SUPERUSER_EMAIL propagated" \
    "$OUTPUT3" "DJANGO_SUPERUSER_EMAIL=devboss@preprod.example.com"

# ── Test 7: Default superuser username when not set ──────────────────────────

echo "--- Test 7: Default superuser username=admin ---"
assert_contains "Default DJANGO_SUPERUSER_USERNAME=admin" \
    "$OUTPUT" "DJANGO_SUPERUSER_USERNAME=admin"

# ── Test 8: Fail-fast — missing PREPROD_SECRET_KEY ───────────────────────────

echo "--- Test 8: Fail-fast when PREPROD_SECRET_KEY is missing ---"
assert_exit_nonzero "exits non-zero without PREPROD_SECRET_KEY" \
    env -u PREPROD_SECRET_KEY \
        PREPROD_DB_URL="postgresql://user:pass@localhost:5432/preprod_db" \
        PREPROD_DOMAIN="preprod.example.com" \
        PREPROD_SUPERUSER_PASSWORD="s3cr3tP@ss" \
    bash "$SCRIPT"

# ── Test 9: Fail-fast — missing PREPROD_DB_URL ────────────────────────────────

echo "--- Test 9: Fail-fast when PREPROD_DB_URL is missing ---"
assert_exit_nonzero "exits non-zero without PREPROD_DB_URL" \
    env PREPROD_SECRET_KEY="test-secret-key-for-smoke-test-at-least-50-chars-long" \
        -u PREPROD_DB_URL \
        PREPROD_DOMAIN="preprod.example.com" \
        PREPROD_SUPERUSER_PASSWORD="s3cr3tP@ss" \
    bash "$SCRIPT"

# ── Test 10: Fail-fast — missing PREPROD_DOMAIN ───────────────────────────────

echo "--- Test 10: Fail-fast when PREPROD_DOMAIN is missing ---"
assert_exit_nonzero "exits non-zero without PREPROD_DOMAIN" \
    env PREPROD_SECRET_KEY="test-secret-key-for-smoke-test-at-least-50-chars-long" \
        PREPROD_DB_URL="postgresql://user:pass@localhost:5432/preprod_db" \
        -u PREPROD_DOMAIN \
        PREPROD_SUPERUSER_PASSWORD="s3cr3tP@ss" \
    bash "$SCRIPT"

# ── Test 11: Fail-fast — missing PREPROD_SUPERUSER_PASSWORD ──────────────────

echo "--- Test 11: Fail-fast when PREPROD_SUPERUSER_PASSWORD is missing ---"
assert_exit_nonzero "exits non-zero without PREPROD_SUPERUSER_PASSWORD" \
    env PREPROD_SECRET_KEY="test-secret-key-for-smoke-test-at-least-50-chars-long" \
        PREPROD_DB_URL="postgresql://user:pass@localhost:5432/preprod_db" \
        PREPROD_DOMAIN="preprod.example.com" \
        -u PREPROD_SUPERUSER_PASSWORD \
    bash "$SCRIPT"

# ── Test 12: Fail-fast — all required vars missing ────────────────────────────

echo "--- Test 12: Fail-fast when all required vars are missing ---"
assert_exit_nonzero "exits non-zero without any required var" \
    env -u PREPROD_SECRET_KEY \
        -u PREPROD_DB_URL \
        -u PREPROD_DOMAIN \
        -u PREPROD_SUPERUSER_PASSWORD \
    bash "$SCRIPT"

# ── Test 13: YANDEX optional vars propagated when provided ───────────────────

echo "--- Test 13: YANDEX optional vars propagated ---"
OUTPUT4=$(env \
    PREPROD_SECRET_KEY="test-secret-key-for-smoke-test-at-least-50-chars-long" \
    PREPROD_DB_URL="postgresql://user:pass@localhost:5432/preprod_db" \
    PREPROD_DOMAIN="preprod.example.com" \
    PREPROD_SUPERUSER_PASSWORD="s3cr3tP@ss" \
    YANDEX_CLOUD_FOLDER_ID="my-folder-42" \
    YANDEX_CLOUD_API_KEY="my-yandex-key-99" \
    bash "$SCRIPT" 2>/dev/null)

assert_contains "YANDEX_CLOUD_FOLDER_ID value propagated" \
    "$OUTPUT4" "YANDEX_CLOUD_FOLDER_ID=my-folder-42"
assert_contains "YANDEX_CLOUD_API_KEY value propagated" \
    "$OUTPUT4" "YANDEX_CLOUD_API_KEY=my-yandex-key-99"

# ── Summary ───────────────────────────────────────────────────────────────────

echo ""
echo "============================================="
echo "Results: $PASS passed, $FAIL failed"
if [[ $FAIL -gt 0 ]]; then
    echo ""
    echo "Failed tests:"
    for t in "${FAILED_TESTS[@]}"; do
        echo "  - $t"
    done
    echo "============================================="
    exit 1
fi
echo "============================================="
