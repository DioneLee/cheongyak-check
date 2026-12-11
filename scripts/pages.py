# 공고별 정적 페이지 (pages.mjs 를 Python 으로 옮김 · 2026-12-11, docs/design/공고페이지.md · Python이전.md)
# feed/notices.json + feed/detail/{id}.json → n/{id}.html · n/index.html(목록) · sitemap.xml · rss.xml
# - 스크립트 없는 HTML (CSP 해시 무관) · 판정은 하지 않고 공고 내용만 → "판정하러 가기" = 앱 /#n/{id}
# - 피드에서 빠진 공고 페이지는 지움 · 날짜가 바뀌어도 내용이 같으면 파일도 같게 (오늘 날짜를 넣지 않음)
import json, re
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from notify import SITE
from jsfmt import js_str, truthy, js_round, comma, slice16, locale_key

# 2025년도 도시근로자 월평균소득 (만원) · detail.mjs 의 INCOME_TABLE 과 같은 값 (test_pages 가 비교 · detail 을 옮기면 detail.py 가 가져다 씀)
INCOME_TABLE = {'label': '2025년도 도시근로자 월평균소득 (2026년 적용, LH청약플러스)', 'base': [381.3363, 586.627, 816.8429, 880.2202, 932.6985], 'extra': 57.9278}
ORG = {'청년안심': '청년안심주택'}
ESC = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}

def T(v): return 'null' if v is None else js_str(v)   # 템플릿 문자열 `${v}` 와 같게
def esc(s): return re.sub(r'[&<>"\']', lambda m: ESC[m.group()], js_str(s))
def dot(d): return (d if truthy(d) else '').replace('-', '.')
def period(i):
    if truthy(i.get('startOnly')): return f"청약신청일 {dot(i.get('to'))}"
    if truthy(i.get('from')) and truthy(i.get('to')): return f"{dot(i['from'])} ~ {dot(i['to'])}"
    return f"~ {dot(i['to'])}" if truthy(i.get('to')) else '공고 원문에서 확인'
def org(i): return f"{T(i.get('org'))} (단지 직접 모집)" if truthy(i.get('direct')) else ORG.get(i.get('org')) or i.get('org')
def desc(i, d):
    e = d.get('easy') if d else None
    s = f"{T(e.get('summary'))} {T(e.get('who'))}" if truthy(e) else f"{T(i.get('region'))} {T(i.get('kind'))} · 접수 {period(i)} · {T((d or {}).get('target') if truthy((d or {}).get('target')) else org(i))}"
    return slice16(s, 160)
def n(a): return len(a) if isinstance(a, (list, str)) else 0
def ul(a): return f"<ul>{''.join(f'<li>{esc(x)}</li>' for x in a)}</ul>" if n(a) else ''
def row(k, v): return f'<tr><th>{k}</th><td>{esc(v)}</td></tr>' if truthy(v) else ''

# 소득 금액 한 줄 (2026-12-02): 도시근로자 퍼센트가 있을 때만 · 공고에 적힌 금액(판정이 쓰는 cr.amt)이 있으면 그 값, 없으면 INCOME_TABLE × 퍼센트
def man(v): return f'약 월 {comma(js_round(v))}만 원'
def income_line(i, d):
    t = (d or {}).get('income') or ''
    if not re.search('도시근로자', t) or re.search('중위', t): return ''
    pcts = sorted(dict.fromkeys(p for p in (int(m) for m in re.findall(r'([0-9]{2,3})\s*%', t)) if 30 <= p <= 200))[:3]
    if not pcts: return ''
    amt = next((c.get('amt') for c in (((i.get('cr') or {}).get('c')) or []) if c.get('k') == 'income'), None)
    if truthy(amt) and len(amt):
        return f"<p>공고 기준 {' · '.join(f'{k}인 {man(amt[k])}' for k in sorted(amt)[:2])} 이하</p><p class=\"muted\">공고문에 적힌 금액을 만 원 단위로 반올림했어요.</p>"
    b = INCOME_TABLE['base']
    return f"<p>{'<br>'.join(f'{p}% → 1인 {man(b[0] * p / 100)} · 2인 {man(b[1] * p / 100)} 이하' for p in pcts)}</p><p class=\"muted\">{esc(INCOME_TABLE['label'])} 기준으로 계산했어요. 1·2인 가구 가산 등은 공고 원문이 우선이에요.</p>"

