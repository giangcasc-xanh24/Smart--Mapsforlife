# Xanh24 Go! — bàn giao sang Claude Code (rà soát, kiểm thử, triển khai tiếp)

Cập nhật: 2026-12-08. Không chứa khoá bí mật; mọi khoá nằm trong biến môi trường Vercel. Bản gốc cũng có trong Project claude.ai "Dự Án Xanh24 Digital Maps" (`claude/Xanh24-Go-ban-giao-claude-code.md`); nếu hai bản khác nhau thì bản trong repo là bản mới hơn.

## 1. Bối cảnh
- **Xanh24 Go!** là cổng quảng cáo cho đối tác trên màn hình trạm (kiosk) ở Công viên Cầu Giấy, Hà Nội. Khách tạo mẫu quảng cáo động, admin duyệt, trạm phát.
- Prod: https://www.xanh24.com (Vercel, team `xanh-24-team`, project `smart--mapsforlife-web`, id `prj_jju3hDPv4INTMpXH00sZbKiZafml`). Người dùng sẽ chuyển sang máy chủ thuê riêng và không gia hạn Vercel → cần giữ ứng dụng không phụ thuộc hosting.
- Repo: `giangcasc-xanh24/Smart--Mapsforlife` (nhánh chính `main`). Backend Flask (`server/`), web tĩnh (`web/`), công cụ (`tools/go/`), test (`tests/`), tài liệu (`docs/`).
- CSDL: Supabase project MAPSFORLIFE (`acynxqtitcvwxaefyzrz`), schema `partner` (RLS bật). Migration ở `server/migrations_partner/` (đã áp tới 0008).

## 2. Đã làm và đã merge (PR gần nhất)
- #18 Link thành video (đọc trang công khai); #19 ảnh vừa khung, địa chỉ gần màn hình, QR.
- #20 email quên/đặt lại mật khẩu, thông báo chiến dịch, báo cáo tuần (hàng đợi `partner.mail_queue`, Gmail SMTP qua `GO_SMTP_*`, cron-job.org gọi `POST /api/public/go/cron/tick` bằng `GO_CRON_TOKEN`); #21 chẩn đoán SMTP; #22 thư chào mừng; #23 báo tên đăng nhập đã có ngay khi gõ.
- #24 **Studio đọc thiết kế gốc** (đã deploy): AI (Claude vision, tool `report_design`) đọc khối chữ → `clean.js` xoá chữ cũ và vá nền trên trình duyệt (ảnh gốc giữ nguyên, ảnh sạch lưu `clean_asset_id`) → layout `poster` dàn chữ mới vào đúng ổ chữ cũ (cùng họ phông/màu/căn lề). 7 phông nhúng có dấu tiếng Việt (`web/go/fonts-poster.css`). Chi tiết: `docs/go-studio.md`.
- Biến môi trường mới: `ANTHROPIC_API_KEY` (hoặc `GO_AI_KEY`), tuỳ chọn `GO_AI_MODEL` (mặc định `claude-sonnet-5-5`), `GO_AI_URL`. Khoá đã đặt trong Vercel (Production, loại sensitive; khoá đầu tiên đã bị đổi).
- Đã xác nhận 2026-12-08: cron-job.org chạy đều (tick 15 phút/lần, trả 200); hàng đợi thư không kẹt.

## 3. Việc đầu tiên (ưu tiên cao): AI đọc thiếu khối chữ trên prod
Trên prod, poster "Grand Opening Coffee Shop" (`go_sources.id = 1`) chỉ có **2 khối chữ nhỏ** (một ở dòng địa chỉ cuối, một ở "HOT COFFEE"), `design.engine = "manual"`, nội dung chữ không khớp ảnh. Không có khối cho "GRAND OPENING", "Good Coffee Better Vibes", "Visit Us!". Hậu quả: tiêu đề mới bị nhét vào ổ chữ bé và chồng lên chữ cũ chưa xoá.
Chưa rõ nguyên nhân: (a) người dùng chưa bấm "Đọc thiết kế (AI)" và đã khoanh tay; (b) AI chạy nhưng `sanitize` trong `server/go_design.py` bỏ nhầm khối (ví dụ sai hệ toạ độ 0–1000 so với 0–1, hộp bị coi là quá nhỏ, id trùng); (c) khối từ AI bị ghi đè khi PATCH `design` (nhãn `engine`).
Việc cần làm: ghi log số khối thô so với số khối sau `sanitize` (không log khoá/ảnh), kiểm tra `engine` sau PATCH, thêm test với đầu ra AI thực tế (nhiều khối, nhiều hệ toạ độ), rồi chạy lại trên một poster thật.

