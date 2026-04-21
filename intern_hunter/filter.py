from .config import POSITIVE_KEYWORDS, NEGATIVE_KEYWORDS, HARD_EXCLUDE, HARD_EXCLUDE_SCORE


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
