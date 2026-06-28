#!/usr/bin/env bash
# =============================================================================
# Smoke-tests for scripts/generate-production-env.sh
#
# Usage:
#   bash scripts/test-generate-production-env.sh
#
# Exit 0 — all tests passed.
# Exit 1 — one or more assertions failed.
# =============================================================================

set -euo pipefail

SCRIPT="scripts/generate-production-env.sh"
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

# All required vars for production
BASE_ENV=(
    PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars"
    PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db"
    PROD_DOMAIN="example.com"
    PROD_SUPERUSER_PASSWORD="Pr0dP@ss!"
    PROD_EMAIL_HOST="smtp.example.com"
    PROD_EMAIL_HOST_USER="noreply@example.com"
    PROD_EMAIL_HOST_PASSWORD="email-secret"
    YANDEX_CLOUD_FOLDER_ID="prod-folder-id"
    YANDEX_CLOUD_API_KEY="prod-api-key"
)

# ── Test 1: Normal run exits 0 ───────────────────────────────────────────────

echo "--- Test 1: Normal run exits 0 ---"
assert_exit_zero "exit 0 with all required vars set" \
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
    "YANDEX_CLOUD_FOLDER_ID="
    "YANDEX_CLOUD_API_KEY="
    "EMAIL_HOST="
    "EMAIL_PORT="
    "EMAIL_HOST_USER="
    "EMAIL_HOST_PASSWORD="
    "TIME_ZONE="
)
for var in "${REQUIRED_VARS[@]}"; do
    assert_contains "output contains $var" "$OUTPUT" "$var"
done

# ── Test 3: ENVIRONMENT=prod in output ────────────────────────────────────────

echo "--- Test 3: ENVIRONMENT=prod ---"
assert_contains "ENVIRONMENT=prod" "$OUTPUT" "ENVIRONMENT=prod"

# ── Test 4: DEBUG=False in output ─────────────────────────────────────────────

echo "--- Test 4: DEBUG=False ---"
assert_contains "DEBUG=False" "$OUTPUT" "DEBUG=False"

# ── Test 5: Required vars propagated correctly ────────────────────────────────

echo "--- Test 5: Required vars propagated ---"
OUTPUT2=$(env \
    PROD_SECRET_KEY="my-prod-secret-key-at-least-50-chars-long-for-testing" \
    PROD_DB_URL="postgresql://produser:prodpass@prodhost:5432/proddb" \
    PROD_DOMAIN="mycompany.ru" \
    PROD_SUPERUSER_PASSWORD="Str0ngPr0dP@ss" \
    PROD_EMAIL_HOST="smtp.mycompany.ru" \
    PROD_EMAIL_HOST_USER="noreply@mycompany.ru" \
    PROD_EMAIL_HOST_PASSWORD="email-prod-secret" \
    YANDEX_CLOUD_FOLDER_ID="yc-folder-prod-42" \
    YANDEX_CLOUD_API_KEY="yc-api-key-prod-99" \
    bash "$SCRIPT" 2>/dev/null)

assert_contains "SECRET_KEY value propagated" \
    "$OUTPUT2" "SECRET_KEY=my-prod-secret-key-at-least-50-chars-long-for-testing"
assert_contains "DATABASE_URL value propagated" \
    "$OUTPUT2" "DATABASE_URL=postgresql://produser:prodpass@prodhost:5432/proddb"
assert_contains "ALLOWED_HOSTS contains domain" \
    "$OUTPUT2" "ALLOWED_HOSTS=mycompany.ru"
assert_contains "CSRF_TRUSTED_ORIGINS contains domain" \
    "$OUTPUT2" "CSRF_TRUSTED_ORIGINS=https://mycompany.ru"
assert_contains "DJANGO_SUPERUSER_PASSWORD propagated" \
    "$OUTPUT2" "DJANGO_SUPERUSER_PASSWORD=Str0ngPr0dP@ss"
