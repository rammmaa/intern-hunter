#!/bin/bash
# cron entry point. cron sets minimal env, so venv + cwd 명시 필수.
set -e
cd /Users/yoons/projects/intern
source .venv/bin/activate
python -m intern_hunter.run
