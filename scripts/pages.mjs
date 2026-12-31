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
const period = i => i.rk ? i.rk.map(r => `${r.l} ${dot(r.from)}${r.to !== r.from ? ` ~ ${dot(r.to)}` : ''}`).join(' · ') : i.startOnly ? `청약신청일 ${dot(i.to)}` : i.from && i.to ? `${dot(i.from)} ~ ${dot(i.to)}` : i.to ? `~ ${dot(i.to)}` : '공고 원문에서 확인';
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
footer { max-width: 720px; margin: 0 auto; padding: 0 max(16px, env(safe-area-inset-left, 0px)) 40px; }
h1 { font: 700 24px/1.4 var(--serif); margin: 8px 0 4px; word-break: keep-all; }
h2 { font: 700 18px/1.5 var(--serif); margin: 24px 0 6px; }
.card { background: var(--paper); border-top: 1px solid var(--accent); border-radius: var(--r2); padding: 8px 24px 20px; margin-top: 16px; }
.muted { color: var(--muted); font-size: 14px; }
ul { padding-left: 20px; } a { color: var(--accent); }
table { border-collapse: collapse; width: 100%; font-size: 15px; } th, td { text-align: left; vertical-align: top; padding: 6px 8px 6px 0; border-bottom: 1px solid var(--line); } th { color: var(--muted); font-weight: 500; white-space: nowrap; }
.scroll { overflow-x: auto; }
.cta { display: inline-block; margin: 20px 0 4px; padding: 14px 22px; border-radius: 999px; background: var(--apricot); color: var(--ink); font-weight: 700; text-decoration: none; }
.cta:focus-visible, a:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
.items li { margin: 10px 0; }
.sect { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 0; padding: 0; list-style: none; } .sect a { display: inline-block; padding: 6px 12px; border-radius: 999px; background: var(--paper); text-decoration: none; font-size: 14px; } .sect a[aria-current] { background: var(--accent); color: var(--paper); }`;

// 검색 결과에 '청약 체크 › 서울 청약·임대 공고 › …' 경로로 보이게 (BreadcrumbList · 2026-12-21 사용자: 구글·네이버 검색 결과) · pages.py crumbs 와 같음
const crumbs = (title, path) => {
  const c = [['청약 체크', '']];
  if (path.startsWith('n/') && path !== 'n/') c.push(['서울 청약·임대 공고', 'n/']);
  if (/^n\/\d{4}-\d{2}\//.test(path)) c.push(['지난 공고', 'n/past/']);
  if (path.startsWith('guide/') && path !== 'guide/') c.push(['청약 안내', 'guide/']);
  c.push([title.split(' | ')[0].split(' — ')[0], path]);
  const ld = { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: c.map(([name, p], k) => ({ '@type': 'ListItem', position: k + 1, name, item: `${SITE}${p}` })) };
  return `<script type="application/ld+json">${JSON.stringify(ld).replaceAll('<', '\\u003c')}</script>`;
};
// noindex: 세부 조건을 못 정리한 공고 페이지는 검색에서 뺌 (2026-12-29 · pages.py 와 같음)
const NOINDEX = '<meta name="robots" content="noindex">\n';
const page = ({ title, description, path, body, noindex = false }) => `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>${esc(title)}</title>
<meta name="description" content="${esc(description)}">
${noindex ? NOINDEX : ''}<link rel="canonical" href="${SITE}${path}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="청약 체크">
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
${crumbs(title, path)}
</head>
<body>
<main>
${body}
</main>
<footer><p class="muted">청약 체크(청약체크) · 서울 청약·임대 공고를 모아 내 조건으로 신청할 수 있는지 미리 확인하는 서비스예요. 공고 내용의 출처는 마이홈포털·LH·SH·서울시 청년안심주택 등 각 기관 공고 원문이에요.<br><a href="/">청약 체크 홈</a> · <a href="/privacy">개인정보처리방침</a> · <a href="/terms">이용약관</a></p></footer>
</body>
</html>
`;

// 같은 기관 공고 먼저 최대 5개 · 3개보다 적으면 최신 공고로 채움 (pages.py related 와 같음)
export function related(i, items, k = 5) {
  const r = items.filter(x => x.id !== i.id && x.org === i.org).slice(0, k);
  if (r.length < 3) r.push(...items.filter(x => x.id !== i.id && !r.includes(x)).slice(0, k - r.length));
  return r;
}
export function noticePage(i, d, rel = []) {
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
<p class="muted">${d ? '위 내용은 공고문을 자동으로 읽어 정리한 요약이라 틀릴 수 있어요. ' : ''}신청 전에 꼭 공고 원문을 확인하세요.</p></div>
${rel.length ? `<h2>함께 보면 좋은 공고</h2><ul class="items">${itemsList(rel)}</ul>` : ''}
<h2>다른 공고 둘러보기</h2>${nav('')}`, noindex: !sections,
  });
}

