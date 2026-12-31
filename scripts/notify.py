# 새 공고 텔레그램 알림 (notify.mjs 를 Python 으로 옮김 · 2026-12-11, docs/design/텔레그램_공유.md)
# - Secrets TELEGRAM_BOT_TOKEN · TELEGRAM_CHAT_ID 둘 다 있을 때만. 없으면 아무것도 안 하고 끝 (sent.json 도 안 만듦)
# - 보낸 기록 feed/sent.json { new: {id: 보낸날}, due: {id: 보낸날} } · 60일 지난 기록은 지움
# - 첫 실행(sent.json 없음)은 지금 공고를 '보낸 것'으로만 표시하고 보내지 않음 (한꺼번에 쏟아지지 않게)
# - 토큰이 든 주소·응답 본문은 로그에 안 남김 (상태 번호와 건수만)
import json, os, re, sys, urllib.request, urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SITE = 'https://seoul-cheongyak-check.pages.dev/'
ORG, MAX, KEEP = {'청년안심': '청년안심주택'}, 10, 60

def kst(): return datetime.now(timezone(timedelta(hours=9))).date().isoformat()
def days(a, b): return (date.fromisoformat(b) - date.fromisoformat(a)).days
def md(d): return d[5:].replace('-', '.', 1)

# 사이트 index.html phaseOf 와 같은 규칙
def phase(i, t):
    if i.get('closed') or (i.get('to') and not i.get('startOnly') and i['to'] < t): return 'done'
    return 'plan' if ((i.get('to') if i.get('startOnly') else i.get('from')) or '') > t else 'now'
def rank_due(i, t): return next((r['l'] for r in i.get('rk') or [] if r['to'] == t), '')   # 순위별 접수: 오늘 마감인 순위
def due_today(i, t): return not i.get('startOnly') and (i.get('to') == t or bool(rank_due(i, t))) and phase(i, t) != 'done'
def due_key(i, t): return f"{i['id']}@{t}" if i.get('rk') else i['id']   # 순위마다 한 번씩

def line(i, t):
    m = re.search(r'서울\S*\s+(\S+구)', i.get('region', '')); gu = m.group(1) if m else ''
    fr, to, so = i.get('from'), i.get('to'), i.get('startOnly')
    period = f'청약신청일 {md(to)}' if so else f'{md(fr)}~{md(to)}' if fr and to else f'~{md(to)}' if to else '일정은 공고 원문에서'
    if i.get('rk'): period = ' · '.join(f"{r['l']} {md(r['from'])}{'~' + md(r['to']) if r['to'] != r['from'] else ''}" for r in i['rk'])
    d = f'오늘 {rank_due(i, t)} 마감'.replace('  ', ' ') if due_today(i, t) else ''   # D-n 은 안 씀 (접수 날짜가 이미 있음 · 2026-12-15)
    kind = '·'.join(x for x in (gu, i.get('kind')) if x)
    src = '단지 직접' if i.get('direct') else ORG.get(i['org'], i['org'])
    return f"🏠 {i['title']} · {kind} · 접수 {period}{' ' + d if d else ''} · 출처 {src} · 판정하러 가기 → {SITE}#n/{i['id']}"
def due_line(i, t=''): return f"⏰ 오늘 {rank_due(i, t) + ' ' if rank_due(i, t) else ''}마감 · {i['title']} · 판정하러 가기 → {SITE}#n/{i['id']}"

def post_json(url, body):   # → 상태 번호 · 연결 실패는 예외
    req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json', 'User-Agent': 'node'})   # User-Agent: Node fetch 와 같은 값 (urllib 기본값은 막는 곳이 있음)
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return r.status
    except urllib.error.HTTPError as e: return e.code

# feed: notices.json 내용 · sent: sent.json 내용(없으면 None) → 새 sent (보내기 성공한 것만 기록)
def run(token, chat, feed, sent, today=None, post=post_json, log=print):
    today = today or kst()
    if not token or not chat: log('텔레그램 · Secrets 없음 → 건너뜀'); return None
    items, out = feed.get('items') or [], {'new': dict((sent or {}).get('new') or {}), 'due': dict((sent or {}).get('due') or {})}
    for k in ('new', 'due'):
        for id_, d in list(out[k].items()):
            if days(d, today) > KEEP: del out[k][id_]
    def mark(i):
        out['new'][i['id']] = today
        if due_today(i, today): out['due'][due_key(i, today)] = today
    if sent is None:
        for i in items: mark(i)
        log(f'텔레그램 · 첫 실행 → 공고 {len(items)}건 표시만 (안 보냄)'); return out
    def send(text):
        try: s = post(f'https://api.telegram.org/bot{token}/sendMessage', {'chat_id': chat, 'text': text})
        except Exception: log('텔레그램 · 보내기 실패 network'); return False
        if not 200 <= s < 300: log(f'텔레그램 · 보내기 실패 {s}')
        return 200 <= s < 300
    fresh = [i for i in items if not out['new'].get(i['id']) and phase(i, today) != 'done']
    dues = [i for i in items if due_today(i, today) and not out['due'].get(due_key(i, today))]
    n = 0
    if len(fresh) > MAX:   # 소스가 한동안 막혔다 풀리는 경우 등: 한 통으로 묶음
        c = lambda p: sum(phase(i, today) == p for i in fresh)
        if send(f"🏠 새 공고 {len(fresh)}건 (진행 중 {c('now')} · 접수 예정 {c('plan')}) · 판정하러 가기 → {SITE}#notices"):
            n += 1
            for i in fresh: mark(i)
    else:
        for i in fresh:
            if send(line(i, today)): n += 1; mark(i)   # 새 공고 글에 '오늘 마감'이 이미 들어감
    for i in dues:
        if not out['due'].get(due_key(i, today)) and send(due_line(i, today)): n += 1; out['due'][due_key(i, today)] = today
    log(f'텔레그램 · 새 공고 {len(fresh)} · 오늘 마감 {len(dues)} · 보냄 {n}통')
    return out

if __name__ == '__main__':
    root = Path(__file__).resolve().parent.parent
    FEED, SENT = root / 'feed/notices.json', root / 'feed/sent.json'
    out = run(os.environ.get('TELEGRAM_BOT_TOKEN'), os.environ.get('TELEGRAM_CHAT_ID'), json.loads(FEED.read_text('utf-8')),
              json.loads(SENT.read_text('utf-8')) if SENT.exists() else None)
    if out is not None: SENT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n', 'utf-8', newline='\n')
