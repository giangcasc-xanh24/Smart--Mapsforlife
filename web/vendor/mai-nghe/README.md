Bộ nghe hai tiếng "Mai ơi" ngay trên trình duyệt, dùng bởi `/js/mai-wake.js`.

- `nghe.*.js.txt`: phần worker của vosk-browser 0.0.8 (Apache-2.0, https://github.com/ccoreilly/vosk-browser), chỉ sửa một chỗ: không lưu mô hình vào IndexedDB.
- `vi.*.bin`: mô hình `vosk-model-small-vn-0.4` (Apache-2.0, https://alphacephei.com/vosk/models), đã thu từ 33 MB còn 18 MB bằng `tools/mai_nghe/thu_gon.py`
  (bỏ văn phạm chung 25 MB, vì ở đây chỉ nghe một danh sách từ cho trước). Thêm từ vào danh sách nghe trong `mai-wake.js` thì phải chạy lại lệnh đó với từ mới.

Tệp cắt nhỏ dưới 4 MB vì máy chủ Vercel giới hạn mỗi lần trả lời 4,5 MB.
