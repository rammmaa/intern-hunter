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

# Haram-fit (이력서 매칭) 가중치. 일반 점수와 별개로 추가 계산되며,
# 채널 분기에 사용됨 (BEST 채널 vs GENERAL 채널).
# 키워드는 lowercase. substring 매칭 (한국어는 단어 경계 의미 약하므로).
HARAM_FIT_KEYWORDS = {
    # Tier S: 이력서 핵심 강점
    "kafka": 8, "flink": 8, "spark": 7, "airflow": 7,
    "clickhouse": 6, "duckdb": 5, "hadoop": 5,
    "데이터 엔지니어": 10, "data engineer": 10,
    "스트리밍": 6, "streaming": 6, "파이프라인": 5, "pipeline": 5,
    "etl": 6, "elt": 5,
    # Tier A: 이력서 명시 기술
    "python": 4, "c++": 4, "sql": 3,
    "docker": 4, "aws": 4, "terraform": 4,
    "grafana": 3, "prometheus": 3,
    "react": 3, "next.js": 3, "electron": 2, "flutter": 2,
    "ros 2": 6, "ros2": 6, "opencv": 4, "yolo": 4,
    "컴퓨터비전": 4, "computer vision": 4,
    "로보틱스": 5, "robotics": 5,
    "llm": 4, "rag": 3,
    "analytics": 3, "대시보드": 3, "dashboard": 3,
    # Tier B: 백엔드 인접
    "백엔드": 3, "backend": 3,
    # 인턴/재학생/전환형 시그널
    "인턴": 2, "intern": 2,
    "재학생": 4, "학부생": 4,
    "채용연계": 2, "전환형": 2,
    # Negative: 이력서에 없는 영역
    "swift": -3, "ios": -3, "objective-c": -3,
    "unity": -3, "unreal": -3,
    "석사": -3, "박사": -5,
}

# Haram-fit 점수가 이 이상이면 BEST 채널, 그 미만이면 GENERAL 채널
BEST_FIT_THRESHOLD = 12

# 회사명에 하나라도 포함되면 WATCHLIST 채널로도 알림 (점수 무관)
WATCHLIST_COMPANIES = [
    "토스", "toss",
    "당근", "karrot", "daangn",
    "카카오", "kakao",
    "네이버", "naver",
    "쿠팡", "coupang",
    "라인", " line ",
    "배달의민족", "우아한형제들",
    "하이퍼커넥트",
    "센드버드", "sendbird",
    "두나무", "dunamu", "업비트",
    "뱅크샐러드",
    "리디", "ridi",
    "야놀자",
    "스캐터랩", "scatter lab",
]
