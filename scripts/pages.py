# 공고별 정적 페이지 (pages.mjs 를 Python 으로 옮김 · 2026-12-11, docs/design/공고페이지.md · Python이전.md)
# feed/notices.json + feed/detail/{id}.json → n/{id}.html · n/index.html(목록) · sitemap.xml · rss.xml
# - 스크립트 없는 HTML (CSP 해시 무관) · 판정은 하지 않고 공고 내용만 → "판정하러 가기" = 앱 /#n/{id}
# - 피드에서 빠진 공고 페이지는 지움 · 날짜가 바뀌어도 내용이 같으면 파일도 같게 (오늘 날짜를 넣지 않음)
import json, re
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from notify import SITE
from jsfmt import js_str, truthy, js_round, comma, slice16, locale_key, js_json

# 2025년도 도시근로자 월평균소득 (만원) · detail.mjs 의 INCOME_TABLE 과 같은 값 (test_pages 가 비교 · detail 을 옮기면 detail.py 가 가져다 씀)
INCOME_TABLE = {'label': '2025년도 도시근로자 월평균소득 (2026년 적용, LH청약플러스)', 'base': [381.3363, 586.627, 816.8429, 880.2202, 932.6985], 'extra': 57.9278}
ORG = {'청년안심': '청년안심주택'}
ESC = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}

def T(v): return 'null' if v is None else js_str(v)   # 템플릿 문자열 `${v}` 와 같게
def esc(s): return re.sub(r'[&<>"\']', lambda m: ESC[m.group()], js_str(s))
def dot(d): return (d if truthy(d) else '').replace('-', '.')
def period(i):
    if i.get('rk'): return ' · '.join(f"{r['l']} {dot(r['from'])}{' ~ ' + dot(r['to']) if r['to'] != r['from'] else ''}" for r in i['rk'])   # 순위별 접수일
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
footer { max-width: 720px; margin: 0 auto; padding: 0 max(16px, env(safe-area-inset-left, 0px)) 40px; }
h1 { font: 700 24px/1.4 var(--serif); margin: 8px 0 4px; word-break: keep-all; }
h2 { font: 700 18px/1.5 var(--serif); margin: 24px 0 6px; }
.card { background: var(--paper); border-top: 1px solid var(--accent); border-radius: var(--r2); padding: 8px 24px 20px; margin-top: 16px; }
.muted { color: var(--muted); font-size: 14px; }
ul { padding-left: 20px; } a { color: var(--accent); }
table { border-collapse: collapse; width: 100%; font-size: 15px; } th, td { text-align: left; vertical-align: top; padding: 6px 8px 6px 0; border-bottom: 1px solid var(--line); } th { color: var(--muted); font-weight: 500; white-space: nowrap; }
.scroll { overflow-x: auto; }
.cta { display: inline-block; margin: 20px 0 4px; padding: 14px 22px; border-radius: 999px; background: var(--apricot); color: var(--ink); font-weight: 700; text-decoration: none; }
.cta:focus-visible, a:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.items li { margin: 10px 0; }
.sect { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 0; padding: 0; list-style: none; } .sect a { display: inline-block; padding: 6px 12px; border-radius: 999px; background: var(--paper); text-decoration: none; font-size: 14px; } .sect a[aria-current] { background: var(--accent); color: var(--paper); }"""

# 검색 결과에 '청약 체크 › 서울 청약·임대 공고 › …' 경로로 보이게 (BreadcrumbList · 2026-12-21 사용자: 구글·네이버 검색 결과) · 실행되지 않는 데이터라 CSP 와 무관
def crumbs(title, path):
    c = [('청약 체크', '')]
    if path.startswith('n/') and path != 'n/': c.append(('서울 청약·임대 공고', 'n/'))
    if re.match(r'n/[0-9]{4}-[0-9]{2}/', path): c.append(('지난 공고', 'n/past/'))
    if path.startswith('guide/') and path != 'guide/': c.append(('청약 안내', 'guide/'))
    c.append((title.split(' | ')[0].split(' — ')[0], path))
    ld = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': k + 1, 'name': n, 'item': f'{SITE}{p}'} for k, (n, p) in enumerate(c)]}
    return '<script type="application/ld+json">' + js_json(ld).replace('<', '\\u003c') + '</script>'
# noindex: 세부 조건을 못 정리한 공고 페이지는 검색에서 뺌 (2026-12-29 · 페이지는 그대로 열림 · sitemap 에서도 빠짐)
NOINDEX = '<meta name="robots" content="noindex">\n'
def page(title, description, path, body, noindex=False): return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
{NOINDEX if noindex else ''}<link rel="canonical" href="{SITE}{path}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="청약 체크">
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
{crumbs(title, path)}
</head>
<body>
<main>
{body}
</main>
<footer><p class="muted">청약 체크(청약체크) · 서울 청약·임대 공고를 모아 내 조건으로 신청할 수 있는지 미리 확인하는 서비스예요. 공고 내용의 출처는 마이홈포털·LH·SH·서울시 청년안심주택 등 각 기관 공고 원문이에요.<br><a href="/">청약 체크 홈</a> · <a href="/privacy">개인정보처리방침</a> · <a href="/terms">이용약관</a></p></footer>
</body>
</html>
"""

