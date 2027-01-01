# 공고 상세(신청 조건 요약) — detail.mjs 를 Python 으로 옮김: 공고문 PDF 를 받아 AI 가 읽은 내용을 feed/detail/{id}.json 으로 둔다 (사이트 '상세보기')
# feed 가 피드를 만든 뒤 부른다. 키는 Secrets GEMINI_API_KEY · ANTHROPIC_API_KEY — URL·로그·파일에 남기지 않는다.
# 한 번 읽은 공고는 다시 읽지 않는다 · 한 번에 MAX_NEW 개까지 · 3번 실패한 공고는 그만 · 429(사용량 다 참)면 이번 실행은 멈춘다
# 로컬 실행은 실제 Gemini·Claude 를 부르지 않는다 (GITHUB_ACTIONS=true · DETAIL_TEST=1 · DETAIL_ALLOW_REAL=1 일 때만)
# 진단용 값 지시문·형식은 scripts/ai_spec.json (index.html AI_SPEC 블록에서 node scripts/ai_spec.mjs 로 만듦)
import base64, hashlib, json, math, os, re, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qsl, quote
from zoneinfo import ZoneInfo
import net
from net import polite, robots_ok, NetError
from url import http_url
from enrich import addr_from, near_from
from pages import INCOME_TABLE
from jsfmt import js_str, js_trim, js_num, js_json, slice16, to_fixed, fixed, truthy, date_ms, js_round, _UNDEF

ROOT = Path(__file__).resolve().parent.parent
DETAIL_DIR = ROOT / 'feed/detail'
DEFER_LOG = os.environ.get('DETAIL_DEFER_LOG') or str(ROOT / 'docs/work/미룸.md')   # 마감까지 계속 미뤄진 공고 (검사는 DETAIL_DEFER_LOG 로 임시 파일에)
MODELS = ['gemini-3.6-flash', 'gemini-3.5-flash-lite']   # 사이트 AI_MODELS 와 같은 순서
def _env(k, d): v = os.environ.get(k); return js_num(v) if v is not None else d
MAX_NEW, MAX_FRESH, MAX_TRY, MAX_PDF, MAX_TEXT = 5, _env('DETAIL_MAX_FRESH', 40), 3, 15 * 1048576, 6000
DETAIL_V = 5   # 읽는 방법을 바꾸면 올린다 → 예전 상세는 다시 읽음
UA = {'User-Agent': 'Mozilla/5.0 (cheongyak-check feed)'}
RETRY_MS = _env('DETAIL_RETRY_MS', 30000)   # 503(붐빔) 뒤 한 번 더 기다리는 시간

DETAIL_PROMPT = """첨부한 주택 입주자 모집공고문을 읽고, 신청하려는 사람이 알아야 할 조건만 아래 형식의 JSON 하나로 정리해줘. 설명 문장 없이 JSON만.
- 공고문에 적힌 내용만 쓴다. 없으면 null 이나 빈 배열. 짐작하거나 지어내지 마.
- 문장은 짧고 쉬운 말로 (한 항목 80자 이내). 금액·날짜는 공고문 표기 그대로 단위까지.
- target: 누가 신청할 수 있는지 한 줄 (예: '만 19~39세 무주택 미혼 청년').
- eligibility: 신청 자격 조건 목록 (나이·혼인·무주택·거주지·청약통장 등), 최대 8개.
- income, asset, car: 소득·총자산·자동차 기준 한 줄씩 (예: '전년도 도시근로자 월평균소득 100% 이하').
- supply: 주택형(또는 호실)마다 type, area(전용면적), units(모집 세대), price(보증금·월임대료 또는 분양가), movein(그 호실의 입주 기간·입주 가능일), 최대 10개.
  type 에는 주택형과 호수를 함께 쓴다 (예: '25A 1510호'). 공고문에 호수가 있으면 한 행도 빠짐없이 모든 행에 호수를 쓴다.
- apply: 신청 방법 한 줄 (인터넷·방문·우편 등, 신청 페이지 주소가 있으면 주소 그대로 — 예: 네이버폼 https://naver.me/…).
- costs: 임차인이 부담하는 비용·돈 조건 목록, 최대 6개. 예: 보증보험(보증) 수수료 부담 비율(예: '보증수수료 75% 임대사업자 · 25% 임차인 부담, 임대료와 별도'), 해약금·위약금(예: '개인 사유로 계약 해지 시 해약금 100만원'), 관리비·관리비 예치금, 잔금·임대료 선납 조건(예: '잔금일이 주말·공휴일이면 사전 납부, 선납 할인 없음'). 공고문에 있으면 빠짐없이.
- schedule: 접수·서류 제출·발표·계약 일정 (label, date).
- special: 가점·우선순위·특이사항과 주의할 점 (한부모·다자녀·세대 분리·부모 소득 합산·거주 기간 등이 있으면 꼭), 최대 8개.
- contact: 문의처 한 줄 (전화번호 포함).
- addr: 주택(단지) 소재지 주소 한 줄 (도로명이나 지번, 예: '서울특별시 광진구 아차산로 212'). 여러 곳이면 첫 번째.
- 함께 보내는 '게시판 본문'에도 일정·문의·신청 방법이 적혀 있을 수 있다. schedule 과 contact 는 공고문이나 본문 어디든 있으면 반드시 채운다."""

class Err(Exception):   # JS 의 Object.assign(new Error(m), { stop | skip | transient | cFail })
    def __init__(s, msg, stop=False, skip=False, transient=False, c_fail=0): super().__init__(msg); s.stop, s.skip, s.transient, s.c_fail = stop, skip, transient, c_fail
def msg(e): return str(e.args[0]) if isinstance(e, Exception) and e.args else str(e)

_spec = None
def notice_spec():
    global _spec
    if _spec is None:
        try: j = json.loads((ROOT / 'scripts/ai_spec.json').read_text('utf-8'))
        except (OSError, ValueError): raise Err('scripts/ai_spec.json 이 없음 (node scripts/ai_spec.mjs)', stop=True)
        _spec = {'prompt': j['prompt'], 'schema': j['schema']}
    return _spec
def U(o, k): return ('undefined' if not isinstance(o, dict) or k not in o else 'null' if o[k] is None else js_str(o[k]))   # 템플릿 `${o.k}`
# 사이트 noticeProblems 와 같은 최소 조건
def notice_missing(n):
    if not truthy(n): return '값 없음'
    if n.get('kind') != '임대': return f"kind={U(n, 'kind')}"
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', js_str(n.get('noticeDate') or '')): return f"noticeDate={U(n, 'noticeDate')}"
    if not (isinstance(n.get('incomeBase'), list) and n['incomeBase']): return 'incomeBase 없음'
    if not truthy(n.get('rules')): return 'rules 없음'
    if not (isinstance(n.get('types'), list) and n['types']): return 'types 없음'
    for i, x in enumerate(n['types']):
        x = x if isinstance(x, dict) else None; a = x['area'] if x and 'area' in x else _UNDEF
        if not (math.nan if a is _UNDEF else js_num(a)) > 0: return f"types[{i}].area={U(x, 'area') if x else 'undefined'}"
        p = x.get('prices') if isinstance(x.get('prices'), dict) else {}
        if not (_len(p.get('special')) or _len(p.get('general'))): return f'types[{i}].prices 없음'
    return ''
