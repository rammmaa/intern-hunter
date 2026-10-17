from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "jobs.db"

# v2 점수 체계 sentinel
HARD_EXCLUDE_SCORE = -999

# 공고 검색에 쓸 키워드. 각 키워드마다 한 번씩 조회.
SEARCH_KEYWORDS = [
    "인턴",
    "백엔드 인턴",
    "데이터 인턴",
    "데이터 엔지니어 인턴",
    "AI 인턴",
    "머신러닝 인턴",
    "소프트웨어 엔지니어 인턴",
    "플랫폼 엔지니어 인턴",
    "데브옵스 인턴",
    "풀스택 인턴",
    # 하반기 공채 / 신입 공고. 인턴 키워드만으로는 '신입 개발자' 공고가 안 걸림.
    "신입 개발자",
    "신입 백엔드",
    "신입 데이터 엔지니어",
    "신입 AI 엔지니어",
    "IT 신입사원 공채",
    "빅데이터 신입",
    "데이터 플랫폼 신입",
]

# ---------------------------------------------------------------------------
# v2 scoring: 점수를 4개 축으로 분리 + 그룹별 cap.
# - eligibility: 인턴/신입/재학생 가능성 (음수면 hard-exclude 후보)
# - role: 직무 적합성 (개발/데이터/AI 등)
# - fit: 이력서 매칭 (Haram의 Kafka/Flink/ROS 2 등 강점)
# - negative: 비-개발 직무 감점
# ---------------------------------------------------------------------------

# Hard-exclude는 정규식 기반. 매칭되면 즉시 drop.
# '우대'와 '필수'를 구분하려고 시도 — 박사/석사는 '필수' 또는 '이상'일 때만.
HARD_EXCLUDE_PATTERNS = [
    # 경력 N년 이상 (영문/숫자/한국어)
    r"경력\s*[5-9]\s*년\s*이상",
    r"경력\s*1[0-9]\s*년\s*이상",
    r"[5-9]\s*년\s*이상의?\s*경력",
    r"1[0-9]\s*년\s*이상의?\s*경력",
    r"[5-9]\+?\s*years?\b",
    r"1[0-9]\+?\s*years?\b",
    r"minimum\s+[5-9]\s+years",
    # 학위 강한 요구
    r"석사\s*(이상|학위)\s*필수",
    r"박사\s*(이상|학위)?\s*(필수|급)",
    r"phd\s+(required|필수)",
]

# 학부생이 가기 어려운 시그널 — drop 대신 큰 negative.
# 핏(fit)이 충분히 강하면 BEST에 남을 수 있음.
GRAD_ONLY_PATTERNS = [
    r"대학원\s*석박사",
    r"석박사\s*(과정|수료생|휴학생)",
    r"석박사과정",
    r"phd\s+(student|candidate)",
    r"graduate\s+student\s+(only|required)",
]
GRAD_ONLY_PENALTY = -6

# 그룹 = 가중치 dict + 그룹 cap.
# 같은 그룹 내 매칭 합이 cap을 넘으면 cap에서 멈춤 (한 분야 키워드 폭발 방지).
# 키 형식:
#   "en:kafka"     영어 word-boundary
#   "ko:백엔드"     한국어 substring
#   "raw:c++"      특수문자 포함, 정규식에서 \b 못 쓰는 케이스 (apos/bound 직접 처리)

