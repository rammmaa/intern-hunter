# intern-hunter

공고 수집 + 필터링 + 디스코드 알림 반자동 시스템. 개인용.

청년 주거 공고 알림은 별도 모듈 `python -m housing_hunter.run`으로 실행한다.
[설정·수집 범위·제한·cron 안내](docs/housing.md)를 참고한다.

## 동작

1. 5개 소스에서 공고를 긁어온다 (Wanted / Saramin / Jobkorea / Greeting / Greenhouse).
2. 제목+본문에서 4축 점수를 매긴다 — eligibility / role / fit / negative.
3. 점수에 따라 BEST / GENERAL / WATCHLIST / drop 으로 라우팅.
4. 새 공고만 디스코드 채널별 webhook으로 푸시. 중복은 SQLite로 차단.

## 설치

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # 이미 .env 있으면 skip. webhook URL 채워넣기
```

## 실행

```bash
python -m intern_hunter.run
```

cron 으로 돌릴 때는 [scripts/run.sh](scripts/run.sh) 가 venv 활성화 + cwd 세팅까지 처리해 줌.

## 구조

```text
intern_hunter/
├── config.py          # 키워드/그룹 가중치/임계값/watchlist 회사 목록
├── storage.py         # SQLite 스키마 + upsert + ALTER TABLE 마이그레이션
├── filter.py          # v2 점수화 (eligibility/role/fit/negative 분리)
├── notify.py          # 디스코드 webhook (best/general/watchlist 채널)
├── run.py             # 오케스트레이터 (collect → enrich → score → route → notify)
└── sources/
    ├── wanted.py      # 내부 JSON API (검색)
    ├── saramin.py     # HTML 파싱 (검색)
    ├── jobkorea.py    # /starter/ 인턴 필터 페이지 SSR
    ├── greeting.py    # greetinghr.com __NEXT_DATA__ (RideFlux 등)
    ├── greenhouse.py  # boards-api.greenhouse.io 공식 API (당근 등)
    └── _detail.py     # 본문 보강 fetcher (소스별 분기)
```

## 점수 체계 (v2)

이전엔 단일 점수였는데, 본문이 길어지면 회사 소개 키워드가 폭발해서
점수가 부풀려지는 문제가 있었음. 그래서 4축으로 분리:

| 축 | 의미 | 사용처 |
| --- | --- | --- |
| `eligibility` | 인턴/재학생/신입 자격 시그널 | 음수면 grad-only 패널티, 임계값 미달이면 BEST 박탈 |
| `role` | 직무 적합성 (개발/데이터/AI 등) | GENERAL 채널 진입 기준 |
| `fit` | 이력서 매칭 (Kafka/Flink/ROS 2 등) | BEST 채널 진입 기준 |
| `negative` | 비-개발 직무 감점 | drop 결정에 사용 |

각 축 안에서 그룹별 cap을 둬서 한 분야 키워드 도배되어도 한도까지만 적립됨
(예: `data_engineering` 그룹 cap=22). negative 도 동일하게 그룹별 floor 를
두어, 회사 소개 본문에 비-개발 부서 (마케팅/영업/회계/...) 가 잔뜩 나열돼도
`-6` 까지만 깎이도록 제한했음.

### 채널 라우팅

`run.py` 의 `_route()`:

- `hard_excluded` (경력 5년+, PhD 필수 등 정규식 매치) → drop
- `role >= 10` 이면 negative 합 가드 무시 (직무 자체가 명확히 개발이면 회사
  소개 negative 노이즈는 봐줌)
- 그렇지 않으면 `role + negative < 3` → drop
- `fit >= BEST_FIT_THRESHOLD` 이고 `eligibility >= -8` → **BEST**
- `role >= MIN_ROLE_TO_NOTIFY` 이고 `eligibility >= 0` → **GENERAL**
- 회사명이 `WATCHLIST_COMPANIES` 매칭 → **WATCHLIST** (점수 무관, 위 라우팅과 별개로 추가 알림)
- 제목이 `DE_TITLE_PATTERN` 에 맞거나 본문 data_engineering 점수가 `DE_BODY_MIN` 이상 → **DE** 채널에
  한 번 더 (위 채널과 중복 허용, `DISCORD_WEBHOOK_DE` 없으면 건너뜀)

`BEST_FIT_THRESHOLD` 는 본문 보강 여부에 따라 다름 (raw=10, enriched=22).
같은 점수라도 본문 fetch 후의 fit은 단위가 다르기 때문.

### Body enrichment

리스트 단계에서 prefilter (`eligibility>=2` 또는 `role>=2` 또는 watchlist) 만
통과한 공고는 detail fetcher 로 본문 보강. enriched 결과는 DB에 저장되어
다음 실행에서는 재요청 안 함 (`body_status='enriched'`).

Greenhouse 는 `?content=true` 로 list에 본문 포함 → `_already_enriched` 마커.
Jobkorea 는 detail이 SPA라 보강 불가 → list 정보로만 라우팅.

## DB

`data/jobs.db` (SQLite). 스키마는 [storage.py](intern_hunter/storage.py)
에 정의되어 있고, 새 컬럼은 `ensure_columns()` 가 ALTER TABLE 로 채워 넣음.

조회 예:

```sql
SELECT source, route, COUNT(*) FROM jobs GROUP BY source, route;
SELECT title, company, fit_score, role_score FROM jobs
  WHERE route='best' ORDER BY fit_score DESC LIMIT 20;
```

## 새 회사 추가

- **Greenhouse**: [greenhouse.py](intern_hunter/sources/greenhouse.py) `SITES`
  에 `(slug, label)` 추가. `boards-api.greenhouse.io/v1/boards/{slug}/jobs` 가
  열려있는지 먼저 확인.
- **Greeting**: [greeting.py](intern_hunter/sources/greeting.py) `SITES` 에
  `(subdomain, list_path, label, location)` 추가.
- **WATCHLIST 만**: [config.py](intern_hunter/config.py) `WATCHLIST_COMPANIES`
  에 회사명만 추가. 별도 소스 없이 Wanted/Saramin 결과 중에서 매칭됨.

## 테스트

```bash
pytest tests/
```

[tests/test_filter.py](tests/test_filter.py) 가 점수/라우팅 회귀를 잡는다.
키워드 가중치나 임계값 만질 때 먼저 돌려서 기존 라우팅 결과가 깨지지 않는지
확인.

## 운영 노트

- cron: `scripts/run.sh` 가 실패하면 fallback webhook으로 짧은 에러 ping +
  `logs/last_run.log` 마지막 1.5KB 동봉.
- Wanted/Saramin 은 비공식 endpoint — 검색 사이 sleep 2초, 429/503 한 번만
  재시도. cron 주기를 1시간보다 짧게 잡지 말 것.
- 본문 fetch 실패한 공고는 7일 동안 재시도 안 함 (`body_status='fetch_failed:날짜'`).
- 마감 지난 공고는 알림 스킵 (DB에는 남음). Saramin/Jobkorea 의 `~ MM/DD` 표기는
  연도 정보가 없어서 4개월 이상 과거면 내년 공고로 추정.
- 한 공고당 알림은 한 채널에만 — best/general 점수가 있으면 그 채널만,
  그렇지 않고 watchlist 회사면 watchlist 채널만.

## 범위 원칙

자동화는 "지원 직전까지"만. 최종 제출 클릭은 사람이 한다.
개인용 도구. 재배포/상업화 금지.
