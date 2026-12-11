// 공고 받기 응답 녹화 (Python 판 비교 기간용 · feed.yml: node --import ./scripts/verify/record.mjs scripts/feed.mjs)
// RECORD_FILE 이 있을 때만 켜짐. 출처 읽기에 쓰는 요청(공식 API·SH 목록·청년안심 목록/상세·엘리스 목록·robots.txt)만 응답마다 한 줄 JSON 으로 덧붙인다.
// 운영 실행을 절대 깨지 않는다: 최상위·녹화 코드는 전부 try/catch · 녹화 Promise 는 전부 .catch · 응답은 기다리지 않고 바로 돌려주고 녹화는 뒤에서 (clone)
// 빼는 것: Gemini·Claude 호스트 · PDF(주소·content-type 으로, 본문 읽기 전) · 요청 헤더는 아예 저장 안 함
// 키 지우기: DATA_GO_KR_KEY 의 원문·디코딩·인코딩 모양 전부 + 키의 영숫자 조각(6자 이상) + 주소·본문의 serviceKey/ServiceKey/service_key/key= 값 → *** (주소·요청 본문·응답 본문 모두)
// 재생·비교: python3 scripts/verify/compare_live.py
import { appendFileSync, writeFileSync } from 'node:fs';
try { if (process.env.RECORD_FILE) setup(process.env.RECORD_FILE); } catch { /* 녹화를 못 켜도 본 실행은 그대로 */ }

function setup(FILE) {
  const raw = (process.env.DATA_GO_KR_KEY || '').trim(), forms = new Set();
  let dec = raw; try { if (/%[0-9A-Fa-f]{2}/.test(raw)) dec = decodeURIComponent(raw); } catch { /* 그대로 */ }
  for (const k of [raw, dec]) { if (!k) continue; forms.add(k); try { forms.add(encodeURIComponent(k)); } catch { } try { forms.add(encodeURI(k)); } catch { } try { forms.add(new URLSearchParams({ k }).toString().slice(2)); } catch { } }
  for (const k of [raw, dec]) for (const part of String(k).split(/[^A-Za-z0-9]+/)) if (part.length >= 6) forms.add(part);   // 일부만 인코딩된 모양도 키의 영숫자 조각(6자 이상)은 못 남게
  const keys = [...forms].filter(k => k.length >= 6).sort((a, b) => b.length - a.length);
  const mask = s => { let t = String(s ?? ''); for (const k of keys) t = t.split(k).join('***'); return t.replace(/([?&](?:service_?key|key)=)[^&\s"'<>]*/gi, '$1***'); };
  const SKIP = new Set(['generativelanguage.googleapis.com', 'api.anthropic.com']);
  const want = u => !SKIP.has(u.hostname) && !/\.pdf$|fileDown|download/i.test(u.pathname) && (u.pathname === '/robots.txt' || u.hostname === 'apis.data.go.kr'
    || (u.hostname === 'www.i-sh.co.kr' && u.pathname.endsWith('/list.do')) || (u.hostname === 'soco.seoul.go.kr' && /\/(bbsListJson\.json|view\.do)$/.test(u.pathname))
    || (u.hostname === 'www.elyes.co.kr' && u.pathname === '/post/data/recruit/list'));
  const put = o => { try { appendFileSync(FILE, JSON.stringify(o) + '\n'); } catch { /* 못 써도 본 실행은 그대로 */ } };
  try { writeFileSync(FILE, JSON.stringify({ start: Date.now() }) + '\n'); } catch { }
  const orig = globalThis.fetch;
  globalThis.fetch = function (url, o) {
    let rec = null;
    try { const u = new URL(String(url instanceof Request ? url.url : url)); if (want(u)) rec = { m: o?.method || 'GET', u: mask(u.href), b: mask(o?.body ?? '') }; } catch { rec = null; }
    const p = orig.apply(this, arguments);
    if (rec) {
      try {
        Promise.resolve(p).then(r => {   // 이 처리가 호출한 쪽보다 먼저 붙어서, 본문을 읽기 전에 clone 한다
          try { if (/pdf|octet-stream/i.test(r.headers.get('content-type') || '')) return; r.clone().text().then(t => put({ ...rec, s: r.status, t: mask(t) })).catch(() => {}); } catch { }
        }, e => { try { put({ ...rec, err: e?.cause?.code || e?.name || 'network' }); } catch { } }).catch(() => {});
      } catch { }
    }
    return p;
  };
}
