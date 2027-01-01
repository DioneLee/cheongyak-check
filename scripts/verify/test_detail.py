# 공고 상세 검사 (인터넷·진짜 키 없이 · 임시 폴더에만 씀): python -m pytest scripts/verify/test_detail.py -q
# 고정 자료 fixtures/detail(2026-12-11 의 실제 상세 43건·_quota·_fail·공고 목록)을 임시 폴더에 복사하고, 게시판·PDF·Gemini·Claude 응답을 정해 둔 가짜 세상에서
# Node 판(detail.mjs addDetails)과 Python 판(detail.py add_details)을 같은 시각으로 돌려 비교:
# 지금 feed/ 는 읽지 않는다: 매일 바뀌어서 아래 검사가 기대하는 상황(새 공고·다시 읽기)이 사라지면 코드가 그대로여도 실패했음
#   상세 파일 전부 · _quota.json · _fail.json · _compare.jsonl · 미룸.md · 로그 · 돌려준 값 · 요청 순서 · Claude 요청 본문
# Gemini·Claude 는 실제로 부르지 않음 (가짜 응답) · Node 판을 지우면 이 비교도 지운다
import base64, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'scripts'))
FIX = Path(__file__).resolve().parent / 'fixtures/detail'   # 검사 입력 (NOW 와 같은 날의 것) · 손으로 고치거나 새 피드로 덮지 않는다
ENV = {'GEMINI_API_KEY': 'TESTGEMINIKEY-only', 'DETAIL_TEST': '1', 'DETAIL_RETRY_MS': '0', 'DETAIL_GAP_PRIMARY_MS': '0', 'DETAIL_GAP_LITE_MS': '0', 'SCRAPE_GAP_MS': '0', 'GEO_GAP_MS': '0'}
os.environ.update(ENV); os.environ.pop('GITHUB_ACTIONS', None); os.environ.pop('DETAIL_ALLOW_REAL', None); os.environ.pop('ANTHROPIC_API_KEY', None)
import httpx, net, detail as D
NOW = 1797044400000   # 2026-12-11 03:00 UTC (서울 12:00 · 태평양 12/10)
PDF = b'%PDF-1.4 fake'

DET = {'target': '  만 19~39세   무주택 청년 ', 'eligibility': ['무주택', '', '서울 거주 · 만 19세 이상 39세 이하'], 'income': '도시근로자 월평균소득 100% 이하 (1인 3,813,363원)', 'asset': '총자산 2억 5,100만원 이하',
       'car': None, 'supply': [{'type': '25A 1510호', 'area': '25.1㎡', 'units': '12', 'price': '보증금 3,450만원 / 월 21만원', 'movein': None}, {'type': '', 'area': None}],
       'schedule': [{'label': '청약 접수', 'date': '2026.12.20 ~ 12.22'}], 'apply': None, 'costs': ['관리비 별도'], 'special': ['다자녀 가점'], 'contact': None, 'addr': None}
NOTICE = {'kind': '임대', 'name': '가짜 공고', 'noticeDate': '2026-12-01', 'incomeBase': [3813363, 586.627], 'incomeExtra': 579278, 'rules': {'youth': {}}, 'types': [{'id': '25', 'area': 25.1, 'prices': {'special': [[3450, 21]]}}]}
BAD_NOTICE = {**NOTICE, 'types': [{'id': '25', 'area': '0'}]}
EASY = {'summary': '  서울 청년 임대 공고예요  ', 'who': '만 19~39세 무주택 청년께 맞아 보여요', 'watch': ['소득 기준 확인', '', '서류 기한', '네 번째']}
VIEW = lambda att: f'<h3>공고</h3><p>■ 문의전화 : 02-1234-5678</p><p>■주택위치 : 서울특별시 마포구 월드컵로 1 (망원동)</p><p>합정역 2번 출구 도보 5분</p><a href="/coHouse/cmmn/file/fileDown.do?atchFileId={att}&amp;fileSn=1">모집공고문.pdf</a><p>다음글</p>'
SHV = '<script>initParam.downList = [{"brdId":"GS0401","seq":"9","fileSeq":"2","oriFileNm":"입주자 모집공고.pdf"}];</script><p>본문</p>'

