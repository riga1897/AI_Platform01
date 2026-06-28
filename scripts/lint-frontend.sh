#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FRONTEND_DIR="$SCRIPT_DIR/../frontend"

echo "==> TypeScript type check"
(cd "$FRONTEND_DIR" && npm run typecheck)

echo "==> Frontend tests"
(cd "$FRONTEND_DIR" && npm test)

echo ""
echo "All frontend checks passed."
