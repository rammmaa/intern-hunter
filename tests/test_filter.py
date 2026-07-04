"""Regression tests for v2 scoring + routing.

점수 임계값 / 키워드 가중치 튜닝 시 회귀 잡기. 절대 점수보다는
'이 공고는 BEST/GENERAL/drop 중 무엇이 맞다' 라는 라우팅 결과 위주로 검증.
"""
import pytest

from datetime import datetime, timedelta, timezone

from intern_hunter.filter import evaluate, is_watchlist
from intern_hunter.run import _deadline_passed, _is_fetch_failed_recently, _route


# ---------------------------------------------------------------------------
# Hard-exclude
# ---------------------------------------------------------------------------

def test_hard_exclude_5_year_experience_drops():
    s = evaluate("백엔드 엔지니어", "경력 5년 이상 필수")
    assert s.hard_excluded
    assert _route(s, enriched=True) == "drop"


def test_hard_exclude_phd_required_drops():
    s = evaluate("Research Scientist", "PhD required, 박사 학위 필수")
    assert s.hard_excluded


def test_phd_preferred_does_not_hard_exclude():
    """박사 '우대'는 hard-exclude 가 아니어야 함."""
    s = evaluate("AI 엔지니어 인턴", "박사 우대, 인턴 모집")
    assert not s.hard_excluded


# ---------------------------------------------------------------------------
# Eligibility
# ---------------------------------------------------------------------------

def test_intern_keyword_boosts_eligibility():
    s = evaluate("백엔드 인턴", "인턴 모집, 학부생/재학생 환영")
    assert s.eligibility >= 5


def test_career_only_title_penalizes_eligibility():
    """제목 '(경력)' 만 있고 신입 표기 없으면 eligibility 큰 음수."""
    s = evaluate("백엔드 엔지니어 (경력)", "백엔드 개발")
    assert s.eligibility <= -5


def test_entry_friendly_title_no_career_penalty():
    """'신입/경력' 표기는 패널티 없어야 함."""
    s = evaluate("백엔드 엔지니어 (신입/경력)", "백엔드 개발")
    # career penalty 없어야 -8 안 깎임
    assert s.eligibility >= 0


def test_grad_only_penalty_applied():
    s = evaluate("AI 인턴", "석박사과정 학생만 지원 가능")
    assert s.eligibility < 0


# ---------------------------------------------------------------------------
# Role / fit
# ---------------------------------------------------------------------------

def test_data_engineering_keywords_score_role_and_fit():
    s = evaluate("데이터 엔지니어 인턴", "Kafka, Flink, Spark 파이프라인")
    assert s.role >= 15
    assert s.fit >= 15


def test_role_group_caps_prevent_explosion():
    """같은 그룹 키워드 도배되어도 cap 까지만."""
    body = "Kafka Flink Spark Airflow ClickHouse DuckDB Hadoop ETL pipeline streaming dbt BigQuery Snowflake"
    s = evaluate("데이터 엔지니어", body)
    # data_engineering cap = 22
    # 다른 그룹 매칭 거의 없어야 함 (backend, ai 등)
    assert s.role <= 30  # 그룹 cap 효과로 무한정 안 늘어남


def test_robotics_role_scores():
    s = evaluate("자율주행 인턴", "ROS 2, OpenCV, YOLO 사용")
    assert s.role >= 10
    assert s.fit >= 10


# --- 신규 fit 그룹 (포트폴리오 재튜닝) ---

def test_infra_platform_keywords_score_fit():
    s = evaluate("플랫폼 엔지니어 인턴", "Kubernetes, Terraform, Docker, AWS, ArgoCD 기반 플랫폼")
    assert s.fit >= 12  # haram_infra_platform cap 16


def test_automation_keywords_score_fit():
    s = evaluate("업무 자동화 인턴", "SAP GUI Scripting, RPA, 업무 자동화 Python")
    assert s.fit >= 10  # haram_automation cap 12


def test_fullstack_keywords_score_fit():
    s = evaluate("풀스택 인턴", "React Native, Expo, Node.js, TypeScript, PostgreSQL, Redis")
    assert s.fit >= 12  # haram_fullstack cap 12 (+lang typescript)


def test_observability_keywords_score_fit():
    s = evaluate("SRE 인턴", "Grafana, Prometheus, Loki, OpenTelemetry 관측 모니터링")
    assert s.fit >= 8  # haram_observability cap 10


