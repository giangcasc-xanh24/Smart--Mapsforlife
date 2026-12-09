package com.xanh24.go.kiosk

import android.content.Context
import android.net.Uri
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.File
import java.io.FilterInputStream
import java.io.InputStream
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import javax.net.ssl.HttpsURLConnection

/**
 * Cho trang kiosk trong WebView chạy tiếp khi mất mạng (gọi từ shouldInterceptRequest, luồng nền của WebView):
 *  - Trang chính (HTML của /sb/kiosk/, trang bản đồ…): tải mạng trước, lưu bản sao trên máy; mất mạng hoặc máy chủ lỗi
 *    thì trả bản đã lưu → không còn màn trắng khi khởi động lại lúc mất mạng.
 *  - Ảnh/video quảng cáo: nếu app đã tải về (MediaCache, theo lịch phát 24 giờ tới) thì phát thẳng từ bộ nhớ máy,
 *    hỗ trợ đọc từng đoạn (Range) cho video → chuyển cảnh tức thì, không chờ mạng, không đen màn.
 * Dữ liệu toà nhà (danh bạ, sự kiện, quảng cáo) do chính trang lưu trong localStorage.
 */
class WebOffline(ctx: Context, private val media: MediaCache, private val hosts: Set<String>) {
    private val dir = File(ctx.filesDir, "webshell").apply { mkdirs() }

    fun intercept(req: WebResourceRequest): WebResourceResponse? {
        if (req.method != "GET") return null
        val u = req.url
        if (u.scheme != "https" && u.scheme != "http") return null
        return runCatching {
            when {
                req.isForMainFrame && u.scheme == "https" && (u.host?.lowercase() in hosts) -> page(u)
                else -> mediaFile(u.toString(), req.requestHeaders)
            }
        }.getOrNull()
    }

    // ---------------------------------------------------------------- trang chính: mạng trước, bản lưu khi mất mạng
    private fun shellKey(u: Uri) = sha((u.host ?: "") + (u.path ?: "/"))

    private fun page(u: Uri): WebResourceResponse? {
        val f = File(dir, shellKey(u) + ".html")
        val meta = File(dir, shellKey(u) + ".json")
        val net = runCatching { fetch(u.toString()) }.getOrNull()
        if (net != null && net.status == 200 && net.mime.startsWith("text/html")) {
            runCatching {
                val tmp = File(f.path + ".tmp")
                tmp.writeBytes(net.body)
                tmp.renameTo(f)
                meta.writeText(JSONObject().put("mime", net.mime).put("charset", net.charset).put("at", System.currentTimeMillis()).toString())
            }
            return WebResourceResponse(net.mime, net.charset, 200, "OK", mapOf("Cache-Control" to "no-cache"), ByteArrayInputStream(net.body))
        }
        if (!f.isFile) return null // chưa từng tải được: để WebView báo lỗi, MainActivity hiện màn chờ kết nối
        val m = runCatching { JSONObject(meta.readText()) }.getOrNull()
        return WebResourceResponse(m?.optString("mime")?.ifEmpty { null } ?: "text/html", m?.optString("charset")?.ifEmpty { null } ?: "utf-8",
            200, "OK", mapOf("Cache-Control" to "no-cache", "X-Xanh24-Offline" to "1"), f.inputStream())
    }

    private class Net(val status: Int, val mime: String, val charset: String, val body: ByteArray)

    private fun fetch(url: String): Net {
        val c = URL(url).openConnection() as HttpURLConnection
        if (c !is HttpsURLConnection) throw IllegalStateException("https only")
        try {
            c.connectTimeout = 6000
            c.readTimeout = 10000
            c.setRequestProperty("User-Agent", "Xanh24GoKiosk/${BuildConfig.VERSION_NAME}")
            c.setRequestProperty("Accept", "text/html")
            val code = c.responseCode
            val ct = c.contentType ?: "text/html; charset=utf-8"
            val mime = ct.substringBefore(';').trim().lowercase()
            val cs = Regex("charset=([\\w-]+)", RegexOption.IGNORE_CASE).find(ct)?.groupValues?.get(1) ?: "utf-8"
            val body = if (code == 200) c.inputStream.use { it.readBytes() } else ByteArray(0)
            if (body.size > 8 * 1024 * 1024) throw IllegalStateException("too big")
            return Net(code, mime, cs, body)
        } finally {
            c.disconnect()
        }
    }

    // ---------------------------------------------------------------- ảnh/video đã tải về máy
    private fun mediaFile(url: String, headers: Map<String, String>): WebResourceResponse? {
        if (!media.has(url)) return null // chưa tải xong: phát từ mạng như thường
        val f = media.fileFor(url)
        val len = f.length()
        val mime = mimeOf(url)
        val range = headers.entries.firstOrNull { it.key.equals("Range", true) }?.value
        val base = mapOf("Accept-Ranges" to "bytes", "Cache-Control" to "no-cache", "Access-Control-Allow-Origin" to "*")
        val m = range?.let { Regex("bytes=(\\d*)-(\\d*)").find(it) }
        if (m == null) {
            return WebResourceResponse(mime, null, 200, "OK", base + ("Content-Length" to len.toString()), f.inputStream())
        }
        var start = m.groupValues[1].toLongOrNull()
        var end = m.groupValues[2].toLongOrNull()
        if (start == null) { // "bytes=-500": 500 byte cuối
            val n = end ?: return null
            start = (len - n).coerceAtLeast(0); end = len - 1
        }
        if (end == null || end >= len) end = len - 1
        if (start >= len || start > end) {
            return WebResourceResponse(mime, null, 416, "Range Not Satisfiable", base + ("Content-Range" to "bytes */$len"), ByteArrayInputStream(ByteArray(0)))
        }
        val n = end - start + 1
        val raf = RandomAccessFile(f, "r").apply { seek(start) }
        val stream = Bounded(java.io.FileInputStream(raf.fd), n) { raf.close() }
        return WebResourceResponse(mime, null, 206, "Partial Content",
            base + mapOf("Content-Range" to "bytes $start-$end/$len", "Content-Length" to n.toString()), stream)
    }

    /** Đọc tối đa [left] byte rồi dừng; đóng tệp khi WebView đóng luồng. */
    private class Bounded(inp: InputStream, private var left: Long, private val onClose: () -> Unit) : FilterInputStream(inp) {
        override fun read(): Int {
            if (left <= 0) return -1
            val r = super.read()
            if (r >= 0) left--
            return r
        }

        override fun read(b: ByteArray, off: Int, len: Int): Int {
            if (left <= 0) return -1
            val r = super.read(b, off, minOf(len.toLong(), left).toInt())
            if (r > 0) left -= r
            return r
        }

        override fun available(): Int = minOf(super.available().toLong(), left).toInt()

        override fun close() {
            runCatching { super.close() }
            onClose()
        }
    }

    companion object {
        fun mimeOf(url: String): String = when (url.substringBefore('?').substringAfterLast('.', "").lowercase()) {
            "mp4", "m4v" -> "video/mp4"
            "webm" -> "video/webm"
            "mov" -> "video/quicktime"
            "jpg", "jpeg" -> "image/jpeg"
            "png" -> "image/png"
            "gif" -> "image/gif"
            "webp" -> "image/webp"
            else -> "application/octet-stream"
        }

        private fun sha(s: String) = MessageDigest.getInstance("SHA-256").digest(s.toByteArray()).joinToString("") { "%02x".format(it) }.take(32)
    }
}
