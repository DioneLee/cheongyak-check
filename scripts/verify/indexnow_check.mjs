// IndexNow 검사 (가짜 fetch · 실제로 안 보냄): node scripts/verify/indexnow_check.mjs
import assert from 'node:assert/strict';
import { plan, run, SITE } from '../indexnow.mjs';
let ok = 0; const t = async (n, f) => { await f(); ok++; console.log('OK', n); };
const K = '0123456789abcdef0123456789abcdef', L = 'M\tn/old.html\nA\tn/new.html\nD\tn/gone.html\nM\tn/index.html\nM\tsitemap.xml';
const fake = (live = () => true) => { const posts = [], gets = []; return { posts, gets, fetchFn: async (u, o) => {
  if (o?.method === 'POST') { posts.push({ u, b: JSON.parse(o.body) }); return { status: u.includes('naver') ? 200 : 202 }; }
  gets.push(u); return { status: live(u) ? 200 : 404 }; } }; };

await t('plan: 새·바뀐·지운 공고 + 홈 + /n/ · n/index.html·다른 파일 빼고 · 200 확인은 새 페이지 · 100개까지', async () => {
  const p = plan(L);
  assert.deepEqual(p.urls, ['https://seoul-cheongyak-check.pages.dev', SITE + 'n/', SITE + 'n/old', SITE + 'n/new', SITE + 'n/gone']); assert.equal(p.probe, SITE + 'n/new');
  assert.equal(plan('D\tn/gone.html').probe, null); assert.equal(plan('M\tn/index.html\nM\trss.xml'), null); assert.equal(plan(''), null);
  assert.equal(plan(Array.from({ length: 150 }, (_, k) => `A\tn/x${k}.html`).join('\n')).urls.length, 100); });
await t('run: 키 파일·새 주소가 200 되면 두 곳에 같은 본문 POST · 응답 코드 로그', async () => {
  const f = fake(), logs = []; await run({ list: L, key: K, keyFile: K + '\n', fetchFn: f.fetchFn, sleep: async () => {}, log: s => logs.push(s) });
  assert.deepEqual(f.posts.map(x => x.u), ['https://api.indexnow.org/indexnow', 'https://searchadvisor.naver.com/indexnow']);
  assert.deepEqual(f.posts[0].b, { host: 'seoul-cheongyak-check.pages.dev', key: K, keyLocation: `${SITE}${K}.txt`, urlList: plan(L).urls });
  assert.ok(f.gets.every(u => !u.includes('gone'))); assert.match(logs.join('\n'), /api\.indexnow\.org → 202[\s\S]*searchadvisor\.naver\.com → 200/); });
await t('run: 반영될 때까지 15초 간격 · 5분(20번) 넘으면 안 보내고 건너뜀', async () => {
  let n = 0, waits = 0; const f = fake(() => ++n > 6); await run({ list: L, key: K, keyFile: K, fetchFn: f.fetchFn, sleep: async ms => { assert.equal(ms, 15e3); waits++; }, log: () => {} });
  assert.equal(waits, 3); assert.equal(f.posts.length, 2);
  const g = fake(() => false), logs = []; await run({ list: L, key: K, keyFile: K, fetchFn: g.fetchFn, sleep: async () => {}, log: s => logs.push(s) });
  assert.equal(g.posts.length, 0); assert.match(logs[0], /300초 안에 사이트 반영 안 됨/); });
await t('run: 바뀐 게 없거나 키가 없거나 키 파일과 다르면 아무 요청도 안 함 · 보내기 실패해도 throw 안 함', async () => {
  for (const o of [{ list: 'M\tn/index.html' }, { list: L, key: '' }, { list: L, key: K, keyFile: 'other' }, { list: L, key: '../x', keyFile: '../x' }]) {
    const f = fake(); await run({ keyFile: K, key: K, ...o, fetchFn: f.fetchFn, sleep: async () => {}, log: () => {} }); assert.equal(f.posts.length + f.gets.length, 0); }
  const logs = []; await run({ list: L, key: K, keyFile: K, sleep: async () => {}, log: s => logs.push(s), fetchFn: async (u, o) => { if (o?.method) throw new TypeError('x'); return { status: 200 }; } });
  assert.equal(logs.filter(s => /실패 TypeError/.test(s)).length, 2); });
console.log(`indexnow_check ${ok}/4`);
