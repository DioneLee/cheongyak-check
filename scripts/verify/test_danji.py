# 단지 정보 검사 (인터넷 없이 · 임시 폴더에만 씀): python -m pytest scripts/verify/test_danji.py -q
# 서울시 응답은 새로 받지 않고, 저장소의 feed/danji.json · danji_bbs.json 으로 같은 모양의 가짜 응답(목록·상세·게시판)을 만들어
# Node 판(danji.mjs)과 Python 판이 같은 danji.json · danji_bbs.json · 요청 순서를 만드는지 비교 (Node 판을 지우면 이 비교도 지운다)
import json, os, random, shutil, subprocess, sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'scripts'))
import net, danji as D

def kr(v):   # 21550 → '2억1천5백50만'
    v = int(v); a, b, c, d = v // 10000, v % 10000 // 1000, v % 1000 // 100, v % 100
    return (f'{a}억' if a else '') + (f'{b}천' if b else '') + (f'{c}백' if c else '') + f'{d}만'
def fake_site(rnd):
    dj = json.loads((ROOT / 'feed/danji.json').read_text('utf-8'))['danji']; hist = json.loads((ROOT / 'feed/danji_bbs.json').read_text('utf-8'))['items']
    rows = []
    for k, d in enumerate(dj):
        r = {'homeCode': d['id'], 'homeName': d['name'].replace('&', '&amp;'), 'adresGu': d.get('guFix') or d['gu'], 'optionSubway': d.get('sub') or ''}
        dep, rent = d.get('dep') or [None, None], d.get('rent') or [None, None]
        if dep[0] is not None: r['moneyDepositLow' if k % 3 else 'fnMoneyDepositLow'] = dep[0] * 10000 if k % 3 else kr(dep[0])
        if dep[1] is not None: r['fnMoneyDepositHigh'] = kr(dep[1]) + (' 원' if k % 5 == 0 else '')
        if rent[0] is not None: r['moneyRentalLow' if k % 2 else 'fnMoneyRentalLow'] = str(rent[0] * 10000) if k % 2 else kr(rent[0])
        if rent[1] is not None: r['fnMoneyRentalHigh'] = kr(rent[1])
        rows.append(r)
    rows.insert(5, {'homeCode': '9999', 'homeName': '2026년 2차 공공임대 모집공고'})
    views = {}
    for d in dj:
        ll = d.get('ll') or [rnd.choice([37.5, 40.1]), 127.0]
        views[d['id']] = (f'<html><script>var xpos = "{ll[1]}"; var ypos = \'{ll[0]}\';</script><style>.a{{}}</style><dl><dt>시행사 :</dt><dd>{(d.get("dev") or "").replace("&", "&amp;")}</dd>'
                          f'<dt>홈페이지 :</dt>\n<dd> {d.get("home") or "javascript:x"} </dd><dt>대표전화 :</dt><dd>문의 {d.get("tel") or "없음"}</dd></dl></html>')
    pages = [hist[i:i + 10] for i in range(0, len(hist), 10)]
    bbs = {str(p + 1): {'pagingInfo': {'totPage': len(pages)}, 'resultList': [{'boardId': int(h['id']) if h['id'].isdigit() else h['id'], 'nttSj': h['t'].replace('&', '&amp;'), 'optn1': h['d'] + ' 10:00:00'} for h in pg]} for p, pg in enumerate(pages)}
    return {'list': {'resultList': rows}, 'views': views, 'bbs': bbs}, dj, hist

def respond(site, url, body):   # → (status, 글자)
    u = urlparse(url); q = parse_qs(u.query); b = parse_qs(body or '')
    if u.path == '/robots.txt': return 404, ''
    if u.path.endswith('yoHomeListJson.json'): return 200, json.dumps(site['list'], ensure_ascii=False)
    if u.path.endswith('bbsListJson.json'): return 200, json.dumps(site['bbs'].get((b.get('pageIndex') or ['1'])[0], {'resultList': []}), ensure_ascii=False)
    if u.path.endswith('view.do'):
        c = q['homeCode'][0]; return (500, '') if c.endswith('7') else (200, site['views'].get(c, ''))
    return 404, ''

