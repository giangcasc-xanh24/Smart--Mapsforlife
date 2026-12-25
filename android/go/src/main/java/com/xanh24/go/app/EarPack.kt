package com.xanh24.go.app

import android.content.Context
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.zip.GZIPInputStream

/**
 * Mô hình nghe "Mai ơi", tải một lần lúc người dùng bật (18 MB, cùng tệp với trang web: web/vendor/mai-nghe). Không để sẵn trong APK cho nhẹ,
 * nhất là khi app tự cập nhật. Mã băm lệch thì bỏ, không nạp tệp lạ.
 */
object EarPack {
    private const val PARTS = 5
    private const val SIZE = 18_056_829L
    const val SHA = "d0614a4097f004792e92976e43e14da2c3a630fa87b1b6b90a66d7037f632563"

    private fun dir(c: Context) = File(c.noBackupFilesDir, "mai-nghe")

    /** Thư mục mô hình, chưa có thì null. Tệp "ok" ghi sau cùng nên dở dang (hết pin, mất mạng) thì coi như chưa có. */
    fun ready(c: Context): File? = dir(c).takeIf { d -> File(d, "ok").let { it.exists() && it.readText() == SHA } }

    /** Gọi ở luồng phụ. */
    @Synchronized fun fetch(c: Context, tick: (Int) -> Unit): File {
        ready(c)?.let { return it }
        val tmp = File(c.cacheDir, "mai-nghe.tgz")
        val out = dir(c)
        try {
            val md = MessageDigest.getInstance("SHA-256")
            var got = 0L
            tmp.outputStream().use { o ->
                for (i in 0 until PARTS) {
                    val h = URL("${BuildConfig.SERVER_URL}/vendor/mai-nghe/vi.$i.bin").openConnection() as HttpURLConnection
                    try {
                        h.connectTimeout = 15_000; h.readTimeout = 30_000
                        if (h.responseCode != 200) throw IOException("tải ${h.responseCode}")
                        h.inputStream.use { s ->
                            val b = ByteArray(64 * 1024)
                            while (true) {
                                val n = s.read(b)
                                if (n < 0) break
                                got += n
                                if (got > SIZE) throw IOException("tệp quá lớn")
                                md.update(b, 0, n); o.write(b, 0, n)
                                tick((got * 100 / SIZE).toInt().coerceAtMost(99))
                            }
                        }
                    } finally { h.disconnect() }
                }
            }
            if (md.digest().joinToString("") { "%02x".format(it) } != SHA) throw IOException("tệp hỏng")
            out.deleteRecursively(); out.mkdirs()
            tmp.inputStream().buffered().use { untar(GZIPInputStream(it), out) }
            File(out, "ok").writeText(SHA)
            return out
        } finally { tmp.delete() }
    }

    /** Bung tệp .tar, bỏ thư mục ngoài cùng. */
    fun untar(s: InputStream, out: File) {
        val root = out.canonicalPath + File.separator
        val head = ByteArray(512)
        fun full(b: ByteArray, len: Int): Boolean {
            var p = 0
            while (p < len) { val n = s.read(b, p, len - p); if (n < 0) return false; p += n }
            return true
        }
        val buf = ByteArray(64 * 1024)
        while (full(head, 512) && head[0] != 0.toByte()) {
            val name = String(head, 0, 100, Charsets.UTF_8).substringBefore('\u0000').substringAfter('/', "")
            var left = String(head, 124, 12, Charsets.US_ASCII).trim { it <= ' ' }.ifEmpty { "0" }.toLong(8)
            val pad = ((512 - left % 512) % 512).toInt()
            val file = head[156] == '0'.code.toByte() || head[156] == 0.toByte()
            val f = File(out, name)
            if (name.isNotEmpty() && !f.canonicalPath.startsWith(root.dropLast(1))) throw SecurityException("đường dẫn lạ trong tệp nén")
            val o = if (file && name.isNotEmpty()) { f.parentFile?.mkdirs(); f.outputStream() } else null
            try {
                while (left > 0) {
                    val n = s.read(buf, 0, minOf(left, buf.size.toLong()).toInt())
                    if (n < 0) throw IOException("tệp nén bị cụt")
                    o?.write(buf, 0, n); left -= n
                }
            } finally { o?.close() }
            if (pad > 0 && !full(buf, pad)) throw IOException("tệp nén bị cụt")
        }
    }
}
