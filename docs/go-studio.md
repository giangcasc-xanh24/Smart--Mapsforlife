# Xanh24 Go! — Mẫu động & /go/studio

- **Bộ render**: `web/go/render.js` (`X24R`) vẽ canvas: ảnh phủ kín + zoom/lướt lặp liền mạch, chữ 1 hộp tự co cỡ (không đè nhau), hạt hiệu ứng, vệt sáng. Phông trong `web/go/fonts.css`. Không phụ thuộc hosting.
- **Admin**: `/go/studio` (tài khoản có quyền `users.manage`). Nạp ảnh gốc (tự nén WebP ≤ ~850KB, cảnh báo ảnh nhỏ) → sinh 4–6 biến thể → chỉnh → lưu. Tab "Mẫu đã lưu": ẩn/hiện, xoá, xuất MP4/WebM.
- **DB**: migration `server/migrations_partner/0005_go_templates.sql` (`partner.go_sources`, `partner.go_templates`). Ảnh gốc nằm trong `partner.assets` (account 0). Mẫu DB có id `50000 + id`.
- **API**: admin `/api/modules/partner/admin/go/{sources,templates}`; công khai `GET /api/public/go/templates`.
- **Xuất file**: `python3 tools/go/render_video.py --spec specs.json --ids 187 --photos <thư mục ảnh> --out out/` → MP4 / WebP động / GIF. `tools/go/mkspecs.py` sinh spec cho 66 mẫu ảnh cũ.
- Mẫu cũ kind=photo đã chuyển sang `spec` (giữ id, key); khách vẫn sửa chữ như trước.
