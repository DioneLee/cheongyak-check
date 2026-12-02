// Cron 이 부르면 GitHub Actions '공고 피드' workflow_dispatch(from_cron=true) 를 한 번 부른다. 토큰은 env.GH_TOKEN (wrangler secret) — 로그에 찍지 않는다.
export const why = s => s === 401 || s === 403 ? '토큰 만료/권한 오류 (GH_TOKEN 을 새로 만들어 넣기 · Actions: Read and write)' : s === 404 ? '저장소·workflow 이름 확인' : s === 422 ? 'ref·inputs 확인 (workflow 에 from_cron 입력이 있는지)' : s === 0 ? 'GH_TOKEN 없음 (npx wrangler secret put GH_TOKEN)' : 'GitHub 응답 오류';
export async function dispatch(env, fetchFn = fetch) {
  if (!env.GH_TOKEN) return { ok: false, status: 0, why: why(0) };
  const r = await fetchFn(`https://api.github.com/repos/${env.REPO}/actions/workflows/${env.WORKFLOW}/dispatches`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'cheongyak-feed-cron', 'Content-Type': 'application/json' },
    body: JSON.stringify({ ref: env.REF || 'main', inputs: { from_cron: 'true' } }),
  });
  if (r.status === 204) return { ok: true, status: 204 };
  const detail = (await r.text()).slice(0, 200).split(env.GH_TOKEN).join('***');
  return { ok: false, status: r.status, why: why(r.status), detail };
}
import { onUpdate, runAlerts, telegram } from './alerts.js';
// 맞춤 알림 켜짐 = 비밀값 TELEGRAM_BOT_TOKEN · TG_HOOK_SECRET + KV SUBS 가 다 있을 때 (없으면 예전처럼 피드 실행 요청만)
const alertsOn = env => !!(env.TELEGRAM_BOT_TOKEN && env.TG_HOOK_SECRET && env.SUBS && env.HOOK_URL);
async function ensureHook(env, tg) {   // 웹훅 주소가 바뀌었을 때만 텔레그램에 한 번 등록 (토큰을 손으로 명령줄에 넣지 않게)
  const want = `${env.HOOK_URL}|${env.TG_HOOK_SECRET.length}`; if (await env.SUBS.get('hook') === want) return;
  const r = await tg.call('setWebhook', { url: env.HOOK_URL, secret_token: env.TG_HOOK_SECRET, allowed_updates: ['message', 'callback_query'] });
  if (r.ok) { await env.SUBS.put('hook', want); console.log('맞춤 알림 · 웹훅 등록함'); } else console.error(`맞춤 알림 · 웹훅 등록 실패 ${r.status}`);
}
export default {
  async fetch(req, env) {   // 텔레그램 웹훅만 받는다 (비밀 헤더가 맞을 때만)
    if (!alertsOn(env) || req.method !== 'POST' || new URL(req.url).pathname !== '/tg' || req.headers.get('X-Telegram-Bot-Api-Secret-Token') !== env.TG_HOOK_SECRET) return new Response('not found', { status: 404 });
    try { await onUpdate(await req.json(), env, telegram(env)); } catch (e) { console.error(`맞춤 알림 · 메시지 처리 실패 ${e.name}`); }
    return new Response('ok');   // 실패해도 200 (텔레그램이 같은 메시지를 계속 다시 보내지 않게)
  },
  async scheduled(event, env) {
    if (alertsOn(env)) { const tg = telegram(env); try { await ensureHook(env, tg); await runAlerts(env, { send: tg.send }); } catch (e) { console.error(`맞춤 알림 실패 ${e.name}: ${e.message}`.split(env.TELEGRAM_BOT_TOKEN).join('***')); } }
    const res = await dispatch(env);
    if (res.ok) { console.log(`공고 피드 실행 요청함 (${event.cron})`); return; }
    console.error(`공고 피드 실행 요청 실패: ${res.status} ${res.why}${res.detail ? ` · ${res.detail}` : ''}`);
    throw new Error(`dispatch ${res.status}: ${res.why}`);   // Cloudflare 대시보드에 실패로 보이게
  },
};
