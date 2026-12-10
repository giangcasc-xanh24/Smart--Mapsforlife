# Xanh24 Go! Kiosk (Android)

Ứng dụng mới cho màn hình quảng cáo Xanh24, thay hẳn app kiosk cũ (`com.xanh24.mapsforlife.kiosk`).
Hai ứng dụng riêng từ cùng mã nguồn, cùng khoá ký mới. Mỗi màn hình gỡ app cũ và cài app đúng loại một lần; sau đó tự cập nhật hằng ngày.

| App | Gói | Dành cho |
|---|---|---|
| **Xanh24 Go! Kiosk** | `com.xanh24.go.kiosk` | Màn LCD cảm ứng (Android 11) |
| **Xanh24 Go! Kiosk LED** | `com.xanh24.go.kiosk.led` | Android box của màn LED ngoài trời (vd TV98 Pro), chỉ phát quảng cáo |
| **Xanh24 Go! SB** | `com.xanh24.go.sb` | Kiosk cảm ứng tại sảnh toà nhà văn phòng (Smart Building), màn dọc mặc định |

App LED: không có bản đồ / trang web tương tác, chỉ trình phát quảng cáo + QR; menu kỹ thuật mở bằng remote
(giữ MENU, giữ OK ~5 giây, hoặc bấm BACK 5 lần trong 3 giây), PIN nhập bằng bàn phím số chọn bằng mũi tên.
Chỉ ghép được loại LED. Không dùng thư viện native nên chạy cả box ARM 32 bit lẫn 64 bit, Android 7 trở lên.

| | LCD cảm ứng (Android 11) | LED ngoài trời (Android box) |
|---|---|---|
| Nội dung | Trang kiosk Maps for Life (WebView, chỉ tên miền Xanh24) | Trình phát quảng cáo gốc (ảnh/video/trang Go!), QR mời đặt quảng cáo ở góc |
| Menu kỹ thuật | Chạm nhanh 5 lần góc trên phải + PIN (màn SB lắp ngược: menu → "Xoay màn hình 180°") | Giữ phím MENU trên điều khiển + PIN |

## Giai đoạn 1 đã có
- Ghép nối: màn hiện mã 6 số, admin nhập ở `/admin → Đội màn hình`, chọn màn và loại LCD/LED.
- Danh tính: khoá EC P-256 trong Android Keystore; mọi yêu cầu ký ECDSA, chống gửi lại (giờ + nonce). Thu hồi từ xa.
- Heartbeat 60 giây: phiên bản, RAM, bộ nhớ, mạng, Device Owner, khoá màn. Nhật ký sự kiện (mở menu, sai PIN, cập nhật…).
- PIN menu kỹ thuật riêng từng màn (admin đặt), kiểm tra được khi mất mạng, khoá 5 phút sau 5 lần sai.
- Tự cập nhật: kiểm tra khi khởi động và mỗi ngày trong khung 2–4 giờ sáng; kiểm SHA-256 và chứng chỉ ký trước khi cài.
- Device Owner: khoá màn (Lock task), tắt thanh trạng thái, chặn khởi động an toàn, làm màn hình chính.
- QR “Quét để đặt quảng cáo” mở `xanh24.com/partner/?screen=<mã>&src=qr`.

## Giai đoạn 2 đã có
- Danh sách phát có ký `/api/device/v1/playlist`: quảng cáo đã duyệt của màn này + lịch 24 giờ tới.
- LED: trình phát gốc. Ảnh/video tải sẵn về máy (HTTPS, tối đa 300 MB/tệp) nên phát tiếp khi mất mạng;
  trang Go! (`/go/play/<id>?dev=<mã>&player=native`) phát khi có mạng. Không có quảng cáo → màn chờ QR lớn.
- Mỗi lượt phát (đủ ≥ 3 giây và ≥ nửa thời lượng) được ghi với mã sự kiện ngẫu nhiên, gửi lô có ký `/api/device/v1/plays`;
  mất mạng giữ tối đa 7 ngày. Lượt của chiến dịch Go! vào thẳng báo cáo Partner (gửi lại không đếm đôi).
- LCD: chế độ chờ của trang kiosk báo từng quảng cáo đã hiển thị qua cầu nối `X24Go` → app ghi lượt phát có ký.
- Admin → Đội màn hình: lượt phát 24 giờ qua, số lượt chờ gửi, đang phát gì.
- Cập nhật thủ công (dự phòng): menu kỹ thuật → "Kiểm tra cập nhật ngay"; hoặc tải APK ở trang /download và cài đè.

## Xanh24 Go! SB (Smart Building)
- Số phiên bản riêng ở `android/VERSION_SB` (vd 0.1.0 → tệp `Xanh24-Go-SB-0.1.0.<số build>.apk` trên /download), cùng khoá ký và cơ chế tự cập nhật.
- App chạy trang `/sb/kiosk/?b=<toà nhà>&device=<mã màn>` trong WebView: màn chờ quảng cáo, danh bạ theo tầng, chỉ đường, sự kiện,
  thông báo BQL, lễ tân ảo, QR đặt quảng cáo; thông báo khẩn che mọi quảng cáo. Màn dọc mặc định, màn ngang đặt theo từng màn.
