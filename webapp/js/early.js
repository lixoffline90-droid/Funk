// Classic (non-module) script that runs first: starts the two API calls every launch needs
// while the ES modules are still downloading, and loads Google Fonts without blocking paint.
(function () {
  var tg = window.Telegram && window.Telegram.WebApp;
  var init = (tg && tg.initData) || '';
  var q = new URLSearchParams(location.search);
  window.__early = {};
  var sess = '';
  try { sess = localStorage.getItem('wc_session') || ''; } catch (e) {}
  var auth = init ? { 'X-Init-Data': init } : (sess && !q.get('bt') ? { 'X-Session': sess } : null);
  if (auth && q.get('demo') !== '1') {
    ['/api/me', '/api/home'].forEach(function (p) {
      var pr = fetch(p, { headers: Object.assign({ 'Content-Type': 'application/json' }, auth) })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, status: r.status, j: j }; }); });
      pr.catch(function () {});
      window.__early[p] = pr;
    });
  }
  var l = document.createElement('link');
  l.rel = 'stylesheet';
  l.href = 'https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;700;800&family=Noto+Sans+Devanagari:wght@400;700&family=Unbounded:wght@500;700&family=Playfair+Display:wght@600;800&family=Orbitron:wght@600;800&family=Fredoka:wght@500;700&display=swap';
  document.head.appendChild(l);
})();
