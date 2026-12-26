/* Xanh24 - Maps for Life — Service Worker (bộ nhớ đệm ngoại tuyến cho kiosk & web)
 * - Trang HTML và JS/CSS của trang: hỏi máy chủ trước để HTML và JS luôn cùng phiên bản; mạng chậm/mất → bản đã lưu.
 * - Thư viện, ảnh, tệp có mã băm (/vendor, /assets): dùng bản đã lưu ngay, cập nhật ngầm ở nền.
 * - Dữ liệu công khai (/api/public/*): ưu tiên máy chủ (dữ liệu mới nhất), mất mạng → dùng bản đã lưu.
 * - Bản đồ nền (vector/raster tiles, font, sprite): lưu tối đa ~6000 ô, dùng lại khi mạng chậm/mất.
 * - Ảnh tải lên (/uploads): lưu lâu dài.
 * Không lưu: trang & API quản trị, các lệnh POST.
 */
const VERSION = 'x24-react-1.0.17';  // 1.0.2: "/" là trang chủ mới, bản đồ ở /ban-do
const SHELL = `${VERSION}-shell`, DATA = `${VERSION}-data`, TILES = 'x24-tiles-v1', MEDIA = 'x24-media-v1';
const SHELL_FILES = ['/ban-do', '/vendor/maplibre-gl.js', '/vendor/maplibre-gl.css',
  '/assets/logo.png', '/assets/favicon.png', '/manifest.webmanifest'];
const TILE_HOSTS = /(^|\.)(openfreemap\.org|tile\.openstreetmap\.org|arcgisonline\.com|basemaps\.cartocdn\.com|fonts\.gstatic\.com|fonts\.googleapis\.com)$/;
const MAX_TILES = 6000, MAX_MEDIA = 800;

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(SHELL).then(c => Promise.all(SHELL_FILES.map(u => c.add(new Request(u, { cache: 'reload' })).catch(() => { })))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith('x24-') && ![SHELL, DATA, TILES, MEDIA].includes(k)).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