assert_contains "EMAIL_HOST propagated" \
    "$OUTPUT2" "EMAIL_HOST=smtp.mycompany.ru"
assert_contains "EMAIL_HOST_USER propagated" \
    "$OUTPUT2" "EMAIL_HOST_USER=noreply@mycompany.ru"
assert_contains "EMAIL_HOST_PASSWORD propagated" \
    "$OUTPUT2" "EMAIL_HOST_PASSWORD=email-prod-secret"
assert_contains "YANDEX_CLOUD_FOLDER_ID propagated" \
    "$OUTPUT2" "YANDEX_CLOUD_FOLDER_ID=yc-folder-prod-42"
assert_contains "YANDEX_CLOUD_API_KEY propagated" \
    "$OUTPUT2" "YANDEX_CLOUD_API_KEY=yc-api-key-prod-99"

# ── Test 6: www subdomain added to ALLOWED_HOSTS and CSRF ────────────────────

echo "--- Test 6: www subdomain in ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS ---"
assert_contains "ALLOWED_HOSTS contains www subdomain" \
    "$OUTPUT2" "www.mycompany.ru"
assert_contains "CSRF_TRUSTED_ORIGINS contains www subdomain" \
    "$OUTPUT2" "https://www.mycompany.ru"

# ── Test 7: Optional superuser vars propagated ────────────────────────────────

echo "--- Test 7: Optional superuser vars propagated ---"
OUTPUT3=$(env \
    PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars" \
    PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db" \
    PROD_DOMAIN="example.com" \
    PROD_SUPERUSER_PASSWORD="Pr0dP@ss!" \
    PROD_EMAIL_HOST="smtp.example.com" \
    PROD_EMAIL_HOST_USER="noreply@example.com" \
    PROD_EMAIL_HOST_PASSWORD="email-secret" \
    YANDEX_CLOUD_FOLDER_ID="prod-folder-id" \
    YANDEX_CLOUD_API_KEY="prod-api-key" \
    PROD_SUPERUSER_USERNAME="prodadmin" \
    PROD_SUPERUSER_EMAIL="prodadmin@example.com" \
    bash "$SCRIPT" 2>/dev/null)

assert_contains "DJANGO_SUPERUSER_USERNAME propagated" \
    "$OUTPUT3" "DJANGO_SUPERUSER_USERNAME=prodadmin"
assert_contains "DJANGO_SUPERUSER_EMAIL propagated" \
    "$OUTPUT3" "DJANGO_SUPERUSER_EMAIL=prodadmin@example.com"

# ── Test 8: Default superuser username when not set ──────────────────────────

echo "--- Test 8: Default superuser username=admin ---"
assert_contains "Default DJANGO_SUPERUSER_USERNAME=admin" \
    "$OUTPUT" "DJANGO_SUPERUSER_USERNAME=admin"

# ── Test 9: Fail-fast — missing PROD_SECRET_KEY ───────────────────────────────

echo "--- Test 9: Fail-fast when PROD_SECRET_KEY is missing ---"
assert_exit_nonzero "exits non-zero without PROD_SECRET_KEY" \
    env -u PROD_SECRET_KEY \
        PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db" \
        PROD_DOMAIN="example.com" \
        PROD_SUPERUSER_PASSWORD="Pr0dP@ss!" \
        PROD_EMAIL_HOST="smtp.example.com" \
        PROD_EMAIL_HOST_USER="noreply@example.com" \
        PROD_EMAIL_HOST_PASSWORD="email-secret" \
        YANDEX_CLOUD_FOLDER_ID="prod-folder-id" \
        YANDEX_CLOUD_API_KEY="prod-api-key" \
    bash "$SCRIPT"

# ── Test 10: Fail-fast — missing PROD_DB_URL ──────────────────────────────────

