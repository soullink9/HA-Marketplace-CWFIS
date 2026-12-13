#!/usr/bin/env bash
# Installs what the checks need, from PyPI: ruff (pinned by version and hash in requirements-ci.txt) and, unless
# called with "lint", the test requirements (requirements_test.txt: pytest-homeassistant-custom-component, which
# brings a real Home Assistant) and, in a separate environment .venv-typing/, the type check's (requirements_typing.txt:
# mypy and the Home Assistant release CWFIS targets). Both CI systems call this, so they install exactly the same
# things.
#
#   scripts/install.sh          everything
#   scripts/install.sh lint     ruff only
set -euo pipefail
cd "$(dirname "$0")/.."

python -m pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements-ci.txt
if [[ "${1:-all}" != "lint" ]]; then
  python -m pip install --no-cache-dir -r requirements_test.txt
  python -m venv .venv-typing
  .venv-typing/bin/python -m pip install --no-cache-dir -r requirements_typing.txt
fi
