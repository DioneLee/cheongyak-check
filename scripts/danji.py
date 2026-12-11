# 서울 청년안심주택 단지 정보 → feed/danji.json (+ 게시판 공고 이력 feed/danji_bbs.json) · 하루 1번 (feed 가 부름) — danji.mjs 를 Python 으로 옮김
# 받는 것은 공개된 단지 기본정보와 공고 제목·날짜뿐 — 본문·첨부·사진은 저장하지 않는다
#  · 단지 목록 yoHomeListJson.json (요청 1번에 101개): 구 · 이름 · 역·도보 · 보증금/월세 범위
#  · 단지 상세 view.do: 시행사 · 홈페이지 · 대표전화 · 건물 좌표(화면 지도의 xpos·ypos) — 새 단지·좌표 아직 없는 단지는 바로, 나머지는 7일마다 (101번 × 3초)
#  · 모집공고 게시판 bbsListJson.json: 제목·게시일만 → 단지마다 공고 수 · 추가모집 수 · 최근 추가모집 · 최초 공고 (처음엔 전부, 다음부터 새 글만)
# (처음 한 번 쓰던 --seed(사용자 CSV 가져오기)는 옮기지 않음 — 2026-11 에 이미 했고 다시 쓸 일이 없음)
import json, re, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from net import polite, robots_ok
from url import http_url
from sources.elyes import OTHERS, un_html
from jsfmt import js_str, js_trim, js_num, js_round, js_json, slice16, locale_key, date_ms, _UNDEF

ROOT = Path(__file__).resolve().parent.parent
DANJI_OUT, BBS_OUT = ROOT / 'feed/danji.json', ROOT / 'feed/danji_bbs.json'
Y, UA = 'https://soco.seoul.go.kr/youth', {'User-Agent': 'Mozilla/5.0 (cheongyak-check feed)'}
LIST, BBS = f'{Y}/pgm/home/yohome/yoHomeListJson.json', f'{Y}/pgm/home/yohome/bbsListJson.json'
def VIEW(c): return f"{Y}/pgm/home/yohome/view.do?menuNo=400002&homeCode={quote(js_str(c), safe=chr(33) + chr(42) + chr(39) + '()')}"
VIEW_DAYS = 7
def today_kst(off=0): return (datetime.now(timezone.utc) + timedelta(hours=9, days=off)).strftime('%Y-%m-%d')
def l16(s): return len(s.encode('utf-16-le')) // 2   # JS length

# '2억1천5백50만' → 21550 (만원) · '4천8백0만' → 4800 · '16만' → 16 · 숫자 아님 → None
def money(s):
    t = re.sub(r'\s|원', '', js_str(s))
    if not re.search(r'만\Z', t) or not re.search('[0-9]', t): return None
    def n(rx): m = re.search(rx, t); return js_num(m[1]) if m else 0
    return n('([0-9]+)억') * 10000 + n('([0-9]+)천') * 1000 + n('([0-9]+)백') * 100 + n(r'([0-9]+)만\Z')
# '6호선 화랑대역 6번출구 146m, 도보 2분' → { line, station, walk, m } · 역 이름이 없으면 단지 이름 앞 'OO역' (parse_list)
STATION_FIX = [('중정로역', '충정로역')]   # 원본(청년안심주택 사이트) 역 이름 오타 바로잡기 — 단지 정보는 매일 다시 받으므로 데이터가 아니라 여기서 (2026-12-11)
def fix_station(s):
    s = js_str(s)
    for x, y in STATION_FIX: s = s.replace(x, y)
    return s
def subway(s):
    t = js_trim(s); m = re.search(r'(\S+?역)(?:\(예정\))?(?=\s|\Z|,)', t); st = m[1] if m else ''
    head = t.split(st)[0] if st else re.split(r'[0-9]+번\s*출구', t)[0]
    line = ', '.join(re.findall(r'[A-Za-z0-9_가-힣-]+선', head or ''))
    w = re.search(r'도보\s*([0-9]+)\s*분', t); mm = re.search(r'([0-9][0-9,]*)\s*m(?![a-z])', t)
    return {'line': line, 'station': st, 'walk': int(w[1]) if w else None, 'm': js_num(mm[1].replace(',', '')) if mm else None}
