// Games tab. Mines is a straight port of the previous app: server decides everything.
import { api } from '../api.js';
import { S, setBalance } from '../state.js';
import { t, num } from '../i18n.js';
import { esc, icon, GEM, BOMB, money, cap, openSheet, toast, fail, hap, skeleton, confetti } from '../ui.js';

const MN = { mode: 'easy', bet: 100, game: null, last: null, boom: null, result: null, busy: false };
let screen = 'list', rootEl = null;
const cfg = () => S.me.mines || { min: 10, max: 100000, modes: [{ id: 'easy', mines: 3, first: 1.1 }, { id: 'medium', mines: 5, first: 1.21 }, { id: 'hard', mines: 10, first: 1.62 }] };
const x2 = n => 'x' + Number(n).toFixed(2);

function list() {
  rootEl.innerHTML = `<h1>${esc(t('nav.games'))}</h1><p class="mute" style="margin:4px 0 14px">${esc(t('games.sub'))}</p>
    <button class="gcard" data-act="open"><span class="gi">${GEM}</span><span class="gt"><b>${esc(t('mines.name'))}</b><span>${esc(t('mines.tag'))}</span></span>${icon('chev')}</button>`;
}
async function open() {
  screen = 'mines'; MN.result = null;
  rootEl.innerHTML = '<div class="sk" style="aspect-ratio:1"></div>';
  try { const r = await api('/api/mines/state'); MN.game = r.game; MN.last = null; MN.boom = null; draw(); }
  catch (e) { fail(e); screen = 'list'; list(); }
}
const draw = () => { rootEl.innerHTML = MN.game ? play() : setup(); };
function setup() {
  const c = cfg(), b = parseInt(MN.bet, 10);
  return `<button class="back" data-act="back">${icon('back', 18)} ${esc(t('nav.games'))}</button>
  <div class="head-row"><h1>${esc(t('mines.name'))}</h1><button class="pill ghost sm" data-act="help">${esc(t('mines.how'))}</button></div>
  <p class="mute" style="margin:4px 0">${esc(t('mines.lede'))}</p>
  <div class="lbl" style="margin:20px 0 10px">${esc(t('mines.difficulty'))}</div>
  <div class="modes">${c.modes.map(m => `<button class="mode${MN.mode === m.id ? ' on' : ''}" data-mode="${esc(m.id)}"><b>${esc(t('mines.mode.' + m.id))}</b><span>${esc(t('mines.n', { n: m.mines }))}</span><em>${x2(m.first)}</em></button>`).join('')}</div>
  <div class="lbl" style="margin:20px 0 10px;display:flex;justify-content:space-between"><span>${esc(t('mines.bet'))}</span><span style="text-transform:none;letter-spacing:0">${esc(t('common.balance'))} <b data-bal>${num(S.me.balance)}</b></span></div>
  <div class="betbox"><span class="cur">$</span><input id="bet" type="text" inputmode="numeric" value="${esc(MN.bet)}" autocomplete="off" aria-label="${esc(t('mines.bet'))}"></div>
  <div class="chips2">${[50, 100, 500, 1000].map(v => `<button data-bet="${v}">${num(v)}</button>`).join('')}<button data-bet="max">${esc(t('mines.max'))}</button></div>
  <button class="pill big" id="mstart" data-act="start" style="margin-top:22px">${esc(t('mines.start'))}${b > 0 ? ' · ' + money(b) : ''}</button>`;
}
function tile(i, g, over) {
  const rev = g.revealed.includes(i), mine = over && g.mines && g.mines.includes(i);
  if (rev) return `<div class="mt safe${(i === MN.last && !over) || (i === MN.last && MN.result && MN.result.win) ? ' pop' : ''}">${GEM}</div>`;
  if (over) return `<div class="mt ${mine ? 'mine' + (i === MN.boom ? ' boom' : '') : 'dim'}">${mine ? BOMB : ''}</div>`;
  return `<button class="mt" data-tile="${i}" aria-label="${esc(t('mines.tile', { n: i + 1 }))}"></button>`;
}
function play() {
  const g = MN.game, over = g.status !== 'active', k = g.revealed.length;
  let tiles = ''; for (let i = 0; i < 25; i++) tiles += tile(i, g, over);
  let bottom;
  if (!over) {
    bottom = `<button class="pill big" data-act="cash" style="margin-top:18px" ${k ? '' : 'disabled'}>${k ? esc(t('mines.cash', { n: money(g.cash) })) : esc(t('mines.open'))}</button>${g.next_mult ? `<p class="hint">${esc(t('mines.next', { n: x2(g.next_mult) }))}</p>` : ''}`;
  } else {
    const r = MN.result || {};
    bottom = (r.win ? `<div class="banner-note win"><b>${esc(t('mines.won', { n: money(r.amount) }))}</b>${esc(x2(r.mult || g.mult))} · ${esc(t('mines.profit', { n: money(r.amount - g.bet) }))}</div>`
      : `<div class="banner-note lose"><b>${esc(t('mines.lost', { n: money(g.bet) }))}</b>${esc(t('mines.luck'))}</div>`) +
      `<button class="pill big" data-act="again" style="margin-top:14px">${esc(t('mines.again'))}</button>`;
  }
  return `<button class="back" data-act="back">${icon('back', 18)} ${esc(t('nav.games'))}</button>
  <div class="head-row"><h1>${esc(t('mines.name'))}</h1><span class="chip">${esc(t('mines.mode.' + g.mode))} · ${esc(t('mines.n', { n: g.mines_count }))}</span></div>
  <div class="mstats"><div class="ms"><small>${esc(t('mines.bet'))}</small><b>${money(g.bet)}</b></div><div class="ms hi"><small>${esc(t('mines.mult'))}</small><b>${x2(g.mult)}</b></div><div class="ms"><small>${esc(t('mines.cashLbl'))}</small><b>${money(g.cash)}</b></div></div>
  <div class="mgrid" id="mgrid">${tiles}</div>${bottom}`;
}
async function start() {
  const c = cfg(), bet = parseInt(MN.bet, 10);
  if (!(bet > 0)) return toast(t('mines.invalid'), true);
  if (bet < c.min || bet > c.max) return toast(t('mines.range', { a: num(c.min), b: num(c.max) }), true);
  if (bet > S.me.balance) return toast(t('err.insufficient_funds'), true);
  const b = rootEl.querySelector('#mstart'); b.disabled = true;
  try { const r = await api('/api/mines/start', { mode: MN.mode, bet }); MN.game = r.game; MN.last = null; MN.boom = null; MN.result = null; setBalance(r.balance); hap('medium'); draw(); }
  catch (e) { b.disabled = false; fail(e); }
}
function recover(e) { fail(e); if (e && (e.code === 'no_game' || /No active game/.test(e.message))) { MN.game = null; draw(); } }
async function tap(i) {
  if (MN.busy || !MN.game || MN.game.status !== 'active') return;
  MN.busy = true; const gr = rootEl.querySelector('#mgrid'); if (gr) gr.classList.add('wait');
  try {
    const r = await api('/api/mines/reveal', { tile: i });
    MN.busy = false; MN.last = i; MN.game = r.game;
    if (r.boom) { MN.boom = i; MN.result = { win: false }; setBalance(r.balance); hap('err'); }
    else if (r.cleared) { MN.result = { win: true, amount: r.payout, mult: r.game.mult }; setBalance(r.balance); hap('ok'); confetti(70); }
    else hap('light');
    draw();
  } catch (e) { MN.busy = false; if (gr) gr.classList.remove('wait'); recover(e); }
}
async function cash() {
  if (MN.busy) return; MN.busy = true;
  try {
    const r = await api('/api/mines/cashout', {});
    MN.busy = false; MN.game = r.game; MN.last = null; MN.result = { win: true, amount: r.payout, mult: r.game.mult }; setBalance(r.balance); hap('ok'); confetti(70); draw();
  } catch (e) { MN.busy = false; recover(e); }
}
function help() {
  openSheet(`<h3>${esc(t('mines.helpTitle'))}</h3><div class="doc"><p>${esc(t('mines.help1'))}</p><ul><li>${esc(t('mines.help2'))}</li><li>${esc(t('mines.help3'))}</li><li>${esc(t('mines.help4'))}</li></ul><h4>${esc(t('mines.fair'))}</h4><p>${esc(t('mines.fairText'))}</p></div><button class="pill big" data-close>${esc(t('common.ok'))}</button>`);
}
export function mount(root) {
  rootEl = root; screen = 'list'; MN.busy = false; list();
  root.onclick = e => {
    const T = s => e.target.closest(s);
    const a = T('[data-act]');
    if (a) {
      const k = a.dataset.act;
      if (k === 'open') return open();
      if (k === 'back') { screen = 'list'; return list(); }
      if (k === 'help') return help();
      if (k === 'start') return start();
      if (k === 'cash') return cash();
      if (k === 'again') { MN.game = null; MN.result = null; MN.last = null; MN.boom = null; return draw(); }
    }
    const m = T('[data-mode]'); if (m) { MN.mode = m.dataset.mode; hap('light'); return draw(); }
    const b = T('[data-bet]');
    if (b) { MN.bet = b.dataset.bet === 'max' ? Math.max(0, Math.min(S.me.balance, cfg().max)) : +b.dataset.bet; return draw(); }
    const tl = T('[data-tile]'); if (tl) return tap(+tl.dataset.tile);
  };
  root.oninput = e => {
    if (e.target.id === 'bet') {
      const v = e.target.value.replace(/\D/g, '').slice(0, 9); e.target.value = v; MN.bet = v;
      const s = rootEl.querySelector('#mstart'); const b = parseInt(v, 10);
      if (s) s.textContent = t('mines.start') + (b > 0 ? ' · ' + money(b) : '');
    }
  };
}
