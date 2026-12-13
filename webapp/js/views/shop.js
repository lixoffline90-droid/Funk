import { api } from '../api.js';
import { S, setBalance } from '../state.js';
import { t, num } from '../i18n.js';
import { bindWishBtn, wishBtnHtml } from './wishlist.js';
import { esc, icon, cardHtml, skeleton, errorHtml, emptyHtml, openSheet, toast, fail, hap, confetti, money } from '../ui.js';

let st = { q: '', page: 1, pages: 1, items: [], timer: null };

export function itemSheet(it, onBought) {
  const afford = S.me.balance >= it.price;
  const h = openSheet(`<div class="detail">${cardHtml(it, { cls: 'big', tagR: it.owned ? t('shop.owned') : '', tagRCls: 'ok' })}
    <div class="detail-i"><h3>${esc(it.name)}</h3><p class="mute">${esc(it.anime)} · ${esc(it.rarity)}</p>
    <div class="kv"><span>${esc(t('shop.price'))}</span><b>${it.orig_price > it.price ? `<s class="mute">${num(it.orig_price)}</s> ` : ''}${icon('coin', 14)} ${num(it.price)}</b></div>
    <div class="kv"><span>${esc(t('common.balance'))}</span><b>${icon('coin', 14)} <span data-bal>${num(S.me.balance)}</span></b></div>
    <div style="margin-top:12px">${wishBtnHtml(it)}</div>
    <button class="pill big" data-buy style="margin-top:10px" ${it.owned || !afford ? 'disabled' : ''}>${it.owned ? esc(t('shop.owned')) : afford ? esc(t('shop.buy', { n: num(it.price) })) : esc(t('err.insufficient_funds'))}</button></div></div>`);
  bindWishBtn(h.el, it, () => { if (onBought) onBought(it, true); });
  h.el.querySelector('[data-buy]').onclick = async e => {
    const b = e.currentTarget; b.disabled = true;
    try {
      const r = await api('/api/shop/buy', { id: it.id });
      setBalance(r.balance); it.owned = true; hap('ok'); confetti(80);
      toast(t('shop.bought', { name: it.name })); h.close();
      document.dispatchEvent(new CustomEvent('wc:refresh-me'));
      if (onBought) onBought(it);
    } catch (er) { b.disabled = false; fail(er); }
  };
}
function gridHtml() {
  if (!st.items.length) return emptyHtml(t('shop.empty'));
  return `<div class="grid2">${st.items.map((it, i) => cardHtml(it, { price: it.price, orig: it.orig_price, attrs: `data-i="${i}"`, tagR: it.owned ? t('shop.owned') : '', tagRCls: 'ok' })).join('')}</div>
    ${st.page < st.pages ? `<button class="pill ghost more" data-more>${esc(t('common.more'))}</button>` : ''}`;
}
async function load(root, reset) {
  const box = root.querySelector('#shop-list');
  if (reset) { st.page = 1; st.items = []; box.innerHTML = skeleton(4, 220); }
  try {
    const r = await api(`/api/shop?q=${encodeURIComponent(st.q)}&page=${st.page}`);
    st.pages = r.pages; st.items = st.items.concat(r.items);
    box.innerHTML = gridHtml();
  } catch (e) { box.innerHTML = errorHtml(e); }
}
export function mount(root) {
  st = { q: st.q, page: 1, pages: 1, items: [] };
  root.innerHTML = `<h1>${esc(t('nav.shop'))}</h1><p class="mute" style="margin:4px 0 10px">${esc(t('shop.sub'))}</p>
    <div class="search">${icon('search')}<input class="input" type="search" maxlength="40" value="${esc(st.q)}" placeholder="${esc(t('common.search'))}" aria-label="${esc(t('common.search'))}"></div><div id="shop-list"></div>`;
  root.querySelector('input').oninput = e => { clearTimeout(st.timer); st.timer = setTimeout(() => { st.q = e.target.value.trim(); load(root, true); }, 350); };
  root.onclick = e => {
    if (e.target.closest('[data-act=retry]')) return load(root, true);
    if (e.target.closest('[data-more]')) { st.page++; return load(root, false); }
    const c = e.target.closest('[data-i]');
    if (c) itemSheet(st.items[+c.dataset.i], it => { root.querySelector('#shop-list').innerHTML = gridHtml(); });
  };
  return load(root, true);
}