def _len(v): return len(v) if isinstance(v, (list, str)) else 0
def notice_ok(n): return not notice_missing(n)
# 소득 기준표를 만원으로 (AI 가 원·천원으로 읽어 오는 일이 있음 · 사이트 normNotice 의 toMan 과 같은 규칙)
def to_man(v, lim):
    x = js_num(v)
    if x != x or x in (math.inf, -math.inf): return v
    while x >= lim: x /= 10
    return to_fixed(x, 4)
def fill_income(n):
    if not truthy(n) or (isinstance(n.get('incomeBase'), list) and n['incomeBase']): return False
    n['incomeBase'] = list(INCOME_TABLE['base'])
    if n.get('incomeExtra') is None: n['incomeExtra'] = INCOME_TABLE['extra']
    return True
def man_units(n):
    if isinstance(n.get('incomeBase'), list): n['incomeBase'] = [to_man(v, 2000) for v in n['incomeBase']]
    if n.get('incomeExtra') is not None: n['incomeExtra'] = to_man(n['incomeExtra'], 200)
    return n
S, SA = {'type': 'STRING', 'nullable': True}, {'type': 'ARRAY', 'items': {'type': 'STRING'}}
DETAIL_SCHEMA = {'type': 'OBJECT', 'required': ['target', 'eligibility'], 'properties': {
    'target': S, 'eligibility': SA, 'income': S, 'asset': S, 'car': S,
    'supply': {'type': 'ARRAY', 'items': {'type': 'OBJECT', 'properties': {'type': S, 'area': S, 'units': S, 'price': S, 'movein': S}}},
    'apply': S, 'costs': SA, 'addr': S,
    'schedule': {'type': 'ARRAY', 'items': {'type': 'OBJECT', 'properties': {'label': S, 'date': S}}},
    'special': SA, 'contact': S}}

def gemini_key(): return (os.environ.get('GEMINI_API_KEY') or '').strip()
def scrub_key(m):
    k = gemini_key(); s = js_str(m)
    if len(k) >= 8: s = s.replace(k, '***')
    return re.sub(r'(key=)[^&\s]+', r'\1***', s, flags=re.I)
def abs_url(base, p): return http_url(urljoin(base, p.replace('&amp;', '&'))) or urljoin(base, p.replace('&amp;', '&'))
def get(url, method='GET', data=None, headers=None):   # 게시판·공고문 받기: 같은 사이트 3초 간격 + robots.txt 확인 (feed 와 기록 공유)
    try: robots_ok(url)
    except RuntimeError as e: raise Err(msg(e), transient='확인하지 못해' in msg(e))   # 막힘 = 실패 · 확인 못 함 = 미룸
    try: r = polite(url, method=method, data=data, headers={**UA, **(headers or {})}, timeout=30)
    except NetError as e: raise Err(f"{'시간 초과' if e.code == 'TimeoutError' else '연결 실패'} ({e.code})", transient=True)
    if not r.ok: raise Err(f'HTTP {r.status}', transient=r.status == 429 or r.status >= 500)   # 404·403 은 실패로 센다
    return r
def pick(lst):
    return next((f for f in lst if re.search(r'\.pdf\Z', f['name'], re.I) and '공고' in f['name']), None) or next((f for f in lst if re.search(r'\.pdf\Z', f['name'], re.I)), None)

# 공고문 PDF 찾기 (출처마다 다르다)
def pdf_from_youth_view(html, base):   # 청년안심주택 상세: /coHouse/cmmn/file/fileDown.do 링크
    lst = [{'url': abs_url(base, m[1]), 'path': m[1].replace('&amp;', '&'), 'name': js_trim(m[2])} for m in re.finditer(r'href="(/coHouse/cmmn/file/fileDown\.do\?[^"]+)"[^>]*>\s*([^<]+?)\s*</a>', js_str(html))]
    f = pick(lst); return {'url': f['url'], 'att': f"{f['path']}|{f['name']}"} if f else None   # att: 첨부 식별자 + 파일명
def sh_files(html):   # SH 상세: initParam.downList = [{brdId, seq, fileSeq, oriFileNm}]
    m = re.search(r'initParam\.downList\s*=\s*(\[[\s\S]*?\]);', js_str(html))
    if not m: return []
    try: return [{**f, 'name': js_str(f.get('oriFileNm') or '')} for f in json.loads(m[1])]
    except (ValueError, AttributeError, TypeError): return []
def sh_pdf_from_viewer(viewer_url):   # 미리보기 주소 …/doc.html?fn=파일이름&rs=/app/upload/bbs/…/html/ → 원본 PDF
    u = urlparse(viewer_url); q = {}
    for k, v in parse_qsl(u.query, keep_blank_values=True): q.setdefault(k, v)
    fn, rs = q.get('fn'), q.get('rs')
    return f"{u.scheme}://{u.netloc}{re.sub(r'html/?\Z', '', rs)}{fn}.pdf" if fn and rs and rs.startswith('/app/upload/') else None
def pdf_from_myhome_view(html):   # 마이홈포털 상세: fnDownFile('atchFileId', 'fileSn') → POST cvplFileDownload.do (robots.txt 가 막아 실제로는 안 씀)
    lst = [{'id': m[1], 'sn': m[2], 'name': js_trim(m[3])} for m in re.finditer(r"fnDownFile\('([^']+)',\s*'([0-9]+)'\)\"?[^>]*>\s*([^<]+?)\s*</a>", js_str(html))]
    f = pick(lst); return {'url': 'https://www.myhome.go.kr/hws/com/fms/cvplFileDownload.do', 'method': 'POST', 'body': {'atchFileId': f['id'], 'fileSn': f['sn']}} if f else None
# 게시판 본문 글: 태그를 빼고, 제목이 처음 나오는 곳부터 '다음글'/'목록' 앞까지
def page_text(html, title=''):
    t = re.sub(r'<(script|style|noscript)[\s\S]*?</\1>', ' ', js_str(html), flags=re.I)
    t = re.sub(r'<br\s*/?>|</(p|div|li|tr|h[0-9])>', '\n', t, flags=re.I); t = re.sub(r'<[^>]+>', ' ', t)
    t = t.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&#39;', "'")
    t = '\n'.join(x for x in (js_trim(re.sub(r'\s+', ' ', l)) for l in t.split('\n')) if x)
    key = slice16(re.sub(r'^\s*(\[[^\]]*\]\s*)+', '', title or ''), 12); i = t.find(key) if key else -1
    if i > 0: t = t[i:]
    j = re.search(r'\n(다음글|이전글|목록)(\s|\Z)', t)
    if j and j.start() > 0: t = t[:j.start()]
    return slice16(t, MAX_TEXT)
