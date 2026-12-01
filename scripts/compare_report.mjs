// Gemini ↔ Claude(또는 lite ↔ 첫 모델) 읽기 차이 요약 → docs/work/대조.md (AI 안 씀 · feed.yml 이 실행마다 다시 만듦 · 2026-12-01)
// 말만 다른 칸은 빼고, 사람이 봐야 할 것만: 숫자가 달라진 한 줄 칸 · 다시 읽었더니 줄어든 목록
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

// 금액(만원으로)·비율(%)만 뽑아 비교: '2억 5,100만원' = '251백만원' = 25100 · '3,813,363원' = 381.3363
const n = x => +String(x).replace(/,/g, '');
export function amounts(s) {
  const out = new Set(); let t = String(s ?? '');
  t = t.replace(/(\d[\d,]*)\s*억\s*(?:(\d[\d,]*)\s*만)?\s*원?/g, (_, a, b) => { out.add(n(a) * 10000 + (b ? n(b) : 0)); return ' '; });
  t = t.replace(/(\d[\d,.]*)\s*(백만|천만|만)\s*원?/g, (_, a, u) => { out.add(+(n(a) * ({ 백만: 100, 천만: 1000, 만: 1 })[u]).toFixed(4)); return ' '; });
  t = t.replace(/(\d[\d,]*)\s*원/g, (_, a) => { out.add(+(n(a) / 10000).toFixed(4)); return ' '; });
  t.replace(/(\d[\d.]*)\s*%/g, (_, a) => { out.add(`${+a}%`); return ' '; });
  return out;
}
const lost = (a, b) => { const m = amounts(b); return [...amounts(a)].some(x => !m.has(x)); };   // 예전 금액·비율이 새 값에 없음 (덧붙인 정보는 무시)
const MONEY = ['income', 'asset', 'car'];   // 판정에 쓰는 돈 기준만
const NAME = { target: '대상', income: '소득', asset: '자산', car: '자동차', apply: '신청', contact: '문의', addr: '주소', eligibility: '자격', special: '유의 사항', supply: '주택형', schedule: '일정', costs: '비용' };

export function report(lines) {
  const last = new Map();   // 공고마다 가장 최근 비교만
  for (const l of lines) { try { const x = JSON.parse(l); last.set(x.id, x); } catch {} }
  const rows = [];
  for (const x of [...last.values()].sort((a, b) => (b.at || '').localeCompare(a.at || ''))) {
    const num = Object.entries(x.changed || {}).filter(([k, [a, b]]) => MONEY.includes(k) && lost(a, b)).map(([k, [a, b]]) => `${NAME[k] || k}: "${a}" → "${b}"`);
    const fewer = Object.entries(x.lists || {}).filter(([, [a, b]]) => b < a).map(([k, [a, b]]) => `${NAME[k] || k} ${a}→${b}`);
    if (num.length || fewer.length) rows.push(`- \`${x.id}\` (${x.at} · ${x.from || 'lite'} → ${x.to || '첫 모델'})${fewer.length ? ` · 줄어든 목록: ${fewer.join(', ')}` : ''}${num.map(n => `\n  - 숫자 다름 · ${n}`).join('')}`);
  }
  return `# 읽기 대조 (자동 · scripts/compare_report.mjs)\n\n같은 공고를 다른 모델로 다시 읽었을 때 사람이 확인할 만한 차이만 모았다 (공고마다 마지막 비교). 소득·자산·자동차 기준에서 예전 숫자가 사라진 경우와 줄어든 목록만 (말투·덧붙인 정보는 뺌).\n'줄어든 목록'은 예전 값이 유지됐을 수 있음(mergeDetail). 원문을 보고 틀린 쪽을 고치려면 상세 파일을 직접 고치거나 다시 읽기.\n\n비교 ${last.size}건 · 확인할 것 ${rows.length}건\n\n${rows.join('\n') || '- 없음'}\n`;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const src = fileURLToPath(new URL('../feed/detail/_compare.jsonl', import.meta.url)), out = fileURLToPath(new URL('../docs/work/대조.md', import.meta.url));
  const md = report(existsSync(src) ? readFileSync(src, 'utf8').split('\n').filter(Boolean) : []);
  writeFileSync(out, md); console.log(md.split('\n')[4]);
}