# 같은 기관 공고 먼저 최대 5개 · 3개보다 적으면 최신 공고로 채움 (2026-12-22 구글이 공고 사이를 링크로 찾아가게)
def related(i, items, k=5):
    r = [x for x in items if x.get('id') != i.get('id') and x.get('org') == i.get('org')][:k]
    if len(r) < 3: r += [x for x in items if x.get('id') != i.get('id') and x not in r][:k - len(r)]
    return r
def notice_page(i, d, rel=()):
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
<p class="muted">{'위 내용은 공고문을 자동으로 읽어 정리한 요약이라 틀릴 수 있어요. ' if d is not None else ''}신청 전에 꼭 공고 원문을 확인하세요.</p></div>
{'<h2>함께 보면 좋은 공고</h2><ul class="items">' + items_list(rel) + '</ul>' if rel else ''}
<h2>다른 공고 둘러보기</h2>{nav('')}""", noindex=not sections)

# 사이트링크 후보 페이지 (2026-12-21 사용자: 구글에서 사이트 아래 메뉴처럼) — 진짜 주소로 나눈 목록 · 앱 화면은 #주소라 구글이 한 장으로 봄
# (경로, 메뉴 이름, 제목, 설명, 고르기) · 날짜에 따라 바뀌는 목록(지난 공고)은 만들지 않음 (같은 피드면 파일도 같게)
SECTIONS = [
    ('n/youth/', '청년안심주택', '서울 청년안심주택 모집 공고 | 청약 체크', '서울시 청년안심주택(역세권 청년주택) 공공·민간임대 모집 공고. 공고마다 신청 대상·소득·자산 기준과 접수 기간을 정리했어요.', lambda i: i.get('org') == '청년안심'),
    ('n/lh/', 'LH 임대', '서울 LH 임대주택 모집 공고 | 청약 체크', 'LH 서울지역 행복주택·매입임대·전세임대 모집 공고. 공고마다 신청 대상·소득·자산 기준과 접수 기간을 정리했어요.', lambda i: i.get('org') == 'LH'),
    ('n/sh/', 'SH 공공주택', '서울 SH 공공주택 모집 공고 | 청약 체크', 'SH 서울주택도시공사 매입임대·사회주택·장기전세 모집 공고. 공고마다 신청 대상과 접수 기간을 정리했어요.', lambda i: i.get('org') == 'SH'),
    ('n/danji/', '민간 단지 공실 모집', '서울 민간임대 단지 공실·추가 모집 공고 | 청약 체크', '큰 청약 사이트에 안 뜨고 단지 자기 사이트에만 올라오는 서울 민간임대 공실·추가 모집 공고를 모았어요.', lambda i: truthy(i.get('direct'))),
]
NAV = [('n/', '전체 공고'), *((p, l) for p, l, *_ in SECTIONS), ('n/past/', '지난 공고'), ('danji/', '청년안심주택 단지 목록'), ('calc/', '내 점수계산'), ('guide/', '청약 안내')]
def nav(cur): return '<ul class="sect">' + ''.join(f'<li><a href="/{p}"' + (' aria-current="page"' if p == cur else '') + f'>{l}</a></li>' for p, l in NAV) + '</ul>'
def items_list(items): return ''.join(f"<li><a href=\"/n/{T(i.get('id'))}\">{esc(i.get('title'))}</a><br><span class=\"muted\">{esc(i.get('region'))} · {esc(i.get('kind'))} · 접수 {esc(period(i))} · {esc(org(i))}</span></li>" for i in items)
def index_page(items):
    return page('서울 청년·신혼 임대 공고 전체, 30초 자격 확인 | 청약 체크',
                '큰 청약 사이트에 잘 안 뜨는 청년안심주택·민간 단지 모집 공고까지. 공고마다 신청 대상·소득·자산 기준을 정리하고, 내 조건으로 되는지 바로 예비 판정.', 'n/', f"""<a href="/">← 청약 체크</a>
