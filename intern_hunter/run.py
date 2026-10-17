import logging
import re
import time
from datetime import datetime, timedelta, timezone

from .config import (
    SEARCH_KEYWORDS,
    ENRICH_ELIGIBILITY_MIN, ENRICH_ROLE_MIN,
    MIN_ROLE_TO_NOTIFY, NEGATIVE_FLOOR,
    BEST_FIT_THRESHOLD_ENRICHED, BEST_FIT_THRESHOLD_RAW,
    FETCH_FAILED_BACKOFF_DAYS, WATCHLIST_EXCLUDE_TITLE_PATTERN,
)
from .storage import init_db, save_job, get_job
from .filter import evaluate, is_watchlist, is_data_engineering
from .notify import send
from .sources import (
    wanted, saramin, jobkorea, greeting, greenhouse, inthiswork, careers, _detail,
)

log = logging.getLogger(__name__)

WATCHLIST_EXCLUDE_TITLE = re.compile(WATCHLIST_EXCLUDE_TITLE_PATTERN, re.I)


def collect() -> list[dict]:
    jobs: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()

    def add(job: dict | None):
        if not job:
            return
        key = (job["source"], job["source_id"])
        if key in seen_keys:
            return
        seen_keys.add(key)
        jobs.append(job)

    for kw in SEARCH_KEYWORDS:
        try:
            log.info("[wanted] searching '%s'", kw)
            for item in wanted.search(kw):
                add(wanted.normalize(item))
        except Exception as e:
            log.exception("[wanted] keyword '%s' failed: %s", kw, e)
        time.sleep(2)

        try:
            log.info("[saramin] searching '%s'", kw)
            for item in saramin.search(kw):
                add(saramin.normalize(item))
        except Exception as e:
            log.exception("[saramin] keyword '%s' failed: %s", kw, e)
        time.sleep(2)

    try:
        log.info("[jobkorea] fetching starter (schWork=2 intern filter)")
        for li in jobkorea.search(max_pages=3):
            add(jobkorea.normalize(li))
    except Exception as e:
        log.exception("[jobkorea] failed: %s", e)

    try:
        log.info("[greeting] fetching configured careers pages")
        for raw, meta in greeting.search():
            add(greeting.normalize(raw, meta))
        time.sleep(1)
    except Exception as e:
        log.exception("[greeting] failed: %s", e)

    try:
        log.info("[greenhouse] fetching configured boards")
        for raw, meta in greenhouse.search():
            add(greenhouse.normalize(raw, meta))
        time.sleep(1)
    except Exception as e:
        log.exception("[greenhouse] failed: %s", e)

    try:
        log.info("[inthiswork] fetching 신입/인턴 IT개발·데이터분석 posts")
        for raw in inthiswork.search():
            add(inthiswork.normalize(raw))
    except Exception as e:
        log.exception("[inthiswork] failed: %s", e)

    try:
        log.info("[careers] fetching company careers sites")
        for job in careers.search():
            add(job)
    except Exception as e:
        log.exception("[careers] failed: %s", e)

    return jobs


_DEADLINE_ISO = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
_DEADLINE_KO = re.compile(r"(\d{1,2})/(\d{1,2})")


def _deadline_passed(deadline: str | None) -> bool:
    """알 수 있는 형식의 마감일이 오늘보다 과거면 True. 모호하면 False (안전 기본값)."""
    if not deadline:
        return False
    today = datetime.now(timezone.utc).date()

    m = _DEADLINE_ISO.search(deadline)
    if m:
        try:
            d = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
            return d < today
        except ValueError:
            return False

    m = _DEADLINE_KO.search(deadline)
    if m:
        try:
            mm, dd = int(m.group(1)), int(m.group(2))
        except ValueError:
            return False
        # 연도 없음 — 올해/내년 중 미래 날짜로 추정.
        try:
            d_this = datetime(today.year, mm, dd).date()
        except ValueError:
            return False
        # 올해 날짜가 90일 이상 과거면 내년 공고로 간주, 그렇지 않으면 올해.
        if (today - d_this).days > 90:
            try:
                d_this = datetime(today.year + 1, mm, dd).date()
            except ValueError:
                return False
        return d_this < today

    # "상시채용", "채용시", "내일마감", "오늘마감" 같은 텍스트는 알림 보냄.
    return False


def _is_fetch_failed_recently(body_status: str | None) -> bool:
    """body_status='fetch_failed:YYYY-MM-DD' 형식. backoff 기간 내면 True."""
    if not body_status or not body_status.startswith("fetch_failed:"):
        return False
    try:
        date_str = body_status.split(":", 1)[1]
        last = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except (ValueError, IndexError):
        return False
    cutoff = datetime.now(timezone.utc) - timedelta(days=FETCH_FAILED_BACKOFF_DAYS)
    return last > cutoff


def _route(s, enriched: bool) -> str:
    """Decide primary channel. role + negative 의 합으로 부적합 여부 판단.

    Grad-only 같은 eligibility 패널티(-6)는 fit이 충분히 강하면 BEST에서 살린다 —
    fit이 명시 임계값을 넘는 경우 eligibility >= -8까지 허용.

    role 이 충분히 강하면 회사 소개 본문에서 폭발한 negative 는 무시 — 직무 자체는
    개발이고, negative 는 채용 부서 다수 나열에서 발생한 노이즈일 가능성 높음.
    """
    if s.hard_excluded:
        return "drop"
    strong_role = s.role >= 10
    if not strong_role and s.role + s.negative < 2:
        return "drop"
    threshold = BEST_FIT_THRESHOLD_ENRICHED if enriched else BEST_FIT_THRESHOLD_RAW
    if s.fit >= threshold and s.eligibility >= -8:
        return "best"
    if s.role >= MIN_ROLE_TO_NOTIFY and s.eligibility >= 0:
        return "general"
    return "drop"