// 사이트링크 후보 페이지 (2026-12-21 사용자: 구글에서 사이트 아래 메뉴처럼) — 진짜 주소로 나눈 목록 · 앱 화면은 #주소라 구글이 한 장으로 봄 · pages.py SECTIONS 와 같음
// 날짜에 따라 바뀌는 목록(지난 공고)은 만들지 않음 (같은 피드면 파일도 같게)
export const SECTIONS = [
  ['n/youth/', '청년안심주택', '서울 청년안심주택 모집 공고 | 청약 체크', '서울시 청년안심주택(역세권 청년주택) 공공·민간임대 모집 공고. 공고마다 신청 대상·소득·자산 기준과 접수 기간을 정리했어요.', i => i.org === '청년안심'],
  ['n/lh/', 'LH 임대', '서울 LH 임대주택 모집 공고 | 청약 체크', 'LH 서울지역 행복주택·매입임대·전세임대 모집 공고. 공고마다 신청 대상·소득·자산 기준과 접수 기간을 정리했어요.', i => i.org === 'LH'],
  ['n/sh/', 'SH 공공주택', '서울 SH 공공주택 모집 공고 | 청약 체크', 'SH 서울주택도시공사 매입임대·사회주택·장기전세 모집 공고. 공고마다 신청 대상과 접수 기간을 정리했어요.', i => i.org === 'SH'],
  ['n/danji/', '민간 단지 공실 모집', '서울 민간임대 단지 공실·추가 모집 공고 | 청약 체크', '큰 청약 사이트에 안 뜨고 단지 자기 사이트에만 올라오는 서울 민간임대 공실·추가 모집 공고를 모았어요.', i => !!i.direct],
];
const NAV = [['n/', '전체 공고'], ...SECTIONS.map(([p, l]) => [p, l]), ['n/past/', '지난 공고'], ['danji/', '청년안심주택 단지 목록'], ['calc/', '내 점수계산'], ['guide/', '청약 안내']];
const nav = cur => `<ul class="sect">${NAV.map(([p, l]) => `<li><a href="/${p}"${p === cur ? ' aria-current="page"' : ''}>${l}</a></li>`).join('')}</ul>`;
const itemsList = items => items.map(i => `<li><a href="/n/${i.id}">${esc(i.title)}</a><br><span class="muted">${esc(i.region)} · ${esc(i.kind)} · 접수 ${esc(period(i))} · ${esc(org(i))}</span></li>`).join('');
export function indexPage(items) {
  return page({
    title: '서울 청년·신혼 임대 공고 전체, 30초 자격 확인 | 청약 체크', path: 'n/',
    description: '큰 청약 사이트에 잘 안 뜨는 청년안심주택·민간 단지 모집 공고까지. 공고마다 신청 대상·소득·자산 기준을 정리하고, 내 조건으로 되는지 바로 예비 판정.',
    body: `<a href="/">← 청약 체크</a>
<h1>서울 청년·신혼 임대 공고, PDF 안 열고 내가 되는지 30초 확인</h1>
<p class="muted">LH·SH·청년안심주택·마이홈 공고와 단지가 자기 사이트에만 올리는 공실 모집 · ${items.length}건</p>
${nav('n/')}
<a class="cta" href="/#notices">내 조건으로 신청 가능한 공고 찾기 →</a>
<div class="card"><ul class="items">${itemsList(items)}</ul></div>`,
  });
}
export function sectionPage(path, label, title, description, items) {
  return page({ title, description, path, body: `<a href="/n/">← 서울 청약·임대 공고 전체</a>
<h1>${esc(title.split(' | ')[0])}</h1>
<p class="muted">${esc(description)} · ${items.length}건</p>
${nav(path)}
<a class="cta" href="/#notices">내 조건으로 신청 가능한 공고 찾기 →</a>
<div class="card">${items.length ? `<ul class="items">${itemsList(items)}</ul>` : '<p>지금은 올라온 공고가 없어요. 새 공고가 올라오면 여기에 보여요.</p>'}</div>` });
}
// 청년안심주택 단지 목록 (feed/danji.json · 확인 날짜(viewAt)는 넣지 않음 → 날마다 파일이 바뀌지 않게)
const comma = v => v.toLocaleString('ko-KR');
const won = v => v >= 10000 ? `${comma(Math.floor(v / 10000))}억${v % 10000 ? ` ${comma(v % 10000)}만` : ''}` : `${comma(v)}만`;
const rng = (a, f) => !a?.length || a[0] == null ? '' : a.length < 2 || a[1] == null || a[0] === a[1] ? f(a[0]) : `${f(a[0])}~${f(a[1])}`;
export function danjiPage(dj) {
  const by = (a, b) => (a.gu || '').localeCompare(b.gu || '') || (a.name || '').localeCompare(b.name || '');
  const ds = [...(dj?.danji || [])].sort(by), other = [...(dj?.other || [])].sort(by), man = v => `${comma(v)}만`;
  const li = d => {
    const nm = String(d.home || '').startsWith('http') ? `<a href="${esc(d.home)}" rel="noopener nofollow">${esc(d.name)}</a>` : esc(d.name);
    const money = [rng(d.dep, won) && `보증금 ${rng(d.dep, won)}원`, rng(d.rent, man) && `월세 ${rng(d.rent, man)}원`].filter(Boolean).join(' · ');
    const info = [esc(d.gu), esc(d.sub || d.station || ''), money, esc(d.status || d.kind || '')].filter(Boolean).join(' · ');
    return `<li>${nm}<br><span class="muted">${info}</span></li>`;
  };
  return page({ title: '서울 청년안심주택 단지 목록 — 역·보증금·월세 | 청약 체크', path: 'danji/',
    description: `서울 청년안심주택(역세권 청년주택) 단지 ${ds.length}곳과 민간임대 단지 ${other.length}곳의 위치·가까운 역·보증금·월세를 한눈에.`,
    body: `<a href="/">← 청약 체크</a>
<h1>서울 청년안심주택 단지 목록</h1>
<p class="muted">단지 ${ds.length + other.length}곳 · 구 이름 순(민간임대 단지는 맨 아래) · 보증금·월세는 서울시 청년안심주택 단지 정보 기준이라 공고마다 달라요</p>
${nav('danji/')}
<a class="cta" href="/#danji">지도로 단지 보기 →</a>
<div class="card"><ul class="items">${[...ds, ...other].map(li).join('')}</ul></div>` });
}
export function calcPage() {
  return page({ title: '내 청약 점수·자격 계산 — 서울 청년·신혼 임대 | 청약 체크', path: 'calc/',
    description: '생년월일·소득·자산·자동차를 넣으면 서울 청년안심주택·행복주택·매입임대 공고에 신청할 수 있는지 예비 판정하고, 보증금·월세로 한 달 부담을 계산해요.',
    body: `<a href="/">← 청약 체크</a>
<h1>내 청약 점수·자격 계산</h1>
${nav('calc/')}
<a class="cta" href="/#diag">내 점수계산 시작하기 →</a>
<div class="card"><h2>무엇을 알려 주나요</h2><ul><li>공고별로 신청할 수 있어 보이는지 (나이·혼인·무주택·소득·자산·자동차 기준)</li><li>특별공급 소득 순위·지역 순위</li><li>보증금·월세·관리비와 대출 이자를 더한 한 달 부담</li><li>공고 보증금으로 받을 수 있는 대출과 필요한 내 돈</li></ul>
<h2>개인정보</h2><p>입력한 내용은 이 기기 브라우저에만 저장되고 서버로 보내지 않아요. 회원가입도 없어요.</p>
<p class="muted">예비 판정이에요. 최종 자격은 공고 원문과 사업 주체 심사로 정해져요.</p></div>` });
}

