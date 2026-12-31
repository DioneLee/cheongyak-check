# 공고 피드 검사 (인터넷·진짜 키 없이 · 임시 폴더에만 씀): python -m pytest scripts/verify/test_feed.py -q
# Node 판(feed.mjs)과 Python 판(feed.py)을 같은 가짜 응답·같은 시각으로 돌려 비교 (Node 판을 지우면 이 비교도 지운다)
#  · test_functions_same_as_node: feed_check.mjs 의 가짜 응답(LH·마이홈·SH·청년안심) + 오류 응답 → 출처별 결과·합치기·마감일 읽기·키 지우기
#  · test_main_same_as_node: 지금 저장소의 공고 62건으로 가짜 응답을 다시 만들고, scripts·feed 를 임시 폴더에 복사해 두 판의 main 을 통째로 돌림
#    → feed/ 아래 모든 파일(notices·calendar·geo·detail…) · 미룸 기록 · 화면 출력 · 오류 출력 · 요청 목록 비교 (Gemini·Claude 키 없음 → AI 안 부름)
import inspect, json, os, shutil, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qsl, unquote
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'scripts'))
NOW = 1797044400000   # 2026-12-11 03:00 UTC (서울 12:00)
KEY = 'TEST%2BKEY%3D%3D-only'   # 가짜 키 (Encoding 키 모양)
ENV = {'DATA_GO_KR_KEY': KEY, 'SCRAPE_GAP_MS': '0', 'GEO_GAP_MS': '0', 'DETAIL_RETRY_MS': '0', 'DETAIL_GAP_PRIMARY_MS': '0', 'DETAIL_GAP_LITE_MS': '0', 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
DROP = ('GEMINI_API_KEY', 'ANTHROPIC_API_KEY', 'GITHUB_ACTIONS', 'DETAIL_ALLOW_REAL', 'DETAIL_NOTICE')
def clean_env(**more): return {**{k: v for k, v in os.environ.items() if k not in DROP}, **ENV, **more}   # 환경 변수는 검사 안에서만 (모듈에서 바꾸면 test_detail 의 가짜 키까지 지움)
import net, feed as F
from jsfmt import js_json
def T(n): return (datetime.fromtimestamp(NOW / 1000, timezone.utc) + timedelta(hours=9, days=n)).strftime('%Y-%m-%d')
SH_ROBOTS = '\n'.join(['User-agent: *', 'Disallow: /admin', 'Disallow: /gcms/brd', 'User-agent: ClaudeBot', 'Disallow: /'])

# 가짜 세상: 같은 표(W)를 두 판이 같은 규칙으로 돌려줌 (JS 는 FAKE_JS · Python 은 fake)
FAKE_JS = r'''import { readFileSync } from 'node:fs';
const W = globalThis.__W ?? JSON.parse(readFileSync(process.env.FAKE_WORLD, 'utf8')); globalThis.__REQ = [];
const RealDate = Date; globalThis.Date = class extends RealDate { constructor(...a) { if (a.length) super(...a); else super(W.now); } static now() { return W.now; } };
const J = x => JSON.stringify(x);
function route(u, m) { const q = k => u.searchParams.get(k), h = u.hostname, p = u.pathname;
  if (W.mode === 'down') throw Object.assign(new TypeError('fetch failed'), { cause: { code: 'ECONNRESET' } });
  if (p === '/robots.txt') return W.robots[h] != null ? [200, W.robots[h]] : [404, ''];
  if (W.mode === '500') return [500, 'x'];
  if (W.mode === 'xml') return [200, '<OpenAPI_ServiceResponse><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg></OpenAPI_ServiceResponse>'];
  if (W.mode === 'maint') return [200, '<html>점검 중</html>'];
  if (p.includes('lhLeaseNoticeInfo1')) return [200, J([{ dsSch: [] }, { dsList: q('UPP_AIS_TP_CD') === '06' && q('PAGE') === '1' ? W.lh : [], resHeader: [] }])];
  if (p.includes('rsdtRcritNtcList')) return [200, J({ header: { resultCode: '00' }, body: { totalCount: W.myhome.length, item: q('pageNo') === '1' ? W.myhome : [] } })];
  if (h === 'www.i-sh.co.kr' && p.endsWith('list.do')) return [200, p.includes('m_247') ? W.sh : '<table>getDetailView</table>'];
  if (h === 'soco.seoul.go.kr' && p.endsWith('bbsListJson.json')) return [200, J(W.youth)];
  if (h === 'soco.seoul.go.kr' && p.endsWith('view.do') && W.views[q('boardId')]) return [200, W.views[q('boardId')]];
  if (h === 'www.elyes.co.kr' && p.endsWith('/list')) return [200, J(W.elyes)];
  if (h === 'nominatim.openstreetmap.org' && W.geo[q('q')]) return [200, J(W.geo[q('q')])];
  return [404, ''];
}
globalThis.fetch = async (url, o = {}) => { const u = new URL(String(url)), m = o.method || 'GET';
  globalThis.__REQ.push(`${m} ${u.href} ${String(o.body ?? '')}`);
  if ((W.abort || []).some(a => u.href.includes(a)))   // 응답 읽는 도중 끊김 (record.mjs 검사용)
    return new Response(new ReadableStream({ start(c) { c.enqueue(new TextEncoder().encode('<p>부분 응답')); c.error(new Error('aborted')); } }), { status: 200 });
  const [s, b] = route(u, m); return new Response(b, { status: s }); };'''

def fake(W, req):
    def f(url, method='GET', data=None, headers=None, timeout=60):
        body = urlencode(data) if isinstance(data, dict) else data.decode() if isinstance(data, bytes) else data or ''
        req.append(f'{method} {url} {body}'); u = urlsplit(url); q = dict(parse_qsl(u.query, keep_blank_values=True)); h, p = u.hostname, u.path
        def r(s, b): return net.Resp(s, url, b.encode() if isinstance(b, str) else json.dumps(b, ensure_ascii=False).encode())
        if W['mode'] == 'down': raise net.NetError('ECONNRESET')
        if p == '/robots.txt': return r(200, W['robots'][h]) if h in W['robots'] else r(404, '')
        if W['mode'] == '500': return r(500, 'x')
        if W['mode'] == 'xml': return r(200, '<OpenAPI_ServiceResponse><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg></OpenAPI_ServiceResponse>')
        if W['mode'] == 'maint': return r(200, '<html>점검 중</html>')
        if 'lhLeaseNoticeInfo1' in p: return r(200, [{'dsSch': []}, {'dsList': W['lh'] if q.get('UPP_AIS_TP_CD') == '06' and q.get('PAGE') == '1' else [], 'resHeader': []}])
        if 'rsdtRcritNtcList' in p: return r(200, {'header': {'resultCode': '00'}, 'body': {'totalCount': len(W['myhome']), 'item': W['myhome'] if q.get('pageNo') == '1' else []}})
        if h == 'www.i-sh.co.kr' and p.endswith('list.do'): return r(200, W['sh'] if 'm_247' in p else '<table>getDetailView</table>')
        if h == 'soco.seoul.go.kr' and p.endswith('bbsListJson.json'): return r(200, W['youth'])
        if h == 'soco.seoul.go.kr' and p.endswith('view.do') and W['views'].get(q.get('boardId')): return r(200, W['views'][q['boardId']])
        if h == 'www.elyes.co.kr' and p.endswith('/list'): return r(200, W['elyes'])
        if h == 'nominatim.openstreetmap.org' and W['geo'].get(q.get('q')): return r(200, W['geo'][q['q']])
        return r(404, '')
    return f

def sh_row(seq, title, day): return f'''<tr><td>1</td><td class="txtL"><a href="#" onclick="javascript:getDetailView('{seq}');return false;"><span class="icoNew">NEW</span>
  {title}</a></td><td>매입주택공급부</td><td class="num">
  {day}</td><td class="num">10</td></tr>'''
def view(title, fr, to, tm='23:00', ann=True):
    a = lambda d: f"‘{d[2:4]}. {d[5:7]}. {d[8:]}. (월)"
    return (f'<h3>{title}</h3><p>[공급일정]</p><p>■청약신청 : {a(fr)} ~ {to[5:7]}. {to[8:]}. (화) 00:00 ~ {tm}</p>' + (f'<p>■서류심사 대상자 발표 : {a(T(9))} 17:00 예정</p>' if ann else '') +
            '<p>■ 청약신청 페이지 : https://naver.me/x</p><p>■주택위치 : 서울특별시 마포구 월드컵로 1 (망원동)</p><p>다음글</p>')
def d8(n): return T(n).replace('-', '')

def check_world():   # feed_check.mjs 의 가짜 응답 그대로 (+ 발표 줄)
    return {'now': NOW, 'mode': '', 'robots': {'www.i-sh.co.kr': SH_ROBOTS}, 'geo': {}, 'elyes': {'recruitList': [], 'pagination': {'i_iTotalPageCnt': 1}},
        'lh': [{'PAN_ID': '1001', 'PAN_NM': '[정정공고] 서울 행복주택 입주자 모집', 'CNP_CD_NM': '서울특별시', 'AIS_TP_CD_NM': '행복주택', 'PAN_NT_ST_DT': T(-2).replace('-', '.'), 'CLSG_DT': T(5).replace('-', '.'), 'DTL_URL': 'https://apply.lh.or.kr/x?PAN_ID:1001', 'ALL_CNT': 2},
               {'PAN_ID': '1002', 'PAN_NM': '지난 공고', 'CLSG_DT': T(-1).replace('-', '.'), 'ALL_CNT': 3}, {'PAN_ID': '1003', 'PAN_NM': '한참 지난 공고', 'CLSG_DT': T(-31).replace('-', '.'), 'ALL_CNT': 3},
               {'PAN_NM': 'PAN_ID 없음 · 링크에서', 'DTL_URL': 'https://apply.lh.or.kr/y?PAN_ID:1004', 'CNP_CD_NM': '서울특별시', 'PAN_DT': T(-1).replace('-', '')}, {'PAN_ID': '1001', 'PAN_NM': '중복'}],
        'myhome': [{'pblancId': 'A1', 'pblancNm': '서울 행복주택 입주자 모집 공고', 'suplyInsttNm': '한국토지주택공사', 'brtcNm': '서울특별시', 'signguNm': '마포구', 'suplyTyNm': '행복주택', 'rcritPblancDe': d8(-2), 'beginDe': d8(3), 'endDe': d8(5), 'pcUrl': 'https://www.myhome.go.kr/a1',
                    'hsmpNm': '마포 행복주택', 'houseTyNm': '아파트', 'totHshldCo': '63', 'rentGtn': '46500000', 'enty': '4650000', 'mtRntchrg': '225000', 'przwnerPresnatnDe': '20270305', 'refrnc': '02-6265-0620', 'url': 'https://www.kohom.or.kr/x', 'fullAdres': '서울특별시 마포구 1'},
                   {'pblancId': 'A1', 'pblancNm': '서울 행복주택 입주자 모집 공고', 'signguNm': '용산구', 'brtcNm': '서울특별시', 'rentGtn': '12345678', 'mtRntchrg': '9999.5', 'totHshldCo': 0},
                   {'pblancId': 'B2', 'pblancNm': '장기전세 모집', 'suplyInsttNm': 'SH서울주택도시공사', 'brtcNm': '서울특별시', 'signguNm': '강서구', 'rcritPblancDe': d8(-1), 'beginDe': d8(10), 'endDe': d8(12), 'pcUrl': 'javascript:alert(1)'},
                   {'pblancId': 'C3', 'pblancNm': '  경기 공고  ', 'suplyInsttNm': '경기 주택 도시 공사 아주 긴 이름입니다', 'brtcNm': '경기도', 'beginDe': d8(1), 'endDe': d8(1)}, {'pblancNm': 'id 없음'}],
        'sh': '<table><tbody>' + ''.join([sh_row('9001', '[청년형] 특화형 매입임대주택(구로구) 입주자 모집 공고', T(-3)), sh_row('9002', '2026년 마곡 도전숙 예비1차 당첨자 발표', T(-1)),
              sh_row('9003', '고덕강일지구 3단지 토지임대부 분양주택 입주자모집공고', T(-2)), sh_row('9004', '희망돌보미(사무지원) 모집공고', T(-1)), sh_row('9005', '오래된 장기전세 입주자 모집 공고', T(-40)), sh_row('9006', '행복주택 계약기간 연장 입주자 모집 공고', T(-1))]) + '</tbody></table>',
        'youth': {'pagingInfo': {'totPage': 1}, 'resultList': [{'boardId': 7001, 'nttSj': '[민간임대] 개봉역 세이지움 &amp; 개봉 추가모집공고', 'optn1': T(-1), 'optn4': T(3), 'optn2': '2'},
                  {'boardId': 7002, 'nttSj': '[공공임대] 지난 공고', 'optn1': T(-9), 'optn4': T(-2), 'optn2': '1'}, {'boardId': 7003, 'nttSj': ''}, {'boardId': 'a b&c', 'nttSj': '<b>특수</b> 아이디', 'optn4': ''}]},
        'views': {'7001': view('[민간임대] 개봉역 세이지움 &amp; 개봉 추가모집공고', T(3), T(4))}}

FN_JS = r'''const F = await import(process.env.FEED_MJS), out = {};
const run = async (k, f) => { try { out[k] = await f(); } catch (e) { out[k] = 'ERR ' + e.message; } };
await run('lh', () => F.fetchLH()); await run('my', () => F.fetchMyHome()); await run('sh', () => F.fetchSH({ pages: 1 })); await run('yo', () => F.fetchYouth());
const C = globalThis.__C;
out.build = C.today.map(t => F.buildFeed([...(Array.isArray(out.my) ? out.my : []), ...(Array.isArray(out.lh) ? out.lh : []), ...(Array.isArray(out.sh) ? out.sh : []), ...(Array.isArray(out.yo) ? out.yo : []), ...C.extra], t, C.prev));
out.due = C.due.map(([t, s]) => F.parseDue(t, s)); out.ann = C.due.map(([t]) => F.parseAnnounce(t)); out.norm = C.titles.map(t => [F.normTitle(t), F.fixKey(t), F.orgOf(t)]);
out.ymd = C.ymd.map(F.ymd); out.scrub = C.scrub.map(F.scrub); out.key = F.dataKey(); out.req = globalThis.__REQ;
out.tag = F.tagDanji(C.tag, C.dj); out.basic = F.myhomeBasic(C.basic);
console.log(JSON.stringify(out));'''
CASES = {'due': [['[공급일정]\n■모집공고 : ‘26. 11. 05. (목)\n■청약신청 : ‘26. 11. 09. (월) ~ 11. 10. (화) 00:00 ~ 23:00\n■서류심사 대상자 발표 : ‘26. 11. 11. (수) 17:00 예정', '2026-11-09'],
                 ['■청약신청 : ‘26. 11. 06. (금) 09:00 ~ 11. 10. (화) 23:00', ''], ['■청약신청 : ‘26. 11. 02. (월) 00:00 ~ 23:00', ''], ['■청약신청 : ‘26. 11. 12. (목) 00:00 ~ 11. 15. (일) 24:00', ''],
                 ['■청약신청 : ‘26. 12. 30. (수) ~ 01. 02. (토) 18:00', ''], ['■ 청약신청 페이지 : https://naver.me/x', ''], ['청약신청 : 추후 안내', ''], ['청약 신청： 2026. 3. 1. (일) ~ 6. 30. (화) 9:5', '2026-03-01'],
                 ['청약신청 : 2. 31. (화) ~ 3. 2. (목)', '2027-02-01'], ['청약신청 : 12. 1. (화) ~ 11. 2. (월)', '2026-12-01'], ['■당첨자 발표 : 추후 개별 안내\n발표 결과는 문자로', ''], ['■발표 : 12. 3.\r\n당첨 발표：‘26. 1. 2 (금)\n■a발표b : 1.2 ~\n발표 : x\n발표 : 1 . 2', ''], ['', '']],
         'titles': ['[정정공고]평택시 10년 공공임대 모집공고', '평택시 10년 공공임대 모집공고', '【변경】 A단지 (재공고) 모집 공고문', '[민간임대] 화랑대역 에이트플레이스 추가모집 변경공고', 'LH 서울', '서울주택도시공사', 'GH', '캠코', '한국 자산 관리 공사의 아주 긴 이름', '', '  [강남] ABC~Def/Ghi:공고  '],
         'ymd': ['20261211', '2026.12.11', '2026-1-1', '2026/12/11 10:00', None, 20261211, 'x'], 'scrub': ['x serviceKey=TEST+KEY==-only&y TEST%2BKEY%3D%3D-only', 'SERVICE_KEY=abc def', 'TEST+KEY==-only 그대로'],
         'today': [T(0), T(5), T(6), T(25), T(40)],
         # 이전 피드: 출처에서 빠진 지난 공고는 마감 후 30일까지 남김 · 같은 이름(합쳐짐)·마감일 없음·시작일만·서울 밖·같은 아이디는 안 살림 (2026-12-21)
         'prev': [{'id': 'youth-old', 'org': '청년안심', 'title': '[민간임대] 지난 역 오래된 공고', 'region': '서울 강서구', 'kind': '민간', 'posted': T(-20), 'from': T(-12), 'to': T(-10), 'url': 'https://y/old', 'time': '', 'startOnly': False, 'direct': False, 'closed': False, 'danji': '', 'sch': [], 'detail': True, 'st': {'n': 'x'}},
                  {'id': 'myhome-q', 'org': 'LH', 'title': '[공공임대] 같은 공고', 'region': '서울', 'posted': T(-5), 'to': T(-1)},
                  {'id': 'sh-nodate', 'org': 'SH', 'title': '날짜 없는 공고', 'region': '서울', 'posted': T(-3), 'to': ''},
                  {'id': 'youth-so', 'org': '청년안심', 'title': '시작일만 공고', 'region': '서울', 'to': T(-2), 'startOnly': True},
                  {'id': 'zz-gg', 'org': 'Z', 'title': '경기 지난 공고', 'region': '경기', 'to': T(-2)},
                  {'id': 'elyes-a', 'org': '엘리스', 'title': '다른 이름 같은 아이디', 'region': '서울', 'to': T(-2)}, None],
         'extra': [{'feedId': 'myhome-z', 'org': 'LH', 'title': '[공공임대] 같은 공고', 'region': '서울 강남구', 'kind': 'K1', 'posted': T(-2), 'from': '', 'to': T(7), 'url': 'https://m/'},   # 출처 순서: 청년안심이 마이홈보다 먼저
                   {'feedId': 'youth-z', 'org': '청년안심', 'title': '같은 공고', 'region': '서울', 'kind': 'K2', 'posted': T(-1), 'from': '', 'to': T(7), 'url': 'https://y/'},
                   {'feedId': 'sh-1', 'org': 'SH', 'title': '고덕강일지구 3단지 토지임대부 분양주택 입주자모집공고', 'region': '서울', 'kind': '', 'posted': T(-9), 'from': '', 'to': T(9), 'url': ''},
                   {'feedId': 'sh-2', 'org': 'SH', 'title': '[정정] 고덕강일지구 3단지 토지임대부 분양주택 입주자모집공고', 'region': '서울', 'kind': '', 'posted': T(-3), 'from': '', 'to': T(12), 'url': 'http://x/'},
                   {'feedId': 'elyes-a', 'org': '엘리스', 'title': '서울 행복주택 입주자 모집', 'region': '서울 마포구 상암동', 'kind': '민간임대', 'posted': T(-1), 'from': '', 'to': T(5), 'time': '18:00', 'url': 'https://e/x', 'direct': True, 'danji': 'x-1', 'closed': 1},
                   {'feedId': 'zz-9', 'org': 'Z', 'title': '경기 공고', 'region': '경기', 'posted': T(-1), 'to': T(3), 'url': ''}, {'feedId': 'lh-c', 'org': 'LH', 'title': '공고 c', 'region': '서울', 'posted': T(-40), 'to': T(-30)}],
         'tag': [{'feedId': 'elyes-1', 'title': '[어바니엘 염창] 공실세대', 'direct': True, 'danjiName': '어바니엘 염창'}, {'feedId': 'youth-1', 'title': '[민간임대] 광운대역 현대프라힐스 추가모집공고'}, {'feedId': 'x', 'title': '없음', 'danji': 'nope'}],
         'basic': [{'beginDe': '20261201', 'endDe': '20261201', 'url': ' http://a ', 'rentGtn': '0', 'enty': 'x', 'mtRntchrg': '10000'}, {}]}

def test_functions_same_as_node(monkeypatch):   # feed_check.mjs 와 같은 가짜 응답 + 오류 응답 4가지
    for k, v in ENV.items(): monkeypatch.setenv(k, v)
    for k in DROP: monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(net, 'GAP_MS', 0)
    dj = json.loads((ROOT / 'feed/danji.json').read_text('utf-8')); C = {**CASES, 'dj': dj}
    for mode in ['', 'down', '500', 'xml', 'maint']:
        W = {**check_world(), 'mode': mode}
        n = subprocess.run(['node', '--input-type=module', '-e', "import { readFileSync } from 'node:fs'; const I = JSON.parse(readFileSync(0, 'utf8')); globalThis.__W = I.W; globalThis.__C = I.C;\n" + FAKE_JS.split('\n', 1)[1] + '\n' + FN_JS],
                           input=json.dumps({'W': W, 'C': C}, ensure_ascii=False), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, env=clean_env(FEED_MJS=(ROOT / 'scripts/feed.mjs').as_uri()))
        assert n.returncode == 0, n.stderr[-3000:]; js = json.loads(n.stdout)
        req = []; monkeypatch.setattr(net, 'fetch', fake(W, req)); monkeypatch.setattr(F, 'now_ms', lambda: NOW); net._robots.clear(); net._last.clear()
        out = {}
        for k, f in [('lh', F.fetch_lh), ('my', F.fetch_myhome), ('sh', lambda: F.fetch_sh(pages=1)), ('yo', F.fetch_youth)]:
            try: out[k] = f()
            except Exception as e: out[k] = f'ERR {e}'
        lists = [x for k in ('my', 'lh', 'sh', 'yo') if isinstance(out[k], list) for x in out[k]]
        out['build'] = [F.build_feed(json.loads(json.dumps([*lists, *C['extra']])), t, json.loads(json.dumps(C['prev']))) for t in C['today']]
        out['due'] = [F.parse_due(t, s) for t, s in C['due']]; out['ann'] = [F.parse_announce(t) for t, _ in C['due']]; out['norm'] = [[F.norm_title(t), F.fix_key(t), F.org_of(t)] for t in C['titles']]
        out['ymd'] = [F.ymd(x) for x in C['ymd']]; out['scrub'] = [F.scrub(x) for x in C['scrub']]; out['key'] = F.data_key(); out['req'] = req
        out['tag'] = F.tag_danji(json.loads(json.dumps(C['tag'])), dj); out['basic'] = F.myhome_basic(C['basic'])
        py = json.loads(js_json(out))
        for k in js: assert py[k] == js[k], (mode, k, py[k] if not isinstance(py[k], list) else next(((a, b) for a, b in zip(py[k], js[k]) if a != b), (len(py[k]), len(js[k]))))
        if mode == '':   # 비교가 빈 결과끼리가 아님 + feed_check 의 핵심 기대값
            assert [i['feedId'] for i in js['lh']] == ['lh-1001', 'lh-1002', 'lh-1004'] and js['my'][0]['region'] == '서울 마포구 외 1곳' and [i['feedId'] for i in js['sh']] == ['sh-9001', 'sh-9003', 'sh-9005']
            b0 = [i['id'] for i in js['build'][0]['items']]; assert 'youth-old' in b0 and not {'myhome-q', 'sh-nodate', 'youth-so', 'zz-gg'} & set(b0) and b0.count('elyes-a') == 1, b0   # 이전 피드에서 남김
            assert 'youth-old' not in [i['id'] for i in js['build'][3]['items']]   # 마감 후 30일 지나면 뺌 (T(25) 기준 마감 T(-10) → 35일)
            assert js['yo'][0]['to'] == T(4) and js['yo'][0]['sch'] and len(js['build'][0]['items']) >= 5 and js['key'] == 'TEST+KEY==-only' and not any('TEST' in s for s in js['scrub'])
        else: assert all(str(js[k]).startswith('ERR') for k in ('lh', 'my', 'sh', 'yo')) or mode == 'maint'

def link(dst, src):   # node_modules 는 복사 대신 연결 (Windows: 디렉터리 정션)
    try: os.symlink(src, dst, target_is_directory=True)
    except OSError: subprocess.run(['cmd', '/c', 'mklink', '/J', str(dst), str(src)], check=True, capture_output=True)

def real_world():   # 저장소의 공고 62건 → 출처별 가짜 응답 (+ feed_check 의 경계 사례)
    W = check_world(); items = json.loads((ROOT / 'feed/notices.json').read_text('utf-8'))['items']
    for k, i in enumerate(items):
        src, id_ = i['id'].split('-', 1)
        if src == 'lh': W['lh'].append({'PAN_ID': id_, 'PAN_NM': i['title'], 'CNP_CD_NM': '서울특별시', 'AIS_TP_CD_NM': i['kind'], 'PAN_NT_ST_DT': i['posted'].replace('-', '.'), 'CLSG_DT': i['to'].replace('-', '.'), 'DTL_URL': i['url']})
        if src == 'myhome':
            for g in (i['region'].split(' ')[1:2] or ['']) + ['용산구', '중구'][:k % 3]:
                W['myhome'].append({'pblancId': id_, 'pblancNm': i['title'], 'suplyInsttNm': '한국토지주택공사', 'brtcNm': '서울특별시', 'signguNm': g, 'suplyTyNm': i['kind'], 'rcritPblancDe': i['posted'].replace('-', ''),
                                    'beginDe': i['from'].replace('-', ''), 'endDe': i['to'].replace('-', ''), 'pcUrl': i['url'], 'hsmpNm': f'단지 {g}', 'rentGtn': str(10000000 + k * 1234567), 'mtRntchrg': str(150000 + k * 333)})
        if src == 'sh': W['sh'] = W['sh'].replace('</tbody>', sh_row(id_, i['title'], i['posted']) + '</tbody>')
        if src == 'youth':
            W['youth']['resultList'].append({'boardId': int(id_), 'nttSj': i['title'].replace('&', '&amp;'), 'optn1': i['posted'], 'optn4': i['from'] or i['to'], 'optn2': '2' if '민간' in i['kind'] else '1'})
            if not i['startOnly'] and i['from']: W['views'][id_] = view(i['title'], i['from'], i['to'], i['time'] or '23:00', ann=k % 2 == 0)
        if src == 'elyes':
            W['elyes']['recruitList'].append({'nt_title': i['title'], 'row_input_date': i['posted'].replace('-', '.') + ' 10:00', 'nt_idx': unquote(i['url'].split('nt_idx=')[1])})
    W['geo'] = {'서울특별시 마포구 월드컵로 1': [{'lat': '37.5551234', 'lon': '126.9101236', 'class': 'building', 'addresstype': 'building'}]}
    return W

PY_RUN = r'''import json, os, sys, time, datetime as _dt
sys.path.insert(0, os.path.join(os.getcwd(), 'scripts'))
W = json.load(open(os.environ['FAKE_WORLD'], encoding='utf-8')); req = []
time.time = lambda: W['now'] / 1000
class FD(_dt.datetime):
    @classmethod
    def now(cls, tz=None): return _dt.datetime.fromtimestamp(W['now'] / 1000, tz)
import net, fakeworld   # 임시 폴더의 scripts 만 씀 (저장소 scripts 를 sys.path 에 넣지 않는다 · 12/11 저장소 feed/ 를 덮어쓴 적 있음)
net.fetch = fakeworld.fake(W, req)
import feed, danji, enrich, feedtools, detail; from sources import elyes
for m in (feed, danji, enrich, feedtools, detail, elyes): m.datetime = FD
try: feed.main()
finally: json.dump(req, open(os.environ['FAKE_REQ'], 'w', encoding='utf-8'), ensure_ascii=False)'''

def snap(): return {str(f): f.read_bytes() for f in sorted((ROOT / 'feed').rglob('*')) if f.is_file()}
def sandbox(r, W):   # 임시 폴더에 scripts·lib·feed 복사 + 가짜 세상 (Node: fake.mjs · Python: run.py + fakeworld.py) → 환경 변수
    for d in ('scripts', 'lib', 'feed'): shutil.copytree(ROOT / d, r / d, ignore=shutil.ignore_patterns('*.DOCX', '*.docx', '__pycache__', 'node_modules'))
    shutil.copy(ROOT / 'index.html', r); shutil.copy(ROOT / 'package.json', r); link(r / 'node_modules', ROOT / 'node_modules')
    (r / 'world.json').write_text(json.dumps(W, ensure_ascii=False), 'utf-8'); (r / 'run.py').write_text(PY_RUN, 'utf-8')
    (r / 'fakeworld.py').write_text('import json, net\nfrom urllib.parse import urlencode, urlsplit, parse_qsl\n' + inspect.getsource(fake), 'utf-8')
    (r / 'fake.mjs').write_text(FAKE_JS + "\nprocess.on('exit', () => require_fs().writeFileSync(process.env.FAKE_REQ, JSON.stringify(globalThis.__REQ)));\nimport * as __fs from 'node:fs'; function require_fs() { return __fs; }", 'utf-8')
    return clean_env(FAKE_WORLD=str(r / 'world.json'), FAKE_REQ=str(r / 'req.json'), DETAIL_DEFER_LOG=(r / 'docs/work/미룸.md').as_posix())
def test_main_same_as_node(tmp_path):   # 두 판 main 을 통째로 · 임시 폴더 복사본에서
    W = real_world(); out = {}; before = snap()
    for lang in ('node', 'py'):
        r = tmp_path / lang; env = sandbox(r, W)
        if lang == 'node':
            p = subprocess.run(['node', '--import', (r / 'fake.mjs').as_uri(), 'scripts/feed.mjs'], cwd=r, env=env, capture_output=True, text=True, encoding='utf-8')
        else: p = subprocess.run([sys.executable, 'run.py'], cwd=r, env=env, capture_output=True, text=True, encoding='utf-8')
        files = {str(f.relative_to(r / 'feed')): f.read_bytes() for f in sorted((r / 'feed').rglob('*')) if f.is_file() and not f.name.upper().endswith('.DOCX')}
        out[lang] = {'code': p.returncode, 'out': p.stdout.splitlines(), 'err': [l for l in p.stderr.splitlines() if not l.startswith('(node:') and 'node --trace' not in l],
                     'files': files, 'defer': (r / 'docs/work/미룸.md').read_bytes() if (r / 'docs/work/미룸.md').exists() else None, 'req': sorted(json.loads((r / 'req.json').read_text('utf-8')))}
    assert snap() == before, '저장소 feed/ 가 바뀜 — 검사가 임시 폴더 밖에 썼다'
    n, p = out['node'], out['py']
    assert n['code'] == 0, n['err'][-20:]
    for k in ('code', 'out', 'err', 'defer', 'req'): assert p[k] == n[k], (k, next(((a, b) for a, b in zip(p[k], n[k]) if a != b), (len(p[k] or []), len(n[k] or []))) if isinstance(n[k], list) else (p[k], n[k]))
    assert p['files'].keys() == n['files'].keys(), set(p['files']) ^ set(n['files'])
    diff = [k for k in n['files'] if p['files'][k] != n['files'][k]]
    assert not diff, (diff, p['files'][diff[0]][:800], n['files'][diff[0]][:800])
    changed = [k for k, v in n['files'].items() if (ROOT / 'feed' / k).exists() and (ROOT / 'feed' / k).read_bytes() != v]
    nf = json.loads(n['files']['notices.json'])
    assert 'notices.json' in changed and len(nf['items']) >= 60 and not any(b'TEST' in v for v in n['files'].values()) and not any('TEST' in l for l in n['out'] + n['err'])   # 실제로 새로 썼고 · 키가 어디에도 없음

def test_compare_live(tmp_path):   # feed.yml '비교만' 단계: Node 실행을 녹화(record.mjs) → Python 재생 비교(compare_live.py) · 일부러 틀린 Python 은 다름으로 잡는지
    before = snap(); r = tmp_path / 'live'; env = sandbox(r, real_world()); rec = r / 'rec.jsonl'
    shutil.copy(r / 'feed/danji.json', r / 'danji_before.json')
    p = subprocess.run(['node', '--import', (r / 'fake.mjs').as_uri(), '--import', './scripts/verify/record.mjs', 'scripts/feed.mjs'], cwd=r, env={**env, 'RECORD_FILE': str(rec)}, capture_output=True, text=True, encoding='utf-8')
    assert p.returncode == 0, p.stderr[-2000:]
    r0 = tmp_path / 'plain'; e0 = sandbox(r0, real_world())   # 녹화를 켜도 Node 결과는 그대로여야 함
    p0 = subprocess.run(['node', '--import', (r0 / 'fake.mjs').as_uri(), 'scripts/feed.mjs'], cwd=r0, env=e0, capture_output=True, text=True, encoding='utf-8')
    files = lambda d: {str(f.relative_to(d)): f.read_bytes() for f in sorted(d.rglob('*')) if f.is_file() and not f.name.upper().endswith('.DOCX')}
    assert p0.stdout == p.stdout and files(r0 / 'feed') == files(r / 'feed')
    txt = rec.read_text('utf-8'); assert 'TEST' not in txt and 'serviceKey=***' in txt and 'generativelanguage' not in txt   # 키 지움 · AI 요청은 녹화 안 함
    cmp = lambda: subprocess.run([sys.executable, 'scripts/verify/compare_live.py', str(rec), 'feed/notices.json', 'danji_before.json'], cwd=r, env=env, capture_output=True, text=True, encoding='utf-8')
    c = cmp(); assert c.returncode == 0 and '일치 (공고 ' in c.stdout, c.stdout[-2000:] + c.stderr[-2000:]
    f = r / 'scripts/feed.py'; f.write_text(f.read_text('utf-8').replace("' 외 {len(gus) - 1}곳'", "' 외 {len(gus) - 1}군데'"), 'utf-8')   # 일부러 한 글자
    c = cmp(); assert c.returncode == 1 and '::warning title=Python 판 비교::myhome-' in c.stdout and '군데' in c.stdout, c.stdout[-2000:]
    assert snap() == before, '저장소 feed/ 가 바뀜'

def node_run(r, env, *pre):
    p = subprocess.run(['node', '--import', (r / 'fake.mjs').as_uri(), *pre, 'scripts/feed.mjs'], cwd=r, env=env, capture_output=True, text=True, encoding='utf-8')
    files = {str(f.relative_to(r / 'feed')): f.read_bytes() for f in sorted((r / 'feed').rglob('*')) if f.is_file() and not f.name.upper().endswith('.DOCX')}
    return p.returncode, p.stdout, [l for l in p.stderr.splitlines() if not l.startswith('(node:') and 'node --trace' not in l], files

def test_record_never_breaks_node(tmp_path):   # 녹화를 켜든 끄든, 녹화 파일을 못 쓰든, 응답이 읽는 도중 끊기든 Node 결과는 바이트 단위로 같아야 함
    W = real_world(); W['abort'] = ['boardId=6806', 'www.elyes.co.kr/post/data/recruit/list']   # 청년안심 상세 하나 · 엘리스 목록이 읽는 도중 끊김
    runs = {}
    for name, rec in [('plain', None), ('import_only', ''), ('record', 'ok'), ('unwritable', 'bad')]:
        r = tmp_path / name; env = sandbox(r, W); pre = [] if rec is None else ['--import', './scripts/verify/record.mjs']
        if rec == 'ok': env['RECORD_FILE'] = str(r / 'rec.jsonl')
        if rec == 'bad': env['RECORD_FILE'] = str(r / 'no_such_dir' / 'x' / 'rec.jsonl')   # 폴더가 없어 쓰기 불가
        runs[name] = node_run(r, env, *pre)
    base = runs['plain']
    assert base[0] == 0 and '실패 · 엘리스' in '\n'.join(base[2]), base[2][-5:]   # 끊김이 실제로 일어났는지
    for name, got in runs.items(): assert got == base, (name, got[0], got[2][-5:])
    lines = (tmp_path / 'record' / 'rec.jsonl').read_text('utf-8').splitlines()
    assert len(lines) > 20 and not (tmp_path / 'unwritable' / 'no_such_dir').exists()
    assert not any(json.loads(l).get('u', '').startswith('https://www.elyes.co.kr/post/data/recruit/list') and 't' in json.loads(l) for l in lines[1:])   # 끊긴 응답은 녹화 안 됨

def test_record_and_logs_hide_keys(tmp_path):   # 가짜 키를 원문·인코딩·디코딩 모양으로 주소·본문·헤더에 넣어도 녹화 파일·비교 로그 어디에도 안 남음
    raw = 'TESTKEY+/=값'; enc = 'TESTKEY%2B%2F%3D%EA%B0%92'
    code = """const D = JSON.parse(process.env.D); process.env.RECORD_FILE = D.file; process.env.DATA_GO_KR_KEY = D.envKey;
globalThis.fetch = async (url, o = {}) => new Response('echo ' + String(url) + ' ' + JSON.stringify(o.headers || {}) + ' ' + D.forms.join(' ') + ' <returnAuthMsg>' + D.forms[0] + '</returnAuthMsg>', { status: 200 });
await import(D.rec);
for (const f of D.forms) for (const name of ['serviceKey', 'ServiceKey', 'service_key', 'key']) {
  const r = await fetch('https://apis.data.go.kr/x?' + name + '=' + f + '&a=1', { method: 'POST', body: name + '=' + f, headers: { Authorization: 'Bearer ' + f, 'x-api-key': f, 'x-goog-api-key': f } }); await r.text(); }
await new Promise(r => setTimeout(r, 300));"""
    for i, env_key in enumerate([raw, enc]):
        f = tmp_path / f'rec{i}.jsonl'
        d = {'file': str(f), 'envKey': env_key, 'forms': [raw, enc, 'TESTKEY+%2F%3D%EA%B0%92', 'TESTKEY+/=%EA%B0%92'], 'rec': (ROOT / 'scripts/verify/record.mjs').as_uri()}
        p = subprocess.run(['node', '--input-type=module', '-e', code], env={**clean_env(), 'D': json.dumps(d, ensure_ascii=False)}, capture_output=True, text=True, encoding='utf-8')
        assert p.returncode == 0, p.stderr[-2000:]
        txt = f.read_text('utf-8'); assert len(txt.splitlines()) == 17 and 'TESTKEY' not in txt and '값' not in txt, txt[:600]
        before = snap()
        c = subprocess.run([sys.executable, str(ROOT / 'scripts/verify/compare_live.py'), str(f), str(ROOT / 'feed/notices.json'), str(ROOT / 'feed/danji.json')],
                           env=clean_env(DATA_GO_KR_KEY=env_key), capture_output=True, text=True, encoding='utf-8')
        assert c.returncode == 1 and '녹화에 없는 요청 · GET apis.data.go.kr/B552555/' in c.stdout, c.stdout[-1500:] + c.stderr[-1500:]
        assert 'TESTKEY' not in c.stdout + c.stderr and '?' not in ''.join(l for l in c.stdout.splitlines() if l.startswith('녹화에 없는')), c.stdout[-1500:]   # 주소 질의(키)는 안 찍음
        assert snap() == before

def test_compare_live_never_fetches(monkeypatch, tmp_path):   # 녹화에 없는 요청은 그 자리에서 예외 · 실제 접속(urllib) 0번
    import importlib.util, urllib.request
    spec = importlib.util.spec_from_file_location('compare_live', ROOT / 'scripts/verify/compare_live.py'); CL = importlib.util.module_from_spec(spec); spec.loader.exec_module(CL)
    calls = []; monkeypatch.setattr(urllib.request, 'urlopen', lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(AssertionError('실제 접속')))
    for k, v in ENV.items(): monkeypatch.setenv(k, v)
    monkeypatch.setattr(net, 'fetch', net.fetch); monkeypatch.setattr(net, 'GAP_MS', net.GAP_MS); monkeypatch.setattr(F, 'now_ms', F.now_ms)   # main 이 바꾸는 것 되돌리기
    missing = []; f = CL.replay([{'m': 'GET', 'u': 'https://a.example/x', 'b': '', 's': 200, 't': 'ok'}], missing)
    assert f('https://a.example/x').text() == 'ok'
    try: f('https://b.example/y?serviceKey=abc'); assert False
    except net.NetError as e: assert e.code == '녹화 없음' and missing == ['GET b.example/y']
    rec = tmp_path / 'rec.jsonl'; rec.write_text(json.dumps({'start': NOW}) + '\n', 'utf-8')   # 녹화가 비어 있음 → 모든 출처가 '녹화 없음'
    assert CL.main(str(rec), str(ROOT / 'feed/notices.json'), str(ROOT / 'feed/danji.json')) == 1 and calls == []

def test_read_sources_order_and_isolation():   # 끝난 순서가 아니라 목록 순서 · 하나가 실패해도 나머지는 그대로 (Promise.allSettled 와 같게)
    import time as _t
    def slow(): _t.sleep(0.3); return [{'feedId': 'a'}]
    def boom(): raise RuntimeError('SH 게시판: HTTP 500 serviceKey=abc')
    def fast(): return [{'feedId': 'c'}, {'feedId': 'd'}]
    raw, bad = F.read_sources([('A', slow), ('B', boom), ('C', fast)])
    assert [i['feedId'] for i in raw] == ['a', 'c', 'd'] and bad == ['B: SH 게시판: HTTP 500 serviceKey=***']

def test_rank_dates_merge():   # 순위별 접수일이 있는 SH 공고와 마이홈의 같은 공고(1순위 날짜만)는 하나로
    rk = [{'l': '1순위', 'from': '2027-01-14', 'to': '2027-01-15', 'time': ''}, {'l': '2순위', 'from': '2027-01-18', 'to': '2027-01-18', 'time': ''}]; b = {'title': '제52차 장기전세주택 입주자 모집공고', 'region': '서울', 'posted': '2026-12-21', 'from': '2027-01-14'}
    raw = [{'feedId': 'myhome-1', 'org': 'SH', **b, 'to': '2027-01-15'}, {'feedId': 'sh-1', 'org': 'SH', **b, 'to': '2027-01-18', 'rk': rk}]; r = F.build_feed(raw, today='2027-01-16')['items']
    assert [(i['id'], i['to'], i['rk']) for i in r] == [('sh-1', '2027-01-18', rk)]
    assert F.build_feed([], today='2027-01-20', prev=r)['items'][0]['rk'] == rk and 'rk' not in F.build_feed([{**raw[0]}], today='2027-01-10')['items'][0]

def test_sched_due_and_fill(tmp_path):   # 날짜 없는 공고(SH): 상세 일정 → from/to · feed_check.mjs 와 같은 표 · 2026-12-21 보증금지원형
    for sch, posted, want in json.loads((Path(__file__).parent / 'sched_due_cases.json').read_text('utf-8')): assert F.sched_due(sch, posted) == want, sch
    (tmp_path / 'sh-1.json').write_text(json.dumps({'schedule': [{'label': '서류접수', 'date': '26.12.14~26.12.15'}]}), 'utf-8')
    raw = [{'feedId': 'sh-1', 'posted': '2026-12-01'}, {'feedId': 'sh-2', 'posted': '2026-12-01'}, {'feedId': 'lh-1', 'to': '2026-12-31'}]
    F.fill_due(raw, tmp_path)
    assert raw[0]['to'] == '2026-12-15' and raw[0]['from'] == '2026-12-14' and 'to' not in raw[1] and raw[2] == {'feedId': 'lh-1', 'to': '2026-12-31'}
    raw = [{'feedId': 'sh-1', 'org': 'SH', 'title': 'x', 'region': '서울', 'posted': '2026-11-25'}]; F.fill_due(raw, tmp_path)
    assert [i['to'] for i in F.build_feed(raw, today='2027-01-10')['items']] == ['2026-12-15']   # 게시 21일이 지나도 마감 후 30일까지 남음 (완료 탭)
    assert F.build_feed(raw, today='2027-01-15')['items'] == []
