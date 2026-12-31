# 공고 피드 만들기: 마이홈포털·LH 공식 API(공공데이터포털) → feed/notices.json  (feed.mjs 를 Python 으로 옮김 · 결과 파일이 Node 판과 같아야 함)
# GitHub Actions(.github/workflows/feed.yml)가 돌린다. 인증키는 저장소 Secrets 의 DATA_GO_KR_KEY — URL·로그·파일 어디에도 남기지 않는다.
# 서울 공고만 (API 요청도 서울 코드 11 · 합친 뒤 지역이 '서울'로 시작하는 것만). SH 는 API 에 없어 공고 게시판(주택임대·주택분양) 목록을, 서울 청년안심주택은 모집공고 목록 JSON 을 읽는다 (2026-11-06 결정).
# 사용: DATA_GO_KR_KEY=... python3 scripts/feed.py      검사: python -m pytest scripts/verify/test_feed.py -q
# 게시판(SH·청년안심)은 공식 API 가 아니라서 조심해서 읽는다 (2026-11-09 사용자 결정):
# · 같은 사이트에 요청 사이 3초 이상 (net.polite) · 실행마다 robots.txt 확인 (User-agent: * 의 Disallow 에 걸리면 그 출처는 건너뜀)
# · 저장·표시는 제목·기관·날짜·원문 링크만 · 청년안심주택 상세 페이지는 마감일·발표 줄만 읽고 버린다
import functools, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import quote, quote_plus, unquote_to_bytes
import net
from net import polite, robots_ok, NetError
from url import http_url
from jsfmt import js_str, js_trim, js_num, js_json, slice16, truthy, date_ms, locale_key
from detail import add_details, page_text, DETAIL_DIR
from enrich import enrich, write_calendar
from danji import DANJI_OUT, match_danji, refresh_danji
from sources import elyes

ROOT = Path(__file__).resolve().parent.parent
FEED_OUT = ROOT / 'feed/notices.json'
SOURCE_LABEL = '마이홈포털·LH 공식 API · SH·청년안심주택 게시판 · 롯데건설 엘리스(제목·링크) · HUG 든든전세 공고문'
HUG = json.loads((Path(__file__).parent / 'sources/hug.json').read_text('utf-8'))   # HUG 든든전세주택: 공고문에서 손으로 옮긴 회차 (feed.mjs 와 같은 파일)
SOURCES = [elyes]   # 단지 직접 공고 출처 (출처 하나 = scripts/sources/ 파일 하나 · SOURCE · parse · fetch_list)
MYHOME = 'https://apis.data.go.kr/1613000/HWSPR02/rsdtRcritNtcList'
LH = 'https://apis.data.go.kr/B552555/lhLeaseNoticeInfo1/lhLeaseNoticeInfo1'
LH_TYPES = ['06', '13', '39']   # 임대주택 · 주거복지 · 신혼희망타운
DONE_KEEP_DAYS = 30             # 마감이 지난 공고도 이 일수까지 남김 (사이트 '완료' 탭)
NO_PERIOD_DAYS = 21             # 마감일이 없는 공고(SH 게시판 등)는 게시 후 이 일수까지만
START_ONLY_DAYS = 7             # 마감일을 못 읽은 공고(시작일만)는 시작 후 이 일수까지 (그동안 사이트 '진행 중')
SH = 'https://www.i-sh.co.kr/app/lay2/program'
SH_BOARDS = [{'path': 'S48T1581C563/www/brd/m_247', 'seq': '2', 'kind': '임대'}, {'path': 'S48T1581C1617/www/brd/m_244', 'seq': '1', 'kind': '분양'}]   # 주택임대 · 주택분양
UA = {'User-Agent': 'Mozilla/5.0 (cheongyak-check feed)'}
DOT = r'[^\n\r\u2028\u2029]'   # JS 의 . (줄바꿈 말고 아무 글자)

def now_ms(): return time.time() * 1000
def _iso(ms): return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
def g(o, k): return o.get(k) if isinstance(o, dict) else None   # o?.k
def nz(*vs):   # a ?? b ?? c
    for v in vs:
        if v is not None: return v
    return vs[-1]
def orr(*vs):   # a || b || c
    for v in vs:
        if truthy(v): return v
    return vs[-1]
def qs(d): return '&'.join(f"{quote_plus(js_str(k), safe='*').replace('~', '%7E')}={quote_plus(js_str(v), safe='*').replace('~', '%7E')}" for k, v in d.items())   # URLSearchParams
def enc_component(s): return quote(js_str(s), safe="-_.!~*'()")   # encodeURIComponent

