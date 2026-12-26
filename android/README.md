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

## Xanh24 Go! Cho ông bà (điện thoại, máy tính bảng, đồng hồ Wear OS)
- Module riêng `android/mai`, gói `com.xanh24.go.mai`, mã trên kho phát hành `go-mai`, số phiên bản `android/VERSION_MAI`, chung khoá ký. Bật phía máy chủ bằng `XANH24_MAI_APP=1` (cần `XANH24_CARE=1`).
- Điện thoại, máy tính bảng: trang `/mai-oi/` (`web/mai/`) trong WebView. Trang và app nói chuyện qua kênh `X24MaiPort`, chỉ mở cho khung chính của xanh24.com. Đồng hồ không có WebView nên màn hình viết thẳng trong `WatchActivity.kt`.
- **"Mai ơi"** nghe ngay trên máy (Vosk + mô hình `vosk-model-small-vn-0.4`, tải lúc build bằng `android/tai-mo-hinh.sh`). Trước khi nghe câu gọi không có tiếng nào rời khỏi máy. Sau đó câu hỏi được đổi thành chữ bằng bộ nhận giọng nói của máy (thường là của Google), máy không có thì gửi đoạn ghi âm tới `/api/public/mai/stt`.
  Thử ngày 25/12/2026 bằng giọng máy đọc (18 giọng), độ nhạy 3, phòng yên: gọi 85 lần thưa 82; 15 phút đọc văn bản tiếng Việt thưa nhầm 2 lần. Tiếng ồn lớn (10 dB): thưa 36 trên 85. "Máy ơi" gần như luôn bị nhầm. Chưa thử bằng giọng người thật.
  26/12/2026: người dùng báo Mai hiện lên vì tiếng động. Từ go 0.6.1, mai 0.9.1 và trên web: nghi là gọi thì nghe lại 2,5 giây vừa rồi bằng bộ nhận mới, chỉ thưa khi hai tiếng liền nhau, "ơi" rõ và đủ dài (`WakeMatch.sure`, `mai-wake.js` `sure`).
  Đo trên máy tính, trước → sau: 2.000 đoạn tiếng động ESC-50 (167 phút) bật nhầm 114 → 1; 72 phút người đọc tiếng Việt (FLEURS dev) 24 → 0; 180 phút FLEURS test còn 1; gọi thật bằng giọng máy đọc (67 giọng) thưa 413 → 392 trên 469, có tiếng ồn 8 dB 105 → 86 trên 235. "Mày ơi" vẫn hay bị nhầm. Chưa thử bằng giọng người thật.
- **Nhận giọng chủ nhân** (`Voice.kt`, tự chọn bật lúc cài máy): so giọng ngay trên máy bằng CAM++ thu gọn (`assets/voice.ort`, tạo bằng `android/tools/voice_model.py`) và `onnxruntime-mobile`. Dấu giọng và mã số chỉ nằm trong bộ nhớ riêng của app, gỡ máy là xoá. Khi bật, app tự ghi câu hỏi và gửi `/api/public/mai/stt` thay vì dùng bộ nhận giọng của máy.
  Giọng lạ: trang hỏi Mai như khách không đăng nhập, nên máy chủ không có gì riêng để lộ; dấu hiệu nguy cấp vẫn báo người nhà. Đúng giọng mà hỏi việc tiền bạc, hồ sơ sức khoẻ thì hỏi thêm mã số.
  Đo 25/12/2026 trên bộ ghi âm VIVOS (65 người, tiếng sạch, cùng buổi ghi, người lạ cùng giới): câu 1,5 đến 2,5 giây từ chối nhầm và nhận nhầm đều quanh 1 đến 2%; phòng ồn từ chối nhầm 2 đến 6%. Chưa đo người già, người cùng nhà, máy thật. Không chống được giọng phát lại từ máy ghi âm.
  Bản phát hành của app này nằm ở GitHub Releases (ai cũng tải được, không giới hạn lượt), không ở kho Supabase như app màn hình.