<h1>서울 청년·신혼 임대 공고, PDF 안 열고 내가 되는지 30초 확인</h1>
<p class="muted">LH·SH·청년안심주택·마이홈 공고와 단지가 자기 사이트에만 올리는 공실 모집 · {len(items)}건</p>
{nav('n/')}
<a class="cta" href="/#notices">내 조건으로 신청 가능한 공고 찾기 →</a>
<div class="card"><ul class="items">{items_list(items)}</ul></div>""")
def section_page(path, label, title, description, items):
    h1 = title.split(' | ')[0]
    return page(title, description, path, f"""<a href="/n/">← 서울 청약·임대 공고 전체</a>
<h1>{esc(h1)}</h1>
<p class="muted">{esc(description)} · {len(items)}건</p>
{nav(path)}
<a class="cta" href="/#notices">내 조건으로 신청 가능한 공고 찾기 →</a>
<div class="card">{f'<ul class="items">{items_list(items)}</ul>' if items else '<p>지금은 올라온 공고가 없어요. 새 공고가 올라오면 여기에 보여요.</p>'}</div>""")

# 청년안심주택 단지 목록 (feed/danji.json · 확인 날짜(viewAt)는 넣지 않음 → 날마다 파일이 바뀌지 않게)
def won(v): return f'{comma(v // 10000)}억' + (f' {comma(v % 10000)}만' if v % 10000 else '') if v >= 10000 else f'{comma(v)}만'
def rng(a, f):
    if not a or a[0] is None: return ''
    return f(a[0]) if len(a) < 2 or a[1] is None or a[0] == a[1] else f'{f(a[0])}~{f(a[1])}'
def danji_page(dj):
    ds = sorted((dj or {}).get('danji') or [], key=lambda d: (locale_key(d.get('gu') or ''), locale_key(d.get('name') or '')))
    other = sorted((dj or {}).get('other') or [], key=lambda d: (locale_key(d.get('gu') or ''), locale_key(d.get('name') or '')))
    def li(d):
        nm = f"<a href=\"{esc(d['home'])}\" rel=\"noopener nofollow\">{esc(d.get('name'))}</a>" if str(d.get('home') or '').startswith('http') else esc(d.get('name'))
        money = ' · '.join(x for x in [rng(d.get('dep'), won) and f"보증금 {rng(d.get('dep'), won)}원", rng(d.get('rent'), lambda v: f'{comma(v)}만') and f"월세 {rng(d.get('rent'), lambda v: f'{comma(v)}만')}원"] if x)
        info = ' · '.join(x for x in [esc(d.get('gu')), esc(d.get('sub') or d.get('station') or ''), money, esc(d.get('status') or d.get('kind') or '')] if x)
        return f'<li>{nm}<br><span class="muted">{info}</span></li>'
    return page('서울 청년안심주택 단지 목록 — 역·보증금·월세 | 청약 체크', f'서울 청년안심주택(역세권 청년주택) 단지 {len(ds)}곳과 민간임대 단지 {len(other)}곳의 위치·가까운 역·보증금·월세를 한눈에.', 'danji/', f"""<a href="/">← 청약 체크</a>
