// 청년 순위·가점 검사: node scripts/verify/points_check.mjs (인터넷 안 씀)
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const P = createRequire(import.meta.url)('../../lib/points.js');
const me = (o = {}, pt = {}, yt = {}) => ({ a: { birth: '1998-05-01', income: 250 }, b: {}, hasCar: false, car: null, nw: { pre: false, married: '' }, ...o,
  yt: { appl: 'a', single: true, homeless: true, house: 'alone', parents: 500, asset: 3000, ...yt }, pt: { basic: 'none', np: '2', asset: 20000, house: 'none', dis: 'none', cnt: 24, ...pt } });
const c = (...a) => P.calc(me(...a), 'sh-315784');
let n = 0; const t = (name, f) => { f(); n++; console.log('OK', name); };
const inc = v => ({ a: { birth: '1998-05-01', income: v } });

t('원문을 확인한 공고 두 개만', () => { assert.ok(P.has('sh-315686') && P.has('sh-315784')); assert.ok(!P.has('sh-315491') && !P.has('toString')); });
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
    const oks = r.checks.map(x => x.ok); assert.equal(r.st, oks.includes(false) ? 'no' : oks.includes(null) ? 'chk' : 'ok'); }
  const g = (r, k) => r.checks.filter(x => x.t.startsWith(k)).every(x => x.ok === true);
  assert.ok(g(c(), '2순위') && !c().checks.some(x => x.t.startsWith('3순위'))); const r3 = c({}, { asset: 90000 }); assert.ok(g(r3, '3순위') && !g(r3, '2순위'));
  assert.ok(!c({}, { basic: 'near' }).checks.some(x => x.t.startsWith('2순위'))); assert.equal(c({}, {}, { homeless: false }).checks.at(-1).ok, false); });
// 2026-12-30 공공 공고 원문 대조: 원문 표의 금액(원)을 그대로 옮긴 것
const won = (pct, add, from, a) => a.forEach((v, i) => v && assert.equal(Math.round(P.limit(pct, from + i, add) * 1e4), v, `${pct}% ${from + i}인`));
t('원문 소득표와 계산식이 원 단위까지 같음 (장기전세 52차 · 미리내집 9차 — 가산 없음)', () => {
  won(70, false, 2, [4106389, 5717900, 6161541, 6528890]); won(105, false, 1, [4004031, 6159584, 8576850, 9242312, 9793334, 10401576]); won(115, false, 2, [6746211, 9393693, 10122532, 10726033, 11392202]);
  won(125, false, 3, [10210536, 11002753, 11658731, 12382829]); won(140, false, 2, [8212778, 11435801, 12323083, 13057779, 13868768]); won(150, false, 1, [5720045, 8799405, 12252644, 13203303, 13990478, 14859395]);
  won(160, false, 2, [9386032, 13069486, 14083523, 14923176, 15850021]); won(170, false, 3, [13886329, 14963743, 15855875, 16840647]); won(200, false, 2, [11732540, 16336858, 17604404, 18653970, 19812526]);
  won(120, false, 2, [7039524, 9802115, 10562642, 11192382]); won(180, false, 2, [10559286, 14703172, 15843964, 16788573]); });
t('원문 소득표 (행복주택 3차 · 동작구 · 청년안심주택 — 1인 20%p · 2인 10%p 가산)', () => {
  won(100, true, 1, [4576036, 6452897, 8168429, 8802202, 9326985]); won(110, true, 2, [7039524, 8985272, 9682422, 10259684]); won(120, true, 2, [7626151, 9802115, 10562642, 11192382]);
  won(130, true, 2, [8212778, 10618958, 11442863, 12125081]); won(140, true, 4, [12323083, 13057779]); won(50, true, 1, [2669354, 3519762, 4084215, 4401101, 4663493]); won(70, true, 1, [3432027, 4693016, 5717900, 6161541, 6528890]);
  won(90, true, 2, [5866270, 7351586, 7921982, 8394287]); won(80, true, 2, [5279643, 6534743, 7041762, 7461588]); won(200, true, 2, [12319167, 16336858, 17604404, 18653970]); });