def _gt0(v): x = js_num(v) if v is not None else math_nan(); return x > 0
def math_nan(): return float('nan')
def parse_list(data):
    out = []
    for r in ((data or {}).get('resultList') or [] if isinstance(data, dict) else []):
        if not isinstance(r, dict) or not r.get('homeCode') or not r.get('homeName') or re.search(r'모집\s*공고', js_str(r['homeName'])): continue   # 단지가 아닌 글(구·역 없음)은 뺀다
        s = subway(fix_station(r.get('optionSubway')))
        if not s['station']: m = re.match(r'(\S+역)(?:\(예정\))?\s', js_str(r['homeName'])); s['station'] = m[1] if m else ''
        lo = js_round(js_num(r['moneyDepositLow']) / 10000) if _gt0(r.get('moneyDepositLow')) else money(r.get('fnMoneyDepositLow'))
        rlo = js_round(js_num(r['moneyRentalLow']) / 10000) if _gt0(r.get('moneyRentalLow')) else money(r.get('fnMoneyRentalLow'))
        hi, rhi = money(r.get('fnMoneyDepositHigh')), money(r.get('fnMoneyRentalHigh'))
        out.append({'id': js_str(r['homeCode']), 'gu': js_str(r.get('adresGu') or ''), 'name': js_trim(un_html(r['homeName'])), **s, 'sub': slice16(fix_station(r.get('optionSubway') or ''), 80),
                    'dep': [lo, lo if hi is None else hi], 'rent': [rlo, rlo if rhi is None else rhi]})
    return out
# 서울 안 좌표만 (위도 37.41~37.72 · 경도 126.76~127.19) → [위도, 경도] 소수 5자리 · 아니면 None
def seoul_ll(lat, lng):
    a, o = js_num(lat) if lat is not None else math_nan(), js_num(lng) if lng is not None else math_nan()
    return [js_round(a * 1e5) / 1e5, js_round(o * 1e5) / 1e5] if 37.41 <= a <= 37.72 and 126.76 <= o <= 127.19 else None
# 단지 상세 화면에서 세 줄 + 건물 좌표만 (나머지는 버림) · 좌표는 서울시가 단지 지도에 찍는 값 (위치 검색 아님)
def parse_view(html):
    h = js_str(html)
    def pos(k): m = re.search({'x': r'var\s+xpos\s*=\s*["\']([0-9.]+)["\']', 'y': r'var\s+ypos\s*=\s*["\']([0-9.]+)["\']'}[k], h); return m[1] if m else None
    ll = seoul_ll(pos('y'), pos('x'))
    txt = '\n'.join(x for x in (js_trim(l) for l in un_html(re.sub(r'<[^>]+>', '\n', re.sub(r'<script[\s\S]*?</script>|<style[\s\S]*?</style>', '', h))).split('\n')) if x)
    def after(k): m = re.search(rf'{k}\s*:\s*\n?([^\n]+)', txt); return js_trim(m[1]) if m else ''
    home = after('홈페이지'); tm = re.search('[0-9-]{7,}', after('대표전화'))
    return {'dev': slice16(after('시행사'), 60), 'home': http_url(home) if l16(home) <= 200 else '', 'tel': tm[0] if tm else '', 'll': ll}
def parse_bbs(data):
    return [{'id': js_str(r['boardId']), 't': slice16(js_trim(un_html(r['nttSj'])), 160), 'd': slice16(js_str(r.get('optn1') or ''), 10)}
            for r in ((data or {}).get('resultList') or [] if isinstance(data, dict) else []) if isinstance(r, dict) and r.get('boardId') and r.get('nttSj')]

