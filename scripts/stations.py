# 역 목록 feed/stations.json 다시 만들기 (OpenStreetMap Overpass · 요청 1번 · 손으로 가끔): python scripts/stations.py [--write]
# 서울 일대 railway=station 중 지하철·경전철·철도역 (11/08 판은 지하철만이라 신림선·우이신설선·경의중앙선 일부가 빠졌음, 2026-12-11)
# 이미 있는 역은 좌표를 그대로 두고 새 역만 더함 (같은 이름 다른 노선을 평균하면 신촌처럼 350m 흐려짐 · 못 찾은 역도 남김) · 새 역의 같은 이름 여러 점은 평균
# 이름 끝에 '역' · 괄호 이름('총신대입구(이수)')은 괄호 뺀 이름도 · 개통 예정(construction 등)은 뺌 · --write 없으면 차이만 보여줌 · --from 파일: 받아 둔 응답으로
import json, math, re, sys, urllib.parse, urllib.request
from pathlib import Path
OUT = Path(__file__).resolve().parent.parent / 'feed/stations.json'
BBOX = (37.40, 126.73, 37.72, 127.20)   # 남·서·북·동 (11/08 판과 같은 범위)
Q = f'[out:json][timeout:90];node["railway"="station"]({",".join(map(str, BBOX))});out;'

ENDPOINTS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter']   # 앞이 붐비면(502·504) 다음 서버
def fetch():
    for i, u in enumerate(ENDPOINTS):
        try:
            req = urllib.request.Request(u, urllib.parse.urlencode({'data': Q}).encode(), {'User-Agent': 'cheongyak-check stations (manual)'})
            with urllib.request.urlopen(req, timeout=120) as r: return json.loads(r.read())['elements']
        except OSError as e:
            if i == len(ENDPOINTS) - 1: raise
            print(f'{urllib.parse.urlsplit(u).hostname}: {e} → 다음 서버')

def build(elements):
    pts = {}
    for e in elements:
        t = e.get('tags') or {}
        if ('station' in t and not {'subway', 'light_rail', 'train'} & set(t['station'].split(';'))) or any(k in t for k in ('construction', 'proposed', 'disused', 'abandoned')): continue
        n = (t.get('name:ko') or t.get('name') or '').strip()
        if not n or not any('가' <= c <= '힣' for c in n): continue
        n = n if n.endswith('역') else n + '역'
        for m in dict.fromkeys([n, re.sub(r'\([^()]*\)', '', n)]): pts.setdefault(m, []).append((e['lat'], e['lon']))   # 'train;subway' 같은 여러 값도 받음
    return {n: [round(sum(p[0] for p in v) / len(v), 5), round(sum(p[1] for p in v) / len(v), 5)] for n, v in sorted(pts.items())}

def meters(a, b):
    r = math.radians; h = math.sin(r(b[0] - a[0]) / 2) ** 2 + math.cos(r(a[0])) * math.cos(r(b[0])) * math.sin(r(b[1] - a[1]) / 2) ** 2
    return round(2 * 6371000 * math.asin(math.sqrt(h)))

if __name__ == '__main__':
    old = json.loads(OUT.read_text('utf-8'))['stations']
    el = json.loads(Path(sys.argv[sys.argv.index('--from') + 1]).read_text('utf-8')) if '--from' in sys.argv else fetch()
    got = build(el); add, miss = sorted(got.keys() - old.keys()), sorted(old.keys() - got.keys())
    new = {**old, **{n: got[n] for n in add}}   # 있는 역은 그대로 · 새 역만
    print(f'역 {len(old)} → {len(new)} · 새로 {len(add)} · 이번에 못 찾았지만 남김 {len(miss)}: {", ".join(miss)}')
    print('새로:', ', '.join(add))
    if '--write' in sys.argv:
        OUT.write_bytes((json.dumps({'source': 'OpenStreetMap (ODbL) · Overpass 2026-12-11 · railway=station (지하철·경전철·철도) · 서울 일대', 'stations': new}, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))   # 11/08 판과 같은 한 줄 모양
        print('썼음:', OUT)