ROLE_GROUPS = {
    "data_engineering": {
        "cap": 22,
        "keywords": {
            "ko:데이터 엔지니어": 10,
            "en:data engineer": 10,
            "en:kafka": 8,
            "en:flink": 8,
            "en:spark": 6,
            "en:airflow": 7,
            "en:clickhouse": 5,
            "en:duckdb": 4,
            "en:hadoop": 4,
            "en:etl": 5,
            "en:elt": 4,
            "ko:파이프라인": 5,
            "en:pipeline": 5,
            "ko:스트리밍": 5,
            "en:streaming": 5,
            "en:dbt": 4,
            "en:bigquery": 4,
            "en:snowflake": 4,
        },
    },
    "ai_ml": {
        "cap": 18,
        "keywords": {
            "ko:머신러닝": 6,
            "en:machine learning": 6,
            "ko:딥러닝": 5,
            "en:deep learning": 5,
            "en:llm": 5,
            "en:rag": 4,
            "ko:인공지능": 4,
            "en:ai": 3,            # 단독 'ai' (word-boundary)
            "en:ai engineer": 4,   # ai engineer 추가 가산
            "ko:ai 개발": 4,
            "en:pytorch": 4,
            "en:tensorflow": 3,
            "en:huggingface": 3,
            "en:transformers": 3,
        },
    },
    "robotics_cv": {
        "cap": 14,
        "keywords": {
            "en:ros 2": 6,
            "en:ros2": 6,
            "en:opencv": 5,
            "en:yolo": 5,
            "ko:로보틱스": 5,
            "en:robotics": 5,
            "ko:컴퓨터비전": 5,
            "en:computer vision": 5,
            "ko:자율주행": 6,
            "en:autonomous": 5,
        },
    },
    "infra_platform_role": {
        "cap": 12,
        "keywords": {
            "ko:플랫폼 엔지니어": 6,
            "en:platform engineer": 6,
            "ko:데이터 플랫폼": 6,
            "ko:데브옵스": 5,
            "en:devops": 5,
            "en:sre": 5,
            "en:mlops": 5,
            "ko:인프라": 4,
            "en:infrastructure": 4,
            "en:kubernetes": 4,
        },
    },
    "automation_role": {
        "cap": 8,
        "keywords": {
            "en:ax": 4,
            "ko:ai 전환": 4,
            "ko:업무 자동화": 4,
            "ko:자동화": 3,
            "en:automation": 3,
            "ko:업무 효율화": 3,
        },
    },
    "backend": {
        "cap": 10,
        "keywords": {
            "ko:백엔드": 4,
            "en:backend": 4,
            "ko:서버 개발": 3,
            "en:rest api": 2,
            "en:graphql": 2,
            "en:grpc": 2,
            "en:fastapi": 3,
            "en:django": 2,
            "en:flask": 2,
            "en:spring": 2,
            "en:nestjs": 2,
        },
    },
    "fullstack_role": {
        "cap": 8,
        "keywords": {
            "ko:프론트엔드": 3,
            "en:frontend": 3,
            "ko:풀스택": 3,
            "en:full stack": 3,
            "en:full-stack": 3,
            "en:react native": 3,
            "en:node.js": 3,
        },
    },
    "general_dev": {
        "cap": 8,
        "keywords": {
            "ko:소프트웨어 엔지니어": 4,
            "en:software engineer": 4,
            "ko:개발자": 3,
            "en:engineer": 2,
            "ko:sw개발": 3,
            "ko:it개발": 4,   # 인디스워크 직무 태그 — 공채 포스터 공고는 이것 말고 근거가 없음
            "ko:r&d": 2,
        },
    },
}

