"""v2 scoring: split into eligibility / role / fit / negative,
with regex word-boundary matching for English keywords and group caps."""
import re
from dataclasses import dataclass, field
from .config import (
    HARD_EXCLUDE_PATTERNS, HARD_EXCLUDE_SCORE,
    GRAD_ONLY_PATTERNS, GRAD_ONLY_PENALTY,
    ROLE_GROUPS, FIT_GROUPS, ELIGIBILITY_KEYWORDS, ELIGIBILITY_NEGATIVE_PATTERNS,
    NEGATIVE_GROUPS, WATCHLIST_COMPANIES, WATCHLIST_COMPANIES_EXACT,
    DE_TITLE_PATTERN, DE_BODY_MIN, DE_MIN_ELIGIBILITY,
)


# ---------------------------------------------------------------------------
# Pattern compilation. Keys look like "en:kafka" | "ko:백엔드" | "raw:c++".
# ---------------------------------------------------------------------------

def _compile(prefixed_kw: str) -> re.Pattern:
    """Compile a keyword key into a regex.

    "en:foo"  -> word-boundary, case-insensitive
    "ko:bar"  -> raw substring, case-insensitive
    "raw:c++" -> non-alnum boundary on both sides (for symbols like ++ #)
    """
    if ":" not in prefixed_kw:
        return re.compile(re.escape(prefixed_kw.lower()))
    kind, kw = prefixed_kw.split(":", 1)
    kw = kw.lower()
    if kind == "en":
        # word-boundary; allow spaces inside (e.g. "data engineer", "ros 2")
        return re.compile(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", re.I)
    if kind == "raw":
        return re.compile(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", re.I)
    # default: ko or unknown -> substring
    return re.compile(re.escape(kw), re.I)


def _compile_dict(d: dict[str, int]) -> list[tuple[str, re.Pattern, int]]:
    return [(k, _compile(k), v) for k, v in d.items()]


_HARD_EXCLUDE = [re.compile(p, re.I) for p in HARD_EXCLUDE_PATTERNS]
_GRAD_ONLY = [re.compile(p, re.I) for p in GRAD_ONLY_PATTERNS]

_ROLE_GROUPS_COMPILED = {
    name: {"cap": g["cap"], "kws": _compile_dict(g["keywords"])}
    for name, g in ROLE_GROUPS.items()
}
_FIT_GROUPS_COMPILED = {
    name: {"cap": g["cap"], "kws": _compile_dict(g["keywords"])}
    for name, g in FIT_GROUPS.items()
}
_ELIGIBILITY_COMPILED = _compile_dict(ELIGIBILITY_KEYWORDS)
_ELIGIBILITY_NEG = [
    (re.compile(p, re.I), w, conflict)
    for p, w, conflict in ELIGIBILITY_NEGATIVE_PATTERNS
]
_NEGATIVE_GROUPS_COMPILED = {
    name: {"floor": g["floor"], "kws": _compile_dict(g["keywords"])}
    for name, g in NEGATIVE_GROUPS.items()
}


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

@dataclass
class JobScore:
    eligibility: int = 0
    role: int = 0
    fit: int = 0
    negative: int = 0
    hard_excluded: bool = False
    reasons: list[str] = field(default_factory=list)
    fit_matched: list[str] = field(default_factory=list)


def _score_groups(text: str, groups: dict, sink_label: str,
                  reasons: list[str]) -> int:
    total = 0
    for name, g in groups.items():
        group_total = 0
        cap = g["cap"]
        for key, pat, w in g["kws"]:
            if pat.search(text):
                if group_total + w > cap:
                    # cap 도달 — 더 안 더하지만 매칭됐다는 사실만 남김
                    if group_total < cap:
                        delta = cap - group_total
                        group_total = cap
                        reasons.append(f"+{delta} {key.split(':',1)[1]} ({name}, capped)")
                    else:
                        reasons.append(f"+0 {key.split(':',1)[1]} ({name}, cap full)")
                    continue
                group_total += w
                reasons.append(f"+{w} {key.split(':',1)[1]} ({name})")
        total += group_total
    return total


def _score_flat(text: str, kws: list[tuple[str, re.Pattern, int]],
                reasons: list[str]) -> int:
    total = 0
    for key, pat, w in kws:
        if pat.search(text):
            total += w
            sign = "+" if w > 0 else ""
            reasons.append(f"{sign}{w} {key.split(':',1)[1]}")
    return total


def _score_negative_groups(text: str, groups: dict, reasons: list[str]) -> int:
    """음수 그룹 점수. 그룹별 floor 까지만 깎임 (회사 소개 본문 폭발 방지)."""
    total = 0
    for name, g in groups.items():
        group_total = 0
        floor = g["floor"]  # 음수
        for key, pat, w in g["kws"]:
            if not pat.search(text):
                continue
            if group_total + w < floor:
                if group_total > floor:
                    delta = floor - group_total
                    group_total = floor
                    reasons.append(f"{delta} {key.split(':',1)[1]} ({name}, floored)")
                else:
                    reasons.append(f"0 {key.split(':',1)[1]} ({name}, floor full)")
                continue
            group_total += w
            reasons.append(f"{w} {key.split(':',1)[1]} ({name})")
        total += group_total
    return total


_ENTRY_FRIENDLY = (
    "신입/경력", "신입·경력", "신입, 경력", "신입 및 경력", "신입 경력", "신입/ 경력",
    "인턴/경력", "인턴·경력", "인턴 및 경력", "인턴 / 경력", "인턴/ 경력",
    "신입/인턴", "인턴/신입",
)
_CAREER_TITLE_PATTERNS = [
    re.compile(r"\(경력\)"),
    re.compile(r"경력직"),
    re.compile(r"경력\s*[2-9]\s*년"),
    re.compile(r"[2-9]\s*년\s*이상"),
]


def _career_penalty_from_title(title: str) -> tuple[int, str | None]:
    t = title.lower()
    if any(p in t for p in _ENTRY_FRIENDLY):
        return 0, None
    for pat in _CAREER_TITLE_PATTERNS:
        if pat.search(t):
            return -8, f"career-only title: {pat.pattern}"
    return 0, None


def evaluate(title: str, body: str) -> JobScore:
    text = f"{title}\n{body}".lower()
    s = JobScore()

    for hp in _HARD_EXCLUDE:
        if hp.search(text):
            s.hard_excluded = True
            s.reasons.append(f"hard-exclude: {hp.pattern}")
            return s

    s.role = _score_groups(text, _ROLE_GROUPS_COMPILED, "role", s.reasons)

    fit_reasons: list[str] = []
    s.fit = _score_groups(text, _FIT_GROUPS_COMPILED, "fit", fit_reasons)
    s.fit_matched = fit_reasons

    s.eligibility = _score_flat(text, _ELIGIBILITY_COMPILED, s.reasons)
    for pat, w, conflict in _ELIGIBILITY_NEG:
        if pat.search(text) and (conflict is None or conflict.lower() not in text):
            s.eligibility += w
            s.reasons.append(f"{w} {pat.pattern}")
    title_penalty, title_reason = _career_penalty_from_title(title)
    if title_penalty:
        s.eligibility += title_penalty
        s.reasons.append(f"{title_penalty} {title_reason}")
    for pat in _GRAD_ONLY:
        if pat.search(text):
            s.eligibility += GRAD_ONLY_PENALTY
            s.reasons.append(f"{GRAD_ONLY_PENALTY} grad-only: {pat.pattern}")
            break  # 한 번만 깎고 종료
    s.negative = _score_negative_groups(text, _NEGATIVE_GROUPS_COMPILED, s.reasons)
    return s


_DE_TITLE = re.compile(DE_TITLE_PATTERN, re.I)


def is_data_engineering(title: str, body: str, s: "JobScore") -> bool:
    """DE 채널 대상 여부. 제목 패턴 또는 본문 data_engineering 그룹 점수로 판단."""
    if s.hard_excluded or s.eligibility < DE_MIN_ELIGIBILITY:
        return False
    if _DE_TITLE.search(title or ""):
        return True
    text = f"{title}\n{body or ''}"
    de_group = {"data_engineering": _ROLE_GROUPS_COMPILED["data_engineering"]}
    return _score_groups(text, de_group, "role", []) >= DE_BODY_MIN


def _normalize_company(name: str) -> str:
    return re.sub(r"\(주\)|㈜|주식회사|\s+", "", name.lower())


_WATCHLIST_EXACT = {_normalize_company(n) for n in WATCHLIST_COMPANIES_EXACT}


def is_watchlist(company: str) -> bool:
    if not company:
        return False
    c = company.lower()
    if _normalize_company(company) in _WATCHLIST_EXACT:
        return True
    return any(name.lower() in c for name in WATCHLIST_COMPANIES)


# ---------------------------------------------------------------------------
# Backwards-compat shims for any caller still using v1 API.
# ---------------------------------------------------------------------------

def score_job(title: str, body: str) -> tuple[int, list[str]]:
    s = evaluate(title, body)
    if s.hard_excluded:
        return HARD_EXCLUDE_SCORE, s.reasons
    return s.role + s.eligibility + s.negative, s.reasons


def haram_fit(title: str, body: str) -> tuple[int, list[str]]:
    s = evaluate(title, body)
    if s.hard_excluded:
        return 0, []
    return s.fit, s.fit_matched
