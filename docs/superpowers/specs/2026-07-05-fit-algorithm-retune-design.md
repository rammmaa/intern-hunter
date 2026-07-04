# fit 추천 알고리즘 재튜닝 설계

- 날짜: 2026-07-05
- 대상: `intern_hunter/config.py` (일부 `filter.py`/`run.py` 영향 확인)
- 목표: 오래된 "Haram CV" 하드코딩 fit 그룹을 **실제 포트폴리오 + 현재 당근 인턴 실무**에 맞춰 재튜닝. 방향은 정밀도보다 **넓은 recall** ("이미 인턴 중이라 다음 자리는 가볍게 폭넓게").

## 배경

- fit 축(`FIT_GROUPS`)이 BEST 채널 라우팅을 결정하는데, 내용이 낡음.
- 실제 강점인 **업무·운영 자동화(SAP scripting/RPA), 풀스택(Node/TS/PG/Redis/RN), 관측(Loki/backpressure)** 가 전무.
- 현재 당근 인턴 실무 스택 **Kubernetes / Airflow / Terraform** 미반영 (K8s는 아예 없음).
- Spark/Airflow/AWS/Terraform 등은 config엔 있으나 — Airflow/Terraform은 실무로 실화됨, 나머지는 유지.

범위: **Approach B** = FIT_GROUPS 재튜닝 + ROLE_GROUPS 보강 + SEARCH_KEYWORDS 확장 + 라우팅 임계값 완화. (사용자 승인 2026-07-05)

## 변경 상세

### 1. `FIT_GROUPS` 재구성

| 그룹 | cap | 내용 |
|------|-----|------|
| `haram_data` | 25 | 유지. `en:airflow` 7→8, `ko:데이터 파이프라인`/`en:data pipeline` 추가 |
| `haram_infra_platform` (신설) | 16 | kubernetes 6, k8s 6, terraform 5, docker 4, aws 4, gcp 3, helm 3, argocd 3, ci/cd 3, github actions 2 |
| `haram_observability` (신설) | 10 | grafana 4, prometheus 4, loki 4, opentelemetry 3, 관측 3, 모니터링 3, backpressure 3 |
| `haram_automation` (신설) | 12 | 업무 자동화 5, 자동화 3, automation 3, rpa 4, sap 4, sap gui 4 |
| `haram_fullstack` (기존 frontend+backend_adj 통합) | 12 | react 3, next.js 3, react native 4, expo 3, node.js 4, typescript 3, postgresql 3, redis 3, nestjs 3, electron 2, flutter 2 |
| `haram_robotics` | 14 | 기존 + nav2 5, gazebo 4, turtlebot 4, yolov8 3 |
| `haram_lang` (신설, lang_infra에서 분리) | 8 | python 4, c++ 4, sql 3, typescript 3 |
| `haram_llm` | 8 | 유지 |
| `haram_speech` (신설) | 5 | praat 3, 음성 데이터 3, vot 2, f0 2 |

- 기존 `haram_lang_infra`(14)는 `haram_lang`(8) + `haram_infra_platform`(16)으로 분리·확장.
- 기존 `haram_frontend`(8)/`haram_backend_adj`(6)는 `haram_fullstack`(12)로 통합.
- 키 형식은 기존 규약 유지: `en:` word-boundary, `ko:` substring, `raw:` 심볼(`raw:c++`).
- cap 은 그룹 내 키워드 폭발 방지 목적 — 신설 그룹 cap 은 위 표 값.

### 2. `ROLE_GROUPS` 보강

- `infra_platform_role` 신설 (cap 12): 플랫폼 엔지니어 6, platform engineer 6, 데브옵스 5, devops 5, sre 5, mlops 5, 데이터 플랫폼 6, 인프라 4, kubernetes 4.
- 기존 `frontend_misc`(cap 6) → `fullstack_role`로 확장: `en:react native`, `en:node.js` 커버 추가 (`ko:풀스택`/`en:full stack` 유지). cap 은 8로 소폭 상향.
- `automation_role` 신설 (cap 8): AX 중심 — `en:ax` 4, `ko:ai 전환` 4, `ko:업무 자동화` 4, `ko:자동화` 3, `en:automation` 3, `ko:업무 효율화` 3. **sap/rpa 는 ROLE 에 넣지 않음** (사무·절차 자동화 공고 유입 방지 — FIT `haram_automation` 에는 포트폴리오 매칭용으로만 존재). fit 높은 자동화/AX 공고가 role=0 으로 drop 되던 sanity 갭 대응. (구현 중 sanity 확인으로 추가된 항목.)

### 3. `SEARCH_KEYWORDS` 확장

기존 6개 + 추가: `"데이터 엔지니어 인턴"`, `"플랫폼 엔지니어 인턴"`, `"데브옵스 인턴"`, `"풀스택 인턴"`.
- 영향: wanted/saramin 검색 루프가 키워드당 1회씩 도므로 실행시간 증가. 429/503 재시도는 기존 존재.

### 4. 라우팅 임계값 완화

| 상수 | 현재 → 변경 |
|------|-------------|
| `BEST_FIT_THRESHOLD_ENRICHED` | 22 → 19 |
| `BEST_FIT_THRESHOLD_RAW` | 10 → 8 |
| `MIN_ROLE_TO_NOTIFY` | 5 → 4 |

- `run.py` `_route`: drop 조건 `not strong_role and s.role + s.negative < 3` → `< 2`.
- eligibility 게이트(경력전용 컷, general 은 `eligibility >= 0`)는 **유지**.

### 5. negative 그룹

변경 없음. `off_stack`(java/spring/ios/swift 등)은 사용자 스택이 아니므로 감점 유지.

## 부작용 / 트레이드오프

- 섹션 3+4로 **알림 볼륨 증가** (의도된 broad recall). 부담되면 섹션 4를 되돌려 완화 가능.
- fit 그룹 수 증가 → 매 공고당 정규식 매칭 수 증가하나 성능 영향 미미 (키워드 수백 개 수준).

## 검증

- 기존 `tests/` 의 scoring/routing 회귀 테스트가 임계값·그룹 변경으로 깨질 수 있음 → 기대값 갱신 필요.
- 대표 공고 몇 건(데이터 엔지니어 / 플랫폼 / 자동화 / 풀스택 / 로보틱스)에 대해 `evaluate()` 수동 확인.
- 실제 `python -m intern_hunter.run` dry(웹훅 유지) 1회 돌려 best/general/watchlist 분포가 합리적인지 확인.

## 범위 밖 (YAGNI)

- 알림 일일 캡/볼륨 가드레일(Approach C) — 이번엔 안 함.
- 새 소스 추가, 당근 careers 페이지 변경 대응 — 별도 작업.
