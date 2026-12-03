// IndexNow 알림 (feed.yml '바뀌었으면 커밋' 다음 · 2026-12-03, docs/design/IndexNow.md)
// 사용: node scripts/indexnow.mjs <목록 파일>   목록 = `git diff --cached --name-status -- n` 출력 (A/M/D <tab> n/아이디.html)
// - 키는 Variables INDEXNOW_KEY · 저장소 루트의 {키}.txt 와 같을 때만 보냄
// - 사이트에 키 파일과 첫 새 주소가 200 이 될 때까지 15초 간격 · 최대 5분 기다린 뒤 보냄 (지운 페이지는 확인 대상 아님)
// - 실패해도 throw 하지 않음 · 응답 코드만 로그
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

export const SITE = 'https://seoul-cheongyak-check.pages.dev/';
export const ENDPOINTS = ['https://api.indexnow.org/indexnow', 'https://searchadvisor.naver.com/indexnow'];
const MAX = 100;

// 목록 줄 → 홈은 끝 슬래시 없이(네이버가 '…pages.dev/' 를 422 로 거절, 2026-12-03) · { urls: 알릴 주소(최대 100), probe: 200 확인할 주소 } · 바뀐 공고 페이지가 없으면 null
export function plan(text) {
  const rows = text.split('\n').map(l => l.trim().split(/\s+/)).filter(([s, p]) => /^[AMD]$/.test(s) && /^n\/[^/]+\.html$/.test(p || '') && p !== 'n/index.html');
  if (!rows.length) return null;
  const url = p => SITE + p.replace(/\.html$/, ''), live = rows.filter(r => r[0] !== 'D');
  const first = live.find(r => r[0] === 'A') || live[0];
  return { urls: [...new Set([SITE.slice(0, -1), SITE + 'n/', ...rows.map(r => url(r[1]))])].slice(0, MAX), probe: first ? url(first[1]) : null };
}

export async function run({ list, key, keyFile, fetchFn = fetch, sleep = ms => new Promise(r => setTimeout(r, ms)), log = console.log, tries = 20 }) {
  const p = plan(list || '');
  if (!p) return log('IndexNow: 바뀐 공고 페이지 없음 → 안 보냄');
  if (!/^[a-zA-Z0-9-]{8,128}$/.test(key || '') || keyFile?.trim() !== key) return log('IndexNow: 키 없음 또는 키 파일과 다름 → 안 보냄');
  const keyUrl = `${SITE}${key}.txt`, need = [keyUrl, p.probe].filter(Boolean);
  const ok = async u => { try { return (await fetchFn(`${u}?indexnow=${Date.now()}`, { cache: 'no-store' })).status === 200; } catch { return false; } };
  for (let n = 1; ; n++) {
    if ((await Promise.all(need.map(ok))).every(Boolean)) break;
    if (n >= tries) return log(`IndexNow: ${tries * 15}초 안에 사이트 반영 안 됨 → 건너뜀`);
    await sleep(15e3);
  }
  const body = JSON.stringify({ host: new URL(SITE).host, key, keyLocation: keyUrl, urlList: p.urls });
  for (const e of ENDPOINTS) {
    try { const r = await fetchFn(e, { method: 'POST', headers: { 'Content-Type': 'application/json; charset=utf-8' }, body }); log(`IndexNow: ${new URL(e).host} → ${r.status} (주소 ${p.urls.length}개)`); }
    catch (err) { log(`IndexNow: ${new URL(e).host} → 실패 ${err.name}`); }
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const key = process.env.INDEXNOW_KEY?.trim(), kf = key && fileURLToPath(new URL(`../${key}.txt`, import.meta.url));
  await run({ list: existsSync(process.argv[2] || '') ? readFileSync(process.argv[2], 'utf8') : '', key, keyFile: kf && existsSync(kf) ? readFileSync(kf, 'utf8') : '' })
    .catch(e => console.log(`IndexNow: 오류 ${e.name}`));   // 피드는 멈추지 않음
}