- **Gọi thoại, gọi video với người nhà** qua mạng, không cần SIM: trang dùng `web/js/x24-call.js` (docs/GOI_THOAI_VIDEO.md). Nói "gọi video cho Lan" là nối máy luôn. Có người gọi tới thì trang hỏi `/api/public/mai-app/ring` 8 giây một lần; app ở phía sau thì `EarService` hỏi thay rồi hiện Mai lên, hoặc hiện thông báo có chuông.
  Điện thoại thường đang tắt màn và không cắm sạc thì Android cho máy ngủ, nên có thể không đổ chuông. Máy riêng cho Mai thì luôn đổ chuông khi có mạng.
- Chỉ đường, tìm quanh đây: vị trí lấy ở `Place.kt`, chỉ khi được hỏi; đường đi lấy từ `/api/public/route`, dẫn từng bước mở Google Maps.
- Cập nhật: máy theo bản chính thức; chưa có bản chính thức, hoặc máy chạy bản thử mới hơn, thì theo bản thử mới nhất. Tự cài lúc 1 đến 5 giờ sáng khi Android cho cài im lặng, còn lại app hiện nút Cập nhật.
- Gắn máy: bấm "Đăng nhập trên máy này" trong app, hoặc con cháu quét mã QR / nhập 6 số đang hiện rồi chọn người dùng; máy giữ một khoá riêng thay cho đăng nhập. Gỡ máy ở mục Người thân & bạn bè là khoá hết tác dụng.
- **Máy riêng cho Mai**: Mai là màn hình chính, màn luôn mở, ban đêm tự tối. Khoá hẳn ứng dụng khác: Device Owner `adb shell dpm set-device-owner com.xanh24.go.mai/.AdminReceiver`, hoặc trong Cài đặt của Mai chọn "Khoá các ứng dụng khác" (ghim màn hình, bật lại máy thì phải mở Mai lại).
- Đồng hồ: bật gỡ lỗi qua Wi-Fi trên đồng hồ, `adb connect <IP>` rồi `adb install Xanh24-…apk`. Bản đầu chạm để nói, chưa phát hiện ngã.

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

