// 공고별 정적 페이지 (검색 노출용 · 2026-12-01, docs/design/공고페이지.md)
// feed/notices.json + feed/detail/{id}.json → n/{id}.html · n/index.html(목록) · sitemap.xml · rss.xml
// - 스크립트 없는 HTML (CSP 해시 무관) · 판정은 하지 않고 공고 내용만 → "판정하러 가기" = 앱 /#n/{id}
// - 피드에서 빠진 공고 페이지는 지움 · 날짜가 바뀌어도 내용이 같으면 파일도 같게 (오늘 날짜를 넣지 않음)
import { readFileSync, writeFileSync, existsSync, mkdirSync, readdirSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SITE } from './notify.mjs';
import { INCOME_TABLE } from './detail.mjs';

const ORG = { 청년안심: '청년안심주택' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const dot = d => (d || '').replaceAll('-', '.');
const period = i => i.startOnly ? `청약신청일 ${dot(i.to)}` : i.from && i.to ? `${dot(i.from)} ~ ${dot(i.to)}` : i.to ? `~ ${dot(i.to)}` : '공고 원문에서 확인';
const org = i => i.direct ? `${i.org} (단지 직접 모집)` : ORG[i.org] || i.org;
const desc = (i, d) => (d?.easy ? `${d.easy.summary} ${d.easy.who}` : `${i.region} ${i.kind} · 접수 ${period(i)} · ${d?.target || org(i)}`).slice(0, 160);
const list = a => a?.length ? `<ul>${a.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
const row = (k, v) => v ? `<tr><th>${k}</th><td>${esc(v)}</td></tr>` : '';

// 소득 금액 한 줄 (2026-12-02, docs/design/공고페이지.md): 도시근로자 퍼센트가 있을 때만 · 공고에 적힌 금액(판정이 쓰는 cr.amt)이 있으면 그 값, 없으면 INCOME_TABLE × 퍼센트
const man = v => `약 월 ${Math.round(v).toLocaleString('ko-KR')}만 원`;
export function incomeLine(i, d) {
  const t = d?.income || ''; if (!/도시근로자/.test(t) || /중위/.test(t)) return '';
  const pcts = [...new Set([...t.matchAll(/(\d{2,3})\s*%/g)].map(m => +m[1]).filter(p => p >= 30 && p <= 200))].sort((a, b) => a - b).slice(0, 3);
  if (!pcts.length) return '';
  const amt = i.cr?.c?.find(c => c.k === 'income')?.amt;
  if (amt && Object.keys(amt).length) return `<p>공고 기준 ${Object.keys(amt).sort().slice(0, 2).map(k => `${k}인 ${man(amt[k])}`).join(' · ')} 이하</p><p class="muted">공고문에 적힌 금액을 만 원 단위로 반올림했어요.</p>`;
  return `<p>${pcts.map(p => `${p}% → 1인 ${man(INCOME_TABLE.base[0] * p / 100)} · 2인 ${man(INCOME_TABLE.base[1] * p / 100)} 이하`).join('<br>')}</p><p class="muted">${esc(INCOME_TABLE.label)} 기준으로 계산했어요. 1·2인 가구 가산 등은 공고 원문이 우선이에요.</p>`;
}

// 앱(index.html '안내서' 테마)과 같은 색·글꼴 → 공고 페이지에서 앱으로 넘어가도 같은 사이트로 보이게
const STYLE = `:root { --bg: #eceee9; --paper: #f7f8f4; --ink: #141a16; --muted: #4b564f; --line: #cbd1c8; --accent: #24412f; --apricot: #e8a865; --r2: 4px;
  --sans: "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Malgun Gothic", sans-serif; --serif: "Noto Serif KR", "Nanum Myeongjo", serif; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.7 var(--sans); }
main { max-width: 720px; margin: 0 auto; padding: 32px max(16px, env(safe-area-inset-left, 0px)) 48px; }
h1 { font: 700 24px/1.4 var(--serif); margin: 8px 0 4px; word-break: keep-all; }
h2 { font: 700 18px/1.5 var(--serif); margin: 24px 0 6px; }
.card { background: var(--paper); border-top: 1px solid var(--accent); border-radius: var(--r2); padding: 8px 24px 20px; margin-top: 16px; }
.muted { color: var(--muted); font-size: 14px; }
ul { padding-left: 20px; } a { color: var(--accent); }
table { border-collapse: collapse; width: 100%; font-size: 15px; } th, td { text-align: left; vertical-align: top; padding: 6px 8px 6px 0; border-bottom: 1px solid var(--line); } th { color: var(--muted); font-weight: 500; white-space: nowrap; }
.scroll { overflow-x: auto; }
.cta { display: inline-block; margin: 20px 0 4px; padding: 14px 22px; border-radius: 999px; background: var(--apricot); color: var(--ink); font-weight: 700; text-decoration: none; }
.cta:focus-visible, a:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.items li { margin: 10px 0; }`;

const page = ({ title, description, path, body }) => `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>${esc(title)}</title>
<meta name="description" content="${esc(description)}">
<link rel="canonical" href="${SITE}${path}">
<meta property="og:type" content="article">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(description)}">
<meta property="og:url" content="${SITE}${path}">
<meta property="og:image" content="${SITE}icons/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#eceee9">
<meta name="color-scheme" content="light">
<link rel="icon" href="/icons/icon-192.png" type="image/png">
<link rel="alternate" type="application/rss+xml" title="청약 체크 새 공고" href="/rss.xml">
<link href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/static/pretendard.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/@fontsource/noto-serif-kr@5.3.1/700.css" rel="stylesheet">
<style>
${STYLE}
</style>
</head>
<body>
<main>
${body}
</main>
</body>
</html>
`;

export function noticePage(i, d) {
  const supply = d?.supply?.filter(s => Object.values(s).some(Boolean)) || [];
  const cols = [['type', '유형'], ['area', '면적'], ['units', '호수'], ['price', '보증금·임대료'], ['movein', '입주']].filter(([k]) => supply.some(s => s[k]));
  const facts = [row('지역', d?.addr || i.region), row('종류', i.kind), row('접수', period(i)), row('공고일', dot(i.posted)), row('출처', org(i)), row('문의', d?.contact)].join('');
  const sections = d ? [
    d.target && `<h2>신청 대상</h2><p>${esc(d.target)}</p>`,
    d.eligibility?.length && `<h2>자격 요건</h2>${list(d.eligibility)}`,
    (d.income || d.asset || d.car) && `<h2>소득·자산 기준</h2><table>${row('소득', d.income)}${row('자산', d.asset)}${row('자동차', d.car)}</table>${incomeLine(i, d)}`,
    supply.length && cols.length && `<h2>공급 내용</h2><div class="scroll"><table><tr>${cols.map(([, l]) => `<th>${l}</th>`).join('')}</tr>${supply.map(s => `<tr>${cols.map(([k]) => `<td>${esc(s[k])}</td>`).join('')}</tr>`).join('')}</table></div>`,
    d.schedule?.length && `<h2>일정</h2><table>${d.schedule.map(s => row(esc(s.label), s.date)).join('')}</table>`,
    d.apply && `<h2>신청 방법</h2><p>${esc(d.apply)}</p>`,
    d.costs?.length && `<h2>비용</h2>${list(d.costs)}`,
    d.special?.length && `<h2>유의 사항</h2>${list(d.special)}`,
  ].filter(Boolean).join('\n') : '';
  return page({
    title: `${i.title} — ${i.region} ${i.kind} | 청약 체크`, description: desc(i, d), path: `n/${i.id}`,
    body: `<a href="/n/">← 서울 청약·임대 공고 전체</a>
