# 공고 페이지·읽기 대조 검사 (임시 폴더에만 씀): python -m pytest scripts/verify/test_pages.py -q
# pages_check.mjs · compare_check.mjs 와 같은 항목 + 실제 피드로 Node 판과 만든 파일이 같은지 (Node 판을 지우면 *_same_as_node 도 지운다)
import json, random, re, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'scripts'))
import pages as D
from pages import build, SITE
from compare_report import amounts, report
from jsfmt import locale_key, slice16

def it(id_, **o): return {'id': id_, 'org': 'SH', 'title': f'공고 {id_}', 'region': '서울 강서구', 'kind': '행복주택', 'posted': '2026-11-20', 'from': '2026-11-25', 'to': '2026-12-05', 'startOnly': False, 'url': 'https://example.org/a?b=1&c=2', 'direct': False, 'detail': False, **o}
def setup(root):
    (root / 'feed/detail').mkdir(parents=True); (root / 'n').mkdir()
    (root / 'feed/detail/a.json').write_text(json.dumps({'id': 'a', 'read': '2026-11-21', 'target': '만 19~39세 <미혼> 청년', 'eligibility': ['무주택'], 'easy': {'summary': '쉬운 <말> 요약', 'who': '청년께 맞아 보여요', 'watch': ['소득 확인']}, 'income': '100% 이하', 'asset': None, 'car': None, 'supply': [{'type': '401호', 'area': '34㎡', 'units': None, 'price': None, 'movein': None}], 'schedule': [{'label': '접수', 'date': '2026.11.25'}], 'costs': [], 'special': []}, ensure_ascii=False), 'utf-8')
    (root / 'n/old.html').write_text('x')
    feed(root, [it('a', detail=True, posted='2026-11-19'), it('b', org='엘리스', direct=True, kind='민간임대', title='[어바니엘] 공실 & 모집')])
def feed(root, items): (root / 'feed/notices.json').write_text(json.dumps({'items': items}, ensure_ascii=False), 'utf-8')

