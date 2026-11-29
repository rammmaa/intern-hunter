"""Adapters based on the public pages' actual links/data attributes.

Never execute JavaScript from a notice. Empty/unrecognized lists fail explicitly.
"""
import re
import time
from urllib.parse import urlencode, urljoin

import requests
from bs4 import BeautifulSoup

LH = 'https://apply.lh.or.kr/lhapply/apply/wt/wrtanc/'
SEOUL = 'https://youth.seoul.go.kr'
SOCO = 'https://soco.seoul.go.kr'


def fetch(url, **kwargs):
    response = requests.get(url, timeout=25, **kwargs)
    response.raise_for_status()
    return BeautifulSoup(response.content, 'html.parser')


def parse_lh(soup):
    result = []
    for a in soup.select('a.wrtancInfoBtn[data-id1]'):
        row = a.find_parent('tr')
        cells = row.select('td')
        if len(cells) < 8:
            raise ValueError('LH list schema changed')
        title = a.get_text(' ', strip=True)
        title = re.sub(r'\s*\d+일전\s*$', '', title)
        params = dict(zip(('panId', 'ccrCnntSysDsCd', 'uppAisTpCd', 'aisTpCd'),
                          (a[f'data-id{i}'] for i in range(1, 5))))
        params['mi'] = '1026'
        result.append(dict(source='LH', id=params['panId'], title=title,
                           url=LH + 'selectWrtancInfo.do?' + urlencode(params),
                           region=cells[3].get_text(strip=True),
                           published=cells[5].get_text(strip=True).replace('.', '-')))
    return result


def lh(pages=3):
    result = {}
    for page in range(1, pages + 1):
        rows = parse_lh(fetch(LH + 'selectWrtancList.do',
                             params={'mi': '1026', 'pageIndex': page}))
        if not rows:
            raise ValueError('LH list empty or unrecognized')
        fresh = [r for r in rows if r['id'] not in result]
        result.update({r['id']: r for r in rows})
        if not fresh:
            break
        time.sleep(.5)
    # Original and corrected notices can coexist with different panIds.
    # Lists put the correction first; retain it under a shared notice identity.
    grouped = {}
    for n in result.values():
        title = re.sub(r'\[(?:정정공고|정정)\]', '', n['title'])
        key = re.sub(r'\s+', '', title) + ':' + n['published']
        grouped.setdefault(key, dict(n, id=key))
    return list(grouped.values())


def sh(pages=3):
    result = {}
    for page in range(1, pages + 1):
        soup = fetch(SEOUL + '/api/sh/list.do', params={
            'key': '2309250014', 'pageIndex': page})
        rows = soup.select('td[data-cell-header="제목"] a[onclick]')
        if not rows:
            raise ValueError('SH official Seoul mirror empty or unrecognized')
        before = len(result)
        for a in rows:
            match = re.fullmatch(r"goView\('([0-9]+)'\);?", a['onclick'])
            if not match:
                raise ValueError('SH detail link schema changed')
            # sn may be an upstream row index: use title+publication for identity.
            title = a.get_text(' ', strip=True)
            published = a.find_parent('tr').select_one(
                'td[data-cell-header="공고일"]').get_text(strip=True)
            key = title + ':' + published
            result[key] = dict(source='SH(서울시 연계)', id=key, title=title,
                               published=published, region='서울',
                               url=SEOUL + '/api/sh/view.do?' + urlencode({
                                   'key': '2309250014', 'sn': match[1]}))
        if len(result) == before:
            break
        time.sleep(.5)
    return list(result.values())


def soco(pages=3):
    result = {}
    for page in range(1, pages + 1):
        response = requests.post(SOCO + '/youth/pgm/home/yohome/bbsListJson.json',
                                 data={'bbsId': 'BMSR00015', 'pageIndex': page}, timeout=25)
        response.raise_for_status()
        data = response.json()
        rows = data['resultList']
        if not rows and page == 1:
            raise ValueError('SOCO list empty')
        for row in rows:
            key = str(row['boardId'])
            result[key] = dict(source='청년안심주택', id=key, title=row['nttSj'],
                               region='서울', published=row.get('optn1') or '',
                               url=SOCO + '/youth/bbs/BMSR00015/view.do?' + urlencode({
                                   'boardId': key, 'menuNo': '400008'}))
        if page >= int(data['pagingInfo']['totPage']):
            break
        time.sleep(.5)
    return list(result.values())


def detail(notice):
    soup = fetch(notice['url'])
    for tag in soup.select('script, style, nav, header, footer'):
        tag.decompose()
    if notice['source'] == 'LH':
        # The actual notice is inside this form; avoid global navigation/counters.
        area = soup.select_one('#sub_container')
    elif notice['source'] == '청년안심주택':
        area = soup.select_one('.board_cont')
    else:
        area = soup.select_one('#printId') or soup.select_one('#exit_content') or soup
    if area is None:
        raise ValueError('detail body missing')
    text = area.get_text(' ', strip=True)
    # Previous/next notice titles must not trigger changes in this notice.
    text = re.split(r'다음글|이전글', text)[0]
    if len(text) < 80:
        raise ValueError('detail body empty or blocked')
    if notice['source'].startswith('SH') and re.sub(r'\s+', '', notice['title']) not in re.sub(r'\s+', '', text):
        raise ValueError('SH detail identity changed; refusing unrelated notice')
    notice = dict(notice, body=text)
    # Only a labelled application interval. Never infer from publication/results.
    match = re.search(r'(?:청약신청|청약접수|접수기간|신청기간)\s*[:：]\s*([^■\n]{1,150})', text)
    notice['schedule_text'] = re.split(r'서류|당첨|계약|발표', match[1])[0].strip() if match else ''
    return notice


COLLECTORS = {'LH': lh, 'SH(서울시 연계)': sh, '청년안심주택': soco}
