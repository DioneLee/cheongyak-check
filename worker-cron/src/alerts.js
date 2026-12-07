// 맞춤 알림 (2026-12-02, docs/design/맞춤알림.md): 텔레그램 봇 1:1 대화 · 저장은 KV SUBS 에 대화 ID → 알림 코드(y1995i300h1)뿐
// - 사이트 버튼 → t.me/<봇>?start=<코드> → 봇이 저장할 값을 보여 주고 [알림 켜기] 를 눌렀을 때만 저장 · /stop 이면 바로 지움
// - Cron 마다 사이트 feed/notices.json 의 새 공고 × 코드(subJudge) → '어려움'이 아닌 것만 사람마다 한 통
// - 토큰·대화 ID 는 로그에 남기지 않는다 (건수만)
import FT from '../../lib/feed-tools.js';

export const SITE = 'https://seoul-cheongyak-check.pages.dev/';
const MAX_LINES = 10, SEND_PER_RUN = 40;   // ponytail: 무료 Worker 한 번 실행에 바깥 요청 50개 → 한 번에 40통, 남은 건 큐에 두고 다음 시간에 (구독자 수백 명이면 유료 플랜 또는 Queues)
const kst = (d = new Date()) => new Date(d.getTime() + 9 * 3600e3).toISOString().slice(0, 10);
const phase = (i, t) => i.closed || (i.to && !i.startOnly && i.to < t) ? 'done' : ((i.startOnly ? i.to : i.from) || '') > t ? 'plan' : 'now';   // notify.mjs 와 같은 규칙

export function describe(code) {
  const s = FT.subParse(code); if (!s) return null;
  return `${s.tier === 'newlywed' ? '신혼부부' : '청년'} · ${s.year}년생 · ${s.tier === 'newlywed' ? '부부 합산 ' : s.hh > 1 ? '가구 ' : ''}월 소득 약 ${s.inc.toLocaleString('ko-KR')}만 원 · ${s.hh}인 가구`;
}
const STORE = '저장하는 것: 텔레그램 대화 ID 와 위 네 값(유형·출생연도·월 소득(10만 원 아래 버림)·가구원 수)뿐이에요. 생년월일·자산·이름은 저장하지 않아요. /stop 을 보내면 바로 지워요.';

// 봇이 받은 메시지·버튼 → 답장 { text, keyboard? } 과 저장 변경
export async function onUpdate(u, env, { send, answer }) {
  const cq = u.callback_query, m = u.message, chat = cq?.message?.chat || m?.chat;
  if (!chat || chat.type !== 'private') return;
  const key = `s:${chat.id}`;
  if (cq) {
    await answer(cq.id);
    const code = /^on:(.+)$/.exec(cq.data || '')?.[1];
    if (!describe(code)) return;
    await env.SUBS.put(key, '', { metadata: { c: code } });
    return send(chat.id, `맞춤 알림을 켰어요 ✅\n${describe(code)}\n새 공고가 올라오면 나이·소득 기준에 걸리지 않는 공고만 보내 드려요. 조건을 바꾸려면 사이트에서 버튼을 다시 누르세요. 끄기: /stop`);
  }
  const text = (m.text || '').trim();
  if (/^\/stop\b/.test(text)) { await env.SUBS.delete(key); return send(chat.id, '맞춤 알림을 끄고 저장한 값을 지웠어요.'); }
  const code = /^\/start\s+(\S+)$/.exec(text)?.[1];
  if (describe(code)) return send(chat.id, `이 조건으로 맞춤 알림을 받을까요?\n${describe(code)}\n\n${STORE}`, [[{ text: '알림 켜기', callback_data: `on:${code}` }]]);
  return send(chat.id, `청약 체크 맞춤 알림 봇이에요. 사이트의 '내 점수계산'에서 조건을 넣고 '내 조건 맞춤 알림 받기'를 누르면 켤 수 있어요 → ${SITE}\n끄기: /stop`);
}

