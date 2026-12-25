package com.xanh24.go.app

import android.app.Activity
import android.content.ClipData
import android.content.ContentValues
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.util.Base64

/** Mở thứ nằm ngoài app: Grab, app ngân hàng, trang web khác. Chỉ mở màn hình cho phép gọi từ trình duyệt, không gọi thẳng vào thành phần của app khác. */
object Link {
    private const val GRAB = "com.grabtaxi.passenger"

    private fun go(a: Activity, i: Intent) = runCatching {
        a.startActivity(i.apply { addCategory(Intent.CATEGORY_BROWSABLE); component = null; selector = null }); true
    }.getOrDefault(false)

    fun open(a: Activity, url: String): Boolean {
        val u = Uri.parse(url)
        when (u.scheme?.lowercase()) {
            "https", "http" -> {
                // OneLink của Grab: máy có Grab thì mở thẳng, điểm đến điền sẵn; không có mới ra trang tải
                val deep = runCatching { u.getQueryParameter("af_dp") }.getOrNull()
                if (deep != null && deep.startsWith("grab://") && go(a, Intent(Intent.ACTION_VIEW, Uri.parse(deep)).setPackage(GRAB))) return true
                return go(a, Intent(Intent.ACTION_VIEW, u))
            }
            "intent" -> {
                val i = runCatching { Intent.parseUri(url, Intent.URI_INTENT_SCHEME) }.getOrNull() ?: return false
                val back = i.getStringExtra("browser_fallback_url")
                val clean = Intent(i.action ?: Intent.ACTION_VIEW, i.data).setPackage(i.`package`)
                if (go(a, clean)) return true
                val home = i.`package`?.let { a.packageManager.getLaunchIntentForPackage(it) }
                if (home != null && runCatching { a.startActivity(home) }.isSuccess) return true
                return back != null && back.startsWith("https://") && go(a, Intent(Intent.ACTION_VIEW, Uri.parse(back)))
            }
            null, "file", "content", "javascript", "data", "about", "blob" -> return false
            "tel" -> return runCatching { a.startActivity(Intent(Intent.ACTION_DIAL, u)); true }.getOrDefault(false)
            else -> return go(a, Intent(Intent.ACTION_VIEW, u))
        }
    }

    /** Ảnh QR thanh toán: lưu vào Thư viện ảnh để quét trong app ngân hàng (Android 10 trở lên, không cần quyền). */
    fun save(a: Activity, name: String, data: String): Boolean = store(a, name, data) != null

    /** Gửi ảnh QR thẳng sang app ngân hàng, ví… qua bảng chia sẻ của máy. App nhận chỉ đọc được đúng ảnh này. */
    fun share(a: Activity, name: String, data: String): Boolean {
        val at = store(a, name, data) ?: return false
        val i = Intent(Intent.ACTION_SEND).setType("image/png").putExtra(Intent.EXTRA_STREAM, at).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        i.clipData = ClipData.newRawUri(null, at) // bảng chia sẻ cần để chuyển quyền đọc ảnh cho app được chọn
        return runCatching { a.startActivity(Intent.createChooser(i, "Gửi ảnh QR sang")); true }.getOrDefault(false)
    }

    private fun store(a: Activity, name: String, data: String): Uri? = if (Build.VERSION.SDK_INT < 29 || !data.startsWith("data:image/png;base64,")) null else runCatching {
        val png = Base64.decode(data.substringAfter(","), Base64.DEFAULT)
        val r = a.contentResolver
        val at = r.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, ContentValues().apply {
            put(MediaStore.Images.Media.DISPLAY_NAME, name.replace(Regex("[^A-Za-z0-9._-]"), "-").take(80))
            put(MediaStore.Images.Media.MIME_TYPE, "image/png")
            put(MediaStore.Images.Media.RELATIVE_PATH, "Pictures/Xanh24")
        })!!
        r.openOutputStream(at)!!.use { it.write(png) }
        at
    }.getOrNull()
}
