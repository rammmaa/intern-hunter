#!/bin/bash
# cron entry point. cron sets minimal env, so venv + cwd 명시 필수.
# 실패 시 디스코드로 짧게 알림 — fallback webhook 우선, BEST 채널 fallback.
set -uo pipefail
# repo 루트로 이동 (스크립트 위치 기준 — 경로 하드코딩 버그 방지).
cd "$(dirname "$0")/.." || exit 1

LOG="logs/last_run.log"
mkdir -p logs

source .venv/bin/activate

# main 에 push 한 변경이 다음 실행부터 반영되도록 매 실행 전에 당겨 온다.
# 로컬 수정이 있거나 네트워크가 안 되면 실패해도 기존 코드로 계속 돌린다.
git pull --ff-only -q >>"$LOG.pull" 2>&1 || echo "git pull failed, running current checkout" >>"$LOG.pull"
pip install -q -r requirements.txt >>"$LOG.pull" 2>&1 || true

# .env 에서 webhook URL 읽기 (마지막 한 번만)
notify_failure() {
    local exit_code=$1
    local hook
    hook=$(grep -E '^(DISCORD_WEBHOOK_URL|DISCORD_WEBHOOK_BEST)=' .env 2>/dev/null \
           | grep -v '=$' | head -1 | cut -d= -f2- | tr -d '"')
    [ -z "$hook" ] && return 0
    local tail
    tail=$(tail -c 1500 "$LOG" 2>/dev/null | sed 's/`/\x27/g')
    local payload
    payload=$(printf '{"content":"⚠️ intern-hunter 실패 (exit=%s)\\n\\n```\\n%s\\n```"}' \
              "$exit_code" "$tail")
    curl -fsS -m 10 -H "Content-Type: application/json" \
         -d "$payload" "$hook" >/dev/null 2>&1 || true
}

if ! python -m intern_hunter.run >"$LOG" 2>&1; then
    exit_code=$?
    notify_failure "$exit_code"
    exit "$exit_code"
fi