def test_robotics_nav2_gazebo_score_fit():
    s = evaluate("자율주행 인턴", "ROS 2, Nav2, Gazebo, TurtleBot, YOLOv8")
    assert s.fit >= 12  # haram_robotics cap 14


# --- 신규 role 그룹 (인프라/플랫폼/풀스택) ---

def test_platform_engineer_role_scores():
    s = evaluate("플랫폼 엔지니어 인턴", "데이터 플랫폼, DevOps, SRE, Kubernetes, 인프라 운영")
    assert s.role >= 10  # infra_platform_role cap 12


def test_fullstack_role_scores():
    s = evaluate("풀스택 인턴", "React Native, Node.js 풀스택 개발")
    assert s.role >= 6  # fullstack_role cap 8


def test_automation_role_scores():
    s = evaluate("업무 자동화 인턴", "업무 자동화, 업무 효율화 프로젝트")
    assert s.role >= 6  # automation_role cap 8


def test_ax_role_scores():
    s = evaluate("AX 엔지니어 인턴", "AI 전환, 업무 자동화 프로젝트")
    assert s.role >= 4  # AX + 자동화 키워드


# ---------------------------------------------------------------------------
# Negative — group floor 가 핵심 회귀 포인트
# ---------------------------------------------------------------------------

def test_negative_group_floor_caps_company_intro_noise():
    """회사 소개에 비-개발 직무가 잔뜩 나열돼도 floor 까지만 깎임."""
    body = (
        "백엔드 인턴 모집. "
        "당사는 마케팅, 영업, 세일즈, 컨설턴트, 디자이너, 인사, 재무, 회계, 사무, "
        "총무, 광고, 콘텐츠 기획, 영상 제작, 크리에이터 부서를 두고 있습니다."
    )
    s = evaluate("백엔드 인턴", body)
    # non_dev_roles floor = -6
    assert s.negative >= -6 - 5 - 4  # 다른 그룹까지 합쳐도 한도 있음


def test_off_stack_floor():
    """Java/Spring 본문에 자주 나와도 -4 floor 까지만."""
    body = "Java, Spring, Spring Boot, 자바 백엔드 시스템"
    s = evaluate("백엔드 인턴", body)
    # off_stack floor = -4
    assert s.negative >= -4


def test_experiential_intern_strong_penalty():
    s = evaluate("체험형 인턴", "공공기관 체험형 인턴 모집")
    assert s.negative <= -5


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------

def _route_for(title: str, body: str, enriched: bool = True) -> str:
    return _route(evaluate(title, body), enriched=enriched)


def test_platform_engineer_intern_routes_to_best():
    title = "플랫폼 엔지니어 인턴"
    body = (
        "Kubernetes, Terraform, Airflow, Docker, AWS 기반 데이터 플랫폼 운영. "
        "Kafka, Flink 파이프라인. 재학생/인턴 채용연계형."
    )
    assert _route_for(title, body, enriched=True) == "best"


def test_moderate_fullstack_intern_routes_to_general():
    title = "풀스택 개발 인턴"
    body = "React Native, Node.js, TypeScript, PostgreSQL. 인턴, 학부생 지원 가능."
    route = _route_for(title, body, enriched=True)
    assert route in ("best", "general")  # drop 안 돼야 함


def test_automation_intern_routes_to_general():
    title = "업무 자동화 인턴"
    body = "AI 전환, 업무 자동화, 업무 효율화. 인턴, 학부생 지원 가능."
    assert _route_for(title, body, enriched=True) in ("best", "general")  # drop 안 돼야


def test_strong_data_engineer_intern_routes_to_best():
    title = "[캐시워크] 데이터엔지니어 채용전환형 인턴"
    body = (
        "Kafka, Flink, Spark, Airflow 기반 데이터 파이프라인 운영. "
        "Python, SQL, AWS, Docker 경험. ETL/ELT, ClickHouse 활용. "
        "재학생/학부생 지원 가능, 인턴 채용연계형."
    )
    assert _route_for(title, body, enriched=True) == "best"


def test_backend_intern_with_company_noise_routes_to_general():
    """role 강하고 회사 소개 negative 도배 — strong_role 가드로 살아남아야."""
    title = "[캐시워크] 백엔드개발 채용전환형 인턴"
    body = (
        "백엔드 개발 인턴. REST API, FastAPI, GraphQL 경험. "
        "회사는 마케팅, 영업, 세일즈, 디자이너, 인사, 재무 부서가 있습니다. "
        "신입/인턴 채용연계형, 학력무관."
    )
    route = _route_for(title, body, enriched=True)
    assert route in ("best", "general")  # drop 안 돼야 함이 핵심


