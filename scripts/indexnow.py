# IndexNow 알림 (indexnow.mjs 를 Python 으로 옮김 · 2026-12-11, docs/design/IndexNow.md)
# 사용: python scripts/indexnow.py <목록 파일>   목록 = `git diff --cached --name-status -- n` 출력 (A/M/D <tab> n/아이디.html)
# - 키는 Variables INDEXNOW_KEY · 저장소 루트의 {키}.txt 와 같을 때만 보냄
# - 사이트에 키 파일과 첫 새 주소가 200 이 될 때까지 15초 간격 · 최대 5분 기다린 뒤 보냄 (지운 페이지는 확인 대상 아님)
# - 실패해도 예외로 끝내지 않음 · 응답 코드만 로그
import json, os, re, sys, time, urllib.request, urllib.error
from pathlib import Path
from urllib.parse import urlparse

SITE = 'https://seoul-cheongyak-check.pages.dev/'
ENDPOINTS = ['https://api.indexnow.org/indexnow', 'https://searchadvisor.naver.com/indexnow']
MAX = 100

# 목록 줄 → 홈은 끝 슬래시 없이(네이버가 '…pages.dev/' 를 422 로 거절, 2026-12-03) · {urls: 알릴 주소(최대 100), probe: 200 확인할 주소} · 바뀐 공고 페이지가 없으면 None
def plan(text):
    rows = [r for r in (l.split() for l in text.split('\n'))
            if len(r) >= 2 and re.fullmatch(r'[AMD]', r[0]) and re.fullmatch(r'n/[^/]+\.html', r[1]) and r[1] != 'n/index.html']
    if not rows: return None
    url = lambda p: SITE + p[:-5]
    live = [r for r in rows if r[0] != 'D']; first = next((r for r in live if r[0] == 'A'), live[0] if live else None)
    urls = list(dict.fromkeys([SITE[:-1], SITE + 'n/', *(url(r[1]) for r in rows)]))[:MAX]
    return {'urls': urls, 'probe': url(first[1]) if first else None}

def http(url, body=None):   # → 상태 번호 · 연결 실패는 예외
    req = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None,
                                 {'User-Agent': 'node', **({'Content-Type': 'application/json; charset=utf-8'} if body is not None else {'Cache-Control': 'no-store'})})   # User-Agent: Node fetch 와 같은 값 (urllib 기본값은 Cloudflare 가 403 → 사이트 반영 확인이 늘 실패, 2026-12-11)
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return r.status
    except urllib.error.HTTPError as e: return e.code

def run(list_text, key, key_file, fetch=http, sleep=time.sleep, log=print, tries=20):
    p = plan(list_text or '')
    if not p: return log('IndexNow: 바뀐 공고 페이지 없음 → 안 보냄')
    if not re.fullmatch(r'[a-zA-Z0-9-]{8,128}', key or '') or (key_file or '').strip() != key: return log('IndexNow: 키 없음 또는 키 파일과 다름 → 안 보냄')
    key_url = f'{SITE}{key}.txt'; need = [u for u in (key_url, p['probe']) if u]
    def ok(u):
        try: return fetch(f'{u}?indexnow={int(time.time() * 1000)}') == 200
        except Exception: return False
    n = 1
    while not all([ok(u) for u in need]):
        if n >= tries: return log(f'IndexNow: {tries * 15}초 안에 사이트 반영 안 됨 → 건너뜀')
        sleep(15); n += 1
    body = {'host': urlparse(SITE).netloc, 'key': key, 'keyLocation': key_url, 'urlList': p['urls']}
    for e in ENDPOINTS:
        try: log(f"IndexNow: {urlparse(e).netloc} → {fetch(e, body)} (주소 {len(p['urls'])}개)")
        except Exception as err: log(f'IndexNow: {urlparse(e).netloc} → 실패 {type(err).__name__}')

if __name__ == '__main__':
    try:
        key = (os.environ.get('INDEXNOW_KEY') or '').strip(); root = Path(__file__).resolve().parent.parent
        kf = root / f'{key}.txt' if re.fullmatch(r'[a-zA-Z0-9-]{8,128}', key) else None
        lf = Path(sys.argv[1]) if len(sys.argv) > 1 else None
        run(lf.read_text('utf-8') if lf and lf.exists() else '', key, kf.read_text('utf-8') if kf and kf.exists() else '')
    except Exception as e: print(f'IndexNow: 오류 {type(e).__name__}')   # 피드는 멈추지 않음