def world(items, gem, cla):
    http = {}
    for k, it in enumerate(items):
        if it['id'].startswith('youth-'): http[f"GET {it['url']}"] = [{'s': 404}] if k % 11 == 3 else [{'throw': 1}] if k % 13 == 4 else [{'b': VIEW('A' + str(k % 5))}]
        if it['id'].startswith('sh-'): http[f"GET {it['url']}"] = [{'b': SHV}]
    http['GET https://www.i-sh.co.kr/app/com/util/htmlConverter.do?brd_id=GS0401&seq=9&data_tp=A&file_seq=2'] = [{'b': '<html>', 'url': 'https://www.i-sh.co.kr/app/skin/doc.html?fn=2026_abc&rs=/app/upload/bbs/GS0401/2026/10/html/'}]
    http['GET https://www.i-sh.co.kr/app/upload/bbs/GS0401/2026/10/2026_abc.pdf'] = [{'b64': base64.b64encode(PDF + b' sh').decode()}]
    return {'http': http, 'default': {'b64': base64.b64encode(PDF).decode()}, 'gem': gem, 'cla': cla,
            'texts': {'detail': json.dumps(DET, ensure_ascii=False), 'notice': json.dumps(NOTICE, ensure_ascii=False), 'bad': json.dumps(BAD_NOTICE, ensure_ascii=False), 'easy': json.dumps(EASY, ensure_ascii=False)}}

NODE = r'''import { readFileSync } from 'node:fs'; const D = JSON.parse(readFileSync(0, 'utf8')); const W = D.world, idx = {}, calls = [], claude = [];
Date.now = () => D.now;
const take = (k, list) => { const i = idx[k] = (idx[k] ?? -1) + 1; return list[Math.min(i, list.length - 1)]; };
const kind = s => s.includes('한눈에 보기') ? 'easy' : s.includes('아래 형식의 JSON 하나만 돌려줘') ? 'notice' : 'detail';
const bytes = r => r.b64 ? Buffer.from(r.b64, 'base64') : (r.b ?? '');
globalThis.fetch = async (url, o = {}) => {
  url = String(url instanceof Request ? url.url : url); const m = o.method || 'GET', u = new URL(url);
  if (u.hostname === 'api.anthropic.com') { const body = JSON.parse(o.body); claude.push({ body, beta: new Headers(o.headers).get('anthropic-beta') }); const r = take('cla', W.cla);
    if (r.s !== 200) return new Response(JSON.stringify({ type: 'error', error: { type: 'x', message: r.err || 'bad' } }), { status: r.s, headers: { 'content-type': 'application/json' } });
    const txt = r.text ?? W.texts[r.k || kind(body.messages[0].content.at(-1).text)];
    return new Response(JSON.stringify({ id: 'msg_1', type: 'message', role: 'assistant', model: 'claude-opus-5-5', content: [{ type: 'text', text: txt }], stop_reason: r.stop || 'end_turn', usage: { input_tokens: r.in ?? 1000, output_tokens: r.out ?? 200, cache_read_input_tokens: 7 } }), { headers: { 'content-type': 'application/json' } }); }
  calls.push(`${m} ${url}`);
  if (u.hostname === 'generativelanguage.googleapis.com') { const r = take('gem', W.gem), body = JSON.parse(o.body); calls.push('gem ' + JSON.stringify(body).length);
    if (r.throw) throw new TypeError('fetch failed');
    return new Response(r.s === 200 ? JSON.stringify({ candidates: [{ content: { parts: [{ text: r.text ?? W.texts[r.k || kind(body.contents[0].parts[0].text)] }] } }] }) : (r.b || ''), { status: r.s }); }
  if (u.pathname === '/robots.txt' && !W.http[`${m} ${url}`]) return new Response('', { status: 404 });
  const list = W.http[`${m} ${url}`], r = list ? take(`${m} ${url}`, list) : W.default;
  if (r.throw) throw new TypeError('fetch failed');
  const res = new Response(bytes(r), { status: r.s || 200 }); if (r.url) Object.defineProperty(res, 'url', { value: r.url }); return res;
};
const M = await import(D.mod), logs = [];
const ret = await M.addDetails(D.items, { dir: D.dir, log: s => logs.push(s), basics: new Map(Object.entries(D.basics)) });
console.log(JSON.stringify({ ret, logs, calls, claude, items: D.items.map(i => [i.id, i.detail, i.dv]) }));'''

