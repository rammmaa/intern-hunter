"""Jobkorea /starter/ page — SSR listing with schWork=2 (intern filter)."""
import re
import requests
from bs4 import BeautifulSoup
from typing import Iterator

BASE_URL = "https://www.jobkorea.co.kr/starter/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}

# schWork: 2 = 인턴, 1 = 신입 (추정)
# 현재 MVP는 인턴(2)만. 신입까지 포함하려면 1,2 둘 다 돌려야 함.
DEFAULT_PARAMS = {
    "schLocal": "",
    "schPart": "",
    "schMajor": "",
    "schEduLevel": "",
    "schWork": "2",
    "schCType": "",
    "isSaved": "1",
    "LinkGubun": "0",
    "LinkNo": "0",
    "schType": "0",
    "schGid": "0",
    "schOrderBy": "0",
    "schTxt": "",
}


def search(max_pages: int = 3) -> Iterator:
    """Yield <li> elements from the starter listing. Stops early on empty page."""
    for page in range(1, max_pages + 1):
        params = {**DEFAULT_PARAMS, "Page": str(page)}
        try:
            r = requests.get(BASE_URL, params=params, headers=HEADERS, timeout=15)
            r.raise_for_status()
        except requests.RequestException as e:
            print(f"[jobkorea] request failed page={page}: {e}")
            return

        soup = BeautifulSoup(r.text, "html.parser")
        items = soup.select("ul.filterList > li")
        if not items:
            return
        for li in items:
            yield li


def normalize(li) -> dict | None:
    link_el = li.select_one(".info .tit a.link")
    if not link_el:
        return None
    href = link_el.get("href", "")
    m = re.search(r"/Recruit/GI_Read/(\d+)", href)
    if not m:
        return None
    rec_id = m.group(1)
    url = f"https://www.jobkorea.co.kr{href}" if href.startswith("/") else href

    title_span = link_el.select_one("span")
    title = title_span.get_text(strip=True) if title_span else link_el.get_text(strip=True)

    company_el = li.select_one(".co .coTit a.coLink")
    company = company_el.get_text(strip=True) if company_el else ""

    # 서브 직무 태그 (AE, 퍼포먼스마케터 등)
    sub_roles = [s.get_text(strip=True) for s in li.select(".info .sTit span")]

    # 고용형태, 학력, 지역
    sdesc_strong = li.select_one(".sDesc strong")
    employment_type = sdesc_strong.get_text(strip=True) if sdesc_strong else ""
    sdesc_spans = [s.get_text(strip=True) for s in li.select(".sDesc span")]
    location = sdesc_spans[-1] if sdesc_spans else ""

    deadline_el = li.select_one(".side .day")
    deadline = deadline_el.get_text(strip=True) if deadline_el else None

    raw_text = "\n".join([
        title, company, employment_type,
        " ".join(sub_roles), " ".join(sdesc_spans),
    ])

    return {
        "source": "jobkorea",
        "source_id": rec_id,
        "company": company,
        "title": title,
        "url": url,
        "location": location,
        "posted_at": None,
        "deadline": deadline,
        "raw_text": raw_text,
    }
