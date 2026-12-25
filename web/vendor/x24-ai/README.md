AI chạy ngay trên máy người dùng cho trang `/xac-thuc` và phần nhận giọng của Mai, dùng bởi `/js/x24-ai.js` (luồng riêng). Chỉ tải khi người dùng bật.

- `ort.*`: onnxruntime-web 1.20.1 (MIT, https://github.com/microsoft/onnxruntime), bản wasm một luồng; tệp wasm nén gzip.
- `giong.*.bin`: đúng tệp `android/mai/src/main/assets/voice.ort` (CAM++ của 3D-Speaker, Apache-2.0), xem `android/tools/voice_model.py`.
- `mat.bin`: YuNet `face_detection_yunet_2023mar.onnx` (MIT, https://github.com/opencv/opencv_zoo): tìm khuôn mặt và 5 điểm mắt, mũi, miệng. Không nhận dạng là ai.

Tệp cắt nhỏ dưới 4 MB vì máy chủ Vercel giới hạn mỗi lần trả lời 4,5 MB.
