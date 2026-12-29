// 공고별 정적 페이지 검사 (임시 폴더에만 씀): node scripts/verify/pages_check.mjs
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, readdirSync, existsSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { build } from '../pages.mjs';
import * as D from '../pages.mjs';
import { SITE } from '../notify.mjs';
let ok = 0; const t = (n, f) => { f(); ok++; console.log('OK', n); };
const root = mkdtempSync(join(tmpdir(), 'pages-')); mkdirSync(join(root, 'feed/detail'), { recursive: true }); mkdirSync(join(root, 'n'));
const it = (id, o = {}) => ({ id, org: 'SH', title: `공고 ${id}`, region: '서울 강서구', kind: '행복주택', posted: '2026-11-20', from: '2026-11-25', to: '2026-12-05', startOnly: false, url: 'https://example.org/a?b=1&c=2', direct: false, detail: false, ...o });
const feed = items => writeFileSync(join(root, 'feed/notices.json'), JSON.stringify({ items }));
writeFileSync(join(root, 'feed/detail/a.json'), JSON.stringify({ id: 'a', read: '2026-11-21', target: '만 19~39세 <미혼> 청년', eligibility: ['무주택'], easy: { summary: '쉬운 <말> 요약', who: '청년께 맞아 보여요', watch: ['소득 확인'] }, income: '100% 이하', asset: null, car: null, supply: [{ type: '401호', area: '34㎡', units: null, price: null, movein: null }], schedule: [{ label: '접수', date: '2026.11.25' }], costs: [], special: [] }));
writeFileSync(join(root, 'n/old.html'), 'x');
feed([it('a', { detail: true, posted: '2026-11-19' }), it('b', { org: '엘리스', direct: true, kind: '민간임대', title: '[어바니엘] 공실 & 모집' })]);
const r = build(root), read = p => readFileSync(join(root, p), 'utf8');

t('공고마다 n/{id}.html + 목록 · 보관에 없는 페이지(old.html)는 지움', () => { assert.deepEqual(r, { pages: 2, details: 1 }); assert.deepEqual(readdirSync(join(root, 'n')).filter(f => f.endsWith('.html')).sort(), ['a.html', 'b.html', 'index.html']); });
t('상세 있는 공고: 대상·자격·소득·공급·일정 · 글자 이스케이프 · 요약 안내', () => { const h = read('n/a.html');
  for (const s of ['만 19~39세 &lt;미혼&gt; 청년', '<li>무주택</li>', '100% 이하', '401호', '2026.11.25', '자동으로 읽어 정리한 요약']) assert.ok(h.includes(s), s);
  assert.ok(!h.includes('<h2>비용</h2>') && !h.includes('<th>입주</th>')); });
t('쉬운 설명(easy)이 있으면 맨 위 "한눈에 보기" 카드 + AI 안내 · description 도 그 글', () => { const h = read('n/a.html');
  for (const s of ['한눈에 보기', '쉬운 &lt;말&gt; 요약', '이런 분께 맞아 보여요', '<li>소득 확인</li>', 'AI 가 쉬운 말로 다시 정리한 것']) assert.ok(h.includes(s), s); assert.match(h, /<meta name="description" content="쉬운 &lt;말&gt; 요약 청년께 맞아 보여요">/); assert.ok(!read('n/b.html').includes('한눈에 보기')); });
t('상세 없는 공고: 원문 확인 안내 · 단지 직접 표시 · 제목 이스케이프', () => { const h = read('n/b.html');
  assert.ok(h.includes('아직 정리하지 못했어요') && h.includes('엘리스 (단지 직접 모집)') && h.includes('[어바니엘] 공실 &amp; 모집')); });
t('canonical·og 는 확장자 없는 주소 · 판정 버튼은 /#n/{id} · 원문 링크', () => { const h = read('n/a.html');
  assert.ok(h.includes(`<link rel="canonical" href="${SITE}n/a">`) && h.includes('href="/#n/a"') && h.includes('href="https://example.org/a?b=1&amp;c=2"')); });
t('스크립트 없음 (CSP 해시 무관)', () => { for (const f of readdirSync(join(root, 'n')).filter(f => f.endsWith('.html'))) assert.ok(!/<script(?![^>]*application\/ld\+json)/i.test(read(`n/${f}`)) && read(`n/${f}`).includes('BreadcrumbList'), f); });   // 실행 스크립트 없음 · 검색용 경로 데이터(JSON-LD)만
t('sitemap: 리다이렉트 안 되는 주소 · 공고마다 lastmod', () => { const s = read('sitemap.xml');
  assert.ok(!s.includes('.html') && s.includes(`<loc>${SITE}privacy</loc>`) && s.includes(`<loc>${SITE}n/</loc>`));
  assert.ok(s.includes(`<loc>${SITE}n/a</loc><lastmod>2026-11-21</lastmod>`) && !s.includes(`${SITE}n/b<`)); });