# 앱(index.html '안내서' 테마)과 같은 색·글꼴 → 공고 페이지에서 앱으로 넘어가도 같은 사이트로 보이게
STYLE = """:root { --bg: #eceee9; --paper: #f7f8f4; --ink: #141a16; --muted: #4b564f; --line: #cbd1c8; --accent: #24412f; --apricot: #e8a865; --r2: 4px;
  --sans: "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif; --serif: "Noto Serif KR", "Nanum Myeongjo", serif; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.7 var(--sans); }
main { max-width: 720px; margin: 0 auto; padding: 32px max(16px, env(safe-area-inset-left, 0px)) 48px; }
h1 { font: 700 24px/1.4 var(--serif); margin: 8px 0 4px; word-break: keep-all; }
h2 { font: 700 18px/1.5 var(--serif); margin: 24px 0 6px; }
.card { background: var(--paper); border-top: 1px solid var(--accent); border-radius: var(--r2); padding: 8px 24px 20px; margin-top: 16px; }
.muted { color: var(--muted); font-size: 14px; }
ul { padding-left: 20px; } a { color: var(--accent); }
table { border-collapse: collapse; width: 100%; font-size: 15px; } th, td { text-align: left; vertical-align: top; padding: 6px 8px 6px 0; border-bottom: 1px solid var(--line); } th { color: var(--muted); font-weight: 500; white-space: nowrap; }
.scroll { overflow-x: auto; }
.cta { display: inline-block; margin: 20px 0 4px; padding: 14px 22px; border-radius: 999px; background: var(--apricot); color: var(--ink); font-weight: 700; text-decoration: none; }
.cta:focus-visible, a:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.items li { margin: 10px 0; }"""

def page(title, description, path, body): return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{SITE}{path}">
<meta property="og:type" content="article">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}icons/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#eceee9">
<meta name="color-scheme" content="light">
<link rel="icon" href="/icons/icon-192.png" type="image/png">
<link rel="alternate" type="application/rss+xml" title="청약 체크 새 공고" href="/rss.xml">
<link href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/static/pretendard.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/@fontsource/noto-serif-kr@5.3.1/700.css" rel="stylesheet">
<style>
{STYLE}
</style>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""

