# 매시간 점검 도우미 검사: python -m pytest scripts/verify/test_audit.py -q
import sys
from datetime import date, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit as A
def it(id_, **o): return {'id': id_, 'title': id_, 'region': '서울 강남구', 'url': 'u', 'from': '2027-01-01', 'to': '2027-01-05', **o}

def test_todo(tmp_path):
    L = [it('b', to='2027-01-09'), it('a'), it('done', to='2026-12-30'), it('busan', region='부산'), it('closed', closed=True)]
    assert [i['id'] for i in A.todo(L, {}, '2027-01-02', tmp_path)] == ['a', 'b']   # 마감 가까운 순
    ck = {i['id']: {'sig': A.sig(i, tmp_path)} for i in L}; assert A.todo(L, ck, '2027-01-02', tmp_path) == []
    L[0]['to'] = '2027-01-10'; assert [i['id'] for i in A.todo(L, ck, '2027-01-02', tmp_path)] == ['b']   # 바뀌면 다시
    x = {i['id']: {'sig': A.sig(i, tmp_path), 'r': '원문못엶', 'at': '2027-01-02 09:00'} for i in L}; go = lambda h: len(A.todo(L, x, '2027-01-02', tmp_path, datetime(2027, 1, 2, h))); assert (go(14), go(15)) == (0, 2)   # 원문을 못 열었으면 6시간 뒤 다시
    (tmp_path / 'feed/detail').mkdir(parents=True); (tmp_path / 'feed/detail/a.json').write_text('{"src":"x"}', 'utf-8'); assert 'a' in [i['id'] for i in A.todo(L, ck, '2027-01-02', tmp_path)]   # 원문이 바뀌면 다시

def test_reports(tmp_path):
    s = date(2026, 12, 31); r = lambda *a: A.reports(datetime(*a), tmp_path, s)
    assert r(2026, 12, 31, 10) == [] and r(2026, 12, 31, 23) == ['일일/2026-12-31.md'] and r(2027, 1, 1, 0) == ['일일/2026-12-31.md']
    assert r(2027, 1, 3, 22) == ['일일/2027-01-02.md'] and r(2027, 1, 3, 23) == ['일일/2027-01-02.md', '일일/2027-01-03.md', '주간/2026-W53.md'] and '주간/2026-W53.md' in r(2027, 1, 5, 9)
    (tmp_path / '일일').mkdir(); (tmp_path / '일일/2026-12-31.md').write_text('x'); assert r(2027, 1, 1, 0) == []

def test_map_needed():   # 지도와 관계없는 변경만 지도 검사를 건너뜀
    H = '<style>\n.a{}\n</style>\n<script src="lib/points.js?v=1"></script>\n// ---------- 공통 ----------\nconst x = 1;\nfunction renderFeed() {\n  a();\n}\nconst y = 1;\n// ---------- 지도로 보기 (x) ----------\nconst z = 1;\n// ---------- AI ----------\nconst q = 1;'
    go = lambda k, fs=(): bool(A.map_reasons(['index.html', *fs], H, H, f'@@ -{k} +{k} @@'))
    assert [go(k) for k in (2, 4, 6, 8, 10, 12, 14)] == [True, False, False, True, False, True, False]   # CSS · 버전 · 일반 · 목록 함수 · 일반 · 지도 · AI
    assert A.map_reasons(['lib/points.js', 'sw.js', '_headers', 'docs/a.md', 'scripts/verify/check.py', 'scripts/feed.py'], '', '', '') == []
    for f in ('lib/feed-tools.js', 'scripts/verify/map_check.py', 'feed/stations.json', 'scripts/danji.py', 'scripts/audit.py', 'new.js'): assert A.map_reasons([f], '', '', '') == [f]
    assert A.map_reasons(['index.html'], 'a\nb', 'a\nc', '@@ -2 +2 @@')   # 지도 구역을 못 찾으면 늘 필요