# 공고 제목 → 단지 id (단지 이름이 제목에 들어 있으면 · 앞의 'OO역 ' 을 뺀 이름도 봄 · 가장 긴 이름이 이김)
def nk(s): return re.sub(r'''[\s\[\]()（）·.,\-_'"‘’“”<>]''', '', js_str(s)).lower()
def match_danji(title, lst):
    t = nk(title); best, ln = None, 0
    for d in lst:
        for k in (nk(d['name']), nk(re.sub(r'^\S+역(\(예정\))?\s+', '', d['name'], count=1))):
            if l16(k) >= 4 and k in t and l16(k) > ln: best, ln = d, l16(k)
    return best
# 이력 → 단지마다 공고 수 · 추가모집 수 · 최근 추가모집 · 최초 공고일
def count_history(lst, hist):
    by = {d['id']: {'bbs': 0, 'extra': 0, 'lastExtra': '', 'first': ''} for d in lst}
    for h in hist:
        d = match_danji(h['t'], lst)
        if not d: continue
        c = by[d['id']]; c['bbs'] += 1
        if re.search(r'추가\s*모집', h['t']):
            c['extra'] += 1
            if h['d'] > c['lastExtra']: c['lastExtra'] = h['d']
        if h['d'] and (not c['first'] or h['d'] < c['first']): c['first'] = h['d']
    return by
# 자체 사이트에서만 공고: 최초 공고 뒤 1년이 지났는데 서울시 게시판 추가모집이 0건 (사이트도 같은 규칙)
def self_only(d, today=None): return bool(d.get('first')) and d.get('extra') == 0 and date_ms(today or today_kst()) - date_ms(d['first']) > 365 * 864e5

def post(url, body):
    robots_ok(url)
    r = polite(url, method='POST', data=body, headers={**UA, 'Accept': 'application/json'}, timeout=20)
    if not r.ok: raise RuntimeError(f'서울시 단지: HTTP {r.status}')
    return r.json()
def fetch_list():
    lst = parse_list(post(LIST, {'pageNum': '1', 'rowCount': '300', 'searchPresale': '', 'searchTheme': '', 'searchMovinHoman': '', 'searchHouseType': '', 'searchHouseForm': '', 'searchAdresGu': '', 'searchSil': '', 'searchWrd': ''}))
    if len(lst) < 50: raise RuntimeError(f'서울시 단지: 목록이 {len(lst)}개뿐 (모양이 바뀜?)')
    return lst
# 새 글만 (아는 글이 나오면 멈춤) · 처음이면 끝 쪽까지
def fetch_bbs(known=frozenset(), max_pages=80):
    out, complete = [], False
    for p in range(1, max_pages + 1):
        data = post(BBS, {'bbsId': 'BMSR00015', 'pageIndex': str(p)}); rows = parse_bbs(data)
        fresh = [r for r in rows if r['id'] not in known]; out += fresh
        tp = ((data or {}).get('pagingInfo') or {}).get('totPage')
        if p >= js_num(1 if tp is None else tp): complete = True; break
        if len(fresh) < len(rows): break   # 여기부터는 이미 앎
    return {'rows': out, 'complete': complete}
def fetch_view(code):
    url = VIEW(code); robots_ok(url)
    r = polite(url, headers=UA, timeout=20)
    if not r.ok: raise RuntimeError(f'서울시 단지 상세: HTTP {r.status}')
    return parse_view(r.text())

def _c(*vs):   # a ?? b ?? c
    for v in vs:
        if v is not None and v is not _UNDEF: return v
    return None
