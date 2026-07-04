# fit 추천 알고리즘 재튜닝 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** intern-hunter의 fit/role 점수 그룹과 라우팅 임계값을 이하람의 실제 포트폴리오 + 현재 당근 인턴 실무(K8s/Airflow/Terraform)에 맞춰 재튜닝하고, 수집·알림을 더 넓게(broad recall) 만든다.

**Architecture:** 순수 설정 변경. `intern_hunter/config.py`의 `FIT_GROUPS`/`ROLE_GROUPS`/`SEARCH_KEYWORDS`/임계값 상수와 `intern_hunter/run.py`의 `_route` 한 줄을 수정. 로직 구조는 그대로. 검증은 `tests/test_filter.py`의 회귀 테스트 + 신규 fit 테스트.

**Tech Stack:** Python 3.10+ (config는 `dict[str, int]` 가중치 맵), pytest.

## Global Constraints

- Python 3.10+ 필수 (`dict | None` 등 PEP 604 문법 사용). venv는 `python3.13`로 생성됨 (`.venv/`).
- 키워드 키 형식 규약 준수: `en:foo` = 영어 word-boundary(공백 허용), `ko:바` = 한국어 substring, `raw:c++` = 심볼 boundary.
- 같은 그룹 내 매칭 합은 `cap`(양수 그룹)/`floor`(음수 그룹)에서 멈춘다 — 키워드 폭발 방지.
- 회귀 테스트는 "절대 점수"가 아니라 "BEST/GENERAL/drop 라우팅 결과" 위주로 검증한다.
- 테스트는 repo 루트에서 `.venv` 활성화 후 `python -m pytest` 로 실행.

---

### Task 1: `FIT_GROUPS` 재구성

**Files:**
- Modify: `intern_hunter/config.py:159-234` (기존 `FIT_GROUPS` 블록 전체 교체)
- Test: `tests/test_filter.py` (신규 테스트 추가)

**Interfaces:**
- Consumes: `filter.evaluate(title, body) -> JobScore` (기존). `JobScore.fit`(int), `JobScore.fit_matched`(list[str]).
- Produces: 없음 (config 값만 변경). 그룹 이름은 `haram_data`, `haram_infra_platform`, `haram_observability`, `haram_automation`, `haram_fullstack`, `haram_robotics`, `haram_lang`, `haram_llm`, `haram_speech`.

- [ ] **Step 1: 신규 fit 동작 테스트를 먼저 작성 (실패 예정)**

`tests/test_filter.py` 의 "Role / fit" 섹션(`test_robotics_role_scores` 아래, line ~85) 뒤에 추가:

```python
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
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `python -m pytest tests/test_filter.py -k "infra_platform or automation_keywords or fullstack_keywords or observability or nav2_gazebo" -v`
Expected: 5개 FAIL (현재 그룹에 해당 키워드 없어 fit 낮음).

- [ ] **Step 3: `FIT_GROUPS` 블록을 아래로 교체**

`intern_hunter/config.py` 의 `FIT_GROUPS = { ... }` 전체(주석 `# 이력서(Haram CV) 기반 fit 그룹.` 포함 line 159–234)를 교체:

```python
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
            "ko:rpa": 4,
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
```

참고: `en:typescript` 가 `haram_lang`(3)과 `haram_fullstack`(3) 양쪽에 있어 TS 공고는 +6 — 의도된 것(사용자 주력 스택). 그룹 간 중복 가산은 기존 시스템 동작과 동일.

- [ ] **Step 4: 신규 테스트 통과 확인**

Run: `python -m pytest tests/test_filter.py -k "infra_platform or automation_keywords or fullstack_keywords or observability or nav2_gazebo" -v`
Expected: 5개 PASS.

- [ ] **Step 5: 커밋**

```bash
git add intern_hunter/config.py tests/test_filter.py
git commit -m "Retune FIT_GROUPS to portfolio + current infra stack"
```

---

### Task 2: `ROLE_GROUPS` 보강 (인프라/플랫폼/풀스택 직무)

**Files:**
- Modify: `intern_hunter/config.py:105-156` (`ROLE_GROUPS` 내 `robotics_cv` 뒤에 그룹 추가, `frontend_misc` 교체)
- Test: `tests/test_filter.py`

