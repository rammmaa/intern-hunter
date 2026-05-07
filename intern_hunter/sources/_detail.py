"""Per-source detail fetchers. Best-effort: return empty string on failure
so caller can fall back to the listing-level raw_text.

NOTE: jobkorea has no working detail fetcher — its detail page is a SPA
without a public JSON endpoint we could find. We just return "" for it.
"""
import logging
import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

_HEADERS_HTML = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}
_HEADERS_JSON = {**_HEADERS_HTML, "Accept": "application/json", "wanted-locale": "ko_KR"}


def fetch_wanted(source_id: str) -> str:
    """Wanted has a clean JSON detail endpoint."""
    url = f"https://www.wanted.co.kr/api/v4/jobs/{source_id}"
    try:
        r = requests.get(url, headers=_HEADERS_JSON, timeout=12)
        r.raise_for_status()
        data = r.json().get("job") or {}
    except (requests.RequestException, ValueError) as e:
        log.warning("[wanted_detail] fetch failed for %s: %s", source_id, e)
        return ""

    detail = data.get("detail") or {}
    parts = [
        data.get("position") or "",
        (data.get("company") or {}).get("name") or "",
        detail.get("intro") or "",
        detail.get("main_tasks") or "",
        detail.get("requirements") or "",
        detail.get("preferred_points") or "",
        detail.get("benefits") or "",
    ]
    skill_tags = data.get("skill_tags") or []
    if isinstance(skill_tags, list):
        parts.append(" ".join(t.get("title", "") if isinstance(t, dict) else str(t)
                              for t in skill_tags))
    return "\n".join(p for p in parts if p)


def fetch_saramin(source_id: str) -> str:
    """Saramin's /jobs/view endpoint serves the job description SSR."""
    url = f"https://www.saramin.co.kr/zf_user/jobs/view?rec_idx={source_id}"
    try:
        r = requests.get(url, headers=_HEADERS_HTML, timeout=12)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning("[saramin_detail] fetch failed for %s: %s", source_id, e)
        return ""

    soup = BeautifulSoup(r.text, "html.parser")
    parts: list[str] = []
    main = soup.select_one(".user_content")
    if main:
        parts.append(main.get_text(" ", strip=True))
    summary = soup.select_one(".jv_summary")
    if summary:
        parts.append(summary.get_text(" ", strip=True))
    return "\n".join(parts)


def fetch_jobkorea(source_id: str) -> str:
    # Jobkorea detail is SPA — no plain-HTTP path found.
    return ""


_FETCHERS = {
    "wanted": fetch_wanted,
    "saramin": fetch_saramin,
    "jobkorea": fetch_jobkorea,
}


def supports(source: str) -> bool:
    if source in _FETCHERS and source != "jobkorea":
        return True
    if source.startswith("greeting:"):
        return True
    # greenhouse: list 결과에 본문 포함 — 별도 detail fetch 필요 없음
    return False


def fetch(source: str, source_id: str) -> str:
    if source.startswith("greeting:"):
        from . import greeting
        subdomain = source.split(":", 1)[1]
        return greeting.fetch_detail(subdomain, source_id)
    fn = _FETCHERS.get(source)
    if not fn:
        return ""
    return fn(source_id)
