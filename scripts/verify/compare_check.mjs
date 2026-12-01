// 읽기 대조 요약 검사: node scripts/verify/compare_check.mjs
import assert from 'node:assert/strict';
import { amounts, report } from '../compare_report.mjs';
assert.deepEqual([...amounts('청년 2억 5,100만원 이하 · 251백만원 · 3,813,363원 · 100% · 4,542만원')], [25100, 4542, 381.3363, '100%']);   // 만원으로 · 같은 금액은 하나
const L = o => JSON.stringify({ at: '2026-12-01 10:00', id: 'a', from: 'gemini-3.6-flash', to: 'claude-opus-5-5', lists: {}, changed: {}, ...o });
assert.match(report([L({ changed: { asset: ['총자산 2억 5,100만원 이하', '251백만원 이하'] } })]), /확인할 것 0건/);   // 단위만 다름
assert.match(report([L({ changed: { contact: ['02-1', '센터 02-1 (월~금 10:00)'] } })]), /확인할 것 0건/);   // 문의는 안 봄
assert.match(report([L({ changed: { asset: ['3,450만원 이하', '34,500만원 이하'] } })]), /숫자 다름 · 자산: "3,450만원 이하" → "34,500만원 이하"/);
assert.match(report([L({ lists: { supply: [3, 1] } }), L({ id: 'b', at: '2026-12-01 11:00' })]), /비교 2건 · 확인할 것 1건[\s\S]*줄어든 목록: 주택형 3→1/);
assert.match(report([L({ lists: { supply: [3, 1] } }), L({})]), /확인할 것 0건/);   // 공고마다 마지막 비교만
console.log('compare_check 5개 모두 OK');
