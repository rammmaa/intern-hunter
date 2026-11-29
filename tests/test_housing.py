from datetime import date
from bs4 import BeautifulSoup
from housing_hunter.run import events, fingerprint, init_db, interval, process, relevant
from housing_hunter.sources import parse_lh


def notice(**kwargs):
    return dict(source='LH', id='test', title='서울수서 행복주택 청년', region='서울특별시',
                published='2026-11-19', url='https://apply.lh.or.kr/', body='공식 본문',
                schedule_text='2026.11.30 ~ 2026.12.01', **kwargs)


def test_intro_does_not_suppress_deadline():
    db = init_db(':memory:')
    sent = []
    send = lambda p: sent.append(p) is None
    n = notice()
    assert process(db, n, date(2026, 11, 20), send)
    assert len(sent) == 1
    process(db, n, date(2026, 11, 29), send)
    assert len(sent) == 2
    assert '3일 이내' in sent[-1]['content']
    process(db, n, date(2026, 11, 29), send)
    assert len(sent) == 2
    process(db, n, date(2026, 11, 30), send)
    assert len(sent) == 3
    assert '접수 시작' in sent[-1]['content']


def test_failed_delivery_is_retried():
    db = init_db(':memory:')
    n = notice()
    assert not process(db, n, date(2026, 11, 29), lambda p: False)
    assert db.execute('SELECT count(*) FROM deliveries').fetchone()[0] == 0
    assert db.execute('SELECT count(*) FROM notices').fetchone()[0] == 0
    assert process(db, n, date(2026, 11, 29), lambda p: True)


def test_change_retried_and_deadline_time_change_realerts():
    db = init_db(':memory:')
    n = notice()
    process(db, n, date(2026, 11, 29), lambda p: True)
    n['schedule_text'] = '2026.11.30 10:00 ~ 2026.12.01 16:00'
    assert not process(db, n, date(2026, 11, 29), lambda p: False)
    assert db.execute('SELECT version FROM notices').fetchone()[0] != fingerprint(n)
    sent = []
    process(db, n, date(2026, 11, 29), lambda p: sent.append(p) is None)
    assert '변경' in sent[0]['content'] and '3일 이내' in sent[0]['content']


def test_schedule_parsing_does_not_use_results():
    n = notice()
    n['schedule_text'] = '2026.11.30 ~ 2026.12.01 서류제출대상자 발표일 : 2026.12.04'
    assert interval(n) == (date(2026, 11, 30), date(2026, 12, 1))
    n['schedule_text'] = '‘26. 11. 30. (월) 00:00 ~ 23:00'
    assert interval(n) == (date(2026, 11, 30),) * 2
    n['schedule_text'] = '11/30 ~ 12/1'
    assert interval(n) == (None, None)


def test_expired_and_far_not_ineligible():
    n = notice()
    assert relevant(n)  # Distance is a preference, not an eligibility exclusion.
    assert events(n, None, date(2026, 12, 2)) == []
    n['title'] = '서울역 어반허브 청년안심주택'
    assert not relevant(n)


def test_lh_actual_data_attributes():
    html = '''<table><tr><td>1</td><td>행복주택</td><td>
    <a class="wrtancInfoBtn" data-id1="123" data-id2="03" data-id3="06" data-id4="10">
    서울수서 행복주택 <em>1일전</em></a></td><td>서울특별시</td><td>파일</td>
    <td>2026.11.19</td><td>2026.12.01</td><td>공고중</td></tr></table>'''
    n = parse_lh(BeautifulSoup(html, 'html.parser'))[0]
    assert n['id'] == '123'
    assert n['title'] == '서울수서 행복주택'
    assert 'panId=123' in n['url']
    assert n['published'] == '2026-11-19'
