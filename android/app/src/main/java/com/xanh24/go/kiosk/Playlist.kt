package com.xanh24.go.kiosk

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.security.SecureRandom
import javax.net.ssl.HttpsURLConnection

/** Một mục quảng cáo trong danh sách phát do máy chủ gửi (/api/device/v1/playlist). */
data class PlayItem(
    val id: Long,
    val kind: String,          // image | video | html | url
    val title: String,
    val url: String,
    val html: String,
    val durationSec: Int,
    val startAt: Long?,
    val endAt: Long?,
    val priority: Int,
    val campaignId: Long?,
    val offline: Boolean,
) {
    fun activeAt(t: Long) = (startAt == null || startAt <= t) && (endAt == null || endAt > t)

    companion object {
        fun from(o: JSONObject) = PlayItem(
            id = o.optLong("id"), kind = o.optString("kind", "image"), title = o.optString("title"),
            url = o.optString("url"), html = o.optString("html"),
            durationSec = o.optInt("duration_sec", 10).coerceIn(3, 600),
            startAt = if (o.isNull("start_at")) null else o.optLong("start_at"),
            endAt = if (o.isNull("end_at")) null else o.optLong("end_at"),
            priority = o.optInt("priority"), campaignId = if (o.isNull("campaign_id")) null else o.optLong("campaign_id"),
            offline = o.optBoolean("offline"),
        )
    }
}

/**
 * Danh sách phát lưu trên máy (file riêng của app). Máy chủ gửi trước lịch 24 giờ tới, nên mất mạng
 * màn hình vẫn phát đúng giờ bằng ảnh/video đã tải về.
 */
class PlaylistStore(ctx: Context) {
    private val file = File(ctx.filesDir, "playlist.json")

    @Synchronized fun raw(): JSONObject? = runCatching { JSONObject(file.readText()) }.getOrNull()

    fun version(): String? = raw()?.optString("version")?.ifEmpty { null }

    fun items(): List<PlayItem> {
        val a = raw()?.optJSONArray("items") ?: return emptyList()
        return (0 until a.length()).mapNotNull { runCatching { PlayItem.from(a.getJSONObject(it)) }.getOrNull() }
    }

    @Synchronized fun save(j: JSONObject) {
        val tmp = File(file.path + ".tmp")
        tmp.writeText(j.toString())
        tmp.renameTo(file)
    }

    @Synchronized fun clear() { file.delete() }
}

/**
 * Bộ nhớ đệm ảnh/video. Tên tệp = SHA-256 của link, chỉ tải qua HTTPS, tối đa 300 MB một tệp.
 * Tệp không còn trong danh sách phát bị xoá; tổng dung lượng giữ dưới [maxTotal].
 */
class MediaCache(ctx: Context, private val maxTotal: Long = 4L * 1024 * 1024 * 1024) {
    private val dir = File(ctx.filesDir, "media").apply { mkdirs() }

    /**
     * Tệp /media/<…> của Xanh24 lưu theo đường dẫn (không theo tên miền, không theo tham số): trang kiosk và danh sách
     * phát của app có thể ghi xanh24.com hoặc www.xanh24.com mà vẫn trúng cùng một tệp đã tải.
     */
    private fun key(url: String): String {
        val u = runCatching { java.net.URI(url) }.getOrNull()
        val id = if (u?.rawPath?.startsWith("/media/") == true) "media:" + u.rawPath else url
        return MessageDigest.getInstance("SHA-256").digest(id.toByteArray()).joinToString("") { "%02x".format(it) }
    }

    fun fileFor(url: String): File = File(dir, key(url))

    fun has(url: String) = fileFor(url).let { it.isFile && it.length() > 0 }

    /** Tải các tệp còn thiếu. Trả số tệp tải mới. Lỗi một tệp không chặn tệp khác. */
    fun sync(items: List<PlayItem>, log: (String, String, String) -> Unit): Int {
        val want = items.filter { it.offline && it.url.startsWith("https://") }.map { it.url }.distinct()
        val keep = want.map { key(it) }.toSet()
        // Video/ảnh không còn trong lịch phát (kể cả lịch 24 giờ tới) bị xoá khỏi bộ nhớ máy
        dir.listFiles()?.forEach { if (it.name !in keep && !it.name.endsWith(".part")) it.delete() }
        dir.listFiles()?.forEach { if (it.name.endsWith(".part") && System.currentTimeMillis() - it.lastModified() > 3_600_000L) it.delete() }
        var n = 0
        val free = dir.usableSpace
        for (u in want) {
            if (has(u)) continue
            if (free < 200L * 1024 * 1024 || used() > maxTotal) { log("warn", "media.space", "Hết dung lượng lưu quảng cáo"); break }
            val out = fileFor(u)
            val tmp = File(out.path + ".part")
            try {
                download(u, tmp)
                if (!tmp.renameTo(out)) throw IOException("rename")
                n++
            } catch (e: Exception) {
                tmp.delete()
                log("warn", "media.download", "${e.javaClass.simpleName}: ${u.takeLast(80)}")
            }
        }
        return n
    }

    private fun used(): Long = dir.listFiles()?.sumOf { it.length() } ?: 0L