# 첨부 확인: 게시판 상세 페이지만 받아 첨부 식별자(att)·본문을 얻는다. PDF 주소는 pdf() 를 불러야 만든다
def find_attach(item):
    src = item['id'].split('-')[0]
    if src not in ('youth', 'sh'): return None
    html = get(item['url']).text(); text = page_text(html, item.get('title') or '')
    if src == 'youth':
        f = pdf_from_youth_view(html, item['url'])
        return {'att': f['att'], 'text': text, 'pdf': lambda: {'url': f['url']}} if f else None
    f = pick(sh_files(html))
    if not f: return None
    def pdf():
        e = lambda v: quote(js_str(v), safe="!*'()")
        r = get(f"https://www.i-sh.co.kr/app/com/util/htmlConverter.do?brd_id={e(f.get('brdId'))}&seq={e(f.get('seq'))}&data_tp=A&file_seq={e(f.get('fileSeq'))}")
        u = sh_pdf_from_viewer(r.url); return {'url': u} if u else None
    return {'att': f"brd={U(f, 'brdId')}&seq={U(f, 'seq')}&file={U(f, 'fileSeq')}|{f['name']}", 'text': text, 'pdf': pdf}
def find_pdf(item):
    a = find_attach(item)
    if not a: return None
    p = a['pdf']()
    return {**p, 'text': a['text'], 'att': a['att']} if p else None
def download_pdf(p):
    buf = get(p['url'], p.get('method') or 'GET', p.get('body')).body
    if len(buf) > MAX_PDF: raise Err(f'PDF 가 너무 큼 ({fixed(len(buf) / 1048576, 1)}MB)')
    if buf[:5] != b'%PDF-': raise Err('PDF 가 아님')
    return buf

# Gemini 로 읽기 (한도: 3.6-flash RPM 5·RPD 20 · 3.5-flash-lite RPM 15·RPD 500 · 하루는 미국 태평양 시간 자정에 초기화)
# · 첫 모델 하루 예산 PRIMARY_BUDGET(18) — 태평양 날짜 기준으로 _quota.json 에 센다(429·503 시도도 센다)
# · 호출 간격: 첫 모델 13초 · lite 5초 · 429: 그 모델은 그 실행에서 그만 · 503: RETRY_MS 뒤 1번만 다시 · 연결 실패·시간 초과는 붐빔처럼
PRIMARY_BUDGET = _env('DETAIL_PRIMARY_BUDGET', 18)
GAP = {MODELS[0]: _env('DETAIL_GAP_PRIMARY_MS', 13000), MODELS[1]: _env('DETAIL_GAP_LITE_MS', 5000)}
def now_ms(): return time.time() * 1000   # 검사는 바꿔 끼움
def pt_day(t=None): return datetime.fromtimestamp((now_ms() if t is None else t) / 1000, ZoneInfo('America/Los_Angeles')).strftime('%Y-%m-%d')
spent, used, last_at = set(), {}, {}   # used: 이번 실행에서 모델마다 부른 횟수 { 모델: { calls, s429, s503 } }
quota = {'day': '', 'used': {}}
def gemini_use(): return json.loads(js_json(used))
def primary_left(): return max(0, PRIMARY_BUDGET - (quota['used'].get(MODELS[0]) or 0))
def blocked(m): return m in spent or (m == MODELS[0] and primary_left() <= 0)
def sleep_ms(ms):
    if ms > 0: time.sleep(ms / 1000)
def pace(m):
    w = (last_at.get(m) or 0) + (GAP.get(m) or 0) - now_ms(); sleep_ms(w); last_at[m] = now_ms()
def real_call_allowed(): return os.environ.get('GITHUB_ACTIONS') == 'true' or os.environ.get('DETAIL_TEST') == '1' or os.environ.get('DETAIL_ALLOW_REAL') == '1'
def now_kst(): return datetime.fromtimestamp(now_ms() / 1000 + 9 * 3600, timezone.utc).strftime('%Y-%m-%d %H:%M')

# Claude: Secrets ANTHROPIC_API_KEY 가 있고 이번 달(한국 시간) 사용액이 CLAUDE_MONTH_USD 아래면 상세·진단용 값을 Claude 로 먼저 읽는다.
# 실패면 그 공고는 Gemini 규칙 그대로 · 키 오류면 이번 실행은 Claude 를 끔. 사용액 = 토큰 × 정가 (대략)
CLAUDE, CLAUDE_MONTH_USD = 'claude-opus-5-5', _env('CLAUDE_MONTH_USD', 60)
CLAUDE_PRICE = {'in': 4 / 1e6, 'out': 20 / 1e6}
def kst_month(): return now_kst()[:7]
RANK = {MODELS[1]: 0, MODELS[0]: 1, CLAUDE: 2}
def rank(m): return RANK.get(m, -1)   # 다시 읽을지: 지금 쓰는 첫 모델보다 낮은 모델로 읽은 것만
claude_off = ''
def claude_key(): return (os.environ.get('ANTHROPIC_API_KEY') or '').strip()
def claude_month(): c = quota.get('claude'); return c if c and c.get('month') == kst_month() else {'month': kst_month(), 'calls': 0, 'in': 0, 'out': 0, 'usd': 0}
def claude_on(): return bool(claude_key()) and not claude_off and claude_month()['usd'] < CLAUDE_MONTH_USD
# Gemini 형식(type 'OBJECT' · nullable) → JSON Schema (구조화 출력: 모든 객체 additionalProperties false)
def json_schema(g):
    t = js_str(g.get('type')).lower(); o = {'type': t}
    if g.get('enum'): o['enum'] = g['enum']
    if t == 'array': o['items'] = json_schema(g['items'])
    if t == 'object':
        o['properties'] = {k: json_schema(v) for k, v in (g.get('properties') or {}).items()}; o['additionalProperties'] = False
        if g.get('required'): o['required'] = g['required']
    return {'anyOf': [o, {'type': 'null'}]} if g.get('nullable') else o