def test_pages(tmp_path):
    root = tmp_path; setup(root); r = build(root); read = lambda p: (root / p).read_text('utf-8')
    assert r == {'pages': 2, 'details': 1} and sorted(f.name for f in (root / 'n').glob('*.html')) == ['a.html', 'b.html', 'index.html']
    # 사이트링크 후보 목록 페이지 (2026-12-21): 기관별 · 단지 직접 · 단지 목록 · 점수계산 · 모든 목록에 같은 메뉴 · sitemap 에 들어감
    assert 'href="/n/b"' in read('n/danji/index.html') and 'href="/n/a"' not in read('n/danji/index.html') and 'href="/n/a"' in read('n/sh/index.html') and '지금은 올라온 공고가 없어요' in read('n/youth/index.html')
    assert all('<ul class="sect">' in read(p) and 'og:site_name' in read(p) for p in ['n/index.html', 'n/lh/index.html', 'danji/index.html', 'calc/index.html']) and 'href="/#diag"' in read('calc/index.html')
    assert all(f'<loc>https://seoul-cheongyak-check.pages.dev/{p}</loc>' in read('sitemap.xml') for p in ['n/youth/', 'n/lh/', 'n/sh/', 'n/danji/', 'danji/', 'calc/'])
    # 청약 안내 · 검색 제외 (2026-12-29): 안내 5개 + 목록이 sitemap 에 · 관련 공고 이어 줌 · 세부 조건 없는 공고(b)는 noindex + sitemap 에서 빠짐
    gs = D.guides(); assert len(gs) == 5 and all(f'<loc>{SITE}guide/{g["slug"]}</loc><lastmod>{g["checked"]}</lastmod>' in read('sitemap.xml') and f'href="/guide/{g["slug"]}"' in read('guide/index.html') for g in gs)
    assert 'href="/n/a"' in read('guide/happy-vs-purchase.html') and '청약 안내' in read('guide/priority.html').split('BreadcrumbList')[1].split('</script>')[0] and 'href="/guide/"' in read('n/index.html')
    assert 'content="noindex"' in read('n/b.html') and 'content="noindex"' not in read('n/a.html') + read('n/index.html') + read('guide/index.html') and 'n/b<' not in read('sitemap.xml')
    # 지난 공고 보관 (2026-12-21): 피드에서 빠져도 페이지·보관 목록 그대로 · 마감 달별 모음 · 달 목록 · sitemap
    feed(root, [it('a', detail=True, posted='2026-11-19')]); build(root)
    assert (root / 'n/b.html').exists() and 'href="/n/b"' in read('n/2026-12/index.html') and '2026년 12월 마감 공고</a> <span class="muted">· 2건' in read('n/past/index.html')
    assert [a['id'] for a in json.loads(read('feed/archive.json'))['items']] == ['a', 'b'] and 'href="/n/b"' not in read('n/index.html')
    feed(root, [it('a', detail=True, posted='2026-11-19'), it('b', org='엘리스', direct=True, kind='민간임대', title='[어바니엘] 공실 & 모집')]); build(root)
    h = read('n/a.html')
    for s in ['만 19~39세 &lt;미혼&gt; 청년', '<li>무주택</li>', '100% 이하', '401호', '2026.11.25', '자동으로 읽어 정리한 요약', '한눈에 보기', '쉬운 &lt;말&gt; 요약', '이런 분께 맞아 보여요', '<li>소득 확인</li>', 'AI 가 쉬운 말로 다시 정리한 것']: assert s in h, s
    assert '<h2>비용</h2>' not in h and '<th>입주</th>' not in h and '<meta name="description" content="쉬운 &lt;말&gt; 요약 청년께 맞아 보여요">' in h
    b = read('n/b.html'); assert '한눈에 보기' not in b and '아직 정리하지 못했어요' in b and '엘리스 (단지 직접 모집)' in b and '[어바니엘] 공실 &amp; 모집' in b
    assert f'<link rel="canonical" href="{SITE}n/a">' in h and 'href="/#n/a"' in h and 'href="https://example.org/a?b=1&amp;c=2"' in h
    assert all(not re.search(r'<script(?![^>]*application/ld\+json)', f.read_text('utf-8'), re.I) and 'BreadcrumbList' in f.read_text('utf-8') for f in [*(root / 'n').rglob('*.html'), root / 'danji/index.html', root / 'calc/index.html'])
    s = read('sitemap.xml'); assert '.html' not in s and f'<loc>{SITE}privacy</loc>' in s and f'<loc>{SITE}n/</loc>' in s
    assert f'<loc>{SITE}n/a</loc><lastmod>2026-11-21</lastmod>' in s and f'{SITE}n/b<' not in s
    x = read('rss.xml'); assert x.index('/n/b<') < x.index('/n/a<') and '<pubDate>Thu, 19 Nov 2026 00:00:00 GMT</pubDate>' in x
    before = read('n/a.html') + s + x; build(root); assert read('n/a.html') + read('sitemap.xml') + read('rss.xml') == before   # 같은 피드면 같은 파일
    H = '\n'.join(['<p>앞</p>', '<!-- 공고 링크 시작: x -->', '<ul><li>옛것</li></ul>', '<!-- 공고 링크 끝 -->', '<p>뒤</p>'])
    (root / 'index.html').write_text(H, 'utf-8'); build(root); L = read('index.html').split('\n')
    assert L[0] == '<p>앞</p>' and L[2].startswith('<ul><li><a href="/n/b">[어바니엘] 공실 &amp; 모집</a></li><li><a href="/n/a">') and L[-1] == '<p>뒤</p>' and '옛것' not in read('index.html')
    many = [{'id': f'x{k}', 'title': f't{k}'} for k in range(25)]; assert D.home_links(H, many).count('href="/n/') == 20 and D.home_links('표시 없음', many) == '표시 없음'
    feed(root, [it('b')]); build(root); assert (root / 'n/a.html').exists() and 'n/a<' in read('sitemap.xml')   # 피드에서 빠져도 공고 페이지는 지우지 않음 (2026-12-21 사용자)

def test_income_line():
    L, I = D.income_line, it('i')
    c = L(I, {'income': '도시근로자 월평균소득 100%(1순위)·120%(3순위)'})
    assert '100% → 1인 약 월 381만 원 · 2인 약 월 587만 원 이하' in c and '120% → 1인 약 월 458만 원 · 2인 약 월 704만 원 이하' in c and '2025년도' in c and '공고 원문이 우선' in c
    st = L({**I, 'cr': {'c': [{'k': 'income', 'pct': 100, 'amt': {'1': 458, '2': 645, '3': 817}}]}}, {'income': '도시근로자 월평균소득 100% 이하 (1인 4,576,036원)'})
    assert '공고 기준 1인 약 월 458만 원 · 2인 약 월 645만 원 이하' in st and '381' not in st and '3인' not in st
    for inc in ['최초 모집공고 따름', '도시근로자 월평균소득 기준', '기준중위소득 50% 이하 (도시근로자 아님)', '수급자 또는 차상위계층', None]: assert L(I, {'income': inc}) == ''

