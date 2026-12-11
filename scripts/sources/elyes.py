# 단지 직접 공고 출처 ① 엘리스 (롯데건설 임대 플랫폼 www.elyes.co.kr) 모집공고 — elyes.mjs 를 Python 으로 옮김
# 출처 하나 = 파일 하나. 새 출처는 이 모양(SOURCE · DANJI · parse · fetch_list)을 따라 scripts/sources/ 에 더하고 feed.py 의 SOURCES 에 넣는다
# · 목록: POST /post/data/recruit/list (폼: i_iNowPageNo · i_iPageSize) — 화면(/post/recruit)이 부르는 것과 같은 주소
# · 저장은 제목 · 게시일 · 상세 링크만. 응답에 같이 오는 본문(nt_content)·첨부·사진은 쓰지 않고 버린다
# · 같은 사이트 3초 간격 · robots.txt 확인 (net.py) · 하루 약 4번 (공고 피드와 같이)
import re, math
from datetime import datetime
from urllib.parse import quote
from net import polite, robots_ok, NetError
from url import http_url
from jsfmt import js_str, js_trim, js_num, date_ms

SOURCE = {'id': 'elyes', 'label': '엘리스', 'home': 'https://www.elyes.co.kr'}
LIST, DETAIL = 'https://www.elyes.co.kr/post/data/recruit/list', 'https://www.elyes.co.kr/post/recruit/detail'

# 엘리스 단지 이름(제목 앞 [ ]) → 서울 단지. 여기 없는 이름(부산 하단·양산 사송·동탄·김포 한강 22단지 등 서울 밖)은 버린다 (2026-11-09 사용자 결정)
# name 이 있으면 청년안심주택 101개 목록의 이름 · other 면 '그 밖의 서울 민간임대' (청년안심주택 아님)
DANJI = {
    '용산원효루미니': {'name': '남영역 용산 원효 루미니'}, '용산 원효 루미니': {'name': '남영역 용산 원효 루미니'},
    '남영역 롯데캐슬': {'name': '남영역 용산 남영역 롯데캐슬 헤리티지'}, '용산 남영역 롯데캐슬 헤리티지': {'name': '남영역 용산 남영역 롯데캐슬 헤리티지'},
    '어바니엘 충정로': {'name': '충정로역 어바니엘 위드 더 스타일 충정로'},
    # ll: 건물 좌표 [위도, 경도] — 엘리스 단지 화면(/complex/detail?pid=…) 지도에 찍힌 값을 손으로 옮김 (2026-11-14)
    '문래 롯데캐슬': {'other': {'id': 'x-elyes-mullae', 'name': '문래 롯데캐슬', 'gu': '영등포구', 'll': [37.51816, 126.88558]}},
    '독산역 롯데캐슬': {'other': {'id': 'x-elyes-doksan', 'name': '독산역 롯데캐슬', 'gu': '금천구', 'll': [37.46373, 126.89182]}},
    '어바니엘 가산': {'other': {'id': 'x-elyes-gasan', 'name': '어바니엘 가산', 'gu': '금천구', 'll': [37.48518, 126.88003]}},
    '어바니엘 염창': {'other': {'id': 'x-elyes-yeomchang', 'name': '어바니엘 염창', 'gu': '강서구', 'll': [37.54644, 126.87466]}},
    '어바니엘 천호': {'other': {'id': 'x-elyes-cheonho', 'name': '어바니엘 천호', 'gu': '강동구', 'home': 'https://www.elyes.co.kr/complex/detail?pid=cheonho', 'll': [37.53817, 127.12901]}},   # 천호대로161길 21
    '어바니엘 한강': {'other': {'id': 'x-elyes-hankang', 'name': '어바니엘 한강', 'gu': '동작구', 'home': 'https://www.elyes.co.kr/complex/detail?pid=hankang', 'll': [37.51315, 126.947]}},   # 노량진로 190
}
OTHERS = [{'home': SOURCE['home'], **d['other'], 'kind': '민간임대', 'src': SOURCE['label']} for d in DANJI.values() if d.get('other')]

def un_html(s):
    s = re.sub(r'&#([0-9]+);', lambda m: chr(int(m[1]) % 65536), js_str(s))
    return s.replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&#39;', "'").replace('&apos;', "'").replace('&amp;', '&')
def ymd(s):
    m = re.search(r'([0-9]{4})[^0-9]([0-9]{1,2})[^0-9]([0-9]{1,2})', js_str(s))
    return f'{m[1]}-{m[2].zfill(2)}-{m[3].zfill(2)}' if m else ''
def pad(n): return js_str(n).zfill(2)
SKIP = re.compile('현황|결과|발표|당첨|계약자|어린이집|상가')   # 모집공고가 아닌 글
# 사이트가 '마감되었습니다'를 붙인 글: 접수일을 읽을 수 있으면 남김(접수일이 지나면 피드가 뺌 · 접수 당일은 하루 동안 보임) · 못 읽으면 뺌
CLOSED = re.compile(r'마감되었습니다|\[마감\]')