def notice_page(i, d):
    supply = [s for s in (d.get('supply') or [] if d else []) if any(truthy(v) for v in s.values())]
    cols = [(k, l) for k, l in [('type', '유형'), ('area', '면적'), ('units', '호수'), ('price', '보증금·임대료'), ('movein', '입주')] if any(truthy(s.get(k)) for s in supply)]
    g = (d or {}).get
    facts = ''.join([row('지역', g('addr') if truthy(g('addr')) else i.get('region')), row('종류', i.get('kind')), row('접수', period(i)), row('공고일', dot(i.get('posted'))), row('출처', org(i)), row('문의', g('contact'))])
    sections = '\n'.join(x for x in [
        truthy(g('target')) and f"<h2>신청 대상</h2><p>{esc(g('target'))}</p>",
        n(g('eligibility')) and f"<h2>자격 요건</h2>{ul(g('eligibility'))}",
        (truthy(g('income')) or truthy(g('asset')) or truthy(g('car'))) and f"<h2>소득·자산 기준</h2><table>{row('소득', g('income'))}{row('자산', g('asset'))}{row('자동차', g('car'))}</table>{income_line(i, d)}",
        supply and cols and f"<h2>공급 내용</h2><div class=\"scroll\"><table><tr>{''.join(f'<th>{l}</th>' for _, l in cols)}</tr>{''.join('<tr>' + ''.join(f'<td>{esc(s.get(k))}</td>' for k, _ in cols) + '</tr>' for s in supply)}</table></div>",
        n(g('schedule')) and f"<h2>일정</h2><table>{''.join(row(esc(s.get('label')), s.get('date')) for s in g('schedule'))}</table>",
        truthy(g('apply')) and f"<h2>신청 방법</h2><p>{esc(g('apply'))}</p>",
        n(g('costs')) and f"<h2>비용</h2>{ul(g('costs'))}",
        n(g('special')) and f"<h2>유의 사항</h2>{ul(g('special'))}",
    ] if x) if d is not None else ''
    e = g('easy')
    easy = (f"<div class=\"card easy\"><h2>한눈에 보기</h2><p>{esc(e.get('summary'))}</p><p><b>이런 분께 맞아 보여요</b> · {esc(e.get('who'))}</p>"
            f"{'<p><b>신청 전에 확인할 것</b></p>' + ul(e.get('watch')) if n(e.get('watch')) else ''}<p class=\"muted\">공고 요약을 AI 가 쉬운 말로 다시 정리한 것이에요. 신청할 수 있는지는 위 버튼의 예비 판정과 공고 원문으로 확인하세요.</p></div>") if truthy(e) else ''
    return page(f"{T(i.get('title'))} — {T(i.get('region'))} {T(i.get('kind'))} | 청약 체크", desc(i, d), f"n/{T(i.get('id'))}", f"""<a href="/n/">← 서울 청약·임대 공고 전체</a>
<h1>{esc(i.get('title'))}</h1>
<p class="muted">{esc(i.get('region'))} · {esc(i.get('kind'))} · 접수 {esc(period(i))}</p>
<a class="cta" href="/#n/{T(i.get('id'))}">내 조건으로 신청 가능한지 판정하러 가기 →</a>
<p class="muted">생년월일·소득·자산을 넣으면 예비 판정을 보여 줘요. 입력한 정보는 이 기기에만 저장돼요.</p>
{easy}
<div class="card"><table>{facts}</table>
{sections or '<p>세부 조건은 아직 정리하지 못했어요. 아래 공고 원문에서 확인해 주세요.</p>'}
<h2>공고 원문</h2><p><a href="{esc(i.get('url'))}" rel="noopener nofollow">{esc(org(i))} 공고 원문 보기 ↗</a></p>
<p class="muted">{'위 내용은 공고문을 자동으로 읽어 정리한 요약이라 틀릴 수 있어요. ' if d is not None else ''}신청 전에 꼭 공고 원문을 확인하세요.</p></div>""")

def index_page(items):
    lis = ''.join(f"<li><a href=\"/n/{T(i.get('id'))}\">{esc(i.get('title'))}</a><br><span class=\"muted\">{esc(i.get('region'))} · {esc(i.get('kind'))} · 접수 {esc(period(i))} · {esc(org(i))}</span></li>" for i in items)
    return page('서울 청년·신혼 임대 공고, PDF 안 열고 내가 되는지 30초 확인 | 청약 체크',
                '큰 청약 사이트에 잘 안 뜨는 청년안심주택·민간 단지 모집 공고까지. 공고마다 신청 대상·소득·자산 기준을 정리하고, 내 조건으로 되는지 바로 예비 판정.', 'n/', f"""<a href="/">← 청약 체크</a>
<h1>서울 청년·신혼 임대 공고, PDF 안 열고 내가 되는지 30초 확인</h1>
<p class="muted">LH·SH·청년안심주택·마이홈 공고와 단지가 자기 사이트에만 올리는 공실 모집 · {len(items)}건</p>
<a class="cta" href="/#notices">내 조건으로 신청 가능한 공고 찾기 →</a>
<div class="card"><ul class="items">{lis}</ul></div>""")

def lastmod(i, d):
    for v in ((d or {}).get('read'), i.get('posted')):
        if truthy(v): return v
    return ''