NODE = r'''import { readFileSync, writeFileSync } from 'node:fs'; const D = JSON.parse(readFileSync(0, 'utf8')); const calls = [];
globalThis.fetch = async (url, o) => { const body = o?.body ? String(o.body) : ''; calls.push(`${o?.method || 'GET'} ${url} ${body}`); const [s, t] = D.resp[`${url}\n${body}`] ?? [404, '']; return new Response(t, { status: s }); };
const M = await import(D.mod); const r = await M.refreshDanji({ openIds: new Set(D.open), force: true });
console.log(JSON.stringify({ note: r.note, calls }));'''

def test_parsers_same_as_node():
    site, dj, hist = fake_site(random.Random(1))
    titles = [h['t'] for h in hist[:300]] + ['[청년안심주택] 남영역 용산 원효 루미니 추가 모집 공고', '아무 단지 아님']
    js = json.loads(subprocess.run(['node', '--input-type=module', '-e', "import { readFileSync } from 'node:fs'; const D = JSON.parse(readFileSync(0, 'utf8')); const M = await import('./scripts/danji.mjs');"
                                    "const list = M.parseList(D.list); console.log(JSON.stringify({ list, views: D.views.map(M.parseView), bbs: M.parseBbs(D.bbs), m: D.titles.map(t => M.matchDanji(t, list)?.id ?? null),"
                                    "money: D.money.map(M.money), sub: D.subs.map(M.subway) }))"],
                                   input=json.dumps({'list': site['list'], 'views': list(site['views'].values()), 'bbs': site['bbs']['1'], 'titles': titles,
                                                     'money': ['2억1천5백50만', '4천8백0만', '16만', '16만원', '만', 'x', '1억 2천만 원', None], 'subs': [d.get('sub') for d in dj] + ['6호선 화랑대역 6번출구 146m, 도보 2분', '', None, '2호선·신분당선 강남역(예정) 1,200m']},
                                                    ensure_ascii=False), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, check=True).stdout)
    lst = D.parse_list(site['list'])
    assert json.loads(D.js_json(lst)) == js['list'] and len(lst) > 90
    assert [D.parse_view(v) for v in site['views'].values()] == js['views'] and D.parse_bbs(site['bbs']['1']) == js['bbs']
    assert [(lambda d: d and d['id'])(D.match_danji(t, lst)) for t in titles] == js['m'] and sum(1 for x in js['m'] if x) > 50
    assert json.loads(D.js_json([D.money(x) for x in ['2억1천5백50만', '4천8백0만', '16만', '16만원', '만', 'x', '1억 2천만 원', None]])) == js['money']
    assert json.loads(D.js_json([D.subway(s) for s in [d.get('sub') for d in dj] + ['6호선 화랑대역 6번출구 146m, 도보 2분', '', None, '2호선·신분당선 강남역(예정) 1,200m']])) == js['sub']