# 고정 출력 한도: 선택 칸 24개 · null 허용(anyOf) 칸 16개. 넘으면 형식은 지시문에 붙이고 결과는 JSON 으로 읽어 기존 검사에 맡김
def schema_fits(j):
    c = {'opt': 0, 'uni': 0}
    def walk(x):
        if not isinstance(x, dict): return
        if 'anyOf' in x: c['uni'] += 1
        a0 = x['anyOf'][0] if isinstance(x.get('anyOf'), list) and x['anyOf'] else None
        if x.get('type') == 'object' or (isinstance(a0, dict) and a0.get('type') == 'object'):
            ob = a0 if x.get('anyOf') else x; c['opt'] += sum(1 for k in (ob.get('properties') or {}) if k not in (ob.get('required') or []))
        for v in x.values():
            if isinstance(v, list): [walk(i) for i in v]
            elif isinstance(v, dict): walk(v)
    walk(j); return c['opt'] <= 24 and c['uni'] <= 16
def json_from(t): a, b = t.find('{'), t.rfind('}'); return json.loads(t[a:b + 1] if a >= 0 and b > a else t)
def claude_client():   # 검사는 바꿔 끼움
    import anthropic
    return anthropic.Anthropic(api_key=claude_key(), max_retries=2, timeout=180)
def ask_claude(pdf, text='', prompt=DETAIL_PROMPT, schema=DETAIL_SCHEMA, effort='medium', log=lambda s: None):   # pdf 가 None 이면 글만
    global claude_off
    if not real_call_allowed(): raise Err('로컬 실행: 실제 Claude 를 부르지 않음 (Actions 에서만)', stop=True)
    import anthropic
    js = json_schema(schema); fits = schema_fits(js)
    ask = prompt if fits else f'{prompt}\n\n답은 아래 JSON Schema 에 맞는 JSON 객체 하나만 (설명·코드 블록 없이):\n{js_json(js)}'
    content = ([{'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf', 'data': base64.b64encode(pdf).decode()}}] if pdf else []) + [{'type': 'text', 'text': ask + (f'\n\n게시판 본문:\n{text}' if text else '')}]
    try:
        r = claude_client().beta.messages.create(model=CLAUDE, max_tokens=16000, betas=['server-side-fallback-2026-07-01'], fallbacks='default',
                                                 output_config={'effort': effort, **({'format': {'type': 'json_schema', 'schema': js}} if fits else {})},
                                                 messages=[{'role': 'user', 'content': content}])
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        claude_off = f'키 오류 {e.status_code}'; raise Err(f'Claude 키 오류 {e.status_code}')
    except anthropic.APIStatusError as e:
        em = ((e.body or {}).get('error') or {}).get('message') if isinstance(e.body, dict) else None
        raise Err(f"Claude HTTP {e.status_code}{f' ({slice16(js_str(em), 120)})' if em else ''}")
    except anthropic.APIConnectionError: raise Err('Claude HTTP 연결 실패')
    except Exception: raise Err('Claude 연결 실패')
    u = r.usage; g = lambda k: getattr(u, k, None) or 0
    cin = g('input_tokens') + g('cache_creation_input_tokens') + g('cache_read_input_tokens'); cout = g('output_tokens')
    usd = cin * CLAUDE_PRICE['in'] + cout * CLAUDE_PRICE['out']; m = claude_month()
    quota['claude'] = {'month': m['month'], 'calls': m['calls'] + 1, 'in': m['in'] + cin, 'out': m['out'] + cout, 'usd': to_fixed(m['usd'] + usd, 4)}
    log(f"상세 · Claude 토큰 입력 {cin} · 출력 {cout} · 약 ${fixed(usd, 3)} (이번 달 ${fixed(quota['claude']['usd'], 2)}/{js_str(CLAUDE_MONTH_USD)})")
    if r.stop_reason != 'end_turn': raise Err(f'Claude 멈춤 {r.stop_reason}')
    t = ''.join(b.text for b in r.content if getattr(b, 'type', None) == 'text')
    try: return {'data': json.loads(t) if fits else json_from(t), 'model': CLAUDE}
    except ValueError: raise Err('Claude JSON 아님')
# 읽기: Claude 가 켜져 있으면 먼저 · 안 되면 Gemini(models) — Claude 실패는 로그만 남기고 Gemini 로
def ask(pdf, text, models, log=lambda s: None, **o):
    if claude_on():
        try: return ask_claude(pdf, text, log=log, **o)
        except Err as e:
            if e.stop: raise
            log(f'상세 · {msg(e)} → Gemini 로')
    return ask_gemini(pdf, text, models, **o)
# 쉬운 설명: 상세 요약(JSON)만 보고 Claude 가 공고 페이지 '한눈에 보기' 글을 씀 · PDF 안 보냄 · 판정은 하지 않음
EASY_PROMPT = """아래는 서울 주택 입주자 모집공고를 정리한 요약(JSON)이다. 공고 페이지 맨 위 '한눈에 보기' 글을 써줘.
- 요약에 있는 내용만 쓴다. 없는 조건·숫자를 지어내지 마.
- 신청할 수 있다고 단정하지 않는다. '…분께 맞아 보여요', '…인지 확인해 보세요'처럼 쓴다.
- summary: 어떤 공고인지 한 문장 (60자 이내, 지역·주택 종류·대상).
- who: 이 공고가 맞아 보이는 사람 한 문장 (80자 이내, 나이·혼인·소득 같은 핵심 조건).
- watch: 신청 전에 놓치기 쉬운 조건이나 주의할 점 최대 3개 (각 60자 이내, 소득·자산 기준, 세대원 조건, 서류·기한, 비용 등 요약에 있는 것).
- 쉬운 우리말로, 존댓말(…요)."""
EASY_SCHEMA = {'type': 'OBJECT', 'required': ['summary', 'who', 'watch'], 'properties': {'summary': {'type': 'STRING'}, 'who': {'type': 'STRING'}, 'watch': {'type': 'ARRAY', 'items': {'type': 'STRING'}}}}
EASY_KEYS = ['target', 'eligibility', 'income', 'asset', 'car', 'supply', 'schedule', 'apply', 'costs', 'special', 'addr']
def easy_from(d): return hashlib.sha1(js_json([d.get(k) for k in EASY_KEYS]).encode()).hexdigest()[:12]   # 상세 내용이 바뀌면 다시 씀
def clean_easy(x):
    def c(v, n): return slice16(js_trim(re.sub(r'\s+', ' ', v)), n) if isinstance(v, str) else ''
    x = x if isinstance(x, dict) else {}
    e = {'summary': c(x.get('summary'), 90), 'who': c(x.get('who'), 120), 'watch': [y for y in (c(v, 90) for v in (x.get('watch') if isinstance(x.get('watch'), list) else [])) if y][:3]}
    return e if e['summary'] and e['who'] else None
