// 청년 순위·가점 검사: node scripts/verify/points_check.mjs (인터넷 안 씀)
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const P = createRequire(import.meta.url)('../../lib/points.js');
const me = (o = {}, pt = {}, yt = {}) => ({ a: { birth: '1998-05-01', income: 250 }, b: {}, hasCar: false, car: null, nw: { pre: false, married: '' }, ...o,
  yt: { appl: 'a', single: true, homeless: true, house: 'alone', parents: 500, asset: 3000, ...yt }, pt: { basic: 'none', np: '2', asset: 20000, house: 'none', dis: 'none', cnt: 24, ...pt } });
const c = (...a) => P.calc(me(...a), 'sh-315688');
let n = 0; const t = (name, f) => { f(); n++; console.log('OK', name); };
const inc = v => ({ a: { birth: '1998-05-01', income: v } });

t('원문을 확인한 공고 두 개만', () => { assert.ok(P.has('sh-315686') && P.has('sh-315688')); assert.ok(!P.has('sh-315491') && !P.has('toString')); });
t('설계 예: 본인 250 · 부모 500 · 부모 무주택 · 24회 → 2순위 5점', () => { const r = c(); assert.deepEqual([r.st, r.rank, r.score, r.hi, r.need.length], ['ok', 2, 5, 5, 0]); });
t('1순위: 수급·한부모 3점 · 차상위 0점 · 소득·자산은 안 봄', () => { const big = [inc(900), {}, { asset: 90000 }];
  for (const [b, s] of [['benefit', 8], ['single', 8], ['near', 5]]) { const r = c(big[0], { basic: b }, big[2]); assert.deepEqual([r.rank, r.score], [1, s]); } });
t('2순위 소득 경계: 3인 816.8429 · 2인 645.2897', () => {
  assert.equal(c(inc(250), {}, { parents: 566.8429 }).rank, 2); assert.equal(c(inc(250), {}, { parents: 566.85 }).rank, 3);
  assert.equal(c(inc(250), { np: '1' }, { parents: 395.2897 }).rank, 2); assert.equal(c(inc(250), { np: '1' }, { parents: 395.3 }).rank, 3); });
t('2순위 자산 경계: 본인+부모 34,500', () => { assert.equal(c({}, { asset: 31500 }).rank, 2); assert.equal(c({}, { asset: 31501 }).rank, 3); });
t('3순위 경계: 본인 457.6036 · 자산 25,100', () => { const over = { asset: 90000 };
  assert.equal(c(inc(457.6036), over).rank, 3); assert.equal(c(inc(457.7), over).st, 'no');
  assert.equal(c({}, over, { asset: 25100 }).rank, 3); assert.equal(c({}, over, { asset: 25101 }).st, 'no'); });
t('본인 소득이 1인 기준을 넘어도 부모와 합쳐 3인 기준 안이면 2순위', () => assert.equal(c(inc(500), {}, { parents: 300 }).rank, 2));
t('소득 50% 이하 3점: 순위에 맞는 가구원 수로', () => { const g = r => r.items.find(i => /50%/.test(i.t)).got;
  assert.equal(g(c(inc(100), {}, { parents: 308.4215 })), 3); assert.equal(g(c(inc(100), {}, { parents: 308.5 })), 0);
  assert.equal(g(c(inc(266.9354), { asset: 90000 })), 3); assert.equal(g(c(inc(267), { asset: 90000 })), 0); });
t('통장 횟수 5·6·11·12·23·24', () => assert.deepEqual([5, 6, 11, 12, 23, 24].map(k => c({}, { cnt: k }).items.at(-1).got), [0, 1, 1, 2, 2, 3]));
t('장애: 본인 2 · 부모 1', () => assert.deepEqual(['none', 'parent', 'me'].map(d => c({}, { dis: d }).score), [5, 6, 7]));
t('부모 정보를 모르면 2순위로 단정하지 않음', () => { const r = c({}, { np: '', asset: null }, { parents: null }); assert.deepEqual([r.st, r.rank], ['chk', null]); assert.match(r.head, /3순위는 돼 보이고, 2순위일 수도/);
  assert.match(c(inc(500), { asset: null }, { parents: 300 }).head, /2순위일 수 있어요/); });
t('부모가 안 계시면: 무주택 2점 인정 가능 · 2순위 기준은 SH 확인으로', () => { const r = c({}, { np: '0', house: '' }); assert.equal(r.rank, null); assert.equal(r.items[0].got, 2); assert.ok(r.need.some(x => /SH/.test(x.t))); });
t('고소득·해당 없음 → 어려움 / 해당 여부를 모르면 확인 필요 (판정 버그 재발 방지)', () => { assert.equal(c(inc(900)).st, 'no'); assert.equal(c(inc(900), { basic: '' }).st, 'chk'); });
t('기혼·집 있음·나이 밖 → 1순위 해당이어도 어려움', () => { const b = { basic: 'benefit' };
  assert.equal(c({}, b, { single: false }).st, 'no'); assert.equal(c({}, b, { homeless: false }).st, 'no'); assert.equal(c({ nw: { married: '2025-01-01' } }, b).st, 'no');
  assert.equal(c({ a: { birth: '1986-12-28', income: 1 } }, b).st, 'no'); assert.equal(c({ a: { birth: '1986-12-29', income: 1 } }, b).st, 'ok');
  assert.equal(c({ a: { birth: '2007-12-28', income: 1 } }, b).st, 'ok'); assert.equal(c({ a: { birth: '2007-12-29', income: 1 } }, b).st, 'no'); });