const F = (id, a, b, nw = {}, o = {}) => P.family({ a: { birth: '1994-05-01', income: a }, b: { income: b, birth: '1994-05-01' }, hasCar: false, live: { city: '서울' }, work: {}, ...o, nw: { appl: 'a', pre: false, married: '2024-12-01', homeless: true, kids: 0, fetus: false, others: 0, asset: 10000, ...nw }, yt: {} }, id);
const Y = (id, inc, yt = {}, o = {}) => P.family({ a: { birth: '1998-05-01', income: inc }, b: {}, hasCar: false, live: { city: '서울' }, work: {}, nw: {}, ...o, yt: { appl: 'a', single: true, homeless: true, house: 'alone', asset: 3000, ...yt } }, id, 'youth');
const pl = r => r.plans.map(x => x.st);
t('미리내집 9차: 맞벌이 180·200% · 7년 넘으면 안 됨 · 서울 거주 · 나이 제한 없음(65세 오판 재발 방지)', () => { const id = 'sh-315160';
  assert.deepEqual(pl(F(id, 500, 500)), ['ok', 'ok']); assert.deepEqual(pl(F(id, 550, 550)), ['no', 'ok']); assert.equal(F(id, 600, 600).st, 'no'); assert.deepEqual(pl(F(id, 800, 0)), ['no', 'ok']);
  assert.equal(F(id, 300, 0, { married: '2019-12-21' }).st, 'no'); assert.equal(F(id, 300, 0, { married: '2019-12-22' }).st, 'ok'); assert.equal(F(id, 300, 0, {}, { live: { city: '경기' } }).st, 'no'); assert.equal(F(id, 300, 0, {}, { live: { city: '' } }).st, 'chk');
  assert.equal(F(id, 300, 0, { asset: 66201 }).st, 'no'); assert.equal(F(id, 300, 0, { asset: 72800, kids: 1 }).st, 'chk'); assert.equal(F(id, 300, 0, { asset: 72800, kids: 1, fetus: true }).st, 'ok'); assert.ok(!F(id, 1, 1).checks.some(c => /나이/.test(c.t))); });
t('행복주택 3차 신혼: 100 · 맞벌이 120% + 자녀 10·20%p · 6세 이하 자녀면 7년 넘어도', () => { const id = 'sh-315316';
  assert.equal(F(id, 645, 0).st, 'ok'); assert.equal(F(id, 646, 0).st, 'no'); assert.equal(F(id, 400, 362).st, 'ok'); assert.equal(F(id, 400, 363).st, 'no');
  assert.equal(F(id, 898, 0, { kids: 1 }).st, 'chk'); assert.equal(F(id, 898, 0, { kids: 1, fetus: true }).st, 'ok'); assert.equal(F(id, 1061, 0, { kids: 1 }).st, 'no'); assert.equal(F(id, 600, 461, { kids: 1, fetus: true }).st, 'ok');
  assert.equal(F(id, 300, 0, { married: '2016-01-01' }).st, 'no'); assert.equal(F(id, 300, 0, { married: '2016-01-01', kids: 1 }).st, 'chk'); assert.equal(F(id, 300, 0, { asset: 20000 }).st, 'ok'); });
t('행복주택 3차 청년: 가족과 살아도 본인 소득만 · 40세 이상은 사회초년생 확인', () => { const id = 'sh-315316';
  assert.equal(Y(id, 457.6).st, 'ok'); assert.equal(Y(id, 457.7).st, 'no'); assert.equal(Y(id, 300, { house: 'family', hh: 4, hhIncome: 2000 }).st, 'ok'); assert.equal(Y(id, 300, { asset: 25101 }).st, 'no');
  assert.equal(Y(id, 300, {}, { a: { birth: '1980-01-01', income: 300 } }).st, 'chk'); assert.equal(Y(id, 300, { single: false }).st, 'no'); });
t('장기전세 52차: 혼자도 · 7년 넘은 부부도 · 면적별 소득 · 자녀 가산은 외벌이만', () => { const id = 'sh-315155';
  assert.deepEqual(pl(Y(id, 400)), ['ok', 'ok']); assert.deepEqual(pl(Y(id, 500)), ['no', 'ok']); assert.equal(Y(id, 573).st, 'no'); assert.equal(Y(id, 100, { house: 'family', hh: 3, hhIncome: 800 }).st, 'chk');
  assert.deepEqual(pl(F(id, 410, 411, { married: '2005-01-01' })), ['ok', 'ok']); assert.deepEqual(pl(F(id, 939, 0, { kids: 1, fetus: true })), ['ok', 'ok']); assert.deepEqual(pl(F(id, 939, 0, { kids: 1 })), ['chk', 'ok']); assert.deepEqual(pl(F(id, 900, 245, { kids: 1, fetus: true })), ['no', 'ok']); });