**Interfaces:**
- Consumes: `filter.evaluate` (기존).
- Produces: role 그룹 `infra_platform_role`(신설), `fullstack_role`(기존 `frontend_misc` 대체).

- [ ] **Step 1: role 테스트 작성 (실패 예정)**

`tests/test_filter.py` Task 1에서 추가한 fit 테스트 블록 뒤에 추가:

```python
def test_platform_engineer_role_scores():
    s = evaluate("플랫폼 엔지니어 인턴", "데이터 플랫폼, DevOps, SRE, Kubernetes, 인프라 운영")
    assert s.role >= 10  # infra_platform_role cap 12


def test_fullstack_role_scores():
    s = evaluate("풀스택 인턴", "React Native, Node.js 풀스택 개발")
    assert s.role >= 6  # fullstack_role cap 8
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_filter.py -k "platform_engineer_role or fullstack_role" -v`
Expected: 2개 FAIL.

- [ ] **Step 3: `ROLE_GROUPS` 수정**

`intern_hunter/config.py` 에서 `robotics_cv` 그룹 블록(line ~105-119) 바로 뒤에 `infra_platform_role` 추가:

```python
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
```

그리고 기존 `frontend_misc` 그룹(line ~136-145) 전체를 아래 `fullstack_role`로 교체:

```python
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
```

- [ ] **Step 4: 통과 확인**

Run: `python -m pytest tests/test_filter.py -k "platform_engineer_role or fullstack_role" -v`
Expected: 2개 PASS.

- [ ] **Step 5: 커밋**

```bash
git add intern_hunter/config.py tests/test_filter.py
git commit -m "Add infra/platform + fullstack role groups"
```

---

### Task 3: `SEARCH_KEYWORDS` 확장 + 라우팅 임계값 완화

**Files:**
- Modify: `intern_hunter/config.py:10-17` (`SEARCH_KEYWORDS`)
- Modify: `intern_hunter/config.py:344-350` (`MIN_ROLE_TO_NOTIFY`, `BEST_FIT_THRESHOLD_ENRICHED`, `BEST_FIT_THRESHOLD_RAW`)
- Modify: `intern_hunter/run.py:143` (`_route` drop 조건)
- Test: `tests/test_filter.py`

**Interfaces:**
- Consumes: `run._route(JobScore, enriched: bool) -> str`, config 상수.
- Produces: 없음.

- [ ] **Step 1: 라우팅 완화 테스트 작성 (실패 예정)**

`tests/test_filter.py` 의 "Routing" 섹션 안(`_route_for` 헬퍼 아래)에 추가:

```python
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
```

- [ ] **Step 2: 실패/통과 현황 확인**

Run: `python -m pytest tests/test_filter.py -k "platform_engineer_intern_routes or moderate_fullstack" -v`
Expected: 최소 1개 FAIL (완화 전 임계값에서 general/best 못 넘는 케이스).

- [ ] **Step 3: `SEARCH_KEYWORDS` 확장**

`intern_hunter/config.py` line 10-17 을 교체:

```python
SEARCH_KEYWORDS = [
    "인턴",
    "백엔드 인턴",
    "데이터 인턴",
    "데이터 엔지니어 인턴",      # 신규
    "AI 인턴",
    "머신러닝 인턴",
    "소프트웨어 엔지니어 인턴",
    "플랫폼 엔지니어 인턴",       # 신규
    "데브옵스 인턴",             # 신규
    "풀스택 인턴",               # 신규
]
```

- [ ] **Step 4: 임계값 상수 완화**

`intern_hunter/config.py` 에서:

```python
MIN_ROLE_TO_NOTIFY = 4      # GENERAL 채널 최소 role (5->4)
```

```python
BEST_FIT_THRESHOLD_ENRICHED = 19   # 22->19
BEST_FIT_THRESHOLD_RAW = 8          # 10->8
```

- [ ] **Step 5: `_route` drop 조건 완화**

`intern_hunter/run.py:143`:

```python
    if not strong_role and s.role + s.negative < 3:
```

를 아래로:

```python
    if not strong_role and s.role + s.negative < 2:
```

- [ ] **Step 6: 통과 확인**

Run: `python -m pytest tests/test_filter.py -k "platform_engineer_intern_routes or moderate_fullstack" -v`
Expected: 2개 PASS.

- [ ] **Step 7: 커밋**