def _fill_score_fields(job: dict, s, route: str, body_status: str) -> None:
    # score = 4축 합 (DB 정렬용 단일 지표). fit 빠지면 진짜 강한 공고가
    # 정렬에서 누락되므로 포함시킴.
    job["score"] = s.role + s.fit + s.eligibility + s.negative
    job["why_matched"] = "; ".join(s.reasons[:30])
    job["fit_score"] = s.fit
    job["role_score"] = s.role
    job["eligibility_score"] = s.eligibility
    job["negative_score"] = s.negative
    job["route"] = route
    job["body_status"] = body_status
    job["body_enriched_at"] = (
        datetime.now(timezone.utc).isoformat()
        if body_status == "enriched"
        else None
    )


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    init_db()
    jobs = collect()
    log.info("collected %d jobs across sources", len(jobs))

    new_count = 0
    enriched_count = 0
    counts = {"best": 0, "general": 0, "watchlist": 0, "drop": 0, "de": 0}

    for job in jobs:
        existing = get_job(job["source"], job["source_id"])
        body_status = "raw"
        enriched = False

        # 소스가 list 자체에 본문 포함하면 (greenhouse 등) 이미 enriched 취급
        if job.pop("_already_enriched", False):
            body_status = "enriched"
            enriched = True

        # 이미 enriched 된 공고는 DB의 raw_text를 재사용 (재요청 안 함)
        if existing and existing["body_status"] == "enriched" and existing["raw_text"]:
            job["raw_text"] = existing["raw_text"]
            body_status = "enriched"
            enriched = True

        s = evaluate(job["title"], job["raw_text"])
        on_watchlist = (
            is_watchlist(job.get("company") or job["title"])
            and not WATCHLIST_EXCLUDE_TITLE.search(job["title"])
        )

        if s.hard_excluded:
            _fill_score_fields(job, s, "drop", body_status)
            save_job(job)
            counts["drop"] += 1
            continue

        promising = (
            on_watchlist
            or s.eligibility >= ENRICH_ELIGIBILITY_MIN
            or s.role >= ENRICH_ROLE_MIN
        )

        recently_failed = (
            existing is not None
            and _is_fetch_failed_recently(existing["body_status"])
        )

        if not enriched and promising and not recently_failed and _detail.supports(job["source"]):
            extra = _detail.fetch(job["source"], job["source_id"])
            if extra:
                job["raw_text"] = (job.get("raw_text", "") + "\n" + extra).strip()
                s = evaluate(job["title"], job["raw_text"])
                body_status = "enriched"
                enriched = True
                enriched_count += 1
                time.sleep(1.5)
            else:
                today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                body_status = f"fetch_failed:{today}"
        elif recently_failed:
            # 최근 실패한 공고는 기존 status 유지 (날짜 그대로) — 다음 백오프 윈도우까지.
            body_status = existing["body_status"]

        if s.hard_excluded:
            _fill_score_fields(job, s, "drop", body_status)
            save_job(job)
            counts["drop"] += 1
            continue

        route = _route(s, enriched)
        _fill_score_fields(job, s, route, body_status)

        is_new = save_job(job)
        if not is_new:
            continue

        new_count += 1

        # 마감 지난 공고는 알림 스킵 (DB 에는 남김 — 디버깅/통계용).
        if _deadline_passed(job.get("deadline")):
            counts["drop"] += 1
            continue

        # DE 채널은 아래 채널 결정과 별개로 덧붙여 보내는 모음 채널.
        # 점수상 drop 인 공고도 DE 면 여기서는 보낸다.
        if is_data_engineering(job["title"], job["raw_text"], s):
            send(
                job, s.reasons, channel="de",
                fit=s.fit, fit_matched=s.fit_matched,
            )
            counts["de"] += 1
            time.sleep(0.5)

        # 알림 채널 결정 — 한 공고당 한 번만 보낸다 (DE 채널 제외).
        # watchlist 회사인데 점수도 best/general 이면 점수 높은 채널 우선
        # (어차피 회사명이 임베드에 보이므로 watchlist 채널까지 갈 필요 없음).
        # 점수가 drop 이지만 watchlist 회사면 watchlist 로 알림 — 관심회사 공고는
        # 점수 낮아도 한 번은 보고 싶다.
        if route in ("best", "general"):
            notify_channel = route
        elif on_watchlist:
            notify_channel = "watchlist"
        else:
            counts["drop"] += 1
            continue

        send(
            job, s.reasons, channel=notify_channel,
            fit=s.fit, fit_matched=s.fit_matched,
        )
        counts[notify_channel] += 1
        time.sleep(0.5)

    log.info(
        "done: new=%d enriched=%d best=%d general=%d watchlist=%d drop=%d de=%d",
        new_count, enriched_count,
        counts["best"], counts["general"], counts["watchlist"], counts["drop"],
        counts["de"],
    )


if __name__ == "__main__":
    main()