def ask_gemini(pdf, text='', models=MODELS, prompt=DETAIL_PROMPT, schema=DETAIL_SCHEMA):
    key = gemini_key()
    if not key: raise Err('GEMINI_API_KEY 없음', stop=True)
    if not real_call_allowed(): raise Err('로컬 실행: 실제 Gemini 를 부르지 않음 (Actions 에서만 · 꼭 필요하면 DETAIL_ALLOW_REAL=1 · _quota.json 커밋)', stop=True)
    body = js_json({'contents': [{'role': 'user', 'parts': [{'text': prompt}, {'inline_data': {'mime_type': 'application/pdf', 'data': base64.b64encode(pdf).decode()}}, *([{'text': f'게시판 본문:\n{text}'}] if text else [])]}],
                    'generationConfig': {'responseMimeType': 'application/json', 'responseSchema': schema}})
    end, last = [], ''   # 모델마다 끝난 까닭: 'spent'(429·오늘 예산) · 'busy'(503 두 번·연결) · 'err'
    for m in models:
        if blocked(m):
            end.append('spent'); last = f'{m}: 429 사용량 다 참' if m in spent else f'{m}: 오늘 예산 다 씀 ({js_str(PRIMARY_BUDGET)}/{js_str(PRIMARY_BUDGET)})'; continue
        why = 'err'
        for n in range(2):
            if blocked(m): why = 'spent'; last = f'{m}: 오늘 예산 다 씀 ({js_str(PRIMARY_BUDGET)}/{js_str(PRIMARY_BUDGET)})'; break   # 503 재시도 직전에 예산이 찼으면 그만
            pace(m)
            u = used.setdefault(m, {'calls': 0, 's429': 0, 's503': 0}); u['calls'] += 1; quota['used'][m] = (quota['used'].get(m) or 0) + 1
            try: r = net.fetch(f'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent', method='POST', data=body, headers={'Content-Type': 'application/json', 'x-goog-api-key': key}, timeout=120)
            except NetError as e: why = 'busy'; last = f"{m}: {'시간 초과' if e.code == 'TimeoutError' else '연결 실패'}"; break   # 연결 실패·시간 초과는 붐빔처럼 (미룸)
            if r.status == 429: u['s429'] += 1; spent.add(m); why = 'spent'; last = f'{m}: 429 사용량 다 참'; break   # 재시도 없음
            if r.status == 503:
                u['s503'] += 1
                if n == 0: sleep_ms(RETRY_MS); continue
                why = 'busy'; last = f'{m}: 503 붐빔'; break
            if not r.ok:
                last = f'{m}: HTTP {r.status}'
                if r.status in (400, 403) and re.search('API_KEY|PERMISSION', r.text()): raise Err(f'{m}: 키 오류', stop=True)
                break
            j = r.json(); parts = ((((j or {}).get('candidates') or [{}])[0] or {}).get('content') or {}).get('parts') if isinstance(j, dict) else None
            t = ''.join((p.get('text') or '') for p in parts) if isinstance(parts, list) else None
            try: return {'data': json.loads(t), 'model': m}
            except (ValueError, TypeError): last = f'{m}: JSON 아님'; break
        end.append(why)
    if all(x in ('spent', 'busy') for x in end): raise Err(f'{last} · 다음 갱신에', skip=True)
    raise Err(last or 'Gemini 실패')

DOT = r'[^\n\r\u2028\u2029]'
# AI 가 비워 둔 문의처·신청 페이지를 게시판 본문의 '■ 문의전화 : …' · '■ 청약신청 페이지 : https://…' 줄에서 채운다
def fill_from_text(d, text=''):
    t = js_str(text)
    def line(rx):
        for l in t.split('\n'):
            m = re.search(rx, l)
            if m and m[1] is not None and js_trim(m[1]): return js_trim(m[1])
        return None
    if isinstance(d, dict) and not d.get('contact'): d['contact'] = line(rf'문의\s*(?:전화|처)\s*[:：]\s*({DOT}{{4,80}})') or None
    if isinstance(d, dict) and not d.get('apply'): u = line(r'(?:청약\s*)?신청\s*(?:페이지|사이트|링크|주소)\s*[:：]\s*(https?://\S+)'); d['apply'] = f'인터넷 신청: {u}' if u else None
    return d
# AI 결과 다듬기: 글자 수·개수 자르기 · 빈 값 빼기 (사이트는 이 모양만 믿는다)
def clean_detail(x):
    x = x if isinstance(x, dict) else {}
    def s(v, n=160): return slice16(js_trim(re.sub(r'\s+', ' ', v)), n) if isinstance(v, str) and js_trim(v) else None
    def arr(v, n): return [y for y in (s(t) for t in (v if isinstance(v, list) else [])) if y][:n]
    def objs(v, keys, n): return [o for o in ({k: s((o if isinstance(o, dict) else {}).get(k), 80) for k in keys} for o in (v if isinstance(v, list) else [])) if any(o[k] for k in keys)][:n]
    def unit(o):
        u = o['units']
        if u and len(u) > 20: m = re.match(r'[0-9]+\s*(?:세대|호|실)', u); u = m[0] if m else None   # AI 설명 글이 호수 칸에 섞이면 앞의 수만
        return {**o, 'units': f'{u}세대' if u and re.fullmatch('[0-9]+', u) else u}
    d = {'target': s(x.get('target')), 'eligibility': arr(x.get('eligibility'), 8), 'income': s(x.get('income')), 'asset': s(x.get('asset')), 'car': s(x.get('car')),
         'supply': [unit(o) for o in objs(x.get('supply'), ['type', 'area', 'units', 'price', 'movein'], 10)], 'schedule': objs(x.get('schedule'), ['label', 'date'], 8),
         'apply': s(x.get('apply'), 200), 'costs': arr(x.get('costs'), 6), 'special': arr(x.get('special'), 8), 'contact': s(x.get('contact')), 'addr': s(x.get('addr'), 100)}
    return d if d['target'] or d['eligibility'] else None
# 낮은 모델이 읽은 상세를 높은 모델로 다시 읽을 때 칸별 비교 → 로그 한 줄 + _compare.jsonl
KO = {'eligibility': '자격', 'special': '특이', 'supply': '주택형', 'schedule': '일정', 'costs': '비용', 'target': '대상', 'income': '소득', 'asset': '자산', 'car': '자동차', 'apply': '신청', 'contact': '문의', 'addr': '주소'}
LIST_KEYS, LINE_KEYS = ['eligibility', 'special', 'supply', 'schedule', 'costs'], ['target', 'income', 'asset', 'car', 'apply', 'contact', 'addr']
def compare_detail(lite, first):
    lite, first = lite or {}, first or {}
    lists = {k: [_len(lite.get(k)) or 0, _len(first.get(k)) or 0] for k in LIST_KEYS}
    def ln(k): a, b = lite.get(k) or None, first.get(k) or None; return '같음' if a == b else '채움' if not a else '비움' if not b else '바뀜'
    lines = {k: ln(k) for k in LINE_KEYS}
    changed = {k: [slice16(js_str(lite[k]), 80), slice16(js_str(first[k]), 80)] for k in LINE_KEYS if lines[k] == '바뀜'}
    text = ' · '.join([*(f"{KO[k]} {lists[k][0]}{'=' if lists[k][0] == lists[k][1] else '→'}{lists[k][1]}" for k in LIST_KEYS), *(f'{KO[k]} {lines[k]}' for k in LINE_KEYS if lines[k] != '같음')])
    return {'lists': lists, 'lines': lines, 'changed': changed, 'text': text}
