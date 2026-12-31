# 새 공고 텔레그램 알림 검사 (가짜 post · 실제로 안 보냄): python -m pytest scripts/verify/test_notify.py -q
# notify_check.mjs 와 같은 항목 + Node 판과 결과가 같은지 (Node 판을 지우면 test_same_as_node 도 지운다)
import json, random, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'scripts'))
from notify import run, line, SITE

T, TOKEN, CHAT = '2026-11-30', '123456:TESTONLY_SECRET', '@test_channel'
def it(id_, **o): return {'id': id_, 'org': 'SH', 'title': f'공고 {id_}', 'region': '서울 강서구', 'kind': '행복주택', 'from': '2026-11-25', 'to': '2026-12-05', 'startOnly': False, 'closed': False, 'direct': False, **o}
class Fake:
    def __init__(s, status=200): s.calls, s.status = [], status
    def __call__(s, u, body): s.calls.append({'u': u, 'body': body}); return s.status
def go(feed, sent, today=T, post=None, log=lambda m: None): return run(TOKEN, CHAT, feed, sent, today, post or Fake(), log)
BASE = {'items': [it('a'), it('b', to='2026-11-20'), it('c', closed=True)]}
FEED2 = {'items': [*BASE['items'], it('d', direct=True, org='엘리스', kind='민간임대', title='[어바니엘 염창] 공실세대 모집공고')]}
S1 = go(BASE, None); S2 = go(FEED2, S1)

def test_no_secrets():
    for tok, ch in [('', CHAT), (TOKEN, ''), (None, None)]:
        k = Fake(); assert run(tok, ch, BASE, None, T, k, lambda m: None) is None and not k.calls
def test_first_run_marks_only():
    k = Fake(); s = go(BASE, None, post=k); assert not k.calls and sorted(s['new']) == ['a', 'b', 'c']
def test_one_new():
    k = Fake(); s = go(FEED2, S1, post=k)
    assert len(k.calls) == 1 and k.calls[0]['body']['chat_id'] == CHAT and k.calls[0]['u'] == f'https://api.telegram.org/bot{TOKEN}/sendMessage'
    assert k.calls[0]['body']['text'] == f'🏠 [어바니엘 염창] 공실세대 모집공고 · 강서구·민간임대 · 접수 11.25~12.05 · 출처 단지 직접 · 판정하러 가기 → {SITE}#n/d' and s['new']['d'] == T
def test_no_resend():
    k = Fake(); go(FEED2, S2, post=k); assert not k.calls
def test_closed_new_not_sent():
    k = Fake(); go({'items': [*FEED2['items'], it('old', to='2026-11-01')]}, S2, post=k); assert not k.calls
def test_due_today():
    k = Fake(); s = go(FEED2, S2, '2026-12-05', k)
    assert len(k.calls) == 2 and all(c['body']['text'].startswith('⏰ 오늘 마감 · ') for c in k.calls) and k.calls[0]['body']['text'].endswith('#n/a')
    k2 = Fake(); go(FEED2, s, '2026-12-05', k2); assert not k2.calls
def test_new_due_today_one_message():
    k = Fake(); s = go({'items': [*FEED2['items'], it('e', to=T)]}, S2, post=k)
    assert len(k.calls) == 1 and '오늘 마감 · 출처 SH' in k.calls[0]['body']['text'] and s['due']['e'] == T
def test_lines():
    assert '접수 12.03~12.10 · 출처' in line(it('p', **{'from': '2026-12-03', 'to': '2026-12-10'}), T)
    assert '접수 청약신청일 12.02 · 출처 청년안심주택' in line(it('y', org='청년안심', startOnly=True, **{'from': '', 'to': '2026-12-02'}), T)
def test_failed_not_recorded():
    k = Fake(500); s = go(FEED2, S1, post=k); assert len(k.calls) == 1 and 'd' not in s['new']
    k2 = Fake(); go(FEED2, s, post=k2); assert len(k2.calls) == 1
def boom(u, b): raise OSError('fetch failed ' + TOKEN)
def test_network_error_not_recorded(): assert 'd' not in go(FEED2, S1, post=boom)['new']
def test_many_bundled():
    many = {'items': [*BASE['items'], *(it(f'm{n}', **({'from': '2026-12-10', 'to': '2026-12-20'} if n < 3 else {})) for n in range(12))]}
    k = Fake(); s = go(many, S1, post=k)
    assert len(k.calls) == 1 and k.calls[0]['body']['text'] == f'🏠 새 공고 12건 (진행 중 9 · 접수 예정 3) · 판정하러 가기 → {SITE}#notices' and len(s['new']) == 15
