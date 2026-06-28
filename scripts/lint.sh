#!/usr/bin/env bash
set -euo pipefail

echo "==> ruff format (check)"
poetry run ruff format --check .

echo "==> ruff check"
poetry run ruff check .

echo "==> mypy"
poetry run mypy --ignore-missing-imports network electronics_network ai_assistant data_sync

echo ""
echo "All checks passed."