<h1>${esc(i.title)}</h1>
<p class="muted">${esc(i.region)} · ${esc(i.kind)} · 접수 ${esc(period(i))}</p>
<a class="cta" href="/#n/${i.id}">내 조건으로 신청 가능한지 판정하러 가기 →</a>
<p class="muted">생년월일·소득·자산을 넣으면 예비 판정을 보여 줘요. 입력한 정보는 이 기기에만 저장돼요.</p>
${d?.easy ? `<div class="card easy"><h2>한눈에 보기</h2><p>${esc(d.easy.summary)}</p><p><b>이런 분께 맞아 보여요</b> · ${esc(d.easy.who)}</p>${d.easy.watch?.length ? `<p><b>신청 전에 확인할 것</b></p>${list(d.easy.watch)}` : ''}<p class="muted">공고 요약을 AI 가 쉬운 말로 다시 정리한 것이에요. 신청할 수 있는지는 위 버튼의 예비 판정과 공고 원문으로 확인하세요.</p></div>` : ''}
<div class="card"><table>${facts}</table>
${sections || '<p>세부 조건은 아직 정리하지 못했어요. 아래 공고 원문에서 확인해 주세요.</p>'}
<h2>공고 원문</h2><p><a href="${esc(i.url)}" rel="noopener nofollow">${esc(org(i))} 공고 원문 보기 ↗</a></p>
<p class="muted">${d ? '위 내용은 공고문을 자동으로 읽어 정리한 요약이라 틀릴 수 있어요. ' : ''}신청 전에 꼭 공고 원문을 확인하세요.</p></div>`,
  });
}

export function indexPage(items) {
  return page({
    title: '서울 청년·신혼 임대 공고, PDF 안 열고 내가 되는지 30초 확인 | 청약 체크', path: 'n/',
    description: '큰 청약 사이트에 잘 안 뜨는 청년안심주택·민간 단지 모집 공고까지. 공고마다 신청 대상·소득·자산 기준을 정리하고, 내 조건으로 되는지 바로 예비 판정.',
    body: `<a href="/">← 청약 체크</a>
