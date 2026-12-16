package com.xanh24.go.kiosk

import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.os.UserManager
import android.speech.tts.TextToSpeech
import android.text.InputType
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.net.ConnectivityManager
import android.net.Network
import android.webkit.WebView
import android.webkit.WebViewClient
import android.webkit.RenderProcessGoneDetail
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import java.security.MessageDigest
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/**
 * Màn hình chính. Ba trạng thái:
 *  - Chưa ghép nối: hiện mã 6 số to để admin nhập ở /admin → Đội màn hình.
 *  - LCD cảm ứng: chạy trang kiosk Maps for Life trong WebView, chỉ cho phép tên miền Xanh24.
 *  - LED: trình phát quảng cáo gốc (PlayerView, phát được khi mất mạng) + QR mời đặt quảng cáo ở góc;
 *    không có quảng cáo nào thì hiện màn chờ với QR lớn.
 * Menu kỹ thuật: chạm nhanh 5 lần góc trên bên phải (hoặc giữ phím MENU trên điều khiển box) + PIN riêng từng màn.
 */
class MainActivity : Activity() {
    private lateinit var prefs: Prefs
    private lateinit var root: FrameLayout
    private var web: WebView? = null
    private var statusView: TextView? = null
    private val ui = Handler(Looper.getMainLooper())
    private val taps = ArrayList<Long>()
    private var shownState = ""
    private var player: PlayerView? = null
    /** Trang kiosk chưa tải được (mất mạng ngay lúc khởi động, chưa có bản lưu): đang hiện màn chờ kết nối. */
    private var webDown = false
    private var webStart = ""
    private var failedUrl: String? = null
    private var netCb: ConnectivityManager.NetworkCallback? = null
    private val mediaCache by lazy { MediaCache(this) }
    private var pinAsked = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        prefs = Prefs(this)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        setContentView(root)
        applyDeviceOwnerPolicies()
        KioskService.start(this)
        render(force = true)
        watchNetwork()
        Power.onChange = { sleep -> applySleep(sleep) }
        runCatching { Power.apply(this) }
        if (Power.asleep) applySleep(true)
    }

    // ---------------------------------------------------------------- hẹn giờ bật/tắt (Power.kt)
    private var sleepView: View? = null

    /**
     * Vào / ra giờ ngủ theo lịch. Trang kiosk dừng quảng cáo (x24Power), WebView tạm dừng hẳn (không chạy hẹn giờ JS,
     * không ghi lượt phát), trình phát LED dừng. Device Owner: Power.kt tắt màn bằng lockNow(); chưa Device Owner:
     * phủ màn đen, độ sáng tối thiểu, bỏ giữ sáng để Android tự tắt màn nếu có hẹn giờ tắt màn.
     */
    private fun applySleep(sleep: Boolean) {
        val w = web
        if (sleep) {
            w?.evaluateJavascript("window.x24Power&&window.x24Power(0)", null)
            ui.postDelayed({ if (Power.asleep) { web?.onPause(); web?.pauseTimers() } }, 800)
            player?.stop()
            if (sleepView == null) {
                val v = View(this).apply { setBackgroundColor(Color.BLACK); isClickable = true }
                addContentView(v, android.view.ViewGroup.LayoutParams(-1, -1))
                sleepView = v
            }
            window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            window.attributes = window.attributes.apply { screenBrightness = 0.01f }
        } else {
            sleepView?.let { (it.parent as? android.view.ViewGroup)?.removeView(it) }
            sleepView = null
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            window.attributes = window.attributes.apply { screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE }
            w?.resumeTimers(); w?.onResume()
            w?.evaluateJavascript("window.x24Power&&window.x24Power(1)", null)
            player?.start()
            if (Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(true); setTurnScreenOn(true) }
            ui.postDelayed({ if (Build.VERSION.SDK_INT >= 27 && !Power.asleep) setTurnScreenOn(false) }, 5000)
        }
    }

    override fun onDestroy() {
        netCb?.let { cb -> runCatching { (getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager).unregisterNetworkCallback(cb) } }
        netCb = null
        ui.removeCallbacksAndMessages(null)
        runCatching { tts?.shutdown() }
        tts = null
        if (Power.onChange != null) Power.onChange = null
        super.onDestroy()
    }

    /**
     * Có mạng trở lại: tải lại trang kiosk nếu lúc trước không tải được, và báo trang lấy dữ liệu mới ngay
     * (không phải chờ chu kỳ 20 giây). Dịch vụ nền cũng đồng bộ lịch phát + tải video ngay lúc này.
     */
    private fun watchNetwork() {
        val cm = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                ui.postDelayed({ onNetworkBack() }, 2500) // chờ DNS/route ổn định
            }
        }
        runCatching { cm.registerDefaultNetworkCallback(cb); netCb = cb }
    }

    private fun onNetworkBack() {
        val w = web ?: return
        if (webDown) { KioskService.logLater(this, "info", "web.reconnect", "Có mạng, tải lại trang kiosk"); failedUrl = null; w.loadUrl(webStart) }
        else w.evaluateJavascript("window.x24Online&&window.x24Online()", null)
    }

    /** Màn chờ kết nối (nền tối, không trắng) khi chưa từng tải được trang kiosk và đang mất mạng. */
    private fun offlineHtml(): String {
        val name = prefs.config()?.optString("name").orEmpty().replace(Regex("[<>&\"']"), "")
        return "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>" +
            "<body style='margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;" +
            "background:#0b0f14;color:#e8eef5;font-family:sans-serif;text-align:center'>" +
            "<div style='font-size:7vmin;font-weight:800'>Xanh24 <span style='color:#ff7a1a'>Go!</span></div>" +
            "<div style='font-size:3vmin;margin-top:2vmin;opacity:.8'>$name</div>" +
            "<div style='font-size:2.6vmin;margin-top:6vmin;opacity:.7'>Đang chờ kết nối mạng… màn hình sẽ tự mở lại khi có mạng</div></body>"
    }

    override fun onResume() {
        super.onResume()
        hideSystemUi()
        ensureLocked()
        KioskService.listener = { ev -> onServiceEvent(ev) }
        render()
        if (Power.asleep) applySleep(true) else { if (sleepView != null) applySleep(false); web?.resumeTimers(); player?.start() }
        ScreenShot.onAdShown = { id -> onAdShown(id) }
        ui.removeCallbacks(shotTick)
        ui.postDelayed(shotTick, 90_000L) // ảnh đầu tiên sau khi màn ổn định
    }

    private val pageLogBudget = longArrayOf(0, 0)

    /** Lần chụp bằng chứng gần nhất của từng quảng cáo (giây). */
    private val proofAt = HashMap<Long, Long>()

    /**
     * Bằng chứng phát: quảng cáo đã lên lịch cho màn này vừa hiện → 6 giây sau (đã qua hiệu ứng chuyển cảnh, video đang chạy)
     * chụp một ảnh gắn đúng mã quảng cáo, nếu lúc đó nó vẫn đang hiện. Mỗi quảng cáo tối đa một ảnh mỗi proof_every_sec.
     */
    private fun onAdShown(id: Long) {
        if (id <= 0 || !prefs.paired || Power.asleep) return
        val every = prefs.config()?.optInt("proof_every_sec", 0) ?: 0
        if (every <= 0) return
        val t = System.currentTimeMillis() / 1000
        if (t - (proofAt[id] ?: 0L) < every) return
        if (PlaylistStore(this).items().none { it.id == id && it.activeAt(t) }) return // không có trong lịch phát của màn
        ui.postDelayed({
            if (ScreenShot.currentAdId == id && prefs.paired) {
                proofAt[id] = System.currentTimeMillis() / 1000
                ScreenShot.capture(this, root, ui, "proof")
            }
        }, 6000L)
    }

    /** Chụp màn hình định kỳ để giám sát (khoảng cách do máy chủ cấu hình, 0 = tắt). */
    private val shotTick = object : Runnable {
        override fun run() {
            val sec = prefs.config()?.optInt("shot_interval_sec", 0) ?: 0
            if (sec > 0 && prefs.paired && !Power.asleep) ScreenShot.capture(this@MainActivity, root, ui, "watch")
            ui.postDelayed(this, (if (sec > 0) sec else 600).coerceAtLeast(300) * 1000L)
        }
    }

    override fun onPause() {
        KioskService.listener = null
        ScreenShot.onAdShown = null
        ui.removeCallbacks(shotTick)
        player?.stop()
        super.onPause()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) hideSystemUi()
    }

    @Suppress("DEPRECATION")
    private fun hideSystemUi() {
        window.decorView.systemUiVisibility = (View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN
                or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN)
    }

    private fun onServiceEvent(ev: String) {
        when {
            ev.startsWith("status:") -> statusView?.text = ev.removePrefix("status:")
            ev == "playlist" -> Unit // trình phát tự đọc danh sách mới ở mục kế tiếp
            ev == "shot" -> if (prefs.paired) ScreenShot.capture(this, root, ui, "request")
            // "config": chỉ dựng lại khi thứ ảnh hưởng tới màn hình đổi (URL trang, hướng, tên miền cho phép).
            // Ép dựng lại ở mỗi lần cấu hình đổi làm WebView bị huỷ + tải lại (chớp đen) mỗi khi máy chủ đổi một trường bất kỳ.
            else -> render(force = ev == "paired" || ev == "revoked")
        }
    }

    // ---------------------------------------------------------------- giao diện
    private fun render(force: Boolean = false) {
        val state = when {
            !prefs.paired -> "pair:" + (prefs.pairCode ?: "")
            // App LED chỉ phát quảng cáo, kể cả khi cấu hình ghi nhầm LCD
            // LCD: trang Maps for Life; SB: trang kiosk toà nhà /sb/kiosk/ (cùng trình WebView, khác URL)
            BuildConfig.PROFILE != "led" && prefs.profile() == BuildConfig.PROFILE ->
                "lcd:" + (prefs.config()?.optString("kiosk_url") ?: "") + "|" + (prefs.config()?.optString("orientation") ?: "") + (prefs.config()?.optInt("rotation", 90) ?: 90) +
                    "|" + (prefs.config()?.optJSONArray("allowed_hosts")?.toString() ?: "")
            else -> "led:" + (prefs.config()?.optString("device_code") ?: "") + "|" + (prefs.config()?.optString("name") ?: "") +
                "|" + (prefs.config()?.optString("partner_url") ?: "") + "|" + (prefs.config()?.optJSONObject("display")?.toString() ?: "")
        }
        if (state == shownState && !force) return
        shownState = state
        web?.let { root.removeView(it); it.destroy() }
        web = null
        player?.stop()
        player = null
        KioskService.nowPlaying = ""
        root.removeAllViews()
        when {
            state.startsWith("pair:") -> showPairing()
            state.startsWith("lcd:") -> showLcd()
            else -> showLed()
        }
        ensureLocked() // vừa ghép nối xong: khoá luôn, không chờ lần mở lại
    }

    private fun text(s: String, size: Float, bold: Boolean = false, color: Int = Color.WHITE) = TextView(this).apply {
        text = s; textSize = size; setTextColor(color); gravity = Gravity.CENTER
        if (bold) typeface = Typeface.DEFAULT_BOLD
        setPadding(24, 12, 24, 12)
    }

    private fun column(vararg views: View): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER
        setBackgroundColor(Color.rgb(11, 93, 99))
        views.forEach { addView(it) }
    }

    private fun showPairing() {
        val code = prefs.pairCode
        statusView = text(KioskService.lastStatus.ifEmpty { "Đang kết nối máy chủ…" }, 16f, color = Color.rgb(200, 230, 230))
        val shown = if (code != null) code.substring(0, 3) + " " + code.substring(3) else "…"
        root.addView(column(
            text(getString(R.string.app_name), 28f, bold = true),
            text("Mã ghép nối", 20f, color = Color.rgb(200, 230, 230)),
            text(shown, 96f, bold = true, color = Color.rgb(242, 193, 78)),
            text("Vào xanh24.com/admin → Đội màn hình → Ghép nối màn hình, nhập mã này" +
                (when (BuildConfig.PROFILE) { "led" -> " và chọn loại LED"; "sb" -> " và chọn loại SB (toà nhà)"; else -> "" }) + ".\nMã đổi sau 10 phút.", 18f),
            statusView!!,
            text("Phiên bản ${BuildConfig.VERSION_NAME} · ${Build.MANUFACTURER} ${Build.MODEL} · Android ${Build.VERSION.RELEASE}", 13f, color = Color.rgb(160, 200, 200)),
        ), FrameLayout.LayoutParams(-1, -1))
        // Cập nhật mã khi dịch vụ xin mã mới
        ui.postDelayed({ if (!prefs.paired && shownState != "pair:" + (prefs.pairCode ?: "")) render() }, 3000)
    }

    private fun showLed() {
        val cfg = prefs.config()
        // Khung hình LED: chỉ vẽ trong vùng card LED lấy từ tín hiệu HDMI (đặt ở Admin → Đội màn hình)
        val disp = LedDisplay.parse(cfg?.optJSONObject("display"))
        val frame = LedFrame(this, disp)
        root.addView(frame, FrameLayout.LayoutParams(-1, -1))
        val stage = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        frame.addView(stage)
        if (disp.test) {
            // Khung căn chỉnh thay cho quảng cáo, đến khi tắt trong Admin
            stage.addView(LedTestPattern(this, disp), FrameLayout.LayoutParams(-1, -1))
            badge = null
            return
        }
        val standby = standbyView(cfg)
        stage.addView(standby, FrameLayout.LayoutParams(-1, -1))
        val p = PlayerView(this, PlaylistStore(this), MediaCache(this), allowedHosts()) { empty ->
            player?.visibility = if (empty) View.GONE else View.VISIBLE
            badge?.visibility = if (empty) View.GONE else View.VISIBLE
        }
        p.fit = disp.fit
        stage.addView(p, FrameLayout.LayoutParams(-1, -1))
        player = p
        // QR nhỏ ở góc khi đang phát quảng cáo: ai muốn đặt quảng cáo vẫn quét được (tắt được cho màn LED nhỏ)
        val qr = if (disp.qr) QrView.parse(cfg?.optJSONArray("partner_qr")) else emptyList()
        badge = null
        if (qr.isNotEmpty()) {
            val b = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER
                setBackgroundColor(Color.WHITE); setPadding(10, 10, 10, 6)
            }
            val label = TextView(this).apply { text = "Đặt quảng cáo"; textSize = 12f; setTextColor(Color.BLACK); gravity = Gravity.CENTER }
            stage.addView(b, FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM or Gravity.END).apply { setMargins(0, 0, 24, 24) })
            // Cỡ QR theo vùng LED thật (biết sau khi đo khung)
            stage.post {
                val side = (minOf(stage.width, stage.height) * 0.18f).toInt().coerceAtLeast(48)
                b.addView(QrView(this@MainActivity, qr), LinearLayout.LayoutParams(side, side))
                if (side >= 96) b.addView(label)
            }
            badge = b
        }
        ui.post(nowPlayingTick)
        p.start()
    }

    private var badge: View? = null

    private val nowPlayingTick = object : Runnable {
        override fun run() {
            val p = player ?: return
            KioskService.nowPlaying = p.nowPlaying
            ui.postDelayed(this, 5000)
        }
    }

    private fun standbyView(cfg: org.json.JSONObject?): View {
        statusView = text(KioskService.lastStatus, 14f, color = Color.rgb(160, 200, 200))
        val col = column(
            text("Xanh24 Go!", 56f, bold = true),
            text(cfg?.optString("name") ?: "", 22f),
        )
        // Lời mời đặt quảng cáo: quét QR → cổng Partner chọn sẵn màn này (đăng ký/đăng nhập → lập chiến dịch → phát)
        val qr = QrView.parse(cfg?.optJSONArray("partner_qr"))
        if (qr.isNotEmpty()) {
            val side = (minOf(resources.displayMetrics.widthPixels, resources.displayMetrics.heightPixels) * 0.38f).toInt()
            col.addView(QrView(this, qr), LinearLayout.LayoutParams(side, side).apply { gravity = Gravity.CENTER; topMargin = 16 })
            col.addView(text("Quét mã để đặt quảng cáo trên màn hình này", 20f, bold = true, color = Color.rgb(242, 193, 78)))
        }
        col.addView(statusView!!)
        return col
    }

    private fun allowedHosts(): Set<String> {
        val out = HashSet<String>()
        Uri.parse(prefs.server).host?.let { out.add(it) }
        prefs.config()?.optJSONArray("allowed_hosts")?.let { a -> for (i in 0 until a.length()) out.add(a.optString(i).trim().lowercase()) }
        return out
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun showLcd() {
        val cfg = prefs.config() ?: return showLed()
        if (BuildConfig.PROFILE == "sb") {
            // Kiosk toà nhà: màn dọc mặc định, màn ngang tuỳ chọn (cấu hình từng màn ở hồ sơ toà nhà)
            requestedOrientation = when (cfg.optString("orientation")) {
                // Ép hướng cố định (không theo cảm biến): màn kiosk thường không có cảm biến xoay.
                // Nếu Android bỏ qua yêu cầu này (một số máy màn lớn), trang kiosk tự xoay nội dung.
                "landscape" -> android.content.pm.ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
                "portrait" -> if (cfg.optInt("rotation", 90) == 270) android.content.pm.ActivityInfo.SCREEN_ORIENTATION_REVERSE_PORTRAIT
                              else android.content.pm.ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
                else -> android.content.pm.ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
            }
        }
        val start = Api(prefs).absolute(cfg.optString("kiosk_url", "/?mode=kiosk"))
        val hosts = allowedHosts()
        val offline = WebOffline(this, mediaCache, hosts)
        webStart = start
        webDown = false
        val w = WebView(this)
        w.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = false
            setSupportMultipleWindows(false)
            javaScriptCanOpenWindowsAutomatically = false
            userAgentString = "$userAgentString Xanh24GoKiosk/${BuildConfig.VERSION_NAME}"
        }
        w.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                val u = req.url
                val ok = u.scheme == "https" && (u.host?.lowercase() in hosts)
                if (!ok) KioskService.logLater(this@MainActivity, "security", "web.blocked", (u.host ?: u.scheme ?: "").take(100))
                return !ok
            }

            override fun shouldInterceptRequest(view: WebView, req: WebResourceRequest): WebResourceResponse? = offline.intercept(req)

            override fun onReceivedError(view: WebView, req: WebResourceRequest, err: WebResourceError) {
                if (!req.isForMainFrame) return
                // Không để WebView hiện trang lỗi trắng: hiện màn chờ tối, thử lại mỗi 15 giây và ngay khi có mạng
                webDown = true
                failedUrl = req.url.toString()
                view.stopLoading()
                view.loadDataWithBaseURL(null, offlineHtml(), "text/html", "utf-8", null)
                ui.removeCallbacks(retryWeb)
                ui.postDelayed(retryWeb, 15_000)
            }

            override fun onPageFinished(view: WebView, url: String?) {
                // onPageFinished cũng chạy cho lượt tải vừa lỗi: chỉ coi là đã mở được khi không phải URL vừa lỗi
                if (url != null && url.startsWith("https://") && url != failedUrl) { webDown = false; ui.removeCallbacks(retryWeb) }
            }

            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                KioskService.logLater(this@MainActivity, "error", "web.crash", "renderer gone")
                ui.post { render(force = true) }
                return true
            }
        }
        w.webChromeClient = NoPosterChrome()
        w.setBackgroundColor(Color.BLACK)
        // Trang kiosk báo mỗi quảng cáo hiển thị ở chế độ chờ → app ghi lượt phát có chữ ký (thay cho proof của trang)
        w.addJavascriptInterface(AdBridge(), "X24Go")
        root.addView(w, FrameLayout.LayoutParams(-1, -1))
        web = w
        statusView = null
        w.loadUrl(start)
    }

    private val retryWeb = object : Runnable {
        override fun run() {
            if (!webDown) return
            failedUrl = null
            web?.loadUrl(webStart)
        }
    }

    // ---------------------------------------------------------------- giọng nói (lời chào khi khách chạm "Chạm để bắt đầu")
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private var ttsPending: Pair<String, String>? = null

    /** Đọc [text] bằng giọng Android (Google TTS có tiếng Việt). Khởi tạo lần đầu mất ~1 giây: câu đầu được giữ lại và đọc khi sẵn sàng. */
    private fun sayNow(text: String, lang: String) {
        val e = tts
        if (e == null) {
            ttsPending = text to lang
            tts = TextToSpeech(this) { st ->
                ttsReady = st == TextToSpeech.SUCCESS
                if (!ttsReady) KioskService.logLater(this@MainActivity, "warn", "tts.init", "TextToSpeech không khởi tạo được ($st)")
                ui.post { ttsPending?.let { (t, l) -> ttsPending = null; if (ttsReady) sayNow(t, l) } }
            }
            return
        }
        if (!ttsReady) { ttsPending = text to lang; return }
        val loc = java.util.Locale.forLanguageTag(lang)
        val ok = runCatching { e.isLanguageAvailable(loc) }.getOrDefault(TextToSpeech.LANG_NOT_SUPPORTED)
        if (ok >= TextToSpeech.LANG_AVAILABLE) e.language = loc
        else KioskService.logLater(this, "warn", "tts.lang", "Máy chưa có giọng $lang (cài Google Text-to-Speech + gói tiếng Việt)")
        e.speak(text, TextToSpeech.QUEUE_FLUSH, null, "x24welcome")
    }

    /** Cầu nối cho trang kiosk (chỉ chạy trên tên miền cho phép). Chỉ nhận mã quảng cáo có trong danh sách phát của màn này. */
    inner class AdBridge {
        @JavascriptInterface
        fun native(): Boolean = true

        @JavascriptInterface
        /** Trang kiosk có bàn phím ảo riêng: tắt bàn phím Android nếu nó vẫn bật lên (cửa sổ ngang → bàn phím nằm ngang, che màn). */
        fun hideIme() {
            ui.post {
                val w = web ?: return@post
                val imm = getSystemService(Context.INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager
                imm.hideSoftInputFromWindow(w.windowToken, 0)
            }
        }

        @JavascriptInterface
        /**
         * Ảnh/video đã nằm sẵn trên máy chưa. Trang chỉ phát quảng cáo đã tải về (không phát trực tiếp từ mạng)
         * để mạng yếu không làm giật; tệp chưa tải xong thì chờ lượt sau. Link không tải về được (không phải https) → true.
         */
        fun cached(url: String): Boolean = !url.startsWith("https://") || mediaCache.has(url)

        @JavascriptInterface
        /** Trang báo quảng cáo đang hiển thị ("0" khi không có), để ảnh chụp màn hình ghi đúng quảng cáo. */
        fun showing(adId: String) {
            val id = adId.toLongOrNull() ?: 0
            ui.post { ScreenShot.adShown(id) }
        }

        @JavascriptInterface
        /** Trang kiosk ghi nhật ký chẩn đoán (quảng cáo không phát được, tệp chưa tải về) vào nhật ký màn trên máy chủ. Tối đa 40 dòng/giờ. */
        fun log(type: String, message: String) {
            val h = System.currentTimeMillis() / 3_600_000L
            synchronized(pageLogBudget) {
                if (pageLogBudget[0] != h) { pageLogBudget[0] = h; pageLogBudget[1] = 0 }
                if (pageLogBudget[1] >= 40) return
                pageLogBudget[1]++
            }
            val t = type.filter { it.isLetterOrDigit() || it == '.' || it == '_' }.take(40)
            KioskService.logLater(this@MainActivity, "warn", "page.$t", message.take(300))
        }

        @JavascriptInterface
        /** Trang nhờ app đọc một câu (lời chào khi khách bắt đầu phiên). [lang] dạng vi-VN / en-US. */
        fun speak(text: String, lang: String) {
            val t = text.take(300)
            val l = if (lang.matches(Regex("^[a-zA-Z]{2}(-[a-zA-Z]{2})?$"))) lang else "vi-VN"
            ui.post { sayNow(t, l) }
        }

        @JavascriptInterface
        /** Trang báo góc đang xoay nội dung (0/90/180/270) để ảnh chụp được xoay lại cho đúng chiều. */
        fun orient(deg: String) {
            ScreenShot.contentRot = (deg.toIntOrNull() ?: 0).let { if (it in setOf(0, 90, 180, 270)) it else 0 }
        }

        @JavascriptInterface
        /** Gọi khi một quảng cáo vừa hiển thị xong; [ms] là thời gian đã hiển thị. */
        fun played(adId: String, ms: String) {
            val id = adId.toLongOrNull() ?: return
            val t = System.currentTimeMillis() / 1000
            val item = PlaylistStore(this@MainActivity).items().firstOrNull { it.id == id && it.activeAt(t) } ?: return
            val dur = (ms.toLongOrNull() ?: item.durationSec * 1000L).coerceIn(0, item.durationSec * 1000L + 60_000L)
            if (dur < 3000) return // hiển thị dưới 3 giây (khách chạm màn ngay) không tính
            PlayLog.record(this@MainActivity, id, t - dur / 1000, dur, offline = false, minGapSec = (item.durationSec - 1).toLong().coerceAtLeast(2))
            KioskService.nowPlaying = "$id:${item.title}".take(120)
        }
    }

    // ---------------------------------------------------------------- menu kỹ thuật
    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        if (ev.actionMasked == MotionEvent.ACTION_DOWN) {
            val w = root.width.coerceAtLeast(1)
            val h = root.height.coerceAtLeast(1)
            if (ev.x > w * 0.85f && ev.y < h * 0.15f) {
                val t = SystemClock.uptimeMillis()
                taps.add(t)
                taps.removeAll { t - it > 3000 }
                if (taps.size >= 5) { taps.clear(); askPin() }
            }
        }
        return super.dispatchTouchEvent(ev)
    }

    private val backs = ArrayList<Long>()

    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        // Android box không có cảm ứng, remote mỗi hãng một kiểu. Mở menu kỹ thuật bằng một trong ba cách:
        //  giữ phím MENU ~1 giây, giữ OK ~5 giây, hoặc bấm BACK 5 lần trong 3 giây.
        if (keyCode == KeyEvent.KEYCODE_MENU && event.repeatCount >= 20) { askPin(); return true }
        if ((keyCode == KeyEvent.KEYCODE_DPAD_CENTER || keyCode == KeyEvent.KEYCODE_ENTER) && event.repeatCount == 100) { askPin(); return true }
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            if (event.repeatCount == 0) {
                val t = SystemClock.uptimeMillis()
                backs.add(t)
                backs.removeAll { t - it > 3000 }
                if (backs.size >= 5) { backs.clear(); askPin(); return true }
            }
            if (web?.canGoBack() == true) web?.goBack()
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    @Deprecated("Kiosk: chặn nút Back")
    override fun onBackPressed() { /* không thoát */ }

    private fun lockoutLeft(): Long {
        val sp = getSharedPreferences("x24go_pin", Context.MODE_PRIVATE)
        return (sp.getLong("until", 0) - System.currentTimeMillis()) / 1000
    }

    private fun pinFailed() {
        val sp = getSharedPreferences("x24go_pin", Context.MODE_PRIVATE)
        val n = sp.getInt("fails", 0) + 1
        val e = sp.edit().putInt("fails", n)
        if (n >= 5) e.putLong("until", System.currentTimeMillis() + 5 * 60_000L).putInt("fails", 0)
        e.apply()
        KioskService.logLater(this, "security", "menu.pin_failed", "Sai PIN lần $n")
    }

    private fun askPin() {
        val left = lockoutLeft()
        if (left > 0) return toast("Đã nhập sai nhiều lần. Thử lại sau $left giây")
        val pin = prefs.config()?.optJSONObject("pin")
        if (pin == null || pin.optString("hash").isEmpty()) {
            // Chưa ghép nối: cho mở menu rút gọn (chỉ thông tin + cài đặt mạng) để kỹ thuật viên lắp đặt
            if (!prefs.paired) return showMenu(limited = true)
            return toast("Màn hình chưa có PIN. Đặt PIN ở trang quản trị → Đội màn hình")
        }
        val onPin: (String) -> Unit = { entered ->
            if (checkPin(entered, pin.optString("salt"), pin.optInt("iter", 60000), pin.optString("hash"))) {
                getSharedPreferences("x24go_pin", Context.MODE_PRIVATE).edit().putInt("fails", 0).apply()
                KioskService.logLater(this, "security", "menu.open", "Mở menu kỹ thuật")
                showMenu(limited = false)
            } else { pinFailed(); toast("Sai PIN") }
        }
        // Box không cảm ứng: bàn phím số chọn bằng mũi tên + OK (hoặc phím số trên remote)
        if (BuildConfig.PROFILE == "led" || !packageManager.hasSystemFeature("android.hardware.touchscreen")) return PinPad.show(this, onPin)
        val input = EditText(this).apply { inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD; textSize = 28f }
        AlertDialog.Builder(this).setTitle("PIN menu kỹ thuật").setView(input)
            .setPositiveButton("Mở") { _, _ -> onPin(input.text.toString()) }
            .setNegativeButton("Huỷ", null).show()
    }

    private fun checkPin(pin: String, saltHex: String, iter: Int, expect: String): Boolean {
        if (pin.isEmpty() || saltHex.isEmpty()) return false
        val got = pbkdf2Sha256(pin.toByteArray(), hexToBytes(saltHex), iter, 32).joinToString("") { "%02x".format(it) }
        return MessageDigest.isEqual(got.toByteArray(), expect.lowercase().toByteArray())
    }

    private fun showMenu(limited: Boolean) {
        val items = ArrayList<Pair<String, () -> Unit>>()
        items.add("Thông tin thiết bị" to { info() })
        if (!limited) {
            items.add("Tải lại nội dung" to { render(force = true) })
            items.add("Xoay màn hình 180°" to { web?.evaluateJavascript("window.x24Flip&&window.x24Flip()", null) })
            items.add("Hẹn giờ bật/tắt màn" to { powerDialog() })
            items.add("Kiểm tra cập nhật ngay" to { KioskService.send(this, KioskService.ACTION_CHECK_UPDATE); toast("Đang kiểm tra…") })
            items.add("Huỷ ghép nối màn hình" to {
                AlertDialog.Builder(this).setMessage("Huỷ ghép nối? Màn hình sẽ cần admin ghép lại.")
                    .setPositiveButton("Huỷ ghép") { _, _ -> KioskService.send(this, KioskService.ACTION_UNPAIR) }
                    .setNegativeButton("Không", null).show()
            })
        }
        items.add("Cài đặt Android (Wi-Fi, giờ)" to { leaveLockTask(); pinAsked = false; startActivity(Intent(android.provider.Settings.ACTION_SETTINGS)) })
        if (!limited) items.add("Thoát ứng dụng" to { KioskService.logLater(this, "security", "app.exit", "Thoát từ menu"); leaveLockTask(); finishAndRemoveTask() })
        AlertDialog.Builder(this).setTitle("Menu kỹ thuật").setItems(items.map { it.first }.toTypedArray()) { _, i -> items[i].second() }.show()
    }

    /**
     * Sửa lịch hẹn giờ ngay trên máy (đồng bộ ngược lên trang quản trị). Trên máy chỉ đặt kiểu đơn giản: hằng ngày bật / tắt;
     * lịch theo từng ngày trong tuần đặt ở /admin → Đội màn hình.
     */
    private fun powerDialog() {
        val cur = Power.effective(this)
        val r0 = cur?.optJSONArray("rules")?.optJSONObject(0)
        var on = r0?.optString("on")?.ifEmpty { null } ?: "07:00"
        var off = r0?.optString("off")?.ifEmpty { null } ?: "22:00"
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(48, 24, 48, 0) }
        val now = TextView(this).apply { textSize = 15f; text = "Đang dùng:\n" + Power.describe(cur) + (if (Power.asleep) "\n(màn đang ngủ)" else "") }
        val en = android.widget.CheckBox(this).apply { text = "Bật hẹn giờ (hằng ngày)"; textSize = 18f; isChecked = cur?.optBoolean("on") == true }
        val bOn = android.widget.Button(this)
        val bOff = android.widget.Button(this)
        fun lab() { bOn.text = "Giờ bật: $on"; bOff.text = "Giờ tắt: $off" }
        fun pick(v: String, set: (String) -> Unit) {
            val p = v.split(":")
            android.app.TimePickerDialog(this, { _, h, m -> set("%02d:%02d".format(h, m)); lab() }, p[0].toInt(), p[1].toInt(), true).show()
        }
        bOn.setOnClickListener { pick(on) { on = it } }
        bOff.setOnClickListener { pick(off) { off = it } }
        lab()
        listOf(now, en, bOn, bOff).forEach { box.addView(it) }
        AlertDialog.Builder(this).setTitle("Hẹn giờ bật/tắt màn").setView(box)
            .setPositiveButton("Lưu") { _, _ ->
                if (en.isChecked && on == off) return@setPositiveButton toast("Giờ bật và giờ tắt phải khác nhau")
                Power.saveLocal(this, en.isChecked, on, off)
                KioskService.logLater(this, "info", "power.local", "Kỹ thuật viên đổi hẹn giờ: " + (if (en.isChecked) "bật $on, tắt $off" else "tắt hẹn giờ"))
                Power.apply(this)
                KioskService.send(this, KioskService.ACTION_POWER_PUSH)
                toast("Đã lưu. Lịch được gửi lên trang quản trị khi có mạng")
            }
            .setNegativeButton("Huỷ", null).show()
    }

    private fun info() {
        val cfg = prefs.config()
        val dpm = getSystemService(Context.DEVICE_POLICY_SERVICE) as DevicePolicyManager
        AlertDialog.Builder(this).setTitle("Thông tin thiết bị").setMessage(
            "Màn hình: ${cfg?.optString("device_code") ?: "chưa ghép"} (${cfg?.optString("profile") ?: "-"})\n" +
                "Ứng dụng: ${getString(R.string.app_name)} ${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})\n" +
                "CPU: ${Build.SUPPORTED_ABIS.joinToString()}\n" +
                "Máy: ${Build.MANUFACTURER} ${Build.MODEL} · Android ${Build.VERSION.RELEASE}\n" +
                "Device Owner: ${if (dpm.isDeviceOwnerApp(packageName)) "có" else "chưa"}\n" +
                "Máy chủ: ${prefs.server}\nTrạng thái: ${KioskService.lastStatus}"
        ).setPositiveButton("Đóng", null).show()
    }

    private fun toast(s: String) = android.widget.Toast.makeText(this, s, android.widget.Toast.LENGTH_LONG).show()

    // ---------------------------------------------------------------- khoá thiết bị (Device Owner)
    private fun admin() = ComponentName(this, AdminReceiver::class.java)

    private fun applyDeviceOwnerPolicies() {
        val dpm = getSystemService(Context.DEVICE_POLICY_SERVICE) as DevicePolicyManager
        if (!dpm.isDeviceOwnerApp(packageName)) return
        runCatching {
            dpm.setLockTaskPackages(admin(), arrayOf(packageName))
            dpm.setStatusBarDisabled(admin(), true)
            dpm.setKeyguardDisabled(admin(), true)
            dpm.addUserRestriction(admin(), UserManager.DISALLOW_SAFE_BOOT)
            dpm.addUserRestriction(admin(), UserManager.DISALLOW_ADD_USER)
            // Khoá chặt: trong chế độ khoá không có nút Home, đa nhiệm, thanh thông báo/cài đặt nhanh, menu nguồn
            if (Build.VERSION.SDK_INT >= 28) dpm.setLockTaskFeatures(admin(), DevicePolicyManager.LOCK_TASK_FEATURE_NONE)
            val home = IntentFilter(Intent.ACTION_MAIN).apply { addCategory(Intent.CATEGORY_HOME); addCategory(Intent.CATEGORY_DEFAULT) }
            dpm.addPersistentPreferredActivity(admin(), home, ComponentName(this, MainActivity::class.java))
            startLockTask()
        }.onFailure { KioskService.logLater(this, "error", "dpm.policy", it.javaClass.simpleName) }
    }

    private fun leaveLockTask() { runCatching { stopLockTask() } }

    /**
     * Mỗi lần màn kiosk hiện lại (kể cả sau khi kỹ thuật viên vào Cài đặt bằng PIN): khoá lại.
     *  - Device Owner: khoá màn hoàn toàn (không kéo được thanh cài đặt nhanh, không Home/đa nhiệm, không mở app khác).
     *  - Chưa phải Device Owner: dùng "ghim màn hình" của Android (Android hỏi xác nhận lần đầu) — chặn được
     *    phần lớn thao tác, nhưng chỉ Device Owner mới khoá chắc chắn. Admin thấy trạng thái này ở Đội màn hình.
     */
    private fun ensureLocked() {
        if (!prefs.paired) return
        val am = getSystemService(Context.ACTIVITY_SERVICE) as android.app.ActivityManager
        if (am.lockTaskModeState != android.app.ActivityManager.LOCK_TASK_MODE_NONE) return
        val dpm = getSystemService(Context.DEVICE_POLICY_SERVICE) as DevicePolicyManager
        if (dpm.isDeviceOwnerApp(packageName)) return applyDeviceOwnerPolicies()
        if (pinAsked) return // không hỏi ghim liên tục nếu người dùng từ chối; hỏi lại sau khi kỹ thuật viên rời menu
        pinAsked = true
        runCatching { startLockTask() }.onFailure { KioskService.logLater(this, "warn", "lock.pin", it.javaClass.simpleName) }
    }
}

/** PBKDF2-HMAC-SHA256 tự viết: Android 7 (API 24–25) chưa có PBKDF2WithHmacSHA256. */
fun pbkdf2Sha256(password: ByteArray, salt: ByteArray, iterations: Int, len: Int): ByteArray {
    val mac = Mac.getInstance("HmacSHA256")
    mac.init(SecretKeySpec(password, "HmacSHA256"))
    val out = ByteArray(len)
    var block = 1
    var off = 0
    while (off < len) {
        mac.update(salt)
        mac.update(byteArrayOf((block ushr 24).toByte(), (block ushr 16).toByte(), (block ushr 8).toByte(), block.toByte()))
        var u = mac.doFinal()
        val t = u.copyOf()
        for (i in 1 until iterations) {
            u = mac.doFinal(u)
            for (j in t.indices) t[j] = (t[j].toInt() xor u[j].toInt()).toByte()
        }
        val n = minOf(t.size, len - off)
        System.arraycopy(t, 0, out, off, n)
        off += n
        block++
    }
    return out
}

fun hexToBytes(s: String): ByteArray = ByteArray(s.length / 2) { i -> s.substring(2 * i, 2 * i + 2).toInt(16).toByte() }
