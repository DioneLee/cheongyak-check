// 연말정산 공제 계산 검사: node scripts/verify/tax_check.mjs
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const T = createRequire(import.meta.url)('../../lib/tax.js');
let ok = 0; const t = (n, f) => { f(); ok++; console.log('OK', n); };
const B = { pay: 4000, house: 'none', role: 'head', headUses: '?', rentMonth: 50, rentN: 12, addr: 'yes', size: 'yes', contract: 'me', apart: false, subPaid: 300, paper: 'yes', cancel: false };
const c = o => T.calc({ ...B, ...o }), near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, `${a} ≠ ${b}`);
t('기본 예: 총급여 4,000 · 월세 50×12 → 102만 · 청약 300 → 120만 공제 · 세금 7.2~18만', () => { const r = c({}); assert.equal(r.rent.s, 'ok'); near(r.rent.max, 102); assert.equal(r.sub.s, 'ok'); near(r.sub.cut, 120); near(r.sub.save[0], 7.2); near(r.sub.save[1], 18); });
t('공제율 경계: 5,500 → 17% · 5,501 → 15% · 8,000 가능 · 8,001 불가', () => { near(c({ pay: 5500 }).rent.rate, .17); near(c({ pay: 5501 }).rent.rate, .15); assert.equal(c({ pay: 8000 }).rent.s, 'ok'); const r = c({ pay: 8001 }).rent; assert.equal(r.s, 'no'); assert.equal(r.max, 0); });
t('한도: 월세 100×12 → 1,000만까지 170만 · 청약 500 → 300까지', () => { near(c({ rentMonth: 100 }).rent.max, 170); near(c({ subPaid: 500 }).sub.cut, 120); });
t('청약 총급여 경계: 7,000 가능 · 7,001 불가', () => { assert.equal(c({ pay: 7000 }).sub.s, 'ok'); assert.equal(c({ pay: 7001 }).sub.s, 'no'); });
t('무주택 시점: 올해 팔았으면 월세는 가능 · 청약은 불가 · 12/31 보유는 둘 다 불가 · 모름은 확인', () => { const s = c({ house: 'sold' }), o = c({ house: 'own' }), q = c({ house: '?' }); assert.deepEqual([s.rent.s, s.sub.s, o.rent.s, o.sub.s, q.rent.s, q.sub.s], ['ok', 'no', 'no', 'no', 'chk', 'chk']); });
t('세대원: 청약 불가 · 월세는 세대주가 공제 안 받을 때만 · 배우자는 청약 가능', () => { assert.equal(c({ role: 'member', headUses: 'no' }).sub.s, 'no'); assert.equal(c({ role: 'member', headUses: 'no' }).rent.s, 'ok'); assert.equal(c({ role: 'member', headUses: 'yes' }).rent.s, 'no'); assert.equal(c({ role: 'spouse', headUses: '?' }).rent.s, 'chk'); assert.equal(c({ role: 'spouse' }).sub.s, 'ok'); });
t('전입신고 안 함·집 요건 밖·남이 계약 → 불가 · 가족 계약·따로 사는 부부 → 확인', () => { for (const o of [{ addr: 'no' }, { size: 'no' }, { contract: 'other' }]) assert.equal(c(o).rent.s, 'no'); for (const o of [{ contract: 'family' }, { apart: true }, { addr: '?' }, { size: '?' }]) assert.equal(c(o).rent.s, 'chk'); });
t('무주택 확인서 안 냄·해지 → 확인 · 낸 돈이 없으면 결과 없음', () => { assert.equal(c({ paper: 'no' }).sub.s, 'chk'); assert.equal(c({ cancel: true }).sub.s, 'chk'); assert.equal(c({ rentMonth: 0 }).rent, null); assert.equal(c({ subPaid: 0 }).sub, null); });
t('결과 글: 낸 세금보다 많이 못 받는다는 안내가 늘 있음 · 불가면 금액 없음', () => { assert.ok(T.html(c({})).includes('이미 낸 세금보다 많이')); assert.ok(!T.html(c({ pay: 9000 })).includes('최대')); });
console.log(`tax_check ${ok}/9`);