- Hồ sơ toà nhà: `server/sb_data/buildings/<slug>.json` (Ocean Park là toà đầu tiên, màn `OP-01`). Máy chủ: `server/sb.py`, bật CSDL bằng `XANH24_SB=1`
  (bảng `sb_*`, SQL xem trước ở `server/migrations_main/0003_sb.sql`). Quản trị BQL: `/sb/admin/`. Sự kiện xanh24.com: `XANH24_SB_EVENTS_URL` (JSON).
- Ghép nối: Đội màn hình → chọn loại **SB**. Device Owner: `adb shell dpm set-device-owner com.xanh24.go.sb/com.xanh24.go.kiosk.AdminReceiver`.

## Lắp đặt một màn hình
1. Gỡ app kiosk cũ (nếu có).
2. **Khuyến nghị — Device Owner** (cập nhật im lặng, khoá chặt): reset máy về cài đặt gốc, không thêm tài khoản Google,
   bật gỡ lỗi USB, cắm máy tính rồi:
   ```
   adb install Xanh24-Go-Kiosk-<phiên bản>.apk
   adb shell dpm set-device-owner com.xanh24.go.kiosk/.AdminReceiver
   # app LED trên Android box:
   adb shell dpm set-device-owner com.xanh24.go.kiosk.led/com.xanh24.go.kiosk.AdminReceiver
   ```
   Android box: bật gỡ lỗi USB/mạng trong Cài đặt → Tuỳ chọn nhà phát triển, rồi `adb connect <IP của box>` qua Wi-Fi/LAN.
   Nếu báo "already several accounts", gỡ mọi tài khoản trong Cài đặt rồi chạy lại.
   Không làm bước này thì app vẫn chạy, nhưng mỗi lần cập nhật Android sẽ hỏi xác nhận trên màn và khách có thể thoát app
   (app chỉ dùng được "ghim màn hình" của Android: chặn phần lớn thao tác nhưng không chắc chắn bằng Device Owner).
   Khi là Device Owner, app khoá: không kéo thanh thông báo/cài đặt nhanh, không Home/đa nhiệm/menu nguồn, không mở app khác.
   Kỹ thuật viên vào Cài đặt Android bằng menu kỹ thuật (PIN); quay lại kiosk là tự khoá lại.
   Máy chưa có tài khoản nào (Cài đặt → Tài khoản trống) thì đặt Device Owner được ngay, không cần reset.
   Kiểm tra: `/admin → Đội màn hình`, cột phiên bản ghi "Device Owner · khoá màn".
3. Tải APK ở `https://www.xanh24.com/download` (cần PIN), mở app, đọc mã 6 số trên màn.
4. Ở `/admin → Đội màn hình → Ghép nối màn hình`: nhập mã, chọn màn (CG-xx…), chọn LCD hoặc LED.
5. Bấm “Quản lý” trên dòng của màn đó và đặt PIN menu kỹ thuật.

## Build
CI: `.github/workflows/go-kiosk.yml` (build mọi nhánh; nhánh main + đủ secrets thì ký và đăng bản phát hành kênh thử nghiệm).
Máy cá nhân: `cd android && gradle assembleDebug` (cần Android SDK 34, JDK 17).

### Khoá ký và secrets (chủ dự án làm một lần)
1. Chạy `tools/kiosk/new-keystore.sh` (macOS/Linux) trên máy của mình, cất file `.jks` + mật khẩu ở hai nơi an toàn.
   Trên Windows (PowerShell): `keytool -genkeypair -v -keystore xanh24-go-kiosk.jks -storetype PKCS12 -alias xanh24-go-kiosk -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=Xanh24 Go! Kiosk, O=Xanh24, C=VN"`
   rồi chép base64: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("$PWD\xanh24-go-kiosk.jks")) | Set-Clipboard`.
   CI tự bỏ dấu cách/xuống dòng thừa khi dán.
2. GitHub → Settings → Secrets and variables → Actions:
   - `X24_KEYSTORE_B64`, `X24_KEYSTORE_PASSWORD` (và `X24_KEY_PASSWORD` nếu khác)
   - `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` (service role, chỉ để CI tải file lên bucket riêng tư)
   - `XANH24_RELEASE_TOKEN` (chuỗi ngẫu nhiên ≥ 32 ký tự, đặt giống biến môi trường trên máy chủ)
3. Supabase → Storage: tạo bucket **riêng tư** `kiosk-releases`.
4. Máy chủ (Vercel hoặc máy chủ thuê): `XANH24_DEVICE_V1=1`, `XANH24_RELEASE_TOKEN`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`.
   Trên máy chủ thuê có thể bỏ Supabase: tải APK thẳng lên `POST /api/admin/releases` (trường `apk`), file nằm ở `XANH24_DATA_DIR/releases`.

## Còn làm ở các giai đoạn sau
Cổng Partner chọn màn theo danh sách Đội màn hình thay cho mã cố định CG-xx (2b), xuất trang Go! thành video để phát offline (2b), đưa bản đồ/định vị/bàn phím ảo của app cũ vào LCD (3),
lệnh từ xa, chụp màn hình, lịch bật/tắt, cảnh báo (4), thí điểm rồi nhân rộng (5).
