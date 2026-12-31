# 일정·기준·주택형·역·캘린더 검사 (인터넷 없이 · 임시 폴더에만 씀): python -m pytest scripts/verify/test_enrich.py -q
# Node 판(enrich.mjs · lib/feed-tools.js 의 ics·calName)과 같은 입력 → 같은 결과인지 (Node 판을 지우면 *_same_as_node 도 지운다 · ics 비교는 화면이 JS 를 계속 쓰므로 남긴다)
import json, os, random, shutil, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'scripts'))
os.environ['GEO_GAP_MS'] = '0'
import enrich as E
import feedtools as FT
from jsfmt import js_json

def node(code, data):
    out = subprocess.run(['node', '--input-type=module', '-e', "import { readFileSync } from 'node:fs'; const D = JSON.parse(readFileSync(0, 'utf8'));" + code],
                         input=json.dumps(data, ensure_ascii=False), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, env={**os.environ, 'GEO_GAP_MS': '0'})
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout)

def test_text_parsers_same_as_node():
    rnd = random.Random(21)
    money = ['2억 5,100만원', '251백만원', '3,813,363원', '4,542만원 이하', '1억2천만', '3천5백만원', '25,100만원', '2억5,1000만', '500만', '1.2.3만', '7백', '월 45만원', '보증금 3,450만원 / 월 임대료 21만원', '']
    whens = ['2026.11.09.(월) ~ 2026.11.10.(화) 00:00~23:00', '2026. 11. 2. ~ 11. 12. 18시', '11월 10일 ~ 11월 17일', '2026.11.11.(수) 17:00 예정', '오전 10시 ~ 오후 17시', "‘26. 12. 30 ~ 1. 2", '2/31', '13/1', '12.28~1.3 오후 3시', '']
    ws = [rnd.choice(whens) + rnd.choice(['', ' 2026-12-01', ' 24:00']) for _ in range(200)]
    js = node("import { man, parseWhen } from './scripts/enrich.mjs'; console.log(JSON.stringify({ m: D.m.map(man), w: D.w.map(x => parseWhen(x, 2026)) }))", {'m': money, 'w': ws})
    assert json.loads(js_json([E.man(x) for x in money])) == js['m'] and [E.parse_when(x, 2026) for x in ws] == js['w']

def test_addr_from_same_as_node():   # 게시판 본문 주소 줄 (12/11 '.' 을 공백 못 넘게 옮긴 버그 → 실제 피드엔 이 줄이 없어 real_feed 비교로는 못 잡음)
    ts = ['■주택위치 : 서울특별시 마포구 월드컵로 1 (망원동)', '소재지: 서울 강서구 화곡동 123-4 외 2필지 일대', '위 치 ： 경기도 성남시 분당구 1', '주 소 : 서울 중구', '주소 : 서울특별시 종로구 1',
          '설명\n  주택 위치 :  서울특별시 노원구 상계로 (상계동) 12 (A동)  \n주소: 서울 두번째 줄 무시', '', '주소 :', '■ 주택위치 : ' + '서울특별시 강남구 ' * 10,
          '■주택위치 : 서울특별시 서초구 방배동 1955번지 (총신대입구(이수)역 1번 출구)', '주소: 서울 강동구 천호대로 (천호동 (가) ((나)) 1) 12', '주소: 서울특별시 중구 (닫히지 않음']
    assert E.addr_from(ts[-3]) == '서울특별시 서초구 방배동 1955번지'   # 겹친 괄호 (youth-6917 에서 '…1955번지 역 1번 출구)' 로 남던 것)
    assert [E.addr_from(t) for t in ts] == node("import { addrFrom } from './scripts/enrich.mjs'; console.log(JSON.stringify(D.map(addrFrom)))", ts)

