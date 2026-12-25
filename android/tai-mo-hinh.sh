#!/usr/bin/env bash
# Tải mô hình nghe tiếng Việt của Vosk (vosk-model-small-vn-0.4, 32 MB, giấy phép Apache 2.0) cho app "Xanh24 Go! Cho ông bà".
# Mô hình chạy ngay trên máy để chờ câu "Mai ơi". Không để trong repo vì nặng. Mã băm lệch thì dừng, không đóng gói tệp lạ vào app.
set -euo pipefail
OUT="$(cd "$(dirname "$0")" && pwd)/mai/src/main/assets/vi.zip"
SHA=efe5c8494212110471a79befc48c79da679e5b1fc52a4ffb500222ff86d622e5
if [ -f "$OUT" ] && echo "$SHA  $OUT" | sha256sum -c --status; then echo "Đã có mô hình"; exit 0; fi
mkdir -p "$(dirname "$OUT")"
curl -fsSL --retry 5 --retry-delay 5 --retry-all-errors -o "$OUT.tmp" https://alphacephei.com/vosk/models/vosk-model-small-vn-0.4.zip
echo "$SHA  $OUT.tmp" | sha256sum -c -
mv "$OUT.tmp" "$OUT"