def run_py(items, dir_, w, basics, defer_log, monkeypatch):
    idx, calls, claude = {}, [], []
    def take(k, lst): i = idx[k] = idx.get(k, -1) + 1; return lst[min(i, len(lst) - 1)]
    kind = lambda s: 'easy' if '한눈에 보기' in s else 'notice' if '아래 형식의 JSON 하나만 돌려줘' in s else 'detail'
    def fake(url, method='GET', data=None, headers=None, timeout=60):
        calls.append(f'{method} {url}')
        if 'generativelanguage' in url:
            r = take('gem', w['gem']); body = json.loads(data); calls.append(f'gem {len(json.dumps(body, ensure_ascii=False, separators=(",", ":")))}')
            if r.get('throw'): raise net.NetError('TypeError')
            t = json.dumps({'candidates': [{'content': {'parts': [{'text': r.get('text') or w['texts'][r.get('k') or kind(body['contents'][0]['parts'][0]['text'])]}]}}]}) if r['s'] == 200 else (r.get('b') or '')
            return net.Resp(r['s'], url, t.encode())
        if url.endswith('/robots.txt') and f'{method} {url}' not in w['http']: return net.Resp(404, url, b'')
        lst = w['http'].get(f'{method} {url}'); r = take(f'{method} {url}', lst) if lst else w['default']
        if r.get('throw'): raise net.NetError('TypeError')
        return net.Resp(r.get('s') or 200, r.get('url') or url, base64.b64decode(r['b64']) if r.get('b64') else (r.get('b') or '').encode())
    def handler(req):
        body = json.loads(req.content); claude.append({'body': body, 'beta': req.headers.get('anthropic-beta')}); r = take('cla', w['cla'])
        if r['s'] != 200: return httpx.Response(r['s'], json={'type': 'error', 'error': {'type': 'x', 'message': r.get('err') or 'bad'}})
        txt = r.get('text') or w['texts'][r.get('k') or kind(body['messages'][0]['content'][-1]['text'])]
        return httpx.Response(200, json={'id': 'msg_1', 'type': 'message', 'role': 'assistant', 'model': 'claude-opus-5-5', 'content': [{'type': 'text', 'text': txt}], 'stop_reason': r.get('stop') or 'end_turn',
                                         'usage': {'input_tokens': r.get('in', 1000), 'output_tokens': r.get('out', 200), 'cache_read_input_tokens': 7}})
    import anthropic
    monkeypatch.setattr(net, 'fetch', fake); monkeypatch.setattr(net, 'GAP_MS', 0); net._robots.clear()
    monkeypatch.setattr(D, 'now_ms', lambda: NOW)
    monkeypatch.setattr(D, 'claude_client', lambda: anthropic.Anthropic(api_key=D.claude_key(), max_retries=2, timeout=180, http_client=httpx.Client(transport=httpx.MockTransport(handler))))
    logs = []; ret = D.add_details(items, dir_, log=logs.append, basics=basics, defer_log=defer_log)
    return {'ret': ret, 'logs': logs, 'calls': calls, 'claude': claude, 'items': [[i['id'], i['detail'], i['dv']] for i in items]}