t('자동차 4,542 초과 → 2·3순위 안 됨 · 가액 모르면 확인 필요', () => { assert.equal(c({ hasCar: true, car: 4543 }).st, 'no'); assert.equal(c({ hasCar: true, car: 4542 }).rank, 2); assert.equal(c({ hasCar: true }).st, 'chk'); });
t('만점은 10점', () => { assert.equal(c({}, { basic: 'benefit', dis: 'me' }).score, 10); assert.equal(c(inc(100), { dis: 'me' }, { parents: 100 }).score, 10); });
t('임대료: 1순위 30% · 2·3순위 50%', () => { assert.match(c({}, { basic: 'near' }).rent, /30%/); assert.match(c().rent, /50%/); });
// 신혼부부 자격 (sh-315491 미리내집)
const fam = (a, b, nw = {}) => P.family({ a: { birth: '1984-05-01', income: a }, b: { income: b }, nw: { pre: false, married: '2024-12-01', homeless: true, kids: 0, fetus: false, others: 0, asset: 10000, ...nw } }, 'sh-315491');
t('신혼: 예전에 잘못 막던 세 부부가 모두 가능', () => { assert.deepEqual([fam(400, 400), fam(400, 0, { married: '2016-12-01' }), fam(200, 200)].map(r => [r.st, r.rank]), [['ok', '3순위'], ['ok', '5순위'], ['ok', '3순위']]); });
t('신혼: 소득 경계 — 외벌이 130% · 맞벌이 200% · 가구원 수 · 6인', () => {
  for (const [k, one, two] of [[0, 821.2778, 1231.9167], [1, 1061.8958, 1633.6858], [2, 1144.2863, 1760.4404], [3, 1212.5081, 1865.397], [4, 1287.8142, 1981.2526]]) {
    assert.equal(fam(one, 0, { kids: k }).st, 'ok'); assert.equal(fam(one + 0.01, 0, { kids: k }).st, 'no'); assert.equal(fam(two - 1, 1, { kids: k }).st, 'ok'); assert.equal(fam(two - 1, 1.01, { kids: k }).st, 'no'); } });
t('신혼: 임대료 80% 이하 60% · 넘으면 70%', () => { assert.match(fam(527.9643, 0).rent, /60%/); assert.match(fam(528, 0).rent, /70%/); });
t('신혼: 자산 한도는 자녀가 있을 때만 확인 필요로', () => { const s = (asset, kids) => fam(300, 0, { asset, kids }).st;
  assert.deepEqual([s(36200, 0), s(36201, 0), s(39600, 1), s(39601, 1), s(43100, 2), s(43101, 2)], ['ok', 'no', 'chk', 'no', 'chk', 'no']); });
t('신혼: 순위 — 7년 경계 · 예비 · 태아 · 자녀', () => { const r = o => fam(300, 0, o).rank;
  assert.equal(r({ married: '2019-12-25' }), '3순위'); assert.equal(r({ married: '2019-12-24' }), '5순위'); assert.equal(r({ married: '', pre: true }), '3순위'); assert.equal(r({ kids: 1, fetus: true }), '1순위'); assert.match(r({ kids: 1 }), /^2순위 .*1순위/); assert.match(r({ kids: 1, married: '2016-01-01' }), /^5순위 .*4순위.*1순위/); });
t('신혼: 집 있음 → 어려움 · 모르는 값 → 확인 필요', () => { assert.equal(fam(300, 0, { homeless: false }).st, 'no'); for (const r of [fam(null, 300), fam(300, 0, { asset: null }), fam(300, 0, { married: '' }), fam(300, 0, { homeless: null })]) assert.equal(r.st, 'chk'); });
t('이유(checks)와 결론이 어긋나지 않음', () => {
  for (const r of [fam(400, 400), fam(900, 0), fam(300, 0, { asset: 38000, kids: 1 }), fam(300, 0, { asset: 39601, kids: 1 }), fam(null, 1), fam(300, 0, { homeless: false }), fam(300, 0, { married: '' }), fam(300, 0, { asset: null })]) {
    const oks = r.checks.map(x => x.ok); assert.equal(r.st, oks.includes(false) ? 'no' : oks.includes(null) ? 'chk' : 'ok'); assert.equal(r.checks.length, 5); }
  const g = (r, k) => r.checks.filter(x => x.t.startsWith(k)).every(x => x.ok === true);
  assert.ok(g(c(), '2순위') && !c().checks.some(x => x.t.startsWith('3순위'))); const r3 = c({}, { asset: 90000 }); assert.ok(g(r3, '3순위') && !g(r3, '2순위'));
  assert.ok(!c({}, { basic: 'near' }).checks.some(x => x.t.startsWith('2순위'))); assert.equal(c({}, {}, { homeless: false }).checks.at(-1).ok, false); });
console.log(`${n}개 모두 OK`);
