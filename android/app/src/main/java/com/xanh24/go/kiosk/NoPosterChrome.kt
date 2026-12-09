package com.xanh24.go.kiosk

import android.graphics.Bitmap
import android.webkit.WebChromeClient

/**
 * WebView mặc định vẽ một nút ▶ lớn (poster mặc định) khi video chưa có khung hình đầu,
 * nên mỗi lần chuyển quảng cáo video màn hình hiện nút ▶ rất phản cảm. Trả về ảnh trong suốt 1×1 để ẩn hẳn.
 */
open class NoPosterChrome : WebChromeClient() {
    override fun getDefaultVideoPoster(): Bitmap = Bitmap.createBitmap(1, 1, Bitmap.Config.ARGB_8888)
}
