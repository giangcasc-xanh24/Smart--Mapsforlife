# Mời người trong danh bạ tham gia, kết bạn

Máy chủ: `server/mai_care.py` (`friend_invite`, `friend_link`). Trang: `invite()` trong `web/js/mai-care.js`.

## Nguyên tắc
- Người dùng tự chọn từng người. Không đọc, không tải cả danh bạ lên máy chủ.
- Máy chủ chỉ nhận số điện thoại của người được chọn, dùng xong bỏ. Tên ở lại trên máy.
- Không báo số nào đã có tài khoản. Số có tài khoản nhận lời mời kết bạn trong ứng dụng.
- Tin nhắn mời do chính người dùng bấm gửi từ máy họ. Máy chủ không tự gửi SMS cho người chưa đồng ý nhận.

## API (kèm `Authorization: Bearer`)
| Lệnh | Gửi | Trả |
|---|---|---|
| `POST /api/public/care/friends/invite` | `{tels: [["0912…", "số thứ hai"], …]}`, tối đa 30 người | `{name, people: [{url} / {friend: true} / {bad: true}]}` đúng thứ tự gửi lên |
| `POST /api/public/care/friends/invite` | `{}` | `{name, url}`: link chung để chia sẻ |
| `GET /api/public/care/friends/link/<mã>` | | `{name}`: ai mời; link mời thì chưa đăng nhập cũng xem được |
| `POST /api/public/care/friends/link/<mã>` | | `{uid, name, wait}`; `wait`: chờ người mời đồng ý |

Link riêng (có `tels`) dùng một lần, mở là thành bạn. Link chung dùng nhiều lần, người mở gửi lời mời và chủ link phải đồng ý. Cả hai có hạn 30 ngày.

## App Android
Trong WebView, Chrome không mở được trình chọn danh bạ. App gắn vào trang ngoài cùng:
```js
window.X24Contacts = { pick: () => Promise /* [{name: "Lan", tel: ["0912…"]}], [] nếu bỏ qua */ };
```
Nên dùng `Intent.ACTION_PICK` với `ContactsContract.CommonDataKinds.Phone.CONTENT_URI`: chọn từng người, không cần quyền `READ_CONTACTS`. App cũng cần mở link `sms:` bằng `Intent.ACTION_SENDTO` trong `shouldOverrideUrlLoading`.