# 제목에서 접수 기간 읽기 → {from, to, time} (없으면 None). 공고일은 접수일이 아니라서 쓰지 않는다
#  연도가 없으면 게시일의 연도 · 날짜가 앞 날짜보다 이르면(12/30~1/2) 다음 해 · 게시일보다 6달 넘게 이르면 다음 해
def title_dates(title, posted, now_year=None):
    m = re.search(r'(접수\s*기간|접수\s*일|접수|모집\s*기간|신청\s*기간|청약\s*기간|청약\s*일|신청\s*일)\s*[:：]?\s*([^\]]*)', js_str(title))
    if not m: return None
    ds = list(re.finditer(r"(?:[‘'’]?([0-9]{4}|[0-9]{2})\s*[.]\s*)?([0-9]{1,2})\s*[./]\s*([0-9]{1,2})", m[2]))
    if not ds: return None
    p = posted or ''
    py = js_num(p[:4]); py = int(py) if py and not math.isnan(py) else (now_year or datetime.now().year)
    pm = js_num(p[5:7]); pm = pm if pm and not math.isnan(pm) else 1
    y = prev = None; out = []
    for d in ds:
        mo, da = int(d[2]), int(d[3])
        if mo < 1 or mo > 12 or da < 1 or da > 31: return None
        if d[1]: y = 2000 + int(d[1]) if len(d[1]) == 2 else int(d[1])
        elif y is None: y = py + 1 if mo < pm - 6 else py
        elif prev and mo < prev: y += 1
        prev = mo; out.append(f'{y}-{pad(mo)}-{pad(da)}')
    fr, to = out[0], out[-1]
    if to < fr: return None
    if posted and (date_ms(to) - date_ms(posted) > 150 * 864e5 or date_ms(posted) - date_ms(to) > 60 * 864e5): return None   # 이상하게 읽힘
    tm = re.search(r'~\s*([0-9]{1,2})\s*시', m[2]) or re.search(r'([0-9]{1,2}):([0-9]{2})\s*$', m[2])
    return {'from': fr, 'to': to, 'time': f"{pad(tm[1])}:{(tm.group(2) if tm.re.groups > 1 else None) or '00'}" if tm else ''}

def enc_component(s): return quote(s, safe="!*'()")   # encodeURIComponent

# 목록 응답 → 피드 공고 (서울 단지만 · 제목·날짜·링크만)
def parse(data, unknown=None):
    unknown = {} if unknown is None else unknown; out = []   # unknown: 순서 있는 집합 (dict)
    for r in ((data or {}).get('recruitList') or [] if isinstance(data, dict) else []):
        r = r if isinstance(r, dict) else {}
        title, posted, idx = js_trim(un_html(r.get('nt_title'))), ymd(r.get('row_input_date')), js_str(r.get('nt_idx'))
        if not title or not idx or not posted or SKIP.search(title): continue
        km = re.match(r'^\s*\[([^\]]+)\]', title); key = js_trim(km[1]) if km else None; d = DANJI.get(key) if key else None
        if not d:
            if key: unknown[key] = 1
            continue   # 모르는 단지(서울 밖 포함)는 빼고 기록만
        dt = title_dates(title, posted)
        if CLOSED.search(title) and not dt: continue
        other = d.get('other')
        out.append({'feedId': 'elyes-' + re.sub(r'=+$', '', idx.replace('+', '-').replace('/', '_')), 'org': '엘리스', 'title': title, 'region': '서울', 'kind': '민간임대' if other else '청년안심주택(민간)',
                    'posted': posted, 'from': (dt or {}).get('from') or '', 'to': (dt or {}).get('to') or '', 'time': (dt or {}).get('time') or '',
                    'url': http_url(f'{DETAIL}?i_sNtCode=BHCT&nt_idx={enc_component(idx)}'),
                    'direct': True, 'closed': bool(CLOSED.search(title)), 'danjiName': d.get('name') or '', 'danji': (other or {}).get('id') or ''})   # closed: 사이트가 '마감되었습니다'를 붙임
    return out

def fetch_list(pages=3, log=print):   # 한 쪽 10개 · 최근 30개면 하루 4번 보는 데 충분
    out, unknown = [], {}
    for p in range(1, pages + 1):
        robots_ok(LIST)
        try: res = polite(LIST, method='POST', data={'i_iNowPageNo': str(p), 'i_iPageSize': '10'}, headers={'User-Agent': 'Mozilla/5.0 (cheongyak-check feed)', 'Accept': 'application/json'}, timeout=20)
        except NetError as e: raise RuntimeError(f'엘리스: 연결 실패 ({e.code})')
        if not res.ok: raise RuntimeError(f'엘리스: HTTP {res.status}')
        try: data = res.json()
        except ValueError: raise RuntimeError('엘리스: JSON 아님')
        if not isinstance((data or {}).get('recruitList') if isinstance(data, dict) else None, list): raise RuntimeError('엘리스: 목록 모양이 바뀜')
        out += parse(data, unknown)
        pg = (data.get('pagination') or {}).get('i_iTotalPageCnt')
        if p >= js_num(1 if pg is None else pg): break
    if unknown: log(f"엘리스 · 단지 표에 없어 뺀 이름: {', '.join(unknown)} (서울 단지면 scripts/sources/elyes.mjs DANJI 에 추가)")
    return list({i['feedId']: i for i in out}.values())
