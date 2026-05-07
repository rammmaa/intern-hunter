import logging
import os
import requests
from dotenv import load_dotenv
from .config import ROOT

load_dotenv(dotenv_path=ROOT / ".env")

# 채널 webhook 매핑. 비어있으면 fallback URL로 감.
WEBHOOKS = {
    "best": os.getenv("DISCORD_WEBHOOK_BEST"),
    "general": os.getenv("DISCORD_WEBHOOK_GENERAL"),
    "watchlist": os.getenv("DISCORD_WEBHOOK_WATCHLIST"),
}
FALLBACK = os.getenv("DISCORD_WEBHOOK_URL")

log = logging.getLogger(__name__)


def _sanitize(text: str, limit: int) -> str:
    return text.replace("@everyone", "@​everyone").replace("@here", "@​here")[:limit]


def _resolve_webhook(channel: str) -> str | None:
    return WEBHOOKS.get(channel) or FALLBACK


def send(job: dict, reasons: list[str], channel: str = "general",
         fit: int | None = None, fit_matched: list[str] | None = None) -> None:
    url = _resolve_webhook(channel)
    if not url:
        log.warning("no webhook for channel=%s; skipping", channel)
        return

    label = {"best": "🥇 BEST", "general": "📋 일반", "watchlist": "⭐ 관심회사"}.get(channel, channel)
    source = job["source"]
    company = _sanitize(job.get("company") or "(회사명 없음)", 80)
    title = _sanitize(job.get("title") or "(제목 없음)", 200)
    location = _sanitize(job.get("location") or "-", 40)
    deadline = _sanitize(job.get("deadline") or "-", 40)
    score = job.get("score", 0)
    reasons_text = _sanitize(", ".join(reasons) if reasons else "(없음)", 300)

    fit_line = ""
    if fit is not None:
        fit_matched_text = _sanitize(
            ", ".join(fit_matched[:8]) if fit_matched else "(매칭 없음)",
            300,
        )
        fit_line = f"\nHaram-fit: **{fit}** | 이력서 매칭: {fit_matched_text}"

    content = (
        f"`{label}` **[{source}] {company}** — {title}\n"
        f"점수: {score} | 위치: {location} | 마감: {deadline}\n"
        f"매칭: {reasons_text}"
        f"{fit_line}\n"
        f"{job['url']}"
    )[:1900]

    try:
        r = requests.post(url, json={"content": content}, timeout=10)
        r.raise_for_status()
    except requests.RequestException as e:
        log.error("discord post failed (channel=%s): %s", channel, e)