# 퇴보 막기: 다시 읽은 결과와 예전 결과를 칸마다 합친다 — 목록은 항목이 더 많은 쪽, 한 줄 칸은 새 값이 비었으면 예전 값
def merge_detail(old, neu):
    if not old: return neu, []
    d, kept = {**neu}, []
    for k in LIST_KEYS:
        if _len(old.get(k)) > _len(neu.get(k)): d[k] = old[k]; kept.append(k)
    for k in LINE_KEYS:
        if not neu.get(k) and old.get(k): d[k] = old[k]; kept.append(k)
    return d, kept
def pick_lists(o): return {k: o[k] if isinstance((o or {}).get(k), list) else [] for k in LIST_KEYS}   # 예전 파일의 목록 칸을 그대로

# 원문 해시(src): PDF 내용 + 게시판 본문의 '글 내용' 줄만 → 같으면 다시 읽은 결과와 합치고, 다르면 교체
AROUND = re.compile(r'^(조회\s*수|조회\s*[:：]|등록일|작성일|수정일|목록|인쇄|공유|페이스북|네이버\s*블로그|카카오톡|트위터|첨부|미리보기|바로\s*(보기|듣기)|다운로드|-->|\.[A-Za-z0-9_]{2,4}\Z|[0-9][0-9,]*\Z)')
def content_text(text=''):
    ls = [js_trim(l) for l in js_str(text).split('\n')]; cut = next((i for i, l in enumerate(ls) if re.match(r'(다음글|이전글)(\s|\Z)', l)), -1)
    return '\n'.join(l for l in (ls[:cut] if cut >= 0 else ls) if l and not AROUND.search(l))
def source_hash(pdf, text=''): return hashlib.sha1(pdf + '\n--본문--\n'.encode() + content_text(text).encode()).hexdigest()[:16]
# 상세 도장(dv): 파일 내용 해시 앞 10자리 → notices.json 에 넣고 사이트가 ?v= 로 붙여 받는다
def detail_stamp(f):
    try: return hashlib.sha1(Path(f).read_bytes()).hexdigest()[:10]
    except OSError: return ''

def read_json(f, d):
    try: return json.loads(Path(f).read_text('utf-8'))
    except (OSError, ValueError): return d
def write_json(f, o): Path(f).write_bytes((js_json(o, 1) + '\n').encode('utf-8'))
def append(f, s):
    with open(f, 'ab') as h: h.write(s.encode('utf-8'))
def safe_id(i): return bool(re.fullmatch(r'[a-z]+-[A-Za-z0-9_-]{1,60}', i or ''))