def sitemap(items, details):
    def u(loc, lm=''): return f"  <url><loc>{SITE}{loc}</loc>{f'<lastmod>{T(lm)}</lastmod>' if truthy(lm) else ''}</url>"
    urls = '\n'.join([u(''), u('n/'), u('privacy'), u('terms'), *(u(f"n/{T(i.get('id'))}", lastmod(i, details.get(i.get('id')))) for i in items)])
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}\n</urlset>\n'

def rss(items, details):
    def date(d):
        try: return format_datetime(datetime.fromisoformat(f'{d}T09:00:00+09:00').astimezone(timezone.utc), usegmt=True)
        except ValueError: return 'Invalid Date'
    def item(i):
        pub = f"<pubDate>{date(i['posted'])}</pubDate>" if truthy(i.get('posted')) else ''
        return (f"<item><title>{esc(i.get('title'))}</title><link>{SITE}n/{T(i.get('id'))}</link><guid>{SITE}n/{T(i.get('id'))}</guid>"
                f"{pub}<description>{esc(desc(i, details.get(i.get('id'))))}</description></item>")
    its = '\n'.join(item(i) for i in items)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
<title>청약 체크 — 서울 청약·임대 새 공고</title>
<link>{SITE}</link>
<description>서울 청약·임대 공고와 단지 공실 모집을 한곳에서, 내 조건으로 신청 가능한지 예비 판정</description>
<language>ko</language>
{its}
</channel>
</rss>
"""

# 첫 화면(index.html) 맨 아래 검색엔진용 링크: 최근 공고 HOME_N 개 (자바스크립트 없이 보이는 <a href="/n/{id}">) · 표시 사이 내용만 바꿈
HOME_N, HOME_A, HOME_B = 20, '<!-- 공고 링크 시작', '<!-- 공고 링크 끝 -->'
def home_links(html, items):
    a, b = html.find(HOME_A), html.find(HOME_B)
    if a < 0 or b < a: return html
    head = html[:html.find('\n', a) + 1]
    lis = ''.join(f"<li><a href=\"/n/{T(i.get('id'))}\">{esc(i.get('title'))}</a></li>" for i in items[:HOME_N])
    return f'{head}<ul>{lis}</ul>\n{html[b:]}'

def write(p, s): Path(p).write_bytes(s.encode('utf-8'))
# root: 저장소 폴더 (검사는 임시 폴더에 feed/ 를 두고 부름)
def build(root):
    root = Path(root); feed = json.loads((root / 'feed/notices.json').read_text('utf-8'))
    items = sorted(feed['items'], key=lambda i: locale_key(i.get('id')))
    items.sort(key=lambda i: locale_key(i.get('posted')), reverse=True)   # 최신 먼저 · 같은 날은 id 순 (안정 정렬)
    details = {}
    for i in items:
        p = root / f"feed/detail/{i['id']}.json"
        if truthy(i.get('detail')) and p.exists(): details[i['id']] = json.loads(p.read_text('utf-8'))
    d = root / 'n'; d.mkdir(parents=True, exist_ok=True)
    keep = {'index.html', *(f"{i['id']}.html" for i in items)}
    for f in d.glob('*.html'):   # html 만 (이 PC 보안 프로그램의 미끼 파일 VOYIQBX.DOCX 같은 건 건드리지 않음)
        if f.name not in keep: f.unlink()
    for i in items: write(d / f"{i['id']}.html", notice_page(i, details.get(i['id'])))
    write(d / 'index.html', index_page(items))
    write(root / 'sitemap.xml', sitemap(items, details))
    write(root / 'rss.xml', rss(items, details))
    ip = root / 'index.html'
    if ip.exists():
        h = ip.read_bytes().decode('utf-8'); new = home_links(h, items)
        if new != h: write(ip, new)
    return {'pages': len(items), 'details': len(details)}

if __name__ == '__main__':
    r = build(Path(__file__).resolve().parent.parent)
    print(f"공고 페이지 {r['pages']}개 (상세 {r['details']}) · sitemap.xml · rss.xml")
