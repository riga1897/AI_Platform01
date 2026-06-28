#!/usr/bin/env bash
# =============================================================================
# Smoke-tests for scripts/generate-docker-env.sh
#
# Usage:
#   bash scripts/test-generate-docker-env.sh
#
# Exit 0 — all tests passed.
# Exit 1 — one or more assertions failed.
# =============================================================================

set -euo pipefail

SCRIPT="scripts/generate-docker-env.sh"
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

# ── Test 1: Normal run exits 0 ───────────────────────────────────────────────

echo "--- Test 1: Normal run exits 0 ---"
assert_exit_zero "exit 0 with required vars set" \
    env YANDEX_CLOUD_FOLDER_ID="test-folder-id" \
        YANDEX_CLOUD_API_KEY="test-api-key" \
    bash "$SCRIPT"

# ── Test 2: SECRET_KEY length ≥ 50 chars ─────────────────────────────────────

echo "--- Test 2: SECRET_KEY length ≥ 50 ---"
OUTPUT=$(env YANDEX_CLOUD_FOLDER_ID="test-folder-id" \
              YANDEX_CLOUD_API_KEY="test-api-key" \
         bash "$SCRIPT" 2>/dev/null)

SK_LINE=$(echo "$OUTPUT" | grep '^SECRET_KEY=')
SK_VALUE="${SK_LINE#SECRET_KEY=}"
SK_LEN=${#SK_VALUE}
if [[ $SK_LEN -ge 50 ]]; then
    ok "SECRET_KEY length is $SK_LEN (≥ 50)"
else
    fail "SECRET_KEY too short: length=$SK_LEN (expected ≥ 50)"
fi

# ── Test 3: Required variables present in output ──────────────────────────────

echo "--- Test 3: Required variables present ---"
REQUIRED_VARS=(
    "SECRET_KEY="
    "DATABASE_URL="
    "DEBUG="
    "ALLOWED_HOSTS="
    "ENVIRONMENT="
    "CELERY_BROKER_URL="
    "YANDEX_CLOUD_FOLDER_ID="
    "YANDEX_CLOUD_API_KEY="
    "DJANGO_SUPERUSER_USERNAME="
    "DJANGO_SUPERUSER_EMAIL="
    "AI_PROVIDER="
    "JWT_ACCESS_TOKEN_MINUTES="
    "JWT_REFRESH_TOKEN_DAYS="
    "MAX_ACTIVE_SESSIONS="
    "CSRF_TRUSTED_ORIGINS="
    "CORS_ALLOWED_ORIGINS="
)
for var in "${REQUIRED_VARS[@]}"; do
    assert_contains "output contains $var" "$OUTPUT" "$var"
done

# ── Test 4: YANDEX vars propagated correctly ──────────────────────────────────

echo "--- Test 4: YANDEX vars propagated ---"
OUTPUT2=$(env YANDEX_CLOUD_FOLDER_ID="my-folder-42" \
               YANDEX_CLOUD_API_KEY="my-secret-key-99" \
          bash "$SCRIPT" 2>/dev/null)

assert_contains "YANDEX_CLOUD_FOLDER_ID value propagated" \
    "$OUTPUT2" "YANDEX_CLOUD_FOLDER_ID=my-folder-42"
assert_contains "YANDEX_CLOUD_API_KEY value propagated" \
    "$OUTPUT2" "YANDEX_CLOUD_API_KEY=my-secret-key-99"

# ── Test 5: Custom DATABASE_URL via DOCKER_DB_URL ─────────────────────────────

echo "--- Test 5: Custom DOCKER_DB_URL propagated ---"
CUSTOM_DB="postgresql://myuser:mypass@myhost:5432/mydb"
OUTPUT3=$(env YANDEX_CLOUD_FOLDER_ID="test-folder-id" \
               YANDEX_CLOUD_API_KEY="test-api-key" \
               DOCKER_DB_URL="$CUSTOM_DB" \
          bash "$SCRIPT" 2>/dev/null)
assert_contains "Custom DOCKER_DB_URL in output" "$OUTPUT3" "DATABASE_URL=$CUSTOM_DB"

# ── Test 6: Default DATABASE_URL when DOCKER_DB_URL not set ──────────────────

echo "--- Test 6: Default DATABASE_URL applied ---"
assert_contains "Default DATABASE_URL applied" \
    "$OUTPUT" "DATABASE_URL=postgresql://ai_platform_user:ai_platform_password@db:5432/ai_platform_db"

# ── Test 7: Custom superuser vars propagated ──────────────────────────────────

echo "--- Test 7: Custom superuser vars propagated ---"
OUTPUT4=$(env YANDEX_CLOUD_FOLDER_ID="f" \
               YANDEX_CLOUD_API_KEY="k" \
               DOCKER_SUPERUSER_USERNAME="boss" \
               DOCKER_SUPERUSER_EMAIL="boss@corp.com" \
               DOCKER_SUPERUSER_PASSWORD="s3cr3t" \
          bash "$SCRIPT" 2>/dev/null)
assert_contains "DJANGO_SUPERUSER_USERNAME propagated" \
    "$OUTPUT4" "DJANGO_SUPERUSER_USERNAME=boss"
assert_contains "DJANGO_SUPERUSER_EMAIL propagated" \
    "$OUTPUT4" "DJANGO_SUPERUSER_EMAIL=boss@corp.com"
assert_contains "DJANGO_SUPERUSER_PASSWORD propagated" \
    "$OUTPUT4" "DJANGO_SUPERUSER_PASSWORD=s3cr3t"

# ── Test 8: Fail-fast — missing YANDEX_CLOUD_FOLDER_ID ───────────────────────

echo "--- Test 8: Fail-fast when YANDEX_CLOUD_FOLDER_ID is missing ---"
assert_exit_nonzero "exits non-zero without YANDEX_CLOUD_FOLDER_ID" \
    env -u YANDEX_CLOUD_FOLDER_ID \
        YANDEX_CLOUD_API_KEY="test-api-key" \
    bash "$SCRIPT"

# ── Test 9: Fail-fast — missing YANDEX_CLOUD_API_KEY ─────────────────────────

echo "--- Test 9: Fail-fast when YANDEX_CLOUD_API_KEY is missing ---"
assert_exit_nonzero "exits non-zero without YANDEX_CLOUD_API_KEY" \
    env YANDEX_CLOUD_FOLDER_ID="test-folder-id" \
        -u YANDEX_CLOUD_API_KEY \
    bash "$SCRIPT"

# ── Test 10: Fail-fast — both required vars missing ───────────────────────────

echo "--- Test 10: Fail-fast when both required vars are missing ---"
assert_exit_nonzero "exits non-zero without either required var" \
    env -u YANDEX_CLOUD_FOLDER_ID \
        -u YANDEX_CLOUD_API_KEY \
    bash "$SCRIPT"

# ── Test 11: SECRET_KEY is different between runs (not static) ────────────────

echo "--- Test 11: SECRET_KEY regenerated on each run ---"
SK1=$(env YANDEX_CLOUD_FOLDER_ID="f" YANDEX_CLOUD_API_KEY="k" bash "$SCRIPT" 2>/dev/null \
      | grep '^SECRET_KEY=' | cut -d= -f2-)
SK2=$(env YANDEX_CLOUD_FOLDER_ID="f" YANDEX_CLOUD_API_KEY="k" bash "$SCRIPT" 2>/dev/null \
      | grep '^SECRET_KEY=' | cut -d= -f2-)
if [[ "$SK1" != "$SK2" ]]; then
    ok "SECRET_KEY differs between runs (random)"
else
    fail "SECRET_KEY is identical across two runs (may not be random)"
fi

# ── Test 12: ENVIRONMENT=preprod in output ────────────────────────────────────

echo "--- Test 12: ENVIRONMENT=preprod in output ---"
assert_contains "ENVIRONMENT=preprod" "$OUTPUT" "ENVIRONMENT=preprod"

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