# 이력서 + 현재 당근 인턴 실무 기반 fit 그룹 (2026-07-05 재튜닝).
FIT_GROUPS = {
    "haram_data": {
        "cap": 25,
        "keywords": {
            "en:kafka": 9,
            "en:flink": 9,
            "en:spark": 7,
            "en:airflow": 8,          # 현재 실무 반영 (7->8)
            "en:clickhouse": 6,
            "en:duckdb": 6,
            "en:hadoop": 5,
            "ko:데이터 엔지니어": 10,
            "en:data engineer": 10,
            "ko:파이프라인": 5,
            "en:pipeline": 5,
            "ko:데이터 파이프라인": 6,   # 신규
            "en:data pipeline": 6,       # 신규
            "ko:스트리밍": 6,
            "en:streaming": 6,
            "en:etl": 6,
            "en:elt": 5,
        },
    },
    "haram_infra_platform": {   # 신설 — 현재 당근 인턴 실무 (K8s/Terraform)
        "cap": 16,
        "keywords": {
            "en:kubernetes": 6,
            "en:k8s": 6,
            "en:terraform": 5,
            "en:docker": 4,
            "en:aws": 4,
            "en:gcp": 3,
            "en:helm": 3,
            "en:argocd": 3,
            "en:ci/cd": 3,
            "en:github actions": 2,
        },
    },
    "haram_observability": {    # 신설 — Main 02 강점
        "cap": 10,
        "keywords": {
            "en:grafana": 4,
            "en:prometheus": 4,
            "en:loki": 4,
            "en:opentelemetry": 3,
            "ko:관측": 3,
            "ko:모니터링": 3,
            "en:backpressure": 3,
        },
    },
    "haram_automation": {       # 신설 — 프로젝트 3개 테마 (SAP/RPA/운영 자동화)
        "cap": 12,
        "keywords": {
            "ko:업무 자동화": 5,
            "ko:자동화": 3,
            "en:automation": 3,
            "en:rpa": 4,
            "en:sap": 4,
            "en:sap gui": 4,
        },
    },
    "haram_fullstack": {        # 기존 frontend + backend_adj 통합·확장 (다로링크 스택)
        "cap": 12,
        "keywords": {
            "en:react": 3,
            "en:next.js": 3,
            "en:react native": 4,
            "en:expo": 3,
            "en:node.js": 4,
            "en:nestjs": 3,
            "en:typescript": 3,
            "en:postgresql": 3,
            "en:redis": 3,
            "en:electron": 2,
            "en:flutter": 2,
        },
    },
    "haram_robotics": {
        "cap": 14,
        "keywords": {
            "en:ros 2": 7,
            "en:ros2": 7,
            "en:nav2": 5,       # 신규
            "en:gazebo": 4,     # 신규
            "en:turtlebot": 4,  # 신규
            "en:opencv": 5,
            "en:yolo": 5,
            "en:yolov8": 3,     # 신규
            "ko:로보틱스": 5,
            "en:robotics": 5,
            "ko:컴퓨터비전": 5,
            "en:computer vision": 5,
            "ko:자율주행": 6,
            "en:autonomous": 5,
        },
    },
    "haram_lang": {             # 기존 lang_infra 에서 언어만 분리
        "cap": 8,
        "keywords": {
            "en:python": 4,
            "raw:c++": 4,
            "en:sql": 3,
            "en:typescript": 3,
        },
    },
    "haram_llm": {
        "cap": 8,
        "keywords": {
            "en:llm": 5,
            "en:rag": 3,
            "en:prompt engineering": 3,
        },
    },
    "haram_speech": {           # 신설 — niche (Main 05 음성)
        "cap": 5,
        "keywords": {
            "en:praat": 3,
            "ko:음성 데이터": 3,
            "en:vot": 2,
            "en:f0": 2,
        },
    },
}

# 인턴/재학생/신입 가능성 (eligibility 점수)
ELIGIBILITY_KEYWORDS = {
    # 강한 시그널
    "ko:재학생": 5,
    "ko:학부생": 5,
    "ko:인턴": 3,
    "en:intern": 3,
    "en:internship": 3,
    "ko:신입": 2,
    "ko:채용연계": 3,
    "ko:채용 연계": 3,
    "ko:전환형": 3,
    "ko:공채": 2,
    "ko:공개채용": 2,
    "ko:신입사원": 1,      # '신입' +2 와 겹쳐서 합 +3
    "en:new grad": 3,
    # 자격 확인
    "ko:학력무관": 2,
    "ko:경력무관": 2,
}

# Eligibility 감점: '경력' 표기지만 '신입' 안 붙어있는 케이스 잡기.
# filter.py에서 별도 처리 (단순 substring 아니라 컨텍스트 의존).
# 각 entry: (regex, weight, conflict_keyword) — conflict_keyword가 텍스트에 있으면 패널티 무효화.
ELIGIBILITY_NEGATIVE_PATTERNS = [
    (r"\(경력\)", -4, "신입"),                # 제목 등에 (경력) 단독
    (r"\(경력\s*[2-9]\s*년", -3, "신입"),      # (경력 N년~)
    (r"경력\s*[2-9]\s*년\s*이상", -4, None),   # 명시적 N년 이상
    (r"경력\s+[2-9]\+?\s*years?\b", -4, None),
]

