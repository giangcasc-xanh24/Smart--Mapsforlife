# Vosk gọi thư viện C qua JNA theo tên lớp / tên hàm
-keep class com.sun.jna.** { *; }
-keep class org.vosk.** { *; }
-dontwarn java.awt.**
# ONNX Runtime gọi ngược từ C vào lớp Java
-keep class ai.onnxruntime.** { *; }
