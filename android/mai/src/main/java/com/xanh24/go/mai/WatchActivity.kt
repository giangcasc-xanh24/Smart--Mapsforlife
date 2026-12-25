package com.xanh24.go.mai

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Outline
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.media.MediaPlayer
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.speech.tts.TextToSpeech
import android.view.Gravity
import android.view.View
import android.view.ViewOutlineProvider
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Locale

/**
 * Mai trên đồng hồ Wear OS. Đồng hồ không có trình duyệt nên vẽ thẳng bằng Android: chạm vào mặt Mai để nói, nút gọi người nhà, nút báo khẩn.
 * Không chờ "Mai ơi" liên tục trên đồng hồ: micro mở suốt thì pin không đủ một ngày.
 */
class WatchActivity : Activity() {
    private lateinit var prefs: Prefs
    private lateinit var root: FrameLayout
    private val ui = Handler(Looper.getMainLooper())
    private val store by lazy { getSharedPreferences("mai_watch", Context.MODE_PRIVATE) }
    private var token = ""
    private var pron = ""
    private var people = JSONArray()
    private var busy = 0            // số thứ tự cuộc nói chuyện; đổi số là cuộc cũ tự dừng
    private var stt: Stt? = null
    private var player: MediaPlayer? = null
    private var tts: TextToSpeech? = null
    private var ttsOk = false
    private var screen = ""
    private var alive = false
    private val poll = Runnable { hello() }

