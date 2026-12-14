// Bottom-sheet waifu picker (own waifus). Used for favourites and for choosing what to sell.
import { api } from '../api.js';
import { t } from '../i18n.js';
import { esc, icon, openSheet, cardHtml, skeleton, errorHtml, fail, softBusy } from '../ui.js';

export function openPicker({ title, sellable = false, multi = false, max = 3, selected = [], onDone }) {
  const sel = new Map(selected.map(c => [String(c.id), c]));
  let q = '', page = 1, pages = 1, loading = false, timer;
  const h = openSheet(`<h3>${esc(title)}</h3>
    <div class="search" style="margin-top:12px">${icon('search')}<input class="input" type="search" placeholder="${esc(t('common.search'))}" aria-label="${esc(t('common.search'))}" maxlength="40"></div>
    <div id="pk-grid"></div><button class="pill ghost more" hidden data-more>${esc(t('common.more'))}</button>
    ${multi ? `<button class="pill big" data-done style="margin-top:14px"></button>` : ''}`, { cls: 'full', label: title });
  const grid = h.el.querySelector('#pk-grid'), more = h.el.querySelector('[data-more]'), done = h.el.querySelector('[data-done]');
  const cache = new Map();
  const upd = () => { if (done) done.textContent = t('picker.done', { n: sel.size, m: max }); };
  upd();
  async function load(reset) {
    if (loading) return; loading = true;
    if (reset) { page = 1; if (grid.querySelector('.card')) softBusy(grid, true); else grid.innerHTML = skeleton(6, 160).replace('grid2', 'grid3'); }
    try {
      const r = await api(`/api/mywaifus?q=${encodeURIComponent(q)}&page=${page}${sellable ? '&sellable=1' : ''}`);
      pages = r.pages;
      if (reset) grid.innerHTML = '<div class="grid3"></div>';
      const g = grid.firstChild;
      if (reset && !r.items.length) grid.innerHTML = `<div class="empty"><b>${esc(t('picker.empty'))}</b></div>`;
      r.items.forEach(c => {
        cache.set(String(c.id), c);
        const dis = sellable && c.listed;
        g.insertAdjacentHTML('beforeend', cardHtml(c, { cls: 'sm' + (sel.has(String(c.id)) ? ' sel' : '') + (dis ? ' dim' : ''), attrs: `data-pk="${esc(c.id)}"`, tagL: c.qty > 1 ? '×' + c.qty : '', tagR: dis ? t('picker.listed') : '', tagRCls: 'warm' }));
      });
      more.hidden = page >= pages;
    } catch (e) { grid.innerHTML = errorHtml(e); } finally { loading = false; softBusy(grid, false); }
  }
  h.el.addEventListener('click', e => {
    if (e.target.closest('[data-act=retry]')) return load(true);
    if (e.target.closest('[data-more]')) { page++; return load(false); }
    if (e.target.closest('[data-done]')) { const list = [...sel.values()]; h.close(); onDone(list); return; }
    const el = e.target.closest('[data-pk]'); if (!el) return;
    const c = cache.get(el.dataset.pk); if (!c) return;
    if (sellable && c.listed) return fail({ message: t('picker.alreadyListed') });
    if (!multi) { h.close(); onDone([c]); return; }
    const id = String(c.id);
    if (sel.has(id)) { sel.delete(id); el.classList.remove('sel'); }
    else if (sel.size >= max) { fail({ message: t('picker.max', { n: max }) }); return; }
    else { sel.set(id, c); el.classList.add('sel'); }
    upd();
  });
  h.el.querySelector('input').addEventListener('input', e => { clearTimeout(timer); timer = setTimeout(() => { q = e.target.value.trim(); load(true); }, 350); });
  load(true);
}
