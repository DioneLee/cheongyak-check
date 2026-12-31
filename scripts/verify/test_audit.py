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
