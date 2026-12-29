// 연말정산 공제 확인 (docs/design/연말정산.md) — 2026년 귀속 · 월세 세액공제(조세특례제한법 95조의2 · 시행령 95조) · 주택청약 소득공제(87조)
// 브라우저 안에서만 계산 · 저장·전송 없음 · 단위 만원 · 검사: node scripts/verify/tax_check.mjs
(function (root, make) { const T = make(); if (typeof module === 'object' && module.exports) module.exports = T; else { root.YearTax = T; T.mount(document); } })(typeof self !== 'undefined' ? self : this, function () {
  const RULE = { year: 2026, rentPay: 8000, lowPay: 5500, rentCap: 1000, high: 0.17, low: 0.15, subPay: 7000, subCap: 300, subRate: 0.4, tax: [0.06, 0.15] };
  const R = '어려워요', Q = '확인이 필요해요', G = '받을 수 있어 보여요';
  const label = { no: R, chk: Q, ok: G };
  // no: 요건에 안 맞음 · chk: 모르거나 조건이 더 있음 → 하나라도 no 면 no, 아니면 chk 가 있으면 chk
  const state = (no, chk) => no.length ? 'no' : chk.length ? 'chk' : 'ok';

  // i: { pay, house: none|sold|own|?, role: head|spouse|member, headUses: no|yes|?, rentMonth, rentN, addr/size: yes|no|?, contract: me|family|other, apart, subPaid, paper: yes|no|?, cancel }
  function rent(i) {
    if (!(i.rentMonth > 0 && i.rentN > 0)) return null;
    const no = [], chk = [];
    if (i.pay > RULE.rentPay) no.push('총급여가 8,000만 원을 넘어요.');
    if (i.house === 'own') no.push('12월 31일에 우리 세대에 집이 있으면 받을 수 없어요.');
    if (i.house === '?') chk.push('12월 31일에 우리 세대 모두 집이 없는지 확인하세요. 따로 사는 배우자의 집도 포함돼요.');
    if (i.role !== 'head') {
      if (i.headUses === 'yes') no.push('세대주가 월세·청약통장·주택자금 공제를 받으면 세대원은 월세 공제를 받을 수 없어요.');
      if (i.headUses === '?') chk.push('세대주가 월세·청약통장·주택자금 공제를 받지 않아야 해요.');
    }
    if (i.addr === 'no') no.push('전입신고를 하지 않은 집의 월세는 받을 수 없어요.');
    if (i.addr === '?') chk.push('임대차계약서 주소와 주민등록 주소가 같은지 확인하세요.');
    if (i.size === 'no') no.push('집이 전용면적과 기준시가 요건을 모두 넘어요.');
    if (i.size === '?') chk.push('전용면적 85㎡ 이하이거나 기준시가 4억 원 이하인지 확인하세요. 하나만 맞으면 돼요.');
    if (i.contract === 'family') chk.push('계약한 가족이 나의 기본공제대상자(나이·소득 요건)여야 해요.');
    if (i.contract === 'other') no.push('나 또는 나의 기본공제대상자가 계약한 집이어야 해요.');
    if (i.apart) chk.push('부부가 각각 받으려면 서로 다른 시·군·구에 주소가 있어야 하고, 두 사람 월세를 합쳐 1,000만 원까지만 인정돼요.');
    const paid = i.rentMonth * i.rentN, base = Math.min(paid, RULE.rentCap), rate = i.pay <= RULE.lowPay ? RULE.high : RULE.low, s = state(no, chk);
    return { s, no, chk, paid, base, rate, max: s === 'no' ? 0 : base * rate };
  }
  function sub(i) {
    if (!(i.subPaid > 0)) return null;
    const no = [], chk = [];
    if (i.pay > RULE.subPay) no.push('총급여가 7,000만 원을 넘어요.');
    if (i.house === 'own' || i.house === 'sold') no.push('2026년에 한 번이라도 우리 세대에 집이 있었으면 받을 수 없어요.');
    if (i.house === '?') chk.push('2026년 1년 내내 우리 세대에 집이 없었는지 확인하세요.');
    if (i.role === 'member') no.push('세대주나 세대주의 배우자만 받을 수 있어요.');
    if (i.paper !== 'yes') chk.push('은행에 무주택 확인서를 내야 해요. 2026년 납입분부터 처음 공제받는다면 2027년 2월 말까지예요.');
    if (i.cancel) chk.push('2026년에 통장을 해지했다면 주택 당첨 같은 정해진 사유일 때만 그해 낸 돈을 공제받아요.');
    const base = Math.min(i.subPaid, RULE.subCap), s = state(no, chk), cut = s === 'no' ? 0 : base * RULE.subRate;
    return { s, no, chk, base, cut, save: RULE.tax.map(t => cut * t) };
  }
  const calc = i => ({ rent: rent(i), sub: sub(i) });

  const won = v => { const n = Math.round(v * 10) / 10; return n.toLocaleString('ko-KR') + '만 원'; };
  const list = a => a.length ? `<ul>${a.map(x => `<li>${x}</li>`).join('')}</ul>` : '';
  function html(o) {   // 글은 모두 이 파일의 고정 문구와 숫자라 이스케이프할 입력이 없음
    const card = (name, r, main) => r ? `<div class="tx-res ${r.s}"><h3>${name}: ${label[r.s]}</h3>${r.s === 'no' ? '' : main}${list(r.no)}${r.s !== 'no' && r.chk.length ? `<p><b>확인할 것</b></p>${list(r.chk)}` : ''}</div>` : '';
    const a = o.rent, b = o.sub;
    if (!a && !b) return '<p>월세나 청약통장에 낸 돈을 넣어 주세요.</p>';
    return card('월세 세액공제', a, a && `<p>월세 ${won(a.base)} × ${Math.round(a.rate * 100)}% = <b>세금에서 최대 ${won(a.max)}</b>${a.paid > a.base ? ` (낸 월세 ${won(a.paid)} 중 1,000만 원까지 인정)` : ''}</p>`)
      + card('청약통장 소득공제', b, b && `<p>납입액 ${won(b.base)} × 40% = <b>소득에서 ${won(b.cut)}을 빼 줘요.</b> 줄어드는 세금은 약 ${won(b.save[0])}~${won(b.save[1])}이에요. (세율 6~15%로 어림)</p>`)
      + '<p><b>이미 낸 세금보다 많이 돌려받을 수는 없어요.</b> 2026년분 세금이 적으면 실제 금액은 이보다 작아요.</p>';
  }
  function mount(doc) {
    const f = doc.getElementById('taxForm'), out = doc.getElementById('taxOut'); if (!f || !out) return;
    const v = n => f.elements[n].value, num = n => Math.max(0, parseFloat(v(n)) || 0);
    const sync = () => { f.querySelector('[data-head]').hidden = v('role') === 'head'; };
    f.addEventListener('change', sync); sync();
    f.addEventListener('submit', e => {
      e.preventDefault();
      if (!(num('pay') > 0)) { out.innerHTML = '<p>총급여를 넣어 주세요.</p>'; f.elements.pay.focus(); return; }
      out.innerHTML = html(calc({ pay: num('pay'), house: v('house'), role: v('role'), headUses: v('headUses'), rentMonth: num('rentMonth'), rentN: Math.min(12, num('rentN')), addr: v('addr'), size: v('size'), contract: v('contract'), apart: f.elements.apart.checked, subPaid: num('subPaid'), paper: v('paper'), cancel: f.elements.cancel.checked }));
      out.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    });
    f.hidden = false;
  }
  return { RULE, calc, html, mount };
});
