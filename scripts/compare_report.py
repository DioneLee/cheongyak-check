# Gemini ↔ Claude(또는 lite ↔ 첫 모델) 읽기 차이 요약 → docs/work/대조.md (compare_report.mjs 를 Python 으로 옮김 · AI 안 씀 · feed.yml 이 실행마다 다시 만듦)
# 말만 다른 칸은 빼고, 사람이 봐야 할 것만: 숫자가 달라진 한 줄 칸 · 다시 읽었더니 줄어든 목록
import json, math, re
from pathlib import Path
from jsfmt import js_str, truthy, to_fixed, locale_key

def num(x):   # +String(x).replace(/,/g, '')
    try: return float(js_str(x).replace(',', ''))
    except ValueError: return math.nan
def key(v): return 'NaN' if isinstance(v, float) and math.isnan(v) else v   # Set 은 NaN 끼리 같다고 봄

# 금액(만원으로)·비율(%)만 뽑아 비교: '2억 5,100만원' = '251백만원' = 25100 · '3,813,363원' = 381.3363
def amounts(s):
    out = {}; add = lambda v: out.setdefault(key(v), v)
    t = js_str(s)
    def eok(m): add(num(m[1]) * 10000 + (num(m[2]) if m[2] else 0)); return ' '
    def unit(m): add(to_fixed(num(m[1]) * {'백만': 100, '천만': 1000, '만': 1}[m[2]], 4)); return ' '
    def won(m): add(to_fixed(num(m[1]) / 10000, 4)); return ' '
    t = re.sub(r'([0-9][0-9,]*)\s*억\s*(?:([0-9][0-9,]*)\s*만)?\s*원?', eok, t)
    t = re.sub(r'([0-9][0-9,.]*)\s*(백만|천만|만)\s*원?', unit, t)
    t = re.sub(r'([0-9][0-9,]*)\s*원', won, t)
    for m in re.finditer(r'([0-9][0-9.]*)\s*%', t): add(f'{js_str(num(m[1]))}%')
    return list(out.values())

def lost(a, b): m = {key(x) for x in amounts(b)}; return any(key(x) not in m for x in amounts(a))   # 예전 금액·비율이 새 값에 없음 (덧붙인 정보는 무시)
MONEY = ['income', 'asset', 'car']   # 판정에 쓰는 돈 기준만
NAME = {'target': '대상', 'income': '소득', 'asset': '자산', 'car': '자동차', 'apply': '신청', 'contact': '문의', 'addr': '주소', 'eligibility': '자격', 'special': '유의 사항', 'supply': '주택형', 'schedule': '일정', 'costs': '비용'}
def T(v): return 'null' if v is None else js_str(v)
def U(x, k): return T(x[k]) if k in x else 'undefined'   # 템플릿에서 없는 칸
NONE = object()   # Map 키 undefined

def report(lines):
    last = {}   # 공고마다 가장 최근 비교만
    for l in lines:
        try: x = json.loads(l)
        except ValueError: continue
        if x is None: continue
        last[x.get('id', NONE) if isinstance(x, dict) else NONE] = x
    rows = []
    for x in sorted(last.values(), key=lambda x: locale_key((x.get('at') if isinstance(x, dict) else None) or ''), reverse=True):
        if not isinstance(x, dict): continue
        nums = [f'{NAME.get(k) or k}: "{T(a)}" → "{T(b)}"' for k, (a, b) in (x.get('changed') or {}).items() if k in MONEY and lost(a, b)]
        fewer = [f'{NAME.get(k) or k} {T(a)}→{T(b)}' for k, (a, b) in (x.get('lists') or {}).items() if b < a]
        if nums or fewer:
            rows.append(f"- `{U(x, 'id')}` ({U(x, 'at')} · {x.get('from') or 'lite'} → {x.get('to') or '첫 모델'})"
                        + (f" · 줄어든 목록: {', '.join(fewer)}" if fewer else '') + ''.join(f'\n  - 숫자 다름 · {s}' for s in nums))
    return ("# 읽기 대조 (자동 · scripts/compare_report.mjs)\n\n같은 공고를 다른 모델로 다시 읽었을 때 사람이 확인할 만한 차이만 모았다 (공고마다 마지막 비교). 소득·자산·자동차 기준에서 예전 숫자가 사라진 경우와 줄어든 목록만 (말투·덧붙인 정보는 뺌).\n"
            "'줄어든 목록'은 예전 값이 유지됐을 수 있음(mergeDetail). 원문을 보고 틀린 쪽을 고치려면 상세 파일을 직접 고치거나 다시 읽기.\n\n"
            f"비교 {len(last)}건 · 확인할 것 {len(rows)}건\n\n{chr(10).join(rows) or '- 없음'}\n")

if __name__ == '__main__':
    root = Path(__file__).resolve().parent.parent; src = root / 'feed/detail/_compare.jsonl'
    md = report([l for l in src.read_text('utf-8').split('\n') if l] if src.exists() else [])
    (root / 'docs/work/대조.md').write_bytes(md.encode('utf-8')); print(md.split('\n')[4])