def data_key():
    k = js_trim(os.environ.get('DATA_GO_KR_KEY') or '')
    if re.search(r'%[0-9A-Fa-f]{2}', k) and not re.search(r'%(?![0-9A-Fa-f]{2})', k):   # Encoding 키도 Decoding 키도 받는다 (decodeURIComponent 가 못 풀면 그대로)
        try: k = unquote_to_bytes(k).decode('utf-8')
        except UnicodeDecodeError: pass
    return k
def scrub(msg):
    s = js_str(msg); raw, dec = js_trim(os.environ.get('DATA_GO_KR_KEY') or ''), data_key()
    for k in (raw, dec, dec and enc_component(dec)):
        if k and len(k) >= 8: s = '***'.join(s.split(k))
    return re.sub(r'(service[_]?key=)[^&\s]+', r'\1***', s, flags=re.I)
def get_json(label, base, params):
    key = data_key()
    if not key: raise RuntimeError(f'{label}: DATA_GO_KR_KEY 없음')
    try: res = net.fetch(f"{base}?{qs({'serviceKey': key, **params})}", headers={'Accept': 'application/json'}, timeout=20)
    except NetError as e: raise RuntimeError(f'{label}: 연결 실패 ({scrub(e.code)})')
    text = res.text()
    if not res.ok: raise RuntimeError(f'{label}: HTTP {res.status}')
    try: return json.loads(text)
    except ValueError:   # 게이트웨이 오류는 XML
        m = re.search(r'<returnAuthMsg>([^<]+)<', text) or re.search(r'<resultMsg>([^<]+)<', text)
        raise RuntimeError(f"{label}: {scrub(m[1] if m else 'JSON 아님')}")

def ymd(v):
    m = re.search(r'([0-9]{4})[^0-9]?([0-9]{2})[^0-9]?([0-9]{2})', js_str(v)); return f'{m[1]}-{m[2]}-{m[3]}' if m else ''
def today_kst(off=0): return _iso(now_ms() + 9 * 3600e3 + off * 86400e3)[:10]
def ym(off):
    d = datetime.fromtimestamp((now_ms() + 9 * 3600e3) / 1000, timezone.utc); m = d.year * 12 + d.month - 1 + off
    return f'{m // 12:04d}{m % 12 + 1:02d}'
def city_of(s): return re.sub('특별시|광역시|특별자치시|특별자치도', '', js_str(orr(s, '서울')), count=1)
def org_of(name=''):
    name = name or ''
    if re.search('LH|한국토지주택', js_str(name)): return 'LH'
    if re.search('SH|서울주택도시', js_str(name)): return 'SH'
    if re.search('GH|경기주택도시', js_str(name)): return 'GH'
    if re.search('한국자산관리공사|캠코', js_str(name)): return '캠코'
    return slice16(re.sub(r'\s+', '', js_str(orr(name, '기타'))), 12)

# 마이홈포털 공공주택 모집공고 (data.go.kr 15108420): 한 줄 = 공고 × 단지 → pblancId 로 묶음. brtcCode 11 = 서울, 최근 3개월
def fetch_myhome(brtc_code='11', months=3):
    rows = []
    for page in range(1, 11):
        data = get_json('마이홈 API', MYHOME, {'brtcCode': brtc_code, 'numOfRows': '100', 'pageNo': str(page), 'yearMtBegin': ym(-(months - 1)), 'yearMtEnd': ym(0)})
        head = nz(g(data, 'header'), g(g(data, 'response'), 'header')); code = g(head, 'resultCode')
        if truthy(code) and code != '00' and code != '03': raise RuntimeError(f"마이홈 API: {js_str(nz(g(head, 'resultMsg'), code))}")
        body = nz(g(g(data, 'response'), 'body'), g(data, 'body'), {}); raw = nz(g(body, 'item'), g(g(body, 'items'), 'item'), g(body, 'items'), [])
        lst = raw if isinstance(raw, list) else [raw] if truthy(raw) else []
        rows += lst
        if not lst or len(rows) >= js_num(nz(g(body, 'totalCount'), 0)): break
    by = {}
    for r in rows:
        if not truthy(g(r, 'pblancId')): continue
        gr = by.setdefault(r['pblancId'], {'r': r, 'gu': {}, 'all': []})
        if truthy(r.get('signguNm')): gr['gu'][r['signguNm']] = 1
        gr['all'].append(r)
    since, out = today_kst(-DONE_KEEP_DAYS), []
    for id_, gr in by.items():
        r, gus = gr['r'], list(gr['gu']); city = city_of(r.get('brtcNm'))
        i = {'feedId': f'myhome-{js_str(id_)}', 'org': org_of(r.get('suplyInsttNm') or ''), 'title': js_trim(orr(r.get('pblancNm'), '')),
             'region': f"{city} {js_str(gus[0])}{f' 외 {len(gus) - 1}곳' if len(gus) > 1 else ''}" if gus else city,
             'kind': orr(r.get('suplyTyNm'), r.get('houseTyNm'), ''), 'posted': ymd(r.get('rcritPblancDe')), 'from': ymd(r.get('beginDe')), 'to': ymd(r.get('endDe')),
             'url': orr(r.get('pcUrl'), r.get('url'), ''), 'basic': myhome_basic(gr['all'])}
        if i['title'] and (not i['to'] or i['to'] >= since): out.append(i)
    return out

