/* Màn hình gọi thoại, gọi video giữa người thân, bạn bè. Tệp độc lập: không cần tệp nào khác, chạy được trong WebView của app.
 *   X24Call.start(uid, video, tên)     gọi đi (gọi trong lúc khách bấm nút hoặc vừa nhờ Mai)
 *   X24Call.ring(id, {answer, tell})   có cuộc gọi đến: đổ chuông, hiện Nghe / Từ chối. answer: nghe luôn; tell: báo nếu cuộc gọi đã hết
 *   X24Call.busy()                     đang có cuộc gọi trên trang này
 *   sự kiện "x24call" ở window, detail.on: bắt đầu / hết dùng micro (Mai ngừng nghe, ngừng đọc, dừng nhạc)
 * Mã đăng nhập: window.X24_TOKEN, hoặc X24Auth, hoặc x24_go_token / x24_cms_token trên máy. Máy chủ: server/mai_call.py, tài liệu docs/GOI_THOAI_VIDEO.md.
 * Tiếng và hình đi thẳng giữa hai máy (WebRTC, mã hoá); máy chủ chỉ chuyển lời chào nối máy.
 */
(function () {
  'use strict';
  if (window.X24Call) return;
  const API = '/api/public/care/call', wait = ms => new Promise(r => setTimeout(r, ms));
  const ls = k => { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  const token = () => window.X24_TOKEN || (window.X24Auth ? window.X24Auth.token() : ls('x24_go_token') || ls('x24_cms_token'));
  let C = null, box = null, AC = null, tone = 0, shut = 0;

  function http(path, body, keep) {
    const h = { 'Content-Type': 'application/json' }, t = token(); if (t) h.Authorization = 'Bearer ' + t;
    return fetch(API + path, { method: body ? 'POST' : 'GET', headers: h, cache: 'no-store', body: body ? JSON.stringify(body) : undefined, keepalive: !!keep })
      .then(r => r.json().catch(() => ({})).then(j => { if (!r.ok) throw Object.assign(new Error(j.error || 'Có lỗi, thử lại nhé.'), { status: r.status }); return j; }));
  }

  /* ---------- màn hình ---------- */
  const I = {
    phone: '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/>',
    end: '<path d="M3.5 15.2c-1-1-1.2-2.4-.4-3.5 4.3-5 13.5-5 17.8 0 .8 1.1.6 2.5-.4 3.5l-.5.5-4-1.6-.4-2.7a11.5 11.5 0 0 0-7.2 0l-.4 2.7-4 1.6z"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    micx: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M4 4l16 16"/>',
    cam: '<rect x="3" y="6" width="12" height="12" rx="2"/><path d="m15 10 6-3v10l-6-3"/>',
    camx: '<rect x="3" y="6" width="12" height="12" rx="2"/><path d="m15 10 6-3v10l-6-3M3 3l18 18"/>',
    flip: '<path d="M4 12a8 8 0 0 1 14-5.3L20 9M20 4v5h-5M20 12a8 8 0 0 1-14 5.3L4 15M4 20v-5h5"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
  };
  const css = `#x24call{outline:0;position:fixed;inset:0;z-index:2147483600;background:#0B203A;color:#fff;font:400 18px/1.45 "Be Vietnam Pro",system-ui,sans-serif;display:flex;flex-direction:column;overflow:hidden;-webkit-user-select:none;user-select:none}
#x24call *{box-sizing:border-box}#x24call video.far{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;background:#0B203A}#x24call.wide video.far{object-fit:contain}
#x24call video.me{position:absolute;right:14px;top:calc(env(safe-area-inset-top) + 14px);width:27vw;max-width:150px;aspect-ratio:3/4;object-fit:cover;border-radius:16px;border:2px solid rgba(255,255,255,.85);background:#13304f;z-index:2}#x24call video.me.mir{transform:scaleX(-1)}
#x24call [hidden]{display:none!important}
#x24call .hd{position:relative;z-index:1;flex:1;min-height:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:calc(env(safe-area-inset-top) + 24px) 24px 12px}
#x24call .av{width:128px;height:128px;border-radius:50%;background:#008B3E;display:grid;place-items:center;font-size:56px;font-weight:700;margin-bottom:22px}
#x24call b{font-size:30px;line-height:1.25;font-weight:700;overflow-wrap:anywhere}#x24call .st{font-size:20px;margin-top:8px;max-width:30em}
#x24call.live .hd{flex:none;align-items:flex-start;text-align:left;padding:calc(env(safe-area-inset-top) + 16px) calc(27vw + 32px) 40px 20px;background:linear-gradient(rgba(6,18,34,.78),transparent)}#x24call.live .av{display:none}#x24call.live b{font-size:22px}#x24call.live .st{font-size:18px;margin-top:2px;font-variant-numeric:tabular-nums}
#x24call .sp{display:none}#x24call.live .sp{display:block;flex:1}
#x24call .bt{position:relative;z-index:1;display:flex;justify-content:center;align-items:flex-start;gap:clamp(8px,4vw,28px);padding:22px 12px calc(env(safe-area-inset-bottom) + 28px)}#x24call.live .bt{background:linear-gradient(transparent,rgba(6,18,34,.82) 40%)}
#x24call button{all:unset;box-sizing:border-box;cursor:pointer;width:84px;text-align:center;font-size:16px;line-height:1.3;font-weight:600;-webkit-tap-highlight-color:transparent}
#x24call button i{display:grid;place-items:center;width:68px;height:68px;margin:0 auto 8px;border-radius:50%;background:rgba(255,255,255,.2)}#x24call button svg{width:32px;height:32px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
#x24call button.off i{background:#fff;color:#0B203A}#x24call button.red i{background:#D92D20}#x24call button.grn i{background:#008B3E}#x24call button:focus-visible i{outline:4px solid #fff;outline-offset:3px}#x24call button:disabled{opacity:.55}
#x24call.in .bt{gap:clamp(20px,14vw,110px)}#x24call.in button,#x24call.done button{width:110px;font-size:19px}#x24call.in button i{width:88px;height:88px}#x24call.in button svg{width:40px;height:40px}#x24call.in .grn i{animation:x24cl 1.2s ease-in-out infinite}
@keyframes x24cl{50%{box-shadow:0 0 0 16px rgba(0,139,62,.35)}}@media(max-height:480px){#x24call .av{display:none}#x24call .hd{padding-top:12px}}@media(prefers-reduced-motion:reduce){#x24call.in .grn i{animation:none}}`;
  function draw() {
    if (box) return;
    if (!document.getElementById('x24callcss')) { const s = document.createElement('style'); s.id = 'x24callcss'; s.textContent = css; document.head.appendChild(s); }
    box = document.createElement('div'); box.id = 'x24call'; box.tabIndex = -1; box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true');
    box.innerHTML = '<video class="far" autoplay playsinline muted hidden></video><audio autoplay></audio><video class="me mir" autoplay playsinline muted hidden></video><div class="hd"><div class="av" aria-hidden="true"></div><b></b><div class="st" role="status"></div></div><div class="sp"></div><div class="bt"></div>';
    box.onclick = ev => { const b = ev.target.closest('button'), el = box && box.querySelector('audio'); if (el && el.srcObject && el.paused) el.play().catch(() => {}); if (b && C) act(b.dataset.k, b); };
    document.body.appendChild(box);
  }
  const el = s => box && box.querySelector(s);
  function name(n) { el('b').textContent = n; el('.av').textContent = (n.trim().split(/\s+/).pop() || '?')[0].toUpperCase(); box.setAttribute('aria-label', 'Cuộc gọi với ' + n); }
  const say = t => { const e = el('.st'); if (e && e.textContent !== t) e.textContent = t; };
  const btn = (k, icon, label, cls) => `<button type="button" data-k="${k}" class="${cls || ''}"><i><svg viewBox="0 0 24 24" aria-hidden="true">${I[icon]}</svg></i>${label}</button>`;
  function paint() {
    if (!box || !C) return;
    const c = C, far = c.up && c.far.cam;
    box.className = c.stage === 'in' ? 'in' : c.stage === 'done' ? 'done' : far ? 'live' : '';
    el('video.far').hidden = !far || c.stage === 'done'; el('video.me').hidden = !c.cam || c.stage === 'done' || c.stage === 'in';
    el('video.me').classList.toggle('mir', c.face === 'user');
    const h = c.stage === 'in' ? btn('no', 'end', 'Từ chối', 'red') + btn('yes', c.video ? 'cam' : 'phone', 'Nghe', 'grn')
      : c.stage === 'done' ? (c.again ? btn('again', c.video ? 'cam' : 'phone', 'Gọi lại', 'grn') : '') + btn('x', 'x', 'Đóng')
      : btn('mic', c.mute ? 'micx' : 'mic', c.mute ? 'Bật tiếng' : 'Tắt tiếng', c.mute ? 'off' : '') + btn('cam', c.cam ? 'cam' : 'camx', c.cam ? 'Tắt camera' : 'Bật camera', c.cam ? '' : 'off') + (c.cam ? btn('flip', 'flip', 'Đổi camera') : '') + btn('end', 'end', 'Kết thúc', 'red');
    const bt = el('.bt'); if (bt.dataset.h !== h) { const f = bt.contains(document.activeElement) && document.activeElement.dataset.k; bt.innerHTML = h; bt.dataset.h = h; const t = (f && bt.querySelector(`[data-k=${f}]`)) || null; if (t) t.focus({ preventScroll: true }); }
  }
  function act(k, b) {
    const c = C;
    if (k === 'yes') return answer(c);
    if (k === 'no') { http(`/${c.id}/end`, {}).catch(() => {}); return bye(c); }
    if (k === 'x') return bye(c);
    if (k === 'again') { const u = c.peer, v = c.video, n = c.name; bye(c); return start(u, v, n); }
    if (k === 'end') return hang(c);
    if (k === 'mic') { c.mute = !c.mute; c.local.getAudioTracks().forEach(t => { t.enabled = !c.mute; }); tell(c); return paint(); }
    if (k === 'cam' || k === 'flip') { if (b) b.disabled = true; return camera(c, k === 'flip' ? true : !c.cam, k === 'flip').catch(e => { if (C === c) say(e.message); }).then(() => { if (b) b.disabled = false; if (C === c) paint(); }); }
  }

  /* ---------- chuông ---------- */
  function wake() { try { AC = AC || new (window.AudioContext || window.webkitAudioContext)(); if (AC.state === 'suspended') AC.resume().catch(() => {}); } catch (e) {} }
  function beep(f, at, len, vol) {
    if (!AC || AC.state !== 'running') return;
    const o = AC.createOscillator(), g = AC.createGain(), t = AC.currentTime + at;
    o.frequency.value = f; g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(vol, t + .02); g.gain.setValueAtTime(vol, t + len - .05); g.gain.exponentialRampToValueAtTime(.0001, t + len);
    o.connect(g); g.connect(AC.destination); o.start(t); o.stop(t + len);
  }
  /* trang vừa mở, khách chưa chạm: trình duyệt không cho trang kêu, nên nhờ thông báo của máy kêu và rung thay */
  const loud = () => !!AC && AC.state === 'running';
  function helper(c) {
    if (loud() || !window.Notification || Notification.permission !== 'granted' || !navigator.serviceWorker) return;
    navigator.serviceWorker.getRegistration('/').then(r => { if (r && C === c && c.stage === 'in' && !loud()) return r.showNotification(c.name, { body: (c.video ? 'Đang gọi video cho bạn' : 'Đang gọi cho bạn') + '. Chạm để nghe máy.', icon: '/assets/icon-192.png', badge: '/assets/icon-badge.png', lang: 'vi', tag: 'call-' + c.id, renotify: true, requireInteraction: true, vibrate: [600, 250, 600, 250, 600], data: { u: '/guest/?tab=kn&call=' + c.id, call: c.id } }); }).catch(() => {});
  }
  document.addEventListener('pointerdown', () => { if (C && C.stage === 'in') { wake(); setTimeout(() => { if (C) status(C); }, 200); } }, { capture: true, passive: true });
  const hushes = () => { clearInterval(tone); tone = 0; try { if (navigator.vibrate && active()) navigator.vibrate(0); } catch (e) {} };
  const active = () => !navigator.userActivation || navigator.userActivation.hasBeenActive;
  function sound(kind) {  /* in: chuông gọi đến; out: tiếng "tút" chờ máy */
    hushes(); wake();
    const go = kind === 'in' ? () => { [[784, 0], [988, .2], [1175, .4], [988, .6], [784, .9], [988, 1.1], [1175, 1.3]].forEach(n => beep(n[0], n[1], .22, .3)); try { if (navigator.vibrate && active()) navigator.vibrate([500, 200, 500]); } catch (e) {} } : () => beep(425, 0, 1, .08);
    setTimeout(() => { if (tone) go(); }, 150); tone = setInterval(go, kind === 'in' ? 2400 : 4000);
  }

  /* ---------- micro, camera ---------- */
  const AUD = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
  const VID = f => ({ facingMode: f, width: { ideal: 960 }, height: { ideal: 720 }, frameRate: { ideal: 24, max: 30 } });
  function gum(k) { return navigator.mediaDevices && navigator.mediaDevices.getUserMedia ? navigator.mediaDevices.getUserMedia(k) : Promise.reject(new Error('no')); }
  function why(e, what) {
    const n = e && e.name;
    return new Error(n === 'NotAllowedError' || n === 'SecurityError' ? `Máy đang chặn ${what}. Bấm vào biểu tượng bên trái địa chỉ trang (hoặc cài đặt ứng dụng), cho phép ${what} rồi gọi lại nhé.`
      : n === 'NotFoundError' || n === 'OverconstrainedError' ? `Máy này không có ${what}.` : n === 'NotReadableError' ? `Ứng dụng khác đang dùng ${what}. Đóng ứng dụng đó rồi thử lại nhé.` : `Không mở được ${what} trên trình duyệt này.`);
  }
  async function media(c, video) {
    let s = null;
    if (video) s = await gum({ audio: AUD, video: VID('user') }).catch(() => null);  // không có hoặc không cho dùng camera: vẫn gọi bằng tiếng
    if (!s) s = await gum({ audio: AUD }).catch(e => { throw why(e, 'micro'); });
    if (C !== c) { s.getTracks().forEach(t => t.stop()); return; }
    c.local = s; c.cam = !!s.getVideoTracks().length; c.face = 'user'; mine(c);
  }
  function mine(c) { const v = el('video.me'), t = c.local.getVideoTracks(); v.srcObject = t.length ? new MediaStream(t) : null; if (t.length) v.play().catch(() => {}); }
  async function camera(c, on, flip) {
    const old = c.local.getVideoTracks()[0], face = flip ? (c.face === 'user' ? 'environment' : 'user') : c.face;
    if (old) { old.stop(); c.local.removeTrack(old); }  // máy Android không mở hai camera cùng lúc
    let t = null, err = null;
    if (on) {
      const s = await gum({ video: VID(face) }).catch(e => { err = why(e, 'camera'); return null; }); t = s && s.getVideoTracks()[0];
      if (C !== c || c.stage === 'done') { if (t) t.stop(); return; }
      if (t) { c.local.addTrack(t); c.face = (t.getSettings && t.getSettings().facingMode) || face; }
    }
    c.cam = !!t; if (c.vs) await c.vs.replaceTrack(t).catch(() => {});
    mine(c); tell(c); if (err) throw err;
  }
  const tell = c => { if (c.dc && c.dc.readyState === 'open') c.dc.send(JSON.stringify({ cam: c.cam, mic: !c.mute })); };

  /* ---------- nối máy ---------- */
  function peer(c, ice) {
    const pc = c.pc = new RTCPeerConnection({ iceServers: ice, bundlePolicy: 'max-bundle' }); c.out = []; c.far = { cam: c.video, mic: true }; c.remote = new MediaStream();
    c.dc = pc.createDataChannel('x24', { negotiated: true, id: 0 });
    c.dc.onopen = () => tell(c);
    c.dc.onmessage = e => { let d = {}; try { d = JSON.parse(e.data); } catch (x) {} if (d.bye) return over(c, 'done'); c.far = { cam: !!d.cam, mic: !!d.mic }; status(c); paint(); };
    pc.onicecandidate = e => { if (e.candidate) push(c, 'ice', e.candidate.toJSON()); };
    pc.ontrack = e => {
      const one = new MediaStream([e.track]);
      if (e.track.kind === 'audio') { const a = el('audio'); a.srcObject = one; a.play().catch(() => { c.mutedByBrowser = true; status(c); a.onplaying = () => { c.mutedByBrowser = false; status(c); }; }); }
      else { const v = el('video.far'); v.srcObject = one; v.onresize = () => { if (box) box.classList.toggle('wide', innerWidth > innerHeight && v.videoHeight > v.videoWidth); }; v.play().catch(() => {}); }
    };
    pc.onconnectionstatechange = () => {
      const s = pc.connectionState; if (C !== c || c.stage === 'done') return;
      if (s === 'connected') { clearTimeout(c.lost); c.lost = 0; c.up = true; c.tries = 0; if (!c.t0) { c.t0 = Date.now(); c.clock = setInterval(() => status(c), 1000); } hushes(); }
      else if (s === 'failed' || s === 'disconnected') { lose(c); clearTimeout(c.rt); c.rt = setTimeout(() => { if (C === c && pc.connectionState !== 'connected') again(c); }, s === 'failed' ? 0 : 3500); }
      status(c); paint();
    };
  }
  /* mất nối quá 30 giây (hoặc chưa nối được trong 30 giây sau khi nghe máy) thì thôi */
  function lose(c) { if (!c.lost) c.lost = setTimeout(() => { if (C === c && c.pc.connectionState !== 'connected') over(c, 'failed'); }, 30000); }
  function again(c) { if ((c.tries = (c.tries || 0) + 1) > 6) return; if (c.dir === 'out') offer(c, true).catch(() => {}); else push(c, 'restart', {}); }
  async function offer(c, restart) { await c.pc.setLocalDescription(await c.pc.createOffer(restart ? { iceRestart: true } : {})); push(c, 'offer', { sdp: c.pc.localDescription.sdp }, true); }
  /* gom vài lời chào rồi gửi một lượt, giữ đúng thứ tự, mạng rớt thì gửi lại */
  function push(c, kind, data, first) { if (first) { const i = c.out.findIndex(x => x.kind === 'ice'); c.out.splice(i < 0 ? c.out.length : i, 0, { kind, data }); } else c.out.push({ kind, data }); if (!c.ft) c.ft = setTimeout(() => flush(c), 250); }
  async function flush(c) {
    if (!c.id || !c.k || c.sending || c.stage === 'done') { c.ft = 0; return; }
    c.sending = true; const items = c.out.splice(0, 40);
    if (items.length) await http(`/${c.id}/sig`, { k: c.k, items }).catch(e => { if (!e.status || e.status >= 500) c.out = items.concat(c.out); });
    c.sending = false; c.ft = c.out.length ? setTimeout(() => flush(c), 600) : 0;
  }
  async function hear(c, s) {
    const pc = c.pc;
    if (s.kind === 'offer') {
      await pc.setRemoteDescription({ type: 'offer', sdp: s.data.sdp });
      for (const t of pc.getTransceivers()) { const k = t.receiver.track.kind; t.direction = 'sendrecv'; if (k === 'video') c.vs = t.sender; await t.sender.replaceTrack(c.local.getTracks().find(x => x.kind === k) || null); }
      await pc.setLocalDescription(await pc.createAnswer()); push(c, 'answer', { sdp: pc.localDescription.sdp }, true);
    } else if (s.kind === 'answer') { if (pc.signalingState === 'have-local-offer') await pc.setRemoteDescription({ type: 'answer', sdp: s.data.sdp }); }
    else if (s.kind === 'ice') await pc.addIceCandidate(s.data);
    else if (s.kind === 'restart' && c.dir === 'out') again(c);
  }
  async function loop(c) {
    let miss = 0;
    while (C === c && c.stage !== 'done') {
      try {
        const j = await http(`/${c.id}?after=${c.after || 0}${c.k ? '&k=' + encodeURIComponent(c.k) : ''}`); miss = 0;
        if (C !== c || c.stage === 'done') return;
        if (j.status === 'ended') return over(c, j.reason);
        if (c.stage === 'in') { if (j.status === 'active' && !c.answering) return over(c, 'other'); }
        else {
          if (j.status === 'active' && !c.on) { c.on = true; if (c.dir === 'out') hushes(); lose(c); status(c); }
          for (const s of j.sig) { c.after = s.id; await hear(c, s).catch(e => console.warn('x24call', s.kind, e.message)); }
        }
      } catch (e) { if (e.status === 404 || e.status === 401) return over(c, 'failed'); miss++; }
      await wait(c.stage === 'in' ? 1500 : !c.on ? 1000 : c.pc && c.pc.connectionState === 'connected' ? 3000 : miss ? 1500 : 700);
    }
  }
  function status(c) {
    if (C !== c || c.stage === 'done') return;
    if (c.stage === 'in') return say((c.video ? 'Đang gọi video cho bạn' : 'Đang gọi cho bạn') + (c.mum && !loud() ? '. Chạm vào màn hình để bật chuông.' : ''));
    if (c.mutedByBrowser) return say('Chạm vào màn hình để nghe tiếng');
    if (c.up && c.pc.connectionState === 'connected') { const s = Math.floor((Date.now() - c.t0) / 1000), p = n => String(n).padStart(2, '0'); return say((s >= 3600 ? Math.floor(s / 3600) + ':' : '') + p(Math.floor(s / 60) % 60) + ':' + p(s % 60) + (c.far.mic ? '' : ' · bên kia đang tắt tiếng')); }
    say(c.up ? 'Mạng yếu, đang nối lại…' : c.on ? 'Đang nối máy…' : c.id ? 'Đang đổ chuông…' : 'Đang gọi…');
  }

  /* ---------- vòng đời ---------- */
  function begin(c) {
    clearTimeout(shut); C = c; draw(); name(c.name || 'Người thân'); c.far = { cam: false, mic: true }; status(c); paint();
    box.focus({ preventScroll: true });  // không đặt sẵn vào nút: khách đang gõ dở mà bấm Enter thì không vô tình nghe hay từ chối
  }
  const mics = on => { quiet(window, on); try { const f = document.querySelector('#x24mai iframe'); if (f) quiet(f.contentWindow, on); } catch (e) {} window.dispatchEvent(new CustomEvent('x24call', { detail: { on } })); };
  function quiet(w, on) { try { if (on && w.MaiSpeak) w.MaiSpeak.stop(); if (on && w.MaiVoice && w.MaiVoice.cancel) w.MaiVoice.cancel(); if (w.MaiMusic) w.MaiMusic.mic(on); } catch (e) {} }
  async function live(c) { mics(true); try { c.lock = await navigator.wakeLock.request('screen'); } catch (e) {} }

  async function start(uid, video, who) {
    if (C && C.stage !== 'done') return;
    const c = { dir: 'out', stage: 'out', peer: uid, video: !!video, name: who || '' }; begin(c); wake(); live(c);
    try {
      await media(c, c.video); if (C !== c) return;
      const vid = c.video; paint();
      const j = await http('', { uid, video: vid });
      if (C !== c) { if (j.id) http(`/${j.id}/end`, {}).catch(() => {}); return; }
      if (j.name) name(c.name = j.name);
      if (j.incoming) { free(c); C = null; return ring(j.incoming, { answer: true }); }
      c.id = j.id; if (j.status === 'ended') return over(c, j.reason);
      c.k = j.k; peer(c, j.ice);
      c.pc.addTransceiver(c.local.getAudioTracks()[0], { direction: 'sendrecv' });
      c.vs = c.pc.addTransceiver(c.local.getVideoTracks()[0] || 'video', { direction: 'sendrecv' }).sender;
      await offer(c); sound('out'); status(c); paint(); loop(c);
    } catch (e) { stop(c, e.message); }
  }
  async function ring(id, o) {
    o = o || {};
    if (C && C.stage !== 'done') { if (C.id === id && o.answer && C.stage === 'in') answer(C); return; }
    if (ring.last === id && !o.tell && !o.answer) return;  // vừa từ chối hoặc vừa hết, máy chủ chưa kịp cập nhật
    let j; try { j = await http('/' + id); } catch (e) { return; }
    if (C && C.stage !== 'done') return;
    const c = { dir: 'in', stage: 'in', id, video: j.video, name: j.name };
    if (j.out || j.status !== 'ringing') { if (o.tell && !j.out) { begin(c); over(c, j.status === 'active' ? 'other' : j.reason === 'cancel' ? 'missed' : j.reason); } return; }
    ring.last = id; begin(c); sound('in'); loop(c);
    setTimeout(() => { if (C === c && c.stage === 'in' && !loud()) { c.mum = true; status(c); helper(c); } }, 600);
    if (o.answer) answer(c);
  }
  async function answer(c) {
    if (c.answering) return; c.answering = true; hushes(); say('Đang mở micro…');
    const y = el('[data-k=yes]'); if (y) y.disabled = true;
    try {
      live(c); await media(c, c.video); if (C !== c || c.stage === 'done') return free(c);
      const j = await http(`/${c.id}/answer`, {}); if (C !== c || c.stage === 'done') { http(`/${c.id}/end`, { k: j.k }).catch(() => {}); return free(c); }
      c.k = j.k; peer(c, j.ice); c.on = true; c.stage = 'out'; lose(c); status(c); paint();
    } catch (e) { if (C === c && c.stage !== 'done') stop(c, e.message); }
  }
  function free(c) {
    ['lost', 'rt', 'ft'].forEach(k => clearTimeout(c[k])); clearInterval(c.clock); hushes();
    if (c.local) c.local.getTracks().forEach(t => t.stop());
    if (c.pc) { c.pc.onconnectionstatechange = null; c.pc.close(); }
    if (c.lock) c.lock.release().catch(() => {});
    if (c.local || c.dir === 'out') mics(false);
    if (navigator.serviceWorker && c.id) navigator.serviceWorker.getRegistration('/').then(r => r ? r.getNotifications({ tag: 'call-' + c.id }) : []).then(l => l.forEach(n => n.close())).catch(() => {});
  }
  const SAY = { done: 'Cuộc gọi đã kết thúc', declined: 'Người nhận chưa nghe máy được', busy: 'Người nhận đang có cuộc gọi khác', cancel: 'Cuộc gọi đã kết thúc', lost: 'Mất kết nối', other: 'Cuộc gọi đã được nghe trên máy khác',
    failed: 'Không nối được hai máy. Thử đổi giữa Wi-Fi và 4G ở một trong hai máy, rồi gọi lại nhé.' };
  /* hết cuộc gọi: báo lý do; chuyện bình thường thì tự đóng */
  function over(c, reason) {
    if (C !== c || c.stage === 'done') return;
    const ran = c.t0 ? el('.st').textContent.split(' ·')[0] : '';
    if (reason === 'failed' && c.id && c.k) http(`/${c.id}/end`, { k: c.k, reason: 'failed' }).catch(() => {});
    c.stage = 'done'; free(c); c.again = c.dir === 'out' && c.peer && /missed|declined|busy|failed|lost/.test(reason);
    say(reason === 'missed' ? (c.dir === 'out' ? 'Chưa có ai nghe máy. Mai đã để lại báo cuộc gọi nhỡ.' : 'Cuộc gọi đã kết thúc trước khi bạn kịp nghe') : reason === 'failed' && c.up ? SAY.lost : (SAY[reason] || SAY.done) + (reason === 'done' && /^[\d:]+$/.test(ran) ? ' · ' + ran : ''));
    paint(); if (!c.again) shut = setTimeout(() => bye(c), reason === 'failed' ? 9000 : 2600);
    if (window.X24Notify) window.X24Notify.tick();
  }
  function stop(c, text) { if (C !== c) return; if (c.id) http(`/${c.id}/end`, { k: c.k }).catch(() => {}); c.stage = 'done'; free(c); c.again = false; say(text); paint(); }
  function hang(c) {
    if (c.dc && c.dc.readyState === 'open') try { c.dc.send('{"bye":1}'); } catch (e) {}
    if (c.id) http(`/${c.id}/end`, { k: c.k }, true).catch(() => {});
    if (!c.id) return bye(c); setTimeout(() => over(c, 'done'), 80);
  }
  function bye(c) { if (C !== c) return; clearTimeout(shut); if (c.stage !== 'done') free(c); C = null; if (box) { box.remove(); box = null; } if (window.X24Notify) window.X24Notify.tick(); }

  window.addEventListener('beforeunload', e => { if (C && C.on && C.stage !== 'done') { e.preventDefault(); e.returnValue = ''; } });
  window.addEventListener('pagehide', () => { const c = C; if (c && c.stage === 'out' && c.id) http(`/${c.id}/end`, { k: c.k }, true).catch(() => {}); });
  document.addEventListener('visibilitychange', () => { const c = C; if (!document.hidden && c && c.stage === 'out' && navigator.wakeLock) navigator.wakeLock.request('screen').then(l => { c.lock = l; }).catch(() => {}); });
  window.X24Call = { start, ring, busy: () => !!C && C.stage !== 'done', loud };
})();
