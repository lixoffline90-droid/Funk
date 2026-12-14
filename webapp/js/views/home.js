import { api } from '../api.js';
import { S, setBalance } from '../state.js';
import { t, num } from '../i18n.js';
import { openRedeem } from './redeem.js';
import { esc, icon, safeUrl, cardHtml, skeleton, errorHtml, toast, fail, hap, confetti, openLink, fmtClock, fmtDur, money } from '../ui.js';

let carTimer = null, cdTimer = null;
const go = tab => document.dispatchEvent(new CustomEvent('wc:go', { detail: { tab } }));
const colorOk = c => /^#[0-9a-fA-F]{3,8}$/.test(String(c || ''));

export function slideHtml(b) {
  const img = safeUrl(b.img), ac = colorOk(b.accent) ? b.accent : '';
  return `<div class="slide" ${b.link ? `data-link="${esc(b.link)}" role="button" tabindex="0"` : ''} style="${ac ? `--ac:${ac}` : ''}">
    ${img ? `<img src="${esc(img)}" alt="" loading="lazy" referrerpolicy="no-referrer" data-fb="">` : ''}
    <div class="slide-txt"><h2>${esc(b.title)}</h2>${b.subtitle ? `<p>${esc(b.subtitle)}</p>` : ''}${b.cta ? `<span class="pill warm sm">${esc(b.cta)}</span>` : ''}</div></div>`;
}
const evMult = evs => Math.max(1, ...(evs || []).map(e => e.daily_multiplier || 1));
function eventsHtml(evs) {
  if (!evs || !evs.length) return '';
  return `<div class="evs">${evs.map(e => `<div class="ev" style="${colorOk(e.accent) ? '--ac:' + e.accent : ''}">${safeUrl(e.img) ? `<img src="${esc(safeUrl(e.img))}" alt="" loading="lazy" referrerpolicy="no-referrer" data-fb="">` : ''}
    <span class="ev-t" data-end="${e.ends_at}">${esc(t('ev.ends', { t: fmtDur(e.ends_at - Date.now() / 1000) }))}</span>
    <h3>${esc(e.title)}</h3>${e.subtitle ? `<p>${esc(e.subtitle)}</p>` : '<p></p>'}
    <div class="ev-chips">${e.daily_multiplier > 1 ? `<span>${esc(t('ev.daily', { n: e.daily_multiplier }))}</span>` : ''}${e.shop_discount > 0 ? `<span>${esc(t('ev.shop', { n: e.shop_discount }))}</span>` : ''}</div></div>`).join('')}</div>`;
}
function carouselHtml(banners) {
  const list = banners.length ? banners : [{ id: 'builtin', title: t('home.welcome'), subtitle: t('home.welcomeSub'), cta: t('home.cta'), link: 'tab:shop', accent: '' }];
  return `<div class="car" id="car"><div class="car-track">${list.map(slideHtml).join('')}</div>
    ${list.length > 1 ? `<div class="dots">${list.map((_, i) => `<i class="${i ? '' : 'on'}"></i>`).join('')}</div>` : ''}</div>`;
}
function dayStates(d) {
  const done = d.claimed_today ? (d.streak % 7 || 7) : d.streak % 7;
  return Array.from({ length: 7 }, (_, i) => i < done ? 'done' : (i === d.day_index % 7 && d.can_claim ? 'today' : 'next'));
}
export function dailyHtml(d, mult = 1) {
  const st = dayStates(d);
  return `<div class="daily" id="daily">
    <div class="daily-h"><div class="flame">${icon('flame', 26)}<b>${num(d.streak)}</b></div>
      <div class="daily-t"><h2>${esc(t('daily.title'))}</h2><small>${esc(t('daily.best', { n: num(d.best) }))}</small></div>${mult > 1 ? `<span class="evx">×${mult}</span>` : ''}
      ${d.can_claim ? '' : `<div class="cd" title="${esc(t('daily.next'))}">${icon('clock', 14)} <span data-cd="${Math.floor(d.seconds_to_reset)}">${fmtClock(d.seconds_to_reset)}</span></div>`}</div>
    <div class="days">${d.rewards.map((r, i) => `<div class="day ${st[i]} ${i === 6 ? 'last' : ''}"><small>${esc(t('daily.day', { n: i + 1 }))}</small><span>${i === 6 ? icon('gift', 20) : icon('coin', 18)}</span><b>${num(r)}</b></div>`).join('')}</div>
    <button class="pill ${d.can_claim ? 'warm' : 'ghost'} big" data-claim ${d.can_claim ? '' : 'disabled'}>${d.can_claim ? esc(t('daily.claim', { n: num(d.next_reward * mult) })) : '✓ ' + esc(t('daily.claimed'))}</button></div>`;
}
function startCountdown(root) {
  clearInterval(cdTimer);
  cdTimer = setInterval(() => {
    const el = root.querySelector('[data-cd]');
    if (!el || root.hidden) { if (!root.isConnected || root.hidden) clearInterval(cdTimer); return; }
    const left = Math.max(0, Number(el.dataset.cd) - 1);
    el.dataset.cd = left; el.textContent = fmtClock(left);
    if (left === 0) { clearInterval(cdTimer); mount(root); }
  }, 1000);
}
let evTimer = null;
function startEvTicker(root) {
  clearInterval(evTimer);
  evTimer = setInterval(() => {
    if (!root.isConnected) return clearInterval(evTimer);
    if (root.hidden) return;
    root.querySelectorAll('[data-end]').forEach(el => { el.textContent = t('ev.ends', { t: fmtDur(Number(el.dataset.end) - Date.now() / 1000) }); });
  }, 1000);
}
function startCarousel(root) {
  clearInterval(carTimer);
  const car = root.querySelector('#car'); if (!car) return;
  const tr = car.querySelector('.car-track'), dots = [...car.querySelectorAll('.dots i')];
  if (dots.length < 2) return;
  let paused = false;
  const idx = () => Math.round(tr.scrollLeft / tr.clientWidth);
  tr.addEventListener('scroll', () => { const i = idx(); dots.forEach((d, k) => d.classList.toggle('on', k === i)); }, { passive: true });
  ['touchstart', 'pointerdown'].forEach(ev => tr.addEventListener(ev, () => { paused = true; }, { passive: true }));
  ['touchend', 'pointerup', 'pointercancel'].forEach(ev => tr.addEventListener(ev, () => { setTimeout(() => { paused = false; }, 4000); }, { passive: true }));
  carTimer = setInterval(() => {
    if (!root.isConnected || root.hidden) { clearInterval(carTimer); return; }
    if (paused || document.hidden) return;
    const next = (idx() + 1) % dots.length;
    tr.scrollTo({ left: next * tr.clientWidth, behavior: S.settings.fx === 'lite' ? 'auto' : 'smooth' });
  }, 5000);
}
function render(root, h) {
  const d = h.daily;
  root.innerHTML = `${carouselHtml(h.banners || [])}
    ${eventsHtml(h.events)}<div id="daily-box">${dailyHtml(d, evMult(h.events))}</div>
    <div class="quick">
      <button data-go="shop" class="q q1">${icon('shop', 24)}<b>${esc(t('nav.shop'))}</b></button>
      <button data-go="market" class="q q2">${icon('market', 24)}<b>${esc(t('nav.market'))}</b></button>
      <button data-go="games" class="q q3">${icon('games', 24)}<b>${esc(t('nav.games'))}</b></button>
      <button data-go="ranks" class="q q4">${icon('ranks', 24)}<b>${esc(t('nav.ranks'))}</b></button>
    </div>
    <button class="rdbar" data-redeem type="button"><span class="rc-ic">${icon('gift', 20)}</span><span><b>${esc(t('settings.redeem'))}</b><small>${esc(t('settings.redeemSub'))}</small></span>${icon('chev', 18)}</button>
    ${h.latest_market && h.latest_market.length ? `<div class="sec"><h2>${esc(t('home.latest'))}</h2><button data-go="market">${esc(t('common.seeAll'))}</button></div>
      <div class="rail">${h.latest_market.map(m => cardHtml(m.card, { attrs: 'data-go="market"', tagR: '', price: m.price })).join('')}</div>` : ''}
    <div class="stats3"><div><b>${num(h.stats.users)}</b><small>${esc(t('home.users'))}</small></div><div><b>${num(h.stats.waifus_total)}</b><small>${esc(t('home.waifus'))}</small></div><div><b>${num(S.me.waifus)}</b><small>${esc(t('home.yours'))}</small></div></div>`;
  startCarousel(root); if (!d.can_claim) startCountdown(root);
  if (h.events && h.events.length) startEvTicker(root);
}
export async function mount(root) {
  root.innerHTML = '<div class="sk" style="height:170px"></div><div class="sk" style="height:230px;margin-top:14px"></div>' + skeleton(2, 110);
  let h;
  try { h = await api('/api/home'); } catch (e) { root.innerHTML = errorHtml(e); root.querySelector('[data-act=retry]').onclick = () => mount(root); return; }
  S.me.daily = h.daily;
  render(root, h);
  root.onclick = async e => {
    if (e.target.closest('[data-redeem]')) return openRedeem();
    const sl = e.target.closest('[data-link]');
    if (sl) {
      const l = sl.dataset.link;
      if (l.startsWith('tab:')) go(l.slice(4)); else openLink(l);
      return;
    }
    const btn = e.target.closest('[data-claim]');
    if (!btn || btn.disabled) return;
    btn.disabled = true;
    try {
      const r = await api('/api/daily/claim', {});
      setBalance(r.balance); hap('ok'); confetti(110);
      toast(t('daily.got', { n: num(r.reward + (r.bonus || 0)) }) + (r.bonus ? ' 🎁' : ''));
      (r.new_badges || []).forEach(b => toast(t('badge.new', { name: t('ach.' + b.kind + '.name') }) + ' ' + b.icon));
      h.daily = r.daily; S.me.daily = r.daily;
      root.querySelector('#daily-box').innerHTML = dailyHtml(r.daily, evMult(h.events));
      if (!r.daily.can_claim) startCountdown(root);
      document.dispatchEvent(new CustomEvent('wc:refresh-me'));
    } catch (er) { btn.disabled = false; fail(er); }
  };
  root.onkeydown = e => { if (e.key === 'Enter' && e.target.matches('.slide[data-link]')) e.target.click(); };
}
