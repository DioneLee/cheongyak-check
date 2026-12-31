# 주소 정리·robots·엘리스 출처 검사 (인터넷 없이): python -m pytest scripts/verify/test_sources.py -q
# Node 판(url.mjs · net.mjs · sources/elyes.mjs)과 같은 입력 → 같은 결과인지 (Node 판을 지우면 *_same_as_node 도 지운다)
import json, random, subprocess, sys
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'scripts'))
from url import http_url
from net import robots_allows
from sources import elyes

def node(code, data):
    return json.loads(subprocess.run(['node', '--input-type=module', '-e', "import { readFileSync } from 'node:fs'; const D = JSON.parse(readFileSync(0, 'utf8'));" + code],
                                     input=json.dumps(data), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, check=True).stdout)

def test_http_url_same_as_node():
    feed = json.loads((ROOT / 'feed/notices.json').read_text('utf-8'))['items']
    us = [i.get('url') for i in feed] + [
        'javascript:alert(1)', 'data:text/html,x', ' HTTPS://Www.EX.com:443/a b/한?q=가 b#f g', 'http://ex.com', 'http://ex.com:80/', 'https://ex.com:8443/x',
        'https://ex.com/a/./b/../c', 'https://ex.com/a/..', 'https://ex.com\\a\\b', '/relative', 'ftp://x/y', 'https://', 'https://ex.com/%7Euser/%zz', None, 12,
        'https://ex.com/a?b=1&c=2#x', "https://ex.com/a'b?c'd", 'https://ex.com/{x}`y`', 'https://user:pw@ex.com/', 'http://ex.com/a\tb\nc', 'https://EX.com./',
        'https://www.myhome.go.kr/hws/portal/sch/selectRsdtRcritNtcDetailView.do?pblancId=1234', 'https://ex.com:99999/', 'https://ex.com:/x', 'https://한글.kr/경로']
    assert [http_url(u) for u in us] == node("import { httpUrl } from './scripts/url.mjs'; console.log(JSON.stringify(D.map(httpUrl)))", us)

def test_hug_rounds():   # 손으로 옮긴 HUG 회차: 날짜·주소 모양 (오타 막기)
    rows = json.loads((ROOT / 'scripts/sources/hug.json').read_text('utf-8')); assert len({r['feedId'] for r in rows}) == len(rows)
    for r in rows:
        n = r['feedId'].removeprefix('hug-'); assert n.isdigit() and f'제{n}차' in r['title'] and r['org'] == 'HUG' and r['region'] == '서울' and r['kind'] == '든든전세'
        for d in ('posted', 'from', 'to'): assert date.fromisoformat(r[d]).isoformat() == r[d]
        assert r['posted'] <= r['from'] <= r['to'] and 0 < (date.fromisoformat(r['to']) - date.fromisoformat(r['from'])).days < 40 and r['url'].startswith('https://www.khug.or.kr/')
        assert r['basic']['schedule'][0]['date'].startswith(r['from'].replace('-', '.')) and r['to'].replace('-', '.') in r['basic']['schedule'][0]['date']

def test_robots_same_as_node():
    txts = ['User-agent: *\nDisallow: /admin\nDisallow: /gcms/brd\nUser-agent: ClaudeBot\nDisallow: /', 'User-agent: *\r\nAllow:/', '',
            'User-agent : *\nAllow : /\nDisallow : /hws/com/fms/cvplFileDownload.do', 'User-agent: Googlebot\nDisallow: /\n\nUser-agent: *\nDisallow: /x # 주석',
            'User-agent: a\nUser-agent: *\nDisallow: /p', '<!DOCTYPE html><html>', 'Disallow: /orphan']
    paths = ['/', '/admin/x', '/gcms/brd/1', '/hws/com/fms/cvplFileDownload.do', '/x', '/p/q', '/orphan']
    cases = [[t, p] for t in txts for p in paths]
    assert [robots_allows(t, p) for t, p in cases] == node("import { robotsAllows } from './scripts/net.mjs'; console.log(JSON.stringify(D.map(([t, p]) => robotsAllows(t, p))))", cases)

def test_elyes_same_as_node():
    rnd = random.Random(11); names = [*elyes.DANJI, '하단 롯데캐슬', '']
    dates = ['11/6~11/8', "'26.11.13(금) 10~15시", '26.11.05~26.11.08', "'26.11.09", '12/30~1/2', '2026.1.5 ~ 1.7', '13/40', '11.3 09:30', '3/1~2/1', '‘25.12.29~‘26.1.2 18:00']
    heads = ['접수기간: ', '접수: ', '모집기간 : ', '접수일 ', '신청 기간：', '청약일', '안내 ']
    tails = ['', ' (마감되었습니다)', ' [마감]', ' 당첨자 발표', ' &amp; 추가 &#39;모집&#39;']
    posted = ['2026-11-01', '2026-06-15', '2026-12-28', '2026-02-31', '', '2025-01-10']
    rows = []
    for k in range(400):
        n = rnd.choice(names); t = (f'[{n}] ' if n else '') + rnd.choice(['공실세대 모집공고 ', '추가모집 ']) + f'[{rnd.choice(heads)}{rnd.choice(dates)}]' + rnd.choice(tails)
        rows.append({'nt_title': t, 'row_input_date': rnd.choice(posted).replace('-', '.') + ' 10:00', 'nt_idx': rnd.choice(['abc+/d==', 12345, 'x y', None, ''])})
    td = [[r['nt_title'], p] for r in rows[:200] for p in posted[:3]]
    js = node("import { titleDates, parse } from './scripts/sources/elyes.mjs'; const u = new Set(); const p = parse({ recruitList: D.rows }, { unknown: u });"
              "console.log(JSON.stringify({ td: D.td.map(([t, p]) => titleDates(t, p)), p, u: [...u], o: (await import('./scripts/sources/elyes.mjs')).OTHERS }))", {'rows': rows, 'td': td})
    u = {}
    assert [elyes.title_dates(t, p) for t, p in td] == js['td']
    assert elyes.parse({'recruitList': rows}, u) == js['p'] and list(u) == js['u'] and elyes.OTHERS == js['o']
    assert sum(1 for x in js['td'] if x) > 50 and len(js['p']) > 30   # 비교가 빈 결과끼리가 아님