# 마이홈 API 한 줄(단지)마다 들어 있는 기본 정보 → 상세보기용 (자격 조건은 API 에 없다)
def loc(n, frac):   # n.toLocaleString('ko-KR', { maximumFractionDigits: frac }) · 반올림은 소수 표기 기준 반 올림
    d = Decimal(repr(float(n))).quantize(Decimal(1).scaleb(-frac), ROUND_HALF_UP); s = f'{d:,f}'
    return s.rstrip('0').rstrip('.') if '.' in s else s
def won(v):
    n = js_num(v)
    return (f'{loc(n / 1e4, 1)}만원' if n >= 1e4 else f'{loc(n, 3)}원') if n > 0 else ''
def dot(v): d = ymd(v); return d.replace('-', '.') if d else ''
def myhome_basic(rows):
    r = rows[0] if rows else {}
    def txt(v): return js_trim(js_str(v))
    def price(x): return ' · '.join(p for p in [won(x.get('rentGtn')) and f"보증금 {won(x.get('rentGtn'))}", won(x.get('enty')) and f"계약금 {won(x.get('enty'))}", won(x.get('mtRntchrg')) and f"월 {won(x.get('mtRntchrg'))}"] if p) or None
    sch = []
    if truthy(r.get('beginDe')): sch.append({'label': '접수', 'date': f"{dot(r.get('beginDe'))}{' ~ ' + dot(r.get('endDe')) if truthy(r.get('endDe')) and r.get('endDe') != r.get('beginDe') else ''}"})
    if truthy(r.get('przwnerPresnatnDe')): sch.append({'label': '당첨자 발표', 'date': dot(r.get('przwnerPresnatnDe'))})
    return {'target': None, 'eligibility': [], 'income': None, 'asset': None, 'car': None,
            'supply': [{'type': txt(x.get('hsmpNm')) or None, 'area': txt(x.get('houseTyNm')) or None, 'units': f"총 {js_str(x.get('totHshldCo'))}세대" if js_num(x.get('totHshldCo')) > 0 else None, 'price': price(x), 'movein': None} for x in rows[:10]],
            'schedule': sch, 'apply': f"공급기관 공고: {txt(r.get('url'))}" if re.match(r'https?://', txt(r.get('url'))) else None, 'costs': [], 'special': [],
            'contact': txt(r.get('refrnc')) or None, 'addr': txt(r.get('fullAdres')) or None}

# LH 분양임대공고문 (data.go.kr 15058530): 응답 [ {dsSch}, {dsList, resHeader} ] · 목록에는 접수 시작일이 없어 to(마감일)만
def fetch_lh(cnp_cd='11', days_back=90):
    rows = []
    for typ in LH_TYPES:
        for page in range(1, 6):
            data = get_json('LH API', LH, {'PG_SZ': '100', 'PAGE': str(page), 'UPP_AIS_TP_CD': typ, 'CNP_CD': cnp_cd, 'PAN_ST_DT': today_kst(-days_back).replace('-', ''), 'PAN_ED_DT': today_kst().replace('-', ''),
                                           'PAN_NT_ST_DT': today_kst(-days_back).replace('-', '.'), 'CLSG_DT': today_kst(365).replace('-', '.')})
            lst = next((p['dsList'] for p in (data if isinstance(data, list) else [data]) if isinstance(g(p, 'dsList'), list)), None) or []
            rows += lst
            if len(lst) < 100 or page * 100 >= js_num(nz(g(lst[0], 'ALL_CNT'), 0)): break
    seen, since, out = set(), today_kst(-DONE_KEEP_DAYS), []
    for r in rows:
        m = re.search(r'PAN_ID:([0-9]+)', r['DTL_URL']) if isinstance(r.get('DTL_URL'), str) else None
        id_ = orr(r.get('PAN_ID'), m[1] if m else None)
        if not truthy(id_) or id_ in seen: continue
        seen.add(id_)
        i = {'feedId': f'lh-{js_str(id_)}', 'org': 'LH', 'title': js_trim(orr(r.get('PAN_NM'), '')), 'region': city_of(r.get('CNP_CD_NM')), 'kind': orr(r.get('AIS_TP_CD_NM'), r.get('UPP_AIS_TP_NM'), ''),
             'posted': ymd(orr(r.get('PAN_NT_ST_DT'), r.get('PAN_DT'))), 'from': '', 'to': ymd(r.get('CLSG_DT')), 'url': orr(r.get('DTL_URL'), 'https://apply.lh.or.kr')}
        if i['title'] and (not i['to'] or i['to'] >= since): out.append(i)
    return out

