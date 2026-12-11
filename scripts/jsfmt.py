# Node 판과 결과를 글자 하나까지 같게 만드는 작은 도우미 (수집 Python 이전 · docs/design/Python이전.md)
# JS 의 String() · Math.round · toFixed · localeCompare · toLocaleString('ko-KR') · 문자열 길이(UTF-16) 를 흉내 낸다
from decimal import Decimal, ROUND_HALF_UP
import math

def js_str(v):   # String(v ?? '') 와 같게
    if v is None: return ''
    if v is True: return 'true'
    if v is False: return 'false'
    if isinstance(v, float):
        if math.isnan(v): return 'NaN'
        if v.is_integer() and abs(v) < 1e21: return str(int(v))
        return repr(v)
    if isinstance(v, list): return ','.join(js_str(x) for x in v)
    if isinstance(v, dict): return '[object Object]'
    return str(v)

def truthy(v):   # JS 참 거짓 ([] {} 는 참)
    return not (v is None or v is False or v == '' or (isinstance(v, (int, float)) and not isinstance(v, bool) and (v == 0 or v != v)))

def js_round(v): return v if v != v or v in (math.inf, -math.inf) else math.floor(v + 0.5)   # Math.round (0.5 는 올림 · NaN 은 NaN)
def js_max(*a): return math.nan if any(x != x for x in a) else max(a)   # Math.max (NaN 이 섞이면 NaN)
def to_fixed(v, n):   # +(v).toFixed(n) — 이진 값 그대로 반올림, 동률이면 큰 쪽
    return float(Decimal(v).quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP))
def comma(n): return f'{n:,}'   # 정수 toLocaleString('ko-KR')

def slice16(s, n):   # s.slice(0, n) — JS 는 UTF-16 단위로 센다 · 이모지 반쪽에서 잘리면 파일에는 U+FFFD 로 써짐
    out, k = [], 0
    for c in s:
        w = 2 if ord(c) > 0xFFFF else 1
        if k + w > n:
            if k < n: out.append('�')
            break
        out.append(c); k += w
    return ''.join(out)

# localeCompare 순서 (Node ICU · 'ko' 또는 이 PC 기본 ko-KR): 공백·구두점 < 기호 < 숫자 < 한글(자모 → 음절) < 라틴 글자 · 대소문자는 같은 자리, 같으면 소문자 먼저
# (2026-12-11 Node 로 뽑은 순서 · Actions 의 기본 언어(en)에서는 한글이 라틴 뒤라서, 기본 언어로 비교하는 곳(공고 id·날짜)은 ASCII 만 들어옴)
_ORDER = " _-,;:!?.·'\"()[]{}@*/\\&#%`^+<=>|~$0123456789"
_RANK = {c: k for k, c in enumerate(_ORDER)}
def _rank(c):
    o = ord(c)
    if c in _RANK: return _RANK[c]
    if 0x3131 <= o <= 0x318E: return 100 + o - 0x3131
    if 0xAC00 <= o <= 0xD7A3: return 300 + o - 0xAC00
    if 'a' <= c.lower() <= 'z' and c.isascii(): return 20000 + ord(c.lower())
    return 30000 + o
def locale_key(s):
    s = s or ''
    return (tuple(_rank(c) for c in s), tuple(c.isupper() for c in s))

_WS = ' \t\n\r\x0b\x0c                 　﻿'
def js_trim(s): return js_str(s).strip(_WS)   # String.prototype.trim (BOM·줄 바꿈 포함)

def js_num(v):   # Number(v) / +v
    if v is None: return 0.0
    if isinstance(v, bool): return float(v)
    if isinstance(v, (int, float)): return float(v)
    s = js_trim(v)
    if s == '': return 0.0
    if '_' in s or s.lower().lstrip('+-').startswith(('0x', '0o', '0b')) and s[0] in '+-': return math.nan
    try:
        if s.lower().startswith(('0x', '0o', '0b')): return float(int(s, 0))
        if s.lower().lstrip('+-') in ('inf', 'infinity', 'nan') and s.lstrip('+-') != 'Infinity': return math.nan
        return float(s)
    except ValueError: return math.nan

def date_ms(s):   # Date.parse('YYYY-MM-DD') — UTC 자정 · 31일까지는 다음 달로 넘김(V8: 2026-02-31 → 3월 3일) · 그 밖 모양은 NaN
    import re, datetime
    m = re.fullmatch(r'([0-9]{4})-([0-9]{2})-([0-9]{2})', js_str(s))
    if not m or not 1 <= int(m[2]) <= 12 or not 1 <= int(m[3]) <= 31: return math.nan
    d = datetime.date(int(m[1]), int(m[2]), 1) + datetime.timedelta(days=int(m[3]) - 1)
    return (d - datetime.date(1970, 1, 1)).days * 86400000

def _norm(v):   # JSON.stringify 와 같은 모양: 정수인 실수는 정수로 · NaN/Infinity 는 null · 정수 같은 키('1','2')는 앞에 숫자 순서로
    if isinstance(v, bool) or v is None or isinstance(v, (int, str)): return v
    if isinstance(v, float): return None if v != v or v in (math.inf, -math.inf) else int(v) if v.is_integer() and abs(v) < 1e21 else v
    if isinstance(v, (list, tuple)): return [_norm(x) for x in v]
    if isinstance(v, dict):
        idx = sorted((k for k in v if isinstance(k, str) and (k == '0' or (k[:1] in '123456789' and k.isdigit() and k.isascii())) and int(k) < 4294967295), key=int)
        return {k: _norm(v[k]) for k in [*idx, *(k for k in v if k not in idx)] if v[k] is not _UNDEF}
    return v
_UNDEF = object()   # JSON 에서 빠지는 값 (JS undefined)
def js_json(v, indent=None):   # JSON.stringify(v, null, indent)
    import json
    return json.dumps(_norm(v), ensure_ascii=False, indent=indent, separators=(',', ': ') if indent else (',', ':'))

def fixed(v, n):   # (v).toFixed(n) 글자 — 이진 값 그대로, 동률이면 큰 쪽
    return format(Decimal(v).quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP), 'f')
