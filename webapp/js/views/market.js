import { api } from '../api.js';
import { S, setBalance } from '../state.js';
import { t, num, ago } from '../i18n.js';
import { esc, icon, cardHtml, skeleton, errorHtml, emptyHtml, openSheet, toast, fail, hap, confetti, confirmSheet, softBusy } from '../ui.js';
import { openPicker } from './picker.js';
import { bindWishBtn, wishBtnHtml } from './wishlist.js';

const TIERS = ['', 'common', 'rare', 'epic', 'legendary', 'mythic', 'event'];
const SORTS = ['new', 'price_asc', 'price_desc'];
let st = { sub: 'browse', q: '', sort: 'new', tier: '', wish: false, page: 1, pages: 1, items: [], tax: 0.05, timer: null };
let mine = null;

const tax = p => Math.round(p * (st.tax || S.me.market_tax || 0.05));

function itemSheet(m, root) {
  const mineL = m.mine;
  const h = openSheet(`<div class="detail">${cardHtml(m.card, { cls: 'big' })}
    <div class="detail-i"><h3>${esc(m.card.name)}</h3><p class="mute">${esc(m.card.anime)} · ${esc(m.card.rarity)}</p>
    <div class="kv"><span>${esc(t('market.price'))}</span><b>${icon('coin', 14)} ${num(m.price)}</b></div>
    <div class="kv"><span>${esc(t('market.seller'))}</span><b data-tg="${esc(m.seller.id)}" role="button" tabindex="0">${esc(m.seller.name)} ›</b></div>
    <div class="kv"><span>${esc(t('market.listed'))}</span><b>${esc(ago(m.created_at))}</b></div>
    ${mineL ? '' : `<div style="margin-top:12px">${wishBtnHtml(m.card)}</div>`}
    ${mineL ? `<button class="pill danger big" data-cancel style="margin-top:14px">${esc(t('market.cancel'))}</button>`
      : `<button class="pill big" data-buy style="margin-top:14px" ${S.me.balance < m.price ? 'disabled' : ''}>${S.me.balance < m.price ? esc(t('err.insufficient_funds')) : esc(t('market.buy', { n: num(m.price) }))}</button>`}
    </div></div>`);
  if (!mineL) bindWishBtn(h.el, m.card, c => { m.wished = c.wished; const b = root.querySelector('#m-list'); if (b && st.sub === 'browse') b.innerHTML = listHtml(); });
  const buy = h.el.querySelector('[data-buy]'), can = h.el.querySelector('[data-cancel]');
  if (buy) buy.onclick = async () => {
    buy.disabled = true;
    try {
      const r = await api('/api/market/buy', { listing_id: m.listing_id });
      setBalance(r.balance); hap('ok'); confetti(80); toast(t('market.bought', { name: m.card.name })); h.close();
      document.dispatchEvent(new CustomEvent('wc:refresh-me')); mine = null; load(root, true);
    } catch (e) { buy.disabled = false; fail(e); if (e.status === 404 || e.status === 409) { h.close(); load(root, true); } }
  };
  if (can) can.onclick = async () => {
    can.disabled = true;
    try { await api('/api/market/cancel', { listing_id: m.listing_id }); toast(t('market.cancelled')); h.close(); mine = null; render(root); }
    catch (e) { can.disabled = false; fail(e); }
  };
}
function sellFlow(root) {
  openPicker({
    title: t('market.pickSell'), sellable: true, onDone: ([c]) => {
      const h = openSheet(`<h3>${esc(t('market.sellTitle'))}</h3>
        <div class="sellrow">${cardHtml(c, { cls: 'sm' })}<div style="flex:1;min-width:0"><b class="ell" style="display:block">${esc(c.name)}</b><span class="mute">${esc(c.rarity)}</span></div></div>
        <div class="field"><label for="sp">${esc(t('market.yourPrice'))}</label><input id="sp" class="input" inputmode="numeric" autocomplete="off" placeholder="1000"></div>
        <div class="kv"><span>${esc(t('market.tax', { n: Math.round((st.tax || 0.05) * 100) }))}</span><b id="sx">—</b></div>
        <div class="kv"><span>${esc(t('market.net'))}</span><b id="sn">—</b></div>
        <button class="pill big" data-ok style="margin-top:16px" disabled>${esc(t('market.list'))}</button>`);
      const inp = h.el.querySelector('#sp'), ok = h.el.querySelector('[data-ok]');
      inp.oninput = () => {
        const p = parseInt(inp.value.replace(/\D/g, ''), 10) || 0;
        inp.value = p ? String(p) : '';
        h.el.querySelector('#sx').textContent = p ? '−' + num(tax(p)) : '—';
        h.el.querySelector('#sn').textContent = p ? num(p - tax(p)) : '—';
        ok.disabled = !(p >= 1);
      };
      ok.onclick = async () => {
        ok.disabled = true;
        try {
          await api('/api/market/sell', { waifu_id: c.id, price: parseInt(inp.value, 10) });
          hap('ok'); toast(t('market.listedOk')); h.close(); mine = null; st.sub = 'mine'; render(root);
        } catch (e) { ok.disabled = false; fail(e); }
      };
      setTimeout(() => inp.focus(), 350);
    },
  });
}
function browseHtml() {
  return `<div class="search">${icon('search')}<input class="input" id="mq" type="search" maxlength="40" value="${esc(st.q)}" placeholder="${esc(t('common.search'))}" aria-label="${esc(t('common.search'))}"></div>
    <div class="chips" role="group" aria-label="${esc(t('market.sort'))}">${SORTS.map(s => `<button class="chip" data-sort="${s}" aria-pressed="${st.sort === s}">${esc(t('market.sort.' + s))}</button>`).join('')}</div>
    <div class="chips" role="group"><button class="chip" data-wishf aria-pressed="${st.wish}">♥ ${esc(t('wish.filter'))}</button>${TIERS.map(x => `<button class="chip" data-tier="${x}" aria-pressed="${st.tier === x}">${esc(x ? t('ct.' + x) : t('market.allTiers'))}</button>`).join('')}</div>
    <div id="m-list"></div>`;
}
function listHtml() {
  if (!st.items.length) return emptyHtml(t('market.empty'));
  return `<div class="grid2">${st.items.map((m, i) => cardHtml({ ...m.card, wished: m.wished }, { price: m.price, attrs: `data-i="${i}"`, tagR: m.mine ? t('market.mineTag') : '', tagRCls: 'warm' })).join('')}</div>${st.page < st.pages ? `<button class="pill ghost more" data-more>${esc(t('common.more'))}</button>` : ''}`;
}
async function load(root, reset) {
  const box = root.querySelector('#m-list'); if (!box) return;
  if (reset) { st.page = 1; st.items = []; if (box.querySelector('.card')) softBusy(box, true); else box.innerHTML = skeleton(4, 220); }
  try {
    const r = await api(`/api/market?q=${encodeURIComponent(st.q)}&sort=${st.sort}&tier=${st.tier}&page=${st.page}${st.wish ? '&wish=1' : ''}`);
    st.pages = r.pages; st.tax = r.tax_rate; st.items = st.items.concat(r.items); box.innerHTML = listHtml();
  } catch (e) { box.innerHTML = errorHtml(e); }
  softBusy(box, false);
}
async function mineHtml(root) {
  const box = root.querySelector('#m-body');
  box.innerHTML = skeleton(2, 200);
  try { if (!mine) mine = await api('/api/market/mine'); } catch (e) { box.innerHTML = errorHtml(e); return; }
  st.mineList = mine.active;
  box.innerHTML = `<div class="sec"><h2>${esc(t('market.active'))}</h2></div>
    ${mine.active.length ? `<div class="grid2">${mine.active.map((m, i) => cardHtml(m.card, { price: m.price, attrs: `data-mi="${i}"` })).join('')}</div>` : emptyHtml(t('market.noneActive'))}
    <div class="sec"><h2>${esc(t('market.history'))}</h2></div>
    ${mine.history.length ? mine.history.map(x => `<div class="row"><span class="hist ${x.type}">${x.type === 'sold' ? '↗' : '↘'}</span><span class="who ell">${esc(x.card.name)}<span class="sub">${esc(t('market.h.' + x.type))} · ${esc(ago(x.ts))}</span></span><span class="v">${x.type === 'sold' ? '+' + num(x.net) : '−' + num(x.price)}</span></div>`).join('') : emptyHtml(t('market.noHistory'))}`;
}
function render(root) {
  root.innerHTML = `<div class="head-row"><h1>${esc(t('nav.market'))}</h1><button class="pill sm" data-sell>${icon('plus', 16)} ${esc(t('market.sell'))}</button></div>
    <div class="seg" role="tablist"><button data-sub="browse" aria-pressed="${st.sub === 'browse'}">${esc(t('market.browse'))}</button><button data-sub="mine" aria-pressed="${st.sub === 'mine'}">${esc(t('market.mine'))}</button></div>
    <div id="m-body">${st.sub === 'browse' ? browseHtml() : ''}</div>`;
  if (st.sub === 'browse') {
    root.querySelector('#mq').oninput = e => { clearTimeout(st.timer); st.timer = setTimeout(() => { st.q = e.target.value.trim(); load(root, true); }, 350); };
    load(root, true);
  } else mineHtml(root);
}
export function mount(root) {
  render(root);
  root.onclick = e => {
    const T = s => e.target.closest(s);
    if (T('[data-act=retry]')) return st.sub === 'browse' ? load(root, true) : (mine = null, mineHtml(root));
    if (T('[data-sell]')) return sellFlow(root);
    const sub = T('[data-sub]'); if (sub) { st.sub = sub.dataset.sub; if (st.sub === 'mine') mine = null; return render(root); }
    const so = T('[data-sort]'); if (so) { st.sort = so.dataset.sort; root.querySelectorAll('[data-sort]').forEach(b => b.setAttribute('aria-pressed', String(b === so))); return load(root, true); }
    const ti = T('[data-tier]'); if (ti) { st.tier = ti.dataset.tier; root.querySelectorAll('[data-tier]').forEach(b => b.setAttribute('aria-pressed', String(b === ti))); return load(root, true); }
    const wf = T('[data-wishf]'); if (wf) { st.wish = !st.wish; wf.setAttribute('aria-pressed', String(st.wish)); return load(root, true); }
    if (T('[data-more]')) { st.page++; return load(root, false); }
    const c = T('[data-i]'); if (c) return itemSheet(st.items[+c.dataset.i], root);
    const mi = T('[data-mi]'); if (mi) return itemSheet({ ...mine.active[+mi.dataset.mi], mine: true }, root);
  };
}