# SH 공고 게시판: 목록 HTML 의 제목·게시일만 쓴다 (상세 글은 형식이 제각각이라 마감일을 읽지 않음 → 게시 후 NO_PERIOD_DAYS 일까지)
SH_SKIP = '당첨|발표|채용|돌보미|사무지원|연장|게시|안내|명단|결과|재계약|서류'   # 모집공고가 아닌 글
SEOUL_GU = '강남구 강동구 강북구 강서구 관악구 광진구 구로구 금천구 노원구 도봉구 동대문구 동작구 마포구 서대문구 서초구 성동구 성북구 송파구 양천구 영등포구 용산구 은평구 종로구 중랑구'.split(' ')   # 중구는 다른 이름과 헷갈려 뺌
SH_KINDS = ['청년안심주택', '행복주택', '장기전세', '국민임대', '영구임대', '매입임대', '전세임대', '사회주택', '도전숙', '희망하우징', '미리내집', '토지임대부', '신혼부부']
def un_html(h):
    s = re.sub(r'<[^>]+>', ' ', js_str(h)).replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&#39;', "'")
    return js_trim(re.sub(r'\s+', ' ', s))
def parse_sh_list(html, board):
    out = []
    for m in re.finditer(r'''getDetailView\('([0-9]+)'\)[^>]*>([\s\S]*?)</a>[\s\S]*?<td class="num">\s*([0-9]{4}-[0-9]{2}-[0-9]{2})''', js_str(html)):
        title = re.sub(r'^NEW\s*', '', un_html(m[2]), count=1)
        if '모집' not in title or re.search(SH_SKIP, title): continue
        gu = next((x for x in SEOUL_GU if x in title), None)
        out.append({'feedId': f'sh-{m[1]}', 'org': 'SH', 'title': title, 'region': f'서울 {gu}' if gu else '서울', 'kind': next((k for k in SH_KINDS if k in title), board['kind']),
                    'posted': m[3], 'from': '', 'to': '', 'url': f"{SH}/{board['path']}/view.do?multi_itm_seq={board['seq']}&seq={m[1]}"})
    return out
def fetch_sh(pages=4):   # 한 쪽 10개 · 4쪽이면 보통 3주 넘게
    out = []
    for b in SH_BOARDS:
        for page in range(1, pages + 1):
            robots_ok(f"{SH}/{b['path']}/list.do")
            try: res = polite(f"{SH}/{b['path']}/list.do", method='POST', data={'page': str(page), 'multi_itm_seq': b['seq'], 'seq': ''}, headers=UA, timeout=20)   # 쪽 넘김은 POST 로만 됨
            except NetError as e: raise RuntimeError(f'SH 게시판: 연결 실패 ({e.code})')
            if not res.ok: raise RuntimeError(f'SH 게시판: HTTP {res.status}')
            html = res.text()
            if 'getDetailView' not in html: raise RuntimeError('SH 게시판: 목록 모양이 바뀜')
            out += parse_sh_list(html, b)
    return list({i['feedId']: i for i in out}.values())

# 서울 청년안심주택 모집공고 (soco.seoul.go.kr): 목록 화면이 부르는 JSON. optn1 = 공고게시일, optn4 = 청약신청 '시작일'
# 마감일은 상세 게시판 본문의 '■청약신청 : ‘26. 11. 09. (월) ~ 11. 10. (화) 00:00 ~ 23:00' 줄에서 읽는다 (parse_due). 못 읽으면 시작일을 to 로 두고 startOnly
def parse_due(text, start=''):
    line = next((m[1] for m in (re.search(rf'청약\s*신청\s*[:：]\s*({DOT}+)', l) for l in js_str(text).split('\n')) if m), None)
    if not line: return None
    ds = list(re.finditer(r"(?:[‘'’]([0-9]{2})\.\s*|([0-9]{4})\.\s*)?([0-9]{1,2})\.\s*([0-9]{1,2})\.?\s*\(", line))
    if not ds: return None
    y = 2000 + int(ds[0][1]) if ds[0][1] else int(ds[0][2]) if ds[0][2] else int(js_num(start[:4] or datetime.fromtimestamp(now_ms() / 1000).year)); pm = 0; out = []
    for m in ds:
        if m[1] or m[2]: y = 2000 + int(m[1]) if m[1] else int(m[2])
        elif int(m[3]) < pm: y += 1
        pm = int(m[3]); out.append(f'{y}-{m[3].zfill(2)}-{m[4].zfill(2)}')
    fr, to = out[0], out[-1]; tm = list(re.finditer(r'([0-9]{1,2}):([0-9]{2})', line))
    if to < fr or date_ms(to) - date_ms(fr) > 90 * 864e5: return None   # 이상하게 읽힘
    return {'from': fr, 'to': to, 'time': f'{tm[-1][1].zfill(2)}:{tm[-1][2]}' if tm else ''}