def test_career_only_position_drops():
    title = "백엔드 엔지니어 (경력 3년 이상)"
    body = "백엔드 개발, Python, FastAPI, Kafka"
    # eligibility 가 음수라 BEST 임계 통과 못함, role 도 GENERAL 조건 미달은 아님
    # but eligibility >= 0 요구로 GENERAL 도 못 감
    route = _route_for(title, body, enriched=True)
    assert route == "drop"


def test_marketing_intern_drops():
    title = "마케팅 인턴"
    body = "마케팅 콘텐츠 기획, 광고 운영, 퍼포먼스 마케팅"
    assert _route_for(title, body, enriched=True) == "drop"


def test_grad_only_with_strong_fit_can_still_be_best():
    """fit 점수가 충분하면 grad-only 패널티(-6) 있어도 BEST 살림."""
    title = "AI Research Intern"
    body = (
        "Kafka, Flink, Spark, Airflow, ClickHouse, ETL, pipeline, streaming. "
        "Python, SQL, AWS, Docker, Terraform. "
        "데이터 엔지니어 채용. "
        "석박사과정 학생만 지원 가능."  # grad-only -6
    )
    s = evaluate(title, body)
    # fit 매우 강한지 확인
    assert s.fit >= 22
    # eligibility 는 grad-only 로 -6 정도지만 -8 까지는 허용
    assert _route(s, enriched=True) == "best"


# ---------------------------------------------------------------------------
# Watchlist
# ---------------------------------------------------------------------------

def test_watchlist_exact_match():
    assert is_watchlist("당근마켓")
    assert is_watchlist("토스")
    assert is_watchlist("RideFlux")


def test_watchlist_no_match():
    assert not is_watchlist("아무회사")
    assert not is_watchlist("")


# ---------------------------------------------------------------------------
# Deadline parsing
# ---------------------------------------------------------------------------

def _today():
    return datetime.now(timezone.utc).date()


def test_deadline_iso_future_not_passed():
    future = (_today() + timedelta(days=30)).isoformat()
    assert not _deadline_passed(future)


def test_deadline_iso_past_passed():
    past = (_today() - timedelta(days=5)).isoformat()
    assert _deadline_passed(past)


def test_deadline_korean_format_future_not_passed():
    future = _today() + timedelta(days=10)
    s = f"~ {future.month:02d}/{future.day:02d}(금)"
    assert not _deadline_passed(s)


def test_deadline_korean_format_recent_past_passed():
    past = _today() - timedelta(days=5)
    s = f"~ {past.month:02d}/{past.day:02d}(금)"
    assert _deadline_passed(s)


def test_deadline_korean_format_far_past_treated_as_next_year():
    """4개월 이상 지난 날짜는 내년 공고로 추정 — 미래로 간주."""
    far_past = _today() - timedelta(days=120)
    s = f"~ {far_past.month:02d}/{far_past.day:02d}(금)"
    assert not _deadline_passed(s)


def test_deadline_text_not_passed():
    """'상시채용' 같은 텍스트는 알 수 없으므로 안전하게 알림 보냄."""
    assert not _deadline_passed("상시채용")
    assert not _deadline_passed("채용시")
    assert not _deadline_passed("내일마감")
    assert not _deadline_passed(None)
    assert not _deadline_passed("")


# ---------------------------------------------------------------------------
# Fetch failed backoff
# ---------------------------------------------------------------------------

def test_fetch_failed_recent_blocks_retry():
    today = _today().isoformat()
    assert _is_fetch_failed_recently(f"fetch_failed:{today}")


def test_fetch_failed_old_allows_retry():
    old = (_today() - timedelta(days=10)).isoformat()
    assert not _is_fetch_failed_recently(f"fetch_failed:{old}")


def test_fetch_failed_other_status_no_block():
    assert not _is_fetch_failed_recently("raw")
    assert not _is_fetch_failed_recently("enriched")
    assert not _is_fetch_failed_recently(None)


def test_fetch_failed_malformed_no_block():
    """잘못된 형식이면 안전하게 재시도 허용."""
    assert not _is_fetch_failed_recently("fetch_failed")
    assert not _is_fetch_failed_recently("fetch_failed:not-a-date")
