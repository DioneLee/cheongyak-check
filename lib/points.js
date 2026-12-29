// 청년 순위·가점 (docs/design/순위_가점.md) — 공고문 원문과 직접 맞춰 본 공고만 · 브라우저 안에서만 계산 · 단위 만원 · 검사: node scripts/verify/points_check.mjs
(function (root, make) { const T = make(); if (typeof module === 'object' && module.exports) module.exports = T; else root.Points = T; })(typeof self !== 'undefined' ? self : this, function () {
  // 두 공고(공고일 2026-12-28)의 청년 표가 같다. 새 공고는 원문을 확인한 뒤에만 넣는다
  const NOTICES = {
    'sh-315686': { on: '2026-12-28', rent: r => `${r === 1 ? "1순위" : "2·3순위"} 임대조건은 감정평가액의 ${r === 1 ? 30 : 50}% 기준이에요.` },
    'sh-315688': { on: '2026-12-28', rent: r => `임대료는 시세의 ${r === 1 ? '30% 수준(임대료 A)' : '50% 수준(임대료 B)'}이에요.` },
  };
  const FULL = [457.6036, 645.2897, 816.8429], HALF = [266.9354, 351.9762, 408.4215];   // 1·2·3인 월평균소득 100% · 50%
  const ASSET2 = 34500, ASSET3 = 25100, CAR = 4542;
  const has = id => Object.prototype.hasOwnProperty.call(NOTICES, id);
  const ymd = v => /^\d{4}-\d{2}-\d{2}$/.test(v || '');
  const age = (b, on) => +on.slice(0, 4) - +b.slice(0, 4) - (on.slice(5) < b.slice(5) ? 1 : 0);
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
    if (no.length) return { st: 'no', rank: null, no, need: [], items: [] };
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
    return { st, rank, head, no, need, items: st === 'no' ? [] : items, score, hi, rent: rank ? N.rent(rank) : '' };
  }
  return { has, calc };
});