# SH 게시판처럼 목록에 날짜가 없는 공고: 상세 파일(AI 가 공고문에서 읽은 일정)의 첫 '접수·신청' 줄로 from/to 를 채운다 (2026-12-21 사용자: 보증금지원형이 완료로 안 넘어가고 사라짐)
# '서류접수'도 신청으로 본다(SH 매입임대는 서류접수가 곧 신청) · 발표·계약·제출·당첨 줄은 아님 · 연도 없는 날짜는 앞 날짜의 연도(달이 줄면 다음 해) · 못 읽으면 None → 지금 규칙(게시 21일)
DUE_LABEL, NOT_DUE = re.compile('접수|신청'), re.compile('발표|계약|제출|당첨')
def sched_due(schedule, posted=''):
    L = [x for x in schedule or () if isinstance(x, dict) and DUE_LABEL.search(js_str(x.get('label'))) and not NOT_DUE.search(js_str(x.get('label')))]
    if not L: return None
    one = _due_line(L[0], posted)
    if not one or '순위' not in js_str(L[0].get('label')): return one
    # 순위마다 접수일이 다른 공고 (장기전세 52차 · 2026-12-31): 마감은 마지막 순위 · 순위별 날짜는 rk
    rk = [{'l': re.sub(r'\s*(?:인터넷|청약|신청|접수|기간|일정)', '', js_str(x.get('label'))).strip(), **d} for x in L if '순위' in js_str(x.get('label')) and (d := _due_line(x, posted))]
    if len({(r['from'], r['to']) for r in rk}) < 2: return one
    last = max(rk, key=lambda r: r['to']); return {'from': min(r['from'] for r in rk), 'to': last['to'], 'time': last['time'], 'rk': rk}
def _due_line(s, posted):
    line = js_str(s.get('date')); y = int(posted[:4]) if posted[:4].isdigit() else None; pm = 0; out = []
    for m in re.finditer(r'(?<!\d)(?:(\d{4}|\d{2})\s*\.\s*)?(\d{1,2})\s*\.\s*(\d{1,2})(?!\d)', line):
        mo, d = int(m[2]), int(m[3])
        if m[1]: y = int(m[1]) + (2000 if len(m[1]) == 2 else 0)
        elif y is None: return None
        elif mo < pm: y += 1
        if not (1 <= mo <= 12 and 1 <= d <= 31): return None
        pm = mo; out.append(f'{y}-{mo:02d}-{d:02d}')
    if not out: return None
    fr, to = out[0], out[-1]; tm = list(re.finditer(r'(\d{1,2}):(\d{2})', line))
    if to < fr or date_ms(to) - date_ms(fr) > 90 * 864e5: return None   # 이상하게 읽힘
    return {'from': fr, 'to': to, 'time': f'{tm[-1][1].zfill(2)}:{tm[-1][2]}' if tm else ''}
def fill_due(raw, dir=DETAIL_DIR):   # build_feed 전에 · 상세 파일은 첫 갱신 때 만들어지므로 그다음 갱신부터 채워짐
    for r in raw:
        if r.get('to'): continue
        try: d = json.loads((Path(dir) / f"{r['feedId']}.json").read_text('utf-8'))
        except (OSError, ValueError): continue
        due = sched_due(d.get('schedule') if isinstance(d, dict) else None, js_str(r.get('posted') or ''))
        if due: r.update(due)
# 발표일: 같은 본문의 '■서류심사 대상자 발표 : ‘26. 11. 11. (수) 17:00 예정' 줄 → [{ label, date }] (enrich 의 events_for 가 날짜로 바꿈)
def parse_announce(text):
    ms = [re.match(rf'■?\s*([^:：■]*발표[^:：]*?)\s*[:：]\s*({DOT}*[0-9]{{1,2}}\s*\.\s*[0-9]{{1,2}}{DOT}*)\Z', l) for l in js_str(text).split('\n')]
    return [{'label': js_trim(m[1]), 'date': js_trim(m[2])} for m in ms if m][:3]
