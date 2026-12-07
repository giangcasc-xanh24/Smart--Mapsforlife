# Xanh24 Go! — Mẫu động & /go/studio

- **Bộ render**: `web/go/render.js` (`X24R`) vẽ canvas: ảnh phủ kín + zoom/lướt lặp liền mạch, chữ 1 hộp tự co cỡ (không đè nhau), hạt hiệu ứng, vệt sáng. Phông trong `web/go/fonts.css`. Không phụ thuộc hosting.
- **Admin**: `/go/studio` (tài khoản có quyền `users.manage`). Nạp ảnh gốc (tự nén WebP ≤ ~850KB, cảnh báo ảnh nhỏ) → sinh 4–6 biến thể → chỉnh → lưu. Tab "Mẫu đã lưu": ẩn/hiện, xoá, xuất MP4/WebM.
- **DB**: migration `server/migrations_partner/0005_go_templates.sql` (`partner.go_sources`, `partner.go_templates`). Ảnh gốc nằm trong `partner.assets` (account 0). Mẫu DB có id `50000 + id`.
- **API**: admin `/api/modules/partner/admin/go/{sources,templates}`; công khai `GET /api/public/go/templates`.
- **Xuất file**: `python3 tools/go/render_video.py --spec specs.json --ids 187 --photos <thư mục ảnh> --out out/` → MP4 / WebP động / GIF. `tools/go/mkspecs.py` sinh spec cho 66 mẫu ảnh cũ.
- Mẫu cũ kind=photo đã chuyển sang `spec` (giữ id, key); khách vẫn sửa chữ như trước.

## Đọc thiết kế gốc (v2)
Studio không còn chỉ "viết chữ đè lên ảnh". Với ảnh gốc là poster có chữ sẵn:
1. **Đọc thiết kế (AI)** — `POST /admin/go/sources/<id>/read`: Claude (vision, bắt buộc trả qua tool `report_design`) liệt kê từng khối chữ: vị trí, nội dung, vai trò, họ phông (11 lớp: serif/sans/condensed/script…), màu, căn lề, số dòng, bóng. Lưu vào `go_sources.design`. Cần biến môi trường `ANTHROPIC_API_KEY` (hoặc `GO_AI_KEY`); tuỳ chọn `GO_AI_MODEL` (mặc định `claude-sonnet-5-5`), `GO_AI_URL`. Không có khoá → nút báo rõ và dùng **+ Khoanh vùng chữ** (kéo tay, tự đoán màu chữ).
2. Người dùng sửa danh sách khối (nội dung, vai trò, phông, màu, "Dùng làm tiêu đề/chữ nhấn/dòng phụ", có xoá khỏi ảnh hay không).
3. **Xoá chữ cũ** — `clean.js` (X24C) tạo mặt nạ chữ chính xác trong từng khung rồi vá nền (push-pull + khử viền + hạt) ngay trên trình duyệt; kết quả lưu `PUT .../clean` thành `clean_asset_id`. **Ảnh gốc không bị sửa.**
4. **Sinh mẫu** — layout `poster`: chữ mới đặt vào đúng ổ chữ cũ, cùng họ phông/màu/căn lề/độ thưa; chữ *nhấn* dùng phông script + màu nhấn của poster. Phông nhúng ở `fonts-poster.css` (Playfair, Dancing Script, Pacifico, Great Vibes, Oswald, Baloo 2, Be Vietnam Pro; đủ dấu tiếng Việt), tải lười khi mẫu dùng tới.

Giới hạn: nền phẳng/gradient vá sạch; chữ đè lên ảnh nhiều chi tiết chỉ vá gần đúng — renderer phủ một lớp tối nhẹ (`veil`) để che vết. Với ảnh loại này nên để AI chỉ đọc và nhờ designer gửi bản không chữ nếu cần chất lượng tuyệt đối.
Di trú: `server/migrations_partner/0008_go_design.sql`. Trang khách (`app.html`) nhúng sẵn bản `render.js` mới; sau mỗi lần sửa `render.js` phải nhúng lại.
