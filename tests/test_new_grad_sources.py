"""하반기 공채용 소스 — 인디스워크 normalize, 회사 채용 사이트 신입 판별,
Greenhouse 신입 전용 보드의 watchlist 우회 마커."""
from intern_hunter.filter import evaluate
from intern_hunter.run import _route
from intern_hunter.sources import careers, greenhouse, inthiswork


def _post(title, content, tags=(191700187,)):
    return {
        "id": 407193,
        "date": "2026-10-14T12:53:07",
        "link": "https://inthiswork.com/archives/407193",
        "title": {"rendered": title},
        "content": {"rendered": content},
        "tags": list(tags),
    }


def test_inthiswork_url_points_to_company_apply_link():
    raw = _post(
        "2026년 하반기 SK이노베이션계열 신입사원 채용",
        '<img src="https://i0.wp.com/x.png"><a href="https://www.skcareers.com/Recruit/Detail/R262183">지원하러 가기</a>',
    )
    job = inthiswork.normalize(raw)
    assert job["url"] == "https://www.skcareers.com/Recruit/Detail/R262183"
    assert job["company"] == ""  # 구분자 없는 제목


def test_inthiswork_splits_company_and_parses_deadline():
    raw = _post(
        "교원그룹｜[IT지원실] AI 플랫폼 개발 담당자 모집 (신입)",
        "<p>2026.10.25 마감</p><p>" + "LLM, RAG 활용 AI Agent 개발 " * 20 + "</p>"
        '<a href="https://kyowon.ninehire.site/job_posting/jSiNzfb9">지원하러 가기</a>',
    )
    job = inthiswork.normalize(raw)
    assert job["company"] == "교원그룹"
    assert job["title"] == "[IT지원실] AI 플랫폼 개발 담당자 모집 (신입)"
    assert job["deadline"] == "2026-10-25"


def test_inthiswork_poster_post_routes_general_by_tag():
    """본문 없는 공채 포스터는 IT개발 태그를 근거로 GENERAL 에 올라가야."""
    raw = _post(
        "2026년 하반기 SK이노베이션계열 신입사원 채용",
        '<a href="https://www.skcareers.com/Recruit/Detail/R262183">지원하러 가기</a>',
    )
    job = inthiswork.normalize(raw)
    s = evaluate(job["title"], job["raw_text"])
    assert _route(s, enriched=True) == "general"


def test_inthiswork_tag_ignored_when_body_present():
    """본문 있는 공고는 태그로 role 을 올리지 않음 (IT개발 태그 붙은 마케터 공고 방지)."""
    raw = _post(
        "매드업｜글로벌 퍼포먼스 마케터(AE)",
        "<p>" + "광고 캠페인 운영과 리포팅을 담당합니다. " * 20 + "</p>",
    )
    job = inthiswork.normalize(raw)
    assert "IT개발" not in job["raw_text"]


def test_careers_entry_title_detection():
    assert careers._is_entry("LLM Research Engineer (Pre-training) (신입/경력)")
    assert careers._is_entry("Software Engineer Intern (3 months)")
    assert careers._is_entry("2026 하반기 신입 공채")
    assert not careers._is_entry("Data Scientist (경력)")
    assert not careers._is_entry("Internal Auditor (IT)")  # 'intern' 부분 매칭 금지


def test_watchlist_exclude_sales_and_logistics_titles():
    from intern_hunter.run import WATCHLIST_EXCLUDE_TITLE
    assert WATCHLIST_EXCLUDE_TITLE.search("[쿠팡로지스틱스서비스] 물류 차량 운영기획 담당자 (신입 가능)")
    assert WATCHLIST_EXCLUDE_TITLE.search("배민 영업(신규업주/전국)")
    assert WATCHLIST_EXCLUDE_TITLE.search("KR Retail Sales Internship")
    assert not WATCHLIST_EXCLUDE_TITLE.search("Risk Team Assistant (Internship)")
    assert not WATCHLIST_EXCLUDE_TITLE.search("[네이버웹툰] IP 사업 운영 담당 (계약직)")