<h1>서울 청년안심주택 단지 목록</h1>
<p class="muted">단지 {len(ds) + len(other)}곳 · 구 이름 순(민간임대 단지는 맨 아래) · 보증금·월세는 서울시 청년안심주택 단지 정보 기준이라 공고마다 달라요</p>
{nav('danji/')}
<a class="cta" href="/#danji">지도로 단지 보기 →</a>
<div class="card"><ul class="items">{''.join(li(d) for d in ds + other)}</ul></div>""")

def calc_page():
    return page('내 청약 점수·자격 계산 — 서울 청년·신혼 임대 | 청약 체크', '생년월일·소득·자산·자동차를 넣으면 서울 청년안심주택·행복주택·매입임대 공고에 신청할 수 있는지 예비 판정하고, 보증금·월세로 한 달 부담을 계산해요.', 'calc/', f"""<a href="/">← 청약 체크</a>
<h1>내 청약 점수·자격 계산</h1>
{nav('calc/')}
<a class="cta" href="/#diag">내 점수계산 시작하기 →</a>
<div class="card"><h2>무엇을 알려 주나요</h2><ul><li>공고별로 신청할 수 있어 보이는지 (나이·혼인·무주택·소득·자산·자동차 기준)</li><li>특별공급 소득 순위·지역 순위</li><li>보증금·월세·관리비와 대출 이자를 더한 한 달 부담</li><li>공고 보증금으로 받을 수 있는 대출과 필요한 내 돈</li></ul>
<h2>개인정보</h2><p>입력한 내용은 이 기기 브라우저에만 저장되고 서버로 보내지 않아요. 회원가입도 없어요.</p>
<p class="muted">예비 판정이에요. 최종 자격은 공고 원문과 사업 주체 심사로 정해져요.</p></div>""")

# 지난 공고 보관 (2026-12-21 사용자: 앱 목록은 30일, 웹페이지는 지우지 말자) — feed/archive.json 에 한 번이라도 나온 공고를 쌓고(앱은 안 받음)
# 공고 페이지 n/{id}.html 은 피드에서 빠져도 지우지 않음(마지막 모습 그대로) · 마감 달별 모음 n/YYYY-MM/ · 달 목록 n/past/
ARC_KEYS = ('id', 'org', 'title', 'region', 'kind', 'posted', 'from', 'to', 'startOnly', 'direct', 'url')
def month_of(a):
    v = js_str(a.get('to') or a.get('posted') or ''); return v[:7] if re.match(r'[0-9]{4}-[0-9]{2}', v) else ''
def ym_ko(ym): return f'{ym[:4]}년 {int(ym[5:7])}월'
def past_page(months):   # [(YYYY-MM, 건수)] 최근 달 먼저
    lis = ''.join(f'<li><a href="/n/{ym}/">{ym_ko(ym)} 마감 공고</a> <span class="muted">· {k}건</span></li>' for ym, k in months)
    return page('지난 서울 청약·임대 공고 — 마감 달별 모음 | 청약 체크', '지금은 마감된 서울 청년안심주택·LH·SH·민간임대 모집 공고를 마감 달별로 모았어요. 다음 모집을 준비할 때 지난 공고의 조건·일정을 참고하세요.', 'n/past/', f"""<a href="/n/">← 서울 청약·임대 공고 전체</a>
<h1>지난 서울 청약·임대 공고</h1>
<p class="muted">마감 달별 모음 · 공고 페이지는 마감 뒤에도 지우지 않아요</p>
{nav('n/past/')}
<div class="card"><ul class="items">{lis}</ul></div>""")
def month_page(ym, arr):
    return page(f'{ym_ko(ym)} 마감 서울 청약·임대 공고 | 청약 체크', f'{ym_ko(ym)}에 접수가 끝난 서울 청년안심주택·LH·SH·민간임대 모집 공고 {len(arr)}건. 신청 대상·소득·자산 기준과 일정을 공고마다 정리했어요.', f'n/{ym}/', f"""<a href="/n/past/">← 지난 공고 달별 모음</a>
