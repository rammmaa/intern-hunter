import logging
import time
from datetime import datetime, timezone

from .config import (
    SEARCH_KEYWORDS,
    ENRICH_ELIGIBILITY_MIN, ENRICH_ROLE_MIN,
    MIN_ROLE_TO_NOTIFY, NEGATIVE_FLOOR,
    BEST_FIT_THRESHOLD_ENRICHED, BEST_FIT_THRESHOLD_RAW,
)
from .storage import init_db, save_job, get_job
from .filter import evaluate, is_watchlist
from .notify import send
from .sources import wanted, saramin, jobkorea, greeting, greenhouse, _detail

log = logging.getLogger(__name__)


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
        time.sleep(1)

        try:
            log.info("[saramin] searching '%s'", kw)
            for item in saramin.search(kw):
                add(saramin.normalize(item))
        except Exception as e:
            log.exception("[saramin] keyword '%s' failed: %s", kw, e)
        time.sleep(1)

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

    return jobs


def _route(s, enriched: bool) -> str:
    """Decide primary channel. role + negative 의 합으로 부적합 여부 판단.

    Grad-only 같은 eligibility 패널티(-6)는 fit이 충분히 강하면 BEST에서 살린다 —
    fit이 명시 임계값을 넘는 경우 eligibility >= -8까지 허용.
    """
    if s.hard_excluded:
        return "drop"
    if s.role + s.negative < 3:
        return "drop"
    threshold = BEST_FIT_THRESHOLD_ENRICHED if enriched else BEST_FIT_THRESHOLD_RAW
    if s.fit >= threshold and s.eligibility >= -8:
        return "best"
    if s.role >= MIN_ROLE_TO_NOTIFY and s.eligibility >= 0:
        return "general"
    return "drop"


def _fill_score_fields(job: dict, s, route: str, body_status: str) -> None:
    job["score"] = s.role + s.eligibility + s.negative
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
    counts = {"best": 0, "general": 0, "watchlist": 0, "drop": 0}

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
        on_watchlist = is_watchlist(job.get("company", ""))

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

        if not enriched and promising and _detail.supports(job["source"]):
            extra = _detail.fetch(job["source"], job["source_id"])
            if extra:
                job["raw_text"] = (job.get("raw_text", "") + "\n" + extra).strip()
                s = evaluate(job["title"], job["raw_text"])
                body_status = "enriched"
                enriched = True
                enriched_count += 1
                time.sleep(1.5)
            else:
                body_status = "fetch_failed"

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

        if on_watchlist:
            send(
                job, s.reasons, channel="watchlist",
                fit=s.fit, fit_matched=s.fit_matched,
            )
            counts["watchlist"] += 1
            time.sleep(0.5)

        if route == "drop":
            counts["drop"] += 1
            continue

        send(
            job, s.reasons, channel=route,
            fit=s.fit, fit_matched=s.fit_matched,
        )
        counts[route] += 1
        time.sleep(0.5)

    log.info(
        "done: new=%d enriched=%d best=%d general=%d watchlist=%d drop=%d",
        new_count, enriched_count,
        counts["best"], counts["general"], counts["watchlist"], counts["drop"],
    )


if __name__ == "__main__":
    main()
