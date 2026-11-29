"""python -m housing_hunter.run [--dry-run] [--pages 3]."""
import argparse
from datetime import date, datetime, timedelta
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
import requests

from .sources import COLLECTORS, detail

ROOT = Path(__file__).resolve().parent.parent
KST = ZoneInfo('Asia/Seoul')
log = logging.getLogger(__name__)
NEAR = ('신촌', '창천', '대현', '이대', '북아현', '연희', '연남', '가좌', '홍은')
EXCLUDED = ('어반허브', '세이지움', '선릉 마에스트로')
RELEVANT = re.compile('청년|대학생|행복주택|장기안심|매입임대|전세임대|월세지원|이사비|중개보수|보증료|임차보증금')
DATE = re.compile(r"(?:[‘’']?)(\d{4}|\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})")


def dates(text):
    """Full year dates only; no guessed years or guessed midnight deadlines."""
    found = []
    for y, m, d in DATE.findall(text):
        try:
            found.append(date(int(y) + (2000 if len(y) == 2 else 0), int(m), int(d)))
        except ValueError:
            pass
    return found


def interval(notice):
    text = notice.get('schedule_text', '')
    # Stop before unrelated results/submission dates in flattened page text.
    text = re.split('서류|당첨|계약|발표', text)[0]
    ds = dates(text)
    if not ds:
        return None, None
    if len(ds) >= 2:
        return (ds[0], ds[1]) if ds[0] <= ds[1] else (None, None)
    # Explicit same-day time range, e.g. 26.11.30 00:00 ~ 23:00.
    if re.search(r'\d{1,2}:\d{2}\s*[~∼～]\s*\d{1,2}:\d{2}', text):
        return ds[0], ds[0]
    return None, None


def relevant(n):
    title = n['title']
    if any(x in title for x in EXCLUDED):
        return False
    # Mixed youth/newlywed notices are retained. No salary/student assumptions.
    if re.search('고령자|홀몸어르신|가정어린이집', title) and not re.search('청년|행복주택', title):
        return False
    if n['source'] == 'LH' and not any(x in n.get('region', '') for x in ('서울', '경기', '인천', '전국')):
        return False
    return n['source'] == '청년안심주택' or bool(RELEVANT.search(title))


def fingerprint(n):
    # Body excludes view counts/navigation; schedule changes are never hidden.
    fields = {k: n.get(k, '') for k in ('title', 'body', 'schedule_text')}
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def events(n, previous, today):
    start, end = interval(n)
    if end and end < today:
        return []
    version = fingerprint(n)
    result = []
    if previous is None:
        published = dates(n.get('published', ''))
        # Bootstrap historical lists without flooding stale unknown-deadline notices.
        if (end and end >= today) or (published and 0 <= (today - published[0]).days <= 14):
            result.append(('new', '신규 발견 · 조건 확인 필요'))
    elif previous != version:
        result.append(('changed:' + version, '공식 본문 변경 · 변경 내용 확인 필요'))
    if start and end and start <= today <= end:
        result.append(('opened:' + start.isoformat(), '접수 시작일 경과 · 일정 확인'))
    if end and timedelta(0) <= end - today <= timedelta(days=3):
        # Include schedule so an important closing-time change creates a new alert.
        key = hashlib.sha256(n['schedule_text'].encode()).hexdigest()[:16]
        result.append(('deadline:' + key, '3일 이내 마감 · 마감 시각 확인'))
    return result


def payload(n, labels):
    near = any(x in n['title'] + n.get('body', '') for x in NEAR)
    fields = [
        {'name': '일정 (KST)', 'value': (n.get('schedule_text') or '접수기간·시각 원문 확인 필요')[:900]},
        {'name': '판정', 'value': '추가 조건 확인 필요 — 혼인·소득·자산·자동차·휴학/재직·청약통장 요건 미심사'},
        {'name': '비용·통학', 'value': '보증금 감액전환 / 월세+이자+관리비 / 계약금 선납 / 실제 통학경로 확인 필요'},
        {'name': '검증 범위', 'value': '공식 웹 본문 수집. PDF/HWP 첨부 자격·임대료 자동 검증은 미지원. 신청 가능 확정 아님.'},
    ]
    return {'content': '🏠 ' + ' · '.join(labels), 'allowed_mentions': {'parse': []},
            'embeds': [{'title': n['title'][:256], 'url': n['url'],
                        'description': ('신촌 생활권 키워드 포함 · 경로 확인 필요' if near else '거리 비교 필요'),
                        'color': 0x2ECC71 if near else 0x95A5A6, 'fields': fields,
                        'footer': {'text': n['source'] + ' | 게시일 ' + n.get('published', '')}}]}


