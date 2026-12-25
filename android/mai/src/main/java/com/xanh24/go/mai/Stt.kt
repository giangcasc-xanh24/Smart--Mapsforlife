package com.xanh24.go.mai

import com.xanh24.go.chung.Ear
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.sqrt

/**
 * Đổi câu hỏi thành chữ. Thử bộ nhận giọng nói có sẵn của máy (có chữ hiện dần); máy không có hoặc hỏng thì ghi âm rồi nhờ máy chủ Xanh24.
 * Đang bật nhận giọng chủ nhân (voice) thì luôn ghi âm, vì bộ nhận có sẵn của máy không đưa tiếng cho app để so giọng; kết quả so nằm ở who.
 * Người lớn tuổi hay ngừng giữa câu nên chờ im lặng lâu hơn bình thường. Gọi từ luồng giao diện, kết quả cũng về luồng giao diện.
 */
class Stt(private val ctx: Context, private val voice: Voice? = null, private val partial: (String) -> Unit, private val done: (text: String, err: String) -> Unit) {
    private val ui = Handler(Looper.getMainLooper())
    private var sr: SpeechRecognizer? = null
    private var last = ""
    @Volatile private var recording = false
    @Volatile private var dropped = false
    private var over = false
    /** Người vừa nói: me / other / short; rỗng khi không bật nhận giọng. */
    @Volatile var who = ""
        private set
    /** Một lần đổi ra chữ + so giọng, chạy song song. */
    private inner class Job(pcm: ByteArray) {
        private var me = ""
        private var text: Result<String> = Result.success("")
        private val check = voice?.let { v -> Thread { me = v.who(shorts(pcm)) }.apply { start() } }
        private val send = Thread {
            val sec = pcm.size / 2.0 / Ear.RATE
            text = runCatching { JSONObject(String(Net.raw("/api/public/mai/stt?lang=vi&sec=%.1f".format(java.util.Locale.US, sec), wav(pcm), "audio/wav", readMs = 25_000))).optString("text") }
        }.apply { start() }
        fun get(): Result<String> { send.join(); check?.join(8000); who = me; return text }
    }
    /** Làm trước khi vừa ngừng nói 0,8 giây; người dùng nói tiếp thì bỏ. Nhờ vậy vẫn chờ đủ 1,6 giây mà trả lời sớm hơn. */
    @Volatile private var early: Job? = null
    /** Chỉ ghi tiếng (lúc đọc câu mẫu): không gửi lên máy chủ. */
    var onPcm: ((ShortArray) -> Unit)? = null

    fun start() {
        if (!EarService.micOk(ctx)) return finish("", "mic")
        if (voice == null && onPcm == null && !badLocal && SpeechRecognizer.isRecognitionAvailable(ctx)) local() else record()
    }

    /** Người dùng bấm "nói xong": trả về những gì đã nghe. drop: bỏ hẳn câu này. */
    fun stop(drop: Boolean) {
        dropped = drop
        if (drop) { recording = false; finish("", "cancel"); return }
        if (recording) { recording = false; return }
        runCatching { sr?.stopListening() }
        ui.postDelayed({ finish(last, "") }, 2500)
    }

    private fun finish(text: String, err: String) {
        if (over) return
        over = true
        runCatching { sr?.destroy() }
        sr = null
        done(text, err)
    }