t('동작구: 2인 469.3만 · 자산은 소득 50% 이하에게만', () => { const id = 'sh-314821';
  assert.equal(F(id, 469, 0).st, 'ok'); assert.equal(F(id, 470, 0).st, 'no'); assert.equal(F(id, 400, 0, { asset: 60000 }).st, 'ok'); assert.equal(F(id, 300, 0, { asset: 24500 }).st, 'ok'); assert.equal(F(id, 300, 0, { asset: 24501 }).st, 'no'); });
t('청년안심주택 3차 신혼: Ⅰ 70·90% · Ⅱ 130·200% · 임대료 단계 · 39세까지', () => { const id = 'sh-315784';
  const r = F(id, 469, 0); assert.deepEqual(pl(r), ['ok', 'ok']); assert.deepEqual(r.plans.map(x => x.rent.match(/\d+%/)[0]), ['50%', '60%']); assert.deepEqual(pl(F(id, 470, 0)), ['no', 'ok']); assert.deepEqual(pl(F(id, 300, 286)), ['ok', 'ok']);
  assert.deepEqual(pl(F(id, 300, 0, { married: '2016-01-01' })), ['no', 'ok']); assert.deepEqual(pl(F(id, 300, 0, { asset: 36000 })), ['no', 'ok']); assert.equal(F(id, 300, 0, {}, { a: { birth: '1986-12-28', income: 300 } }).st, 'no'); });
const G = (id, pt = {}, nw = {}, a = 300) => P.family({ a: { birth: '1994-05-01', income: a }, b: { income: 0, birth: '1994-05-01' }, hasCar: false, live: { city: '서울' }, work: {}, pt, nw: { appl: 'a', pre: false, married: '2024-12-01', homeless: true, kids: 0, fetus: false, others: 0, asset: 10000, ...nw } }, id);
const MI = 'sh-315491', AN = 'sh-315784', top = { nb: 'live', nc: 24, ns: '5', nd: 'yes', no: 'yes' };
t('신혼 가점: 만점 — 미리내집 2차 16점 · 청년안심주택 12점 · 표가 없는 공고는 안 만듦', () => {
  for (const [id, m, its] of [[MI, 16, [3, 4, 3, 3, 2, 1]], [AN, 12, [3, 4, 3, 2]]]) { const p = G(id, top, { kids: 3 }).pts; assert.deepEqual([p.score, p.hi, p.max], [m, m, m]); assert.deepEqual(p.items.map(i => i.max), its); assert.deepEqual(p.items.map(i => i.got), its); }
  assert.equal(G('sh-315160', top).pts, null); });
t('신혼 가점: 항목별 점수 (주거·교육급여는 미리내집 3 · 안심주택 2)', () => { const g = (id, i, pt, nw) => G(id, pt, nw).pts.items[i].got;
  assert.deepEqual(['none', 'live', 'house', 'near', ''].map(nb => [g(MI, 0, { nb }), g(AN, 0, { nb })]), [[0, 0], [3, 3], [3, 2], [2, 2], [null, null]]);
  assert.deepEqual([0, 1, 2, 3, 5].map(kids => g(MI, 1, {}, { kids })), [0, 2, 3, 4, 4]);
  assert.deepEqual([null, 0, 5, 6, 11, 12, 23, 24].map(nc => g(MI, 2, { nc })), [null, 0, 0, 1, 1, 2, 2, 3]);
  assert.deepEqual(['', 'no', '0', '3', '5'].map(ns => [g(MI, 3, { ns }), g(AN, 2, { ns })]), [[null, null], [0, 0], [1, 1], [2, 2], [3, 3]]); });
t('신혼 가점: 모르는 항목은 0점이 아니라 최대 점수에 남김', () => { const p = G(MI, {}, { kids: 1 }).pts; assert.deepEqual([p.score, p.hi], [2, 14]); });
t('수급자·차상위: 소득·자산을 안 봄 · 낮은 임대료 · 예비신혼은 적용 안 함 · 집·나이는 그대로', () => { const big = { asset: 90000 };
  for (const nb of ['live', 'house', 'near']) { const r = G(MI, { nb }, big, 2000); assert.equal(r.st, 'ok'); assert.match(r.rent, /60%/); assert.deepEqual(G(AN, { nb }, big, 2000).plans.map(x => x.rent.match(/\d+%/)[0]), ['30%', '60%']); }
  assert.equal(G(MI, { nb: 'none' }, big, 2000).st, 'no'); assert.equal(G(MI, { nb: 'live' }, { ...big, pre: true, married: '' }, 2000).st, 'no'); assert.equal(G(MI, { nb: 'live' }, { homeless: false }).st, 'no');
  assert.equal(G('sh-315160', { nb: 'live' }, big, 2000).st, 'no'); assert.equal(G(MI, { nb: 'live' }, { asset: null }, null).st, 'ok'); });