## Xanh24 Go! (app cho mọi người, điện thoại và máy tính bảng)
- Nhắc sạc pin (`Charge.kt`, mức nhắc chung với app Cho ông bà ở `chung/kotlin/LowBattery.kt`): app đang mở thì trang tự nói và nhắn (`web/js/x24-batt.js`); app cất hoặc đóng thì thông báo + giọng tiếng Việt của máy (máy để rung, im lặng thì chỉ thông báo). Đã đóng thì dựa vào JobScheduler, 15 phút một lần hoặc thưa hơn khi máy ngủ; một số hãng chặn hẳn app chạy nền. Chưa thử trên máy thật.
- Zing MP3 (`chung/kotlin/Zing.kt`): gửi lệnh chuẩn `MEDIA_PLAY_FROM_SEARCH` cho `com.zing.mp3`; app đó không nhận thì mở app và chép sẵn tên bài; chưa cài thì ra trang tìm của Zing. Zing không có cổng kết nối công khai, không dùng các API dò ngược.
- Module riêng `android/go`, gói `com.xanh24.go.app`, mã trên kho phát hành `go-app`, số phiên bản `android/VERSION_GO`, chung khoá ký. Tải ở tab Tiện ích (`/tien-ich`, `/tien-ich/tai/xanh24-go.apk`), tệp nằm ở GitHub Releases (tag `go-<phiên bản>`).
- App mở xanh24.com (bắt đầu ở `/kham-pha`) trong WebView, nên sửa web là app đổi theo, không cần phát hành lại. Trang nhận ra app qua `Xanh24GoApp/<phiên bản>` trong user agent; **không** đặt `X24Android`, `X24Go` (hai tên đó nghĩa là kiosk).
- App lo phần máy: quyền micro, camera, vị trí (chỉ cho xanh24.com, chỉ hỏi lúc dùng tới), chọn tệp, lưu ảnh QR, chia sẻ, mở Grab, gọi điện, trình duyệt; nút Quay lại (gọi `window.x24Back()` của `web/js/x24-tabbar.js` trước khi lùi trang); màn Chưa có mạng.
- Tự cập nhật (`Updater.kt`, `UpdateJob`): khoảng 3 giờ sáng hỏi `/api/public/tien-ich/ban-moi`, có bản mới thì tải, kiểm SHA-256 và chứng chỉ ký rồi cài, không hỏi. Điều kiện: Android 12 trở lên, người dùng đã bật "Cho phép từ nguồn này" một lần (app xin khi có bản mới đầu tiên), app không ở trước mặt, không đang gọi. Đang dùng dữ liệu di động thì chờ Wi-Fi tối đa 3 ngày. Giờ chạy do Android quyết nên có thể trễ. Android 11 trở xuống luôn đòi người bấm xác nhận.
  - **targetSdk phải nâng theo đời Android** thì mới được cài không hỏi: [tài liệu](https://learn.microsoft.com/en-us/dotnet/api/android.content.pm.packageinstaller.sessionparams.setrequireuseraction?view=net-android-34.0) ghi Android 15 cần từ 33; Android 16 cần 34, Android 17 cần 35 là theo nguồn không chính thức. `android/go` đang là 34.
- Gọi "Mai ơi" khi app đã đóng, màn hình tắt (`EarService.kt`): từ 0.6 mở app là tự bật (hỏi quyền micro, thông báo một lần; bộ nghe tự tải ngầm), tắt bằng nút dưới ô chat hoặc trên thông báo, đã tắt thì không tự bật lại. Bộ nghe chung với app Cho ông bà (`chung/kotlin/{Ear,WakeMatch,Quiet}.kt`); mô hình 18 MB tải lúc bật (`EarPack.kt`, cùng tệp với `web/vendor/mai-nghe`, đổi tệp thì đổi mã băm). Trong app, trang không tự nghe nữa mà để app nghe: app gọi `window.x24Wake()` (`x24-tabbar.js`), trang mở ô chat và nghe câu hỏi; trang báo app lúc đang dùng micro hoặc Mai đang nói.
  - Máy đang khoá: `LockActivity` mở `/mai-nghe` trên màn khoá, không gửi tài khoản, chỉ hỏi chuyện chung; việc riêng phải mở khoá.
  - Cần quyền hiện trên ứng dụng khác để tự hiện lên; thiếu thì hiện thông báo để chạm. Sau khi bật máy hoặc cập nhật, app mở lên một lát để bật lại micro rồi tự lui (Android không cho bật micro từ nền). Chưa thử trên máy thật.
- Chưa có: báo tin nhắn, cuộc gọi khi app đang đóng (WebView không có thông báo đẩy).
- Ảnh khởi động `res/drawable-nodpi/khoi_dong.webp`; biểu tượng là ảnh đại diện của Mai.
- Nhạc, phim của Mai trong app: `android/chung/kotlin/Stage.kt` (dùng chung với "Cho ông bà") lo toàn màn hình, độ sáng và khung nổi khi sang ứng dụng khác. YouTube không cho phát khi khuất hình, nên tắt màn hình hoặc đóng khung nổi thì nhạc tạm dừng.
- "Tắt màn hình", "Khoá máy": `android/chung/kotlin/Lock.kt` (chung hai app) gọi `DevicePolicyManager.lockNow()`. Cần quyền Quản trị thiết bị, app hỏi một lần ở lần dùng đầu, chỉ khai `force-lock`. Hệ quả: lần mở khoá kế tiếp Android đòi PIN hoặc hình vẽ thay cho vân tay; muốn gỡ app phải tắt quyền này trước. Android 15 trở lên có thể chặn quyền này với app tải từ web cho tới khi cho phép "cài đặt bị hạn chế" trong Thông tin ứng dụng. Trang báo mức `scr` 3 (đã có quyền) hoặc 4 (còn phải hỏi) để Mai trả lời đúng. Chưa thử trên máy thật.