    private fun local() {
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "vi-VN")
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "vi-VN")
            .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, ctx.packageName)
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1800L)
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1800L)
        try {
            sr = SpeechRecognizer.createSpeechRecognizer(ctx).apply {
                setRecognitionListener(object : RecognitionListener {
                    private fun top(b: Bundle?) = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
                    override fun onPartialResults(b: Bundle?) { val t = top(b); if (t.isNotEmpty() && !over) { last = t; partial(t) } }
                    override fun onResults(b: Bundle?) = finish(top(b).ifEmpty { last }, "")
                    override fun onError(e: Int) {
                        if (over) return
                        when {
                            last.isNotEmpty() -> finish(last, "")
                            e == SpeechRecognizer.ERROR_NO_MATCH || e == SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> finish("", "")
                            else -> { // không có tiếng Việt, dịch vụ hỏng, máy từ chối: từ lần này dùng cách ghi âm
                                if (e != SpeechRecognizer.ERROR_NETWORK && e != SpeechRecognizer.ERROR_NETWORK_TIMEOUT && e != SpeechRecognizer.ERROR_RECOGNIZER_BUSY) badLocal = true
                                runCatching { sr?.destroy() }; sr = null
                                record()
                            }
                        }
                    }
                    override fun onReadyForSpeech(b: Bundle?) {}
                    override fun onBeginningOfSpeech() {}
                    override fun onRmsChanged(v: Float) {}
                    override fun onBufferReceived(b: ByteArray?) {}
                    override fun onEndOfSpeech() {}
                    override fun onEvent(t: Int, b: Bundle?) {}
                })
                startListening(i)
            }
            // vài máy có dịch vụ nhưng không bao giờ trả lời
            ui.postDelayed({ if (!over && sr != null) { if (last.isEmpty()) badLocal = true; finish(last, "") } }, 25_000)
        } catch (e: Exception) {
            badLocal = true; record()
        }
    }

    private fun record() {
        recording = true
        Thread({
            val r = runCatching { capture() }
            recording = false
            val pcm = r.getOrNull()
            when {
                dropped -> Unit
                pcm == null -> ui.post { finish("", "fail") }
                onPcm != null -> { onPcm?.invoke(shorts(pcm)); ui.post { finish("", "") } }
                pcm.isEmpty() -> ui.post { finish("", "") }
                else -> {
                    var t = early?.get()
                    if (t == null || t.isFailure) t = Job(pcm).get()
                    ui.post { finish(t.getOrDefault(""), if (t.isSuccess) "" else "fail") }
                }
            }
        }, "mai-rec").start()
    }

    /** Ghi đến khi im 1,6 giây sau khi đã nói; 7 giây không ai nói gì thì thôi (trả về rỗng). */
    @SuppressLint("MissingPermission")
    private fun capture(): ByteArray {
        val step = Ear.RATE / 20 // 50 ms
        val rec = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, Ear.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Ear.RATE * 2)
        if (rec.state != AudioRecord.STATE_INITIALIZED) { rec.release(); throw IllegalStateException("micro bận") }
        val out = ByteArrayOutputStream()
        val gate = Gate()
        var tries = 0
        try {
            rec.startRecording()
            val buf = ShortArray(step)
            while (recording && gate.more()) {
                var n = 0
                while (n < step) { val k = rec.read(buf, n, step - n); if (k <= 0) throw IllegalStateException("đọc micro lỗi $k"); n += k }
                gate.add(sqrt(buf.sumOf { it.toDouble() * it } / step))
                val b = ByteBuffer.allocate(step * 2).order(ByteOrder.LITTLE_ENDIAN)
                buf.forEach { b.putShort(it) }
                out.write(b.array())
                if (onPcm == null) when {
                    gate.resting() && tries < 2 -> { tries++; early = Job(out.toByteArray()) } // tối đa hai lần một câu, máy chủ chỉ cho 12 lượt mỗi phút
                    gate.talking() -> early = null
                }
            }
        } finally {
            runCatching { rec.stop() }
            rec.release()
        }
        return if (gate.spoke) out.toByteArray() else ByteArray(0)
    }

    companion object {
        private var badLocal = false

        fun shorts(pcm: ByteArray) = ShortArray(pcm.size / 2).also { ByteBuffer.wrap(pcm).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(it) }

        fun wav(pcm: ByteArray): ByteArray {
            val h = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
            h.put("RIFF".toByteArray()).putInt(36 + pcm.size).put("WAVEfmt ".toByteArray()).putInt(16).putShort(1).putShort(1)
                .putInt(Ear.RATE).putInt(Ear.RATE * 2).putShort(2).putShort(16).put("data".toByteArray()).putInt(pcm.size)
            return h.array() + pcm
        }
    }
}

/** Nhận ra lúc bắt đầu và lúc ngừng nói theo độ to (mỗi mẫu 50 ms), tự làm quen với tiếng ồn trong phòng. */
class Gate {
    private var n = 0
    private var floor = 0.0
    private var loud = 0
    private var quiet = 0
    var spoke = false
        private set

    fun add(rms: Double) {
        n++
        if (n <= 4) { floor = if (n == 1) rms else minOf(floor, rms); return }
        if (rms > maxOf(floor * 2.5, 250.0)) { loud++; quiet = 0; if (loud >= 4) spoke = true }
        else { quiet++; if (quiet > 3 && !spoke) loud = 0; floor = floor * 0.95 + rms * 0.05 }
    }

    /** Đúng lúc vừa im được 0,8 giây sau khi đã nói. */
    fun resting() = spoke && quiet == 16

    /** Mẫu vừa rồi là tiếng nói. */
    fun talking() = quiet == 0

    fun more() = n < 19 * 20 && !(spoke && quiet >= 32) && !(!spoke && n >= 7 * 20)
}
