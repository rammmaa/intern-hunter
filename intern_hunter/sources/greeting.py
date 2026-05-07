"""Greeting (greetinghr.com) careers SaaS — used by RideFlux 외 여러 회사.

Data flow: list page exposes openings via __NEXT_DATA__ → React Query cache.
We pull list metadata only (no per-opening detail fetch in MVP) — list already
has title, occupation, place, career range. Resume/role keywords often appear
in the title itself, so list-only is enough to route into BEST/GENERAL.
"""
import json
import logging
import re
from typing import Iterator
import requests

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}

NEXT_DATA_PATTERN = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.+?)</script>',
    re.DOTALL,
)


# (subdomain, list_path, company_label, location_default)
# subdomain: <name>.career.greetinghr.com
SITES = [
    ("rideflux", "/ko/join-the-journey", "라이드플럭스", "서울"),
]


def _strip_html(html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html or "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _fetch_openings(subdomain: str, list_path: str) -> list[dict]:
    url = f"https://{subdomain}.career.greetinghr.com{list_path}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning("[greeting:%s] list fetch failed: %s", subdomain, e)
        return []

    m = NEXT_DATA_PATTERN.search(r.text)
    if not m:
        log.warning("[greeting:%s] __NEXT_DATA__ not found", subdomain)
        return []

    try:
        data = json.loads(m.group(1))
        state = data["props"]["pageProps"].get("dehydratedState", {})
        for q in state.get("queries", []):
            if q.get("queryKey") == ["openings"]:
                d = q.get("state", {}).get("data")
                if isinstance(d, list):
                    return d
    except (KeyError, ValueError, TypeError) as e:
        log.warning("[greeting:%s] parse failed: %s", subdomain, e)
    return []


def search() -> Iterator[tuple[dict, dict]]:
    """Yield (raw_item, site_meta) tuples."""
    for site in SITES:
        subdomain, list_path, company_label, default_loc = site
        for item in _fetch_openings(subdomain, list_path):
            yield item, {
                "subdomain": subdomain,
                "company": company_label,
                "default_location": default_loc,
            }


def normalize(raw: dict, meta: dict) -> dict | None:
    opening_id = raw.get("openingId")
    if not opening_id:
        return None
    title = raw.get("title") or ""
    if not title:
        return None

    # 직무/지역 메타를 raw_text 보강에 쓴다.
    pos_root = (raw.get("openingJobPosition") or {})
    positions = pos_root.get("openingJobPositions") or []
    parts = [title]
    for p in positions:
        occ = (p.get("workspaceOccupation") or {}).get("occupation") or ""
        place = (p.get("workspacePlace") or {}).get("location") or ""
        career_type = (p.get("jobPositionCareer") or {}).get("careerType") or ""
        career_from = (p.get("jobPositionCareer") or {}).get("careerFrom")
        career_to = (p.get("jobPositionCareer") or {}).get("careerTo")
        if occ:
            parts.append(occ)
        if place:
            parts.append(place)
        if career_type == "ENTRY":
            parts.append("신입")
        elif career_type == "INTERN":
            parts.append("인턴")
        elif career_type == "EXPERIENCED":
            if career_from:
                parts.append(f"경력 {career_from}년 이상")

    location = ""
    if positions and (positions[0].get("workspacePlace") or {}).get("location"):
        location = positions[0]["workspacePlace"]["location"]
    elif meta.get("default_location"):
        location = meta["default_location"]

    raw_text = "\n".join(p for p in parts if p)

    return {
        "source": f"greeting:{meta['subdomain']}",
        "source_id": str(opening_id),
        "company": meta["company"],
        "title": title,
        "url": f"https://{meta['subdomain']}.career.greetinghr.com/ko/o/{opening_id}",
        "location": location,
        "posted_at": raw.get("openDate"),
        "deadline": raw.get("dueDate"),
        "raw_text": raw_text,
    }


def fetch_detail(subdomain: str, opening_id: str) -> str:
    """Fetch the full opening description for body enrichment."""
    url = f"https://{subdomain}.career.greetinghr.com/ko/o/{opening_id}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning("[greeting:%s] detail fetch failed for %s: %s",
                    subdomain, opening_id, e)
        return ""

    m = NEXT_DATA_PATTERN.search(r.text)
    if not m:
        return ""
    try:
        data = json.loads(m.group(1))
        state = data["props"]["pageProps"].get("dehydratedState", {})
        for q in state.get("queries", []):
            qkey = q.get("queryKey", [])
            if len(qkey) >= 2 and qkey[0] == "career" and qkey[1] == "getOpeningById":
                d = q.get("state", {}).get("data", {}).get("data", {})
                opening = d.get("openingsInfo") or {}
                detail_html = opening.get("detail") or ""
                return _strip_html(detail_html)
    except (KeyError, ValueError, TypeError) as e:
        log.warning("[greeting:%s] detail parse failed: %s", subdomain, e)
    return ""
