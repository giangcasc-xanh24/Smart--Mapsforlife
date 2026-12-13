// Tài khoản + thương hiệu trên bản đồ React (Flask chèn file này vào trang "/").
// - Dùng chung đăng nhập với Sự kiện / Xanh24 Go! (khoá x24_go_token) và cổng CMS (x24_cms_token):
//   đã đăng nhập ở đâu thì bản đồ hiện tên người dùng, không còn nút "Đăng nhập".
// - Mở từ Xanh24 Go! / Sự kiện (?src=go) thì cả phiên duyệt hiện logo "Xanh24 Go!" thay logo Maps for Life.
(function () {
  const ls = k => { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  const ss = (k, v) => { try { if (v === undefined) return sessionStorage.getItem(k) || ''; sessionStorage.setItem(k, v); } catch (e) { return ''; } };
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const P = new URLSearchParams(location.search);
  if (P.get('src') === 'go') ss('x24_brand', 'go');
  const GO = ss('x24_brand') === 'go';
  const FROM_GO = GO;
  const TOKEN = ls('x24_go_token') || ls('x24_cms_token');
  let user = null, asked = false;
  const here = () => location.pathname + location.search;

  function loadUser() {
    if (!TOKEN || asked) return; asked = true;
    fetch('/api/cms/me', { headers: { Authorization: 'Bearer ' + TOKEN } })
      .then(r => r.ok ? r.json() : null).then(j => { if (j && j.user) { user = j.user; paint(true); } }).catch(() => {});
  }

  function paint(force) {
    const actions = document.querySelector('.topbar-right');
    if (!actions) return;
    let link = actions.querySelector('.top-bar-login');
    if (link && !force) return;
    if (!link) { link = document.createElement('a'); link.className = 'top-bar-login'; actions.append(link); }
    if (user) {
      const name = (user.full_name || user.username || '').trim().split(/\s+/).slice(-1)[0] || 'Tài khoản';
      link.href = FROM_GO ? '/events/' : '/dashboard/user';
      link.classList.add('is-user');
      link.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg><span>${esc(name)}</span>`;
      link.setAttribute('aria-label', 'Tài khoản ' + (user.full_name || user.username || ''));
    } else {
      link.href = FROM_GO ? '/events/?login=1&next=' + encodeURIComponent(here()) : '/cms/login';
      link.innerHTML = '<span class="lbl-full">Đăng nhập/ Đăng ký</span><span class="lbl-short">Đăng nhập</span>';
      link.setAttribute('aria-label', 'Đăng nhập hoặc đăng ký');
    }
  }

  function brand() {
    if (!GO) return;
    document.documentElement.classList.add('x24-go');
    const b = document.getElementById('brand');
    if (b && !b.dataset.go) {
      b.dataset.go = '1';
      b.setAttribute('aria-label', 'Xanh24 Go!');
      b.innerHTML = '<span class="go-logo">Xanh24 <i>Go!</i></span>';
      // Bấm logo: quay về trang Sự kiện của Xanh24 Go! thay vì về màn hình bản đồ mặc định.
      if (FROM_GO) b.addEventListener('click', ev => { ev.stopImmediatePropagation(); location.href = '/events/'; }, true);
    }
    document.querySelectorAll('img.idle-logo:not([data-go])').forEach(img => {
      img.dataset.go = '1';
      const s = document.createElement('span'); s.className = 'go-logo idle-go'; s.innerHTML = 'Xanh24 <i>Go!</i>';
      img.replaceWith(s);
    });
  }

  // Thanh tab chân trang chung (điện thoại) cho bản đồ web; màn hình kiosk không dùng.
  const KIOSK = P.get('mode') !== 'web' && (P.get('mode') === 'kiosk' || !!P.get('device') || !!ls('x24_device') || ls('x24_kiosk') === '1');
  if (!KIOSK && !window.X24Android && !document.querySelector('script[src="/js/x24-tabbar.js"]')) {
    const s = document.createElement('script'); s.src = '/js/x24-tabbar.js'; s.defer = true; document.head.appendChild(s);
  }

  function tick() { paint(false); brand(); loadUser(); }
  tick();
  const mo = new MutationObserver(tick);
  mo.observe(document.documentElement, { childList: true, subtree: true });
  window.addEventListener('pagehide', () => mo.disconnect());
})();
