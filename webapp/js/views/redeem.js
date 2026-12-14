// Redeem-code sheet (opened from Home, Rewards and Settings).
import { api } from '../api.js';
import { setBalance } from '../state.js';
import { t, num, has } from '../i18n.js';
import { esc, icon, openSheet, hap, cardHtml, confetti, errMsg } from '../ui.js';

export function openRedeem() {
  const h = openSheet(`<h3 style="text-align:center">${esc(t('settings.redeem'))}</h3>
    <p class="mute" style="margin:6px 0 16px;text-align:center">${esc(t('redeem.hint'))}</p>
    <input class="rd-in" id="rd-code" maxlength="20" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="${esc(t('redeem.placeholder'))}" aria-label="${esc(t('settings.redeem'))}">
    <button class="pill big" id="rd-go" style="margin-top:14px">${icon('gift', 18)} ${esc(t('redeem.btn'))}</button>
    <div id="rd-res" aria-live="polite"></div>`, { label: t('settings.redeem') });
  const input = h.el.querySelector('#rd-code'), btn = h.el.querySelector('#rd-go'), out = h.el.querySelector('#rd-res');
  async function go() {
    const code = input.value.trim().toUpperCase();
    if (!code) return input.focus();
    btn.disabled = true; out.innerHTML = '';
    try {
      const r = await api('/api/redeem', { code });
      setBalance(r.balance); hap('ok'); confetti(70);
      if (r.kind === 'coins') out.innerHTML = `<div class="rd-res"><div class="rd-amt">+${esc(num(r.amount))}</div><b>${esc(t('redeem.coins'))}</b></div>`;
      else { out.innerHTML = `<div class="rd-res">${cardHtml(r.card, { cls: 'big' })}<b>${esc(t('redeem.waifu'))}</b></div>`; document.dispatchEvent(new CustomEvent('wc:refresh-me')); }
      input.value = '';
    } catch (e) {
      hap('err');
      const key = 'redeem.err.' + (e.code || '');
      out.innerHTML = `<div class="rd-res"><p style="color:var(--danger);font-weight:700">${esc(has(key) ? t(key) : errMsg(e))}</p></div>`;
    } finally { btn.disabled = false; }
  }
  btn.onclick = go;
  input.addEventListener('keydown', e => { if (e.key === 'Enter') go(); });
  setTimeout(() => input.focus(), 380);
}