def test_no_secret_in_logs():
    logs = []
    for p in (Fake(), Fake(401), boom): go(FEED2, S1, post=p, log=logs.append)
    a = '\n'.join(logs); assert len(logs) >= 5 and 'TESTONLY' not in a and 'test_channel' not in a and 'api.telegram.org' not in a
def test_drop_old_records(): assert list(go({'items': []}, {'new': {'x': '2026-09-01', 'y': '2026-11-01'}, 'due': {}})['new']) == ['y']

RK = it('rk', **{'from': '2027-01-14', 'to': '2027-01-19', 'rk': [{'l': '1순위', 'from': '2027-01-14', 'to': '2027-01-15', 'time': '17:00'}, {'l': '2순위', 'from': '2027-01-18', 'to': '2027-01-18', 'time': '17:00'}, {'l': '3·4순위', 'from': '2027-01-19', 'to': '2027-01-19', 'time': '17:00'}]})
def test_rank_dates():   # 순위마다 접수일이 다르면 순위마다 마감 알림 한 번 (장기전세 52차)
    s, got = {'new': {'rk': '2026-12-21'}, 'due': {}}, []
    for d in ('2027-01-14', '2027-01-15', '2027-01-15', '2027-01-16', '2027-01-18', '2027-01-19', '2027-01-20'):
        f = Fake(); s = go({'items': [RK]}, s, d, f); got += [(d[-2:], c['body']['text'].split(' · ')[0]) for c in f.calls]
    assert got == [('15', '⏰ 오늘 1순위 마감'), ('18', '⏰ 오늘 2순위 마감'), ('19', '⏰ 오늘 3·4순위 마감')] and '접수 1순위 01.14~01.15 · 2순위 01.18 · 3·4순위 01.19 · 출처' in line(RK, '2027-01-14')

# Node 판과 같은지: 무작위 공고 300개 × 날짜 몇 개 → line() 과 run() 결과(보낸 글·기록)를 비교
NODE = '''import { run, line } from './scripts/notify.mjs'; import { readFileSync } from 'node:fs';
const c = JSON.parse(readFileSync(0, 'utf8')); const out = [];
for (const x of c) { const calls = []; const s = await run({ token: 't', chat: 'c', feed: x.feed, sent: x.sent, today: x.today, log() {},
  fetch: async (u, o) => { calls.push(JSON.parse(o.body).text); return new Response('{}', { status: x.status }); } });
  out.push({ lines: x.feed.items.map(i => line(i, x.today)), calls, s }); }
console.log(JSON.stringify(out));'''
def test_same_as_node():
    rnd = random.Random(7); ds = [f'2026-{m:02d}-{d:02d}' for m in (11, 12) for d in (1, 5, 10, 20, 28, 30) if not (m == 11 and d == 31)]
    def item(n):
        so = rnd.random() < .2
        return {'id': f'x{n}', 'org': rnd.choice(['SH', 'LH', '청년안심', '엘리스']), 'title': f'공고 {n}', 'kind': rnd.choice(['행복주택', '', '민간임대']),
                'region': rnd.choice(['서울 강서구', '서울특별시 마포구 망원동', '서울', '']), 'from': '' if so else rnd.choice(['', *ds]), 'to': rnd.choice(['', *ds]),
                'startOnly': so, 'closed': rnd.random() < .1, 'direct': rnd.random() < .2}
    cases = [{'feed': {'items': [RK]}, 'sent': {'new': {'rk': '2026-12-21'}, 'due': {}}, 'today': t, 'status': 200} for t in ('2027-01-14', '2027-01-15', '2027-01-16', '2027-01-18', '2027-01-19', '2027-01-20')] + [{'feed': {'items': [RK]}, 'sent': {'new': {}, 'due': {}}, 'today': '2027-01-18', 'status': 200}]
    for k in range(30):
        items = [item(k * 100 + n) for n in range(rnd.choice([3, 8, 14]))]
        sent = None if k % 5 == 0 else {'new': {i['id']: rnd.choice(ds) for i in items if rnd.random() < .4}, 'due': {i['id']: rnd.choice(ds) for i in items if rnd.random() < .2}}
        cases.append({'feed': {'items': items}, 'sent': sent, 'today': rnd.choice(ds), 'status': rnd.choice([200, 200, 500])})
    js = json.loads(subprocess.run(['node', '--input-type=module', '-e', NODE], input=json.dumps(cases), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, check=True).stdout)
    for c, j in zip(cases, js):
        calls = []; s = run('t', 'c', c['feed'], c['sent'], c['today'], lambda u, b: calls.append(b['text']) or c['status'], lambda m: None)
        assert [line(i, c['today']) for i in c['feed']['items']] == j['lines']
        assert calls == j['calls'] and s == j['s']
