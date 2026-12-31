// 청년 순위·가점 · 신혼부부 자격 (docs/design/순위_가점.md) — 공고문 원문과 직접 맞춰 본 공고만 · 브라우저 안에서만 계산 · 단위 만원 · 검사: node scripts/verify/points_check.mjs
(function (root, make) { const T = make(); if (typeof module === 'object' && module.exports) module.exports = T; else root.Points = T; })(typeof self !== 'undefined' ? self : this, function () {
  // 두 공고(공고일 2026-12-28)의 청년 표가 같다. 새 공고는 원문을 확인한 뒤에만 넣는다
  const NOTICES = {
    'sh-315686': { on: '2026-12-28', rent: r => `${r === 1 ? "1순위" : "2·3순위"} 임대조건은 감정평가액의 ${r === 1 ? 30 : 50}% 기준이에요.` },
    'sh-315784': { on: '2026-12-28', rent: r => `임대료는 시세의 ${r === 1 ? '30% 수준(임대료 A)' : '50% 수준(임대료 B)'}이에요.` },   // 2026-12-30 재공고 (예전 sh-315688 과 자격·가점 글자까지 같음을 확인)
  };
  const FULL = [457.6036, 645.2897, 816.8429], HALF = [266.9354, 351.9762, 408.4215];   // 1·2·3인 월평균소득 100% · 50%
  const ASSET2 = 34500, ASSET3 = 25100, CAR = 4542;
  const has = id => Object.prototype.hasOwnProperty.call(NOTICES, id);
  const ymd = v => /^\d{4}-\d{2}-\d{2}$/.test(v || '');
  const age = (b, on) => +on.slice(0, 4) - +b.slice(0, 4) - (on.slice(5) < b.slice(5) ? 1 : 0);
  const won = v => v >= 10000 ? `${Math.floor(v / 10000)}억${v % 10000 ? ` ${(v % 10000).toLocaleString()}만` : ''}원` : `${(+v.toFixed(1)).toLocaleString()}만원`;
  const f1 = v => (Math.floor(v * 10 + 1e-6) / 10).toLocaleString();   // 기준 금액은 내림
  const NONE = '입력 안 함';
  // checks: 화면의 '왜 이렇게 나왔나요?' — { ok: true|false|null, t: 공고 기준, v: 내 값 } · 판정에 쓴 값 그대로
  const all = a => a.includes(false) ? false : a.includes(null) ? null : true;
  const le = (v, max) => v == null ? null : v <= max + 1e-9;
  // 합계: 하나라도 모르면 null, 단 아는 쪽만으로 이미 넘으면 false
  const sumLe = (a, b, max) => a != null && b != null ? le(a + b, max) : (a ?? 0) + (b ?? 0) > max ? false : null;

  // me: 내 조건(state.subs.me) · me.pt { basic: ''|none|benefit|near|single, np: ''|0|1|2, asset, house: ''|none|own, dis: ''|none|me|parent, cnt } · 부모 소득은 me.yt.parents
  function calc(me, id) {
    const N = NOTICES[id], T = me.yt, p = me[T.appl] || me.a, pt = me.pt, no = [], need = [], ask = (t, step) => need.push({ t, step });
    const own = p.income ?? (T.house === 'none' ? 0 : null), wed = me.nw?.pre || ymd(me.nw?.married);
    // 공통 조건
    if (!ymd(p.birth)) ask('생년월일', 1); else { const a = age(p.birth, N.on); if (a < 19 || a > 39) no.push(`공고일에 만 ${a}세예요. 만 19~39세만 신청할 수 있어요.`); }
    if (wed || T.single === false) no.push('결혼한 상태면 청년으로 신청할 수 없어요.'); else if (T.single == null) ask('미혼 여부', 2);
    if (T.homeless === false) no.push('본인 이름으로 된 집이 있으면 신청할 수 없어요.'); else if (T.homeless == null) ask('본인 무주택 여부', 3);
    const src = `SH 공고문 원문 (공고일 ${N.on.replace(/-/g, '.')}) · 소득 기준은 전년도 도시근로자 월평균소득의 100%`, checks = [], chk = (ok, t, v) => checks.push({ ok, t, v });
    { const a = ymd(p.birth) ? age(p.birth, N.on) : null; chk(a == null ? null : a >= 19 && a <= 39, '나이 만 19~39세', a == null ? NONE : `만 ${a}세`); }
    chk(wed ? false : T.single ?? null, '미혼', wed || T.single === false ? '기혼 또는 결혼 예정' : T.single ? '미혼' : NONE);
    chk(T.homeless ?? null, '본인 무주택', T.homeless ? '무주택' : T.homeless === false ? '집 있음' : NONE);
    if (no.length) return { st: 'no', rank: null, no, need: [], items: [], checks, src };
    // 순위
    const top = ['benefit', 'near', 'single'].includes(pt.basic), n = pt.np === '' ? null : +pt.np;
    const car = !me.hasCar ? true : le(me.car, CAR), par = n === 0 ? null : T.parents;
    const inc2 = n ? sumLe(own, par, FULL[n]) : own != null && own > FULL[2] ? false : null;
    const r2 = all([inc2, n ? sumLe(T.asset, pt.asset, ASSET2) : T.asset != null && T.asset > ASSET2 ? false : null, car]);
    const r3 = all([le(own, FULL[0]), le(T.asset, ASSET3), car]);
    let rank = null, st = 'chk', head;
    if (top) { rank = 1; st = 'ok'; head = '1순위로 보여요'; }
    else if (r2) { rank = 2; st = 'ok'; head = '2순위로 보여요'; }
    else if (r2 === false && r3) { rank = 3; st = 'ok'; head = '3순위로 보여요'; }
    else if (r2 === false && r3 === false) { st = pt.basic === 'none' ? 'no' : 'chk'; head = pt.basic === 'none' ? '세 순위 모두 기준을 넘어요' : '1순위에 해당하지 않으면 기준을 넘어요'; }
    else if (r3) head = '3순위는 돼 보이고, 2순위일 수도 있어요';
    else if (r3 === false) head = '2순위일 수 있어요 · 확인이 필요해요';
    else head = r2 === false ? '3순위일 수 있어요 · 확인이 필요해요' : '아직 순위를 정할 수 없어요';
    chk(top ? true : pt.basic === 'none' ? false : null, '1순위: 수급자·차상위·지원대상 한부모', top ? '해당 (소득·자산은 보지 않아요)' : pt.basic === 'none' ? '해당 없음' : '고르지 않음');
    if (!top) {
      const sum = (a, b) => a != null && b != null ? won(a + b) : a != null || b != null ? `${won(a ?? b)} + 아직 모르는 금액` : NONE, un = '부모님이 안 계실 때 기준은 SH에 확인';
      chk(inc2, `2순위 소득: 본인+부모${n ? ` ${n + 1}인` : ''} 월 ${f1(FULL[n || 2])}만원 이하${n ? '' : ' (부모님 두 분일 때)'}`, n === 0 ? un : `월 ${sum(own, par)}`);
      chk(n ? sumLe(T.asset, pt.asset, ASSET2) : T.asset != null && T.asset > ASSET2 ? false : null, `2순위 자산: 본인+부모 ${won(ASSET2)} 이하`, n === 0 ? un : sum(T.asset, pt.asset));
      if (rank !== 2) { chk(le(own, FULL[0]), `3순위 소득: 본인 월 ${f1(FULL[0])}만원 이하`, own == null ? NONE : `월 ${won(own)}`); chk(le(T.asset, ASSET3), `3순위 자산: 본인 ${won(ASSET3)} 이하`, T.asset == null ? NONE : won(T.asset)); }
      chk(car, `2·3순위 자동차 ${won(CAR)} 이하`, !me.hasCar ? '없음' : me.car == null ? NONE : won(me.car));
    }
    if (!top) {
      if (!pt.basic) ask('수급자·차상위·한부모 해당 여부');
      if (own == null) ask('내 소득', 4);
      if (T.asset == null) ask('내 총자산', 5);
      if (me.hasCar && me.car == null) ask('자동차 가액', 5);
      if (r2 !== false) {
        if (n == null) ask('부모님 구성');
        else if (n === 0) ask('부모님이 안 계실 때의 2순위 기준은 SH(1600-3456)에 확인');
        else { if (par == null) ask('부모님 월소득 합계'); if (pt.asset == null) ask('부모님 총자산 합계'); }
      }
    }
    // 가점: got 이 null 이면 아직 모름 (max 까지 가능)
    const items = [], add = (t, got, max, why) => items.push({ t, got, max, why });
    if (rank === 1) add('수급자 또는 지원대상 한부모', pt.basic === 'near' ? 0 : 3, 3, pt.basic === 'near' ? '차상위는 1순위지만 이 점수는 없어요' : '');
    const noHome = n === 0 || pt.house === 'none' ? 2 : pt.house === 'own' ? 0 : null;
    add('부모 무주택', noHome, 2, n === 0 ? '부모님이 안 계시면 인정될 수 있어요' : '');
    add('장애인 등록', { none: 0, me: 2, parent: 1 }[pt.dis] ?? null, 2, '본인 2점 · 부모 1점');
    if (rank !== 1) {
      const h2 = n ? sumLe(own, par, HALF[n]) : null, h3 = le(own, HALF[0]), h = rank === 2 ? h2 : rank === 3 ? h3 : null;
      add('소득이 순위 기준의 50% 이하', h == null ? null : h ? 3 : 0, 3, rank ? `${rank === 2 ? `본인+부모 ${n + 1}인` : '본인 1인'} 월 ${Math.floor((rank === 2 ? HALF[n] : HALF[0]) * 10) / 10}만원 이하` : '순위가 정해지면 계산해요');
    }
    const c = pt.cnt; add('청약통장 납입 인정 횟수', c == null ? null : c >= 24 ? 3 : c >= 12 ? 2 : c >= 6 ? 1 : 0, 3, c != null && c < 24 ? `${c < 6 ? 6 : c < 12 ? 12 : 24}회부터 ${c < 6 ? 1 : c < 12 ? 2 : 3}점` : '내 이름 통장 · 24회 이상 3점');
    const score = items.reduce((s, i) => s + (i.got ?? 0), 0), hi = items.reduce((s, i) => s + (i.got ?? i.max), 0);
    return { st, rank, head, no, need, items: st === 'no' ? [] : items, score, hi, rent: rank ? N.rent(rank) : '', checks, src };
  }
  // ---------- 자격 판정: 원문 표 → 조건별 비교 (신혼부부 탭 · 혼자 신청하는 청년 탭) ----------
  // 전년도 도시근로자 월평균소득 100% (1~5인 · 6인부터 1인당 PLUS). add: 표가 1인 +20%p · 2인 +10%p 를 더한 공고
  const BASE = [381.33633, 586.627, 816.8429, 880.2202, 932.6985], PLUS = 57.9278, KID = '2023.3.28 이후 태어난 자녀';
  const limit = (pct, hh, add) => { const k = (pct + (add ? (hh === 1 ? 20 : hh === 2 ? 10 : 0) : 0)) / 100; return Math.round((BASE[Math.min(hh, 5) - 1] + Math.max(0, hh - 5) * PLUS) * k * 1e4 + 1e-6) / 1e4; };
  const CAR3 = [4542, 4996, 5451], A345 = [34500, 37900, 41300], A662 = [66200, 72800, 79400];   // [기본, 2023.3.28 이후 자녀 1명, 2명 이상 또는 1명+그 전 자녀]
  // plans: one 외벌이 % · two 맞벌이 % · kid 자녀 가산 %p(kidTwo: 맞벌이에도) · after7 혼인 7년 초과: true 가능 · 'kid' 6세 이하 자녀가 있으면 · false 불가
  const EXEMPT = '수급자·차상위·지원대상 한부모는 소득·자산을 보지 않아요(예비신혼부부 제외).';
  const SHARE = [[50, 30, 50], [80, 60, 70]];   // [소득 %, 이하면 시세 %, 넘으면 시세 %]
  const RULES = {
    'sh-315491': { on: '2026-12-24', since: '2019-12-25', add: true, rank: '2024.12.25', note: `지원대상 한부모가족은 1순위예요. ${EXEMPT}`, pts: { basic: { live: 3, house: 3, near: 2 }, cnt: true, old: '1961.12.24' },
      couple: { plans: [{ one: 130, two: 200, asset: [36200, 39600, 43100], after7: true, share: SHARE[1] }] } },
    'sh-315784': { on: '2026-12-28', since: '2019-12-29', add: true, rank: '2024.12.29', note: `신혼부부Ⅰ과 Ⅱ 가운데 한 곳만 신청할 수 있어요. ${EXEMPT}`, pts: { basic: { live: 3, house: 2, near: 2 } },
      couple: { age: [19, 39], plans: [{ n: '신혼부부Ⅰ', one: 70, two: 90, asset: A345, car: CAR3, after7: 'kid', share: SHARE[0] }, { n: '신혼부부Ⅱ', one: 130, two: 200, asset: [36200, 39600, 43100], after7: true, share: SHARE[1] }] } },
    'sh-315160': { on: '2026-12-21', since: '2019-12-22', seoul: true, asset: A662, car: CAR3, note: '신청자와 배우자 모두 2021.12.22 이후 계속 집이 없었어야 해요.',
      couple: { plans: [{ n: '전용 60㎡ 이하', one: 120, two: 180, after7: false }, { n: '전용 60㎡ 초과', one: 150, two: 200, after7: false }] } },
    'sh-315316': { on: '2026-12-23', since: '2019-12-24', add: true, note: '입주 전까지 청약통장 가입을 증명해야 해요. 부부는 둘 중 한 명이면 돼요.',
      couple: { asset: A345, car: CAR3, plans: [{ one: 100, two: 120, kid: [0, 10, 20], kidTwo: true, after7: 'kid' }] },
      solo: { age: [19, 39], older: '소득이 있는 일을 한 기간이 모두 5년 이내면 나이와 상관없이 가능', single: true, self: true, asset: [25100], car: [4542], plans: [{ one: 100 }], note: '청년 계층 기준이에요. 대학생·취업준비생 계층은 기준이 달라요(본인과 부모 소득, 자산 1억 800만원 이하, 자동차 없음).' } },
    'sh-315155': { on: '2026-12-21', since: '2019-12-22', seoul: true, asset: A662, car: CAR3, note: '상계장암지구는 의정부시에 살아도 신청할 수 있어요. 순위는 청약통장 납입 횟수와 면적에 따라 달라요.',
      couple: { plans: [{ n: '전용 60㎡ 이하', one: 105, two: 140, kid: [0, 10, 20], after7: true }, { n: '전용 60㎡ 초과', one: 150, two: 200, kid: [0, 10, 20], after7: true }] },
      solo: { age: [19, 200], plans: [{ n: '전용 60㎡ 이하', one: 105 }, { n: '전용 60㎡ 초과', one: 150 }] } },
    'sh-314821': { on: '2026-12-14', since: '2019-12-15', add: true, seoul: true, note: '6세 이하 자녀를 둔 한부모가족도 신청할 수 있어요. 자산·자동차 기준은 소득이 50% 이하인 세대에만 적용돼요.',
      couple: { plans: [{ n: '소득 50% 이하', one: 50, two: 50, asset: [24500], car: [4542], after7: false }, { n: '소득 50% 초과 70% 이하', one: 70, two: 70, over: 50, after7: false }] } },
    'sh-315392': { on: '2026-12-28', since: '2019-12-29', seoul: 'work', asset: [34500], car: [4542], table: [457.6, 703.9, 980.2], couple: { plans: [{ one: 120, two: 120, after7: null }] } },
    'sh-315262': { on: '2026-12-28', since: '2019-12-29', seoul: 'work', asset: [33700], car: [4563], table: [457.6036, 657.2, 915.2], couple: { plans: [{ one: 120, two: 120, after7: null }] } },
  };
  // 같은 공고가 SH 와 청년안심 두 곳에 올라옴 → 원문이 같은 것을 확인한 번호만 같은 표를 쓴다 (youth-6946 = sh-315784 · 2026-12-31 원문 대조)
  NOTICES['youth-6946'] = NOTICES['sh-315784']; RULES['youth-6946'] = RULES['sh-315784'];
  // 청년안심 민간임대 추가모집(일반공급만): 추가공고 2026.12.31 + 최초공고 2026.06.16 17쪽 · 소득·자산·지역 요건 없음 · 청년은 본인만 무주택
  RULES['youth-6963'] = { on: '2026-12-31', since: '2020-01-02', note: '일반공급만 모집해요. 자동차 가액 기준은 자녀·장애 등에 따라 다를 수 있으니 공고문에서 확인하세요.',
    src: '청년안심주택 추가모집 공고문(2026.12.31)과 최초 모집공고문(2026.06.16) 17쪽 일반공급',
    couple: { age: [19, 39], car: [4542], plans: [{ after7: false }] }, solo: { age: [19, 39], single: true, self: true, car: [4542], plans: [{}] } };
  // 화곡역 포르투나블루: 추가공고 2026.12.31(청년 유형 5세대) + 최초공고 2021.12.22 8~9쪽 · 일반공급은 소득·자산·지역 요건 없음 · 청년은 본인만 무주택. off: 모집하지 않는 쪽
  RULES['youth-6955'] = { on: '2026-12-31', since: '2020-01-02', note: '청년 유형만 모집해요. 일반공급 기준이에요 (특별공급 1세대는 소득·자산 기준이 따로 있어요). 자동차 가액 기준은 자녀·장애 등에 따라 다를 수 있으니 공고문에서 확인하세요.',
    src: '청년안심주택 추가모집 공고문(2026.12.31)과 최초 모집공고문(2021.12.22) 일반공급',
    couple: { off: '이번 모집은 청년 유형만 뽑아요', plans: [{ after7: true }] }, solo: { age: [19, 39], single: true, self: true, car: [4542], plans: [{}] } };
  // 서초꽃마을 주얼리: 추가공고 2026.12.31 + 최초공고 2020.12.08 일반공급 · 소득·자산 없음 · 청년은 무주택세대구성원 · 30.89㎡ 는 청년·신혼
  RULES['youth-6959'] = { on: '2026-12-31', since: '2020-01-02', note: '일반공급 기준이에요 (청년 특별공급 1세대는 소득·자산 기준이 따로 있어요). 신혼부부는 30.89㎡ 만 신청할 수 있어요. 자동차 가액 기준은 자녀·장애 등에 따라 다를 수 있으니 공고문에서 확인하세요.',
    src: '청년안심주택 추가모집 공고문(2026.12.31)과 최초 모집공고문(2020.12.08) 일반공급',
    couple: { age: [19, 39], car: [4542], plans: [{ after7: false }] }, solo: { age: [19, 39], single: true, car: [4542], plans: [{}] } };
  // 연신내역 루체스테이션: 추가공고 2026.12.31(일반공급 35.60㎡ 1세대) + 최초공고 2023.11.17 일반공급 · 소득·자산·지역 요건 없음 · 청년은 본인만 무주택
  RULES['youth-6962'] = { on: '2026-12-31', since: '2020-01-02', note: '일반공급만 모집해요. 자동차 가액 기준은 자녀·장애 등에 따라 다를 수 있으니 공고문에서 확인하세요.',
    src: '청년안심주택 추가모집 공고문(2026.12.31)과 최초 모집공고문(2023.11.17) 일반공급',
    couple: { age: [19, 39], car: [4542], plans: [{ after7: false }] }, solo: { age: [19, 39], single: true, self: true, car: [4542], plans: [{}] } };
  // 나머지 추가모집 6건: 추가공고 + 그 단지 최초공고 일반공급 (2026-12-31 대조) · 조건은 위와 같고 모집 유형만 다름
  // [번호, 공고일, 최초공고일, 청년, 신혼, 청년 특별공급 안내]
  for (const [no, on, first, youth, nw, sp] of [['6961', '2026-12-31', '2019.11.20', true, false, '1세대'], ['6952', '2026-12-24', '2025.04.01', true, false, '2세대'],
    ['6960', '2026-12-31', '2026.08.04', true, true], ['6957', '2026-12-31', '2026.09.15', true, true],
    ['6958', '2026-12-31', '2026.07.28', false, true], ['6956', '2026-12-31', '2025.11.04', false, true]]) {
    const off = who => ({ off: `이번 모집은 ${who} 유형만 뽑아요`, self: true, plans: [{ after7: true }] });
    RULES[`youth-${no}`] = { on, since: '2020-01-02',
      note: `${youth && nw ? '일반공급만 모집해요. ' : youth ? '청년 유형만 모집해요. ' : '신혼부부 유형만 모집해요. '}${sp ? `일반공급 기준이에요 (특별공급 ${sp}는 소득·자산 기준이 따로 있어요). ` : ''}자동차 가액 기준은 자녀·장애 등에 따라 다를 수 있으니 공고문에서 확인하세요.`,
      src: `청년안심주택 추가모집 공고문(${on.replace(/-/g, '.')})과 최초 모집공고문(${first}) 일반공급`,
      couple: nw ? { age: [19, 39], car: [4542], plans: [{ after7: false }] } : off('청년'),
      solo: youth ? { age: [19, 39], single: true, self: true, car: [4542], plans: [{}] } : off('신혼부부') };
  }
  const own = id => Object.prototype.hasOwnProperty.call(RULES, id);
  const couple = id => own(id), solo = id => own(id) && !!RULES[id].solo, known = id => has(id) || own(id) || id === 'sh-315688';
  // 자녀에 따라 달라지는 한도: 몇 명이 2023.3.28 이후 출생인지 묻지 않으므로 확실한 쪽(lo)과 가장 넉넉한 쪽(hi)을 함께 본다
  const range = (v, max, lo, hi) => v <= max(lo) + 1e-9 ? true : v <= max(hi) + 1e-9 ? null : false;
  const pick = (a, i) => a[Math.min(i, a.length - 1)];
  // 신혼부부 가점 (me.pt.n*): nb 수급 ''|none|live(생계·의료)|house(주거·교육)|near · nc 통장 회차 · ns 서울 연속 거주 ''|no|0|3|5 · nd 장애 ''|none|yes · no 65세 이상 부양 ''|none|yes · 항목 순서 = 동점일 때 비교 순서
  function couplePts(me, P) {
    const v = me.pt || {}, k = +me.nw.kids || 0, c = v.nc, items = [], add = (t, got, max, why) => items.push({ t, got: got ?? null, max, why });
    add('수급자·차상위', v.nb === 'none' ? 0 : P.basic[v.nb], 3, P.basic.house === 3 ? '수급자 3점 · 차상위 2점' : '생계·의료급여 3점 · 주거·교육급여, 차상위 2점');
    add('미성년 자녀 수', k >= 3 ? 4 : k ? k + 1 : 0, 4, `${k ? `${k}명` : '없음'} · 태아 포함 · 같은 등본에 있는 미성년 자녀만`);
    if (P.cnt) add('청약통장 납입 인정 횟수', c == null ? null : c >= 24 ? 3 : c >= 12 ? 2 : c >= 6 ? 1 : 0, 3, '신청자 통장 · 24회 3점 · 12회 2점 · 6회 1점');
    add('서울 연속 거주 기간', { no: 0, 0: 1, 3: 2, 5: 3 }[v.ns], 3, '신청자 · 5년 이상 3점 · 3년 이상 2점 · 3년 미만 1점');
    add('장애인 등록', { none: 0, yes: 2 }[v.nd], 2, '');
    if (P.old) add('65세 이상 부모님 부양', { none: 0, yes: 1 }[v.no], 1, `${P.old} 이전 출생 · 같은 등본의 세대원(세대주 제외)`);
    const sum = f => items.reduce((s, i) => s + f(i), 0); return { items, score: sum(i => i.got ?? 0), hi: sum(i => i.got ?? i.max), max: sum(i => i.max) };
  }
  const JUDGE = rows => rows.some(r => r.ok === false) ? 'no' : rows.some(r => r.ok == null) ? 'chk' : 'ok';
  function family(me, id, tab = 'newlywed') {
    const N = RULES[id], pair = tab !== 'youth', K = pair ? N.couple : N.solo, T = pair ? me.nw : me.yt, p = me[T.appl] || me.a, kids = pair ? +T.kids || 0 : 0;
    const wed = ymd(me.nw.married) && me.nw.married <= N.on, together = !pair && T.house === 'family', y = kids && !T.fetus && ymd(me.pt?.ny) ? me.pt.ny : '', hi = y && y < '2023-03-28' ? 0 : Math.min(kids, 2), lo = pair && (T.fetus || y >= '2023-03-28') ? hi : 0;   // y: 막내 생년월일
    const row = (ok, t, v, step, bad) => ({ ok, t, v, step, bad }), common = [];
    // 모두에게 같은 조건
    if (K.off) common.push(row(false, '모집 대상', K.off, 0, `${K.off}.`));
    if (K.age && K.age[1] < 200) { const a = ymd(p.birth) ? age(p.birth, N.on) : null, inside = a != null && a >= K.age[0] && a <= K.age[1];
      common.push(row(a == null ? null : inside ? true : a > K.age[1] && K.older ? null : false, `나이 만 ${K.age[0]}~${K.age[1]}세`, a == null ? NONE : `만 ${a}세${!inside && K.older && a > K.age[1] ? ` (${K.older})` : ''}`, 1, `공고일에 만 ${a}세예요. 만 ${K.age[0]}~${K.age[1]}세만 신청할 수 있어요.`)); }
    if (!pair) { const m = me.nw.pre || wed || T.single === false; common.push(K.single ? row(m ? false : T.single ?? null, '미혼', m ? '기혼 또는 결혼 예정' : T.single ? '미혼' : NONE, 2, '결혼한 상태면 청년으로 신청할 수 없어요.')
      : row(m ? null : true, '혼자 신청', m ? '결혼했으면 신혼부부 탭에서 확인' : '결혼 여부와 상관없이 가능', 0)); }
    common.push(row(T.homeless === true && together && !K.self ? null : T.homeless ?? null, K.self ? '본인 무주택' : '세대원 모두 무주택', T.homeless ? (together && !K.self ? '본인은 무주택 · 같은 등본의 가족도 확인' : '무주택') : T.homeless === false ? '집 있음' : NONE, 3, `${K.self ? '본인 이름으로 된' : '세대에'} 집이 있으면 신청할 수 없어요.`));
    if (N.seoul) { const c = me.live?.city || '', w = me.work?.city || '', o = !c ? null : c.includes('서울') ? true : N.seoul === 'work' && (w.includes('서울') || !w) ? (w ? true : null) : false;
      common.push(row(o, N.seoul === 'work' ? '서울에 살거나 직장·학교가 서울' : '공고일에 서울 거주', c ? (o && !c.includes('서울') ? '직장·학교가 서울' : c) : NONE, 6, '서울에 살고 있어야 신청할 수 있어요.')); }
    const fresh = pair && (T.pre || (wed && T.married >= N.since)), known7 = !pair || T.pre || wed;
    // 소득에 쓸 사람과 금액
    const a = me.a.income, b = me.b.income, hh = pair ? 2 + kids : together && !K.self ? Math.max(1, Math.round(+T.hh) || 1) : 1;
    const sum = pair ? (a == null || b == null ? null : a + b + (+T.others || 0)) : together && !K.self ? T.hhIncome : p.income ?? (T.house === 'none' ? 0 : null), dual = pair && a > 0 && b > 0;
    const who = `${hh}인${pair ? (dual ? ' 맞벌이' : ' 외벌이') : ''}`, kidTxt = ` (${KID}가 있을 때)`;
    const top = (arr, label, v, step, w) => { const ok = v == null ? null : range(v, i => pick(arr, i), lo, hi), up = ok !== true && v != null && hi > lo && arr.length > 1;
      return row(ok, `${w}${label} ${won(pick(arr, up ? hi : lo))} 이하${up ? kidTxt : ''}`, v == null ? NONE : won(v), step, `${w}${label}이 기준 ${won(pick(arr, hi))}을 넘어요.`); };
    const ex = !!(pair && N.pts && !T.pre && N.pts.basic[me.pt?.nb]);   // 원문: 수급자·차상위는 소득·자산 검증 불필요 (예비신혼부부 미적용)
    if (ex) common.push(row(true, '소득·자산: 수급자·차상위는 보지 않음', me.pt.nb === 'near' ? '차상위계층' : '수급자'));
    const wealth = (o, w) => ex ? [] : [...(o.asset ? [top(o.asset, pair ? '세대 총자산' : K.self ? '본인 총자산' : '세대 총자산', T.asset, 5, w)] : []),
      ...(o.car ? [me.hasCar ? top(o.car, '자동차', me.car, 5, w) : row(true, `${w}자동차 ${won(o.car[0])} 이하`, '없음')] : [])];
    common.push(...wealth({ asset: K.asset || N.asset, car: K.car || N.car }, ''));
    if (together && !K.self && T.asset != null && common.at(-1)) for (const r of common) if (/총자산/.test(r.t) && r.ok) { r.ok = null; r.v += ' · 같은 등본의 가족 자산도 더해야 해요'; }
    // 유형(면적·소득 구간)마다 다른 조건
    const plans = K.plans.map(P => { const w = P.n ? `${P.n} · ` : '', L = [];
      if (pair) { const kid7 = P.after7 === 'kid', ok = !known7 ? null : fresh || P.after7 === true ? true : P.after7 === null || (kid7 && kids) ? (kid7 && T.fetus ? true : kid7 && y ? age(y, N.on) <= 6 : null) : false;
        L.push(row(ok, `${w}${P.after7 === true ? '신혼부부·예비신혼·그 밖의 혼인가구' : `혼인 7년 이내·예비신혼${kid7 ? '·6세 이하 자녀' : ''}`}`,
          !known7 ? NONE : `${T.pre ? '결혼 예정' : fresh ? '혼인 7년 이내' : `혼인 7년 초과${ok ? ' (이 유형은 신청할 수 있어요)' : ok === null ? (kid7 ? ' · 6세 이하 자녀가 있으면 가능' : ' · 신청할 수 있는지 운영기관에 확인') : ''}`} · 자녀 ${kids ? `${kids}명` : '없음'}`, 2, `${w}혼인한 지 7년이 넘어 신청할 수 없어요.`)); }
      const pct = i => (dual ? P.two : P.one) + (P.kid && (!dual || P.kidTwo) ? P.kid[i] : 0), max = i => N.table ? N.table[hh - 1] : limit(pct(i), hh, N.add);
      if (ex);
      else if (!N.table && P.one == null) L.push(row(true, '소득·자산 기준 없음', '보지 않아요'));
      else if (N.table && hh > N.table.length) L.push(row(null, `${w}월소득 ${hh}인 기준`, `공고문 표에 ${N.table.length}인까지만 있어요`));
      else if (sum == null) L.push(row(null, `${w}${pair ? `부부 월소득 (외벌이 ${P.one}% · 맞벌이 ${P.two}% 이하)` : `월소득 (${P.one}% 이하)`}`, NONE, 4));
      else { const ok = range(sum, max, lo, hi), up = ok !== true && max(hi) > max(lo), low = P.over && sum <= limit(P.over, hh, N.add) + 1e-9;
        L.push(low ? row(false, `${w}월소득 ${who} 기준 ${f1(limit(P.over, hh, N.add))}만원 초과`, `월 ${won(sum)}`, 4, `${w}소득이 이 구간보다 낮아요.`)
          : row(ok, `${w}월소득 ${who} ${pct(up ? hi : lo)}% 기준 ${f1(max(up ? hi : lo))}만원 이하${up ? kidTxt : ''}`, `월 ${won(sum)}`, 4, `${w}소득 월 ${won(sum)} · ${who} 기준 ${f1(max(hi))}만원을 넘어요.`)); }
      L.push(...wealth(P, w));
      const st = JUDGE(L), R = P.share; return { n: P.n || '', st, rows: L, rent: R && (ex || sum != null) && st !== 'no' ? `임대료는 시세의 ${ex || le(sum, limit(R[0], hh, N.add)) ? R[1] : R[2]}% 수준이에요.` : '' }; });
    const has1 = s => plans.some(x => x.st === s), best = has1('ok') ? 'ok' : has1('chk') ? 'chk' : 'no', cs = JUDGE(common), st = cs === 'no' || best === 'no' ? 'no' : cs === 'chk' || best === 'chk' ? 'chk' : 'ok';
    const used = best === 'no' ? plans : plans.filter(x => x.st === best), bads = [...common, ...(best === 'no' ? plans.flatMap(x => x.rows) : [])].filter(r => r.ok === false);
    // 순위: 이미 받은 값으로 정해지는 만큼만 (막내 나이는 묻지 않음)
    let rank = '';
    if (pair && N.rank && known7) { const one = `${N.rank} 이후 태어난 자녀가 있으면 1순위`;
      rank = T.fetus || y >= N.rank.replace(/\./g, '-') ? '1순위' : y ? (fresh ? '2순위' : age(y, N.on) <= 6 ? '4순위' : '5순위') : !kids ? (fresh ? '3순위' : '5순위') : fresh ? `2순위 (${one})` : `5순위 (6세 이하 자녀가 있으면 4순위, ${one})`; }
    const askKid = !!(pair && kids && !T.fetus && (N.rank || [K.asset, N.asset, N.car].some(x => x?.length > 1) || K.plans.some(P => P.kid || P.after7 === 'kid' || P.asset?.length > 1)));   // 막내 생년월일로 결과가 달라지는 공고
    return { st, rank, askKid, pts: pair && N.pts ? couplePts(me, N.pts) : null, no: bads.map(r => r.bad), need: st === 'no' ? [] : [...common, ...used.flatMap(x => x.rows)].filter(r => r.ok == null).map(r => r.v === NONE ? { t: r.t, step: r.step } : { t: `${r.t}: ${r.v}` }),
      plans: plans.map(({ n, st: s, rent }) => ({ n, st: cs === 'no' ? 'no' : s === 'ok' && cs === 'chk' ? 'chk' : s, rent: cs === 'no' ? '' : rent })), rent: plans.length === 1 && st !== 'no' ? plans[0].rent : '',
      checks: [...common, ...plans.flatMap(x => x.rows)].map(({ ok, t, v }) => ({ ok, t, v })), note: [K.note, N.note].filter(Boolean).join(' '), src: N.src || `SH 공고문 원문 (공고일 ${N.on.replace(/-/g, '.')}) · %는 전년도 도시근로자 월평균소득 대비${N.add ? ' (1·2인은 가산해서 계산)' : ''}` };
  }
  // 목록 배지: 카드와 같은 판정 (표가 없는 공고·탭이면 null → 예전 방식)
  function judge(me, id, tab) {
    const r = tab === 'youth' ? (has(id) ? calc(me, id) : solo(id) ? family(me, id, tab) : null) : couple(id) ? family(me, id, tab) : null;
    return r && { st: r.st === 'chk' ? 'unk' : r.st, why: r.checks, pts: true };
  }
  const uses = (id, k) => !!(own(id) && RULES[id].pts?.[k]);
  return { has, calc, couple, uses, solo, known, family, judge, limit };
});
