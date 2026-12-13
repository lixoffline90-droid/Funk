// Shared app state. Views read S.me and call the helpers below.
import { num } from './i18n.js';
export const S = {
  me: null,
  demo: false,
  tab: 'home',
  settings: { theme: 'auto', lang: 'en', fx: 'full', fullscreen: false, favourites: [], pinned_badges: [] },
};
export function setBalance(n) {
  if (!S.me || n == null) return;
  S.me.balance = n;
  document.querySelectorAll('[data-bal]').forEach(e => { e.textContent = num(n); });
}
const KEY = 'wc_prefs';
export function loadLocal() {
  try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; }
}
export function saveLocal() {
  try {
    const { theme, lang, fx, fullscreen } = S.settings;
    localStorage.setItem(KEY, JSON.stringify({ theme, lang, fx, fullscreen }));
  } catch (e) { /* storage may be unavailable */ }
}