// 지난 공고 보관 (2026-12-21 사용자: 앱 목록은 30일, 웹페이지는 지우지 말자) — feed/archive.json 에 한 번이라도 나온 공고를 쌓고(앱은 안 받음) · pages.py 와 같음
// 공고 페이지 n/{id}.html 은 피드에서 빠져도 지우지 않음(마지막 모습 그대로) · 마감 달별 모음 n/YYYY-MM/ · 달 목록 n/past/
export const ARC_KEYS = ['id', 'org', 'title', 'region', 'kind', 'posted', 'from', 'to', 'startOnly', 'direct', 'url'];
const monthOf = a => { const v = String(a.to || a.posted || ''); return /^\d{4}-\d{2}/.test(v) ? v.slice(0, 7) : ''; };
const ymKo = ym => `${ym.slice(0, 4)}년 ${+ym.slice(5, 7)}월`;
export function pastPage(months) {
  return page({ title: '지난 서울 청약·임대 공고 — 마감 달별 모음 | 청약 체크', path: 'n/past/',
    description: '지금은 마감된 서울 청년안심주택·LH·SH·민간임대 모집 공고를 마감 달별로 모았어요. 다음 모집을 준비할 때 지난 공고의 조건·일정을 참고하세요.',
    body: `<a href="/n/">← 서울 청약·임대 공고 전체</a>
<h1>지난 서울 청약·임대 공고</h1>
<p class="muted">마감 달별 모음 · 공고 페이지는 마감 뒤에도 지우지 않아요</p>
${nav('n/past/')}
<div class="card"><ul class="items">${months.map(([ym, k]) => `<li><a href="/n/${ym}/">${ymKo(ym)} 마감 공고</a> <span class="muted">· ${k}건</span></li>`).join('')}</ul></div>` });
}
export function monthPage(ym, arr) {
  return page({ title: `${ymKo(ym)} 마감 서울 청약·임대 공고 | 청약 체크`, path: `n/${ym}/`,
    description: `${ymKo(ym)}에 접수가 끝난 서울 청년안심주택·LH·SH·민간임대 모집 공고 ${arr.length}건. 신청 대상·소득·자산 기준과 일정을 공고마다 정리했어요.`,
    body: `<a href="/n/past/">← 지난 공고 달별 모음</a>
<h1>${ymKo(ym)} 마감 서울 청약·임대 공고</h1>
<p class="muted">${arr.length}건 · 마감일 순 (마감일을 모르면 게시일 기준)</p>
${nav('')}
<div class="card"><ul class="items">${itemsList(arr)}</ul></div>` });
}