def test_gu_from_addr_same_as_node():   # 상세 주소 → 구 (지역이 '서울' 뿐인 SH 공고를 지도·구 필터에, 2026-12-11)
    ts = ['서울특별시 강서구 마곡동로8길 33(마곡동)', '서울시 종로구 옥인동 47-334', '서울특별시 6개 자치구', '서울특별시 강남구 개포로 621', '서울 중구 세종대로 110',
          '서울특별시 중랑구 신내로 16길 33 (신내동 315-1)', '경기도 성남시 분당구 1', '서울특별시 구로동 1', '', None]
    want = ['강서구', '종로구', '', '', '중구', '중랑구', '', '', '', '']   # 여러 구 · SH 본사 주소 · 서울 밖 · 동 이름은 ''
    assert [E.gu_from_addr(t) for t in ts] == want == node("import { guFromAddr } from './scripts/enrich.mjs'; console.log(JSON.stringify(D.map(guFromAddr)))", ts)

RK = {'id': 'rk', 'posted': '2026-12-21', 'from': '2027-01-14', 'to': '2027-01-19', 'rk': [{'l': '1순위', 'from': '2027-01-14', 'to': '2027-01-15', 'time': '17:00'}, {'l': '2순위', 'from': '2027-01-18', 'to': '2027-01-19', 'time': ''}]}
def test_rank_events():
    ev = E.events_for(RK, None); assert [(e['k'], e['d'], e['r']) for e in ev] == [('start', '2027-01-14', '1순위'), ('end', '2027-01-15', '1순위'), ('start', '2027-01-18', '2순위'), ('end', '2027-01-19', '2순위')]
    assert ev == node("import { eventsFor } from './scripts/enrich.mjs'; console.log(JSON.stringify(eventsFor(D, null)))", RK)
    s = FT.ics([{'id': 'rk', 'title': 'x', 'ev': ev}]); assert s.count('BEGIN:VEVENT') == 2 and '1순위 청약 기간 (1/15 17:00 마감)' in s.replace('\r\n ', '') and '2순위 청약 기간 (1/19 마감)' in s.replace('\r\n ', '')

def test_ics_same_as_node():   # 화면도 lib/feed-tools.js 를 쓰므로 두 판이 계속 같아야 함
    items = json.loads((ROOT / 'feed/notices.json').read_text('utf-8'))['items']
    ns = [{'id': i['id'], 'lm': i.get('lm'), 'name': FT.cal_name(i.get('title'), bool(i.get('direct'))), 'url': i.get('url'), 'ev': i.get('ev')} for i in items]
    ns.append({'id': 'x', 'title': '긴 이름 ' * 30, 'url': 'https://a/b;c,d', 'apply': 'x', 'ev': [{'k': 'end', 'l': '접수', 'd': '2026-02-31', 't': '24:00', 'q': 2}, {'k': 'start', 'l': 'a', 'd': '2026-02-20'}, {'k': 'announce', 'l': '당첨자 발표', 'd': '2026-03-05', 'e': '2026-03-06'}, {'k': 'docs', 'l': '서류', 'd': '2026-03-07', 't': '10:00'}]})
    ns.append({'id': 'rk', 'title': '제52차 장기전세주택', 'url': 'u', 'ev': E.events_for(RK, None)})   # 순위별 접수
    titles = [i.get('title') for i in items] + ["[A] 신혼부부 추가 입주자 모집공고 (공고일 '26.11.1)", '[A][B] (2026) 모집 공고문 안내', '']
    js = node("import { createRequire } from 'node:module'; const FT = createRequire(import.meta.url)('./lib/feed-tools.js');"
              "console.log(JSON.stringify({ ics: FT.ics(D.ns, { calName: '청약 체크 · 서울 진행중 공고', kinds: ['start', 'end', 'announce'], refresh: 'PT3H', dtstamp: () => '20261211T000000Z' }), n: D.t.flatMap(t => [FT.calName(t), FT.calName(t, true)]) }))", {'ns': ns, 't': titles})
    assert FT.ics(ns, cal='청약 체크 · 서울 진행중 공고', kinds=['start', 'end', 'announce'], refresh='PT3H', dtstamp=lambda n, e: '20261211T000000Z') == js['ics']
    assert [x for t in titles for x in (FT.cal_name(t), FT.cal_name(t, True))] == js['n']

