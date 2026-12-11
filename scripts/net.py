# 게시판·운영사 사이트를 조심해서 읽는 공통 도우미 (net.mjs 를 Python 으로 옮김 · feed·danji·detail·sources 가 같이 써서 같은 사이트 간격·robots 기록을 공유)
# fetch 처럼 쓰는 작은 판: get(url, method, data, headers, timeout) → Resp(status, ok, url, body) · 연결 실패는 NetError(code)
import os, re, threading, time, urllib.request, urllib.error, socket, ssl
from urllib.parse import urlparse

GAP_MS = int(os.environ.get('SCRAPE_GAP_MS') or 3000)
_last, _robots, _locks, _locks_lock = {}, {}, {}, threading.Lock()
def _lock(h):   # 사이트별 잠금 (feed.py 가 출처를 스레드로 함께 읽음) · RLock: robots_ok 가 잠근 채 polite 를 부름
    with _locks_lock: return _locks.setdefault(h, threading.RLock())

class NetError(Exception):
    def __init__(s, code): super().__init__(code); s.code = code   # JS 의 e.cause.code / e.name 자리 (ECONNRESET · TimeoutError …)

class Resp:
    def __init__(s, status, url, body, headers=None): s.status, s.url, s.body, s.headers = status, url, body, headers or {}
    @property
    def ok(s): return 200 <= s.status < 300
    def text(s): return s.body.decode('utf-8', 'replace')
    def json(s):
        import json; return json.loads(s.text())

def fetch(url, method='GET', data=None, headers=None, timeout=60):
    if isinstance(data, dict):
        from urllib.parse import urlencode; data = urlencode(data)
    if isinstance(data, str): data = data.encode('utf-8')
    h = dict(headers or {})
    if not any(k.lower() == 'user-agent' for k in h): h['User-Agent'] = 'node'   # Node fetch 와 같은 값 (urllib 기본값 Python-urllib/… 은 Cloudflare 가 403 · 2026-12-11)
    if data is not None and method == 'POST' and not any(k.lower() == 'content-type' for k in h): h['Content-Type'] = 'application/x-www-form-urlencoded;charset=UTF-8'
    req = urllib.request.Request(url, data, h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return Resp(r.status, r.geturl(), r.read(), dict(r.headers))
    except urllib.error.HTTPError as e: return Resp(e.code, e.geturl() or url, e.read() or b'', dict(e.headers or {}))
    except (TimeoutError, socket.timeout): raise NetError('TimeoutError')
    except urllib.error.URLError as e:
        r = e.reason
        if isinstance(r, (TimeoutError, socket.timeout)): raise NetError('TimeoutError')
        if isinstance(r, socket.gaierror): raise NetError('ENOTFOUND')
        if isinstance(r, ConnectionRefusedError): raise NetError('ECONNREFUSED')
        if isinstance(r, ConnectionResetError): raise NetError('ECONNRESET')
        if isinstance(r, ssl.SSLError): raise NetError('ERR_TLS_CERT_ALTNAME_INVALID' if 'hostname' in str(r) else 'UNABLE_TO_VERIFY_LEAF_SIGNATURE')
        raise NetError('TypeError')
    except ConnectionResetError: raise NetError('ECONNRESET')
    except OSError: raise NetError('TypeError')

def polite(url, **kw):   # 같은 사이트는 GAP_MS 간격 (간격 계산 → 기다림 → 마지막 접근 시각 기록을 사이트별 잠금 안에서 · 요청 자체는 잠금 밖)
    h = urlparse(url).netloc
    with _lock(h):
        w = _last.get(h, 0) + GAP_MS / 1000 - time.time()
        if w > 0: time.sleep(w)
        _last[h] = time.time()
    return fetch(url, **kw)

# robots.txt 의 'User-agent: *' 묶음 Disallow 만 본다 (없거나 4xx 면 허용 — 표준과 같음 · 5xx·연결 실패면 이번엔 건너뜀)
def robots_allows(txt, path):
    star = in_group = False; dis = []
    for raw in re.split(r'\r?\n', str(txt)):
        l = re.sub(r'#.*', '', raw).strip(); m = re.match(r'^([\w-]+)\s*:\s*(.*)$', l, re.A)
        if not m: continue
        k, v = m[1].lower(), m[2].strip()
        if k == 'user-agent':
            if not in_group: star = False
            in_group = True
            if v == '*': star = True
            continue
        in_group = False
        if star and k == 'disallow' and v: dis.append(v)
    return not any(path.startswith(d) for d in dis)

def robots_ok(url):
    u = urlparse(url); host = u.netloc
    with _lock(host):   # 같은 사이트 robots.txt 는 한 번만 (동시에 와도)
        if host not in _robots:
            try:
                r = polite(f'{u.scheme}://{host}/robots.txt', headers={'User-Agent': 'Mozilla/5.0 (cheongyak-check feed)'}, timeout=20)
                _robots[host] = r.text() if r.ok else '' if r.status < 500 else None
            except NetError: _robots[host] = None
    if _robots[host] is None: raise RuntimeError(f'{host}: robots.txt 를 확인하지 못해 이번엔 건너뜀')
    if not robots_allows(_robots[host], u.path or '/'): raise RuntimeError(f'{host}: robots.txt 가 {u.path or "/"} 를 막아 건너뜀')
