"""Saramin search via HTML parsing. No official API. Keep volume low."""
import re
import requests
from bs4 import BeautifulSoup
from typing import Iterator
from urllib.parse import quote

SEARCH_URL = "https://www.saramin.co.kr/zf_user/search/recruit"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}


def search(keyword: str, limit: int = 30) -> Iterator[dict]:
    params = {
        "searchType": "search",
        "searchword": keyword,
        "recruitPage": 1,
        "recruitPageCount": limit,
    }
    try:
        r = requests.get(SEARCH_URL, params=params, headers=HEADERS, timeout=15)
        r.raise_for_status()
    except requests.RequestException as e:
        print(f"[saramin] request failed for '{keyword}': {e}")
        return

    soup = BeautifulSoup(r.text, "html.parser")
    for item in soup.select(".item_recruit"):
        yield item


def normalize(item) -> dict | None:
    rec_id = item.get("value") or ""
    if not rec_id:
        link = item.select_one("a[href*='rec_idx=']")
        if link:
            m = re.search(r"rec_idx=(\d+)", link.get("href", ""))
            rec_id = m.group(1) if m else ""
    if not rec_id:
        return None

    title_el = item.select_one(".area_job .job_tit a")
    company_el = item.select_one(".area_corp .corp_name a")
    conditions = [c.get_text(strip=True) for c in item.select(".area_job .job_condition span")]
    sector = [s.get_text(strip=True) for s in item.select(".area_job .job_sector *")]
    deadline_el = item.select_one(".area_job .job_date .date")

    title = title_el.get_text(strip=True) if title_el else ""
    href = (title_el.get("href") if title_el else "") or ""
    if not href:
        return None
    url = f"https://www.saramin.co.kr{href}" if href.startswith("/") else href
    company = company_el.get_text(strip=True) if company_el else ""
    location = conditions[0] if conditions else ""

    raw_text = "\n".join([title, company, " ".join(conditions), " ".join(sector)])

    return {
        "source": "saramin",
        "source_id": rec_id,
        "company": company,
        "title": title,
        "url": url,
        "location": location,
        "posted_at": None,
        "deadline": deadline_el.get_text(strip=True) if deadline_el else None,
        "raw_text": raw_text,
    }
