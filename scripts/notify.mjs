// 새 공고 텔레그램 알림 (feed.yml '공고 받기' 다음 · 2026-11-30, docs/design/텔레그램_공유.md)
// - Secrets TELEGRAM_BOT_TOKEN · TELEGRAM_CHAT_ID 둘 다 있을 때만. 없으면 아무것도 안 하고 끝 (sent.json 도 안 만듦)
// - 보낸 기록 feed/sent.json { new: {id: 보낸날}, due: {id: 보낸날} } · 60일 지난 기록은 지움
// - 첫 실행(sent.json 없음)은 지금 공고를 '보낸 것'으로만 표시하고 보내지 않음 (한꺼번에 쏟아지지 않게)
// - 토큰이 든 주소·응답 본문은 로그에 안 남김 (상태 번호와 건수만)
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

export const SITE = 'https://seoul-cheongyak-check.pages.dev/';
const ORG = { 청년안심: '청년안심주택' }, MAX = 10, KEEP = 60;
export const kst = (d = new Date()) => new Date(d.getTime() + 9 * 3600e3).toISOString().slice(0, 10);
const days = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5), md = d => d.slice(5).replace('-', '.');
// 사이트 index.html phaseOf 와 같은 규칙
const phase = (i, t) => i.closed || (i.to && !i.startOnly && i.to < t) ? 'done' : ((i.startOnly ? i.to : i.from) || '') > t ? 'plan' : 'now';
const rankDue = (i, t) => (i.rk || []).find(r => r.to === t)?.l || '';   // 순위별 접수: 오늘 마감인 순위
const dueToday = (i, t) => !i.startOnly && (i.to === t || !!rankDue(i, t)) && phase(i, t) !== 'done';
const dueKey = (i, t) => i.rk ? `${i.id}@${t}` : i.id;   // 순위마다 한 번씩

export function line(i, t) {
  const gu = i.region.match(/서울\S*\s+(\S+구)/)?.[1] || '';
  const period = i.rk ? i.rk.map(r => `${r.l} ${md(r.from)}${r.to !== r.from ? `~${md(r.to)}` : ''}`).join(' · ') : i.startOnly ? `청약신청일 ${md(i.to)}` : i.from && i.to ? `${md(i.from)}~${md(i.to)}` : i.to ? `~${md(i.to)}` : '일정은 공고 원문에서';
  const d = dueToday(i, t) ? `오늘 ${rankDue(i, t)} 마감`.replace('  ', ' ') : '';   // D-n 은 안 씀 (접수 날짜가 이미 있음 · 2026-12-15)
  return `🏠 ${i.title} · ${[gu, i.kind].filter(Boolean).join('·')} · 접수 ${period}${d ? ` ${d}` : ''} · 출처 ${i.direct ? '단지 직접' : ORG[i.org] || i.org} · 판정하러 가기 → ${SITE}#n/${i.id}`;
}
export const dueLine = (i, t = '') => `⏰ 오늘 ${rankDue(i, t) ? `${rankDue(i, t)} ` : ''}마감 · ${i.title} · 판정하러 가기 → ${SITE}#n/${i.id}`;

// feed: notices.json 내용 · sent: sent.json 내용(없으면 null) → 새 sent (보내기 성공한 것만 기록)
export async function run({ token, chat, feed, sent, today = kst(), fetch: f = fetch, log = console.log }) {
  if (!token || !chat) { log('텔레그램 · Secrets 없음 → 건너뜀'); return null; }
  const items = feed.items || [], out = { new: { ...sent?.new }, due: { ...sent?.due } };
  for (const k of ['new', 'due']) for (const [id, d] of Object.entries(out[k])) if (days(d, today) > KEEP) delete out[k][id];
  if (!sent) { for (const i of items) { out.new[i.id] = today; if (dueToday(i, today)) out.due[dueKey(i, today)] = today; } log(`텔레그램 · 첫 실행 → 공고 ${items.length}건 표시만 (안 보냄)`); return out; }
  const send = async text => {
    try { const r = await f(`https://api.telegram.org/bot${token}/sendMessage`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ chat_id: chat, text }) });
      if (!r.ok) log(`텔레그램 · 보내기 실패 ${r.status}`); return r.ok; } catch { log('텔레그램 · 보내기 실패 network'); return false; }
  };
  const fresh = items.filter(i => !out.new[i.id] && phase(i, today) !== 'done'), dues = items.filter(i => dueToday(i, today) && !out.due[dueKey(i, today)]);
  let n = 0;
  if (fresh.length > MAX) {   // 소스가 한동안 막혔다 풀리는 경우 등: 한 통으로 묶음
    const c = p => fresh.filter(i => phase(i, today) === p).length;
    if (await send(`🏠 새 공고 ${fresh.length}건 (진행 중 ${c('now')} · 접수 예정 ${c('plan')}) · 판정하러 가기 → ${SITE}#notices`)) { n++; for (const i of fresh) { out.new[i.id] = today; if (dueToday(i, today)) out.due[dueKey(i, today)] = today; } }
  } else for (const i of fresh) if (await send(line(i, today))) { n++; out.new[i.id] = today; if (dueToday(i, today)) out.due[dueKey(i, today)] = today; }   // 새 공고 글에 '오늘 마감'이 이미 들어감
  for (const i of dues) if (!out.due[dueKey(i, today)] && await send(dueLine(i, today))) { n++; out.due[dueKey(i, today)] = today; }
  log(`텔레그램 · 새 공고 ${fresh.length} · 오늘 마감 ${dues.length} · 보냄 ${n}통`);
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const FEED = new URL('../feed/notices.json', import.meta.url), SENT = new URL('../feed/sent.json', import.meta.url);
  const out = await run({ token: process.env.TELEGRAM_BOT_TOKEN, chat: process.env.TELEGRAM_CHAT_ID, feed: JSON.parse(readFileSync(FEED, 'utf8')), sent: existsSync(SENT) ? JSON.parse(readFileSync(SENT, 'utf8')) : null });
  if (out) writeFileSync(SENT, JSON.stringify(out, null, 1) + '\n');
}
