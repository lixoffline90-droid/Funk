// Wishlist helpers: heart toggle for any waifu + a search sheet to add from the whole catalogue.
import { api } from '../api.js';
import { t } from '../i18n.js';
import { esc, icon, openSheet, cardHtml, skeleton, errorHtml, toast, fail, hap, softBusy } from '../ui.js';

export async function toggleWish(c) {
  try {
    const r = await api('/api/wishlist/toggle', { id: c.id });
    c.wished = r.wished; hap('ok');
    toast(t(r.wished ? 'wish.added' : 'wish.removed'));
    return r.wished;
  } catch (e) { fail(e); return c.wished; }
}
export const wishBtnHtml = c => `<button class="pill ghost sm wishbtn${c.wished ? ' on' : ''}" data-wish type="button">${icon('heart', 16)} <span>${esc(t(c.wished ? 'wish.btnOn' : 'wish.btn'))}</span></button>`;
export function bindWishBtn(el, c, onChange) {
  const b = el.querySelector('[data-wish]'); if (!b) return;
  b.onclick = async () => {
    b.disabled = true;
    await toggleWish(c);
    b.classList.toggle('on', !!c.wished);
    b.querySelector('span').textContent = t(c.wished ? 'wish.btnOn' : 'wish.btn');
    b.disabled = false;
    if (onChange) onChange(c);
  };
}

export function openWishlist(onClose) {
  let q = '', page = 1, pages = 1, loading = false, timer, changed = false;
  const cache = new Map();
  const h = openSheet(`<h3>${esc(t('wish.title'))}</h3>
    <div class="search" style="margin-top:12px">${icon('search')}<input class="input" type="search" maxlength="40" placeholder="${esc(t('wish.search'))}" aria-label="${esc(t('wish.search'))}"></div>
    <div id="wl-grid"></div><button class="pill ghost more" hidden data-more>${esc(t('common.more'))}</button>`,
  { cls: 'full', label: t('wish.title'), onClose: () => { if (changed && onClose) onClose(); } });
  const grid = h.el.querySelector('#wl-grid'), more = h.el.querySelector('[data-more]');
  const cardOf = c => cardHtml(c, { cls: 'sm' + (c.wished ? ' sel' : ''), attrs: `data-wl="${esc(c.id)}"`, tagR: c.wished ? '♥' : '', tagRCls: 'warm' });
  async function load(reset) {
    if (loading) return; loading = true;
    if (reset) { page = 1; if (grid.querySelector('.card')) softBusy(grid, true); else grid.innerHTML = skeleton(6, 160).replace('grid2', 'grid3'); }
    try {
      const r = q.length >= 2 ? await api(`/api/characters?q=${encodeURIComponent(q)}&page=${page}`) : await api('/api/wishlist');
      pages = r.pages || 1;
      if (reset) grid.innerHTML = r.items.length ? '<div class="grid3"></div>' : `<div class="empty"><b>${esc(t(q.length >= 2 ? 'picker.empty' : 'wish.empty'))}</b>${q.length < 2 ? '' : ''}</div>`;
      const g = grid.firstChild;
      if (g && g.classList.contains('grid3')) r.items.forEach(c => { cache.set(String(c.id), c); g.insertAdjacentHTML('beforeend', cardOf(c)); });
      more.hidden = page >= pages;
    } catch (e) { grid.innerHTML = errorHtml(e); } finally { loading = false; softBusy(grid, false); }
  }
  h.el.addEventListener('click', async e => {
    if (e.target.closest('[data-act=retry]')) return load(true);
    if (e.target.closest('[data-more]')) { page++; return load(false); }
    const el = e.target.closest('[data-wl]'); if (!el || el.dataset.busy) return;
    const c = cache.get(el.dataset.wl); if (!c) return;
    el.dataset.busy = '1';
    await toggleWish(c); changed = true;
    el.outerHTML = cardOf(c);
  });
  h.el.querySelector('input').addEventListener('input', e => { clearTimeout(timer); timer = setTimeout(() => { q = e.target.value.trim(); load(true); }, 350); });
  load(true);
}