def test_compare():
    assert amounts('청년 2억 5,100만원 이하 · 251백만원 · 3,813,363원 · 100% · 4,542만원') == [25100, 4542, 381.3363, '100%']
    Lj = lambda **o: json.dumps({'at': '2026-12-01 10:00', 'id': 'a', 'from': 'gemini-3.6-flash', 'to': 'claude-opus-5-5', 'lists': {}, 'changed': {}, **o})
    assert '확인할 것 0건' in report([Lj(changed={'asset': ['총자산 2억 5,100만원 이하', '251백만원 이하']})])
    assert '확인할 것 0건' in report([Lj(changed={'contact': ['02-1', '센터 02-1 (월~금 10:00)']})])
    assert '숫자 다름 · 자산: "3,450만원 이하" → "34,500만원 이하"' in report([Lj(changed={'asset': ['3,450만원 이하', '34,500만원 이하']})])
    r = report([Lj(lists={'supply': [3, 1]}), Lj(id='b', at='2026-12-01 11:00')]); assert '비교 2건 · 확인할 것 1건' in r and '줄어든 목록: 주택형 3→1' in r
    assert '확인할 것 0건' in report([Lj(lists={'supply': [3, 1]}), Lj()])

def node(code, data=None):
    return subprocess.run(['node', '--input-type=module', '-e', code], input=json.dumps(data) if data is not None else '', capture_output=True, text=True, encoding='utf-8', cwd=ROOT, check=True).stdout

def test_helpers_same_as_node():   # localeCompare 순서 · slice(0,160) · INCOME_TABLE 같은 값
    rnd = random.Random(5); ch = 'aAbBzZ09_-.~ '   # id·날짜는 ASCII 뿐 (한글 순서는 Node 기본 언어에 따라 달라짐: 이 PC ko · Actions en)
    ws = [''.join(rnd.choice(ch) for _ in range(rnd.randint(0, 6))) for _ in range(400)]
    js = json.loads(node("import { readFileSync } from 'node:fs'; const w = JSON.parse(readFileSync(0, 'utf8')); console.log(JSON.stringify([[...w].sort((a, b) => a.localeCompare(b)), ['😀'.repeat(90), 'a' + '😀'.repeat(90)].map(s => s.slice(0, 160))]))", ws))
    assert sorted(ws, key=locale_key) == js[0]
    assert [slice16(s, 160) for s in ['😀' * 90, 'a' + '😀' * 90]] == [s.replace('\ud83d', '�') for s in js[1]]
    assert json.loads(node("import { INCOME_TABLE } from './scripts/detail.mjs'; console.log(JSON.stringify(INCOME_TABLE))")) == D.INCOME_TABLE

def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in [*root.glob('n/**/*.html'), *root.glob('guide/*.html'), root / 'feed/archive.json', root / 'danji/index.html', root / 'calc/index.html', root / 'sitemap.xml', root / 'rss.xml', root / 'index.html', root / 'docs/work/대조.md'] if p.exists()}
def test_real_feed_same_as_node(tmp_path):   # 지금 저장소의 진짜 공고·상세로 두 판을 돌려 만든 파일을 바이트 단위로 비교
    out = {}
    for lang in ('node', 'py'):
        r = tmp_path / lang
        shutil.copytree(ROOT / 'feed/detail', r / 'feed/detail', ignore=shutil.ignore_patterns('*.DOCX', '*.docx')); shutil.copy(ROOT / 'feed/notices.json', r / 'feed/notices.json'); shutil.copy(ROOT / 'feed/danji.json', r / 'feed/danji.json'); shutil.copy(ROOT / 'feed/archive.json', r / 'feed/archive.json')
        shutil.copytree(ROOT / 'n', r / 'n', ignore=shutil.ignore_patterns('*.DOCX', '*.docx'), dirs_exist_ok=True)
        (r / 'docs/work').mkdir(parents=True); shutil.copy(ROOT / 'index.html', r / 'index.html')
        if lang == 'node':
            node(f"import {{ build }} from './scripts/pages.mjs'; import {{ report }} from './scripts/compare_report.mjs'; import {{ readFileSync, writeFileSync, existsSync }} from 'node:fs';"
                 f"const r = {json.dumps(str(r))}; build(r); const s = r + '/feed/detail/_compare.jsonl';"
                 f"writeFileSync(r + '/docs/work/대조.md', report(existsSync(s) ? readFileSync(s, 'utf8').split('\\n').filter(Boolean) : []));")
        else:
            build(r); s = r / 'feed/detail/_compare.jsonl'
            (r / 'docs/work/대조.md').write_bytes(report([l for l in s.read_text('utf-8').split('\n') if l] if s.exists() else []).encode())
        out[lang] = snapshot(r)
    assert len(out['py']) > 50 and out['py'].keys() == out['node'].keys()
    diff = [k for k in out['py'] if out['py'][k] != out['node'][k]]; assert not diff, diff[:5]
