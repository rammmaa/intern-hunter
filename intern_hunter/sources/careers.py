"""회사 채용 사이트 직접 폴링 — 카카오 / 네이버 / 토스 / 우아한형제들 / 현대자동차.

모두 채용 페이지가 내부적으로 쓰는 공개 JSON 을 그대로 읽는다 (로그인 불필요).
이 회사들은 WATCHLIST 라 점수와 무관하게 알림이 가므로, 경력 공고까지 넣으면
watchlist 채널이 경력직으로 도배된다. 그래서 소스 단계에서 신입/인턴/무관
공고만 남긴다 (`_is_entry`). 직군은 거르지 않는다 — 영업/물류 제외는 run.py 담당.
"""
import logging
import re
import time
from typing import Iterator
import requests

from .greenhouse import _strip_html

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}

# 제목에 이게 있으면 신입이 지원 가능한 공고로 본다. '신입/경력' 도 포함.
_ENTRY_TITLE = re.compile(
    r"신입|인턴|공채|공개채용|채용연계|전환형|경력\s*무관|"
    r"(?<![a-z])(intern|internship|new\s*grad|graduate|entry[\s-]*level|junior)(?![a-z])",
    re.I,
)


def _is_entry(title: str) -> bool:
    return bool(_ENTRY_TITLE.search(title or ""))


def _get_json(url: str, params: dict | None = None):
    r = requests.get(url, params=params, headers=HEADERS, timeout=20)
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------------------
# 카카오 — careers.kakao.com
# ---------------------------------------------------------------------------

def _kakao() -> Iterator[dict]:
    url = "https://careers.kakao.com/public/api/job-list"
    page, total_page = 1, 1
    while page <= total_page:
        data = _get_json(url, {"part": "TECHNOLOGY", "company": "ALL", "page": page})
        total_page = data.get("totalPage") or 1
        for j in data.get("jobList") or []:
            title = j.get("jobOfferTitle") or ""
            if not _is_entry(title):
                continue
            skills = " ".join(s.get("skillSetName", "") for s in j.get("skillSetList") or [])
            body = " ".join(
                _strip_html(j.get(k) or "")
                for k in ("introduction", "workContentDesc", "qualification")
            )
            yield {
                "source": "careers:kakao",
                "source_id": str(j.get("realId") or j.get("jobOfferId")),
                "company": j.get("companyName") or "카카오",
                "title": title,
                "url": f"https://careers.kakao.com/jobs/{j.get('realId')}",
                "location": j.get("locationName") or "",
                "posted_at": j.get("regDate"),
                "deadline": j.get("endDate"),
                "raw_text": "\n".join([title, j.get("companyName") or "", skills, body]),
                "_already_enriched": True,
            }
        page += 1
        time.sleep(1)


# ---------------------------------------------------------------------------
# 네이버 — recruit.navercorp.com (네이버웹툰/SNOW 등 계열사 포함)
# ---------------------------------------------------------------------------

def _naver() -> Iterator[dict]:
    url = "https://recruit.navercorp.com/rcrt/loadJobList.do"
    data = _get_json(url, {"firstIndex": 0, "recordCountPerPage": 200})
    for j in data.get("list") or []:
        title = j.get("annoSubject") or ""
        ent_type = j.get("entTypeCdNm") or ""  # 신입 / 경력 / 무관
        if ent_type == "경력" and not _is_entry(title):
            continue
        end = j.get("endYmd") or ""
        yield {
            "source": "careers:naver",
            "source_id": str(j.get("annoId")),
            "company": j.get("sysCompanyCdNm") or "네이버",
            "title": title,
            "url": j.get("jobDetailLink")
                   or f"https://recruit.navercorp.com/rcrt/view.do?annoId={j.get('annoId')}",
            "location": "",
            "posted_at": j.get("staYmdTime"),
            "deadline": f"{end[:4]}-{end[4:6]}-{end[6:8]}" if len(end) == 8 else None,
            "raw_text": "\n".join([
                title, ent_type, j.get("classCdNm") or "", j.get("subJobCdNm") or "",
            ]),
        }


# ---------------------------------------------------------------------------
# 토스 — toss.im/career (토스뱅크/증권 등 계열사 포함). 응답 형식은 Greenhouse.
# ---------------------------------------------------------------------------