YOUTH = 'https://soco.seoul.go.kr/youth'
def parse_youth(data):
    out = []
    for r in nz(g(data, 'resultList'), []):
        if not (truthy(g(r, 'boardId')) and truthy(r.get('nttSj'))): continue
        title, to, k = un_html(r['nttSj']), ymd(r.get('optn4')), r.get('optn2')
        out.append({'feedId': f"youth-{js_str(r['boardId'])}", 'org': '청년안심', 'title': title, 'region': '서울', 'kind': '청년안심주택(공공)' if k == '1' else '청년안심주택(민간)' if k == '2' else '청년안심주택',
                    'posted': ymd(r.get('optn1')), 'from': '', 'to': to, 'startOnly': bool(to), 'url': f"{YOUTH}/bbs/BMSR00015/view.do?boardId={enc_component(r['boardId'])}&menuNo=400008"})
    return out
def fetch_youth(pages=3):   # 한 쪽 10개 · 신청일이 지난 것은 build_feed 가 뺀다
    out = []
    for page in range(1, pages + 1):
        robots_ok(f'{YOUTH}/pgm/home/yohome/bbsListJson.json')
        try: res = polite(f'{YOUTH}/pgm/home/yohome/bbsListJson.json', method='POST', data={'bbsId': 'BMSR00015', 'pageIndex': str(page)}, headers={**UA, 'Accept': 'application/json'}, timeout=20)
        except NetError as e: raise RuntimeError(f'청년안심주택: 연결 실패 ({e.code})')
        if not res.ok: raise RuntimeError(f'청년안심주택: HTTP {res.status}')
        try: data = res.json()
        except ValueError: raise RuntimeError('청년안심주택: JSON 아님')
        if not isinstance(g(data, 'resultList'), list): raise RuntimeError('청년안심주택: 목록 모양이 바뀜')
        out += parse_youth(data)
        if page >= js_num(nz(g(g(data, 'pagingInfo'), 'totPage'), 1)): break
    items, since = list({i['feedId']: i for i in out}.values()), today_kst(-30)
    for i in items:   # 아직 열려 있을 수 있는 것만 상세를 열어 마감일을 읽는다 (실패해도 시작일로 둔다)
        if not (i['to'] and i['to'] >= since): continue
        try:
            robots_ok(i['url']); r = polite(i['url'], headers=UA, timeout=20)
            txt = page_text(r.text(), i['title']) if r.ok else ''; d = parse_due(txt, i['to']) if txt else None
            if d: i.update(d); i['startOnly'] = False
            i['sch'] = parse_announce(txt)
        except Exception: pass   # 시작일 그대로
    return items

# 공고 → 단지 id (feed/danji.json 의 101개 + 그 밖의 서울 민간임대). 단지 직접 공고는 출처 표의 이름으로, 나머지는 제목으로
def tag_danji(raw, dj):
    lst = [*(g(dj, 'danji') or []), *(g(dj, 'other') or [])]; by_name = {d['name']: d for d in lst}
    for i in raw:
        d = (truthy(i.get('danji')) and next((x for x in lst if x.get('id') == i['danji']), None)) or (truthy(i.get('danjiName')) and by_name.get(i['danjiName'])) or (not truthy(i.get('direct')) and match_danji(i['title'], lst))
        i['danji'] = orr(g(d, 'id'), '')
        if truthy(i.get('direct')) and truthy(g(d, 'gu')): i['region'] = f"서울 {d['gu']}"
    return raw
FIX_RE = '정정|변경|재공고'
def fix_key(t): return norm_title(re.sub(r'(정정|변경|재)\s*공고|정정|변경', '', re.sub(r'[\[(【<]\s*(정정|변경|재)\s*(공고)?\s*[\])】>]', '', js_str(t))))
# 같은 공고 판단용 이름: 공백·기호·[정정] 같은 머리말 제거
def norm_title(t=''):
    t = re.sub(r'^\s*(\[[^\]]*\]|【[^】]*】)\s*', lambda m: '' if re.search('정정|재공고|변경|추가|최초|민간|공공', m[0]) else m[0], t, count=1)
    return re.sub(r'''[\s\[\]【】()（）<>「」『』·・.,\-_'"“”‘’~:/]''', '', re.sub(r'공고문?\Z', '', t, count=1)).lower()
