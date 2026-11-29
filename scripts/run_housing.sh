#!/bin/bash
# Same venv/cwd convention as run.sh. Caller owns scheduling and deployment.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs
source .venv/bin/activate
python -m housing_hunter.run "$@" >> logs/housing.log 2>&1
