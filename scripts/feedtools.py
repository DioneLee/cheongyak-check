# lib/feed-tools.js 의 ics · calName 을 Python 으로 (enrich.py 의 구독 캘린더용) — 화면도 같은 JS 를 써서 두 판이 같은지 test_enrich 가 비교한다
# ics: 공고 일정 → iCalendar(RFC 5545) 글자 (Asia/Seoul · 마감 알림 2개 · 고정 UID · 75바이트 줄 접기 · CRLF)
import re
from datetime import datetime, timedelta, timezone
from jsfmt import js_str, js_trim

DOMAIN, TZ = 'dionelee.github.io', 'Asia/Seoul'
KIND = {'start': '청약 시작', 'end': '청약 마감', 'announce': '발표', 'docs': '서류 제출', 'contract': '계약'}

def esc(s): return re.sub(r'\r?\n', r'\\n', js_str(s).replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,'))
def fold(line):   # 75바이트(UTF-8)마다 CRLF + 공백 · 글자 중간에서 자르지 않는다
    if len(line.encode()) <= 75: return line
    out, cur, limit = [], '', 75
    for ch in line:
        if len((cur + ch).encode()) > limit: out.append(cur); cur = ch; limit = 74
        else: cur += ch
    out.append(cur); return '\r\n '.join(out)

def ymd(d): return d.replace('-', '')
def _iso(dt): return dt.strftime('%Y-%m-%dT%H:%M:%S.') + f'{dt.microsecond // 1000:03d}Z'
def _p(d, t='00:00', off=0):   # Date.parse(`${d}T${t}:00…`) — V8 처럼 31일까지는 다음 달로 넘김 (2026-02-31 → 3월 3일)
    y, m, dd = (int(x) for x in d.split('-')); h, mi = (int(x) for x in t.split(':'))
    return datetime(y, m, 1, h, mi, tzinfo=timezone(timedelta(hours=off))) + timedelta(days=dd - 1)
def add_days(d, n): return (_p(d) + timedelta(days=n)).strftime('%Y-%m-%d')
def at(d, t):   # '24:00' → 다음 날 00:00
    h, m = (int(x) for x in t.split(':'))
    return {'d': add_days(d, 1), 't': f'{h - 24:02d}:{m:02d}'} if h >= 24 else {'d': d, 't': f'{h:02d}:{m:02d}'}
def local(d, t): return f"{ymd(d)}T{t.replace(':', '', 1)}00"
def utc_of(d, t, minus=0): return re.sub(r'[-:]', '', _iso((_p(d, t, 9) - timedelta(minutes=minus)).astimezone(timezone.utc)))[:15] + 'Z'
def shift(d, t, mins): x = _iso(_p(d, t) + timedelta(minutes=mins)); return {'d': x[:10], 't': x[11:16]}   # 서울 시각 그대로 분만 더함
def stamp(): return re.sub(r'\.[0-9]+', '', re.sub(r'[-:]', '', _iso(datetime.now(timezone.utc))))

def _md(d): return f'{int(d[5:7])}/{int(d[8:10])}'
# ev: { k: start|end|announce|docs|contract, l: 원래 이름, d: 'YYYY-MM-DD', e?: 끝 날짜(여러 날), t?: 'HH:MM' }
def event_lines(n, ev, i, dtstamp=None):
    name = n.get('name') or n.get('title') or '공고'
    kind = '청약 기간' if ev.get('from') else ev['l'] if ev.get('k') == 'announce' and ev.get('l') else KIND.get(ev.get('k')) or ev.get('l') or '일정'
    if ev.get('r'): kind = f"{ev['r']} {kind}"   # 순위별 접수
    uid = f"{js_str(n.get('id'))}-{ev.get('k')}{f'-{i}' if i else ''}@{DOMAIN}"
    links = '\n'.join(x for x in [n.get('url') and f"공고 원문: {n['url']}", n.get('apply') and f"신청: {n['apply']}"] if x)
    q = ev.get('q'); L = ['BEGIN:VEVENT', f'UID:{uid}', f'DTSTAMP:{dtstamp or stamp()}', f"SEQUENCE:{q if isinstance(q, int) and not isinstance(q, bool) else 0}"]
    lm = n.get('lm') or ''
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}', lm): L.append(f'LAST-MODIFIED:{utc_of(lm[:10], lm[11:])}')
    if ev.get('from'): L += [f"DTSTART;VALUE=DATE:{ymd(ev['from'])}", f"DTEND;VALUE=DATE:{ymd(add_days(ev['d'], 1))}"]
    elif ev.get('t'):
        s = at(ev['d'], ev['t'])
        if ev.get('k') == 'end': b = shift(s['d'], s['t'], -60); L += [f"DTSTART;TZID={TZ}:{local(b['d'], b['t'])}", f"DTEND;TZID={TZ}:{local(s['d'], s['t'])}"]
        else: e = shift(s['d'], s['t'], 60); L += [f"DTSTART;TZID={TZ}:{local(s['d'], s['t'])}", f"DTEND;TZID={TZ}:{local(e['d'], e['t'])}"]
    else: L += [f"DTSTART;VALUE=DATE:{ymd(ev['d'])}", f"DTEND;VALUE=DATE:{ymd(add_days(ev.get('e') or ev['d'], 1))}"]
    suf = f" ({_md(ev['d'])}{' ' + ev['t'] if ev.get('t') else ''} 마감)" if ev.get('from') else f" ({ev['t']}까지)" if ev.get('k') == 'end' and ev.get('t') else ''
    L.append(f"SUMMARY:{esc(f'[청약] {name} · {kind}{suf}')}")
    if links or ev.get('l'): L.append(f"DESCRIPTION:{esc(chr(10).join(x for x in [ev.get('l') and f'일정: {ev['l']}', links] if x))}")
    if n.get('url'): L.append(f"URL:{n['url']}")
    if ev.get('k') == 'end':   # 알림 2개: 하루 전 오전 9시 · 마감 3시간 전 (시각이 없으면 그날 24:00 마감으로 봄)
        due = at(ev['d'], ev['t']) if ev.get('t') else {'d': add_days(ev['d'], 1), 't': '00:00'}
        before = add_days(due['d'] if ev.get('t') else ev['d'], -1)
        for trig, what in [(utc_of(before, '09:00'), '내일 청약 마감'), (utc_of(due['d'], due['t'], 180), '3시간 뒤 청약 마감')]:
            L += ['BEGIN:VALARM', 'ACTION:DISPLAY', f"DESCRIPTION:{esc(f'{what} · {name}')}", f'TRIGGER;VALUE=DATE-TIME:{trig}', 'END:VALARM']
    L.append('END:VEVENT'); return L

