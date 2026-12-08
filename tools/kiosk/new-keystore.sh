#!/usr/bin/env bash
# Tạo khoá ký phát hành MỚI cho Xanh24 Go! Kiosk. Chạy trên máy của chủ dự án (cần Java/keytool).
# Kết quả: xanh24-go-kiosk.jks + dòng base64 để dán vào GitHub Secret X24_KEYSTORE_B64.
# CẤT GIỮ file .jks và mật khẩu ở nơi an toàn (2 bản sao). Mất khoá = các màn hình không nhận bản cập nhật mới.
set -euo pipefail
OUT="${1:-xanh24-go-kiosk.jks}"
[ -e "$OUT" ] && { echo "Đã có $OUT — không ghi đè."; exit 1; }
read -rsp "Mật khẩu khoá (≥ 16 ký tự): " PW; echo
[ ${#PW} -ge 16 ] || { echo "Mật khẩu quá ngắn"; exit 1; }
keytool -genkeypair -v -keystore "$OUT" -storetype PKCS12 -alias xanh24-go-kiosk -keyalg RSA -keysize 4096 \
  -validity 10000 -storepass "$PW" -keypass "$PW" \
  -dname "CN=Xanh24 Go! Kiosk, O=Cong ty TNHH Cong nghe va Truyen thong Xanh24, C=VN"
echo
echo "Dán nội dung sau vào GitHub → Settings → Secrets → Actions → X24_KEYSTORE_B64:"
base64 < "$OUT" | tr -d '\n'; echo
echo "Và đặt X24_KEYSTORE_PASSWORD = mật khẩu vừa nhập."