    private fun download(u: String, out: File) {
        val url = URL(u)
        val c = url.openConnection() as HttpURLConnection
        if (c !is HttpsURLConnection) throw IOException("Chỉ tải qua HTTPS")
        try {
            c.connectTimeout = 20000
            c.readTimeout = 60000
            c.setRequestProperty("User-Agent", "Xanh24GoKiosk/${BuildConfig.VERSION_NAME}")
            if (c.responseCode != 200) throw IOException("HTTP ${c.responseCode}")
            var total = 0L
            c.inputStream.use { input ->
                out.outputStream().use { o ->
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        val r = input.read(buf)
                        if (r < 0) break
                        total += r
                        if (total > 300L * 1024 * 1024) throw IOException("Tệp quá lớn")
                        o.write(buf, 0, r)
                    }
                }
            }
        } finally {
            c.disconnect()
        }
    }
}

/**
 * Nhật ký phát chờ gửi. Mỗi lượt có event_id ngẫu nhiên do máy sinh: gửi lại (mất mạng, lỗi) không bị đếm đôi.
 * Giữ tối đa 20.000 lượt / 7 ngày khi mất mạng, gửi lô 200 lượt, lượt có chữ ký của màn hình.
 */
object PlayLog {
    private const val MAX = 20000
    private const val MAX_AGE = 7 * 86400L
    private val rnd = SecureRandom()
    private val lastByAd = HashMap<Long, Long>()

    private fun file(ctx: Context) = File(ctx.filesDir, "plays.jsonl")

    private fun eventId(): String {
        val b = ByteArray(12)
        rnd.nextBytes(b)
        return android.util.Base64.encodeToString(b, android.util.Base64.URL_SAFE or android.util.Base64.NO_WRAP or android.util.Base64.NO_PADDING)
    }

    /**
     * Ghi một lượt phát. [minGapSec] chặn đếm lặp khi trang web báo nhiều lần cho cùng một mục.
     * Trả false nếu bị bỏ qua.
     */
    @Synchronized
    fun record(ctx: Context, adId: Long, startedAt: Long, ms: Long, offline: Boolean, minGapSec: Long = 0): Boolean {
        val last = lastByAd[adId] ?: 0L
        if (minGapSec > 0 && startedAt - last < minGapSec) return false
        lastByAd[adId] = startedAt
        val line = JSONObject().put("ev", eventId()).put("ad", adId).put("at", startedAt).put("ms", ms.coerceIn(0, 3_600_000))
        if (offline) line.put("offline", true)
        val f = file(ctx)
        if (f.length() > MAX * 120L) trim(ctx)
        f.appendText(line.toString() + "\n")
        return true
    }

    @Synchronized
    fun pending(ctx: Context, limit: Int): List<JSONObject> {
        val f = file(ctx)
        if (!f.isFile) return emptyList()
        val out = ArrayList<JSONObject>()
        f.useLines { seq -> for (l in seq) { if (out.size >= limit) break; runCatching { out.add(JSONObject(l)) } } }
        return out
    }

    @Synchronized
    fun count(ctx: Context): Int = file(ctx).takeIf { it.isFile }?.useLines { it.count() } ?: 0

    /** Xoá các lượt máy chủ đã nhận (accepted) hoặc từ chối hẳn (rejected). */
    @Synchronized
    fun drop(ctx: Context, done: Set<String>) {
        if (done.isEmpty()) return
        val f = file(ctx)
        val keep = f.readLines().filter { l -> runCatching { JSONObject(l).optString("ev") !in done }.getOrDefault(false) }
        write(f, keep)
    }

    private fun trim(ctx: Context) {
        val f = file(ctx)
        val cutoff = System.currentTimeMillis() / 1000 - MAX_AGE
        val keep = f.readLines().filter { l -> runCatching { JSONObject(l).optLong("at") >= cutoff }.getOrDefault(false) }.takeLast(MAX - 1000)
        write(f, keep)
    }

    private fun write(f: File, lines: List<String>) {
        val tmp = File(f.path + ".tmp")
        tmp.writeText(if (lines.isEmpty()) "" else lines.joinToString("\n", postfix = "\n"))
        tmp.renameTo(f)
    }

    /** Gửi một lô lên máy chủ (gọi từ luồng nền của KioskService). */
    fun flush(ctx: Context, api: Api, uid: String): Int {
        val batch = pending(ctx, 200)
        if (batch.isEmpty()) return 0
        val r = api.postSigned("/api/device/v1/plays", JSONObject().put("items", JSONArray(batch)), uid)
        if (!r.ok) return -1
        val done = HashSet<String>()
        listOf("accepted", "rejected").forEach { k -> r.json.optJSONArray(k)?.let { a -> for (i in 0 until a.length()) done.add(a.optString(i)) } }
        // Mục sai định dạng máy chủ bỏ qua im lặng: xoá luôn để không kẹt hàng đợi
        batch.forEach { if (!Regex("[A-Za-z0-9_-]{8,64}").matches(it.optString("ev"))) done.add(it.optString("ev")) }
        drop(ctx, done)
        return done.size
    }
}
