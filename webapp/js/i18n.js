// Tiny i18n: t(key, {n}) with English fallback; numbers via Intl.
export const LANGS = [
  { code: 'en', name: 'English', flag: '🇬🇧', locale: 'en-US' },
  { code: 'hi', name: 'हिन्दी', flag: '🇮🇳', locale: 'hi-IN' },
  { code: 'uz', name: 'Oʻzbekcha', flag: '🇺🇿', locale: 'uz-UZ' },
  { code: 'ru', name: 'Русский', flag: '🇷🇺', locale: 'ru-RU' },
  { code: 'es', name: 'Español', flag: '🇪🇸', locale: 'es-ES' },
  { code: 'id', name: 'Bahasa Indonesia', flag: '🇮🇩', locale: 'id-ID' },
  { code: 'tr', name: 'Türkçe', flag: '🇹🇷', locale: 'tr-TR' },
];
let dict = {}, fallback = null, cur = 'en', locale = 'en-US';
export const missing = new Set();

export function pickLang(code) {
  const c = String(code || '').toLowerCase().split('-')[0];
  return LANGS.some(l => l.code === c) ? c : null;
}
export async function loadLang(code) {
  code = pickLang(code) || 'en';
  const [fb, d] = await Promise.all([
    fallback ? fallback : import('../lang/en.js').then(m => m.default),
    code === 'en' ? null : import(`../lang/${code}.js`).then(m => m.default),
  ]);
  fallback = fb;
  dict = d || fb;
  cur = code;
  locale = LANGS.find(l => l.code === code).locale;
  document.documentElement.lang = code;
  return code;
}
export const lang = () => cur;
export function has(key) { return key in dict || (fallback && key in fallback); }
export function t(key, vars) {
  let s = dict[key];
  if (s == null) s = fallback && fallback[key];
  if (s == null) { missing.add(key); return key; }
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m));
  return s;
}
export const num = n => new Intl.NumberFormat(locale).format(Math.round(Number(n) || 0));
export function ago(ts) {
  const d = Math.round(ts - Date.now() / 1000);
  const rtf = new Intl.RelativeTimeFormat(locale, { numeric: 'auto', style: 'short' });
  const a = Math.abs(d);
  if (a < 60) return rtf.format(Math.round(d), 'second');
  if (a < 3600) return rtf.format(Math.round(d / 60), 'minute');
  if (a < 86400) return rtf.format(Math.round(d / 3600), 'hour');
  return rtf.format(Math.round(d / 86400), 'day');
}
export function dateStr(ts) {
  return ts ? new Intl.DateTimeFormat(locale, { dateStyle: 'medium' }).format(new Date(ts * 1000)) : '—';
}
