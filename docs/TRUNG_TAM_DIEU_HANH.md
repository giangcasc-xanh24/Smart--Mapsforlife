# Trung tâm điều hành toà nhà

Trang quản trị cho Ban quản lý, lễ tân và doanh nghiệp thuê. Giai đoạn này chỉ làm cho toà nhà văn phòng.

## Bật trên máy chủ (Vercel)

1. Thêm biến `XANH24_CONSOLE=1`. Lần chạy đầu tự tạo các bảng `cs_*` (nội dung ở `server/migrations_main/0017_console.sql`).
2. Thêm `XANH24_SB=1` nếu chưa có. Thiếu biến này thì thông báo, giao hàng và bật / tắt tính năng chưa dùng được, phần còn lại vẫn chạy.
3. Deploy lại, rồi chạy lại `server/migrations_main/enable_rls.sql` trong Supabase.
4. Mở `https://www.xanh24.com/console`, đăng nhập bằng tên và mật khẩu quản trị Xanh24, chọn toà nhà, vào **Phân quyền** tạo tài khoản Ban quản lý đầu tiên. Hệ thống gửi tên đăng nhập, mật khẩu tạm và vai trò tới email của người được tạo; nút **Gửi lại email** / **Đặt lại mật khẩu** tạo mật khẩu tạm mới và gửi lại (sửa được email gõ sai). Mật khẩu tạm cũng hiện một lần trên màn hình.
5. Tuỳ chọn: thêm tên miền `console.xanh24.com` vào dự án Vercel và trỏ DNS. Trang tự nhận tên miền này, không cần sửa mã.

## Ai thấy gì

| Vai trò | Được dùng |
|---|---|
| Ban quản lý | Mọi mục của toà nhà mình |
| Lễ tân / Bảo vệ | Quầy lễ tân, khách ra vào, giao hàng, danh bạ |
| Doanh nghiệp thuê | Mời, duyệt và xem khách của chính mình |
| Quản trị Xanh24 | Mọi toà nhà, chọn ở góc trên |

Số điện thoại khách luôn được che. Bấm "Xem số" thì lượt xem được ghi vào nhật ký.

## Máy quét QR cắm USB

- Mua loại đọc được QR (2D) và "giả lập bàn phím" (USB HID keyboard). Không cần cài phần mềm.
- Máy ở chế độ cổng COM (USB nối tiếp, hay gặp ở hộp quét thanh toán): bấm **Kiểm tra máy quét**, rồi **Nối cổng COM**. Dùng Chrome hoặc Edge trên máy tính, cho phép một lần.
- Chế độ bàn phím chỉ nhận khi trang đang được chọn. Chế độ cổng COM nhận cả khi đang làm việc ở cửa sổ khác.
- Cắm vào máy tính đang mở **Quầy lễ tân** hoặc trang bất kỳ của Ban quản lý, quét là ghi, không cần bấm vào ô nào.
- **Tự động**: khách chưa vào thì ghi vào, đang ở trong thì ghi ra. Hai máy quét ở hai lối thì đặt **Chỉ vào** và **Chỉ ra** trên từng máy tính.
- Ở chế độ Tự động, quét lại trong vòng 1 phút sau khi vào không bị ghi thành ra. Khách ra ngay thì bấm **Ghi ra** trong danh sách. Ở chế độ Chỉ vào / Chỉ ra, quét dính trong 8 giây chỉ tính một.
- Mã chỉ gồm chữ số nên bộ gõ tiếng Việt không làm sai. Thử máy quét bằng nút **Kiểm tra máy quét** ở trang Khách ra vào hoặc **Cài đặt**.
- Đọc được: mã QR ra vào (`/pass/...`), QR check-in của khách có tài khoản, mã `K-1234`, `CI-XXXX`.

## Vòng đời một lượt khách

Chờ duyệt (nếu toà nhà bật duyệt) → Đã cấp mã → Đang trong toà nhà → Đã checkout. Ngoài ra: Từ chối, Thu hồi, Hết hạn.
Quên quét ra thì cuối ngày hệ thống tự đóng và ghi "Chưa checkout".

## Barrier (gói nâng cấp)

Xanh24 mở tính năng `barrier` và hạ tầng `gate` cho toà nhà ở `/sb/admin`, Ban quản lý bật ở **Gói tính năng**, rồi thêm cổng ở **Cài đặt** để lấy khoá.

```
POST /api/barrier/scan
X-Gate-Key: <khoá của cổng>
{"qr": "<nội dung mã>", "scan_id": "<số duy nhất của lần quét>", "direction": "in|out"}
→ {"ok": true, "open": true, "direction": "in", "reason": "", "name": "...", "unit": "...", "floor": "..."}
```

- `open` quyết định mở hay không. Chiều ra luôn mở, kể cả mã lỗi.
- Gửi lại cùng `scan_id` không bị tính hai lần.
- `direction` chỉ cần với cổng hai chiều.
- Mất mạng: cổng giữ các lần quét rồi gửi `{"scans": [{"qr", "scan_id", "at"}]}` khi có mạng (tối đa 200 lượt một lần).
- Bộ điều khiển phải tự mở khi có báo cháy hoặc mất điện. Phần mềm không thay được việc này.

## Quảng cáo

Ban quản lý cho ý kiến, Xanh24 duyệt cuối ở `/admin` vì từ chối nghĩa là phải hoàn tiền cho khách.

## Kiểm thử

`python tests/test_console.py`