def _day(today, n): return _iso(date_ms(today) - n * 864e5)[:10]
# LH 먼저(기관 공식), 같은 이름·같은 마감일(한쪽이 비었으면 이름만)이면 하나로 합치고 빈 칸은 뒤 출처로 채운다
def build_feed(raw, today=None, prev=()):   # today: 검사에서 날짜 고정 · prev: 이전 notices.json 의 items
    today = today or today_kst(); groups = []
    def rank(i): return {'lh': 0, 'sh': 1, 'youth': 1, 'myhome': 2, 'elyes': 3, 'hug': 4}.get(i['feedId'].split('-')[0], 9)
    for it in sorted(raw, key=rank):
        key = norm_title(it['title']); gr = next((x for x in groups if x['key'] == key and (not x['item'].get('to') or not it.get('to') or x['item']['to'] == it['to'] or (truthy(x['item'].get('rk')) and x['item'].get('from') == it.get('from')))), None)
        if not gr: groups.append({'key': key, 'item': dict(it)}); continue
        for f in ['region', 'kind', 'posted', 'from', 'to', 'time', 'url', 'rk']:
            if not truthy(gr['item'].get(f)) and truthy(it.get(f)): gr['item'][f] = it[f]
        a, b = gr['item'].get('region'), it.get('region')
        if a and b and len(b) > len(a) and b.startswith(a): gr['item']['region'] = b   # ponytail: len 은 코드포인트 · 지역 이름은 한글뿐이라 UTF-16 과 같음
    cutoff, done, so = _day(today, NO_PERIOD_DAYS), _day(today, DONE_KEEP_DAYS), _day(today, START_ONLY_DAYS)
    items = [{'id': i['feedId'], 'org': i['org'], 'title': i['title'], 'region': i.get('region') or '', 'kind': i.get('kind') or '', 'posted': i.get('posted') or '', 'from': i.get('from') or '', 'to': i.get('to') or '',
              'url': http_url(i.get('url')), 'time': i.get('time') or '', 'startOnly': truthy(i.get('startOnly')), 'direct': truthy(i.get('direct')), 'closed': truthy(i.get('closed')), 'danji': i.get('danji') or '',
              'sch': i.get('sch') or [], 'detail': False, 'dv': '', 'ev': [], 'cr': None, 'ty': [], 'st': None, **({'rk': i['rk']} if i.get('rk') else {})}   # rk: 순위별 접수일 (다를 때만)
             for i in (gr['item'] for gr in groups)
             if i['region'].startswith('서울') and (i['to'] >= (so if truthy(i.get('startOnly')) else done) if i.get('to') else bool(i.get('posted')) and i['posted'] >= cutoff)]   # 서울 공고만 · 마감 지난 것은 30일까지 (완료 탭)
    items += carry(items, prev, done)
    def cmp(a, b):   # (a.to || '9999').localeCompare(b.to || '9999') || b.posted.localeCompare(a.posted)
        x, y = locale_key(a['to'] or '9999'), locale_key(b['to'] or '9999')
        if x != y: return -1 if x < y else 1
        x, y = locale_key(b['posted']), locale_key(a['posted']); return -1 if x < y else 1 if x > y else 0
    items.sort(key=functools.cmp_to_key(cmp))
    # 정정공고: 제목에 정정·변경·재공고가 있고 같은 기관·같은 단지(정정 글자를 뺀 이름)의 더 예전 공고가 있으면 예전 것은 숨긴다 (사이트는 새 공고에 '정정공고' 배지)
    gone = set()
    for c in items:
        if not re.search(FIX_RE, c['title']): continue
        for o in items:
            if o is not c and o['org'] == c['org'] and fix_key(o['title']) == fix_key(c['title']) and (o['posted'] or '') <= (c['posted'] or '') and not (re.search(FIX_RE, o['title']) and o['posted'] == c['posted']): gone.add(o['id'])
    return {'updated': _iso(now_ms() + 9 * 3600e3) + '+09:00', 'source': SOURCE_LABEL, 'items': [i for i in items if i['id'] not in gone]}
# 출처 목록에서 빠진 공고도 마감 후 30일까지는 '완료' 탭에 남긴다 (2026-12-21 사용자: 완료로 안 넘어가고 사라짐)
# 청년안심주택은 게시판 앞 3쪽만, 엘리스는 지난 공고를 목록에서 내려서 마감 30일 전에 빠지던 것 · 같은 이름 공고가 이번에 있으면(합쳐짐) 안 살림 · 마감일 없는 공고는 지금 규칙(게시 21일) 그대로
def carry(items, prev, done):
    ids, names, out = {i['id'] for i in items}, {norm_title(i['title']) for i in items}, []
    for p in prev or ():
        if not isinstance(p, dict) or p.get('id') in ids or norm_title(p.get('title') or '') in names: continue
        if not p.get('to') or truthy(p.get('startOnly')) or p['to'] < done or not (p.get('region') or '').startswith('서울'): continue
        out.append({**{k: p.get(k) or '' for k in ('id', 'org', 'title', 'region', 'kind', 'posted', 'from', 'to', 'url', 'time')}, 'startOnly': False, 'direct': truthy(p.get('direct')), 'closed': truthy(p.get('closed')),
                    'danji': p.get('danji') or '', 'sch': p.get('sch') or [], 'detail': False, 'dv': '', 'ev': [], 'cr': None, 'ty': [], 'st': None, **({'rk': p['rk']} if p.get('rk') else {})})   # 모양은 build_feed 결과와 같게 (상세·역 등은 뒤 단계가 다시 채움)
        ids.add(p['id'])
    return out