```bash
git add intern_hunter/config.py intern_hunter/run.py tests/test_filter.py
git commit -m "Broaden search keywords and loosen routing thresholds"
```

---

### Task 4: 전체 회귀 + 수동 sanity 확인

**Files:**
- Test: `tests/test_filter.py` (기대값 갱신 필요 시)

**Interfaces:**
- Consumes: 전체 테스트 스위트.
- Produces: 없음.

- [ ] **Step 1: 전체 테스트 실행**

Run: `python -m pytest tests/ -v`
Expected: 전부 PASS. 임계값이 낮아지는 방향이라 기존 best/general 단정은 유지되고 drop 단정(marketing/career-only)도 eligibility 게이트 유지로 그대로 drop.

- [ ] **Step 2: 만약 기존 테스트가 깨지면 — 라우팅 의도 재확인 후 기대값 갱신**

깨진 테스트가 "라우팅 의도"상 여전히 옳으면(예: 완화로 인해 general→best 로 올라간 경우) 기대 assertion 을 실제 의도에 맞게 수정. 절대 점수 단정이면 부등호 여유값 조정. **로직이 아니라 테스트 기대값만** 손댄다. (marketing/career-only가 drop 안 되는 등 의도 위반이면 그건 로직 버그 → 임계값/게이트 재검토.)

- [ ] **Step 3: 대표 공고 수동 확인**

Run:
```bash
python -c "
from intern_hunter.filter import evaluate
for t,b in [
  ('데이터 엔지니어 인턴','Kafka Flink Airflow ClickHouse 파이프라인, 재학생 인턴'),
  ('플랫폼 엔지니어 인턴','Kubernetes Terraform Docker AWS 데이터 플랫폼, 인턴'),
  ('업무 자동화 인턴','SAP GUI RPA 업무 자동화 Python, 학부생'),
  ('풀스택 인턴','React Native Node.js TypeScript PostgreSQL, 인턴'),
  ('마케팅 인턴','마케팅 콘텐츠 광고 퍼포먼스'),
]:
    s=evaluate(t,b)
    print(f'{t:20s} role={s.role} fit={s.fit} elig={s.eligibility} neg={s.negative}')
"
```
Expected: 앞 4개는 role/fit 높게, 마케팅은 낮고 negative 음수. (숫자 절대값보다 상대적 크기 확인.)

- [ ] **Step 4: (선택) 실제 파이프라인 1회 dry 실행**

`.env` webhook 이 설정돼 있으면 알림이 실제로 감. 알림 없이 분포만 보려면 임시로 webhook 미설정 env 로 실행하거나, 분포 로그만 확인:

Run: `python -m intern_hunter.run 2>&1 | tail -3`
Expected: 마지막 줄 `done: new=.. best=.. general=.. watchlist=.. drop=..` 에서 best/general 이 이전보다 늘어난 broad recall 확인. (주의: webhook 있으면 신규 공고 알림 실제 발송됨.)

- [ ] **Step 5: 커밋 (테스트 기대값 갱신했을 경우만)**

```bash
git add tests/test_filter.py
git commit -m "Update regression expectations for retuned thresholds"
```

---

## Self-Review (작성자 체크 완료)

- **Spec 커버리지:** 섹션1 FIT_GROUPS→Task1, 섹션2 ROLE_GROUPS→Task2, 섹션3 SEARCH_KEYWORDS→Task3, 섹션4 임계값+_route→Task3, 섹션5 negative(변경없음)→해당 없음, 검증→Task4. 전부 매핑됨.
- **Placeholder 스캔:** 모든 step 에 실제 코드/명령/기대값 포함. TODO 없음.
- **타입 일관성:** 그룹 이름/키 형식이 filter.py 소비 방식(`_compile`, cap/floor)과 일치. `_route` 시그니처 `_route(s, enriched)` 유지.

## 실행 중 추가 (Task 5, follow-up)

Task 4 sanity 확인에서 fit 높은 자동화/AX 공고가 `ROLE_GROUPS`에 대응 그룹이 없어 role=0 → drop 되는 갭 발견. 사용자 결정으로 `automation_role`(cap 8, AX 중심; sap/rpa 제외) 신설. 상세는 스펙 §2 및 `.superpowers/sdd/task-5-brief.md`. 최종 리뷰 반영으로 FIT `haram_automation`의 중복 `ko:rpa` 제거(=`en:rpa`와 이중 계산 방지).
