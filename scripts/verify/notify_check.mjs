// 새 공고 텔레그램 알림 검사 (가짜 fetch · 실제로 안 보냄): node scripts/verify/notify_check.mjs
import assert from 'node:assert/strict';
import { run, line, SITE } from '../notify.mjs';
let ok = 0; const t = async (n, f) => { await f(); ok++; console.log('OK', n); };
const T = '2026-11-30', TOKEN = '123456:TESTONLY_SECRET', CHAT = '@test_channel';
const it = (id, o = {}) => ({ id, org: 'SH', title: `공고 ${id}`, region: '서울 강서구', kind: '행복주택', from: '2026-11-25', to: '2026-12-05', startOnly: false, closed: false, direct: false, ...o });
const fake = (status = 200) => { const calls = []; return { calls, f: async (u, o) => { calls.push({ u, body: JSON.parse(o.body) }); return new Response('{}', { status }); } }; };
const quiet = () => { const logs = []; return { logs, log: m => logs.push(m) }; };
const base = { items: [it('a'), it('b', { to: '2026-11-20' }), it('c', { closed: true })] };

await t('Secrets 없으면 부르지 않고 null (sent.json 안 만듦)', async () => {
  for (const [token, chat] of [['', CHAT], [TOKEN, ''], [undefined, undefined]]) { const k = fake(); assert.equal(await run({ token, chat, feed: base, sent: null, today: T, fetch: k.f, log() {} }), null); assert.equal(k.calls.length, 0); } });
let s1;
await t('첫 실행: 안 보내고 지금 공고 전부(마감 포함) 표시만', async () => {
  const k = fake(); s1 = await run({ token: TOKEN, chat: CHAT, feed: base, sent: null, today: T, fetch: k.f, log() {} });
  assert.equal(k.calls.length, 0); assert.deepEqual(Object.keys(s1.new).sort(), ['a', 'b', 'c']); });
let s2; const feed2 = { items: [...base.items, it('d', { direct: true, org: '엘리스', kind: '민간임대', title: '[어바니엘 염창] 공실세대 모집공고' })] };
await t('새 공고 1건만 1통 · 형식 · 채널 ID · 공유 링크', async () => {
  const k = fake(); s2 = await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s1, today: T, fetch: k.f, log() {} });
  assert.equal(k.calls.length, 1); assert.equal(k.calls[0].body.chat_id, CHAT); assert.equal(k.calls[0].u, `https://api.telegram.org/bot${TOKEN}/sendMessage`);
  assert.equal(k.calls[0].body.text, `🏠 [어바니엘 염창] 공실세대 모집공고 · 강서구·민간임대 · 접수 11.25~12.05 D-5 · 출처 단지 직접 · 판정하러 가기 → ${SITE}#n/d`); assert.equal(s2.new.d, T); });
await t('다시 돌려도 또 안 보냄', async () => { const k = fake(); await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s2, today: T, fetch: k.f, log() {} }); assert.equal(k.calls.length, 0); });
await t('마감 지난 새 공고는 안 보냄', async () => { const k = fake(); await run({ token: TOKEN, chat: CHAT, feed: { items: [...feed2.items, it('old', { to: '2026-11-01' })] }, sent: s2, today: T, fetch: k.f, log() {} }); assert.equal(k.calls.length, 0); });
await t('오늘 마감: ⏰ 한 통 · 다음 실행엔 안 보냄', async () => {
  const k = fake(), s = await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s2, today: '2026-12-05', fetch: k.f, log() {} });
  assert.equal(k.calls.length, 2); assert.ok(k.calls.every(c => c.body.text.startsWith('⏰ 오늘 마감 · '))); assert.match(k.calls[0].body.text, /#n\/a$/);
  const k2 = fake(); await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s, today: '2026-12-05', fetch: k2.f, log() {} }); assert.equal(k2.calls.length, 0); });
await t('오늘 마감인 새 공고는 새 공고 한 통만 (글에 오늘 마감)', async () => {
  const k = fake(), s = await run({ token: TOKEN, chat: CHAT, feed: { items: [...feed2.items, it('e', { to: T })] }, sent: s2, today: T, fetch: k.f, log() {} });
  assert.equal(k.calls.length, 1); assert.match(k.calls[0].body.text, /오늘 마감 · 출처 SH/); assert.equal(s.due.e, T); });
await t('접수 전 공고: 접수 시작 D-n', async () => assert.match(line(it('p', { from: '2026-12-03', to: '2026-12-10' }), T), /접수 12\.03~12\.10 접수 시작 D-3 · /));
await t('청약신청일만 아는 공고(startOnly)', async () => assert.match(line(it('y', { org: '청년안심', startOnly: true, from: '', to: '2026-12-02' }), T), /접수 청약신청일 12\.02 접수 시작 D-2 · 출처 청년안심주택/));
await t('보내기 실패한 공고는 기록 안 함 → 다음에 다시', async () => {
  const k = fake(500), s = await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s1, today: T, fetch: k.f, log() {} }); assert.equal(k.calls.length, 1); assert.equal(s.new.d, undefined);
  const k2 = fake(); await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s, today: T, fetch: k2.f, log() {} }); assert.equal(k2.calls.length, 1); });
await t('네트워크 오류도 기록 안 함', async () => { const s = await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s1, today: T, fetch: async () => { throw new TypeError('fetch failed ' + TOKEN); }, log() {} }); assert.equal(s.new.d, undefined); });
await t('11건 넘으면 한 통으로 묶음 · 전부 기록', async () => {
  const many = { items: [...base.items, ...Array.from({ length: 12 }, (_, n) => it(`m${n}`, n < 3 ? { from: '2026-12-10', to: '2026-12-20' } : {}))] }, k = fake();
  const s = await run({ token: TOKEN, chat: CHAT, feed: many, sent: s1, today: T, fetch: k.f, log() {} });
  assert.equal(k.calls.length, 1); assert.equal(k.calls[0].body.text, `🏠 새 공고 12건 (진행 중 9 · 접수 예정 3) · 판정하러 가기 → ${SITE}#notices`); assert.equal(Object.keys(s.new).length, 15); });
await t('로그에 토큰·채널 ID 없음 (성공·실패·네트워크 오류)', async () => {
  const q = quiet();
  await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s1, today: T, fetch: fake().f, log: q.log });
  await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s1, today: T, fetch: fake(401).f, log: q.log });
  await run({ token: TOKEN, chat: CHAT, feed: feed2, sent: s1, today: T, fetch: async () => { throw new TypeError('fetch failed ' + TOKEN); }, log: q.log });
  const all = q.logs.join('\n'); assert.ok(q.logs.length >= 5); assert.ok(!all.includes('TESTONLY') && !all.includes('test_channel') && !all.includes('api.telegram.org'), all); });
await t('60일 지난 기록 지움', async () => { const s = await run({ token: TOKEN, chat: CHAT, feed: { items: [] }, sent: { new: { x: '2026-09-01', y: '2026-11-01' }, due: {} }, today: T, fetch: fake().f, log() {} }); assert.deepEqual(Object.keys(s.new), ['y']); });
console.log(`${ok}개 모두 OK`);
