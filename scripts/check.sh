#!/usr/bin/env bash
# Runs every check a release needs, the same way on Gitea, on GitHub and on your own machine (after
# scripts/install.sh, on Python 3.14):
#
#   scripts/check.sh            lint, the type check, every test (Python and the dashboard's JavaScript), then build
#                               dist/cwfis.zip and check it installs
#   scripts/check.sh lint       ruff only
#   scripts/check.sh types      the type check only (mypy --strict, settings in pyproject.toml)
#   scripts/check.sh tests      the type check, the tests and the build, without ruff
#
# Exits non-zero at the first check that fails.
set -euo pipefail
cd "$(dirname "$0")/.."

what="${1:-all}"
if [[ "$what" == "all" || "$what" == "lint" ]]; then
  echo "== ruff"
  ruff check
  ruff format --check
fi
if [[ "$what" == "all" || "$what" == "types" || "$what" == "tests" ]]; then
  # In its own environment (scripts/install.sh), against the Home Assistant release CWFIS targets.
  echo "== types"
  .venv-typing/bin/python -m mypy
fi
if [[ "$what" == "all" || "$what" == "tests" ]]; then
  echo "== tests"
  python -m pytest
  echo "== frontend tests"
  node --test tests/frontend/*.test.mjs
  echo "== build"
  python scripts/build_package.py
fi
