# intern-hunter

공고 수집 + 필터링 + 디스코드 알림 반자동 시스템. 1주차 MVP.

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

새 공고가 있으면 디스코드로 알림이 옴. 중복은 SQLite(`data/jobs.db`)로 걸러짐.

## 구조

- `intern_hunter/config.py` — 내 프로필 / 필터 조건
- `intern_hunter/storage.py` — SQLite 스키마 + upsert
- `intern_hunter/sources/wanted.py` — 원티드 내부 API
- `intern_hunter/sources/saramin.py` — 사람인 HTML 파싱
- `intern_hunter/filter.py` — 규칙 기반 1차 필터 + 점수화
- `intern_hunter/notify.py` — 디스코드 webhook
- `intern_hunter/run.py` — 오케스트레이터

## 범위 원칙

자동화는 "지원 직전까지"만. 최종 제출 클릭은 사람이 한다.
개인용 도구. 재배포/상업화 금지.