# 비-개발 직무 감점. 본문 fetch 후 회사 소개에서 흔히 매칭되어 폭발하지 않도록
# 그룹 cap (음수 floor) 으로 묶음. role 그룹과 비슷한 구조.
NEGATIVE_GROUPS = {
    "non_dev_roles": {
        # 비-개발 직무가 본문 여기저기 박혀도 floor=-6 까지만.
        "floor": -6,
        "keywords": {
            "ko:마케팅": -3,
            "en:marketing": -3,
            "ko:콘텐츠 기획": -3,
            "ko:영상 제작": -3,
            "ko:크리에이터": -3,
            "ko:광고": -2,
            "ko:영업": -3,
            "ko:세일즈": -3,
            "en:sales": -3,
            "ko:컨설턴트": -3,
            "ko:기획자": -2,
            "ko:총무": -3,
            "ko:인사": -2,
            "ko:재무": -2,
            "ko:회계": -2,
            "ko:사무": -2,
            "ko:디자이너": -2,
            "en:designer": -2,
            "ko:퍼포먼스": -2,
            "ko:번역": -2,
            "ko:크루": -2,
            "ko:공공기관": -2,
        },
    },
    "seniority": {
        # senior/lead 는 인턴 공고에서 강한 시그널이라 약간 빡세게.
        "floor": -4,
        "keywords": {
            "ko:senior": -2,
            "ko:시니어": -2,
            "ko:리드": -2,
        },
    },
    "off_stack": {
        # 이력서에 없는 스택. 자바/Spring 백엔드 직무도 있어서 약하게.
        # floor=-4 로 한 분야 도배되어도 -4까지만.
        "floor": -4,
        "keywords": {
            "en:swift": -2,
            "en:ios": -2,
            "en:objective-c": -2,
            "en:unity": -2,
            "en:unreal": -2,
            "en:java": -2,
            "ko:자바": -2,
            "en:spring": -1,
            "en:spring boot": -1,
        },
    },
    "experiential": {
        # 체험형 인턴은 거의 항상 우리 타겟 아님. 단발 강한 패널티.
        "floor": -5,
        "keywords": {
            "ko:체험형": -5,
        },
    },
}

# ---------------------------------------------------------------------------
# 라우팅 임계값 (v2)
# ---------------------------------------------------------------------------

# 본문 fetch 가 실패한 공고는 N일 동안 재시도 안 함 — 영구 깨진 URL 매 실행마다
# 두드리지 않도록.
FETCH_FAILED_BACKOFF_DAYS = 7

# Prefilter: 본문 보강 후보로 통과할 최소 조건.
# eligibility >= ENRICH_ELIGIBILITY_MIN 이거나 role >= ENRICH_ROLE_MIN 이면 통과.
# eligibility 는 1로 낮춤 — Saramin list raw_text 가 빈약해서 "인턴" 한 번만
# 떠도 detail fetch 후보로 넣는다. enrich 실패해도 list 점수만으로 라우팅됨.
ENRICH_ELIGIBILITY_MIN = 1
ENRICH_ROLE_MIN = 2

# 알림 임계값
MIN_ROLE_TO_NOTIFY = 4      # GENERAL 채널 최소 role
NEGATIVE_FLOOR = -5         # negative가 이보다 더 깎이면 BEST 자격 박탈

# fit 임계값은 본문 보강 여부에 따라 다름 (보강된 공고가 같은 점수라도 더 신뢰도 높음 X
# — 사실 보강된 공고의 fit 점수가 더 높게 나오는 경향이라 둘의 단위가 다름)
BEST_FIT_THRESHOLD_ENRICHED = 19
BEST_FIT_THRESHOLD_RAW = 8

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
    "라이드플럭스", "rideflux",
    "크래프톤", "krafton",
    "몰로코", "moloco",
    # 대기업 공채 — 그룹 핵심 회사만. 계열사(현대해상, 현대차증권 등)가 같이 걸리지 않게
    # '현대'·'SK' 같은 그룹명 단독은 넣지 않는다.
    "삼성전자", "samsung electronics", "삼성sds", "samsung sds",
    "sk하이닉스", "sk hynix", "sk텔레콤", "sk telecom", "sk이노베이션", "sk innovation",
    "sk주식회사", "sk(주)", "sk inc",
    "현대자동차", "hyundai motor", "기아", "현대모비스", "현대오토에버",
    "lg전자", "lg electronics", "lg에너지솔루션", "lg화학", "lg cns", "lg ai연구원",
    "한화에어로스페이스", "한화시스템",
    "포스코홀딩스", "포스코dx", "posco dx",
    "amazon web services", "아마존웹서비스", "aws korea",
    "nvidia", "엔비디아",
    "롯데이노베이트", "롯데정보통신", "롯데케미칼",
    "cj제일제당", "cj올리브네트웍스",
    "gs칼텍스", "gs리테일",
    "hd현대중공업", "hd한국조선해양",
    "신세계i&c", "이마트",
    "두산에너빌리티", "두산로보틱스",
    "ls일렉트릭", "ls electric",
    "대한항공",
    "셀트리온",
]

