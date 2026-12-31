# Python 판 비교만 (feed.yml 맨 끝 · 5분 제한 · 실패해도 피드는 그대로): python3 scripts/verify/compare_live.py 녹화.jsonl feed/notices.json 실행전_danji.json
# Node 판이 실제로 받은 응답(scripts/verify/record.mjs 녹화)을 Python 판 출처 읽기에 그대로 돌려주고, 녹화 시작 시각으로 시계를 고정해
# Python 의 출처 읽기 → 단지 연결 → 합치기 결과를 Node 가 쓴 feed/notices.json 의 출처 칸·순서와 비교한다.
# 새 요청은 보내지 않는다: 녹화에 없는 요청은 그 자리에서 NetError('녹화 없음') (실제 접속 안 함 · test_feed.py 가 확인) · 파일도 쓰지 않는다.
# 로그(::warning:: 포함)에는 요청 주소를 찍지 않는다 — 호스트·경로만 · 키 모양은 모두 *** (공개 저장소라 Actions 로그가 공개됨)
# 상세·enrich·단지 갱신은 출처 칸을 바꾸지 않아 여기서 비교하지 않는다 — 예외: enrich 의 '지역이 서울 뿐이면 상세 주소의 구'는 Node 가 쓴 상세 파일로 Python 쪽에도 적용해 맞춘다 (scripts/verify/test_*.py 가 저장소 데이터로 따로 비교).
import json, os, re, sys
from pathlib import Path
from urllib.parse import urlencode, urlsplit, quote, quote_plus
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # 이 파일 기준 scripts/ (호출한 폴더 기준 아님)
import net, feed as F
from enrich import gu_from_addr
from sources import elyes
FIELDS = ['id', 'org', 'title', 'region', 'kind', 'posted', 'from', 'to', 'url', 'time', 'startOnly', 'direct', 'closed', 'danji']
KEY_Q = re.compile(r'''([?&](?:service_?key|key)=)[^&\s"'<>]*''', re.I)

def mask(s):   # record.mjs 의 mask 와 같은 규칙
    raw = (os.environ.get('DATA_GO_KR_KEY') or '').strip(); forms = set()
    for k in (raw, F.data_key()):
        if k: forms |= {k, quote(k, safe="-_.!~*'()"), quote(k, safe=";,/?:@&=+$-_.!~*'()#"), quote_plus(k, safe='*')}   # encodeURIComponent · encodeURI · URLSearchParams
    forms |= {part for k in (raw, F.data_key()) for part in re.split(r'[^A-Za-z0-9]+', k) if len(part) >= 6}   # 일부만 인코딩된 모양도 키 조각은 못 남게
    for k in sorted((k for k in forms if len(k) >= 6), key=len, reverse=True): s = s.replace(k, '***')
    return KEY_Q.sub(r'\1***', s)
def where(url): u = urlsplit(url); return f'{u.hostname}{u.path}'   # 로그용: 호스트·경로만

def replay(recs, missing):
    q = {}
    for r in recs: q.setdefault(f"{r['m']} {r['u']} {r['b']}", []).append(r)
    def fetch(url, method='GET', data=None, headers=None, timeout=60):
        body = urlencode(data) if isinstance(data, dict) else data.decode() if isinstance(data, bytes) else data or ''
        lst = q.get(f'{method} {mask(url)} {mask(body)}')
        if not lst: missing.append(f'{method} {where(url)}'); raise net.NetError('녹화 없음')
        r = lst.pop(0) if len(lst) > 1 else lst[0]   # 같은 요청이 여러 번이면 녹화 순서대로 · 마지막 것은 계속
        if 'err' in r: raise net.NetError(r['err'])
        return net.Resp(r['s'], url, r['t'].encode('utf-8'))
    return fetch

def main(rec_file, notices_file, danji_file):
    lines = [json.loads(l) for l in Path(rec_file).read_text('utf-8').splitlines() if l.strip()]
    start, recs, missing = lines[0]['start'], lines[1:], []
    net.fetch = replay(recs, missing); net.GAP_MS = 0; F.now_ms = lambda: start
    raw, bad = F.read_sources([('LH', F.fetch_lh), ('마이홈', F.fetch_myhome), ('SH', F.fetch_sh), ('청년안심주택', F.fetch_youth), (elyes.SOURCE['label'], lambda: elyes.fetch_list(log=lambda s: None))])
    try: dj = json.loads(Path(danji_file).read_text('utf-8'))
    except (OSError, ValueError): dj = None
    F.tag_danji(raw, dj); raw += [dict(i) for i in F.HUG]
    F.fill_due(raw, Path(notices_file).parent / 'detail')   # 날짜 없는 공고: Node 가 읽은 상세 파일로 같게
    py = [{k: i[k] for k in FIELDS} for i in F.build_feed(raw)['items']]
    nitems = json.loads(Path(notices_file).read_text('utf-8'))['items']; nd = {i['id']: i.get('detail') for i in nitems}; det = Path(notices_file).parent / 'detail'
    for i in py:   # enrich 가 바꾸는 출처 칸 하나: 지역이 '서울' 뿐이면 상세 주소의 구 (2026-12-11) → Node 가 쓴 상세 파일로 같게 맞춰 비교
        if i['region'] == '서울' and nd.get(i['id']):
            try: g = gu_from_addr(json.loads((det / f"{i['id']}.json").read_text('utf-8')).get('addr'))
            except (OSError, ValueError): g = ''
            if g: i['region'] = f'서울 {g}'
    node = [{k: i.get(k) for k in FIELDS} for i in nitems]
    diffs = []
    pi, ni = {i['id']: i for i in py}, {i['id']: i for i in node}
    for id_ in ni.keys() - pi.keys(): diffs.append(f'{id_}: Node 에만 있음')
    for id_ in pi.keys() - ni.keys(): diffs.append(f'{id_}: Python 에만 있음')
    for id_ in ni.keys() & pi.keys():
        for k in FIELDS:
            if ni[id_][k] != pi[id_][k]: diffs.append(f'{id_}.{k}: Node {json.dumps(ni[id_][k], ensure_ascii=False)} · Python {json.dumps(pi[id_][k], ensure_ascii=False)}')
    if not diffs and [i['id'] for i in py] != [i['id'] for i in node]: diffs.append('공고 순서가 다름')
    for b in bad: print(mask('출처 실패 (Python 재생) · ' + b))
    for m in sorted(set(missing))[:5]: print('녹화에 없는 요청 ·', m)
    if diffs:
        for d in sorted(diffs)[:30]: print(mask(f'::warning title=Python 판 비교::{d}'))
        print(f'Python 판 비교 · 다름 {len(diffs)}건 (공고 Node {len(node)} · Python {len(py)})'); return 1
    print(f'Python 판 비교 · 일치 (공고 {len(node)}건 · 출처 칸 {len(FIELDS)}개 · 녹화 응답 {len(recs)}개)'); return 0

if __name__ == '__main__': sys.exit(main(*sys.argv[1:4]))