def scenario(tmp_path, monkeypatch, name, gem, cla, claude_key=None, quota=None, notice='1'):
    base = json.loads((FIX / 'feed/notices.json').read_text('utf-8'))['items']
    items = [{k: i[k] for k in ('id', 'title', 'url', 'to', 'region', 'kind') if k in i} for i in base]
    items += [{'id': 'youth-990001', 'title': '[공공임대] 새 공고 하나', 'url': 'https://soco.seoul.go.kr/youth/bbs/BMSR00015/view.do?boardId=990001&menuNo=400008', 'to': '2026-12-13'},
              {'id': 'youth-990002', 'title': '[민간임대] 새 공고 둘', 'url': 'https://soco.seoul.go.kr/youth/bbs/BMSR00015/view.do?boardId=990002&menuNo=400008', 'to': '2026-12-30'},
              {'id': 'sh-990003', 'title': '새 SH 공고', 'url': 'https://www.i-sh.co.kr/app/lay2/program/S48T1581C563/www/brd/m_247/view.do?seq=990003', 'to': ''},
              {'id': 'myhome-990004', 'title': '마이홈 공고', 'url': 'https://x'}, {'id': 'BAD id', 'title': 'x', 'url': 'https://x'}]
    basics = {'myhome-990004': {'target': '청년', 'eligibility': ['무주택']}}
    w = world(items, gem, cla); out = {}
    for lang in ('node', 'py'):
        r = tmp_path / name / lang; d = r / 'feed/detail'
        shutil.copytree(FIX / 'feed/detail', d, ignore=shutil.ignore_patterns('*.DOCX', '*.docx'))
        f = json.loads((d / '_fail.json').read_text('utf-8')); f['youth-gone1'] = {'n': 0, 'defer': 2, 'deferWhy': '503 붐빔', 'deferAt': '2026-12-01 10:00', 'title': '사라진 공고', 'to': '2026-12-02'}
        (d / '_fail.json').write_text(json.dumps(f, ensure_ascii=False), 'utf-8'); (d / 'youth-gone1.json').write_text('{"id":"youth-gone1","v":5,"model":"gemini-3.6-flash","target":"x"}', 'utf-8')
        if quota is not None: (d / '_quota.json').write_text(json.dumps(quota), 'utf-8')
        defer_log = (r / 'docs/work/미룸.md').as_posix(); its = json.loads(json.dumps(items))
        env = {**os.environ, **ENV, 'DETAIL_DEFER_LOG': defer_log, 'DETAIL_NOTICE': notice, **({'ANTHROPIC_API_KEY': claude_key} if claude_key else {})}
        if not claude_key: env.pop('ANTHROPIC_API_KEY', None)
        if lang == 'node':
            p = subprocess.run(['node', '--input-type=module', '-e', NODE], input=json.dumps({'world': w, 'now': NOW, 'items': its, 'basics': basics, 'dir': d.as_posix() + '/', 'mod': (ROOT / 'scripts/detail.mjs').as_uri()}, ensure_ascii=False),
                               capture_output=True, text=True, encoding='utf-8', env=env, cwd=ROOT)
            assert p.returncode == 0, p.stderr[-3000:]; res = json.loads(p.stdout)
        else:
            for k in ('ANTHROPIC_API_KEY', 'DETAIL_NOTICE'):
                if k in env: monkeypatch.setenv(k, env[k])
                else: monkeypatch.delenv(k, raising=False)
            res = json.loads(D.js_json(run_py(its, d, w, basics, defer_log, monkeypatch)))
        res['files'] = {p.name: p.read_bytes() for p in sorted(d.iterdir()) if p.is_file() and not p.name.upper().endswith('.DOCX')}
        res['defer'] = (r / 'docs/work/미룸.md').read_bytes() if (r / 'docs/work/미룸.md').exists() else None
        out[lang] = res
    n, p = out['node'], out['py']
    for k in ('logs', 'calls', 'ret', 'items', 'defer'): assert p[k] == n[k], (k, next(((a, b) for a, b in zip(p[k], n[k]) if a != b), None) if isinstance(p[k], list) else (p[k], n[k]))
    assert p['files'].keys() == n['files'].keys()
    diff = [k for k in n['files'] if p['files'][k] != n['files'][k]]; assert not diff, (diff[:3], p['files'][diff[0]][:600], n['files'][diff[0]][:600]) if diff else ''
    assert [(c['body'], c['beta']) for c in p['claude']] == [(c['body'], c['beta']) for c in n['claude']]
    return p

