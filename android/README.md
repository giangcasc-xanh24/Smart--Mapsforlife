# Xanh24 Go! Kiosk (Android)

Ứng dụng mới cho màn hình quảng cáo Xanh24, thay hẳn app kiosk cũ (`com.xanh24.mapsforlife.kiosk`).
Gói `com.xanh24.go.kiosk`, khoá ký mới. Mỗi màn hình gỡ app cũ và cài app này một lần; sau đó tự cập nhật hằng ngày.

| | LCD cảm ứng (Android 11) | LED ngoài trời (Android box) |
|---|---|---|
| Nội dung | Trang kiosk Maps for Life (WebView, chỉ tên miền Xanh24) | Màn chờ + QR mời đặt quảng cáo (trình phát quảng cáo: giai đoạn 2) |
| Menu kỹ thuật | Chạm nhanh 5 lần góc trên phải + PIN | Giữ phím MENU trên điều khiển + PIN |

## Giai đoạn 1 đã có
- Ghép nối: màn hiện mã 6 số, admin nhập ở `/admin → Đội màn hình`, chọn màn và loại LCD/LED.
- Danh tính: khoá EC P-256 trong Android Keystore; mọi yêu cầu ký ECDSA, chống gửi lại (giờ + nonce). Thu hồi từ xa.
- Heartbeat 60 giây: phiên bản, RAM, bộ nhớ, mạng, Device Owner, khoá màn. Nhật ký sự kiện (mở menu, sai PIN, cập nhật…).
- PIN menu kỹ thuật riêng từng màn (admin đặt), kiểm tra được khi mất mạng, khoá 5 phút sau 5 lần sai.
- Tự cập nhật: kiểm tra khi khởi động và mỗi ngày trong khung 2–4 giờ sáng; kiểm SHA-256 và chứng chỉ ký trước khi cài.
- Device Owner: khoá màn (Lock task), tắt thanh trạng thái, chặn khởi động an toàn, làm màn hình chính.
- QR “Quét để đặt quảng cáo” mở `xanh24.com/partner/?screen=<mã>&src=qr`.

## Lắp đặt một màn hình
1. Gỡ app kiosk cũ (nếu có).
2. **Khuyến nghị — Device Owner** (cập nhật im lặng, khoá chặt): reset máy về cài đặt gốc, không thêm tài khoản Google,
   bật gỡ lỗi USB, cắm máy tính rồi:
   ```
   adb install Xanh24-Go-Kiosk-<phiên bản>.apk
   adb shell dpm set-device-owner com.xanh24.go.kiosk/.AdminReceiver
   ```
   Không làm bước này thì app vẫn chạy, nhưng mỗi lần cập nhật Android sẽ hỏi xác nhận trên màn và khách có thể thoát app.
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
Trình phát quảng cáo gốc + lưu offline + đếm lượt phát có ký (2), đưa bản đồ/định vị/bàn phím ảo của app cũ vào LCD (3),
lệnh từ xa, chụp màn hình, lịch bật/tắt, cảnh báo (4), thí điểm rồi nhân rộng (5).
