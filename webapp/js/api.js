// fetch wrapper. In demo mode every call is answered by mock.js.
const tg = window.Telegram && window.Telegram.WebApp;
const params = new URLSearchParams(location.search);
export const INIT = (tg && tg.initData) || '';
const SKEY = 'wc_session';
let session = '';
try { session = localStorage.getItem(SKEY) || ''; } catch (e) { /* storage blocked */ }
// browser mode = opened outside Telegram with a one-time link (?bt=) or a saved session
export const BROWSER = !INIT && !!(params.get('bt') || session);
export const DEMO = params.get('demo') === '1' || (!INIT && !BROWSER);
const authHeaders = () => (INIT ? { 'X-Init-Data': INIT } : session ? { 'X-Session': session } : {});
export async function ensureSession() {
  const bt = params.get('bt');
  if (!bt || INIT || DEMO) return;
  try {
    const r = await fetch('/api/auth/browser', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token: bt }) });
    const j = await r.json().catch(() => ({}));
    if (r.ok && j.session) { session = j.session; try { localStorage.setItem(SKEY, session); } catch (e) { /* ignore */ } }
    else session = '';
  } catch (e) { /* offline: the next call will report it */ }
  params.delete('bt');
  const q = params.toString();
  history.replaceState(null, '', location.pathname + (q ? '?' + q : '') + location.hash);
}

export const bust = { t: 0 };           // bumped on every write so cached views refresh
export async function rawGet(path) {
  if (DEMO) return null;
  try { const r = await fetch(path, { headers: authHeaders() }); return r.ok ? r : null; } catch (e) { return null; }
}
export class ApiError extends Error {
  constructor(message, code, status, extra) {
    super(message); this.code = code || 'error'; this.status = status || 0; this.extra = extra || {};
  }
}
export async function api(path, body) {
  if (body !== undefined) bust.t = Date.now();
  if (DEMO) {
    const m = await import('./mock.js');
    return m.handle(path, body);
  }
  const early = body === undefined && window.__early && window.__early[path];
  if (early) {                                   // answer already in flight (started by early.js)
    delete window.__early[path];
    try {
      const e = await early;
      if (e.ok) return e.j;
      throw new ApiError(e.j.error || ('Error ' + e.status), e.j.code || (e.status === 429 ? 'rate_limited' : 'error'), e.status, e.j);
    } catch (err) { if (err instanceof ApiError) throw err; /* network hiccup: fall through to a normal fetch */ }
  }
  let r;
  try {
    r = await fetch(path, {
      method: body !== undefined ? 'POST' : 'GET',
      headers: { ...authHeaders(), 'Content-Type': 'application/json' },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (e) { throw new ApiError('Network error', 'network', 0); }
  let j = {};
  try { j = await r.json(); } catch (e) { /* non JSON body */ }
  if (!r.ok) throw new ApiError(j.error || ('Error ' + r.status), j.code || (r.status === 429 ? 'rate_limited' : 'error'), r.status, j);
  return j;
}