# 이전 danji.json + 새로 받은 것 → 새 danji.json. open_ids: 지금 접수 중인 공고가 있는 단지 id
def build_danji(prev, lst, views=None, hist=None, open_ids=frozenset(), today=None):
    views, today = views or {}, today or today_kst()
    old = {d['id']: d for d in ((prev or {}).get('danji') or [])}; counts = count_history(lst, hist) if hist is not None else None
    danji = []
    for b in lst:
        o, v, c = old.get(b['id']) or {}, views.get(b['id']), (counts or {}).get(b['id'])
        base = _c(o.get('base'), o.get('status'), ''); status = '청약중' if b['id'] in open_ids else base   # 공급상태: 접수 중 공고가 있으면 '청약중', 아니면 표 값
        danji.append({**b, **({'gu': o['guFix'], 'guFix': o['guFix']} if o.get('guFix') else {}),   # 구: 사용자 표가 서울시 값과 다르면 표 값 (guFix)
                      'dev': _c(v and v.get('dev'), o.get('dev'), ''), 'home': http_url(_c(v and v.get('home'), o.get('home'))), 'tel': _c(v and v.get('tel'), o.get('tel'), ''),
                      'll': v['ll'] if v else o.get('ll', _UNDEF), 'viewAt': today if v else o.get('viewAt') or '', 'base': base, 'status': status,
                      'first': (c or {}).get('first') or o.get('first') or '', 'bbs': c['bbs'] if c else _c(o.get('bbs'), 0), 'extra': c['extra'] if c else _c(o.get('extra'), 0),
                      'lastExtra': c['lastExtra'] if c else o.get('lastExtra') or ''})
    danji.sort(key=lambda d: (locale_key(d['gu']), locale_key(d['name'])))
    return {'updated': today, 'source': '서울시 청년안심주택 단지 정보 · 모집공고 게시판 (soco.seoul.go.kr)', 'danji': danji, 'other': OTHERS}

def _read(f):
    try: return json.loads(Path(f).read_text('utf-8'))
    except (OSError, ValueError): return None
# 하루 1번: 오늘 이미 했으면 그대로. 실패하면 이전 것 그대로 (피드는 계속)
def refresh_danji(open_ids=frozenset(), force=False, out=DANJI_OUT, bbs_out=BBS_OUT):
    prev = _read(out); bbs = _read(bbs_out) or {'items': [], 'complete': False}
    today = today_kst()
    if not force and (prev or {}).get('updated') == today: return {'prev': prev, 'wrote': False, 'note': '오늘 이미 갱신'}
    lst = fetch_list(); old = {d['id']: d for d in ((prev or {}).get('danji') or [])}; views = {}; stale = today_kst(-VIEW_DAYS); view_n = view_bad = 0
    for b in lst:
        o = old.get(b['id'])
        if o and o.get('viewAt') and o['viewAt'] > stale and 'll' in o: continue   # 좌표 칸이 아직 없으면(2026-11-14 전 데이터) 한 번 더
        try: views[b['id']] = fetch_view(b['id']); view_n += 1
        except Exception: view_bad += 1
    hist = None
    try:
        got = fetch_bbs({i['id'] for i in bbs['items']}, 10 if bbs.get('complete') else 80)
        items = [*got['rows'], *bbs['items']]
        items.sort(key=lambda i: locale_key(i['id']), reverse=True); items.sort(key=lambda i: locale_key(i['d']), reverse=True)   # 날짜 최신 먼저 · 같은 날은 id 큰 것 먼저
        bbs = {'items': items, 'complete': bool(bbs.get('complete') or got['complete'])}
        if bbs['complete']: hist = bbs['items']
    except Exception as e: print('단지 · 게시판 이력 실패:', e, file=sys.stderr)
    nxt = build_danji(prev, lst, views, hist, open_ids, today)
    Path(out).write_bytes((js_json(nxt, 1) + '\n').encode('utf-8')); Path(bbs_out).write_bytes((js_json(bbs) + '\n').encode('utf-8'))
    return {'prev': nxt, 'wrote': True, 'note': f"단지 {len(nxt['danji'])}개 · 상세 {view_n}곳 새로 읽음{f' (실패 {view_bad})' if view_bad else ''} · 게시판 이력 {len(bbs['items'])}건{'' if bbs['complete'] else ' (아직 다 못 읽음)'}"}

if __name__ == '__main__':
    print(refresh_danji(force='--force' in sys.argv)['note'])
