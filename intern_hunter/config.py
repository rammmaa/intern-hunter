from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "jobs.db"

# hard-exclude 탈락 sentinel; filter.py와 run.py가 공유
HARD_EXCLUDE_SCORE = -999

# 공고 검색에 쓸 키워드. 각 키워드마다 한 번씩 조회.
SEARCH_KEYWORDS = [
    "인턴",
    "백엔드 인턴",
    "데이터 인턴",
    "AI 인턴",
    "머신러닝 인턴",
    "소프트웨어 엔지니어 인턴",
]

# 공고 본문/제목에 이 중 하나라도 있으면 가산점
POSITIVE_KEYWORDS = {
    # 언어/기술
    "python": 2,
    "파이썬": 2,
    "c++": 2,
    "java": 1,
    "kotlin": 1,
    "go": 1,
    "rust": 1,
    "typescript": 1,
    # 개발 직무 시그널 (진짜 개발 인턴 식별용)
    "백엔드": 3,
    "backend": 3,
    "프론트엔드": 2,
    "frontend": 2,
    "풀스택": 2,
    "소프트웨어 엔지니어": 3,
    "software engineer": 3,
    "개발자": 2,
    "engineer": 2,
    "sw개발": 2,
    "r&d": 2,
    # 데이터/AI
    "데이터 엔지니어": 3,
    "data engineer": 3,
    "데이터 사이언": 2,
    "머신러닝": 3,
    "machine learning": 3,
    " ml ": 2,
    "ai engineer": 3,
    "ai 개발": 3,
    "llm": 2,
    "인공지능": 2,
    # 경력/학력 가능성
    "재학생": 3,
    "학부생": 3,
    "신입": 2,
    "인턴": 2,
    "intern": 2,
}

# 있으면 감점
NEGATIVE_KEYWORDS = {
    # 경력 요구
    "3년 이상": -5,
    "5년 이상": -10,
    "7년 이상": -10,
    "박사": -3,
    "senior": -3,
    "시니어": -3,
    "리드": -3,
    # 비-개발 직무 (대표적 노이즈)
    "마케팅": -5,
    "marketing": -5,
    "콘텐츠 기획": -5,
    "영상 제작": -5,
    "크리에이터": -5,
    "광고": -4,
    "영업": -5,
    "세일즈": -5,
    "sales": -5,
    "md ": -4,
    "컨설턴트": -4,
    "기획자": -3,
    "운영": -2,
    "총무": -5,
    "인사": -4,
    "재무": -4,
    "회계": -4,
    "사무": -4,
    "디자이너": -4,
    "designer": -4,
    "퍼포먼스": -3,
    "번역": -4,
    "크루": -3,
    # 체험형 공공기관 패턴
    "체험형": -6,
    "공공기관": -3,
}

# 아예 탈락시키는 하드 필터
HARD_EXCLUDE = [
    "경력 5년 이상",
    "경력 7년 이상",
    "석사 이상 필수",
    "박사 이상",
]

# 알림 보낼 최소 점수
MIN_SCORE_TO_NOTIFY = 5