OK, S503, S429 = {'s': 200}, {'s': 503}, {'s': 429}
def test_gemini_only(tmp_path, monkeypatch):   # Claude 꺼짐: 503 · 연결 실패 · JSON 아님 · 429 · 첫 모델 예산 15/18 에서 시작 → lite 로 넘어감 · 지난 공고 미룸 기록
    p = scenario(tmp_path, monkeypatch, 'g', [S503, OK, OK, {'s': 200, 'k': 'bad'}, OK, {'throw': 1}, OK, {'s': 200, 'text': '{깨짐'}, OK, S429, OK], [OK],
                 quota={'day': '2026-12-11', 'used': {'gemini-3.6-flash': 15}, 'claude': {'month': '2026-12', 'calls': 3, 'in': 10, 'out': 2, 'usd': 1.5}})
    a = '\n'.join(p['logs']); assert '다시 읽음' in a and '미룸 1회째' in a and 'JSON 아님' in a and p['ret']['made'] >= 1 and '마감까지 미뤄진 공고 1건' in a
    assert json.loads(p['files']['_quota.json'])['used']['gemini-3.6-flash'] >= 16   # 12-11 사용량에 이어서 셈

def test_claude_on(tmp_path, monkeypatch):   # Claude 켜짐: 성공 · 400(메시지) · max_tokens 멈춤 · JSON 아님 · 진단용 값 모자람 → Gemini · 쉬운 설명 · 다시 읽기 비교(_compare.jsonl)
    p = scenario(tmp_path, monkeypatch, 'c', [OK, {'s': 200, 'k': 'notice'}, S503, S503, OK], [OK, {'s': 400, 'err': 'prompt is too long ' * 20}, {'s': 200, 'stop': 'max_tokens'}, {'s': 200, 'text': '아님'}, {'s': 200, 'k': 'bad'}, OK, OK, {'s': 200, 'k': 'easy'}, OK],
                 claude_key='sk-test-only')
    a = '\n'.join(p['logs']); assert 'Claude 토큰' in a and 'Claude HTTP 400' in a and 'Claude 멈춤 max_tokens' in a and p['claude'] and '_compare.jsonl' in p['files']

def test_claude_key_error_and_gemini_key_error(tmp_path, monkeypatch):   # Claude 401 → 이번 실행 Claude 끔 · Gemini 403 API_KEY → 멈춤
    p = scenario(tmp_path, monkeypatch, 'k', [{'s': 403, 'b': 'API_KEY_INVALID'}], [{'s': 401}], claude_key='sk-test-only')
    a = '\n'.join(p['logs']); assert 'Claude 키 오류 401' in a and '멈춤' in a

def test_ai_spec_json_matches_index_html():   # scripts/ai_spec.json 이 index.html AI_SPEC 블록과 같은지 (다르면 node scripts/ai_spec.mjs)
    js = subprocess.run(['node', '-e', "const h=require('fs').readFileSync('index.html','utf8');const b=h.split('// ==== AI_SPEC 시작')[1].split('// ==== AI_SPEC 끝')[0];"
                         "console.log(JSON.stringify(new Function(b.slice(b.indexOf('\\n'))+'\\nreturn { prompt: SUB_PROMPT, schema: NOTICE_SCHEMA };')()))"], capture_output=True, text=True, encoding='utf-8', cwd=ROOT, check=True).stdout
    j = json.loads((ROOT / 'scripts/ai_spec.json').read_text('utf-8')); assert {'prompt': j['prompt'], 'schema': j['schema']} == json.loads(js)

