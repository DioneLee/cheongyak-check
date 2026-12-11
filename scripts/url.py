# 바깥 사이트에서 받은 주소는 http(s) 만 저장한다 (javascript: · data: 등은 빈 글자) — url.mjs 를 Python 으로 옮김
# JS 의 new URL(u).href 처럼 정리한다: 스킴·호스트 소문자 · 기본 포트 빼기 · 빈 경로는 / · . .. 정리 · 공백·한글 등은 %XX (test_sources 가 Node 와 비교)
import re
from jsfmt import js_str

_C0 = ''.join(map(chr, range(0x21))) + '\x7f'
def _enc(s, extra):
    return ''.join(c if (0x20 < ord(c) < 0x7f and c not in extra) else ''.join(f'%{b:02X}' for b in c.encode('utf-8', 'surrogatepass')) for c in s)
PATH, QUERY, FRAG = '"#<>?`{}', '"#<>\'', '"<>`'

def http_url(u):
    s = re.sub(r'[\t\n\r]', '', js_str(u).strip().strip(_C0[:-1] + ' '))
    m = re.match(r'([a-zA-Z][a-zA-Z0-9+.\-]*):(.*)', s, re.S)
    if not m or m[1].lower() not in ('http', 'https'): return ''
    scheme, rest = m[1].lower(), m[2]
    rest = re.sub(r'^[/\\]*', '', rest)
    am = re.match(r'([^/\\?#]*)(.*)', rest, re.S); auth, rest = am[1], am[2]
    user = ''
    if '@' in auth: user, auth = auth.rsplit('@', 1); user = ':'.join(_enc(x, ' "#<>?`{}/:;=@[\\]^|') for x in user.split(':', 1)) + '@'
    hm = re.fullmatch(r'(\[[^\]]*\]|[^:]*)(?::([0-9]*))?', auth)
    if not hm: return ''
    host, port = hm[1], hm[2]
    try:
        host = re.sub(r'%([0-9A-Fa-f]{2})', lambda x: chr(int(x[1], 16)), host)
        host = host.encode('idna').decode('ascii').lower() if any(ord(c) > 127 for c in host) else host.lower()
    except UnicodeError: return ''
    if not host or re.search(r'[\x00\t\n\r #/:<>?@\[\\\]^|%]', host.strip('[]') if host.startswith('[') else host): return ''
    if port: port = str(int(port)); port = '' if port == {'http': '80', 'https': '443'}[scheme] else port
    if port and int(port) > 65535: return ''
    fr = ''
    if '#' in rest: rest, fr = rest.split('#', 1); fr = '#' + _enc(fr, FRAG)
    q = ''
    if '?' in rest: rest, q = rest.split('?', 1); q = '?' + _enc(q, QUERY)
    segs = []
    for seg in rest.replace('\\', '/').split('/')[1:] if rest else []:
        low = seg.lower()
        if low in ('.', '%2e'): continue
        if low in ('..', '.%2e', '%2e.', '%2e%2e'):
            if segs: segs.pop()
            continue
        segs.append(seg)
    raw = rest.replace('\\', '/').split('/')[1:] if rest else []
    if raw and raw[-1].lower() in ('.', '..', '%2e', '.%2e', '%2e.', '%2e%2e'): segs.append('')   # 'a/..' → 'a/' 처럼 끝 / 유지
    path = '/' + '/'.join(_enc(x, PATH) for x in segs)
    return f"{scheme}://{user}{host}{':' + port if port else ''}{path}{q}{fr}"
