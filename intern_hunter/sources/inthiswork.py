"""인디스워크 (inthiswork.com) — 신입/인턴 공고 큐레이션 사이트.

WordPress 라 공개 REST API 가 열려 있음:
    https://inthiswork.com/wp-json/wp/v2/posts?categories=...&tags=...

글 본문에 공고 전문 + '지원하러 가기' 버튼(원 공고 링크)이 들어 있어서
list 단계에서 본문까지 받는다 (detail fetch 불필요).
대기업 하반기 공채처럼 Wanted/Saramin 검색에 잘 안 걸리는 공고를 메우는 용도.
"""
import logging
import re
from typing import Iterator
import requests

log = logging.getLogger(__name__)

API_URL = "https://inthiswork.com/wp-json/wp/v2/posts"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0 Safari/537.36",
    "Accept": "application/json",
}

CATEGORY_ENTRY = 191700167   # 신입/인턴
CATEGORY_CLOSED = 191700169  # ▶마감/비공개
# 직무 태그. 여러 개를 넘기면 OR 조건.
TAG_NAMES = {
    191700187: "IT개발",
    191700191: "데이터분석",
    191700391: "공채",
    191700264: "대기업",
    191700265: "스타트업",
    191700266: "외국계",
    191700321: "상시채용",
}
# 직군 태그로 거르지 않는다 — watchlist 회사의 비개발 공고도 놓치지 않으려고.
# 신입/인턴 글이 하루 50건 안팎이라 2페이지(약 3~4일치)면 cron 간격을 충분히 덮음.
PER_PAGE = 100
MAX_PAGES = 2

POSTER_BODY_MAX = 300  # 이보다 짧으면 포스터형 공고로 본다

_DEADLINE = re.compile(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\s*마감")
_HREF = re.compile(r'href="([^"]+)"')


def _strip_html(html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html or "")
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&#8211;", "-", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&[a-z#0-9]+;", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _apply_url(html: str) -> str:
    """본문의 첫 외부 링크 = '지원하러 가기' (회사 채용 페이지)."""
    for href in _HREF.findall(html or ""):
        if href.startswith("http") and "inthiswork.com" not in href:
            return href.replace("&amp;", "&")
    return ""


def _split_title(title: str) -> tuple[str, str]:
    """'회사｜공고명' 형식. 구분자 없으면 회사 빈칸 (예: '2026년 하반기 SK이노베이션계열 신입사원 채용')."""
    for sep in ("｜", "|"):
        if sep in title:
            company, rest = title.split(sep, 1)
            return company.strip(), rest.strip()
    return "", title.strip()


def search() -> Iterator[dict]:
    for page in range(1, MAX_PAGES + 1):
        params = {
            "categories": CATEGORY_ENTRY,
            "categories_exclude": CATEGORY_CLOSED,
            "per_page": PER_PAGE,
            "page": page,
            "_fields": "id,date,link,title,content,tags",
        }
        try:
            r = requests.get(API_URL, params=params, headers=HEADERS, timeout=20)
            if r.status_code == 400:  # 페이지 범위 초과
                return
            r.raise_for_status()
            posts = r.json()
        except (requests.RequestException, ValueError) as e:
            log.warning("[inthiswork] page %d fetch failed: %s", page, e)
            return
        yield from posts
        if len(posts) < PER_PAGE:
            return


def normalize(raw: dict) -> dict | None:
    post_id = raw.get("id")
    title_full = _strip_html((raw.get("title") or {}).get("rendered") or "")
    if not post_id or not title_full:
        return None
    company, title = _split_title(title_full)

    html = (raw.get("content") or {}).get("rendered") or ""
    body = _strip_html(html)
    tags = [TAG_NAMES[t] for t in raw.get("tags") or [] if t in TAG_NAMES]

    deadline = None
    m = _DEADLINE.search(body)
    if m:
        deadline = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"

    # 이미지 한 장짜리 공고(대기업 공채 포스터)는 본문이 '지원하러 가기' 뿐이라
    # 태그를 raw_text 에 넣어 role 점수 근거로 쓴다. 본문이 있는 공고에 태그를 넣으면
    # IT개발 태그가 붙은 마케팅·영업 공고까지 role 이 올라가서 본문 없을 때만.
    tag_text = " ".join(tags) if len(body) < POSTER_BODY_MAX else ""
    raw_text = "\n".join(p for p in [title_full, tag_text, body] if p)

    return {
        "source": "inthiswork",
        "source_id": str(post_id),
        "company": company,
        "title": title,
        # 큐레이션 글보다 회사 채용 페이지로 바로 가는 게 낫다. 없으면 글 링크.
        "url": _apply_url(html) or raw.get("link") or "",
        "location": "",
        "posted_at": raw.get("date"),
        "deadline": deadline,
        "raw_text": raw_text,
        "_already_enriched": True,
    }