t('막내 생년월일: 순위가 정해짐 · 경계일 · 태아 우선 · 소득·자산 기준', () => { const r = (ny, nw = {}, id = MI) => G(id, { ny }, { kids: 1, ...nw }), old = { married: '2016-01-01' };
  assert.deepEqual(['2024-12-25', '2024-12-24'].map(d => r(d).rank), ['1순위', '2순위']); assert.deepEqual(['2024-12-25', '2019-12-25', '2019-12-24'].map(d => r(d, old).rank), ['1순위', '4순위', '5순위']);
  assert.deepEqual(['2024-12-29', '2024-12-28'].map(d => r(d, {}, AN).rank), ['1순위', '2순위']); assert.equal(r('2010-01-01', { fetus: true }).rank, '1순위'); assert.equal(r('2024-12-25', { kids: 0 }).rank, '3순위');
  assert.deepEqual(['2023-03-28', '2023-03-27', ''].map(d => r(d, { asset: 39600 }).st), ['ok', 'no', 'chk']); assert.equal(r('2023-03-28', { asset: 43100, kids: 2 }).st, 'ok');
  const H = (ny, nw, a) => G('sh-315316', { ny }, { kids: 1, ...nw }, a); assert.deepEqual(['2023-03-28', '2023-03-27'].map(d => H(d, {}, 898).st), ['ok', 'no']); assert.deepEqual(['2019-12-24', '2019-12-23'].map(d => H(d, old).st), ['ok', 'no']);
  assert.deepEqual([r('').askKid, r('', { kids: 0 }).askKid, r('', { fetus: true }).askKid, G('sh-315392', {}, { kids: 1 }).askKid], [true, false, false, false]); });
t('사회주택: 표는 3인까지 · 서울 직장이면 가능', () => { assert.equal(F('sh-315392', 703, 0).st, 'ok'); assert.equal(F('sh-315392', 704, 0).st, 'no'); assert.equal(F('sh-315262', 658, 0).st, 'no'); assert.equal(F('sh-315262', 300, 0, { kids: 2 }).st, 'chk');
  assert.equal(F('sh-315262', 300, 0, {}, { live: { city: '경기' }, work: { city: '서울' } }).st, 'ok'); });
t('모든 공고: 안 맞는 조건이 있으면 이유 문장이 있고, 확인 필요면 필요한 정보가 있음', () => { let k = 0;
  for (const id of ['sh-315491', 'sh-315784', 'sh-315160', 'sh-315316', 'sh-315155', 'sh-314821', 'sh-315392', 'sh-315262']) for (const a of [null, 200, 480, 700, 1500]) for (const kids of [0, 1, 3]) for (const asset of [null, 20000, 38000, 90000]) for (const married of ['', '2010-01-01', '2024-01-01']) {
    const r = F(id, a, 100, { kids, asset, married }); k++; assert.ok(['ok', 'chk', 'no'].includes(r.st)); if (r.st === 'no') assert.ok(r.no.length && r.no.every(Boolean)); else assert.equal(r.no.length, 0); assert.equal(r.need.length > 0, r.st === 'chk', id + JSON.stringify(r)); assert.ok(!/undefined|NaN|null/.test(JSON.stringify([r.checks.map(c => [c.t, c.v]), r.no, r.need.map(x => x.t)]))); }
  assert.equal(k, 1440); });
t('청년안심 게시판의 같은 공고(youth-6946)는 SH 원문 표와 같은 판정', () => { const id = 'youth-6946';
  assert.ok(P.has(id) && P.couple(id) && P.known(id)); assert.deepEqual(P.calc(me(), id), c());
  assert.deepEqual(F(id, 300, 0, { asset: 36000 }), F('sh-315784', 300, 0, { asset: 36000 })); });
