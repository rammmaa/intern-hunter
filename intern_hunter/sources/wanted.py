"""Wanted internal search API. Not an official API — keep request volume low."""
import logging
import time
import requests
from typing import Iterator

log = logging.getLogger(__name__)

SEARCH_URL = "https://www.wanted.co.kr/api/v4/jobs"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0 Safari/537.36",
    "Accept": "application/json",
}


def _get_with_backoff(params: dict) -> dict | None:
    """429/503 한 번만 재시도. 비공식 endpoint 라 공격적이지 않게."""
    for attempt in range(2):
        try:
            r = requests.get(SEARCH_URL, params=params, headers=HEADERS, timeout=15)
            if r.status_code in (429, 503) and attempt == 0:
                wait = float(r.headers.get("Retry-After", "5"))
                log.warning("[wanted] %d, retrying after %.1fs", r.status_code, wait)
                time.sleep(min(wait, 30))
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            if attempt == 0:
                log.warning("[wanted] %s, retrying once", e)
                time.sleep(3)
                continue
            log.error("[wanted] failed: %s", e)
            return None
    return None


def search(keyword: str, limit: int = 30) -> Iterator[dict]:
    """Yield raw job dicts for a keyword search."""
    params = {
        "country": "kr",
        "job_sort": "job.latest_order",
        "years": -1,
        "locations": "all",
        "limit": limit,
        "offset": 0,
        "query": keyword,
    }
    payload = _get_with_backoff(params)
    if not payload:
        return
    for item in payload.get("data") or []:
        yield item


def normalize(item: dict) -> dict | None:
    """Map Wanted payload to our job dict. Returns None if id is missing."""
    raw_id = item.get("id")
    if not raw_id:
        return None
    job_id = str(raw_id)
    title = item.get("position") or ""
    company = (item.get("company") or {}).get("name") or ""
    url = f"https://www.wanted.co.kr/wd/{job_id}"
    location = (item.get("address") or {}).get("location") or ""

    raw_parts = [title, company]
    tags = item.get("tags")
    if isinstance(tags, list):
        raw_parts.append(" ".join(str(t) for t in tags))
    raw_text = "\n".join(p for p in raw_parts if p)

    return {
        "source": "wanted",
        "source_id": job_id,
        "company": company,
        "title": title,
        "url": url,
        "location": location,
        "posted_at": None,
        "deadline": item.get("due_time"),
        "raw_text": raw_text,
    }
