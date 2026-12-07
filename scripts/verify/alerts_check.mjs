// 맞춤 알림 검사 (가짜 KV·가짜 텔레그램 · 파일에 안 씀): node scripts/verify/alerts_check.mjs
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const FT = createRequire(import.meta.url)('../../lib/feed-tools.js');
const A = await import('../../worker-cron/src/alerts.js'), W = (await import('../../worker-cron/src/index.js')).default;
let ok = 0; const t = async (n, f) => { await f(); ok++; console.log('OK', n); };
const kv = () => { const m = new Map(); return { m,
  get: async (k, ty) => m.has(k) ? (ty === 'json' ? JSON.parse(m.get(k).v) : m.get(k).v) : null, put: async (k, v, o) => { m.set(k, { v, md: o?.metadata }); }, delete: async k => { m.delete(k); },
  list: async ({ prefix }) => ({ keys: [...m].filter(([k]) => k.startsWith(prefix)).map(([name, x]) => ({ name, metadata: x.md })), list_complete: true }) }; };
const box = () => { const out = []; return { out, send: async (chat, text, kb) => { out.push({ chat: String(chat), text, kb }); return true; }, answer: async () => {} }; };
const AGE = { c: [{ k: 'age', min: 19, max: 39 }, { k: 'income', pct: 100, amt: { 1: 381, 2: 587 } }] };

await t('subCode: 청년 1인·가족·신혼부부 · 값이 비면 null · 소득 10만 원 아래 버림', async () => {
  assert.equal(FT.subCode({ a: { birth: '1996-05-03', income: 312 } }, 'youth'), 'y1996i310h1');
  assert.equal(FT.subCode({ a: { birth: '1996-05-03' }, yt: { house: 'family', hh: 3, hhIncome: 800 } }, 'youth', { 'yt.hh': true }), 'y1996i800h3');
  assert.equal(FT.subCode({ a: { birth: '1990-01-01', income: 300 }, b: { income: 200 }, nw: { kids: 1 } }, 'newlywed'), 'n1990i500h3');
  for (const [me, tier] of [[{ a: { income: 300 } }, 'youth'], [{ a: { birth: '1996-01-01' } }, 'youth'], [{ a: { birth: '1996-01-01' }, yt: { house: 'none' } }, 'youth'], [{ a: { birth: '1990-01-01', income: 1 } }, 'newlywed']]) assert.equal(FT.subCode(me, tier), null); });
await t('subJudge: 나이·소득 넘으면 no · 출생연도 경계는 덜 엄격하게 · 기준 없는 공고는 unk', async () => {
  assert.equal(FT.subJudge('y1996i310h1', AGE, '2026-12-02'), 'ok'); assert.equal(FT.subJudge('y1996i400h1', AGE, '2026-12-02'), 'no'); assert.equal(FT.subJudge('y1980i300h1', AGE, '2026-12-02'), 'no');
  assert.equal(FT.subJudge('y1987i300h1', AGE, '2026-12-02'), 'ok');   // 1987-12-31 생이면 만 38세 → 보냄
  assert.equal(FT.subJudge('y1996i310h1', null, '2026-12-02'), 'unk'); assert.equal(FT.subJudge('bad', AGE, '2026-12-02'), 'no'); assert.equal(FT.subParse('n1990i300h1'), null); });
await t('봇: /start 코드 → 값·저장 안내 + [알림 켜기] (아직 저장 안 함) → 버튼 누르면 저장 → /stop 이면 지움 · 그룹 대화는 무시', async () => {
  const env = { SUBS: kv() }, b = box(), chat = { id: 77, type: 'private' };
  await A.onUpdate({ message: { chat, text: '/start y1996i310h1' } }, env, b);
  assert.match(b.out[0].text, /청년 · 1996년생 · 월 소득 약 310만 원 · 1인 가구/); assert.match(b.out[0].text, /생년월일·자산·이름은 저장하지 않아요/); assert.equal(b.out[0].kb[0][0].callback_data, 'on:y1996i310h1'); assert.equal(env.SUBS.m.size, 0);
  await A.onUpdate({ callback_query: { id: 'q', data: 'on:y1996i310h1', message: { chat } } }, env, b); assert.deepEqual(env.SUBS.m.get('s:77').md, { c: 'y1996i310h1' }); assert.match(b.out[1].text, /켰어요/);
  await A.onUpdate({ callback_query: { id: 'q', data: 'on:hack', message: { chat } } }, env, b); assert.deepEqual(env.SUBS.m.get('s:77').md, { c: 'y1996i310h1' });
  await A.onUpdate({ message: { chat, text: '/stop' } }, env, b); assert.equal(env.SUBS.m.size, 0);
  await A.onUpdate({ message: { chat: { id: -5, type: 'group' }, text: '/start y1996i310h1' } }, env, b); assert.equal(b.out.length, 3); });
