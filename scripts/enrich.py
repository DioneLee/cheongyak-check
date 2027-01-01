# 공고 공개 정보 구조화 (enrich.mjs 를 Python 으로 옮김 · Actions 에서만 · 사용자 정보 없음): feed 가 상세(add_details) 뒤에 부른다
# items[] 에 붙이는 것 (notices.json):
#   ev: 일정 이벤트 [{ k: start|end|announce|docs|contract, l, d, e?, t? }] — 목록의 청약 기간(from/to/time) + 상세 일정 글
#   cr: 자격 기준 { c: [{ k: age|homeless|single|region|car|asset|income, … , cond? }], x: 판정에 안 넣은 줄 수 } | null
#   ty: 주택형 [{ n, a: 전용㎡, dep: 보증금 만원, rent: 월세 만원 }] (상세 supply 순서 그대로) | []
#   st: 가까운 역 { n: 역 이름, m: 직선거리 m, w: 도보 분(추정) } | null — 단지 주소 → 좌표(OSM Nominatim, feed/geo.json 에 저장) → feed/stations.json
# 그리고 feed/calendar.ics (서울 진행중 공고의 청약 시작·마감, 구독용)
# JS 정규식과 같게: \d → [0-9] · $ → \Z · . → 줄 바꿈(\n \r    ) 빼고
import net
import hashlib, json, math, os, re, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
import feedtools as FT
from jsfmt import js_str, js_trim, js_num, js_round, js_max, js_json, date_ms, slice16, truthy

ROOT = Path(__file__).resolve().parent.parent
GEO_FILE, STATIONS_FILE, CAL_FILE, DETAIL_DIR = ROOT / 'feed/geo.json', ROOT / 'feed/stations.json', ROOT / 'feed/calendar.ics', ROOT / 'feed/detail'
DOT = r'[^\n\r\u2028\u2029]'
def read_json(f, d):
    try: return json.loads(Path(f).read_text('utf-8'))
    except (OSError, ValueError): return d
def num(s): return js_num(s)
def i2(n): return f'{int(n):02d}'

# ---------- 날짜 글 → 날짜·시각 ----------
def parse_when(text, base_year):
    s = js_str(text) if text else ''; ds = []; y, pm = base_year, 0
    for m in re.finditer(r"(?:([0-9]{4})\s*[.\-/년]\s*|[‘'’]\s*([0-9]{2})\s*\.\s*)?([0-9]{1,2})\s*[.\-/월]\s*([0-9]{1,2})\s*(?:일|\.)?(?![0-9:])", s):
        mo, da = int(m[3]), int(m[4])
        if mo < 1 or mo > 12 or da < 1 or da > 31: continue
        if m[1]: y = int(m[1])
        elif m[2]: y = 2000 + int(m[2])
        elif pm and mo < pm: y += 1
        if not y: continue
        pm = mo; ds.append(f'{y}-{i2(mo)}-{i2(da)}')
    if not ds: return None
    ts = []
    for m in re.finditer(r'(오전|오후)?\s*([0-9]{1,2})\s*(?::\s*([0-9]{2})|시)', s):
        h = int(m[2])
        if m[1] == '오후' and h < 12: h += 12
        t = f'{h:02d}:{m[3] or "00"}'
        if int(t[:2]) <= 24: ts.append(t)
    d1, d2 = ds[0], ds[-1]; t1 = t2 = ''
    if len(ts) >= 2: t1, t2 = ts[0], ts[-1]
    elif len(ts) == 1:
        if d2 != d1: t2 = ts[0]
        else: t1 = ts[0]
    return {'d1': d1, 'd2': d1 if d2 < d1 else d2, 't1': t1, 't2': t2}

def kind_of(l):
    if re.search('발표', l): return 'announce'
    if re.search('계약', l): return 'contract'
    if re.search('(청약|접수|신청)', l) and not re.search('공개|열람|사전', l): return 'apply'
    return 'docs' if re.search('제출', l) else None