t('청년안심 민간 일반공급(youth-6963): 소득·자산을 안 봄 · 청년은 본인 무주택 · 차 4,542 · 혼인 2,555일', () => { const id = 'youth-6963';
  assert.ok(P.known(id) && P.couple(id) && P.solo(id) && !P.has(id));
  assert.equal(F(id, 9000, 9000, { asset: null }).st, 'ok'); assert.equal(F(id, null, null, { asset: 900000 }).st, 'ok');
  assert.equal(F(id, 1, 1, { married: '2020-01-02' }).st, 'ok'); assert.equal(F(id, 1, 1, { married: '2020-01-01' }).st, 'no'); assert.equal(F(id, 1, 1, { homeless: false }).st, 'no');
  const Y = (o, yt) => P.family(me(o, {}, yt), id, 'youth'); assert.equal(Y(inc(9000), { asset: 900000, house: 'family', homeless: true }).st, 'ok');
  assert.equal(Y({}, { homeless: false }).st, 'no'); assert.equal(Y({}, { single: false }).st, 'no'); assert.equal(Y({ hasCar: true, car: 4543 }).st, 'no');
  assert.equal(Y({ a: { birth: '1987-01-01' } }).st, 'ok'); assert.equal(Y({ a: { birth: '1986-12-31' } }).st, 'no'); });
t('청년안심 민간(youth-6955): 청년 유형만 · 일반공급은 소득·자산을 안 봄 · 본인 무주택', () => { const id = 'youth-6955';
  assert.equal(F(id, 100, 100).st, 'no'); assert.ok(F(id, 100, 100).no.some(x => x.includes('청년 유형만')));
  const Y = (o, yt) => P.family(me(o, {}, yt), id, 'youth'); assert.equal(Y(inc(9000), { asset: 900000, house: 'family', homeless: true }).st, 'ok');
  assert.equal(Y({}, { homeless: false }).st, 'no'); assert.equal(Y({}, { single: false }).st, 'no'); assert.equal(Y({ hasCar: true, car: 4543 }).st, 'no'); });
t('청년안심 민간(youth-6959): 일반공급은 소득·자산을 안 봄 · 청년은 세대 무주택 · 혼인 7년', () => { const id = 'youth-6959';
  assert.equal(F(id, 9000, 9000, { asset: 900000 }).st, 'ok'); assert.equal(F(id, 1, 1, { married: '2020-01-01' }).st, 'no');
  const Y = (o, yt) => P.family(me(o, {}, yt), id, 'youth'); assert.equal(Y(inc(9000), { asset: 900000, house: 'alone', homeless: true }).st, 'ok');
  assert.equal(Y({}, { house: 'family', homeless: true }).st, 'chk'); assert.equal(Y({}, { single: false }).st, 'no'); assert.equal(Y({ hasCar: true, car: 4543 }).st, 'no'); });
t('청년안심 민간(youth-6962): 일반공급 · 소득·자산을 안 봄 · 청년은 미혼·본인 무주택 · 혼인 7년', () => { const id = 'youth-6962';
  assert.equal(F(id, 9000, 9000, { asset: 900000 }).st, 'ok'); assert.equal(F(id, 1, 1, { married: '2020-01-01' }).st, 'no');
  const Y = (o, yt) => P.family(me(o, {}, yt), id, 'youth'); assert.equal(Y(inc(9000), { asset: 900000, house: 'family', homeless: true }).st, 'ok');
  assert.equal(Y({}, { single: false }).st, 'no'); assert.equal(Y({}, { homeless: false }).st, 'no'); assert.equal(Y({ hasCar: true, car: 4543 }).st, 'no'); });
t('청년안심 추가모집 나머지 6건: 소득·자산 안 봄 · 모집하지 않는 유형은 어려움', () => {
  for (const [no, youth, nw] of [['6961', 1, 0], ['6952', 1, 0], ['6960', 1, 1], ['6957', 1, 1], ['6958', 0, 1], ['6956', 0, 1]]) { const id = `youth-${no}`;
    const C = F(id, 9000, 9000, { asset: 900000 }), Y = (o, yt) => P.family(me(o, {}, yt), id, 'youth');
    assert.equal(C.st, nw ? 'ok' : 'no', id); assert.equal(Y(inc(9000), { asset: 900000, house: 'family' }).st, youth ? 'ok' : 'no', id);
    if (!nw) assert.ok(C.no.includes('이번 모집은 청년 유형만 뽑아요.')); else { assert.equal(F(id, 1, 1, { married: '2020-01-01' }).st, 'no'); assert.equal(F(id, 1, 1, { homeless: false }).st, 'no'); }
    if (youth) { assert.equal(Y({}, { homeless: false }).st, 'no'); assert.equal(Y({ hasCar: true, car: 4543 }).st, 'no'); } else assert.ok(Y().no.includes('이번 모집은 신혼부부 유형만 뽑아요.')); } });
console.log(`${n}개 모두 OK`);
