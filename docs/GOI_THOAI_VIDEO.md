# Gọi thoại, gọi video giữa người thân, bạn bè

Máy chủ: `server/mai_call.py`. Trang gọi: `web/js/x24-call.js`. Chạy cùng mục Người thân & bạn bè (`XANH24_CARE=1`); tắt riêng bằng `XANH24_CALL=0`.
Chỉ hai người, đã kết bạn hoặc đang có quan hệ chăm sóc. Tiếng và hình đi thẳng giữa hai máy (WebRTC). Máy chủ không nghe, không lưu.

## Cách 1: dùng lại màn hình gọi có sẵn (WebView)
```html
<script>window.X24_TOKEN = "...";</script>  <!-- bỏ qua nếu trang đã lưu mã đăng nhập như xanh24.com -->
<script src="https://www.xanh24.com/js/x24-call.js"></script>
```
- `X24Call.start(uid, true | false, "Tên")`: gọi video hoặc gọi thoại.
- `X24Call.ring(callId)`: đổ chuông, hiện Nghe / Từ chối. `X24Call.ring(callId, {answer: true})`: nghe luôn.
- Sự kiện `x24call` ở `window`, `detail.on`: `true` thì app nhả micro (ngừng nghe "Mai ơi"), `false` thì dùng lại được.
- API gọi đường dẫn tương đối, nên trang phải nằm trên xanh24.com.
- Android: quyền `CAMERA`, `RECORD_AUDIO`, `MODIFY_AUDIO_SETTINGS`; `WebChromeClient.onPermissionRequest` cấp camera, micro cho xanh24.com; `mediaPlaybackRequiresUserGesture = false`.

## Biết có cuộc gọi đến
- `GET /api/public/care/unread` trả `call: {id, name, video}` khi đang đổ chuông, không thì `null`. Chuông kéo dài 45 giây nên cần hỏi ít nhất 10 giây một lần.
- Trình duyệt nhận thêm Web Push, nhắc lại 7 giây một lần: `{t, b, g: "call-<id>", call, video, dk}`; hết chuông thì `{stop: true}`.

## Cách 2: tự viết màn hình gọi
Mọi lệnh ở dưới `/api/public/care/call`, kèm `Authorization: Bearer <mã đăng nhập>`.

| Lệnh | Gửi | Trả |
|---|---|---|
| `POST /` | `{uid, video}` | `{id, k, ice, ring}`; máy bận: `{status: "ended", reason: "busy"}`; người kia đang gọi mình: `{incoming: id}` |
| `GET /<id>?k=&after=` | | `{status: ringing / active / ended, reason, video, name, out, here, sig: [{id, kind, data}]}` |
| `POST /<id>/answer` | `{}` | `{k, ice, video, name}`; 409 nếu đã nghe trên máy khác hoặc đã hết |
| `POST /<id>/sig` | `{k, items: [{kind, data}]}` | `{ok}` |
| `POST /<id>/end` | `{k, reason?}` hoặc `{dk}` | `{ok}` |

- `k` là mã riêng của máy đang gọi. Hỏi `GET` kèm `k` vừa lấy tin vừa giữ máy: máy gọi đi im 15 giây thì thôi đổ chuông, đang nói mà im 90 giây thì đóng cuộc gọi.
- Máy gọi đi tạo `offer` có đủ audio và video (tắt camera thì vẫn giữ đường video), máy nghe trả `answer`. `kind`: `offer {sdp}`, `answer {sdp}`, `ice` (RTCIceCandidateInit), `restart` (máy nghe xin nối lại). `sig` chỉ trả sau khi đã nghe máy.
- Kênh dữ liệu thoả thuận trước, `id: 0`, nhãn `x24`: `{cam, mic}` báo camera, micro đang bật; `{bye: 1}` là tắt máy.
- `reason`: `done`, `declined`, `missed`, `cancel`, `busy`, `lost`, `failed`.

## Mạng chặn nối thẳng
Chưa đặt khoá thì chỉ có STUN: phần lớn cuộc gọi Wi-Fi nối được, một số mạng 4G và mạng cơ quan thì không. Đặt `CF_TURN_KEY_ID` và `CF_TURN_API_TOKEN` (Cloudflare, Realtime, TURN) để cuộc gọi đi vòng qua máy chuyển tiếp khi cần.

## Khi máy người nhận không reo

- Nhật ký Vercel: `x24 push: cuộc gọi N đã hiện trên máy…` nghĩa là máy đã hiện thông báo. Không có dòng này mà cuộc gọi nhỡ thì thông báo không tới máy (điện thoại chặn Chrome chạy nền, tiết kiệm pin, tắt thông báo).
- `mai call: TURN HTTPError 401…` nghĩa là Cloudflare từ chối khoá. Mã khoá (Turn Token ID) là 32 ký tự 0-9 a-f; khoá bí mật bắt đầu bằng `k1`, loại cũ là 64 ký tự 0-9 a-f. Không dùng API token chung của tài khoản Cloudflare.
- Người dùng tự kiểm tra: mục Người thân & bạn bè, nút "Thử chuông".
- Trang vừa mở, khách chưa chạm: trình duyệt không cho trang kêu, nên thông báo của máy kêu thay.