const timeout = (ms) => new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms));
async function trim(name, max) {
  const c = await caches.open(name); const keys = await c.keys();
  for (let i = 0; i < keys.length - max; i++) await c.delete(keys[i]);
}
async function networkFirst(req, cacheName, ms) {
  const c = await caches.open(cacheName);
  const net = fetch(req).then(res => { if (res && res.ok) c.put(req, res.clone()).catch(() => { }); return res; });
  try {
    return await Promise.race([net, timeout(ms)]);
  } catch (e) {
    const hit = await c.match(req, { ignoreVary: true });
    if (hit) { net.catch(() => { }); return hit; }
    return net;   // chưa có bản lưu: chờ tiếp máy chủ (vừa thức dậy có thể > 6 giây), không báo lỗi sớm
  }
}
/* Mất mạng và trang này chưa từng lưu: báo đúng là mất mạng rồi tự mở lại, không hiện nhầm trang bản đồ */
const OFFLINE = `<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Xanh24 Go!</title>
<body style="margin:0;min-height:100vh;display:grid;place-items:center;text-align:center;font:500 17px/1.5 system-ui,sans-serif;color:#111827"><div style="padding:24px"><p>Máy đang mất mạng hoặc mạng quá yếu.<br>Trang sẽ tự mở lại khi có mạng.</p>
<button onclick="location.reload()" style="border:0;border-radius:999px;background:#008B3E;color:#fff;font:700 16px system-ui;padding:12px 24px">Thử lại</button></div>
<script>addEventListener('online',()=>location.reload());setInterval(()=>{fetch('/api/health',{cache:'no-store'}).then(r=>{if(r.ok)location.reload()}).catch(()=>{})},15000)</script></body></html>`;
async function offlinePage(url) {
  // "/" có tham số (?mode=kiosk, ?poi=…) và /ban-do là ứng dụng bản đồ; "/" và /home là trang chủ
  const map = url.pathname === '/ban-do' || (url.pathname === '/' && /[?&](mode|poi|pt|device|dir)=/.test(url.search));
  const hit = await caches.match(map ? '/ban-do' : url.origin + url.pathname, { ignoreVary: true });
  return hit || new Response(OFFLINE, { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
}
async function staleWhileRevalidate(req, cacheName, ev) {
  const c = await caches.open(cacheName);
  const hit = await c.match(req, { ignoreVary: true });
  const net = fetch(req).then(res => { if (res && (res.ok || res.type === 'opaque')) c.put(req, res.clone()); return res; }).catch(() => null);
  if (hit) { ev.waitUntil(net); return hit; }
  return (await net) || Response.error();
}
let tileCount = 0;
async function cacheFirst(req, cacheName, max) {
  const c = await caches.open(cacheName);
  const hit = await c.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res && (res.ok || res.type === 'opaque')) { c.put(req, res.clone()); if (++tileCount % 200 === 0) trim(cacheName, max); }
  return res;
}

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  const same = url.origin === self.location.origin;
  if (same) {
    const p = url.pathname;
    if (p.startsWith('/admin') || p.startsWith('/cms') || p.startsWith('/hrm') || p.startsWith('/dashboard') || p.startsWith('/api/admin') || p.startsWith('/api/auth') || p === '/sw.js') return;
    if (req.mode === 'navigate') { e.respondWith(networkFirst(req, SHELL, 5000).catch(() => offlinePage(url))); return; }
    if (p.startsWith('/api/public/')) {
      if (p.startsWith('/api/public/version') || p.startsWith('/api/public/care')) return; // luôn hỏi máy chủ; tin nhắn riêng và số tin chưa đọc không lưu trên máy
      e.respondWith(networkFirst(req, DATA, p.startsWith('/api/public/route') || p.startsWith('/api/public/reverse') ? 12000 : 6000));
      return;
    }
    if (p.startsWith('/api/') || p.startsWith('/media/')) return; // /media/ chuyển hướng sang link ký có hạn, không lưu
    if (p.startsWith('/vendor/mai-nghe/')) return; // bộ nghe "Mai ơi" 22 MB: js/mai-wake.js tự giữ một bản
    if (p.startsWith('/vendor/x24-ai/')) return; // phần nhận giọng, tìm khuôn mặt 11 MB: js/x24-ai.js tự giữ một bản
    if (/\.(mp4|webm)$/.test(p)) return; // video: để trình duyệt tự tải theo đoạn (Range), không giữ bản cũ
    if (p.startsWith('/uploads/')) { e.respondWith(cacheFirst(req, MEDIA, MAX_MEDIA)); return; }
    // JS/CSS không có mã băm trong tên: bản cũ đi với HTML mới là lỗi nút, lỗi trang sau mỗi lần cập nhật
    if (/\.(js|css)$/.test(p) && !/^\/(vendor|assets)\//.test(p)) { e.respondWith(networkFirst(req, SHELL, 3000)); return; }
    e.respondWith(staleWhileRevalidate(req, SHELL, e));
    return;
  }
  if (TILE_HOSTS.test(url.hostname)) {
    // style.json / TileJSON thay đổi theo phiên bản dữ liệu → ưu tiên mạng; ô bản đồ, font, sprite → lưu lâu dài
    if (/\.json$|\/styles\/|\/planet$|\/planet\/?$/.test(url.pathname) && !/\/fonts\//.test(url.pathname)) e.respondWith(networkFirst(req, TILES, 6000));
    else e.respondWith(cacheFirst(req, TILES, MAX_TILES));
  }
});

self.addEventListener('message', (e) => {
  if (e.data === 'x24:clear-data') e.waitUntil(caches.delete(DATA));
});

/* Thông báo đẩy (server/x24_push.py): có tin nhắn, lời mời, tin của người thân. Luôn hiện thông báo (Safari thu quyền nếu nhận mà không hiện);
   trang đang mở thì thông báo không kêu, trang tự báo (js/x24-notify.js) và tự gỡ nếu đang ở đúng cuộc trò chuyện đó. */
const topPages = () => self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(cs => cs.filter(c => c.frameType !== 'nested'));
/* Cuộc gọi đến mà trang đang mở: trang có tự đổ chuông được không? Trang vừa mở, khách chưa chạm vào thì trình duyệt không cho kêu, nên thông báo phải kêu thay. */
const pageRings = (cs) => Promise.race([new Promise(res => setTimeout(() => res(false), 500)), ...cs.map(c => new Promise(res => { const ch = new MessageChannel(); ch.port1.onmessage = (m) => { if (m.data === true) res(true); }; c.postMessage({ x24: 'loud?' }, [ch.port2]); }))]);
self.addEventListener('push', (e) => {
  let d = {}; try { d = e.data.json(); } catch (x) { }
  e.waitUntil((async () => {
    const pages = await topPages(), open = pages.filter(c => c.visibilityState === 'visible');
    const seen = !d.test && open.length > 0 && (!d.call || await pageRings(open));
    await self.registration.showNotification(d.t || 'Xanh24 Go!', {
      body: d.b || 'Bạn có tin mới.', icon: '/assets/icon-192.png', badge: '/assets/icon-badge.png', lang: 'vi', tag: d.g || 'x24', renotify: !seen,
      silent: seen, vibrate: seen ? undefined : d.hot ? [300, 120, 300, 120, 300] : [160, 80, 160], requireInteraction: !!d.hot, data: { u: d.u || '/guest/?tab=kn', room: d.room || 0, call: d.call || 0, dk: d.dk || '' },
      ...(d.call ? { vibrate: seen ? undefined : [600, 250, 600, 250, 600, 250, 600], actions: [{ action: 'answer', title: 'Nghe' }, { action: 'decline', title: 'Từ chối' }] } : {}), ...(d.stop ? { silent: true, renotify: false, vibrate: undefined } : {}),
    });
    if (d.stop) (await self.registration.getNotifications({ tag: d.g })).forEach(n => n.close());  // đã nghe hoặc đã từ chối: gỡ chuông trên các máy khác
    if (!seen && !d.call && !d.stop && self.navigator.setAppBadge) self.navigator.setAppBadge().catch(() => { });
    pages.forEach(c => c.postMessage({ x24: 'push', d }));
    if (d.call) await self.registration.pushManager.getSubscription().then(s => s && fetch('/api/public/care/push/got', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ endpoint: s.endpoint, call: d.call, loud: !seen }) })).catch(() => { });
  })());
});
self.addEventListener('notificationclick', (e) => {
  const d = { ...e.notification.data }, url = new URL(d.u || '/guest/?tab=kn', self.location.origin);
  e.notification.close();
  if (d.call && e.action === 'decline') { e.waitUntil(fetch(`/api/public/care/call/${+d.call}/end`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dk: d.dk }) }).catch(() => { })); return; }
  if (d.call && e.action === 'answer') { d.ans = 1; url.searchParams.set('ans', '1'); }
  if (url.origin !== self.location.origin) return;
  e.waitUntil((async () => {
    const pages = await topPages(), c = pages.find(x => x.focused) || pages.find(x => x.visibilityState === 'visible') || pages[0];
    if (!c) return self.clients.openWindow(url.href);
    await c.focus().catch(() => { });
    const ok = await new Promise(res => { const ch = new MessageChannel(); ch.port1.onmessage = () => res(true); setTimeout(() => res(false), 1200); c.postMessage({ x24: 'open', d }, [ch.port2]); });
    if (!ok) await c.navigate(url.href).catch(() => self.clients.openWindow(url.href));  // trang đang mở là bản cũ hoặc đang ngủ
  })());
});