# items 마다 상세가 있으면 detail: True. 피드에서 빠진 공고의 상세는 지운다 (규칙은 detail.mjs addDetails 주석과 같음)
def add_details(items, dir=DETAIL_DIR, max_new=MAX_NEW, max_fresh=MAX_FRESH, notices=None, log=print, basics=None, defer_log=None):
    global quota, claude_off
    notices = os.environ.get('DETAIL_NOTICE') != '0' if notices is None else notices; basics = basics or {}; defer_log = DEFER_LOG if defer_log is None else defer_log
    spent.clear(); claude_off = ''; used.clear(); last_at.clear()
    dir = Path(dir); dir.mkdir(parents=True, exist_ok=True)
    quota_file, day = dir / '_quota.json', pt_day(); quota = read_json(quota_file, {'day': '', 'used': {}})
    if quota.get('day') != day: quota = {'day': day, 'used': {}, **({'claude': quota['claude']} if quota.get('claude') else {})}   # 태평양 날짜가 바뀌면 0부터
    fail_file = dir / '_fail.json'; fail = read_json(fail_file, {})
    have = {f[:-5]: 1 for f in os.listdir(dir) if f.endswith('.json') and not f.startswith('_')}
    prev = {i: read_json(dir / f'{i}.json', {}) for i in have}
    def top(): return CLAUDE if claude_on() else MODELS[0]
    def needs(i):
        o = prev.get(i)
        return False if not o or o.get('source') == 'api' else (o.get('v') or 1) < DETAIL_V or rank(o.get('model')) < rank(top())
    for it in items:   # API 기본 정보 (AI 안 씀) · 내용이 같으면 읽은 시각도 그대로
        b = basics.get(it['id'])
        if not b or not safe_id(it['id']): continue
        o = prev.get(it['id']); z = {'read': 0, 'readAt': 0, 'seq': 0}
        same = (o or {}).get('source') == 'api' and js_json({**o, **z}) == js_json({**o, **b, **z})
        if not same: write_json(dir / f"{it['id']}.json", {'id': it['id'], 'v': DETAIL_V, 'source': 'api', 'read': now_kst()[:10], 'readAt': now_kst(), 'model': None, **b, **({'seq': o['seq']} if (o or {}).get('seq') else {})})
        have[it['id']] = 1; prev[it['id']] = {'source': 'api'}; fail.pop(it['id'], None)
    att_changed = set()   # 첨부 확인: 이미 읽은 공고는 게시판 페이지만 받아 첨부 식별자를 비교
    for it in items:
        o = prev.get(it['id'])
        if not o or o.get('source') == 'api' or not safe_id(it['id']) or needs(it['id']): continue
        try: a = find_attach(it)
        except Exception: continue
        if not a: continue
        ad = (not o.get('addr')) and addr_from(a['text'])
        if ad: o['addr'] = ad   # 게시판 본문의 '■주택위치 : …' 줄 (AI 안 씀)
        nr = near_from(it.get('title'), a['text']); nr_ch = js_json(nr) != js_json(o.get('near'))
        if nr_ch: o['near'] = nr
        if not o.get('att') or ad or nr_ch:
            if o.get('att') is None: o['att'] = a['att']
            write_json(dir / f"{it['id']}.json", o)
        elif o['att'] != a['att']: att_changed.add(it['id']); log(f"상세 · {it['id']}: 첨부가 바뀜 → 원문 확인")
    today = now_kst()[:10]
    def due(i): return js_round((date_ms(i['to']) - date_ms(today)) / 864e5) if i.get('to') else 9999
    def by_due(lst):
        import functools
        def cmp(a, b): v = due(a) - due(b); return 0 if v != v else (v > 0) - (v < 0)
        return sorted(lst, key=functools.cmp_to_key(cmp))
    # 첫 모델 우선순위: 마감 3일 이내 다시 읽기 → 원문이 바뀐 공고 교체 → 나머지 다시 읽기 · 새 공고 첫 읽기는 lite (각각 마감 가까운 순)
    again = by_due([i for i in items if i['id'] in have and (needs(i['id']) or i['id'] in att_changed)]); fresh = by_due([i for i in items if i['id'] not in have])
    soon = [i for i in again if due(i) <= 3]; chg = [i for i in again if due(i) > 3 and i['id'] in att_changed]; rest = [i for i in again if due(i) > 3 and i['id'] not in att_changed]
    todo = [*soon, *chg, *rest, *fresh]
    st = {'made': 0, 'madeRe': 0, 'madeNew': 0, 'stopped': '', 'skipped': 0}; deferred_now = {}
    def defer(it, why):
        st['skipped'] += 1; deferred_now[it['id']] = 1; f = fail.get(it['id']) or {}
        fail[it['id']] = {**f, 'n': f.get('n') or 0, 'defer': (f.get('defer') or 0) + 1, 'deferWhy': why, 'deferAt': now_kst(), 'title': it.get('title') or f.get('title') or '', 'to': it.get('to') or f.get('to') or ''}
        log(f"상세 · {it['id']}: 미룸 {fail[it['id']]['defer']}회째 ({why})")
    for it in todo:
        re_ = it['id'] in have
        if not safe_id(it['id']) or st['stopped'] or (st['madeRe'] >= max_new if re_ else st['madeNew'] >= max_fresh) or ((fail.get(it['id']) or {}).get('n') or 0) >= MAX_TRY or it['id'] in basics: continue
        if re_ and not claude_on() and blocked(MODELS[0]):
            defer(it, f'{MODELS[0]} 429 사용량 다 참' if MODELS[0] in spent else f'{MODELS[0]} 오늘 예산 다 씀 ({js_str(PRIMARY_BUDGET)}/{js_str(PRIMARY_BUDGET)})'); continue
        try:
            p = find_pdf(it)
            if not p: fail[it['id']] = {**(fail.get(it['id']) or {}), 'n': MAX_TRY, 'why': '공고문 PDF 를 찾지 못함'}; log(f"상세 · {it['id']}: PDF 없음"); continue
            pdf = download_pdf(p); src = source_hash(pdf, p['text']); old = prev.get(it['id'])
            if it['id'] in att_changed and (old or {}).get('src') == src:   # 첨부 이름·식별자만 바뀌고 원문은 같음 → AI 없이 첨부 정보만 고침
                write_json(dir / f"{it['id']}.json", {**old, 'att': p['att']}); log(f"상세 · {it['id']}: 첨부 정보만 바뀜 (원문 같음)"); continue
            r = ask(pdf, p['text'], [MODELS[0]] if re_ else [MODELS[1]], log=log); data, model = r['data'], r['model']
            neu = fill_from_text(clean_detail(data), p['text'])
            if not neu: raise Err('AI 가 조건을 못 읽음')
            neu['addr'] = addr_from(p['text']) or neu['addr']   # 본문 주소 줄이 있으면 그게 먼저
            neu['near'] = near_from(it.get('title'), p['text'])
            # 원문 해시가 같을 때만 칸별 합치기 · 다르면(정정공고 등) 새 결과로 교체 · 예전 파일에 해시가 없으면 같은 원문으로 보고 합침 (단, 첨부가 바뀌었으면 다른 원문)
            same = bool(old) and (old['src'] == src if old.get('src') else it['id'] not in att_changed)
            if old and not same and model == MODELS[1]: defer(it, f'원문이 바뀌었지만 {model} 결과라 교체 안 함 · 다음 갱신에 {MODELS[0]}'); continue   # 교체는 첫 모델(또는 Claude)로만
            if old and 0 <= rank(old.get('model')) < rank(model):   # 낮은 모델 → 높은 모델 비교 기록
                c = compare_detail(old, neu); log(f"상세 · {it['id']}: {js_str(old.get('model'))}↔{model} 비교 · {c['text']}")
                append(dir / '_compare.jsonl', js_json({'at': now_kst(), 'id': it['id'], 'same': same, 'lite': old.get('readAt') or old.get('read') or '', 'from': old.get('model'), 'to': model, **c, 'text': _UNDEF}) + '\n')
            d, kept = merge_detail({**{k: old.get(k) or None for k in LINE_KEYS}, **pick_lists(old)} if same else None, neu)
            write_json(dir / f"{it['id']}.json", {'id': it['id'], 'v': DETAIL_V, 'read': now_kst()[:10], 'readAt': now_kst(), 'model': model, 'src': src, 'att': p['att'], **d,
                                                  **({'notice': old['notice']} if same and (old or {}).get('notice') else {}), **({'seq': old['seq']} if (old or {}).get('seq') else {})})
            have[it['id']] = 1; fail.pop(it['id'], None); st['made'] += 1; st['madeRe' if re_ else 'madeNew'] += 1
            kt = f" · 예전 값 유지: {', '.join(kept)}" if kept else ''
            log(f"상세 · {it['id']}: {'다시 ' if re_ else ''}읽음 ({model}{' · 원문이 바뀌어 새로 교체' if old and not same else ''}{kt})")
        except Exception as e:
            why = scrub_key(msg(e)); e = e if isinstance(e, Err) else Err(why)
            if e.skip or e.transient: defer(it, why); continue
            if e.stop: st['stopped'] = why; log(f'상세 · 멈춤: {why}'); continue
            fail[it['id']] = {**(fail.get(it['id']) or {}), 'n': ((fail.get(it['id']) or {}).get('n') or 0) + 1, 'why': why}; log(f"상세 · {it['id']}: 실패 {fail[it['id']]['n']}회째 ({why})")
    # 진단용 값: 상세가 있고 진단용 값이 없는 게시판 공고 → 같은 PDF 로 한 번 더 · 마감 가까운 순 · 한 번에 max_fresh 개 · 3번 실패면 그만
    made_notice = 0
    for it in by_due([i for i in items if i['id'] in have]):
        if not notices or st['stopped'] or made_notice >= max_fresh or not safe_id(it['id']): continue
        o = read_json(dir / f"{it['id']}.json", None)
        if not o or o.get('source') == 'api' or (o.get('notice') and not (claude_on() and o.get('noticeModel') != CLAUDE and not o.get('noticeClaudeFail'))) or (o.get('noticeTry') or 0) >= MAX_TRY: continue
        try:
            p = find_pdf(it)
            if not p: continue
            pdf = download_pdf(p); sp = notice_spec(); data = model = None; c_fail = o.get('noticeClaudeFail') or 0
            if claude_on() and not c_fail:
                try:
                    r = ask_claude(pdf, p['text'], prompt=sp['prompt'], schema=sp['schema'], log=log); data, model = r['data'], r['model']
                    fill_income(data)
                    if not notice_ok(data): log(f"상세 · {it['id']}: Claude 진단용 값 모자람 ({notice_missing(data)}) → Gemini 로 · 이 공고는 다시 Claude 안 씀"); c_fail = 1; data = None
                except Err as e:
                    if e.stop: raise
                    log(f'상세 · {msg(e)} → Gemini 로')   # 연결·사용량 실패는 다음에 다시 Claude
            if not truthy(data): r = ask_gemini(pdf, p['text'], [MODELS[1]], prompt=sp['prompt'], schema=sp['schema']); data, model = r['data'], r['model']
            filled = fill_income(data)   # 금액표 없는 공고 → 공식 표
            if not notice_ok(data): raise Err(f'진단용 값이 모자람 ({notice_missing(data)})', c_fail=c_fail)
            man_units(data)
            rest = {k: v for k, v in o.items() if k not in ('noticeTry', 'noticeWhy')}
            write_json(dir / f"{it['id']}.json", {**rest, 'notice': data, 'noticeModel': model,
                                                  **({'noticeIncome': INCOME_TABLE['label']} if filled or ','.join(map(js_str, data['incomeBase'])) == ','.join(map(js_str, INCOME_TABLE['base'])) else {}), **({'noticeClaudeFail': c_fail} if c_fail else {})})
            made_notice += 1; log(f"상세 · {it['id']}: 진단용 값 읽음 ({model})")
        except Exception as e:
            why = scrub_key(msg(e)); e = e if isinstance(e, Err) else Err(why)
            if e.skip or e.transient: log(f'상세 · 진단용 값은 다음 갱신에 ({why})'); break
            if e.stop: st['stopped'] = why; continue
            write_json(dir / f"{it['id']}.json", {**o, 'noticeTry': (o.get('noticeTry') or 0) + 1, 'noticeWhy': why, **({'noticeClaudeFail': e.c_fail} if e.c_fail else {})}); log(f"상세 · {it['id']}: 진단용 값 실패 ({why})")
    # 쉬운 설명: Claude 가 켜져 있을 때만 · 상세가 있고 easy 가 없거나 상세가 바뀐 공고 · 한 번에 max_fresh 개 · 3번 실패면 그만
    made_easy = 0
    for it in by_due([i for i in items if i['id'] in have]):
        if not claude_on() or st['stopped'] or made_easy >= max_fresh or not safe_id(it['id']): continue
        o = read_json(dir / f"{it['id']}.json", None)
        if not o or not (o.get('target') or _len(o.get('eligibility'))) or (o.get('easyTry') or 0) >= MAX_TRY: continue
        fr = easy_from(o)
        if (o.get('easy') or {}).get('from') == fr: continue
        try:
            body = js_json({'제목': it.get('title', _UNDEF), '지역': it.get('region', _UNDEF), '종류': it.get('kind', _UNDEF), **{k: o.get(k) for k in EASY_KEYS}})
            r = ask_claude(None, '', prompt=f'{EASY_PROMPT}\n\n공고 요약:\n{body}', schema=EASY_SCHEMA, effort='low', log=log)
            e = clean_easy(r['data'])
            if not e: raise Err('쉬운 설명이 비어 있음')
            rest = {k: v for k, v in o.items() if k not in ('easyTry', 'easyWhy')}
            write_json(dir / f"{it['id']}.json", {**rest, 'easy': {**e, 'from': fr, 'model': CLAUDE}}); made_easy += 1; log(f"상세 · {it['id']}: 쉬운 설명 씀")
        except Exception as e:
            why = scrub_key(msg(e)); e = e if isinstance(e, Err) else Err(why)
            if e.stop: st['stopped'] = why; continue
            write_json(dir / f"{it['id']}.json", {**o, 'easyTry': (o.get('easyTry') or 0) + 1, 'easyWhy': why}); log(f"상세 · {it['id']}: 쉬운 설명 실패 ({why})")
    if st['skipped']: log(f"상세 · {st['skipped']}건은 다음 갱신에 (사용량·붐빔)")
    write_json(quota_file, quota)
    log(f"상세 · 첫 모델 오늘 사용 {quota['used'].get(MODELS[0]) or 0}/{js_str(PRIMARY_BUDGET)} (태평양 {day} · lite {quota['used'].get(MODELS[1]) or 0}번)")
    for i in deferred_now:   # 상세 파일에도 미룸 횟수
        if i in have:
            o = read_json(dir / f'{i}.json', None)
            if o: write_json(dir / f'{i}.json', {**o, 'defer': {'n': fail[i]['defer'], 'why': fail[i]['deferWhy'], 'at': fail[i]['deferAt']}})
    ids = {i['id'] for i in items}; gone = []
    for i in [i for i in have if i not in ids]:
        try: (dir / f'{i}.json').unlink()
        except OSError: pass
        del have[i]
    for i in [i for i in fail if i not in ids]:
        if (fail[i].get('defer') or 0) > 0: gone.append({'id': i, **fail[i]})
        del fail[i]
    if gone and defer_log:   # 미룬 채로 목록에서 빠진 공고(마감 지남) → 인수인계용 기록
        head = ''
        if not Path(defer_log).exists():
            head = "# 마감까지 상세를 못 읽은 공고 (자동 기록)\n\n`scripts/detail.mjs` 가 공고가 목록에서 빠질 때(마감 지남) 마지막 상태가 '미룸'이면 여기에 적는다. 사용량·붐빔·연결 문제로 계속 밀렸다는 뜻.\n\n"
            Path(defer_log).parent.mkdir(parents=True, exist_ok=True)
        append(defer_log, head + '\n'.join(f"- {now_kst()[:10]} `{g['id']}` {g.get('title') or ''}{' · 마감 ' + g['to'] if g.get('to') else ''} · 미룸 {g['defer']}회 · 마지막: {g.get('deferWhy') or ''} ({g.get('deferAt') or ''})" for g in gone) + '\n')
        log(f"상세 · 마감까지 미뤄진 공고 {len(gone)}건 → {'/'.join(str(defer_log).split('/')[-3:])}")
    write_json(fail_file, fail)
    for it in items: it['detail'] = it['id'] in have; it['dv'] = detail_stamp(dir / f"{it['id']}.json") if it['detail'] else ''
    return {'made': st['made'], 'madeRe': st['madeRe'], 'madeNew': st['madeNew'], 'madeNotice': made_notice, 'madeEasy': made_easy, 'stopped': st['stopped'], 'skipped': st['skipped'],
            'have': len(have), 'use': gemini_use(), 'today': {'day': day, **quota['used']}}
