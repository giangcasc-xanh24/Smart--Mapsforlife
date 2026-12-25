/* Chân trang chung: bản quyền, đơn vị khai thác, liên hệ (câu chữ do Giang duyệt 26/12/2026). Đặt <div data-x24foot></div> ở cuối trang rồi nạp tệp này.
   Sửa một chỗ này là đổi ở mọi trang. Số hotline dẫn tới /alo: nhắn trên Xanh24 Go! hoặc Zalo. */
(function () {
  'use strict';
  var css = '.x24ft{font:400 15px/1.6 "Be Vietnam Pro",system-ui,-apple-system,sans-serif;color:#4A5561;text-align:left}.x24ft p{margin:0}.x24ft p+p{margin-top:6px}.x24ft b{font-weight:700;color:#111827}' +
    '.x24ft .k{display:flex;flex-wrap:wrap;gap:2px 22px;margin:10px 0 0}.x24ft a,.ft .x24ft a{display:inline-flex;align-items:center;min-height:40px;padding:0;margin:0;color:#00702F;font-weight:600;text-decoration:none}.x24ft a:hover{text-decoration:underline}' +
    '.x24ft a:focus-visible{outline:3px solid #16A34A;outline-offset:2px;border-radius:6px}.ft .x24ft{margin-top:0}.ft .cols~.x24ft{margin-top:26px;padding-top:22px;border-top:1px solid #E3EAE5}.x24ft.solo{max-width:1200px;margin:0 auto;padding:26px 24px calc(28px + var(--x24tab,0px));box-sizing:border-box}' +
    '@media(max-width:760px){.ft:not(:has(.cols)){margin-top:36px;padding-top:24px}.x24ft.solo{padding-left:16px;padding-right:16px}}';
  var html = '<p>Bản quyền thuộc về <b>Công ty TNHH Công nghệ và Truyền thông XANH24</b></p>' +
    '<p>Đơn vị được ủy quyền phát triển và khai thác thương mại: <b>Công ty Cổ phần Hợp tác Toàn cầu SYNERA GROUP</b></p>' +
    '<p>Tầng 5 và 6, toà nhà Tạp chí Cộng Sản, 38 Bà Triệu, phường Cửa Nam, Hà Nội</p>' +
    '<div class="k"><a href="/alo">Hotline 0941 651 688</a><a href="mailto:quantri2@synera.com.vn">quantri2@synera.com.vn</a><a href="/lien-he">Giới thiệu, liên hệ</a><a href="/chinh-sach-bao-mat">Chính sách bảo mật</a></div>';
  var s = document.createElement('style'); s.textContent = css; document.head.appendChild(s);
  document.querySelectorAll('[data-x24foot]').forEach(function (e) { e.classList.add('x24ft'); e.innerHTML = html; });
})();
