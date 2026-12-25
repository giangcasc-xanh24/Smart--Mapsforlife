package com.xanh24.go.mai

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.util.Base64
import android.util.Log
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.security.MessageDigest
import java.security.SecureRandom
import kotlin.math.cos
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Nhận ra giọng chủ nhân ngay trên máy. Dấu giọng là 192 con số rút ra từ vài câu nói, chỉ nằm trong bộ nhớ riêng của app: không gửi đi đâu,
 * không sao lưu, gỡ máy hoặc bấm xoá là mất. Đoạn ghi âm dùng để rút dấu giọng thì bỏ ngay.
 * Mô hình CAM++ (3D-Speaker, Apache 2.0) đã thu gọn bằng android/tools/voice_model.py. Nhận giọng không chắc như mật khẩu, nên việc quan trọng còn hỏi mã số.
 */
class Voice(private val ctx: Context) {
    private val p = ctx.applicationContext.getSharedPreferences("voice", Context.MODE_PRIVATE)
    private val takes = mutableListOf<FloatArray>()
    private var heard = 0.0

    /** Đã ghi giọng: bật chế độ chỉ mở việc riêng cho đúng chủ nhân. */
    val on get() = p.contains("print")

    fun wipe() { takes.clear(); heard = 0.0; p.edit().clear().apply() }

    // ---------------------------------------------------------------- ghi giọng
    fun begin() { takes.clear(); heard = 0.0 }

    /** Thêm một câu đọc mẫu. Trả về "" nếu dùng được, không thì lý do. Gọi ngoài luồng giao diện. */
    fun take(pcm: ShortArray): String {
        val s = trim(pcm)
        val sec = s.size / 16000.0
        if (sec < 1.5) return "short"
        val e = embed(s) ?: return "fail"
        if (takes.isNotEmpty() && dot(e, mean(takes)) < 0.45) return "differs" // người khác nói chen vào, hoặc ồn quá
        takes += e; heard += sec
        return ""
    }

    /** Đủ câu thì lưu dấu giọng cùng mã số. */
    fun save(code: String): Boolean {
        if (takes.size < 5 || heard < 12 || !CODE.matches(code)) return false
        val m = mean(takes)
        val b = ByteBuffer.allocate(m.size * 4).order(ByteOrder.LITTLE_ENDIAN).apply { m.forEach { putFloat(it) } }.array()
        val salt = ByteArray(16).also { SecureRandom().nextBytes(it) }
        p.edit().putString("print", Base64.encodeToString(b, Base64.NO_WRAP)).putString("salt", hex(salt)).putString("code", hash(hex(salt), code)).putInt("bad", 0).putLong("until", 0).apply()
        begin()
        return true
    }

    // ---------------------------------------------------------------- so giọng
    /** "me" đúng chủ nhân, "other" giọng khác, "short" câu quá ngắn để biết. Gọi ngoài luồng giao diện. */
    fun who(pcm: ShortArray): String {
        val s = trim(pcm)
        val sec = s.size / 16000.0
        if (sec < 0.7) return "short"
        val raw = Base64.decode(p.getString("print", "") ?: "", Base64.NO_WRAP)
        if (raw.isEmpty()) return "short"
        val f = ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer()
        val mine = FloatArray(f.remaining()).also { f.get(it) }
        val e = embed(s) ?: return "short"
        return if (dot(e, mine) >= threshold(sec)) "me" else "other"
    }

    // ---------------------------------------------------------------- mã số
    /** Trả về: 0 đúng, -1 sai, số dương là số giây phải chờ vì gõ sai nhiều lần. */
    fun check(code: String): Int {
        val now = System.currentTimeMillis()
        val until = p.getLong("until", 0)
        if (until > now) return ((until - now) / 1000).toInt() + 1
        if (hash(p.getString("salt", "") ?: "", code) == p.getString("code", "-")) { p.edit().putInt("bad", 0).apply(); return 0 }
        val bad = p.getInt("bad", 0) + 1
        val lock = if (bad % 5 == 0) 60_000L * (1L shl minOf(bad / 5, 6)) else 0L
        p.edit().putInt("bad", bad).putLong("until", if (lock > 0) now + lock else 0).apply()
        return if (lock > 0) (lock / 1000).toInt() else -1
    }

    private fun embed(s: ShortArray): FloatArray? = try {
        val f = Fbank.features(s)
        val env = OrtEnvironment.getEnvironment()
        val out = Fbank.windows(f.size).map { w ->
            OnnxTensor.createTensor(env, FloatBuffer.wrap(Fbank.normal(f, w)), longArrayOf(1, Fbank.FRAMES.toLong(), Fbank.BINS.toLong())).use { t ->
                val ses = session(ctx)
                ses.run(mapOf(ses.inputNames.first() to t)).use { r -> @Suppress("UNCHECKED_CAST") unit((r[0].value as Array<FloatArray>)[0]) }
            }
        }
        mean(out)
    } catch (e: Throwable) {
        Log.w("Mai", "voice: $e"); null
    }