echo "--- Test 10: Fail-fast when PROD_DB_URL is missing ---"
assert_exit_nonzero "exits non-zero without PROD_DB_URL" \
    env PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars" \
        -u PROD_DB_URL \
        PROD_DOMAIN="example.com" \
        PROD_SUPERUSER_PASSWORD="Pr0dP@ss!" \
        PROD_EMAIL_HOST="smtp.example.com" \
        PROD_EMAIL_HOST_USER="noreply@example.com" \
        PROD_EMAIL_HOST_PASSWORD="email-secret" \
        YANDEX_CLOUD_FOLDER_ID="prod-folder-id" \
        YANDEX_CLOUD_API_KEY="prod-api-key" \
    bash "$SCRIPT"

# ── Test 11: Fail-fast — missing PROD_DOMAIN ──────────────────────────────────

echo "--- Test 11: Fail-fast when PROD_DOMAIN is missing ---"
assert_exit_nonzero "exits non-zero without PROD_DOMAIN" \
    env PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars" \
        PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db" \
        -u PROD_DOMAIN \
        PROD_SUPERUSER_PASSWORD="Pr0dP@ss!" \
        PROD_EMAIL_HOST="smtp.example.com" \
        PROD_EMAIL_HOST_USER="noreply@example.com" \
        PROD_EMAIL_HOST_PASSWORD="email-secret" \
        YANDEX_CLOUD_FOLDER_ID="prod-folder-id" \
        YANDEX_CLOUD_API_KEY="prod-api-key" \
    bash "$SCRIPT"

# ── Test 12: Fail-fast — missing PROD_SUPERUSER_PASSWORD ─────────────────────

echo "--- Test 12: Fail-fast when PROD_SUPERUSER_PASSWORD is missing ---"
assert_exit_nonzero "exits non-zero without PROD_SUPERUSER_PASSWORD" \
    env PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars" \
        PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db" \
        PROD_DOMAIN="example.com" \
        -u PROD_SUPERUSER_PASSWORD \
        PROD_EMAIL_HOST="smtp.example.com" \
        PROD_EMAIL_HOST_USER="noreply@example.com" \
        PROD_EMAIL_HOST_PASSWORD="email-secret" \
        YANDEX_CLOUD_FOLDER_ID="prod-folder-id" \
        YANDEX_CLOUD_API_KEY="prod-api-key" \
    bash "$SCRIPT"

# ── Test 13: Fail-fast — missing PROD_EMAIL_HOST ─────────────────────────────

echo "--- Test 13: Fail-fast when PROD_EMAIL_HOST is missing ---"
assert_exit_nonzero "exits non-zero without PROD_EMAIL_HOST" \
    env PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars" \
        PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db" \
        PROD_DOMAIN="example.com" \
        PROD_SUPERUSER_PASSWORD="Pr0dP@ss!" \
        -u PROD_EMAIL_HOST \
        PROD_EMAIL_HOST_USER="noreply@example.com" \
        PROD_EMAIL_HOST_PASSWORD="email-secret" \
        YANDEX_CLOUD_FOLDER_ID="prod-folder-id" \
        YANDEX_CLOUD_API_KEY="prod-api-key" \
    bash "$SCRIPT"

# ── Test 14: Fail-fast — missing PROD_EMAIL_HOST_USER ────────────────────────

echo "--- Test 14: Fail-fast when PROD_EMAIL_HOST_USER is missing ---"
assert_exit_nonzero "exits non-zero without PROD_EMAIL_HOST_USER" \
    env PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars" \
        PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db" \
        PROD_DOMAIN="example.com" \
        PROD_SUPERUSER_PASSWORD="Pr0dP@ss!" \
        PROD_EMAIL_HOST="smtp.example.com" \
        -u PROD_EMAIL_HOST_USER \
        PROD_EMAIL_HOST_PASSWORD="email-secret" \
        YANDEX_CLOUD_FOLDER_ID="prod-folder-id" \
        YANDEX_CLOUD_API_KEY="prod-api-key" \
    bash "$SCRIPT"

# ── Test 15: Fail-fast — missing PROD_EMAIL_HOST_PASSWORD ────────────────────