<h1>{ym_ko(ym)} 마감 서울 청약·임대 공고</h1>
<p class="muted">{len(arr)}건 · 마감일 순 (마감일을 모르면 게시일 기준)</p>
{nav('')}
<div class="card"><ul class="items">{items_list(arr)}</ul></div>""")

# 청약 안내 (2026-12-29 사용자: 검색에서 들어올 설명 글) — 글은 scripts/guides/{slug}.html · 목록은 guides.json · 숫자를 고치면 checked 도 바꾼다
# match: 기관·종류·제목에 이 말이 있는 공고를 최신 5개까지 아래에 이어 줌
GUIDE_DIR = Path(__file__).resolve().parent / 'guides'
def guides(): return json.loads((GUIDE_DIR / 'guides.json').read_text('utf-8'))
def guide_items(g, items): return [i for i in items if any(m in f"{T(i.get('org'))} {T(i.get('kind'))} {T(i.get('title'))}" for m in g['match'])][:5]
def guide_page(g, body, gs, items):
    rel = guide_items(g, items); others = ''.join(f'<li><a href="/guide/{o["slug"]}">{esc(o["title"])}</a></li>' for o in gs if o['slug'] != g['slug'])
    return page(f"{g['title']} | 청약 체크", g['description'], f"guide/{g['slug']}", f"""<a href="/guide/">← 청약 안내</a>
<h1>{esc(g['title'])}</h1>
<p class="muted">{dot(g['checked'])} 확인 · {esc(g.get('note') or '기준은 해마다 바뀌고 공고마다 다를 수 있어요. 신청 전에 공고문을 꼭 확인하세요.')}</p>
<div class="card">{body.strip()}</div>
<a class="cta" href="/#diag">내 조건으로 신청 가능한지 확인하기 →</a>
<p class="muted">생년월일·소득·자산을 넣으면 예비 판정을 보여 줘요. 입력한 정보는 이 기기에만 저장돼요.</p>
{'<h2>최근 올라온 관련 공고</h2><ul class="items">' + items_list(rel) + '</ul>' if rel else ''}
<h2>다른 안내</h2><ul class="items">{others}</ul>
<h2>공고 둘러보기</h2>{nav('')}""")
def guide_index(gs):
    lis = ''.join(f'<li><a href="/guide/{g["slug"]}">{esc(g["title"])}</a><br><span class="muted">{esc(g["description"])}</span></li>' for g in gs)
    return page('서울 청년·신혼부부 임대주택 청약 안내 | 청약 체크', '청년안심주택·행복주택·매입임대·미리내집의 자격과 소득기준, 순위, 한 달 부담 계산을 공식 안내와 공고문으로 확인해 쉽게 정리했어요.', 'guide/', f"""<a href="/">← 청약 체크</a>