# 데이터 엔지니어링 공고 — 점수 라우팅과 별개로 DE 채널에 한 번 더 보낸다.
# DE 직무명은 회사마다 제각각이라 넓게 잡는다 (놓치는 것보다 섞이는 게 낫다).
# 제목이 아래 패턴에 맞거나, 본문의 data_engineering role 그룹 점수가 DE_BODY_MIN 이상이면 DE.
# 본문 기준은 Kafka + Spark/BigQuery 정도를 함께 쓰는 백엔드 공고까지 들어오게 낮게 잡는다
# (kafka 8 + bigquery 4 = 12 통과, 단독 kafka 8 은 미달. 그룹 cap 은 22).
DE_TITLE_PATTERN = (
    r"데이터\s*엔지니어|데이터\s*플랫폼|데이터\s*파이프라인|데이터\s*인프라|빅데이터|"
    r"데이터\s*개발|데이터\s*아키텍|데이터\s*웨어하우스|데이터\s*레이크|데이터\s*거버넌스|"
    r"데이터\s*엔지니어링|플랫폼\s*엔지니어|ML\s*엔지니어|머신러닝\s*엔지니어|"
    r"(?<![a-z])(data\s*engineer(ing)?|data\s*platform|data\s*pipeline|data\s*infra(structure)?|"
    r"analytics\s*engineer|big\s*data|dataops|etl|"
    # 데이터 엔지니어 대신 이런 이름으로 올라오는 경우가 많다 (예: 토스뱅크 AIOps Platform Engineer,
    # 블리츠다이나믹스 AX Problem Solver). problem solver 는 직무가 넓어 노이즈를 감수하고 넣음.
    r"mlops|llmops|aiops|ml\s*platform|ai\s*platform|ai\s*infra(structure)?|problem\s*solver|"
    r"platform\s*engineer|ml\s*engineer|machine\s*learning\s*engineer|data\s*architect|"
    r"data\s*warehouse|dw|lakehouse|data\s*lake|kafka|spark|flink|airflow|streaming)(?![a-z])"
)
DE_BODY_MIN = 12
# 제목에 '(경력)' 만 있는 공고(eligibility -5 이하)는 신입이 지원하기 어려워 DE 채널에서도 뺀다.
DE_MIN_ELIGIBILITY = -4

# 짧거나 계열사 이름의 앞부분이라 부분 일치로 넣으면 안 되는 회사. 회사명 전체가 같을 때만.
# 예: 'kt' 는 'kt is'·'kt ds'·'market' 에, '포스코' 는 포스코 계열사 전부에 걸린다.
# 비교 전에 소문자로 바꾸고 공백·'(주)'·'㈜'·'주식회사' 를 지운다.
WATCHLIST_COMPANIES_EXACT = [
    "kt", "케이티",
    "포스코", "posco",
    "aws", "amazon", "아마존",
]

# watchlist 회사라도 제목이 이 직군이면 점수 무관 알림은 안 보냄 (점수 라우팅은 그대로).
# 회사 채용 사이트·인디스워크는 직군을 거르지 않고 받으므로 여기서만 뺀다.
WATCHLIST_EXCLUDE_TITLE_PATTERN = (
    r"영업|세일즈|물류|로지스틱스|배송|풀필먼트|상담원|"
    r"(?<![a-z])(sales|logistics|fulfillment)(?![a-z])"
)
