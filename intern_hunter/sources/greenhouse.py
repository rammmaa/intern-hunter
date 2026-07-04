"""Greenhouse Job Boards public API.

Many KR companies (당근, etc.) host their careers on Greenhouse with a
public board endpoint:
    https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true

Detail (description) comes inline when content=true; no per-opening fetch.
"""
import logging
import re
from typing import Iterator
import requests

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0 Safari/537.36",
    "Accept": "application/json",
}

# (slug, company_label, job_url_template)
# job_url_template: 공고 딥링크. 당근은 careers.daangn.com 리뉴얼로 job id(gh_jid)가
# /jobs/role/<id>/ 경로에 그대로 매핑됨. absolute_url(about.daangn.com?gh_jid)은
# SPA라 딥링크가 안 돼서 이 템플릿을 우선 사용. 템플릿 없으면 absolute_url fallback.
SITES = [
    ("daangn", "당근", "https://careers.daangn.com/jobs/role/{job_id}/"),
]


def _strip_html(html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html or "")
    text = re.sub(r"&[a-z#0-9]+;", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _fetch_board(slug: str) -> list[dict]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        return r.json().get("jobs") or []
    except (requests.RequestException, ValueError) as e:
        log.warning("[greenhouse:%s] fetch failed: %s", slug, e)
        return []


def search() -> Iterator[tuple[dict, dict]]:
    """Yield (raw_item, site_meta)."""
    for slug, company, url_template in SITES:
        for job in _fetch_board(slug):
            yield job, {
                "slug": slug,
                "company": company,
                "job_url_template": url_template,
            }


def normalize(raw: dict, meta: dict) -> dict | None:
    job_id = raw.get("id")
    if not job_id:
        return None
    title = raw.get("title") or ""
    if not title:
        return None

    departments = raw.get("departments") or []
    dept_names = [d.get("name", "") for d in departments if isinstance(d, dict)]
    offices = raw.get("offices") or []
    office_names = [o.get("name", "") for o in offices if isinstance(o, dict)]
    location = (raw.get("location") or {}).get("name") if isinstance(raw.get("location"), dict) else ""

    # 딥링크 URL: 사이트 템플릿 우선(careers.daangn.com), 없으면 greenhouse absolute_url.
    url_template = meta.get("job_url_template")
    url = url_template.format(job_id=job_id) if url_template else (raw.get("absolute_url") or "")

    content_text = _strip_html(raw.get("content") or "")
    parts = [
        title,
        meta["company"],
        " ".join(dept_names),
        " ".join(office_names),
        content_text,
    ]
    raw_text = "\n".join(p for p in parts if p)

    return {
        "source": f"greenhouse:{meta['slug']}",
        "source_id": str(job_id),
        "company": meta["company"],
        "title": title,
        "url": url,
        "location": location or " ".join(office_names),
        "posted_at": raw.get("updated_at"),
        "deadline": None,
        # Greenhouse content=true 가 본문 다 포함하므로 자체적으로 enriched 상태.
        "raw_text": raw_text,
        # 마커 — run.py가 이걸 보고 detail fetch 스킵하도록.
        "_already_enriched": True,
    }
