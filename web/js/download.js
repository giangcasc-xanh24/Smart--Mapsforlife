import { qrSVG } from './qr.js';

const loginPanel = document.querySelector('#login-panel');
const catalogPanel = document.querySelector('#catalog-panel');
const form = document.querySelector('#pin-form');
const pinInput = document.querySelector('#pin');
const loginError = document.querySelector('#login-error');
const unlockButton = document.querySelector('#unlock');
const appList = document.querySelector('#app-list');
const emptyState = document.querySelector('#empty-state');
const catalogError = document.querySelector('#catalog-error');

function showLogin(message = '') {
  loginPanel.hidden = false;
  catalogPanel.hidden = true;
  loginError.textContent = message;
  loginError.hidden = !message;
  if (!message) pinInput.focus();
}

function formatSize(bytes) {
  if (bytes < 1024 * 1024) return `${Math.ceil(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// Trang web không tự cài được APK (Android bắt người dùng xác nhận), nên bấm tải là hiện luôn cách mở tệp và cài.
function installGuide(file) {
  const box = document.createElement('div');
  box.className = 'install-guide';
  box.setAttribute('role', 'status');
  box.innerHTML = `<h4>Đang tải về máy. Cài đặt theo 3 bước:</h4>
    <ol>
      <li><b>Mở tệp vừa tải.</b> Vuốt từ mép trên màn hình xuống, chạm vào thông báo có tên <span class="guide-file"></span>. Không thấy thông báo thì mở mục Tải xuống của trình duyệt, hoặc thư mục <b>Download</b> trong ứng dụng quản lý tệp.</li>
      <li><b>Cho phép cài.</b> Nếu máy báo nguồn không xác định, bấm Cài đặt, bật “Cho phép từ nguồn này” rồi quay lại.</li>
      <li><b>Bấm Cài đặt, sau đó bấm Mở.</b> ${file.id.startsWith('go-mai-') ? 'Máy hiện mã QR, con cháu quét bằng điện thoại của mình là xong.' : 'Kiosk sẽ hiện mã 6 số để ghép nối trong Đội màn hình.'}</li>
    </ol>
    <p>Tệp chỉ nặng ${formatSize(file.size)} nên tải xong rất nhanh. Không cần bấm tải nhiều lần.</p>
    <p><b>Máy báo “Tải xuống không thành công”?</b> Tải tệp trên máy tính, chép vào USB, cắm USB vào kiosk rồi mở tệp bằng ứng dụng quản lý tệp.</p>`;
  box.querySelector('.guide-file').textContent = file.name;
  return box;
}

function appCard(file) {
  const card = document.createElement('article');
  card.className = 'app-card';
  card.dataset.fileId = file.id;

  const icon = document.createElement('div');
  icon.className = 'app-icon';
  icon.setAttribute('aria-hidden', 'true');
  icon.textContent = 'X';

  const info = document.createElement('div');
  info.className = 'app-info';
  const title = document.createElement('h3');
  title.textContent = file.title;
  const version = document.createElement('span');
  version.className = 'version';
  version.textContent = `Phiên bản ${file.version}`;
  const meta = document.createElement('p');
  meta.className = 'app-meta';
  meta.textContent = `Android · ${formatSize(file.size)} · APK`;
  const filename = document.createElement('p');
  filename.className = 'app-filename';
  filename.textContent = file.name;
  info.append(title, version, meta, filename);
  if (file.codes?.length) {
    const codes = document.createElement('p');
    codes.className = 'app-codes';
    codes.textContent = `Ghép với mã màn: ${file.codes.join(', ')}`;
    const note = document.createElement('small');
    note.textContent = 'Máy đã ghép từ trước vẫn giữ toà nhà cũ khi cài đè. Muốn đổi toà nhà: menu kỹ thuật › Huỷ ghép nối màn hình, rồi ghép lại.';
    codes.append(note);
    info.append(codes);
  }

  const download = document.createElement('a');
  download.className = 'download-link';
  download.href = file.url;
  const label = document.createElement('span');
  label.textContent = 'Tải và cài';
  download.setAttribute('aria-label', `Tải ${file.name}`);
  const arrow = document.createElement('span');
  arrow.setAttribute('aria-hidden', 'true');
  arrow.textContent = '↓';
  download.append(label, arrow);
  download.addEventListener('click', () => {
    label.textContent = 'Tải lại';
    if (!card.querySelector('.install-guide')) card.append(installGuide(file));
  });

  const qrColumn = document.createElement('div');
  qrColumn.className = 'qr-column';
  const qr = document.createElement('div');
  qr.className = 'qr-image';
  qr.setAttribute('aria-label', `Mã QR mở trang tải ${file.name}`);
  const target = new URL('/download', window.location.origin);
  target.searchParams.set('app', file.id);
  qr.innerHTML = qrSVG(target.toString(), { size: 76, margin: 3 });
  const qrCaption = document.createElement('span');
  qrCaption.className = 'qr-caption';
  qrCaption.textContent = 'Quét để mở trang này';
  qrColumn.append(qr, qrCaption);

  card.append(icon, info, download, qrColumn);
  return card;
}

async function loadCatalog() {
  const response = await fetch('/api/download/files', { credentials: 'same-origin' });
  if (response.status === 401) {
    showLogin();
    return;
  }
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Không thể tải danh sách ứng dụng');

  appList.replaceChildren(...result.files.map(appCard));
  emptyState.hidden = result.files.length > 0;
  loginPanel.hidden = true;
  catalogPanel.hidden = false;

  const selected = new URLSearchParams(window.location.search).get('app');
  const selectedCard = result.files.find(file => file.id === selected);
  if (selectedCard) {
    const card = [...appList.children].find(item => item.dataset.fileId === selectedCard.id);
    card?.classList.add('is-selected');
    card?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  unlockButton.disabled = true;
  unlockButton.textContent = 'Đang xác thực…';
  loginError.hidden = true;
  try {
    const response = await fetch('/api/download/login', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pin: pinInput.value }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Không thể xác thực mã PIN');
    pinInput.value = '';
    await loadCatalog();
  } catch (error) {
    showLogin(error.message);
    pinInput.select();
  } finally {
    unlockButton.disabled = false;
    unlockButton.innerHTML = 'Mở trang tải <span aria-hidden="true">→</span>';
  }
});

document.querySelector('#logout').addEventListener('click', async () => {
  catalogError.hidden = true;
  try {
    const response = await fetch('/api/download/logout', { method: 'POST', credentials: 'same-origin' });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.error || 'Không thể khóa phiên tải xuống');
    }
    showLogin();
  } catch (error) {
    catalogError.textContent = error.message;
    catalogError.hidden = false;
  }
});

loadCatalog().catch(error => showLogin(error.message));