def test_refresh_same_as_node(tmp_path, monkeypatch):   # 하루 1번 갱신 전체: 일부 단지는 상세 다시 읽기(실패 섞임) · 게시판은 새 글만 · 접수 중 단지 표시
    site, dj, hist = fake_site(random.Random(2))
    prev = json.loads((ROOT / 'feed/danji.json').read_text('utf-8'))
    for k, d in enumerate(prev['danji']):
        if k % 2: d['viewAt'] = '2026-01-01'
        if k % 9 == 0: d.pop('ll', None)
    old_bbs = {'items': hist[15:], 'complete': True}
    open_ids = [d['id'] for d in dj[::10]]
    resp = {}
    def keyed(url, body=''): s = respond(site, url, body); resp[f'{url}\n{body}'] = s; return s
    for d in dj: keyed(D.VIEW(d['id']))
    for p in range(1, 12): keyed(D.BBS, f'bbsId=BMSR00015&pageIndex={p}')
    keyed(D.LIST, 'pageNum=1&rowCount=300&searchPresale=&searchTheme=&searchMovinHoman=&searchHouseType=&searchHouseForm=&searchAdresGu=&searchSil=&searchWrd=')
    keyed('https://soco.seoul.go.kr/robots.txt')
    out = {}
    for lang in ('node', 'py'):
        r = tmp_path / lang; (r / 'feed').mkdir(parents=True)
        (r / 'feed/danji.json').write_text(json.dumps(prev, ensure_ascii=False), 'utf-8'); (r / 'feed/danji_bbs.json').write_text(json.dumps(old_bbs, ensure_ascii=False), 'utf-8')
        if lang == 'node':
            shutil.copytree(ROOT / 'scripts', r / 'scripts', ignore=lambda d, fs: [f for f in fs if not (f.endswith('.mjs') or f == 'sources') or f == 'verify'])
            res = json.loads(subprocess.run(['node', '--input-type=module', '-e', NODE], input=json.dumps({'resp': resp, 'open': open_ids, 'mod': (r / 'scripts/danji.mjs').as_uri()}, ensure_ascii=False),
                                            capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'SCRAPE_GAP_MS': '0'}, check=True).stdout)
        else:
            calls = []
            def fake(url, method='GET', data=None, headers=None, timeout=60):
                from urllib.parse import urlencode
                body = urlencode(data) if isinstance(data, dict) else (data or ''); calls.append(f'{method} {url} {body}')
                s, t = resp.get(f'{url}\n{body}', (404, '')); return net.Resp(s, url, t.encode())
            monkeypatch.setattr(net, 'fetch', fake); monkeypatch.setattr(net, 'GAP_MS', 0); net._robots.clear()
            x = D.refresh_danji(set(open_ids), True, r / 'feed/danji.json', r / 'feed/danji_bbs.json'); res = {'note': x['note'], 'calls': calls}
        out[lang] = {**res, 'files': {f: (r / 'feed' / f).read_bytes() for f in ('danji.json', 'danji_bbs.json')}}
    assert out['py']['note'] == out['node']['note'] and out['py']['calls'] == out['node']['calls']
    assert out['py']['files'] == out['node']['files']
    assert '실패' in out['py']['note'] and len(out['py']['calls']) > 50 and b'\xec\xb2\xad\xec\x95\xbd\xec\xa4\x91' in out['py']['files']['danji.json']   # 상세 실패·많은 요청·'청약중' 까지 비교됨

def test_match_rules():   # 4글자보다 짧은 이름은 안 맞춤 · 가장 긴 이름 · 'OO역 ' 뺀 이름도 (danji_check.mjs 와 같은 규칙)
    L = [{'id': 'a', 'name': 'ABC'}, {'id': 'b', 'name': '가나다라'}, {'id': 'c', 'name': '가나다라마'}, {'id': 'd', 'name': '강남역 바사아자차'}]
    assert D.match_danji('xABCx', L) is None and D.match_danji('[모집] 가나다라마 추가', L)['id'] == 'c' and D.match_danji('바사아자차 공고', L)['id'] == 'd'

def test_station_typo_fixed():   # 원본 사이트 오타 '중정로역' → 충정로역 (역 이름·sub 칸 모두 · Node 판과 같게)
    data = {'resultList': [{'homeCode': 20000352, 'homeName': '충정로역 어바니엘 위드 더 스타일 충정로', 'adresGu': '서대문구', 'optionSubway': '2호선, 5호선 중정로역 8번 출구 70m'},
                           {'homeCode': 1, 'homeName': '아무 단지', 'adresGu': '중구', 'optionSubway': None}]}
    js = json.loads(subprocess.run(['node', '--input-type=module', '-e', "import { readFileSync } from 'node:fs'; import * as M from './scripts/danji.mjs'; console.log(JSON.stringify(M.parseList(JSON.parse(readFileSync(0, 'utf8')))))"],
                                   input=json.dumps(data, ensure_ascii=False), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, check=True).stdout)
    py = json.loads(D.js_json(D.parse_list(data)))
    assert py == js and py[0]['station'] == '충정로역' and py[0]['sub'] == '2호선, 5호선 충정로역 8번 출구 70m' and '중정로' not in json.dumps(py, ensure_ascii=False)