const feedOf = items => async () => new Response(JSON.stringify({ items }));
const N = (id, o = {}) => ({ id, title: `공고 ${id}`, region: '서울 마포구', from: '2026-12-01', to: '2026-12-20', cr: AGE, ...o });
await t('Cron: 첫 실행은 표시만 · 새 공고 중 어려움 아닌 것만 사람마다 한 통 · 마감·서울 밖 제외 · 차단(403)한 사람은 지움', async () => {
  const env = { SUBS: kv() }, b = box(), logs = [], run = (items, send = b.send) => A.runAlerts(env, { fetchFn: feedOf(items), send, today: '2026-12-02', log: s => logs.push(s) });
  await env.SUBS.put('s:1', '', { metadata: { c: 'y1996i310h1' } }); await env.SUBS.put('s:2', '', { metadata: { c: 'y1980i900h1' } }); await env.SUBS.put('s:3', '', { metadata: { c: 'y1996i310h1' } });
  await run([N('a')]); assert.equal(b.out.length, 0); assert.match(logs[0], /첫 실행/);
  const items = [N('a'), N('b'), N('c', { cr: null }), N('d', { to: '2026-11-30' }), N('e', { region: '경기 성남시' })];
  await run(items, async (chat, text) => chat === '3' ? 403 : b.send(chat, text));
  assert.deepEqual(b.out.map(x => x.chat), ['1', '2']);
  assert.match(b.out[0].text, /맞춤 새 공고 2건\n✅ 공고 b → https:\/\/seoul-cheongyak-check\.pages\.dev\/#n\/b\n❔ 공고 c/);
  assert.match(b.out[1].text, /맞춤 새 공고 1건\n❔ 공고 c/); assert.ok(!env.SUBS.m.has('s:3'));
  assert.match(b.out[0].text, /\n✅ 내 나이·소득으로 신청할 수 있는 공고예요\. 무주택·자산 조건은 링크에서 확인해 주세요\.\n❔ 공고에서 나이·소득 기준을 찾지 못했어요\. 링크에서 확인해 주세요\.$/);
  assert.ok(!b.out[1].text.includes('✅ 내 나이'), '❔ 만 있는 메시지에는 ✅ 설명 없음');
  await run(items); assert.equal(b.out.length, 2);
  await run([...items, N('f', { cr: { c: [{ k: 'homeless' }, { k: 'car', max: 4542 }] } })]); assert.match(b.out[2].text, /❔ 공고 f/);   // 나이·소득 없이 다른 기준만 → ✅ 아님
  await run([...items, N('g', { cr: { c: [{ k: 'age', min: 19, max: 39 }, { k: 'homeless', scope: '세대' }] } })]); assert.match(b.out[4].text, /✅ 공고 g/); assert.equal(b.out.length, 5);   // 실제 공고처럼 무주택이 섞여 subJudge 가 unk 여도 나이 기준이 있으면 ✅
  await env.SUBS.put('queue', JSON.stringify([{ chat: '9', text: 'x' }])); await run(items); assert.equal(b.out.length, 5); assert.deepEqual(await env.SUBS.get('queue', 'json'), []); });   // 큐에 있는 동안 /stop 한 사람에게는 안 보냄
await t('Cron: 한 번에 40통 · 실패한 것과 남은 것은 다음 실행에', async () => {
  const env = { SUBS: kv() }, b = box(); for (let k = 0; k < 45; k++) await env.SUBS.put(`s:${k}`, '', { metadata: { c: 'y1996i310h1' } });
  await env.SUBS.put('seen', '[]'); let fail = true;
  await A.runAlerts(env, { fetchFn: feedOf([N('a')]), send: async (c, x) => { if (fail) { fail = false; return false; } return b.send(c, x); }, today: '2026-12-02', log: () => {} });
  assert.equal(b.out.length, 39); assert.equal((await env.SUBS.get('queue', 'json')).length, 6);
  await A.runAlerts(env, { fetchFn: feedOf([N('a')]), send: b.send, today: '2026-12-02', log: () => {} }); assert.equal(b.out.length, 45); assert.equal((await env.SUBS.get('queue', 'json')).length, 0); });
await t('웹훅: 비밀 헤더 다르거나 설정 없으면 404 · 맞으면 처리 후 200', async () => {
  const env = { SUBS: kv(), TELEGRAM_BOT_TOKEN: 'x', TG_HOOK_SECRET: 's3cret', HOOK_URL: 'https://h/tg' }, req = (h, p = '/tg') => new Request(`https://h${p}`, { method: 'POST', headers: { 'X-Telegram-Bot-Api-Secret-Token': h }, body: '{}' });
  assert.equal((await W.fetch(req('nope'), env)).status, 404); assert.equal((await W.fetch(req('s3cret', '/x'), env)).status, 404);
  assert.equal((await W.fetch(req('s3cret'), { ...env, SUBS: undefined })).status, 404); assert.equal((await W.fetch(req('s3cret'), env)).status, 200); });
console.log(`alerts_check ${ok}/6`);