def test_pure_helpers_same_as_node():   # 쪼갠 함수들 (출처 PDF 찾기 · 본문 글 · 다듬기 · 합치기 · 해시 · 스키마)
    cases = {'pt': ['<div>메뉴</div><h3>[민간임대] 개봉역 세이지움 공고</h3><p>청약신청 : 11. 9. ~ 11. 10.</p><p>다음글</p><p>x</p>', '[민간임대] 개봉역 세이지움 공고'],
             'clean': [DET, {}, {'target': ' ', 'eligibility': 'x'}, {'supply': [{'units': '3'}, 'x', None], 'target': 'a' * 300}],
             'fill': ['■ 문의전화 : 02-123-4567 (평일)\n■ 청약신청 페이지 : https://naver.me/abc 바로가기', ''],
             'src': ['조회수 12\n본문 한 줄\n첨부 a.pdf\n123\n다음글 x\n뒤'], 'sh': ['https://www.i-sh.co.kr/app/skin/doc.html?fn=2026_abc&rs=/app/upload/bbs/GS0401/2026/10/html/', 'https://x/doc.html?fn=a&rs=/etc/'],
             'yv': [VIEW('Q'), '<a href="/coHouse/cmmn/file/fileDown.do?a=1">배치도.jpg</a>'], 'miss': [None, {'kind': '분양'}, {**NOTICE, 'noticeDate': '2026.12.01'}, NOTICE, BAD_NOTICE, {**NOTICE, 'types': [None]}, {**NOTICE, 'types': [{'area': 5}]}],
             'man': [[3813363, 586.627, 'x', None, True], [579278, 57.9]]}
    code = ("import * as M from './scripts/detail.mjs'; import { readFileSync } from 'node:fs'; const C = JSON.parse(readFileSync(0, 'utf8'));"
            "console.log(JSON.stringify({ pt: M.pageText(C.pt[0], C.pt[1]), clean: C.clean.map(M.cleanDetail), fill: C.fill.map(t => M.fillFromText({}, t)), src: M.sourceHash(Buffer.from('%PDF'), C.src[0]),"
            "sh: C.sh.map(M.shPdfFromViewer), yv: C.yv.map(h => M.pdfFromYouthView(h, 'https://soco.seoul.go.kr/youth/bbs/BMSR00015/view.do?boardId=1')), miss: C.miss.map(M.noticeMissing),"
            "man: M.manUnits({ incomeBase: C.man[0], incomeExtra: C.man[1][0] }), cmp: M.compareDetail(C.clean[0], M.cleanDetail(C.clean[3])), merge: M.mergeDetail(M.cleanDetail(C.clean[0]), M.cleanDetail(C.clean[3])),"
            "js: M.jsonSchema(M.DETAIL_SCHEMA), fits: [M.schemaFits(M.jsonSchema(M.DETAIL_SCHEMA))], easy: M.easyFrom(M.cleanDetail(C.clean[0])), ce: M.cleanEasy({ summary: ' a  b ', who: 'c', watch: ['', 'x', 'y', 'z', 'w'] }) }))")
    n = json.loads(subprocess.run(['node', '--input-type=module', '-e', code], input=json.dumps(cases, ensure_ascii=False), capture_output=True, text=True, encoding='utf-8', cwd=ROOT, env={**os.environ, **ENV}, check=True).stdout)
    d0, d3 = D.clean_detail(DET), D.clean_detail(cases['clean'][3]); m, kept = D.merge_detail(d0, d3)
    p = {'pt': D.page_text(*cases['pt']), 'clean': [D.clean_detail(x) for x in cases['clean']], 'fill': [D.fill_from_text({}, t) for t in cases['fill']], 'src': D.source_hash(b'%PDF', cases['src'][0]),
         'sh': [D.sh_pdf_from_viewer(u) for u in cases['sh']], 'yv': [D.pdf_from_youth_view(h, 'https://soco.seoul.go.kr/youth/bbs/BMSR00015/view.do?boardId=1') for h in cases['yv']], 'miss': [D.notice_missing(x) for x in cases['miss']],
         'man': D.man_units({'incomeBase': cases['man'][0], 'incomeExtra': cases['man'][1][0]}), 'cmp': D.compare_detail(DET, d3), 'merge': {'d': m, 'kept': kept},
         'js': D.json_schema(D.DETAIL_SCHEMA), 'fits': [D.schema_fits(D.json_schema(D.DETAIL_SCHEMA))], 'easy': D.easy_from(d0), 'ce': D.clean_easy({'summary': ' a  b ', 'who': 'c', 'watch': ['', 'x', 'y', 'z', 'w']})}
    assert json.loads(D.js_json(p)) == n