# 목록의 청약 기간(from/to/time — 청년안심주택 본문·마이홈 API)이 있으면 그걸 먼저, 상세 일정 글은 그 밖의 일정에
def events_for(item, detail, now_year=None):
    y0 = num((item.get('posted') or item.get('from') or item.get('to') or '')[:4]); year = int(y0) if y0 and y0 == y0 else (now_year or datetime.now().year)
    ev = []; from_item = truthy(item.get('to')) and not truthy(item.get('startOnly'))
    if from_item and item.get('rk'):   # 순위별 접수일: 순위마다 시작·마감 (r: 순위 이름)
        for r in item['rk']:
            if r['from'] != r['to']: ev.append({'k': 'start', 'l': f"{r['l']} 청약 시작", 'd': r['from'], 'r': r['l']})
            ev.append({'k': 'end', 'l': f"{r['l']} 청약 마감", 'd': r['to'], **({'t': r['time']} if r.get('time') else {}), 'r': r['l']})
    elif from_item:
        if item.get('from') and item['from'] != item['to']: ev.append({'k': 'start', 'l': '청약 시작', 'd': item['from']})
        ev.append({'k': 'end', 'l': '청약 마감', 'd': item['to'], **({'t': item['time']} if item.get('time') else {})})
    elif truthy(item.get('startOnly')) and item.get('to'): ev.append({'k': 'start', 'l': '청약 시작', 'd': item['to']})
    for r in [*(item.get('sch') or []), *(((detail or {}).get('schedule')) or [])]:   # item.sch: 게시판 본문의 발표 줄 (청년안심)
        k, w = kind_of(r.get('label') or ''), parse_when(r.get('date'), year)
        if not k or not w: continue
        if k == 'apply':
            if from_item or any(e['k'] == 'end' for e in ev): continue
            if w['d1'] != w['d2'] or w['t1']: ev.append({'k': 'start', 'l': r.get('label'), 'd': w['d1'], **({'t': w['t1']} if w['t1'] and w['d1'] != w['d2'] else {})})
            ev.append({'k': 'end', 'l': r.get('label'), 'd': w['d2'], **({'t': w['t2'] or w['t1']} if w['t2'] or (w['d1'] == w['d2'] and w['t1']) else {})}); continue
        ev.append({'k': k, 'l': r.get('label'), 'd': w['d1'], **({'e': w['d2']} if w['d2'] != w['d1'] else {'t': w['t1']} if w['t1'] else {})})
    return [e for e in ev if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', js_str(e['d']))][:12]

# ---------- 돈 글 → 만원 ----------
def man(text):
    s = re.sub(r'\s', '', js_str(text) if text else '')
    m = re.match(r'([0-9,.]+)백만원?', s)
    if m: return js_round(num(m[1].replace(',', '')) * 100)
    t, hit = 0, False
    if (m := re.search(r'([0-9]+)억', s)): t += int(m[1]) * 1e4; hit = True
    if (m := re.search(r'(?:억)?([0-9]+)천', s)): t += int(m[1]) * 1e3; hit = True
    if (m := re.search(r'(?:천)?([0-9]+)백(?!만원?\Z)', s)) or (m := re.search(r'([0-9]+)백만', s)): t += int(m[1]) * 100; hit = True
    if (m := re.search(r'(?:억|천|백)?([0-9,.]+)만', s)) and not re.search('백만', s):
        v = num(m[1].replace(',', ''))
        if re.search('억', s) and v >= 1e4: return None   # '2억5,1000만' 같은 잘못 옮긴 글은 읽지 않음
        t += v; hit = True
    if not hit and (m := re.search(r'([0-9,]{5,})원', s)): return js_round(num(m[1].replace(',', '')) / 1e4 * 100) / 100
    return t if hit else None
MONEY = re.compile(r'(?:[0-9]+\s*억\s*)?(?:[0-9]+\s*천\s*)?(?:[0-9]+\s*백\s*)?(?:[0-9,.]+\s*)?(?:백만|만)\s*원?|[0-9,]{5,}\s*원')
def first_money(s):
    for m in MONEY.finditer(js_str(s) if s else ''):
        v = man(m[0])
        if v is not None and v > 0: return v
    return None

# ---------- 주택형 → 면적·보증금·월세 ----------
def types_of(detail):
    out = []
    for r in ((detail or {}).get('supply') or []):
        m = re.search(r'([0-9]+(?:\.[0-9]+)?)\s*(?:㎡|m2|m²)?', js_str(r.get('area')) if r.get('area') else ''); a = num(m[1]) if m else math.nan
        p = js_str(r.get('price')) if r.get('price') else ''
        dm = re.search(r'(?:보증금|전세금)[^/·]*?(?=/|·|월|\Z)', p); rm = re.search(r'(?:월\s*임대료|월세|임대료|월\s)[^/·(]*', p)
        out.append({'n': r.get('type') or '', 'a': a if 5 < a < 300 else None, 'dep': first_money(dm[0] if dm else ''), 'rent': first_money(rm[0] if rm else '')})
    return out

# ---------- 자격 글 → 기준 ----------
COND = re.compile(r'만\s*해당|대상자만|인\s*경우|경우에\s*한|순위|특별공급|일반공급')
def crits_of(detail):
    if not detail or detail.get('source') == 'api': return None
    lines = [x for x in [*(detail.get('eligibility') or []), detail.get('target')] if truthy(x)]; c = []; used = set()
    for l in lines:   # 나이 (자녀 나이 줄은 빼고)
        if re.search('자녀|주거약자', l): continue
        m = re.search(r'만\s*([0-9]{1,2})\s*세\s*(?:이상)?\s*(?:[~∼\-]|부터)?\s*(?:만\s*)?([0-9]{1,2})\s*세\s*(?:이하|까지)', l) or re.search(r'만\s*([0-9]{1,2})\s*[~∼]\s*([0-9]{1,2})\s*세', l)
        if m: c.append({'k': 'age', 'min': int(m[1]), 'max': int(m[2])}); used.add(l); break
        n = re.search(r'만\s*([0-9]{1,2})\s*세\s*이상', l)
        if n: c.append({'k': 'age', 'min': int(n[1]), 'max': None}); used.add(l); break
    hl = next((l for l in lines if re.search('무주택', l)), None)
    if hl: c.append({'k': 'homeless', 'scope': '세대' if re.search(r'세대\s*(원|구성원)|세대원|세대\s*전원', hl) else '본인'}); used.add(hl)
    sl = next((l for l in lines if re.search(r'미혼|혼인\s*중이\s*아닌', l)), None)
    if sl and not re.search('신혼', ' '.join(lines)): c.append({'k': 'single'}); used.add(sl)
    rl = [l for l in lines if re.search(r'서울(?:특별)?시?\s*(?:에\s*)?(?:거주|주민등록)|서울시민', l)]
    if rl:
        tx = ' '.join(rl) + ' ' + ' '.join(lines)
        c.append({'k': 'region', 'work': bool(re.search('학교|직장|재학|재직|학업|취업', tx)), **({'cond': True} if re.search(r'예비서울시민|외\s*거주\s*시', ' '.join(lines)) else {})}); used.update(rl)
    car_l = [l for l in lines if re.search('자동차', l)]; car = ' '.join(x for x in [detail.get('car'), *car_l] if truthy(x))
    if car:
        v = first_money(car)
        if v: c.append({'k': 'car', 'max': v, **({'cond': True} if COND.search(car) else {})})
        used.update(car_l)
    as_l = [l for l in lines if re.search('자산', l)]; ast = ' '.join(x for x in [detail.get('asset'), *as_l] if truthy(x))
    if ast:
        by = {}
        for seg in re.split(r',\s+|[/·;]|\s(?=신혼|청년|\(예비\))|\((?=신혼|청년)', ast):
            v = first_money(seg)
            if not v: continue
            by.setdefault('youth' if re.search('청년', seg) else 'newlywed' if re.search('신혼', seg) else 'all', v)
        if by: c.append({'k': 'asset', **({'by': by} if by.get('youth') or by.get('newlywed') else {'max': by.get('all')}), **({'cond': True} if COND.search(ast) else {})})
        used.update(as_l)
    in_l = [l for l in lines if re.search('소득', l)]; inc = ' '.join(x for x in [detail.get('income'), *in_l] if truthy(x))
    if inc and re.search('소득', inc) and not re.search(r'소득\s*(?:기준|요건)\s*없음', re.sub(r'특별공급[^/]*', '', inc, count=1)):
        pcts = [p for p in (int(m) for m in re.findall(r'([0-9]{2,3})\s*%', inc)) if 30 <= p <= 200]; amt = {}
        for m in re.finditer(r'([0-9])\s*인\s*(?:가구)?[^0-9,]{0,14}?([0-9,]{7,})\s*원', inc):
            v = js_round(num(m[2].replace(',', '')) / 1e4); amt[m[1]] = js_max(amt.get(m[1]) or 0, v)
        c.append({'k': 'income', 'pct': max(pcts) if pcts else None, **({'amt': amt} if amt else {}), **({'cond': True} if COND.search(inc) or re.search('없음', inc) else {})}); used.update(in_l)
    for l in lines:
        if re.search(r'세\s*(이상|이하)', l) and not re.search('자녀', l): used.add(l)
    x = sum(1 for l in (detail.get('eligibility') or []) if l not in used)
    return {'c': c, 'x': x} if c else None

# ---------- 제목·본문의 역 이름과 거리 문구 ----------
_STN = None
def stations_of():
    global _STN
    if _STN is None: _STN = read_json(STATIONS_FILE, {}).get('stations') or {}
    return _STN
def near_from(title, text, stations=None):
    stations = stations_of() if stations is None else stations
    lines = [l for l in (js_str(text) if text else '').split('\n') if '역' in l]; info = [l for l in lines if re.search('출구|도보|거리', l)]
    found = []
    for line in [*info, js_str(title) if title else '', *(l for l in lines if l not in info)]:   # 출구·도보·거리가 적힌 본문 줄 → 제목 → 나머지 본문
        for m in re.finditer(r'([가-힣A-Za-z0-9]{1,12}역)\s*(\(\s*예정\s*\))?', line):
            n, pre = m[1], bool(m[2])
            if (not pre and n not in stations) or any(f['n'] == n for f in found): continue
            r = {'n': n, **({'pre': True} if pre else {})}
            ex = re.search(r'([0-9]{1,2})\s*번\s*출구', line); w = re.search(r'도보\s*(?:약\s*)?([0-9]{1,2})\s*분', line)
            d = re.search(r'(?:직선\s*)?거리\s*(?:약\s*)?([0-9,.]+)\s*(km|m)(?![A-Za-z0-9_])', line, re.I)
            if ex: r['exit'] = ex[1]
            if w: r['w'] = int(w[1])
            if d: r['m'] = js_round(num(d[1].replace(',', '')) * (1000 if d[2].lower() == 'km' else 1))
            found.append(r)
    if not found: return None
    main = next((f for f in found if not f.get('pre')), found[0]); alt = next((f for f in found if f.get('pre') and f is not main), None)   # 운행 중인 역이 먼저 · 개통 예정 역은 덧붙임
    return {**main, **({'alt': alt['n']} if alt else {})}

# ---------- 주소 → 좌표 → 가까운 역 ----------
def _unparen(s):   # 괄호는 안쪽부터 반복해서 지움 (겹친 괄호 '(총신대입구(이수)역 1번 출구)' 가 반만 지워지던 것, 2026-12-11)
    while (t := re.sub(r'\([^()]*\)', '', s)) != s: s = t
    return s
def addr_from(text):
    l = next((m[1] for m in (re.search(rf'(?:주택\s*위치|소재지|위\s*치|주\s*소)\s*[:：]\s*({DOT}+)', x) for x in (js_str(text) if text else '').split('\n')) if m and m[1]), None)
    if not l: return None
    a = js_trim(re.sub(rf'\s+외\s*[0-9]+\s*필지{DOT}*', '', _unparen(l), count=1))
    return slice16(a, 80) if '서울' in a and len(a.encode('utf-16-le')) // 2 >= 8 else None
# 상세 주소 → 구 ('서울특별시 강서구 마곡동로…' → 강서구 · '서울특별시 6개 자치구' → '') — 지역이 '서울' 뿐인 공고(SH 게시판)를 지도·구 필터에 (2026-12-11)
# ponytail: SH 본사 주소(개포로 621, 보증금지원형처럼 집 위치가 아닌 공고)만 막음 — 다른 기관 주소가 같은 식으로 들어오면 여기에 추가
def gu_from_addr(a):
    a = js_str(a) if a else ''
    if re.search(r'개포로\s*621', a): return ''
    m = re.match(r'서울(?:특별시|시)?\s*([가-힣]{1,4}구)(?![가-힣])', a); return m[1] if m else ''
R = 6371000
def meters(a, b):
    rad = lambda x: x * math.pi / 180
    dlat, dlon = rad(b[0] - a[0]), rad(b[1] - a[1]); h = math.sin(dlat / 2) ** 2 + math.cos(rad(a[0])) * math.cos(rad(b[0])) * math.sin(dlon / 2) ** 2
    return js_round(2 * R * math.asin(math.sqrt(h)))
def walk(m): return max(1, js_round(m / 67 * 1.3))   # 도보 분 ≈ 직선거리 ÷ 67m/분 × 1.3 (약)
def nearest(pt, stations):
    best = None
    for n, p in stations.items():
        m = meters(pt, p)
        if not best or m < best['m']: best = {'n': n, 'm': m}
    return best and {**best, 'w': walk(best['m'])}
UA = {'User-Agent': 'cheongyak-check (https://github.com/DioneLee/cheongyak-check)'}
def nominatim(url):   # 404 같은 HTTP 오류는 응답으로 (Node fetch 와 같게 '못 찾음') · 연결 실패만 예외
    r = net.fetch(url, headers=UA, timeout=20); return r.status, (r.json() if r.ok else None)
# OSM Nominatim · 1초에 1번 · 번지(건물)까지 찾은 결과만 씀 — 도로·동 수준만 찾으면 '정보 없음' · 실패는 7일 뒤 다시
def geocode(addr, cache, fetch=nominatim, now=None):
    now = time.time() * 1000 if now is None else now; c = cache.get(addr)
    if c and c.get('ll'): return c['ll']
    if c and c.get('fail') and now - date_ms(c['fail']) < 7 * 864e5: return None
    why = '못 찾음'; time.sleep(float(os.environ.get('GEO_GAP_MS') or 1100) / 1000)
    try:
        st, j = fetch(f"https://nominatim.openstreetmap.org/search?{urlencode({'q': addr, 'format': 'json', 'limit': '1', 'countrycodes': 'kr', 'addressdetails': '1'})}")
        x = (j if 200 <= st < 300 else [])[0] if (j if 200 <= st < 300 else []) else None
        if x and ((x.get('address') or {}).get('house_number') or x.get('class') == 'building' or x.get('addresstype') in ('building', 'house')):
            cache[addr] = {'ll': [js_round(num(x.get('lat')) * 1e5) / 1e5, js_round(num(x.get('lon')) * 1e5) / 1e5]}; return cache[addr]['ll']
        if x: why = f"{x.get('addresstype') or x.get('type') or x.get('class')} 수준만 찾음"
    except Exception: why = '연결 실패'
    cache[addr] = {'fail': datetime.fromtimestamp(now / 1000, timezone.utc).strftime('%Y-%m-%d'), 'why': why}; return None

def dump(f, obj): Path(f).write_bytes((js_json(obj, 1) + '\n').encode('utf-8'))

# ---------- 모두 붙이기 + 구독 캘린더 ----------
def enrich(items, dir=DETAIL_DIR, geo_file=GEO_FILE, stations_file=STATIONS_FILE, fetch=nominatim, log=print, danji=None):   # danji: feed/danji.json 내용 (공고의 danji 칸 → 단지 좌표·역 이름, docs/design/역_정보.md)
    dir = Path(dir); geo = read_json(geo_file, {}); stations = read_json(stations_file, {}).get('stations') or {}
    geo_new = geo_fail = 0; used_addr = set(); seq_file = dir / '_seq.json'; seq_all = read_json(seq_file, {})
    def st_key(n):   # 역 목록 이름 ('총신대입구(이수)역' → 총신대입구역)
        b = re.sub(r'\([^()]*\)', '', js_str(n)); return n if n in stations else b if b in stations else None
    djs = {x.get('id'): x for x in [*((danji or {}).get('danji') or []), *((danji or {}).get('other') or [])]}
    for it in items:
        f = dir / f"{it['id']}.json"; d = read_json(f, None) if truthy(it.get('detail')) else None
        it['ev'] = events_for(it, d); it.pop('sch', None); it['cr'] = crits_of(d); it['ty'] = types_of(d)
        ra = (d or {}).get('readAt') or ''; it['lm'] = ra if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}', js_str(ra)) else ''
        # 역: 본문에 거리가 있으면 그 값 → 없으면 번지까지 찾은 좌표의 직선거리(본문 역이 있으면 그 역까지) → 그것도 없으면 역 이름만
        dj = djs.get(it['danji']) if it.get('danji') else None   # 연결된 단지 (단지 표)
        near = (d or {}).get('near') or near_from(it.get('title'), '') or ({'n': dj['station']} if dj and dj.get('station') else None); addr = (d or {}).get('addr') or None; ll = None
        if addr: used_addr.add(addr)
        if it.get('region') == '서울' and gu_from_addr(addr): it['region'] = f"서울 {gu_from_addr(addr)}"   # 지역이 '서울' 뿐이면 상세 주소의 구
        if addr and stations:
            had = bool(geo.get(addr)); ll = geocode(addr, geo, fetch)
            if not had:
                if ll: geo_new += 1
                else: geo_fail += 1
        elif not addr and dj and isinstance(dj.get('ll'), list) and stations: ll = dj['ll']   # 상세 주소가 없으면 단지 표 좌표
        tag = {**({'pre': True} if near.get('pre') else {}), **({'exit': near['exit']} if near.get('exit') else {}), **({'alt': near['alt']} if near.get('alt') else {})} if near else {}
        if near and (near.get('w') or near.get('m')):
            it['st'] = {'n': near['n'], 'm': near.get('m'), 'w': near['w'] if near.get('w') is not None else walk(near['m']), 'src': 'text', **tag}
        elif ll and near and not st_key(near.get('n')): it['st'] = {'n': near['n'], 'm': None, 'w': None, 'src': 'name', **tag}   # 아는 역이 역 목록에 없음 → 이름만 (신림선 등)
        elif ll:
            to = {'n': near['n'], 'm': meters(ll, stations[st_key(near['n'])])} if near and st_key(near.get('n')) else nearest(ll, stations)
            it['st'] = {'n': to['n'], 'm': to['m'], 'w': walk(to['m']), 'src': 'geo', **(tag if near and near.get('n') == to['n'] else {})}
        else: it['st'] = {'n': near['n'], 'm': None, 'w': None, 'src': 'name', **tag} if near else None
        # SEQUENCE: 일정(종류별 번호)마다 날짜·시각이 바뀌면 +1 — 상세 파일 seq 에(없으면 _seq.json)
        box = d.setdefault('seq', {}) if d is not None else seq_all.setdefault(it['id'], {}); cnt = {}; changed = False
        for e in it['ev']:
            i = cnt[e['k']] = cnt.get(e['k'], -1) + 1; key = f"{e['k']}{f'-{i}' if i else ''}"; sig = f"{e['d']}|{e.get('e') or ''}|{e.get('t') or ''}"; p = box.get(key)
            if not p: box[key] = {'n': 0, 's': sig}; changed = True
            elif p['s'] != sig: box[key] = {'n': p['n'] + 1, 's': sig}; changed = True
            if box[key]['n']: e['q'] = box[key]['n']
        if d is not None and changed: dump(f, d); it['dv'] = hashlib.sha1(f.read_bytes()).hexdigest()[:10]   # 상세가 바뀌었으니 dv 도 다시
    ids = {i['id'] for i in items}
    for k in [k for k in seq_all if k not in ids]: del seq_all[k]
    dump(seq_file, seq_all)
    for a in [a for a in geo if a not in used_addr]: del geo[a]   # 지금 목록에 없는 주소는 지움
    dump(geo_file, geo)
    st = [i.get('st') for i in items]
    log(f"꾸미기 · 일정 {sum(1 for i in items if i['ev'])}건 · 자격 기준 {sum(1 for i in items if i['cr'])}건 · 주택형 {sum(1 for i in items if i['ty'])}건 · 역 {sum(1 for s in st if s)}건 "
        f"(본문 거리 {sum(1 for s in st if s and s['src'] == 'text')} · 좌표 직선거리 {sum(1 for s in st if s and s['src'] == 'geo')} · 역 이름만 {sum(1 for s in st if s and s['src'] == 'name')}) · 새 좌표 {geo_new} · 좌표 실패 {geo_fail}")
    return items

