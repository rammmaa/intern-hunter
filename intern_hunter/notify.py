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
    "de": os.getenv("DISCORD_WEBHOOK_DE"),
}
# 이 채널들은 다른 채널 알림에 덧붙여 한 번 더 보내는 모음 채널이라, webhook 이 없으면
# fallback 으로 보내지 않고 건너뛴다 (fallback 채널에 같은 공고가 두 번 오는 것 방지).
_NO_FALLBACK = {"de"}
FALLBACK = os.getenv("DISCORD_WEBHOOK_URL")

log = logging.getLogger(__name__)

# Discord embed color (decimal). gold / slate / purple.
_COLOR = {
    "best": 0xF1C40F,
    "general": 0x95A5A6,
    "watchlist": 0x9B59B6,
    "de": 0x3498DB,
}
_LABEL = {
    "best": "🥇 BEST",
    "general": "📋 일반",
    "watchlist": "⭐ 관심회사",
    "de": "🛢️ 데이터 엔지니어링",
}


def _sanitize(text: str, limit: int) -> str:
    return text.replace("@everyone", "@​everyone").replace("@here", "@​here")[:limit]


def _resolve_webhook(channel: str) -> str | None:
    if channel in _NO_FALLBACK:
        return WEBHOOKS.get(channel)
    return WEBHOOKS.get(channel) or FALLBACK


def _build_embed(job: dict, reasons: list[str], channel: str,
                 fit: int | None, fit_matched: list[str] | None) -> dict:
    source = job["source"]
    company = _sanitize(job.get("company") or "(회사명 없음)", 80)
    title = _sanitize(job.get("title") or "(제목 없음)", 200)
    location = _sanitize(job.get("location") or "-", 64)
    deadline = _sanitize(job.get("deadline") or "-", 64)
    url = job.get("url") or ""

    # 점수 4축 한 줄 표기 (filter.py JobScore 와 일치)
    role = job.get("role_score", 0)
    elig = job.get("eligibility_score", 0)
    neg = job.get("negative_score", 0)
    fit_val = fit if fit is not None else job.get("fit_score", 0)
    score_line = (
        f"role **{role}** · fit **{fit_val}** · "
        f"eligibility **{elig}** · negative **{neg}**"
    )

    fields = [
        {"name": "점수", "value": score_line, "inline": False},
        {"name": "위치", "value": location or "-", "inline": True},
        {"name": "마감", "value": deadline or "-", "inline": True},
    ]

    if reasons:
        reasons_text = _sanitize(", ".join(reasons[:25]), 1000)
        fields.append({"name": "매칭", "value": reasons_text, "inline": False})

    if fit_matched:
        fit_text = _sanitize(", ".join(fit_matched[:12]), 1000)
        fields.append({"name": "이력서 매칭", "value": fit_text, "inline": False})

    body_status = job.get("body_status") or "raw"
    footer = f"[{source}] · route={channel} · body={body_status}"

    return {
        "title": _sanitize(f"{company} — {title}", 256),
        "url": url,
        "color": _COLOR.get(channel, 0x95A5A6),
        "fields": fields,
        "footer": {"text": footer[:2048]},
    }


def send(job: dict, reasons: list[str], channel: str = "general",
         fit: int | None = None, fit_matched: list[str] | None = None) -> None:
    url = _resolve_webhook(channel)
    if not url:
        log.warning("no webhook for channel=%s; skipping", channel)
        return

    embed = _build_embed(job, reasons, channel, fit, fit_matched)
    payload = {
        "content": _LABEL.get(channel, channel),
        "embeds": [embed],
    }

    try:
        r = requests.post(url, json=payload, timeout=10)
        r.raise_for_status()
    except requests.RequestException as e:
        log.error("discord post failed (channel=%s): %s", channel, e)