# 캘린더 제목용 짧은 이름 (사이트 shortTitle 과 같은 규칙) · 단지 직접 공고는 앞의 [단지 이름]을 남김
def cal_name(title, direct=False):
    t = js_str(title)
    s = re.sub(r'^\s*(\[[^\]]*\]\s*)+', '', t)
    s = re.sub(r"\s*\((?:운영기관|모집공고일|공고일|[0-9]{4}|'?[0-9]{2}\.)[^)]*\)", '', s)
    s = js_trim(re.sub(r'\s*(입주자\s*)?(최초|추가|예비|잔여)?\s*(입주자\s*)?모집\s*공고문?.*$', '', s, flags=re.S)) or t
    m = re.match(r'^\s*\[([^\]]+)\]', t) if direct else None; b = js_trim(m[1]) if m else ''
    return f'{b} {s}' if b and b not in s else s

# 청약 시작·마감이 둘 다 있으면 한 일정(청약 기간)으로: UID 는 마감 것을 이어 쓰고 SEQUENCE 는 예전 시작·마감 것보다 크게
def merge(evs):
    for r in dict.fromkeys(e.get('r') for e in evs if e.get('k') == 'end'): evs = _merge1(evs, r)   # 순위별 접수면 순위마다
    return evs
def _merge1(evs, r):
    s = next((e for e in evs if e.get('k') == 'start' and e.get('r') == r), None); e = next((x for x in evs if x.get('k') == 'end' and x.get('r') == r), None)
    if not s or not e or s['d'] >= e['d']: return evs
    return [({**e, 'from': s['d'], 'l': f"청약 {s['d']} ~ {e['d']}{' ' + e['t'] if e.get('t') else ''}", 'q': (e.get('q') or 0) + (s.get('q') or 0) + 1} if x is e else x) for x in evs if x is not s]

def ics(notices, cal='청약 체크', kinds=None, dtstamp=None, refresh=None):
    L = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//cheongyak-check//KO', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', f'X-WR-CALNAME:{esc(cal)}', f'X-WR-TIMEZONE:{TZ}']
    if refresh: L += [f'REFRESH-INTERVAL;VALUE=DURATION:{refresh}', f'X-PUBLISHED-TTL:{refresh}']
    L += ['BEGIN:VTIMEZONE', f'TZID:{TZ}', 'BEGIN:STANDARD', 'DTSTART:19700101T000000', 'TZOFFSETFROM:+0900', 'TZOFFSETTO:+0900', 'TZNAME:KST', 'END:STANDARD', 'END:VTIMEZONE']
    for n in notices:
        seen = {}
        for ev in merge([x for x in (n.get('ev') or []) if not kinds or x.get('k') in kinds]):
            i = seen[ev.get('k')] = seen.get(ev.get('k'), -1) + 1
            L += event_lines(n, ev, i, dtstamp(n, ev) if dtstamp else None)
    L.append('END:VCALENDAR')
    return '\r\n'.join(fold(x) for x in L) + '\r\n'
