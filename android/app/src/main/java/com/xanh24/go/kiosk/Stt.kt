package com.xanh24.go.kiosk

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer

/**
 * Hỏi Mai bằng giọng nói trên kiosk: dùng bộ nhận dạng giọng nói của Android (thường là Google, có tiếng Việt).
 * Miễn phí, không qua máy chủ Xanh24. Máy không có dịch vụ nhận dạng (box không có Google) → [available] = false,
 * trang kiosk tự chuyển sang ghi âm trong WebView + nhận dạng trên máy chủ.
 *
 * [emit] nhận (loại, chữ): partial | final | error (mic, nomatch, unavailable, fail). Mọi hàm gọi trên luồng chính.
 */
class Stt(private val ctx: Context, private val emit: (String, String) -> Unit) {
    private var sr: SpeechRecognizer? = null
    private var last = ""
    private var active = false

    fun available(): Boolean = runCatching { SpeechRecognizer.isRecognitionAvailable(ctx) }.getOrDefault(false)

    fun start(lang: String) {
        cancel()
        if (!available()) return emit("error", "unavailable")
        last = ""
        active = true
        val r = runCatching { SpeechRecognizer.createSpeechRecognizer(ctx) }.getOrNull() ?: run { active = false; return emit("error", "unavailable") }
        sr = r
        r.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) {}
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(rmsdB: Float) {}
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onEvent(eventType: Int, params: Bundle?) {}

            override fun onPartialResults(b: Bundle?) {
                val t = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
                if (t.isNotBlank()) { last = t; emit("partial", t) }
            }

            override fun onResults(b: Bundle?) {
                val t = b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty().ifBlank { last }
                finish(); emit("final", t)
            }

            override fun onError(error: Int) {
                if (!active) return
                val code = when (error) {
                    SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "mic"
                    SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> if (last.isNotBlank()) "" else "nomatch"
                    12, 13 -> "unavailable" // ERROR_LANGUAGE_NOT_SUPPORTED / _UNAVAILABLE (Android 12+): máy chưa có tiếng Việt → dùng máy chủ
                    else -> "fail"
                }
                if (code != "mic" && code != "nomatch" && code != "") KioskService.logLater(ctx, "warn", "stt.error", "SpeechRecognizer lỗi $error")
                val t = last
                finish()
                if (code == "") emit("final", t) else emit("error", code)
            }
        })
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, lang)
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, ctx.packageName)
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1500L)
        }
        runCatching { r.startListening(i) }.onFailure { finish(); emit("error", "unavailable") }
    }

    /** Dừng nghe và trả kết quả phần đã nghe (onResults sẽ được gọi). */
    fun stop() { runCatching { sr?.stopListening() } }

    fun cancel() { active = false; runCatching { sr?.cancel() }; runCatching { sr?.destroy() }; sr = null }

    private fun finish() { active = false; val r = sr; sr = null; ui { runCatching { r?.destroy() } } }

    private fun ui(f: () -> Unit) = android.os.Handler(android.os.Looper.getMainLooper()).post(f)
}