## 4. Việc còn treo / cần xác nhận
1. **Zalo OA: người dùng tạm bỏ qua, xử lý sau.** Kế hoạch đã có (OA doanh nghiệp xác minh, mẫu ZNS duyệt, phí theo tin, giới hạn 48h với tin tư vấn; biến `GO_ZALO_*`).
2. **Chuyển sang máy chủ thuê**: chưa làm. Cần kiểm tra mọi phụ thuộc Vercel (cron, biến môi trường, thư mục tĩnh, `vercel.json`), TLS, backup Supabase hoặc Postgres riêng.
3. `tests/test_partner_routes.py` fail mục "trang /partner/ được phục vụ" — **fail từ trước** thay đổi studio, chưa tìm nguyên nhân (có thể do môi trường test).
4. `docs/design/` (2 file html thiết kế cũ) chưa được commit — quyết định giữ hay bỏ.
5. Mẫu lỗi sinh từ lần thử trước đang hiện ở trang chủ khách ("Grand Opening Coffee S…"): cần dọn ở tab "Mẫu đã lưu" sau khi sửa mục 3.

## 5. Giới hạn kỹ thuật đã biết
- Xoá chữ: nền phẳng/gradient sạch; chữ đè lên ảnh nhiều chi tiết chỉ vá gần đúng (lớp `veil` tối nhẹ che vết). Nếu cần chất lượng tuyệt đối, xin bản gốc không chữ.
- `web/go/app.html` (cổng khách) **nhúng sẵn bản sao** `render.js` và phông; mỗi lần sửa `render.js` phải nhúng lại vào `app.html` (chưa có script tự động trong repo — nên tạo).
- Phông nhúng dạng woff (không woff2), nặng ~580KB, tải lười khi mẫu poster dùng.
- Tên đăng nhập, rate limit, v.v. kiểm tra cả phía máy chủ.

## 6. Đề xuất rà soát chặt chẽ
**Bảo mật**
- Rà các route `/api/modules/partner/admin/go/*` (quyền `users.manage`), `/api/public/go/*` (rate limit, đầu vào), upload ảnh (kích thước, MIME, WebP), `go_design.read` (timeout, giới hạn kích thước ảnh gửi AI, chi phí/abuse: nên có hạn mức gọi AI mỗi admin/ngày).
- Xác nhận RLS còn bật với bảng/cột mới; không có policy mở; không lộ `design`/`clean_url` cho tài khoản không phải admin.
- Kiểm tra không có khoá/mật khẩu trong repo, log, hoặc phản hồi lỗi.
- Chống tấn công qua nội dung ảnh/văn bản do AI trả về (đã `sanitize`; cần fuzz thêm), XSS khi hiển thị `text`/`summary` trong studio (dùng `esc()`).

**Kỹ thuật & kiểm thử**
- Chạy toàn bộ `tests/` trên CSDL Postgres thật/tương đương; sửa hoặc giải thích mục 4.3; bổ sung test route `read`/`clean` (cần mock Anthropic; hiện có `tests/test_go_design.py` cho `go_design`).
- Thêm test cho `clean_spec` (poster, `mk`, whitelist), PATCH `design`, DELETE dọn `clean_asset`.
- Kiểm thử trình duyệt: studio với ảnh thật nhiều kiểu (nền phẳng, ảnh chụp, chữ nhiều dòng, ảnh dọc/ngang, ảnh nhỏ), trên điện thoại.
- Hiệu năng: `X24C.clean` trên ảnh lớn, bộ nhớ canvas, 6 canvas preview cùng lúc.
- Tạo script build nhúng `render.js` vào `app.html` + test kiểm hai bản đồng nhất.
- Theo dõi: giám sát lỗi AI, thời gian phản hồi, chi phí.

**Triển khai**
- Chuẩn bị hướng dẫn chạy Flask trên máy chủ thuê (gunicorn + reverse proxy, biến môi trường, cron thay cho cron-job.org hoặc giữ nguyên với `GO_CRON_TOKEN`), kế hoạch cutover DNS `xanh24.com`.

## 7. Quy ước làm việc
- Nhánh `claude/<chủ-đề>`, PR vào `main`; `gh pr create` có thể bị chặn trong sandbox → dùng `gh api repos/giangcasc-xanh24/Smart--Mapsforlife/pulls`.
- Commit/PR kèm dòng ghi công theo hướng dẫn phiên.
- Migration: file mới đánh số tiếp (0009…) trong `server/migrations_partner/`; áp lên Supabase thật chỉ sau khi người dùng đồng ý.
- Không dán hoặc lưu khoá bí mật vào repo, chat hay log.
- Người dùng nói tiếng Việt; trả lời tiếng Việt, ngắn gọn, nói rõ giới hạn thật.

## 8. Vai trò hai bên
- **Claude Code**: rà soát, sửa, kiểm thử, triển khai trong repo.
- **Claude (chat/Project)**: giám sát khung sườn, tư vấn kiến trúc, soát lại kết quả Claude Code báo, soạn tài liệu và hướng dẫn cho người dùng. Khi cần, người dùng dán báo cáo của Claude Code vào chat để đối chiếu với mục 3–6.