    companion object {
        private val CODE = Regex("[0-9]{4}")
        private var ses: OrtSession? = null

        fun available(ctx: Context) = runCatching { ctx.assets.open("voice.ort").close() }.isSuccess

        @Synchronized private fun session(ctx: Context): OrtSession = ses ?: OrtEnvironment.getEnvironment()
            .createSession(ctx.assets.open("voice.ort").use { it.readBytes() }, OrtSession.SessionOptions().apply { setIntraOpNumThreads(2) }).also { ses = it }

        /** Mức giống tối thiểu, câu càng ngắn càng nới. Đo ngày 25/12/2026 trên 65 người Việt (bộ VIVOS): câu 1,5 đến 2,5 giây nhầm mỗi chiều khoảng 1%. */
        fun threshold(sec: Double) = when { sec < 1.0 -> 0.47; sec < 1.5 -> 0.50; sec < 2.5 -> 0.52; else -> 0.54 }

        fun dot(a: FloatArray, b: FloatArray): Double { var s = 0.0; for (i in a.indices) s += a[i] * b[i]; return s }
        fun unit(v: FloatArray): FloatArray { val n = sqrt(dot(v, v)).toFloat().coerceAtLeast(1e-9f); return FloatArray(v.size) { v[it] / n } }
        fun mean(l: List<FloatArray>) = unit(FloatArray(l[0].size) { i -> l.fold(0f) { s, v -> s + v[i] } })

        /** Bỏ khoảng lặng ở hai đầu. */
        fun trim(x: ShortArray): ShortArray {
            val n = 800
            if (x.size < n) return ShortArray(0)
            val e = DoubleArray(x.size / n) { k -> var s = 0.0; for (i in k * n until (k + 1) * n) s += x[i].toDouble() * x[i]; s }
            val top = e.max() * 0.02
            return x.copyOfRange(e.indexOfFirst { it >= top } * n, (e.indexOfLast { it >= top } + 1) * n)
        }

        private fun hex(b: ByteArray) = b.joinToString("") { "%02x".format(it) }
        private fun hash(salt: String, code: String): String { var h = "$salt|$code".toByteArray(); repeat(20_000) { h = MessageDigest.getInstance("SHA-256").digest(h) }; return hex(h) }
    }
}

/** Đặc trưng tiếng nói kiểu Kaldi (80 dải mel, khung 25 ms, bước 10 ms), đúng như lúc mô hình được huấn luyện. Không dính Android để kiểm tra được bằng máy tính. */
object Fbank {
    const val BINS = 80
    const val FRAMES = 300
    private const val N = 512
    private const val LEN = 400
    private const val STEP = 160
    private val window = DoubleArray(LEN) { (0.5 - 0.5 * cos(2 * Math.PI * it / (LEN - 1))).pow(0.85) }
    private fun mel(f: Double) = 1127.0 * ln(1 + f / 700.0)
    private val bank: Array<DoubleArray> = run {
        val lo = mel(20.0); val d = (mel(8000.0) - lo) / (BINS + 1)
        Array(BINS) { b ->
            val l = lo + b * d; val c = l + d; val r = c + d
            DoubleArray(N / 2) { i -> val m = mel(i * 16000.0 / N); if (m <= l || m >= r) 0.0 else if (m <= c) (m - l) / d else (r - m) / d }
        }
    }

    fun features(x: ShortArray): Array<FloatArray> {
        val n = if (x.size < LEN) 0 else 1 + (x.size - LEN) / STEP
        val re = DoubleArray(N); val im = DoubleArray(N)
        return Array(n) { k ->
            var dc = 0.0
            for (i in 0 until LEN) { re[i] = x[k * STEP + i] / 32768.0; dc += re[i] }
            dc /= LEN
            for (i in 0 until LEN) re[i] -= dc
            for (i in LEN - 1 downTo 1) re[i] -= 0.97 * re[i - 1]
            re[0] -= 0.97 * re[0]
            for (i in 0 until LEN) re[i] *= window[i]
            re.fill(0.0, LEN, N); im.fill(0.0)
            fft(re, im)
            FloatArray(BINS) { b -> var s = 0.0; val w = bank[b]; for (i in 0 until N / 2) if (w[i] != 0.0) s += w[i] * (re[i] * re[i] + im[i] * im[i]); ln(max(s, 1.1920929e-7)).toFloat() }
        }
    }

    /** Mô hình nhận đúng 3 giây một lần: câu ngắn thì lặp lại cho đủ, câu dài thì lấy tối đa ba đoạn rải đều. */
    fun windows(n: Int): List<IntArray> = if (n <= FRAMES) listOf(IntArray(FRAMES) { it % n }) else {
        val k = minOf(3, 1 + (n - FRAMES + 149) / 150)
        List(k) { j -> val a = (n - FRAMES).toLong() * j / (k - 1); IntArray(FRAMES) { a.toInt() + it } }
    }

    fun normal(f: Array<FloatArray>, w: IntArray): FloatArray {
        val m = DoubleArray(BINS); for (i in w) for (b in 0 until BINS) m[b] += f[i][b].toDouble()
        return FloatArray(w.size * BINS) { (f[w[it / BINS]][it % BINS] - m[it % BINS] / w.size).toFloat() }
    }

    private fun fft(re: DoubleArray, im: DoubleArray) {
        var j = 0
        for (i in 1 until N) {
            var bit = N shr 1
            while (j and bit != 0) { j = j xor bit; bit = bit shr 1 }
            j = j xor bit
            if (i < j) { val a = re[i]; re[i] = re[j]; re[j] = a; val b = im[i]; im[i] = im[j]; im[j] = b }
        }
        var len = 2
        while (len <= N) {
            val h = len / 2
            for (k in 0 until h) {
                val c = cos(-2 * Math.PI * k / len); val s = sin(-2 * Math.PI * k / len)
                var i = k
                while (i < N) {
                    val u = i + h
                    val a = re[u] * c - im[u] * s; val b = re[u] * s + im[u] * c
                    re[u] = re[i] - a; im[u] = im[i] - b; re[i] += a; im[i] += b
                    i += len
                }
            }
            len *= 2
        }
    }
}
