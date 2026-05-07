import logging
import time
from .config import (
    SEARCH_KEYWORDS, MIN_SCORE_TO_NOTIFY, HARD_EXCLUDE_SCORE,
    BEST_FIT_THRESHOLD,
)
from .storage import init_db, upsert_job
from .filter import score_job, haram_fit, is_watchlist
from .notify import send
from .sources import wanted, saramin, jobkorea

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

    return jobs


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    init_db()
    jobs = collect()
    log.info("collected %d jobs across sources", len(jobs))

    new_count = 0
    counts = {"best": 0, "general": 0, "watchlist": 0}
    for job in jobs:
        score, reasons = score_job(job["title"], job["raw_text"])
        job["score"] = score
        job["why_matched"] = "; ".join(reasons)

        if score == HARD_EXCLUDE_SCORE:
            continue

        is_new = upsert_job(job)
        if not is_new:
            continue
        new_count += 1

        fit, fit_matched = haram_fit(job["title"], job["raw_text"])

        # 라우팅: watchlist는 점수와 별개로 항상 보냄.
        # 일반 점수가 임계치 이하면 best/general 알림은 건너뜀.
        if is_watchlist(job.get("company", "")):
            send(job, reasons, channel="watchlist", fit=fit, fit_matched=fit_matched)
            counts["watchlist"] += 1
            time.sleep(0.5)

        if score < MIN_SCORE_TO_NOTIFY:
            continue

        channel = "best" if fit >= BEST_FIT_THRESHOLD else "general"
        send(job, reasons, channel=channel, fit=fit, fit_matched=fit_matched)
        counts[channel] += 1
        time.sleep(0.5)

    log.info(
        "done: new=%d best=%d general=%d watchlist=%d",
        new_count, counts["best"], counts["general"], counts["watchlist"],
    )


if __name__ == "__main__":
    main()
