from .config import (
    POSITIVE_KEYWORDS, NEGATIVE_KEYWORDS, HARD_EXCLUDE, HARD_EXCLUDE_SCORE,
    HARAM_FIT_KEYWORDS, WATCHLIST_COMPANIES,
)


def score_job(title: str, body: str) -> tuple[int, list[str]]:
    """Returns (score, reasons). score == HARD_EXCLUDE_SCORE means drop."""
    text = f"{title} {body}".lower()
    reasons: list[str] = []

    for phrase in HARD_EXCLUDE:
        if phrase.lower() in text:
            return HARD_EXCLUDE_SCORE, [f"hard-exclude: {phrase}"]

    score = 0
    for kw, delta in POSITIVE_KEYWORDS.items():
        if kw.lower() in text:
            score += delta
            reasons.append(f"+{delta} {kw}")

    for kw, delta in NEGATIVE_KEYWORDS.items():
        if kw.lower() in text:
            score += delta
            reasons.append(f"{delta} {kw}")

    return score, reasons


def haram_fit(title: str, body: str) -> tuple[int, list[str]]:
    """Resume-based fit score (separate from generic score)."""
    text = f"{title} {body}".lower()
    fit = 0
    matched: list[str] = []
    for kw, delta in HARAM_FIT_KEYWORDS.items():
        if kw.lower() in text:
            fit += delta
            sign = "+" if delta > 0 else ""
            matched.append(f"{sign}{delta} {kw}")
    return fit, matched


def is_watchlist(company: str) -> bool:
    if not company:
        return False
    c = company.lower()
    return any(name.lower() in c for name in WATCHLIST_COMPANIES)
