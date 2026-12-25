package com.xanh24.go.chung

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Process
import android.util.Log
import org.json.JSONArray
import org.json.JSONObject
import org.vosk.LibVosk
import org.vosk.LogLevel
import org.vosk.Model
import org.vosk.Recognizer
import java.io.File
import java.util.zip.ZipInputStream

/**
 * Tai của Mai: chờ câu "Mai ơi" ngay trên máy. Tiếng nói chỉ đi qua bộ nhớ của app rồi bỏ, không ghi ra tệp, không gửi lên mạng.
 * Dùng chung cho "Xanh24 Go!" và "Cho ông bà". [pack] trả về thư mục mô hình tiếng Việt: app Cho ông bà giải nén từ assets/vi.zip (fromAssets),
 * app Xanh24 Go! tải về lúc người dùng bật.
 */
class Ear(private val ctx: Context, private val pack: () -> File?, private val onWake: () -> Unit) {
    @Volatile private var on = false
    @Volatile var sens = 3
    /** Đang tắt màn hình và chạy bằng pin: phòng yên thì nghỉ (Quiet). */
    @Volatile var saving = false
    private var worker: Thread? = null

    @Synchronized fun start() {
        if (on) return
        val prev = worker
        on = true
        worker = Thread({ prev?.join(3000); loop() }, "mai-ear").apply { isDaemon = true; start() }
    }

    /** Nhả micro ngay để chỗ khác dùng; chờ tối đa nửa giây cho luồng nghe đóng xong. */
    @Synchronized fun stop() {
        if (!on) return
        on = false
        worker?.join(500)
    }

    @SuppressLint("MissingPermission") // nơi gọi đã kiểm tra quyền micro
    private fun loop() {
        Process.setThreadPriority(Process.THREAD_PRIORITY_AUDIO)
        val model = model(pack) ?: return
        val min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT).coerceAtLeast(RATE / 5)
        while (on) {
            var rec: AudioRecord? = null
            var asr: Recognizer? = null
            var fired = false
            try {
                rec = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, min * 4)
                if (rec.state != AudioRecord.STATE_INITIALIZED) throw IllegalStateException("micro bận")
                val words = JSONArray()
                (WakeMatch.CALLS + WakeMatch.DECOYS).forEach { words.put(it) }
                asr = Recognizer(model, RATE.toFloat(), words.put("[unk]").toString()).apply { setWords(true) }
                val match = WakeMatch(sens)
                val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
                val buf = ShortArray(RATE / 10) // 0,1 giây
                val quiet = Quiet()
                val before = ArrayDeque<ShortArray>()
                rec.startRecording()
                while (on && !fired) {
                    val n = rec.read(buf, 0, buf.size)
                    if (n < 0) throw IllegalStateException("đọc micro lỗi $n")
                    if (n == 0 || am.mode != AudioManager.MODE_NORMAL) continue // đang có cuộc gọi: không nghe
                    val loud = quiet.heard(Quiet.level(buf, n))
                    if (saving && !loud) { before.addLast(buf.copyOf(n)); if (before.size > Quiet.PRE) before.removeFirst(); continue }
                    while (before.isNotEmpty()) before.removeFirst().let { asr.acceptWaveForm(it, it.size) }
                    fired = if (asr.acceptWaveForm(buf, n)) {
                        val j = JSONObject(asr.result)
                        match.final(j.optString("text"), wakeConf(j.optJSONArray("result")))
                    } else match.partial(JSONObject(asr.partialResult).optString("partial"))
                }
            } catch (e: Throwable) {
                Log.w("Mai", "ear: $e")
            } finally {
                runCatching { rec?.stop() }
                runCatching { rec?.release() }
                runCatching { asr?.close() }
            }
            if (fired) { on = false; onWake(); return }
            if (on) Thread.sleep(3000) // ứng dụng khác đang giữ micro: chờ rồi thử lại
        }
    }

    /** Độ chắc chắn thấp nhất của hai tiếng trong lời gọi. */
    private fun wakeConf(r: JSONArray?): Double {
        if (r == null) return 0.0
        for (i in 0 until r.length() - 1) {
            val a = r.getJSONObject(i); val b = r.getJSONObject(i + 1)
            if (a.optString("word") + " " + b.optString("word") in WakeMatch.CALLS) return minOf(a.optDouble("conf", 0.0), b.optDouble("conf", 0.0))
        }
        return 0.0
    }

    companion object {
        const val RATE = 16000
        private var model: Model? = null

        fun available(ctx: Context) = runCatching { ctx.assets.open("vi.zip").close() }.isSuccess

        @Synchronized private fun model(pack: () -> File?): Model? {
            model?.let { return it }
            return try {
                LibVosk.setLogLevel(LogLevel.WARNINGS)
                pack()?.let { Model(it.absolutePath) }?.also { model = it }
            } catch (e: Throwable) {
                Log.e("Mai", "model: $e"); null
            }
        }

        /** Giải nén mô hình, bỏ thư mục ngoài cùng trong tệp zip. Tệp "ok" ghi sau cùng: dở dang (hết pin, hết chỗ) thì làm lại từ đầu. */
        fun fromAssets(ctx: Context): File {
            val dir = File(ctx.noBackupFilesDir, "vosk-vi")
            val size = ctx.assets.openFd("vi.zip").use { it.length }.toString()
            val ok = File(dir, "ok")
            if (ok.exists() && ok.readText() == size) return dir
            dir.deleteRecursively(); dir.mkdirs()
            val root = dir.canonicalPath + File.separator
            ZipInputStream(ctx.assets.open("vi.zip").buffered()).use { z ->
                while (true) {
                    val e = z.nextEntry ?: break
                    val name = e.name.substringAfter('/', "")
                    if (name.isEmpty()) continue
                    val f = File(dir, name)
                    if (!f.canonicalPath.startsWith(root)) throw SecurityException("đường dẫn lạ trong tệp nén")
                    if (e.isDirectory) f.mkdirs() else { f.parentFile?.mkdirs(); f.outputStream().use { o -> z.copyTo(o) } }
                }
            }
            ok.writeText(size)
            return dir
        }
    }
}
