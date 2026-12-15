// Cloudflare Worker(정기 호출 worker-cron) 검사: node scripts/verify/cron_check.mjs
import assert from 'node:assert/strict';
const W = await import('../../worker-cron/src/index.js'), { dispatch } = W;
let ok = 0; const t = async (n, f) => { await f(); ok++; console.log('OK', n); };
const env = { GH_TOKEN: 'github_pat_TESTONLY', REPO: 'DioneLee/cheongyak-check', WORKFLOW: 'feed.yml', REF: 'main' }, seen = [];
await t('workflow_dispatch(from_cron=true) 를 POST · 토큰은 Authorization 헤더로만', async () => {
  const r = await dispatch(env, async (u, o) => { seen.push([u, o]); return new Response(null, { status: 204 }); }); assert.equal(r.ok, true); const [u, o] = seen[0];
  assert.equal(u, 'https://api.github.com/repos/DioneLee/cheongyak-check/actions/workflows/feed.yml/dispatches'); assert.equal(o.method, 'POST');
  assert.equal(o.headers.Authorization, 'Bearer github_pat_TESTONLY'); assert.deepEqual(JSON.parse(o.body), { ref: 'main', inputs: { from_cron: 'true' } }); });
for (const s of [401, 403]) await t(`${s} → '토큰 만료/권한 오류' · 응답에서 토큰 지움`, async () => {
  const r = await dispatch(env, async () => new Response('Bad credentials github_pat_TESTONLY', { status: s })); assert.equal(r.ok, false); assert.match(r.why, /^토큰 만료\/권한 오류/); assert.ok(!r.detail.includes('TESTONLY')); });
await t('scheduled 가 401 이면 console.error 에 토큰 만료/권한 오류 · 실패로 끝남', async () => {
  const errs = [], ce = console.error, f0 = globalThis.fetch; console.error = m => errs.push(m); globalThis.fetch = async () => new Response('Bad credentials', { status: 401 });
  await assert.rejects(W.default.scheduled({ cron: '47 * * * *' }, env)); console.error = ce; globalThis.fetch = f0; assert.match(errs[0], /401 토큰 만료\/권한 오류/); });
await t('토큰이 없으면 부르지 않음', async () => { const r = await dispatch({ ...env, GH_TOKEN: '' }, async () => { throw new Error('부르면 안 됨'); }); assert.equal(r.ok, false); assert.match(r.why, /GH_TOKEN 없음/); });
// GET /rates (금감원 전세자금대출 금리) — 가짜 응답으로만
const fin = (base, opt, extra = {}) => new Response(JSON.stringify({ result: { err_cd: '000', max_page_no: 1, baseList: base, optionList: opt, ...extra } }));
const B = (co, cd, nm) => ({ fin_co_no: co, fin_prdt_cd: cd, kor_co_nm: nm, fin_prdt_nm: `${nm} 전세`, dcls_month: '202611', loan_lmt: '보증서 금액 이내' });
const O = (co, cd, mn, mx, av) => ({ fin_co_no: co, fin_prdt_cd: cd, lend_rate_min: mn, lend_rate_max: mx, lend_rate_avg: av });
await t('rates: 은행(020000) 1쪽 · 상품마다 옵션 중 최저/최고 · 최저 금리 순 · 금리 없는 상품 뺌', async () => {
  const u = []; const r = await W.rates({ FINLIFE_KEY: 'K' }, async x => { u.push(x); return fin([B('1', 'a', '가은행'), B('2', 'b', '나은행'), B('3', 'c', '다은행')], [O('1', 'a', 4.1, 5.2, 4.5), O('1', 'a', 3.9, 4.8, null), O('2', 'b', 3.5, 4.0, 3.7), O('3', 'c', '', '', '')]); });
  assert.match(u[0], /rentHouseLoanProductsSearch\.json\?auth=K&topFinGrpNo=020000&pageNo=1$/); assert.equal(u.length, 1);
  assert.deepEqual(r.items.map(i => [i.bank, i.min, i.max, i.avg]), [['나은행', 3.5, 4, 3.7], ['가은행', 3.9, 5.2, 4.5]]); assert.match(r.source, /금융감독원/); });
await t('rates: 금감원 오류면 ok:false · 키는 안 나옴 · 키 없으면 안 부름', async () => {
  const r = await W.rates({ FINLIFE_KEY: 'SECRETKEY' }, async () => new Response(JSON.stringify({ result: { err_cd: '010', err_msg: '미등록 인증키 SECRETKEY' } })));
  assert.equal(r.ok, false); assert.ok(!r.why.includes('SECRETKEY')); assert.match(r.why, /010/);
  assert.equal((await W.rates({}, async () => { throw new Error('부르면 안 됨'); })).ok, false); });
await t('GET /rates: 우리 사이트 Origin 만 CORS 허용 · 저장 안 함(no-store) · /tg 는 그대로 404', async () => {
  const f0 = globalThis.fetch; globalThis.fetch = async () => fin([B('1', 'a', '가은행')], [O('1', 'a', 3, 4, 3.5)]);
  const go = o => W.default.fetch(new Request('https://w.example/rates', { headers: o ? { Origin: o } : {} }), { FINLIFE_KEY: 'K' });
  const a = await go('https://seoul-cheongyak-check.pages.dev'), b = await go('https://evil.example'); globalThis.fetch = f0;
  assert.equal(a.status, 200); assert.equal(a.headers.get('Access-Control-Allow-Origin'), 'https://seoul-cheongyak-check.pages.dev'); assert.equal(a.headers.get('Cache-Control'), 'no-store');
  assert.equal(b.headers.get('Access-Control-Allow-Origin'), null); assert.equal((await a.json()).items[0].bank, '가은행');
  assert.equal((await W.default.fetch(new Request('https://w.example/tg'), {})).status, 404); });
console.log(`${ok}개 모두 OK`);