// 새 공고 → 큐에 쌓고 큐에서 최대 SEND_PER_RUN 통 보냄. 첫 실행은 지금 공고를 본 것으로만 표시
export async function runAlerts(env, { fetchFn = fetch, send, today = kst(), log = console.log } = {}) {
  const feed = await (await fetchFn(`${SITE}feed/notices.json`, { cf: { cacheTtl: 0 } })).json();
  const items = (feed.items || []).filter(i => i.region?.startsWith('서울')), seenRaw = await env.SUBS.get('seen', 'json');
  const queue = (await env.SUBS.get('queue', 'json')) || [];
  const fresh = seenRaw ? items.filter(i => !seenRaw.includes(i.id) && phase(i, today) !== 'done') : [];
  if (fresh.length) {
    let cursor; do {
      const l = await env.SUBS.list({ prefix: 's:', cursor }); cursor = l.list_complete ? null : l.cursor;
      for (const k of l.keys) {
        // ✅ = 공고에 나이·소득 기준이 있고 걸리지 않음 · ❔ = 공고에 나이·소득 기준이 없음 (subJudge 는 무주택·자동차를 몰라 거의 늘 unk 라 표시 기준으로 못 씀)
        const code = k.metadata?.c, hit = fresh.filter(i => FT.subJudge(code, i.cr, today) !== 'no').map(i => [i, i.cr?.c?.some(c => c.k === 'age' || c.k === 'income')]);
        if (!hit.length) continue;
        const lines = hit.slice(0, MAX_LINES).map(([i, ai]) => `${ai ? '✅' : '❔'} ${i.title} → ${SITE}#n/${i.id}`);
        queue.push({ chat: k.name.slice(2), text: `🏠 내 조건 맞춤 새 공고 ${hit.length}건\n${lines.join('\n')}${hit.length > MAX_LINES ? `\n… 외 ${hit.length - MAX_LINES}건 → ${SITE}#notices` : ''}${hit.some(([, ai]) => ai) ? '\n✅ 내 나이·소득으로 신청할 수 있는 공고예요. 무주택·자산 조건은 링크에서 확인해 주세요.' : ''}${hit.some(([, ai]) => !ai) ? '\n❔ 공고에서 나이·소득 기준을 찾지 못했어요. 링크에서 확인해 주세요.' : ''}` });   // 메시지에 있는 표시만 설명
      }
    } while (cursor);
  }
  let n = 0; const left = [];
  for (const q of queue) {
    if (n >= SEND_PER_RUN) { left.push(q); continue; }
    if (await env.SUBS.get(`s:${q.chat}`) === null) continue;   // 큐에 있는 동안 /stop 한 사람
    n++; const r = await send(q.chat, q.text);
    if (r === 403) await env.SUBS.delete(`s:${q.chat}`);   // 봇을 차단·삭제한 사람 → 저장값 지움
    else if (!r) left.push(q);
  }
  if (fresh.length || !seenRaw) await env.SUBS.put('seen', JSON.stringify(items.map(i => i.id)));
  if (queue.length || left.length) await env.SUBS.put('queue', JSON.stringify(left));
  log(`맞춤 알림 · ${seenRaw ? `새 공고 ${fresh.length}` : `첫 실행 → 공고 ${items.length}건 표시만`} · 보냄 ${n} · 남음 ${left.length}`);
}

// 텔레그램 API (토큰은 env 에만) — 보낸 결과: true · 403(차단) · false(그 밖 실패)
export function telegram(env, fetchFn = fetch) {
  const call = (m, body) => fetchFn(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${m}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  return {
    call,
    send: async (chat, text, keyboard) => { try { const r = await call('sendMessage', { chat_id: chat, text, disable_web_page_preview: true, ...(keyboard ? { reply_markup: { inline_keyboard: keyboard } } : {}) }); return r.ok ? true : r.status === 403 ? 403 : false; } catch { return false; } },
    answer: id => call('answerCallbackQuery', { callback_query_id: id }).catch(() => {}),
  };
}