def _toss() -> Iterator[dict]:
    url = "https://api-public.toss.im/api/v3/ipd-eggnog/career/jobs"
    data = _get_json(url)
    for j in data.get("success") or []:
        title = j.get("title") or ""
        if not _is_entry(title):
            continue
        meta = {m.get("name"): m.get("value") for m in j.get("metadata") or []}
        category = next((v for k, v in meta.items()
                         if k and k.startswith("커리어 페이지 노출 Job Category")), None)
        subsidiary = meta.get("포지션의 소속 자회사를 선택해 주세요.") or "토스"
        jd = next((v for k, v in meta.items()
                   if k and k.startswith("Job Description") and isinstance(v, str)), "")
        yield {
            "source": "careers:toss",
            "source_id": str(j.get("id")),
            "company": subsidiary,
            "title": title,
            "url": j.get("absolute_url") or "",
            "location": (j.get("location") or {}).get("name") or "",
            "posted_at": j.get("first_published"),
            "deadline": j.get("application_deadline"),
            "raw_text": "\n".join(p for p in [title, subsidiary, category, jd] if p),
            "_already_enriched": True,
        }


# ---------------------------------------------------------------------------
# 우아한형제들 — career.woowahan.com
# ---------------------------------------------------------------------------

_WOOWA_CAREER_EXPERIENCED = "BA003002"  # careerType 코드: 경력. 그 외(무관 등)는 통과.


def _woowa() -> Iterator[dict]:
    url = "https://career.woowahan.com/w1/recruits"
    data = _get_json(url, {"page": 0, "size": 200, "sort": "updateDate,desc"})
    for j in (data.get("data") or {}).get("list") or []:
        title = j.get("recruitName") or ""
        career_code = (j.get("careerType") or {}).get("recruitItemCode")
        if career_code == _WOOWA_CAREER_EXPERIENCED and not _is_entry(title):
            continue
        end = (j.get("recruitEndDate") or "")[:10]
        yield {
            "source": "careers:woowa",
            "source_id": str(j.get("recruitNumber")),
            "company": "우아한형제들",
            "title": title,
            "url": f"https://career.woowahan.com/recruitment/{j.get('recruitNumber')}/detail",
            "location": "",
            "posted_at": j.get("recruitOpenDate"),
            "deadline": None if end.startswith("9999") else end or None,
            "raw_text": "\n".join([title, "우아한형제들", _strip_html(j.get("recruitContents") or "")]),
        }


# ---------------------------------------------------------------------------
# 현대자동차 — talent.hyundai.com
# 목록 페이지는 NetFunnel 대기열을 거치지만 목록 API 자체는 토큰 없이 열려 있음.
# 장학인턴·신입 공채는 경력/계약직이 아닌 채용 구분(channelCodeNm)으로 올라온다.
# ---------------------------------------------------------------------------

_HYUNDAI_SKIP_CHANNELS = {"계약직"}
_HYUNDAI_SKIP_TITLE = re.compile(r"촉탁|아르바이트")


def _hyundai() -> Iterator[dict]:
    url = "https://talent.hyundai.com/api/rec/AP-HM-FO-02700"
    params = {
        "hgrCd": 1, "lang": "ko", "page": 1, "pageblock": 200,
        "searchFieldList": "", "searchOccupList": "", "searchPlaceList": "",
        "searchSectorList": "", "searchText": "", "jdSec": "", "srcOrd": "", "intnsvYn": "",
    }
    r = requests.get(url, params=params, headers={**HEADERS, "X-HKMC-SERVICE": "HM"}, timeout=20)
    r.raise_for_status()
    for j in (r.json().get("data") or {}).get("list") or []:
        title = j.get("recuNoticeNm") or ""
        channel = j.get("channelCodeNm") or ""  # 경력 / 계약직 / 신입 / 인턴 / 기타 ...
        if channel in _HYUNDAI_SKIP_CHANNELS or _HYUNDAI_SKIP_TITLE.search(title):
            continue
        if channel == "경력" and not _is_entry(title):
            continue
        yy, cls, typ = j.get("recuYy"), j.get("recuCls"), j.get("recuType")
        end = j.get("applyEndDt") or ""
        yield {
            "source": "careers:hyundai",
            "source_id": f"{yy}-{typ}-{cls}",
            "company": "현대자동차",
            "title": title,
            "url": f"https://talent.hyundai.com/apply/applyView.hc?recuYy={yy}&recuCls={cls}&recuType={typ}",
            "location": j.get("workPlaceCodeNm") or "",
            "posted_at": j.get("applyStartDt"),
            "deadline": f"{end[:4]}-{end[4:6]}-{end[6:8]}" if len(end) == 8 else None,
            "raw_text": "\n".join(p for p in [
                title, "현대자동차", channel, j.get("secCodeNm") or "", j.get("fldCodeNm") or "",
            ] if p),
        }


SITES = {
    "kakao": _kakao,
    "naver": _naver,
    "toss": _toss,
    "woowa": _woowa,
    "hyundai": _hyundai,
}


def search() -> Iterator[dict]:
    """Yield normalized jobs. 한 사이트가 깨져도 나머지는 계속."""
    for name, fetch in SITES.items():
        try:
            yield from fetch()
        except (requests.RequestException, ValueError) as e:
            log.warning("[careers:%s] fetch failed: %s", name, e)
        time.sleep(1)
