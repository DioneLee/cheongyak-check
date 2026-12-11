# IndexNow 검사 (가짜 fetch · 실제로 안 보냄): python -m pytest scripts/verify/test_indexnow.py -q
# indexnow_check.mjs 와 같은 항목 + Node 판과 plan() 결과가 같은지 (Node 판을 지우면 test_same_as_node 도 지운다)
import json, random, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'scripts'))
from indexnow import plan, run, SITE

K = '0123456789abcdef0123456789abcdef'
L = 'M\tn/old.html\nA\tn/new.html\nD\tn/gone.html\nM\tn/index.html\nM\tsitemap.xml'
class Fake:
    def __init__(s, live=lambda u: True): s.posts, s.gets, s.live = [], [], live
    def __call__(s, u, body=None):
        if body is not None: s.posts.append({'u': u, 'b': body}); return 200 if 'naver' in u else 202
        s.gets.append(u); return 200 if s.live(u) else 404
nop = lambda *a: None

def test_plan():
    p = plan(L)
    assert p['urls'] == ['https://seoul-cheongyak-check.pages.dev', SITE + 'n/', SITE + 'n/old', SITE + 'n/new', SITE + 'n/gone'] and p['probe'] == SITE + 'n/new'
    assert plan('D\tn/gone.html')['probe'] is None and plan('M\tn/index.html\nM\trss.xml') is None and plan('') is None
    assert len(plan('\n'.join(f'A\tn/x{k}.html' for k in range(150)))['urls']) == 100
def test_post_both():
    f, logs = Fake(), []; run(L, K, K + '\n', f, nop, logs.append)
    assert [x['u'] for x in f.posts] == ['https://api.indexnow.org/indexnow', 'https://searchadvisor.naver.com/indexnow']
    assert f.posts[0]['b'] == {'host': 'seoul-cheongyak-check.pages.dev', 'key': K, 'keyLocation': f'{SITE}{K}.txt', 'urlList': plan(L)['urls']}
    assert all('gone' not in u for u in f.gets)
    a = '\n'.join(logs); assert 'api.indexnow.org → 202' in a and 'searchadvisor.naver.com → 200' in a
def test_wait_then_send_or_skip():
    n, waits = [0], []
    def live(u): n[0] += 1; return n[0] > 6
    f = Fake(live); run(L, K, K, f, waits.append, nop); assert waits == [15] * 3 and len(f.posts) == 2
    g, logs = Fake(lambda u: False), []; run(L, K, K, g, nop, logs.append); assert not g.posts and '300초 안에 사이트 반영 안 됨' in logs[0]
def test_nothing_sent():
    for lt, key, kf in [('M\tn/index.html', K, K), (L, '', K), (L, K, 'other'), (L, '../x', '../x')]:
        f = Fake(); run(lt, key, kf, f, nop, nop); assert not f.posts and not f.gets
    logs = []
    def bad(u, body=None):
        if body is not None: raise TypeError('x')
        return 200
    run(L, K, K, bad, nop, logs.append); assert sum('실패 TypeError' in s for s in logs) == 2

def test_same_as_node():
    rnd = random.Random(3); names = ['n/a.html', 'n/index.html', 'n/b-1.html', 'n/x/y.html', 'sitemap.xml', 'n/c.htm', 'n/', 'n/d e.html']
    cases = ['\n'.join(f"{rnd.choice('AMDRX')}{rnd.choice(['\t', ' ', '  '])}{rnd.choice(names)}" for _ in range(rnd.randint(0, 6))) for _ in range(300)]
    cases += ['\n'.join(f'A\tn/x{k}.html' for k in range(150)), ' A\tn/a.html \r\n', 'M\tn/a.html\nM\tn/a.html']
    js = json.loads(subprocess.run(['node', '--input-type=module', '-e', "import { plan } from './scripts/indexnow.mjs'; import { readFileSync } from 'node:fs'; console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(plan)))"],
                                   input=json.dumps(cases), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, check=True).stdout)
    assert [plan(c) for c in cases] == js

def test_urllib_calls_send_user_agent(monkeypatch):   # urllib 기본 User-Agent(Python-urllib/…)는 Cloudflare 가 403 → 사이트 반영 확인이 늘 실패했음 (2026-12-11 실행 48716506668)
    import urllib.request, net, notify, indexnow
    seen = []
    class R:
        status = 200
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def read(s): return b''
        def geturl(s): return 'https://x/'
        headers = {}
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=None: seen.append(req.get_header('User-agent')) or R())
    indexnow.http('https://x/a'); indexnow.http('https://x/b', {'a': 1}); notify.post_json('https://x/c', {'a': 1})
    net.fetch('https://x/d'); net.fetch('https://x/e', headers={'User-Agent': 'Mozilla/5.0 (cheongyak-check feed)'})
    assert seen == ['node', 'node', 'node', 'node', 'Mozilla/5.0 (cheongyak-check feed)'], seen