<h1>서울 청년·신혼부부 임대주택 청약 안내</h1>
<p class="muted">공식 안내와 모집공고문을 확인해 쉬운 말로 정리했어요</p>
{nav('guide/')}
<div class="card"><ul class="items">{lis}</ul></div>""")

def lastmod(i, d):
    for v in ((d or {}).get('read'), i.get('posted')):
        if truthy(v): return v
    return ''
def sitemap(items, details, olds=(), months=(), gs=()):
    def u(loc, lm=''): return f"  <url><loc>{SITE}{loc}</loc>{f'<lastmod>{T(lm)}</lastmod>' if truthy(lm) else ''}</url>"
    urls = '\n'.join([u(''), u('n/'), *(u(p) for p, *_ in SECTIONS), u('n/past/'), *(u(f'n/{ym}/') for ym, _ in months), u('danji/'), u('calc/'), *([u('guide/'), *(u(f"guide/{g['slug']}", g['checked']) for g in gs)] if gs else []), u('privacy'), u('terms'), *(u(f"n/{T(i.get('id'))}", i.get('posted') or '') for i in olds), *(u(f"n/{T(i.get('id'))}", lastmod(i, details.get(i.get('id')))) for i in items)])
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
    ap = root / 'feed/archive.json'
    try: arc = {a['id']: a for a in json.loads(ap.read_text('utf-8'))['items']}
    except (OSError, ValueError, KeyError, TypeError): arc = {}
    for i in items: arc[i['id']] = {k: i.get(k) for k in ARC_KEYS}   # 지금 피드 값으로 갱신 · 빠진 공고는 마지막 값 그대로
    arc_items = sorted(arc.values(), key=lambda a: locale_key(a.get('id')))
    write(ap, js_json({'note': '한 번이라도 피드에 나온 공고 (지난 공고 페이지용 · 앱은 안 받음 · scripts/pages.py)', 'items': arc_items}, 1) + '\n')
    keep = {'index.html', *(f"{a['id']}.html" for a in arc_items)}
    for f in d.glob('*.html'):   # html 만 (이 PC 보안 프로그램의 미끼 파일 VOYIQBX.DOCX 같은 건 건드리지 않음) · 보관 목록에 있는 공고 페이지는 지우지 않음
        if f.name not in keep: f.unlink()
    for i in items: write(d / f"{i['id']}.html", notice_page(i, details.get(i['id']), related(i, items)))
    cur = {i['id'] for i in items}
    for a in arc_items:   # 보관에만 있고 페이지가 없던 공고(공고 페이지가 생기기 전에 빠진 것)는 목록 정보로 한 번 만듦 · 있으면 손대지 않음
        if a['id'] not in cur and not (d / f"{a['id']}.html").exists(): write(d / f"{a['id']}.html", notice_page(a, None, related(a, items)))
    olds = sorted(sorted((a for a in arc_items if a['id'] not in cur and (d / f"{a['id']}.html").exists()), key=lambda a: locale_key(a.get('id'))), key=lambda a: locale_key(a.get('posted')), reverse=True)
    by = {}
    for a in arc_items:
        if (d / f"{a['id']}.html").exists() and month_of(a): by.setdefault(month_of(a), []).append(a)
    months = sorted(((ym, len(v)) for ym, v in by.items()), reverse=True)
    for ym, arr in by.items():
        arr.sort(key=lambda a: (locale_key(a.get('to') or a.get('posted') or ''), locale_key(a.get('id'))))
        (d / ym).mkdir(exist_ok=True); write(d / ym / 'index.html', month_page(ym, arr))
    (d / 'past').mkdir(exist_ok=True); write(d / 'past' / 'index.html', past_page(months))
    write(d / 'index.html', index_page(items))
    for path, label, title, description, pick in SECTIONS:
        (root / path).mkdir(parents=True, exist_ok=True); write(root / path / 'index.html', section_page(path, label, title, description, [i for i in items if pick(i)]))
    try: dj = json.loads((root / 'feed/danji.json').read_text('utf-8'))
    except (OSError, ValueError): dj = None
    for path, html in (('danji/', danji_page(dj)), ('calc/', calc_page())): (root / path).mkdir(parents=True, exist_ok=True); write(root / path / 'index.html', html)
    gs = guides(); (root / 'guide').mkdir(exist_ok=True); write(root / 'guide/index.html', guide_index(gs))
    for g in gs: write(root / f"guide/{g['slug']}.html", guide_page(g, (GUIDE_DIR / f"{g['slug']}.html").read_bytes().decode('utf-8').replace('\r\n', '\n'), gs, items))
    shown = lambda a: NOINDEX not in (d / f"{a['id']}.html").read_bytes().decode('utf-8')   # 검색에서 뺀 페이지는 sitemap 에도 안 넣음
    write(root / 'sitemap.xml', sitemap([i for i in items if shown(i)], details, [a for a in olds if shown(a)], months, gs))
    write(root / 'rss.xml', rss(items, details))
    ip = root / 'index.html'
    if ip.exists():
        h = ip.read_bytes().decode('utf-8'); new = home_links(h, items)
        if new != h: write(ip, new)
    return {'pages': len(items), 'details': len(details)}

if __name__ == '__main__':
    r = build(Path(__file__).resolve().parent.parent)
    print(f"공고 페이지 {r['pages']}개 (상세 {r['details']}) · sitemap.xml · rss.xml")