def deliver(webhook, data):
    # Do not log exceptions containing the webhook credential.
    try:
        response = requests.post(webhook, json=data, timeout=15)
        if response.status_code == 429:
            log.error('Discord rate limited; retry next run')
            return False
        return 200 <= response.status_code < 300
    except requests.RequestException:
        log.error('Discord request failed; retry next run')
        return False


def init_db(path):
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE IF NOT EXISTS notices (key TEXT PRIMARY KEY, version TEXT, data TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS deliveries (key TEXT, event TEXT, sent_at TEXT, PRIMARY KEY(key,event))')
    return db


def process(db, n, today, sender):
    key = n['source'] + ':' + n['id']
    row = db.execute('SELECT version FROM notices WHERE key=?', (key,)).fetchone()
    pending = [(event, label) for event, label in events(n, row[0] if row else None, today)
               if not db.execute('SELECT 1 FROM deliveries WHERE key=? AND event=?', (key, event)).fetchone()]
    if pending and not sender(payload(n, [label for _, label in pending])):
        return False  # Leave BOTH snapshot and delivery pending for retry.
    with db:
        db.execute('INSERT OR REPLACE INTO notices VALUES (?,?,?)',
                   (key, fingerprint(n), json.dumps(n, ensure_ascii=False)))
        for event, _ in pending:
            db.execute('INSERT OR IGNORE INTO deliveries VALUES (?,?,?)',
                       (key, event, datetime.now(KST).isoformat()))
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true', help='no Discord posts or persistent state changes')
    parser.add_argument('--pages', type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.pages <= 20:
        parser.error('--pages must be 1..20')
    load_dotenv(ROOT / '.env')
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    webhook = os.getenv('DISCORD_WEBHOOK_HOUSING') or os.getenv('DISCORD_WEBHOOK_URL')
    if not args.dry_run and not webhook:
        raise SystemExit('Set DISCORD_WEBHOOK_HOUSING or DISCORD_WEBHOOK_URL; no notices marked sent')
    directory = ROOT / 'data'
    directory.mkdir(exist_ok=True)
    with (directory / 'housing.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('housing run already active')
        db = init_db(':memory:' if args.dry_run else directory / 'housing.db')
        today = datetime.now(KST).date()
        failures = []
        notices = {}
        for name, collect in COLLECTORS.items():
            try:
                rows = collect(args.pages)
                log.info('%s: %d collected', name, len(rows))
                for n in rows:
                    if relevant(n):
                        notices[n['source'] + ':' + n['id']] = n
            except Exception as exc:
                failures.append(name + ': ' + type(exc).__name__)
        # Re-fetch tracked notices even after they fall off the first list pages.
        for key, raw in db.execute('SELECT key,data FROM notices'):
            n = json.loads(raw)
            _, end = interval(n)
            pub = dates(n.get('published', ''))
            if (end and end >= today) or (not end and pub and (today - pub[0]).days <= 30):
                notices.setdefault(key, n)
        sender = (lambda p: print(json.dumps(p, ensure_ascii=False)) is None) if args.dry_run else (lambda p: deliver(webhook, p))
        for n in sorted(notices.values(), key=lambda x: not any(k in x['title'] for k in NEAR)):
            try:
                if not process(db, detail(n), today, sender):
                    failures.append(n['source'] + ': delivery failed')
            except Exception as exc:
                failures.append(n['source'] + ': detail ' + type(exc).__name__)
        if failures:
            message = '⚠️ 주거 공고 점검 일부 실패 (공고 없음이 아님): ' + ', '.join(sorted(set(failures)))
            log.error(message)
            # One health notification per KST day, only after successful delivery.
            key = 'health:' + today.isoformat()
            if not db.execute('SELECT 1 FROM deliveries WHERE key=?', (key,)).fetchone():
                if sender({'content': message[:1900], 'allowed_mentions': {'parse': []}}):
                    with db:
                        db.execute('INSERT INTO deliveries VALUES (?,?,?)', (key, 'failed', datetime.now(KST).isoformat()))
        db.close()
        return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
