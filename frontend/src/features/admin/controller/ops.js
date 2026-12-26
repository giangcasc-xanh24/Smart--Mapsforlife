// Kiểm soát công việc (#/ops, máy chủ: server/ops_board.py): sơ đồ 14 phòng, luồng luân chuyển, việc đang làm ở từng phòng.
// Việc có PR đi theo trạng thái PR trên GitHub (chỉ đọc); việc khác thêm và sửa ngay trên trang.
const KPI_DOC = 'https://claude.ai/artifact/S6KB2ooUqrGBHHdLQpSCwn';   // bảng KPI Phòng 7 giữ; Phòng 7 sẽ đưa số vào ô [data-opkpi]
const PRIO = { 1: ['Gấp', 'red'], 2: ['Thường', ''], 3: ['Khi rảnh', ''] };
const REFRESH_MS = 60000;
const ROWS = 12;   // bảng việc hiện trước chừng này dòng, còn lại bấm Xem thêm
let run = 0, sel = 0, stage = '', more = false;

export async function opsPage(ctx) {
  const { $, $$, esc, icon, api, toast, fail, ago, modal, closeModal, setHead } = ctx;
  const mine = ++run;
  const alive = () => mine === run && /^#\/ops\b/.test(location.hash);
  sel = 0; stage = ''; more = false;
  let d = await api('/api/admin/ops');
  if (!alive()) return;
  const name = (n) => { const x = d.depts.find(p => p.n === n); return x ? `${n} ${x.name}` : 'Chưa rõ phòng'; };
  const stName = (k) => d.stages.find(s => s.key === k)?.name || (k === 'drop' ? 'Đã bỏ' : '');
  const active = (x) => x.stage !== 'done' && x.stage !== 'live';
  const today = () => new Date(Date.now() + 7 * 3600e3).toISOString().slice(0, 10);

  setHead('Kiểm soát công việc', '14 phòng, việc đang làm và luồng luân chuyển',
    `<button class="btn sec sm" id="opFresh">${icon('refresh', 16)} Cập nhật</button>${d.enabled ? `<button class="btn pri sm" id="opAdd">${icon('plus', 16)} Thêm việc</button>` : ''}`);
  $('#opFresh').onclick = () => load(true).catch(fail);
  if ($('#opAdd')) $('#opAdd').onclick = () => edit(null);

  // Các phòng đang phối hợp với phòng n trong những việc chưa xong
  const partners = (n) => new Set(d.items.filter(x => active(x) && (x.dept === n || x.helpers.includes(n))).flatMap(x => [x.dept, ...x.helpers]).filter(x => x && x !== n));

  const deptCard = (p) => {
    const its = d.items.filter(x => x.dept === p.n), doing = its.filter(active), wait = doing.filter(x => x.waits).length, live = its.filter(x => x.stage === 'live').length;
    const top = doing.find(x => !x.waits) || doing[0];
    const cls = sel === p.n ? ' on' : sel && partners(sel).has(p.n) ? ' link' : '';
    return `<button type="button" class="op-d${cls}${p.n === 3 ? ' key' : ''}" data-opd="${p.n}" aria-pressed="${sel === p.n}">
      <span class="op-dn"><i>${p.n}</i><b>${esc(p.name)}</b></span>
      <span class="op-job">${esc(p.job)}</span>
      <span class="op-now">${top ? esc(top.title) : 'Chưa có việc đang làm'}</span>
      <span class="op-tags">${p.n === 3 ? '<span class="tag green">Chiến lược</span>' : ''}${doing.length > wait ? `<span class="tag blue">${doing.length - wait} đang làm</span>` : ''}${wait ? `<span class="tag amber">${wait} chờ duyệt</span>` : ''}${live ? `<span class="tag">${live} vừa lên web</span>` : ''}</span></button>`;
  };
  const row = (x) => {
    const late = x.due && active(x) && x.due < today();
    return `<tr${x.id ? ` data-opt="${x.id}" class="op-edit"` : ''}><td><div class="name">${x.url ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title)}</a>` : esc(x.title)}</div>
        <div class="sub">${[x.pr ? 'PR ' + x.pr : '', x.note ? esc(x.note) : ''].filter(Boolean).join(' · ')}</div></td>
      <td>${esc(name(x.dept))}${x.guess && x.dept ? ' <span class="sub">(máy đoán)</span>' : ''}${x.helpers.length ? `<div class="sub">Phối hợp: ${x.helpers.map(n => esc(name(n))).join(', ')}</div>` : ''}</td>
      <td><span class="tag ${x.stage === 'review' ? 'amber' : x.stage === 'live' || x.stage === 'done' ? 'green' : 'blue'}">${esc(stName(x.stage))}</span></td>
      <td>${x.prio === 1 ? '<span class="tag red">Gấp</span> ' : ''}${x.due ? `<span${late ? ' class="op-late"' : ''}>${esc(x.due.split('-').reverse().join('/'))}${late ? ', quá hạn' : ''}</span>` : ''}</td>
      <td class="sub">${esc(ago(x.updated))}</td></tr>`;
  };
  const table = (list, empty) => list.length ? `<div style="overflow:auto"><table class="tbl"><thead><tr><th>Việc</th><th>Phòng</th><th>Bước</th><th>Hạn</th><th>Cập nhật</th></tr></thead><tbody>${list.map(row).join('')}</tbody></table></div>` : `<div class="empty">${empty}</div>`;
  const move = (m) => {
    const same = !m.from_dept || m.from_dept === m.to_dept;
    const way = same ? `<b>${esc(name(m.to_dept))}</b>` : `<b>${esc(name(m.from_dept))}</b> → <b>${esc(name(m.to_dept))}</b>`;
    const st = m.from_stage && m.from_stage !== m.to_stage ? `${esc(stName(m.from_stage))} → ${esc(stName(m.to_stage))}` : esc(stName(m.to_stage));
    return `<li><span class="op-way">${way}<span class="tag">${st}</span><span class="sub">${esc(ago(m.at))}</span></span>
      <span>${m.url ? `<a href="${esc(m.url)}" target="_blank" rel="noopener">${esc(m.title)}</a>` : esc(m.title)}</span></li>`;
  };

  function draw() {
    const head = d.depts.find(p => p.group === 'head');
    const wait = d.items.filter(x => active(x) && x.waits);
    const lost = d.items.filter(x => !x.dept).length;
    const inDept = (x) => !sel || x.dept === sel || x.helpers.includes(sel);
    const list = d.items.filter(x => inDept(x) && (stage ? x.stage === stage : x.stage !== 'done'));
    const order = d.stages.map(s => s.key);
    list.sort((a, b) => (a.prio === 1 ? 0 : 1) - (b.prio === 1 ? 0 : 1) || order.indexOf(a.stage) - order.indexOf(b.stage) || (b.updated || 0) - (a.updated || 0));
    const prt = sel ? [...partners(sel)] : [];
    $('#page').innerHTML = `
      ${d.enabled ? '' : '<div class="note warn" style="margin-bottom:16px">Đang chỉ hiện việc lấy từ GitHub. Để thêm việc tay và lưu luồng luân chuyển, đặt <code>XANH24_OPS=1</code> trên Vercel rồi triển khai lại.</div>'}
      ${d.github.error ? `<div class="note warn" style="margin-bottom:16px">Chưa lấy được việc mới từ GitHub (${esc(d.github.error)}). ${d.github.at ? 'Đang hiện bản lấy ' + esc(ago(d.github.at)) + '.' : 'Bấm Cập nhật để thử lại.'}</div>` : ''}
      <section class="card op-card"><div class="card-h"><h3>Đang chờ Giang (${wait.length})</h3></div>${table(wait, 'Không có việc nào chờ duyệt')}</section>
      <section class="card op-card"><div class="card-h"><h3>Sơ đồ các phòng</h3><span class="sub">Bấm một phòng để xem việc và các phòng đang phối hợp</span></div>
        <div class="card-b"><div class="op-top"><span class="op-boss"><b>Giang</b><span class="sub">Định hướng, duyệt</span></span>${head ? deptCard(head) : ''}</div>
          <div class="op-cols">${d.groups.map(gr => `<div class="op-col"><h4>${esc(gr.name)}</h4>${d.depts.filter(p => p.group === gr.key).map(deptCard).join('')}</div>`).join('')}</div></div></section>
      <section class="card op-card"><div class="card-h"><h3>Luồng công việc${sel ? ': ' + esc(name(sel)) : ''}</h3>${sel || stage ? '<button class="btn sec sm" id="opAll">Xem tất cả</button>' : ''}</div>
        <div class="card-b"><div class="op-flow">${d.stages.map(s => { const n = d.items.filter(x => inDept(x) && x.stage === s.key).length; return `<button type="button" class="op-s${stage === s.key ? ' on' : ''}${n ? '' : ' zero'}" data-ops="${s.key}" aria-pressed="${stage === s.key}"><b>${n}</b><span>${esc(s.name)}</span></button>`; }).join('')}</div>
          ${sel ? `<p class="op-kpi" data-opkpi="${sel}">${prt.length ? `Đang phối hợp với: ${prt.map(n => esc(name(n))).join(', ')}. ` : ''}<a href="${KPI_DOC}" target="_blank" rel="noopener">Xem KPI của phòng</a></p>` : ''}</div>
        ${table(more ? list : list.slice(0, ROWS), sel ? 'Phòng này chưa có việc nào ở bước đang chọn' : 'Chưa có việc nào ở bước đang chọn')}${!more && list.length > ROWS ? `<div class="card-b"><button class="btn sec sm" id="opMore">Xem thêm ${list.length - ROWS} việc</button></div>` : ''}</section>
      <section class="card op-card"><div class="card-h"><h3>Luân chuyển gần đây</h3></div><div class="card-b">${d.moves.length ? `<ul class="op-moves">${d.moves.slice(0, 10).map(move).join('')}</ul>` : '<div class="empty">Chưa có</div>'}</div></section>
      <p class="muted" style="font-size:.82rem">Việc có PR tự cập nhật từ GitHub${d.github.at ? ', lấy ' + esc(ago(d.github.at)) : ''}. PR đã gộp được theo dõi 3 ngày rồi chuyển sang Xong.${lost ? ` ${lost} việc chưa rõ phòng.` : ''}</p>`;
    $$('[data-opd]').forEach(b => { b.onclick = () => { const n = +b.dataset.opd; sel = sel === n ? 0 : n; stage = ''; more = false; redraw(`[data-opd="${n}"]`); }; });
    $$('[data-ops]').forEach(b => { b.onclick = () => { stage = stage === b.dataset.ops ? '' : b.dataset.ops; more = false; redraw(`[data-ops="${b.dataset.ops}"]`); }; });
    if ($('#opAll')) $('#opAll').onclick = () => { sel = 0; stage = ''; more = false; draw(); };
    if ($('#opMore')) $('#opMore').onclick = () => { more = true; draw(); };
    $$('[data-opt]').forEach(tr => { tr.onclick = (e) => { if (!e.target.closest('a')) edit(d.items.find(x => x.id === +tr.dataset.opt)); }; });
  }
  const redraw = (focus) => { draw(); $(focus)?.focus({ preventScroll: true }); };

  function edit(x) {
    const v = x || { title: '', note: '', dept: sel || 14, helpers: [], stage: 'new', prio: 2, waits: false, due: '', pr: 0 };
    const o = (val, label, cur) => `<option value="${esc(val)}"${String(val) === String(cur) ? ' selected' : ''}>${esc(label)}</option>`;
    modal(`<div class="mh"><h3>${x ? 'Sửa việc' : 'Thêm việc'}</h3></div><div class="mb">
      <div class="field"><label for="oT">Tên việc</label><input class="in" id="oT" maxlength="200" value="${esc(v.title)}"></div>
      <div class="row2"><div class="field"><label for="oD">Phòng chủ trì</label><select class="in" id="oD">${d.depts.map(p => o(p.n, name(p.n), v.dept)).join('')}</select></div>
        <div class="field"><label for="oS">Bước</label><select class="in" id="oS">${[...d.stages, { key: 'drop', name: 'Bỏ việc này' }].map(s => o(s.key, s.name, v.stage)).join('')}</select></div></div>
      <div class="field"><label>Phòng phối hợp</label><div class="op-help">${d.depts.map(p => `<label><input type="checkbox" value="${p.n}"${v.helpers.includes(p.n) ? ' checked' : ''}> ${esc(name(p.n))}</label>`).join('')}</div></div>
      <div class="row2"><div class="field"><label for="oP">Mức gấp</label><select class="in" id="oP">${Object.entries(PRIO).map(([k, [l]]) => o(k, l, v.prio)).join('')}</select></div>
        <div class="field"><label for="oH">Hạn</label><input class="in" type="date" id="oH" value="${esc(v.due)}"></div></div>
      <div class="field"><label for="oR">Số PR (nếu có, bước sẽ đi theo PR)</label><input class="in" type="number" min="0" id="oR" value="${v.pr || ''}"></div>
      <label class="op-chk"><input type="checkbox" id="oW"${v.waits ? ' checked' : ''}> Đang chờ Giang</label>
      <div class="field"><label for="oN">Ghi chú</label><textarea class="in" id="oN" rows="3" maxlength="2000">${esc(v.note)}</textarea></div></div>
      <div class="mf"><button class="btn sec" data-close>Huỷ</button><button class="btn pri" id="oOk">Lưu</button></div>`);
    $('#oOk').onclick = async () => {
      const body = { title: $('#oT').value, dept: +$('#oD').value, stage: $('#oS').value, helpers: $$('.op-help input:checked').map(i => +i.value), prio: +$('#oP').value, due: $('#oH').value, pr: +$('#oR').value || 0, waits: $('#oW').checked, note: $('#oN').value };
      $('#oOk').disabled = true;
      try { await api('/api/admin/ops/tasks' + (x ? '/' + x.id : ''), { method: x ? 'PUT' : 'POST', body }); closeModal(); toast('Đã lưu', 'ok'); await load(); }
      catch (e) { fail(e); if ($('#oOk')) $('#oOk').disabled = false; }
    };
  }

  async function load(fresh = false) { const r = await api('/api/admin/ops' + (fresh ? '?fresh=1' : '')); if (!alive()) return; d = r; draw(); }
  draw();
  // Tự làm mới mỗi phút khi trang đang mở; lỗi mạng thoáng qua thì chờ lượt sau
  const timer = setInterval(() => { if (!alive()) { clearInterval(timer); return; } if (!document.hidden && $('#modal').hidden) load().catch(() => {}); }, REFRESH_MS);
}
