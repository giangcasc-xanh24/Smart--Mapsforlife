# Máy quét QR cắm vào kiosk

Dùng cho kiosk Smart Building và kiosk trường học (`/sb/kiosk/`). Kiosk bản đồ và màn LED chưa dùng máy quét.

## Cắm và thử
1. Máy quét để ở chế độ bàn phím USB (HID Keyboard, thường là mặc định), bật hậu tố Enter (CR). Máy ở chế độ cổng COM (Virtual COM) không dùng được.
2. Cắm vào cổng USB của kiosk. Không cần cài gì thêm và không cần cập nhật app: phần này nằm trong trang web của kiosk.
3. Mở `xanh24.com/sb/quet-thu` trên điện thoại, đưa mã số 1 vào máy quét. Kiosk mở màn "Kiểm tra máy quét QR" với loại mã, độ dài, tốc độ, phím kết thúc.
4. Muốn thử máy quét trước trên máy tính: cắm vào máy tính đang mở chính trang đó. Tắt bộ gõ tiếng Việt (UniKey, EVKey).

## Kiosk làm gì với từng loại mã
| Mã | Kiosk |
|---|---|
| Mã của tôi (`xanh24.com/scan/` → "Mã của tôi", cần đăng nhập) | Mở Lễ tân ảo, Mai chào tên. Toà nhà bật check-in thì khách điền tiếp trên điện thoại |
| `CI-XXXX` (check-in trong 24 giờ, đúng toà nhà) | Hiện đơn vị, tầng, nút chỉ đường |
| Sự kiện `xanh24.com/events/<số>` đang có trên kiosk | Mở chi tiết sự kiện |
| CCCD, mã ngân hàng, Wi-Fi, liên kết lạ, mã vạch | Báo ngắn gọn. Không hiện nội dung, không mở liên kết, không gửi lên máy chủ |

Nhật ký màn hình (loại `scanner`) chỉ ghi loại mã, độ dài và tốc độ.

## Mã nguồn
- `web/js/x24-scan.js`: nhận chuỗi từ máy quét (phân biệt với người gõ bằng tốc độ: trung bình ≤ 60 ms mỗi ký tự), phân loại mã.
- `web/sb/kiosk.html`, hàm `onScan`: hành động theo loại mã.
- `server/x24_checkin.py`: `/api/public/me/qr` (mã cá nhân ký HMAC, sống 2 phút), `/api/public/guest/<mã>/scan` (cần khoá kiosk). Thêm loại mã của toà nhà ở `scan_lookup`.
- Cần `XANH24_GUEST=1` và `XANH24_CHECKIN=1`; toà nhà bật tính năng "Mai nhận ra khách có tài khoản Xanh24".
- Thử tự động: `python tests/test_x24_checkin.py`.

## Mai vẫy chào ở màn chờ
Ảnh động `web/sb/media/mai-wave.webp` (nền trong suốt, tách từ video Mai vẫy tay). Hồ sơ toà nhà đặt `"mai": {"wave": ""}` để về ảnh tĩnh, hoặc đặt đường dẫn ảnh khác.
