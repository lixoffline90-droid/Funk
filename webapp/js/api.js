// fetch wrapper. In demo mode every call is answered by mock.js.
const tg = window.Telegram && window.Telegram.WebApp;
const params = new URLSearchParams(location.search);
export const INIT = (tg && tg.initData) || '';
export const DEMO = params.get('demo') === '1' || !INIT;

export class ApiError extends Error {
  constructor(message, code, status, extra) {
    super(message); this.code = code || 'error'; this.status = status || 0; this.extra = extra || {};
  }
}
export async function api(path, body) {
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
      headers: { 'X-Init-Data': INIT, 'Content-Type': 'application/json' },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (e) { throw new ApiError('Network error', 'network', 0); }
  let j = {};
  try { j = await r.json(); } catch (e) { /* non JSON body */ }
  if (!r.ok) throw new ApiError(j.error || ('Error ' + r.status), j.code || (r.status === 429 ? 'rate_limited' : 'error'), r.status, j);
  return j;
}