echo "--- Test 15: Fail-fast when PROD_EMAIL_HOST_PASSWORD is missing ---"
assert_exit_nonzero "exits non-zero without PROD_EMAIL_HOST_PASSWORD" \
    env PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars" \
        PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db" \
        PROD_DOMAIN="example.com" \
        PROD_SUPERUSER_PASSWORD="Pr0dP@ss!" \
        PROD_EMAIL_HOST="smtp.example.com" \
        PROD_EMAIL_HOST_USER="noreply@example.com" \
        -u PROD_EMAIL_HOST_PASSWORD \
        YANDEX_CLOUD_FOLDER_ID="prod-folder-id" \
        YANDEX_CLOUD_API_KEY="prod-api-key" \
    bash "$SCRIPT"

# ── Test 16: Fail-fast — missing YANDEX_CLOUD_FOLDER_ID ─────────────────────

echo "--- Test 16: Fail-fast when YANDEX_CLOUD_FOLDER_ID is missing ---"
assert_exit_nonzero "exits non-zero without YANDEX_CLOUD_FOLDER_ID" \
    env PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars" \
        PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db" \
        PROD_DOMAIN="example.com" \
        PROD_SUPERUSER_PASSWORD="Pr0dP@ss!" \
        PROD_EMAIL_HOST="smtp.example.com" \
        PROD_EMAIL_HOST_USER="noreply@example.com" \
        PROD_EMAIL_HOST_PASSWORD="email-secret" \
        -u YANDEX_CLOUD_FOLDER_ID \
        YANDEX_CLOUD_API_KEY="prod-api-key" \
    bash "$SCRIPT"

# ── Test 17: Fail-fast — missing YANDEX_CLOUD_API_KEY ────────────────────────

echo "--- Test 17: Fail-fast when YANDEX_CLOUD_API_KEY is missing ---"
assert_exit_nonzero "exits non-zero without YANDEX_CLOUD_API_KEY" \
    env PROD_SECRET_KEY="test-prod-secret-key-for-smoke-test-at-least-50-chars" \
        PROD_DB_URL="postgresql://user:pass@localhost:5432/prod_db" \
        PROD_DOMAIN="example.com" \
        PROD_SUPERUSER_PASSWORD="Pr0dP@ss!" \
        PROD_EMAIL_HOST="smtp.example.com" \
        PROD_EMAIL_HOST_USER="noreply@example.com" \
        PROD_EMAIL_HOST_PASSWORD="email-secret" \
        YANDEX_CLOUD_FOLDER_ID="prod-folder-id" \
        -u YANDEX_CLOUD_API_KEY \
    bash "$SCRIPT"

# ── Test 18: Fail-fast — all required vars missing ────────────────────────────

echo "--- Test 18: Fail-fast when all required vars are missing ---"
assert_exit_nonzero "exits non-zero without any required var" \
    env -u PROD_SECRET_KEY \
        -u PROD_DB_URL \
        -u PROD_DOMAIN \
        -u PROD_SUPERUSER_PASSWORD \
        -u PROD_EMAIL_HOST \
        -u PROD_EMAIL_HOST_USER \
        -u PROD_EMAIL_HOST_PASSWORD \
        -u YANDEX_CLOUD_FOLDER_ID \
        -u YANDEX_CLOUD_API_KEY \
    bash "$SCRIPT"

# ── Test 19: Script is idempotent (same inputs → same output) ─────────────────

echo "--- Test 19: Idempotency (same inputs → same output) ---"
RUN1=$(env "${BASE_ENV[@]}" bash "$SCRIPT" 2>/dev/null)
RUN2=$(env "${BASE_ENV[@]}" bash "$SCRIPT" 2>/dev/null)
if [[ "$RUN1" == "$RUN2" ]]; then
    ok "Identical output across two runs with same inputs (idempotent)"
else
    fail "Output differs across two runs with same inputs (not idempotent)"
fi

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