def _hyundai_item(title, channel, cls):
    return {"recuNoticeNm": title, "channelCodeNm": channel, "recuYy": "2026",
            "recuCls": cls, "recuType": "N1", "applyEndDt": "20261031",
            "secCodeNm": "R&D", "fldCodeNm": "SW"}


def test_hyundai_keeps_scholarship_intern_drops_contract(monkeypatch):
    items = [
        _hyundai_item("2026 하반기 현대자동차 장학인턴 모집", "인턴", 1),
        _hyundai_item("[R&D] 신입 연구원 채용", "신입", 2),
        _hyundai_item("[계약직] 고양하이테크센터 드라이버", "계약직", 3),
        _hyundai_item("2026년 울산공장 촉탁계약직(기간제) 상시 채용", "기타", 4),
        _hyundai_item("[ICT] Backend Developer", "경력", 5),
    ]

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"data": {"list": items}}

    monkeypatch.setattr(careers.requests, "get", lambda *a, **k: _Resp())
    jobs = list(careers._hyundai())
    assert [j["title"] for j in jobs] == [
        "2026 하반기 현대자동차 장학인턴 모집", "[R&D] 신입 연구원 채용",
    ]
    assert jobs[0]["deadline"] == "2026-10-31"
    assert "recuCls=1" in jobs[0]["url"]


def test_watchlist_core_companies_only():
    from intern_hunter.filter import is_watchlist
    assert is_watchlist("2026년 하반기 SK이노베이션계열 신입사원 채용")  # 제목 매칭
    assert is_watchlist("현대자동차")
    assert not is_watchlist("현대해상")
    assert not is_watchlist("현대차증권")
    assert not is_watchlist("한화생명")


def test_watchlist_exact_match_names():
    from intern_hunter.filter import is_watchlist
    assert is_watchlist("KT")
    assert is_watchlist("(주)케이티")
    assert is_watchlist("포스코")
    assert is_watchlist("Amazon")
    assert not is_watchlist("kt is")
    assert not is_watchlist("kt ds")
    assert not is_watchlist("포스코인터내셔널")
    assert not is_watchlist("마켓컬리")  # 'kt' 부분 매칭 금지
    assert is_watchlist("포스코DX")  # 핵심 IT 계열은 부분 일치 목록에 따로 있음


def _de(title, body=""):
    from intern_hunter.filter import is_data_engineering
    return is_data_engineering(title, body, evaluate(title, body))


def test_de_channel_title_and_body():
    assert _de("[신입] 데이터 엔지니어")
    assert _de("Data Platform Engineer Intern")
    assert _de("빅데이터 플랫폼 개발 신입")
    assert _de("MLOps Engineer (신입)")
    assert _de("LLMOps 엔지니어 인턴")
    assert _de("AIOps Platform Engineer")
    assert _de("AX Problem Solver (사내 AI 에이전트 · 바이브코딩 인프라 개발) (경력 무관)")
    assert _de("소프트웨어 엔지니어 (신입)",
               "Kafka, Spark, Airflow 기반 데이터 파이프라인 구축 및 ETL 운영")
    assert _de("백엔드 엔지니어 (신입)", "Kafka 메시지 큐, Spark 사용 경험 우대")  # 넓게 잡음
    assert not _de("백엔드 엔지니어 (신입)", "Kafka 메시지 큐 사용 경험 우대")
    assert _de("ML Engineer Intern")
    assert _de("[신입] 데이터 개발자")
    assert _de("Platform Engineer (신입)")
    assert not _de("데이터 엔지니어 (경력)")      # 경력 단독 표기
    assert not _de("Data Engineer", "경력 5년 이상")  # hard-exclude
    assert not _de("Retail 담당자")               # 'etl' 이 단어 일부로 걸리면 안 됨


def test_de_channel_does_not_fall_back(monkeypatch):
    from intern_hunter import notify
    monkeypatch.setitem(notify.WEBHOOKS, "de", None)
    monkeypatch.setattr(notify, "FALLBACK", "https://example.invalid/hook")
    assert notify._resolve_webhook("de") is None
    assert notify._resolve_webhook("general") == "https://example.invalid/hook"
