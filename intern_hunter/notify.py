import logging
import os
import requests
from dotenv import load_dotenv
from .config import ROOT

load_dotenv(dotenv_path=ROOT / ".env")
WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL")

log = logging.getLogger(__name__)


def _sanitize(text: str, limit: int) -> str:
    # Strip mass-ping triggers and cap length for Discord's 2000-char content limit.
    return text.replace("@everyone", "@​everyone").replace("@here", "@​here")[:limit]


def send(job: dict, reasons: list[str]) -> None:
    if not WEBHOOK:
        log.warning("DISCORD_WEBHOOK_URL not set; skipping notification")
        return

    source = job["source"]
    company = _sanitize(job.get("company") or "(회사명 없음)", 80)
    title = _sanitize(job.get("title") or "(제목 없음)", 200)
    location = _sanitize(job.get("location") or "-", 40)
    deadline = _sanitize(job.get("deadline") or "-", 40)
    score = job.get("score", 0)
    reasons_text = _sanitize(", ".join(reasons) if reasons else "(없음)", 400)

    content = (
        f"**[{source}] {company}** — {title}\n"
        f"점수: {score} | 위치: {location} | 마감: {deadline}\n"
        f"매칭: {reasons_text}\n"
        f"{job['url']}"
    )[:1900]

    try:
        r = requests.post(WEBHOOK, json={"content": content}, timeout=10)
        r.raise_for_status()
    except requests.RequestException as e:
        log.error("discord post failed: %s", e)