def test_real_feed_same_as_node(tmp_path):   # 지금 저장소의 진짜 공고·상세로 enrich + 캘린더를 두 판으로 돌려 결과 비교 (좌표 찾기는 가짜 실패 응답)
    items = json.loads((ROOT / 'feed/notices.json').read_text('utf-8'))['items']
    for k, it in enumerate(items):   # 일정 SEQUENCE 가 바뀌는 경로도 타게 몇 개는 날짜를 바꿔 넣음
        if k % 7 == 0 and it.get('to'): it['to'] = '2026-12-31'
    now = '2026-12-11T03:45:00.000Z'; out = {}
    for lang in ('node', 'py'):
        r = tmp_path / lang; shutil.copytree(ROOT / 'feed/detail', r / 'detail', ignore=shutil.ignore_patterns('*.DOCX', '*.docx'))
        for f in ('geo.json', 'stations.json'): shutil.copy(ROOT / 'feed' / f, r / f)
        (r / 'geo.json').write_text(json.dumps({'서울특별시 없는구 1번지': {'fail': '2026-01-01', 'why': 'x'}, **json.loads((r / 'geo.json').read_text('utf-8'))}, ensure_ascii=False), 'utf-8')
        its = json.loads(json.dumps(items))
        if lang == 'node':
            res = node(f"import {{ enrich, writeCalendar }} from './scripts/enrich.mjs'; const r = {json.dumps(str(r).replace(chr(92), '/') + '/')}; const logs = [];"
                       f"const it = await enrich(D, {{ dir: r + 'detail/', geoFile: r + 'geo.json', stationsFile: r + 'stations.json', fetchFn: async () => ({{ ok: false, json: async () => [] }}), log: s => logs.push(s), danji: JSON.parse(readFileSync('feed/danji.json', 'utf8')) }});"
                       f"await writeCalendar(it, r + 'calendar.ics', new Date('{now}')); console.log(JSON.stringify({{ it: JSON.stringify(it), logs }}))", its)
            out[lang] = {'it': res['it'], 'logs': res['logs']}
        else:
            logs = []; it = E.enrich(its, r / 'detail', r / 'geo.json', r / 'stations.json', lambda u: (500, []), logs.append, danji=json.loads((ROOT / 'feed/danji.json').read_text('utf-8')))
            E.write_calendar(it, r / 'calendar.ics', datetime(2026, 12, 11, 3, 45, tzinfo=timezone.utc))
            out[lang] = {'it': js_json(it), 'logs': logs}
        out[lang]['files'] = {p.name: p.read_bytes() for p in [*(r / 'detail').glob('*.json'), r / 'geo.json', r / 'calendar.ics']}
    assert out['py']['it'] == out['node']['it'] and out['py']['logs'] == out['node']['logs']
    diff = [k for k in out['node']['files'] if out['py']['files'].get(k) != out['node']['files'][k]]; assert not diff, diff[:5]
    assert '"q":' in out['py']['it'] and len(out['py']['files']) > 40   # SEQUENCE 바뀐 경로까지 비교됨
    was = {i['id']: i['region'] for i in items}   # 지역 '서울' 뿐 → 상세 주소의 구
    now_r = {i['id']: i['region'] for i in json.loads(out['node']['it'])}
    # 기대값을 지금 피드에서 계산 (공고가 날마다 바뀌어 특정 공고 이름을 박아 두면 깨짐 · 2026-12-21): '서울'뿐인 공고 중 상세 주소에서 구를 읽을 수 있는 것은 모두 채워짐
    addr = {k: E.gu_from_addr((json.loads((ROOT / f'feed/detail/{k}.json').read_text('utf-8')) if (ROOT / f'feed/detail/{k}.json').exists() else {}).get('addr')) for k in was if was[k] == '서울'}
    assert all(now_r[k] == (f'서울 {g}' if g else '서울') for k, g in addr.items()), {k: (now_r[k], g) for k, g in addr.items()}
    if 'sh-314150' in now_r: assert now_r['sh-314150'] == '서울'   # 자립준비청년 = '6개 자치구' → 구 하나로 못 정함
    st = {i['id']: i['st'] for i in json.loads(out['node']['it'])}   # 단지 좌표·단지 역 이름 (docs/design/역_정보.md)
    if 'elyes-Uz0OVNftpzcyCz_mgKQqmg' in st: assert st['elyes-Uz0OVNftpzcyCz_mgKQqmg'] == {'n': '노량진역', 'm': 454, 'w': 9, 'src': 'geo'}   # 어바니엘 한강: 상세 주소 없음 → 단지 좌표
    if 'youth-6885' in st: assert st['youth-6885'] == {'n': '서울대벤처타운역', 'exit': '2', 'm': None, 'w': None, 'src': 'name'}   # 아는 역이 역 목록에 없음(신림선) → 봉천역을 고르지 않고 이름만 · 출구는 단지 표 '2번 출구'(2026-12-15 단지 갱신부터)