# 내용이 같고 같은 날이면 다시 쓰지 않는다 (커밋을 줄인다)
def write_feed(feed, out=FEED_OUT):
    try: prev = json.loads(Path(out).read_text('utf-8'))
    except (OSError, ValueError): prev = None
    if isinstance(prev, dict) and js_json(prev.get('items')) == js_json(feed['items']) and js_str(prev.get('updated'))[:10] == feed['updated'][:10]: return False
    Path(out).write_bytes((js_json(feed, 1) + '\n').encode('utf-8')); return True

def read_sources(fetchers):   # [(이름, 함수)] → (공고들, 실패들) · Node 의 Promise.allSettled 처럼 함께 읽고, 결과는 끝난 순서가 아니라 목록 순서로 · 하나가 실패해도 나머지는 그대로
    with ThreadPoolExecutor(len(fetchers)) as ex: futs = [(n, ex.submit(f)) for n, f in fetchers]   # 같은 사이트 간격·robots 기록은 net 이 사이트별 잠금으로 지킴
    raw, bad = [], []
    for n, f in futs:
        try: raw += f.result()
        except Exception as e: bad.append(f'{n}: {scrub(str(e))}')
    return raw, bad
def main():
    raw, bad = read_sources([('LH', fetch_lh), ('마이홈', fetch_myhome), ('SH', fetch_sh), ('청년안심주택', fetch_youth), *((s.SOURCE['label'], s.fetch_list) for s in SOURCES)])
    try: dj = json.loads(Path(DANJI_OUT).read_text('utf-8'))
    except (OSError, ValueError): dj = None   # 단지 파일 없음 → 단지 연결 없이
    tag_danji(raw, dj)
    for b in bad: print('실패 ·', b, file=sys.stderr)
    if len(bad) == 4 + len(SOURCES): print('모든 출처가 실패해서 피드를 그대로 둡니다.', file=sys.stderr); sys.exit(1)
    raw += [dict(i) for i in HUG]
    # 게시판(SH·청년안심) 공고도 상세(공고문 PDF → AI 요약)를 만든다 · 엘리스는 공고문 경로 없음
    try: prev = json.loads(Path(FEED_OUT).read_text('utf-8')).get('items') or []
    except (OSError, ValueError, AttributeError): prev = []
    fill_due(raw); feed = build_feed(raw, prev=prev); print(f"이전 피드에서 남긴 지난 공고 {sum(1 for i in feed['items'] if i['id'] not in {r['feedId'] for r in raw})}건 (출처 목록에서 빠짐 · 마감 후 30일까지)")
    det = add_details([i for i in feed['items'] if not i['id'].startswith('elyes-')], basics={r['feedId']: r['basic'] for r in raw if truthy(r.get('basic'))})
    enrich(feed['items'], danji=dj); write_calendar(feed['items']); wrote = write_feed(feed)   # 일정·자격 기준·주택형·역 거리 + 구독 캘린더
    # 단지 정보는 하루 1번 (지금 접수 중인 공고가 있는 단지 = 청약중) · 실패해도 공고 피드는 그대로
    try: print('단지 ·', refresh_danji(open_ids={i['danji'] for i in feed['items'] if i['danji'] and not i['closed'] and i['to'] and i['to'] >= today_kst()})['note'])
    except Exception as e: print('단지 · 실패 (이전 것 그대로):', scrub(str(e)), file=sys.stderr)
    for m, u in det['use'].items(): print(f"Gemini 호출 · {m}: {u['calls']}번 (429 {u['s429']}번 · 503 {u['s503']}번)")   # 하루 한도 가늠용
    print(f"공고 {len(feed['items'])}건 ({len(raw)}건 합침) · 상세 {det['have']}건 (이번에 {det['made']}건 읽음{f" · 다시 읽기 {det['skipped']}건 미룸" if det['skipped'] else ''}{f" · 멈춤: {det['stopped']}" if det['stopped'] else ''}) · {'새로 씀' if wrote else '바뀐 것 없음'}")

if __name__ == '__main__': main()