t('rss: 최신 공고 먼저 · 링크 · 날짜', () => { const s = read('rss.xml');
  assert.ok(s.indexOf('/n/b<') < s.indexOf('/n/a<') && s.includes('<pubDate>Thu, 19 Nov 2026 00:00:00 GMT</pubDate>')); });
t('같은 피드로 다시 만들면 파일이 같음 (날짜만으로 커밋 안 생김)', () => { const before = read('n/a.html') + read('sitemap.xml') + read('rss.xml'); build(root); assert.equal(read('n/a.html') + read('sitemap.xml') + read('rss.xml'), before); });
t('첫 화면 맨 아래 검색엔진용 링크: 표시 사이만 최근 공고로 (이스케이프 · 최대 20개 · 다른 곳은 그대로)', () => {
  const NL = String.fromCharCode(10), H = ['<p>앞</p>', '<' + '!-- 공고 링크 시작: x -->', '<ul><li>옛것</li></ul>', '<' + '!-- 공고 링크 끝 -->', '<p>뒤</p>'].join(NL);
  writeFileSync(join(root, 'index.html'), H); build(root); const h = read('index.html'), L = h.split(NL);
  assert.equal(L[0], '<p>앞</p>'); assert.ok(L[2].startsWith('<ul><li><a href="/n/b">[어바니엘] 공실 &amp; 모집</a></li><li><a href="/n/a">')); assert.equal(L.at(-1), '<p>뒤</p>'); assert.ok(!h.includes('옛것'));
  const many = Array.from({ length: 25 }, (_, k) => ({ id: `x${k}`, title: `t${k}` })); assert.equal(D.homeLinks(H, many).split('href="/n/').length - 1, 20); assert.equal(D.homeLinks('표시 없음', many), '표시 없음'); });
t('소득 금액 한 줄: 퍼센트만 → 소득표 계산(퍼센트마다) · 공고 금액(cr.amt) 있으면 그 값 · 퍼센트·도시근로자 없거나 중위소득이면 없음', () => {
  const L = D.incomeLine, I = it('i');
  const calc = L(I, { income: '도시근로자 월평균소득 100%(1순위)·120%(3순위)' });
  assert.ok(calc.includes('100% → 1인 약 월 381만 원 · 2인 약 월 587만 원 이하') && calc.includes('120% → 1인 약 월 458만 원 · 2인 약 월 704만 원 이하') && calc.includes('2025년도') && calc.includes('공고 원문이 우선'), calc);
  const st = L({ ...I, cr: { c: [{ k: 'income', pct: 100, amt: { 1: 458, 2: 645, 3: 817 } }] } }, { income: '도시근로자 월평균소득 100% 이하 (1인 4,576,036원)' });
  assert.ok(st.includes('공고 기준 1인 약 월 458만 원 · 2인 약 월 645만 원 이하') && !st.includes('381') && !st.includes('3인'), st);
  for (const income of ['최초 모집공고 따름', '도시근로자 월평균소득 기준', '기준중위소득 50% 이하 (도시근로자 아님)', '수급자 또는 차상위계층', null]) assert.equal(L(I, { income }), '', String(income)); });
t('공고가 피드에서 빠져도 페이지·sitemap 그대로 · 보관 목록·달별 모음·지난 공고 (2026-12-21 사용자: 웹페이지는 지우지 말자)', () => { feed([it('b')]); build(root);
  assert.ok(existsSync(join(root, 'n/a.html')) && read('sitemap.xml').includes('n/a<') && JSON.parse(read('feed/archive.json')).items.map(a => a.id).join() === 'a,b' && read('n/past/index.html').includes('/n/2026-12/') && read('n/2026-12/index.html').includes('href="/n/a"')); });
t('청약 안내 5개·목록이 sitemap 에 · 세부 조건 없는 공고는 noindex + sitemap 제외 (2026-12-29)', () => { const s = read('sitemap.xml'), gs = D.guides();
  assert.ok(gs.length === 5 && gs.every(g => s.includes(`<loc>${SITE}guide/${g.slug}</loc>`) && read('guide/index.html').includes(`/guide/${g.slug}"`)));
  assert.ok(read('n/b.html').includes('content="noindex"') && !s.includes('n/b<')); });

rmSync(root, { recursive: true, force: true });
console.log(`pages_check ${ok}/13`);