def test_station_from_danji_same_as_node(tmp_path):   # 단지 좌표·단지 역 이름 경우별 (docs/design/역_정보.md) · Node 판과 같게
    base = {'org': '엘리스', 'region': '서울', 'kind': '민간임대', 'posted': '2026-12-01', 'from': '', 'to': '', 'url': '', 'time': '', 'startOnly': False, 'direct': True, 'closed': False,
            'sch': [], 'detail': False, 'dv': '', 'ev': [], 'cr': None, 'ty': [], 'st': None}
    items = [{**base, 'id': 'a', 'title': '공실 모집', 'danji': 'd1'}, {**base, 'id': 'b', 'title': '공실 모집', 'danji': 'd2'}, {**base, 'id': 'c', 'title': '공실 모집', 'danji': 'd3'},
             {**base, 'id': 'd', 'title': '[민간임대] 이수역 근처 모집', 'danji': 'd3'}, {**base, 'id': 'e', 'title': '공실 모집', 'danji': 'nope'}, {**base, 'id': 'youth-6903', 'title': '공실 모집', 'danji': 'd3', 'detail': True}]
    dj = {'danji': [{'id': 'd1', 'll': [37.4865, 126.9819], 'station': '총신대입구(이수)역'}, {'id': 'd2', 'll': [37.6009, 127.0312], 'station': '숭곡초교역'}], 'other': [{'id': 'd3', 'll': [37.5131, 126.947]}]}
    out = {}
    for lang in ('node', 'py'):
        r = tmp_path / lang; r.mkdir(); shutil.copy(ROOT / 'feed/stations.json', r / 'stations.json'); (r / 'detail').mkdir()
        (r / 'detail/youth-6903.json').write_text(json.dumps({'id': 'youth-6903', 'addr': '서울특별시 없는구 1번지'}, ensure_ascii=False), 'utf-8')   # 상세 주소가 있으면 단지 좌표를 안 씀 (좌표 못 찾음 → 좌표 없음)
        its = json.loads(json.dumps(items))
        if lang == 'node':
            res = node(f"import {{ enrich }} from './scripts/enrich.mjs'; const r = {json.dumps(str(r).replace(chr(92), '/') + '/')};"
                       f"const it = await enrich(D.items, {{ dir: r + 'detail/', geoFile: r + 'geo.json', stationsFile: r + 'stations.json', fetchFn: async () => ({{ ok: false, json: async () => [] }}), log: () => {{}}, danji: D.dj }});"
                       "console.log(JSON.stringify(it.map(i => i.st)))", {'items': its, 'dj': dj})
            out[lang] = res
        else: out[lang] = json.loads(js_json([i['st'] for i in E.enrich(its, r / 'detail', r / 'geo.json', r / 'stations.json', lambda u: (500, []), lambda s: None, danji=dj)]))
    n = out['node']; assert out['py'] == n
    assert n[0]['n'] == '총신대입구(이수)역' and n[0]['src'] == 'geo' and n[0]['w']   # 괄호 표기 → 목록의 총신대입구역까지 거리 · 이름은 그대로
    assert n[1] == {'n': '숭곡초교역', 'm': None, 'w': None, 'src': 'name'}   # 목록에 없는 역(개통 예정) → 다른 역을 고르지 않고 이름만
    assert n[2]['n'] == '노량진역' and n[2]['src'] == 'geo' and n[3]['n'] == '이수역' and n[3]['src'] == 'geo'   # 역 이름 없음 → 가장 가까운 역 · 제목의 역이 있으면 그 역까지
    assert n[4] is None and n[5] is None   # 단지 없음 · 상세 주소가 있는데 좌표를 못 찾으면 단지 좌표로 대신하지 않음
