# 매시간 점검 도우미 (docs/work/점검_절차.md) — 원문과 맞춰 볼 공고 고르기 · 결과 기록 · 쓸 보고서 알려 주기. 인터넷 안 씀
#   python scripts/audit.py                          → 할 일 (없으면 '할 일 없음')
#   python scripts/audit.py mark <공고 id> <이상없음|수정|확인필요|원문못엶> "한 줄 설명"
#   python scripts/audit.py map                      → 올리려는 변경에 지도 검사(map_check.py)가 필요한지 (origin/main 과 비교)
import hashlib, json, re, subprocess, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / 'docs/work/보고서'; KINDS = ('이상없음', '수정', '확인필요', '원문못엶')   # 원문못엶 = 접속 문제 → 6시간 뒤 다시

def load(p, d):
    try: return json.loads(Path(p).read_text('utf-8'))
    except (OSError, ValueError): return d
def sig(i, root=ROOT):   # 원문이나 판정에 쓰는 값이 바뀌면 다시 점검
    src = load(root / f"feed/detail/{i['id']}.json", {}).get('src')
    return hashlib.sha1(json.dumps([i.get(k) for k in ('title', 'url', 'from', 'to', 'startOnly', 'rk', 'cr')] + [src], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
def todo(items, checked, today, root=ROOT, now=None):   # 마감 안 된 서울 공고 중 새것·바뀐 것 · 마감 가까운 순
    cut = ((now or datetime.now(timezone(timedelta(hours=9)))) - timedelta(hours=6)).strftime('%Y-%m-%d %H:%M')
    again = lambda c: c.get('r') == '원문못엶' and c['at'] <= cut
    live = [i for i in items if i['region'].startswith('서울') and not i.get('closed') and not (i.get('to') and not i.get('startOnly') and i['to'] < today)]
    return sorted((i for i in live if checked.get(i['id'], {}).get('sig') != sig(i, root) or again(checked[i['id']])), key=lambda i: (i.get('to') or '9999', i['id']))
def reports(now, out=OUT, start=None):   # 밤 11시부터 그날 것 · 놓친 어제 것 · 주간은 일요일 밤 11시부터(놓치면 다음 날들에)
    late, d = now.hour >= 23, now.date(); need = []
    for x in [d - timedelta(1)] + [d] * late:
        if (not start or x >= start) and not (out / f'일일/{x}.md').exists(): need.append(f'일일/{x}.md')
    sun = d if d.isoweekday() == 7 and late else d - timedelta(d.isoweekday())
    y, w, _ = sun.isocalendar()
    if (not start or sun >= start) and not (out / f'주간/{y}-W{w:02d}.md').exists(): need.append(f'주간/{y}-W{w:02d}.md')
    return need

# 지도 검사를 건너뛰어도 되는 변경인지 (2026-12-31 사용자: 클라우드는 지도 접속이 막혀 있음) · 아래 목록에 있는 것만 건너뜀, 모르는 파일과 이 파일은 늘 필요
SAFE = re.compile(r'^(lib/points\.js|sw\.js|_headers|docs/.*|scripts/verify/(?!map_check\.py).*|scripts/(detail|enrich|feed)\.(py|mjs))$')
def map_lines(html):   # index.html 에서 지도와 얽힌 줄 번호: 스크립트 앞(CSS·HTML) · '지도로 보기' 구역 · 목록을 그리는 함수
    L, bad, on, fn = html.replace('\r\n', '\n').split('\n'), set(), True, False
    if not any(l.startswith('// ---------- 지도로 보기') for l in L): return set(range(1, len(L) + 1))   # 구역 이름이 바뀌었으면 전부 필요
    for n, l in enumerate(L, 1):
        if l.startswith('// ----------'): on = '지도로 보기' in l
        if re.match(r'(async )?function (renderFeed|renderDanjiList|setView)\b', l): fn = True
        if on or fn or re.search(r'지도|GU_XY|maps?\b|Map\(', l): bad.add(n)
        if fn and l.startswith('}'): fn = False
    return bad
def map_reasons(files, old, new, diff):   # files: 바뀐 파일 이름 · old/new: index.html 앞뒤 글 · diff: git diff -U0 (index.html)
    why = [f for f in files if f != 'index.html' and not SAFE.match(f)]
    if 'index.html' not in files: return why
    a, b, o, n = map_lines(old), map_lines(new), old.split('\n'), new.split('\n'); ver = lambda L, k: '?v=' in L[k - 1]   # 버전 줄은 늘 바뀜
    for m in re.finditer(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', diff, re.M):
        s, c, t, d = int(m[1]), int(m[2] or 1), int(m[3]), int(m[4] or 1)
        why += [f'index.html:{k}' for k in range(t, t + d) if k in b and not ver(n, k)] + [f'index.html(전):{k}' for k in range(s, s + c) if k in a and not ver(o, k)]
    return why

if __name__ == '__main__':
    if sys.argv[1:2] == ['map']:
        g = lambda *a: subprocess.run(['git', '-c', 'core.quotepath=false', *a], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=True).stdout
        fs = set(g('diff', '--name-only', 'origin/main').split('\n') + g('ls-files', '--others', '--exclude-standard').split('\n')) - {''}
        why = map_reasons(sorted(fs), g('show', 'origin/main:index.html'), (ROOT / 'index.html').read_text('utf-8'), g('diff', '-U0', 'origin/main', '--', 'index.html'))
        print(f"지도 검사 필요 · {', '.join(why[:8])}" if why else '지도 검사 생략 가능'); sys.exit()
    now = datetime.now(timezone(timedelta(hours=9))); f = OUT / 'checked.json'; st = load(f, {'start': str(now.date()), 'items': {}, 'log': []})
    items = load(ROOT / 'feed/notices.json', {}).get('items') or sys.exit('공고 피드를 읽지 못함')
    if sys.argv[1:2] == ['mark']:
        _, _, id_, kind, note = sys.argv; it = next((i for i in items if i['id'] == id_), None)
        if kind not in KINDS or not it: sys.exit(f'결과는 {KINDS} · 피드에 있는 공고 id 만')
        at = now.strftime('%Y-%m-%d %H:%M'); st['items'][id_] = {'sig': sig(it), 'at': at, 'r': kind}
        ids = {i['id'] for i in items}; st['items'] = {k: v for k, v in st['items'].items() if k in ids}
        cut = str(now.date() - timedelta(40)); st['log'] = [x for x in st['log'] if x['at'] >= cut] + [{'at': at, 'id': id_, 'title': it['title'], 'r': kind, 'note': note}]
        f.write_text(json.dumps(st, ensure_ascii=False, indent=1) + '\n', 'utf-8', newline='\n'); print('기록함', id_, kind); sys.exit()
    T, R = todo(items, st['items'], str(now.date())), reports(now, start=date.fromisoformat(st['start']))
    if not T and not R: print('할 일 없음'); sys.exit()
    for i in T: print(f"공고 {i['id']} · 마감 {i.get('to') or '?'} · {'다시' if i['id'] in st['items'] else '처음'} · {i['title']} · {i['url']}")
    for r in R: print('보고서', r)