def write_calendar(items, file=CAL_FILE, now=None):   # 구독용: 청약 기간·발표 · DTSTAMP = 파일을 만든 시각(UTC) · DTSTAMP 말고 바뀐 게 없으면 다시 쓰지 않음
    now = now or datetime.now(timezone.utc); today = (now + timedelta(hours=9)).strftime('%Y-%m-%d')
    stamp = now.strftime('%Y%m%dT%H%M%SZ')
    live = [i for i in items if not truthy(i.get('closed')) and not (truthy(i.get('to')) and not truthy(i.get('startOnly')) and i['to'] < today)]   # '마감되었습니다' 표시한 단지 직접 공고는 뺌
    body = FT.ics([{'id': i['id'], 'lm': i.get('lm'), 'name': FT.cal_name(i.get('title'), truthy(i.get('direct'))), 'url': i.get('url'), 'ev': i.get('ev')} for i in live],
                  cal='청약 체크 · 서울 진행중 공고', kinds=['start', 'end', 'announce'], refresh='PT3H', dtstamp=lambda n, e: stamp)
    try: prev = Path(file).read_bytes().decode('utf-8')
    except OSError: prev = ''
    strip = lambda x: re.sub(r'^DTSTAMP:[^\r\n  ]*', '', x, flags=re.M)
    if strip(prev) == strip(body): return False
    Path(file).write_bytes(body.encode('utf-8')); return True