<h1>서울 청년·신혼 임대 공고, PDF 안 열고 내가 되는지 30초 확인</h1>
<p class="muted">LH·SH·청년안심주택·마이홈 공고와 단지가 자기 사이트에만 올리는 공실 모집 · ${items.length}건</p>
<a class="cta" href="/#notices">내 조건으로 신청 가능한 공고 찾기 →</a>
<div class="card"><ul class="items">${items.map(i => `<li><a href="/n/${i.id}">${esc(i.title)}</a><br><span class="muted">${esc(i.region)} · ${esc(i.kind)} · 접수 ${esc(period(i))} · ${esc(org(i))}</span></li>`).join('')}</ul></div>`,
  });
}

const lastmod = (i, d) => d?.read || i.posted || '';
export function sitemap(items, details) {
  const u = (loc, lm) => `  <url><loc>${SITE}${loc}</loc>${lm ? `<lastmod>${lm}</lastmod>` : ''}</url>`;
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${[u(''), u('n/'), u('privacy'), u('terms'), ...items.map(i => u(`n/${i.id}`, lastmod(i, details[i.id])))].join('\n')}
</urlset>
`;
}

export function rss(items, details) {
  const date = d => new Date(`${d}T09:00:00+09:00`).toUTCString();
  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
<title>청약 체크 — 서울 청약·임대 새 공고</title>
<link>${SITE}</link>
<description>서울 청약·임대 공고와 단지 공실 모집을 한곳에서, 내 조건으로 신청 가능한지 예비 판정</description>
<language>ko</language>
${items.map(i => `<item><title>${esc(i.title)}</title><link>${SITE}n/${i.id}</link><guid>${SITE}n/${i.id}</guid>${i.posted ? `<pubDate>${date(i.posted)}</pubDate>` : ''}<description>${esc(desc(i, details[i.id]))}</description></item>`).join('\n')}
</channel>
</rss>
`;
}

// 첫 화면(index.html) 맨 아래 검색엔진용 링크: 최근 공고 HOME_N 개 (자바스크립트 없이 보이는 <a href="/n/{id}">) · 표시 사이 내용만 바꿈
export const HOME_N = 20, HOME_A = '<!-- 공고 링크 시작', HOME_B = '<!-- 공고 링크 끝 -->';
export function homeLinks(html, items) {
  const a = html.indexOf(HOME_A), b = html.indexOf(HOME_B); if (a < 0 || b < a) return html;
  const head = html.slice(0, html.indexOf('\n', a) + 1);
  return `${head}<ul>${items.slice(0, HOME_N).map(i => `<li><a href="/n/${i.id}">${esc(i.title)}</a></li>`).join('')}</ul>\n${html.slice(b)}`;
}

// root: 저장소 폴더 (검사는 임시 폴더에 feed/ 를 두고 부름)
export function build(root) {
  const feed = JSON.parse(readFileSync(join(root, 'feed/notices.json'), 'utf8'));
  const items = [...feed.items].sort((a, b) => (b.posted || '').localeCompare(a.posted || '') || a.id.localeCompare(b.id));
  const details = {};
  for (const i of items) { const p = join(root, `feed/detail/${i.id}.json`); if (i.detail && existsSync(p)) details[i.id] = JSON.parse(readFileSync(p, 'utf8')); }
  const dir = join(root, 'n'); mkdirSync(dir, { recursive: true });
  const keep = new Set(['index.html', ...items.map(i => `${i.id}.html`)]);
  for (const f of readdirSync(dir)) if (!keep.has(f)) rmSync(join(dir, f));
  for (const i of items) writeFileSync(join(dir, `${i.id}.html`), noticePage(i, details[i.id]));
  writeFileSync(join(dir, 'index.html'), indexPage(items));
  writeFileSync(join(root, 'sitemap.xml'), sitemap(items, details));
  writeFileSync(join(root, 'rss.xml'), rss(items, details));
  const ip = join(root, 'index.html'); if (existsSync(ip)) { const h = readFileSync(ip, 'utf8'), n = homeLinks(h, items); if (n !== h) writeFileSync(ip, n); }
  return { pages: items.length, details: Object.keys(details).length };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const r = build(fileURLToPath(new URL('..', import.meta.url)));
  console.log(`공고 페이지 ${r.pages}개 (상세 ${r.details}) · sitemap.xml · rss.xml`);
}