// 청약 안내 (2026-12-29) — 글은 scripts/guides/{slug}.html · 목록은 guides.json · pages.py guides 와 같음
const GUIDE_DIR = fileURLToPath(new URL('./guides/', import.meta.url));
export const guides = () => JSON.parse(readFileSync(join(GUIDE_DIR, 'guides.json'), 'utf8'));
const guideItems = (g, items) => items.filter(i => g.match.some(m => `${i.org} ${i.kind} ${i.title}`.includes(m))).slice(0, 5);
export function guidePage(g, body, gs, items) {
  const rel = guideItems(g, items);
  return page({ title: `${g.title} | 청약 체크`, description: g.description, path: `guide/${g.slug}`, body: `<a href="/guide/">← 청약 안내</a>
<h1>${esc(g.title)}</h1>
<p class="muted">${dot(g.checked)} 확인 · ${esc(g.note || '기준은 해마다 바뀌고 공고마다 다를 수 있어요. 신청 전에 공고문을 꼭 확인하세요.')}</p>
<div class="card">${body.trim()}</div>
<a class="cta" href="/#diag">내 조건으로 신청 가능한지 확인하기 →</a>
<p class="muted">생년월일·소득·자산을 넣으면 예비 판정을 보여 줘요. 입력한 정보는 이 기기에만 저장돼요.</p>
${rel.length ? `<h2>최근 올라온 관련 공고</h2><ul class="items">${itemsList(rel)}</ul>` : ''}
<h2>다른 안내</h2><ul class="items">${gs.filter(o => o.slug !== g.slug).map(o => `<li><a href="/guide/${o.slug}">${esc(o.title)}</a></li>`).join('')}</ul>
<h2>공고 둘러보기</h2>${nav('')}` });
}
export function guideIndex(gs) {
  return page({ title: '서울 청년·신혼부부 임대주택 청약 안내 | 청약 체크', path: 'guide/',
    description: '청년안심주택·행복주택·매입임대·미리내집의 자격과 소득기준, 순위, 한 달 부담 계산을 공식 안내와 공고문으로 확인해 쉽게 정리했어요.',
    body: `<a href="/">← 청약 체크</a>
<h1>서울 청년·신혼부부 임대주택 청약 안내</h1>
<p class="muted">공식 안내와 모집공고문을 확인해 쉬운 말로 정리했어요</p>
${nav('guide/')}
<div class="card"><ul class="items">${gs.map(g => `<li><a href="/guide/${g.slug}">${esc(g.title)}</a><br><span class="muted">${esc(g.description)}</span></li>`).join('')}</ul></div>` });
}