    private val p get() = pron.ifEmpty { "bạn" }
    private val i get() = if (pron.isEmpty()) "Mai" else "cháu"
    private fun a(s: String) = if (pron.isEmpty()) s else "$s ạ"

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        prefs = Prefs(this)
        root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        setContentView(root)
        UpdateJob.plan(this)
        tts = TextToSpeech(this) { ok -> ttsOk = ok == TextToSpeech.SUCCESS && (tts?.setLanguage(Locale("vi", "VN")) ?: -1) >= 0 }
        page("load") { it.addView(label("Đang mở Mai…", 18f)) }
    }

    override fun onStart() { super.onStart(); alive = true; hello() }

    override fun onStop() {
        alive = false
        ui.removeCallbacks(poll)
        if (screen != "sos") quiet() // đang đếm ngược báo khẩn thì vẫn chạy tiếp dù màn đã tắt
        super.onStop()
    }

    override fun onDestroy() { ui.removeCallbacksAndMessages(null); tts?.shutdown(); super.onDestroy() }

    // ---------------------------------------------------------------- gắn máy
    private fun <T> net(work: () -> T, done: (T?, Exception?) -> Unit) {
        Thread {
            var r: T? = null; var e: Exception? = null
            try { r = work() } catch (x: Exception) { e = x }
            ui.post { if (!isDestroyed) done(r, e) }
        }.start()
    }

    private fun hello() {
        ui.removeCallbacks(poll)
        if (prefs.key.isEmpty()) return pair()
        net({ Net.json("/api/public/mai-app/hello", JSONObject().put("key", prefs.key).put("v", BuildConfig.VERSION_NAME), readMs = 20_000) }) { j, _ ->
            if (j == null) {
                if (token.isEmpty()) page("net") { it.addView(label("Đang chờ mạng", 20f)); it.addView(button("Thử lại", GREEN) { hello() }) }
                again(20_000)
            } else state(j)
        }
    }

    private fun again(ms: Long) { ui.removeCallbacks(poll); if (alive) ui.postDelayed(poll, ms) }

    private fun state(j: JSONObject) {
        when (j.optString("status")) {
            "waiting" -> { if (screen != "pair") return pair(); again(3000) }
            "consent" -> consent(j)
            "active" -> {
                token = j.optString("token"); pron = j.optString("pron"); people = j.optJSONArray("people") ?: JSONArray()
                if (screen in listOf("load", "net", "pair", "consent")) { home(); askPermissions() }
            }
            else -> { prefs.key = ""; token = ""; store.edit().clear().apply(); pair() }
        }
    }

    private fun pair() {
        page("load") { it.addView(label("Đang lấy mã…", 18f)) }
        net({ Net.json("/api/public/mai-app/pair", JSONObject().put("kind", "watch").put("model", Build.MODEL ?: "").put("v", BuildConfig.VERSION_NAME), readMs = 20_000) }) { j, _ ->
            if (j == null) { page("net") { it.addView(label("Chưa kết nối được", 18f)); it.addView(button("Thử lại", GREEN) { pair() }) }; return@net }
            prefs.key = j.optString("key")
            val code = j.optString("code")
            page("pair") { box ->
                box.addView(label("Con cháu quét mã", 14f))
                val s = (minOf(resources.displayMetrics.widthPixels, resources.displayMetrics.heightPixels) * 0.52f).toInt()
                box.addView(ImageView(this).apply { setImageBitmap(qr(j.optJSONArray("qr") ?: JSONArray())); scaleType = ImageView.ScaleType.FIT_CENTER; contentDescription = "Mã QR gắn máy" }, LinearLayout.LayoutParams(s, s))
                box.addView(label(code.take(3) + " " + code.drop(3), 24f, true))
            }
            again(3000)
        }
    }

    private fun consent(j: JSONObject) {
        val by = j.optString("by"); val b = j.optString("pron").ifEmpty { "bác" }
        page("consent") { box ->
            box.addView(label("$by nhờ Mai bầu bạn với $b", 18f, true))
            box.addView(label("Cháu là Mai, trợ lý ảo. Cháu sẽ báo cho $by: $b có trò chuyện không, vui hay mệt, có nhắc đau ốm gì; khi có dấu hiệu nguy cấp; " +
                "khi quá ${j.optInt("silent_hours", 24)} giờ không thấy $b trả lời. Cháu không kể nguyên văn.", 15f))
            box.addView(button("Đồng ý", GREEN) { agree(true) })
            box.addView(button("Không đồng ý", GRAY) { agree(false) })
        }
    }

    private fun agree(v: Boolean) = net({ Net.json("/api/public/mai-app/agree", JSONObject().put("key", prefs.key).put("agree", v), readMs = 20_000) }) { j, _ -> if (j != null) state(j) else again(1000) }

    private fun askPermissions() {
        val l = mutableListOf(Manifest.permission.RECORD_AUDIO)
        if (packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)) l += Manifest.permission.CALL_PHONE
        val need = l.filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (need.isNotEmpty()) requestPermissions(need.toTypedArray(), 7)
    }

    // ---------------------------------------------------------------- màn chính, nói chuyện
    private fun home() {
        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        page("home") { box ->
            box.addView(face(0.46f) { talk() })
            box.addView(label("Chạm để nói với Mai", 16f, true))
            box.addView(LinearLayout(this).apply {
                gravity = Gravity.CENTER
                addView(button("Gọi nhà", GRAY) { family() }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(4) })
                addView(button("Báo khẩn", RED) { sos() }, LinearLayout.LayoutParams(0, -2, 1f))
            }, LinearLayout.LayoutParams(-1, -2))
        }
    }

    private fun quiet() {
        busy++
        stt?.stop(true); stt = null
        runCatching { player?.release() }; player = null
        tts?.stop()
        if (screen == "talk") home()
    }

    private var line: TextView? = null
    private fun talk() {
        quiet()
        val g = busy
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        page("talk") { box ->
            box.addView(face(0.26f) { quiet() })
            line = label("", 18f).also { box.addView(it) }
            box.addView(button("Dừng", GRAY) { quiet() })
        }
        listen(g, true)
    }

    private fun listen(g: Int, first: Boolean) {
        line?.text = a(p.replaceFirstChar { it.uppercase() } + " nói đi"); buzz(60)
        stt = Stt(this, null, { t -> if (g == busy) line?.text = t }) { text, err ->
            stt = null
            if (g == busy) when {
                err == "mic" -> { askPermissions(); say(g, a("Đồng hồ chưa cho Mai dùng micro, bấm Cho phép giúp $i")) { quiet() } }
                text.isEmpty() -> if (first) say(g, a("$i chưa nghe rõ, chạm vào mặt Mai rồi nói lại".replaceFirstChar { it.uppercase() })) { quiet() } else quiet()
                else -> ask(g, text)
            }
        }.also { it.start() }
    }

    private fun chat(): String {
        store.getString("chat", "")?.takeIf { it.isNotEmpty() }?.let { return it }
        return Net.json("/api/public/guest/start", JSONObject(), token).getString("token").also { store.edit().putString("chat", it).apply() }
    }

    private fun ask(g: Int, text: String) {
        line?.text = "Mai đang nghĩ…"
        net({
            val b = JSONObject().put("q", text)
            try { Net.json("/api/public/guest/${chat()}/ask", b, token) } catch (e: Net.Err) {
                if (e.status != 403 && e.status != 404) throw e
                store.edit().remove("chat").apply()
                Net.json("/api/public/guest/${chat()}/ask", b, token)
            }
        }) { j, e ->
            if (g != busy) return@net
            if (j == null) return@net say(g, if (e is Net.Err) e.message ?: "Máy chủ đang bận" else a("Đồng hồ đang mất mạng nên $i chưa trả lời được")) { quiet() }
            if (j.optBoolean("care_flush")) Thread { runCatching { Net.json("/api/public/care/flush", JSONObject(), token) } }.start()
            val tel = j.optJSONArray("tel")
            say(g, j.optString("text").ifEmpty { a("$i nghe rồi") }) { if (tel != null && tel.length() > 0) dial(tel) else listen(g, false) }
        }
    }

    /** Đọc bằng giọng Mai của máy chủ; lỗi thì dùng giọng có sẵn trên đồng hồ; không có nữa thì để chữ đủ lâu cho kịp đọc. */
    private fun say(g: Int, text: String, then: () -> Unit) {
        line?.text = text
        net({ File(cacheDir, "say.mp3").apply { writeBytes(Net.raw("/api/public/mai/tts", JSONObject().put("text", text).put("lang", "vi").toString().toByteArray(), "application/json", readMs = 30_000)) } }) { f, _ ->
            if (g != busy) return@net
            var over = false
            val end = { if (!over) { over = true; runCatching { player?.release() }; player = null; if (g == busy) then() } }
            val ok = f != null && runCatching {
                player = MediaPlayer().apply {
                    setDataSource(f.path); setOnCompletionListener { end() }; setOnErrorListener { _, _, _ -> end(); true }; prepare(); start()
                }
            }.isSuccess
            if (!ok) {
                if (ttsOk) tts?.speak(text.take(3500), TextToSpeech.QUEUE_FLUSH, null, "mai")
                ui.postDelayed({ end() }, 1500L + text.length * 75L)
            }
        }
    }

    // ---------------------------------------------------------------- gọi người nhà, báo khẩn
    private fun family() {
        page("call") { box ->
            box.addView(label(if (Phone.can(this)) a("Gọi ai") + "?" else "Đồng hồ không có SIM. Dùng nút Báo khẩn để nhắn cho người nhà.", 17f, true))
            if (Phone.can(this)) for (k in 0 until people.length()) people.getJSONObject(k).let { x -> if (x.optString("phone").isNotEmpty()) box.addView(button(x.optString("name"), GREEN) { Phone.call(this, x.optString("phone")) }) }
            if (Phone.can(this)) box.addView(button("115", RED) { Phone.call(this, "115") })
            box.addView(button("Quay lại", GRAY) { home() })
        }
    }

    private fun dial(tel: JSONArray) = page("call") { box ->
        for (k in 0 until tel.length()) tel.getJSONObject(k).let { x -> box.addView(button(x.optString("label"), RED) { Phone.call(this, x.optString("num")) }) }
        box.addView(button("Quay lại", GRAY) { home() })
    }

    private fun sos() {
        quiet()
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val num = label("5", 56f, true)
        page("sos") { box ->
            box.addView(label("Báo cho người nhà sau", 16f)); box.addView(num)
            box.addView(button("Bấm nhầm, huỷ", GRAY) { home() })
        }
        fun tick(n: Int) {
            if (screen != "sos") return
            if (n == 0) return fire(0)
            num.text = n.toString(); buzz(200)
            ui.postDelayed({ tick(n - 1) }, 1000)
        }
        tick(5)
    }

    private fun fire(k: Int) {
        if (k == 0) done("Đang báo cho người nhà…")
        net({ Net.json("/api/public/mai-app/sos", JSONObject().put("key", prefs.key), readMs = 25_000) }) { j, _ ->
            if (j == null) { if (k == 0) done("Mạng yếu, đồng hồ đang thử gửi lại. Gọi điện ngay nhé."); if (k < 20) ui.postDelayed({ fire(k + 1) }, 4000); return@net }
            val who = j.optJSONArray("told") ?: JSONArray()
            buzz(500)
            done(if (who.length() > 0) "Đã báo tin cho " + (0 until who.length()).joinToString(", ") { who.getString(it) } else "Chưa có người nhà nhận tin. Gọi 115 hoặc người ở gần ngay nhé.")
        }
    }

    private fun done(t: String) = page("done") { box ->
        box.addView(label(t, 18f, true))
        if (Phone.can(this)) { box.addView(button("Gọi 115", RED) { Phone.call(this, "115") }); if (people.length() > 0) box.addView(button("Gọi người nhà", GREEN) { family() }) }
        box.addView(button("Xong", GRAY) { home() })
    }

    // ---------------------------------------------------------------- vẽ
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    /** Một màn cuộn được, nội dung nằm trong phần giữa của mặt tròn. */
    private fun page(name: String, fill: (LinearLayout) -> Unit) {
        screen = name; line = null
        val side = (resources.displayMetrics.widthPixels * if (resources.configuration.isScreenRound) 0.13f else 0.05f).toInt()
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(side, side, side, side) }
        fill(box)
        root.removeAllViews()
        root.addView(ScrollView(this).apply { isFillViewport = true; isVerticalScrollBarEnabled = false; addView(box, FrameLayout.LayoutParams(-1, -2)) }, FrameLayout.LayoutParams(-1, -1))
    }

    private fun label(t: String, size: Float, bold: Boolean = false) = TextView(this).apply {
        text = t; textSize = size; setTextColor(Color.WHITE); gravity = Gravity.CENTER; setPadding(0, dp(3), 0, dp(3)); if (bold) typeface = Typeface.DEFAULT_BOLD
    }

    private fun button(t: String, color: Int, act: () -> Unit) = TextView(this).apply {
        text = t; textSize = 16f; setTextColor(Color.WHITE); typeface = Typeface.DEFAULT_BOLD; gravity = Gravity.CENTER; minHeight = dp(48)
        setPadding(dp(6), dp(4), dp(6), dp(4)); background = GradientDrawable().apply { setColor(color); cornerRadius = dp(24).toFloat() }
        layoutParams = LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(6) }
        isFocusable = true; setOnClickListener { act() }
    }

    private fun face(part: Float, act: () -> Unit) = ImageView(this).apply {
        val s = (resources.displayMetrics.widthPixels * part).toInt()
        layoutParams = LinearLayout.LayoutParams(s, s)
        setImageResource(R.drawable.mai_face); scaleType = ImageView.ScaleType.CENTER_CROP; contentDescription = "Nói với Mai"
        outlineProvider = object : ViewOutlineProvider() { override fun getOutline(v: View, o: Outline) = o.setOval(0, 0, v.width, v.height) }
        clipToOutline = true; setOnClickListener { act() }
    }

    private fun qr(rows: JSONArray): Bitmap {
        val n = rows.length().coerceAtLeast(1); val k = 8; val q = 2
        val b = Bitmap.createBitmap((n + 2 * q) * k, (n + 2 * q) * k, Bitmap.Config.ARGB_8888)
        val c = Canvas(b).apply { drawColor(Color.WHITE) }
        val ink = Paint().apply { color = Color.BLACK }
        for (y in 0 until rows.length()) rows.getString(y).forEachIndexed { x, ch ->
            if (ch == '1') c.drawRect(((x + q) * k).toFloat(), ((y + q) * k).toFloat(), ((x + q + 1) * k).toFloat(), ((y + q + 1) * k).toFloat(), ink)
        }
        return b
    }

    @SuppressLint("MissingPermission")
    @Suppress("DEPRECATION")
    private fun buzz(ms: Long) {
        val v = getSystemService(VIBRATOR_SERVICE) as Vibrator
        if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE)) else v.vibrate(ms)
    }

    private companion object {
        val GREEN = Color.rgb(0, 112, 47)
        val RED = Color.rgb(180, 35, 24)
        val GRAY = Color.rgb(55, 65, 60)
    }
}