const lastmod = (i, d) => d?.read || i.posted || '';
export function sitemap(items, details, olds = [], months = [], gs = []) {
  const u = (loc, lm) => `  <url><loc>${SITE}${loc}</loc>${lm ? `<lastmod>${lm}</lastmod>` : ''}</url>`;
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${[u(''), u('n/'), ...SECTIONS.map(([p]) => u(p)), u('n/past/'), ...months.map(([ym]) => u(`n/${ym}/`)), u('danji/'), u('calc/'), ...(gs.length ? [u('guide/'), ...gs.map(g => u(`guide/${g.slug}`, g.checked))] : []), u('privacy'), u('terms'), ...olds.map(i => u(`n/${i.id}`, i.posted || '')), ...items.map(i => u(`n/${i.id}`, lastmod(i, details[i.id])))].join('\n')}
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
  const ap = join(root, 'feed/archive.json'); let arc = {};
  try { for (const a of JSON.parse(readFileSync(ap, 'utf8')).items) arc[a.id] = a; } catch { /* 처음 */ }
  for (const i of items) arc[i.id] = Object.fromEntries(ARC_KEYS.map(k => [k, i[k] ?? null]));   // 지금 피드 값으로 갱신 · 빠진 공고는 마지막 값 그대로
  const arcItems = Object.values(arc).sort((a, b) => a.id.localeCompare(b.id));
  writeFileSync(ap, JSON.stringify({ note: '한 번이라도 피드에 나온 공고 (지난 공고 페이지용 · 앱은 안 받음 · scripts/pages.py)', items: arcItems }, null, 1) + '\n');
  const keep = new Set(['index.html', ...arcItems.map(a => `${a.id}.html`)]);
  for (const f of readdirSync(dir)) if (f.endsWith('.html') && !keep.has(f)) rmSync(join(dir, f));   // html 만 · 보관 목록에 있는 공고 페이지는 지우지 않음
  for (const i of items) writeFileSync(join(dir, `${i.id}.html`), noticePage(i, details[i.id], related(i, items)));
  const cur = new Set(items.map(i => i.id)), has = a => existsSync(join(dir, `${a.id}.html`));
  for (const a of arcItems) if (!cur.has(a.id) && !has(a)) writeFileSync(join(dir, `${a.id}.html`), noticePage(a, undefined, related(a, items)));   // 보관에만 있고 페이지가 없던 공고는 목록 정보로 한 번 만듦
  const olds = arcItems.filter(a => !cur.has(a.id) && has(a)).sort((a, b) => (b.posted || '').localeCompare(a.posted || '') || a.id.localeCompare(b.id));
  const by = {}; for (const a of arcItems) if (has(a) && monthOf(a)) (by[monthOf(a)] ||= []).push(a);
  const months = Object.entries(by).map(([ym, v]) => [ym, v.length]).sort((a, b) => b[0].localeCompare(a[0]));
  for (const [ym, arr] of Object.entries(by)) {
    arr.sort((a, b) => (a.to || a.posted || '').localeCompare(b.to || b.posted || '') || a.id.localeCompare(b.id));
    mkdirSync(join(dir, ym), { recursive: true }); writeFileSync(join(dir, ym, 'index.html'), monthPage(ym, arr));
  }
  mkdirSync(join(dir, 'past'), { recursive: true }); writeFileSync(join(dir, 'past', 'index.html'), pastPage(months));
  writeFileSync(join(dir, 'index.html'), indexPage(items));
  for (const [path, label, title, description, pick] of SECTIONS) { mkdirSync(join(root, path), { recursive: true }); writeFileSync(join(root, path, 'index.html'), sectionPage(path, label, title, description, items.filter(pick))); }
  let dj = null; try { dj = JSON.parse(readFileSync(join(root, 'feed/danji.json'), 'utf8')); } catch { /* 단지 파일 없음 */ }
  for (const [path, html] of [['danji/', danjiPage(dj)], ['calc/', calcPage()]]) { mkdirSync(join(root, path), { recursive: true }); writeFileSync(join(root, path, 'index.html'), html); }
  const gs = guides(); mkdirSync(join(root, 'guide'), { recursive: true }); writeFileSync(join(root, 'guide/index.html'), guideIndex(gs));
  for (const g of gs) writeFileSync(join(root, `guide/${g.slug}.html`), guidePage(g, readFileSync(join(GUIDE_DIR, `${g.slug}.html`), 'utf8').replace(/\r\n/g, '\n'), gs, items));
  const shown = a => !readFileSync(join(dir, `${a.id}.html`), 'utf8').includes(NOINDEX);   // 검색에서 뺀 페이지는 sitemap 에도 안 넣음
  writeFileSync(join(root, 'sitemap.xml'), sitemap(items.filter(shown), details, olds.filter(shown), months, gs));
  writeFileSync(join(root, 'rss.xml'), rss(items, details));
  const ip = join(root, 'index.html'); if (existsSync(ip)) { const h = readFileSync(ip, 'utf8'), n = homeLinks(h, items); if (n !== h) writeFileSync(ip, n); }
  return { pages: items.length, details: Object.keys(details).length };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const r = build(fileURLToPath(new URL('..', import.meta.url)));
  console.log(`공고 페이지 ${r.pages}개 (상세 ${r.details}) · sitemap.xml · rss.xml`);
}
