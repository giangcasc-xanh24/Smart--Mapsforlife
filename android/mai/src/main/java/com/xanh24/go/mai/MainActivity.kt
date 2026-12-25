package com.xanh24.go.mai

import com.xanh24.go.chung.Ear
import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.ActivityManager
import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Color
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.speech.tts.TextToSpeech
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.webkit.JavaScriptReplyProxy
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.xanh24.go.chung.Stage
import org.json.JSONObject
import java.util.Locale

/**
 * Màn hình Mai cho điện thoại và máy tính bảng: trang xanh24.com/mai-oi/ trong WebView, cộng những việc trang web không tự làm được
 * (chờ "Mai ơi", nghe câu hỏi, gọi điện, khoá máy, cập nhật). Trang và app nói chuyện qua một kênh tin nhắn chỉ mở cho xanh24.com, khung chính:
 * khung YouTube nằm trong trang không với tới được.
 */
class MainActivity : Activity() {
    private lateinit var prefs: Prefs
    private val voice by lazy { Voice(this) }
    private lateinit var root: FrameLayout
    private val ui = Handler(Looper.getMainLooper())
    private var web: WebView? = null
    private var down: View? = null
    private var hello: View? = null
    private var helloAt = 0L
    private var failed = false
    private var reply: JavaScriptReplyProxy? = null
    private var stt: Stt? = null
    private var tts: TextToSpeech? = null
    private var ttsOk = false
    private var netCb: ConnectivityManager.NetworkCallback? = null
    private var wakePending = false
    private val stage: Stage by lazy { Stage(this, { web?.evaluateJavascript(it, null) }, AdminReceiver::class.java) { keepOn(); bars() } }
    private val origin = BuildConfig.SERVER_URL.trimEnd('/')
    private val dpm by lazy { getSystemService(Context.DEVICE_POLICY_SERVICE) as DevicePolicyManager }
    private val owner get() = dpm.isDeviceOwnerApp(packageName)

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        if (packageManager.hasSystemFeature(PackageManager.FEATURE_WATCH)) {
            startActivity(Intent(this, WatchActivity::class.java)); finish(); return
        }
        prefs = Prefs(this)
        last = this
        goBack = intent.getBooleanExtra("back", false)
        intent.removeExtra("back")
        root = FrameLayout(this).apply { setBackgroundColor(Color.rgb(246, 248, 244)) }
        setContentView(root)
        if (!intent.getBooleanExtra("wake", false) && !intent.getBooleanExtra("ring", false)) {
            hello = Welcome(this).also { root.addView(it, FrameLayout.LayoutParams(-1, -1)) }
            helloAt = SystemClock.uptimeMillis()
            ui.postDelayed({ welcomed(true) }, 10_000)
        }
        applyMode()
        UpdateJob.plan(this)
        tts = TextToSpeech(this) { ok -> ttsOk = ok == TextToSpeech.SUCCESS && (tts?.setLanguage(Locale("vi", "VN")) ?: -1) >= 0; if (ttsOk) tts?.setSpeechRate(0.92f) }
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            message("Máy cần cập nhật “Android System WebView” rồi mở lại Mai.", "Cập nhật") {
                leave { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=com.google.android.webview"))) }
            }
            return
        }
        openWeb()
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(n: Network) { ui.postDelayed({ if (failed) reload() }, 2000) }
        }
        runCatching { (getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager).registerDefaultNetworkCallback(cb); netCb = cb }
        take(intent)
    }

    override fun onNewIntent(i: Intent) { super.onNewIntent(i); setIntent(i); if (::root.isInitialized) take(i) }

    private fun take(i: Intent) {
        val ring = i.getBooleanExtra("ring", false)
        if (!ring && !i.getBooleanExtra("wake", false)) return
        i.removeExtra("wake"); i.removeExtra("ring")
        goBack = false
        welcomed(true)
        raise()
        if (!ring) onWake() // có người nhà gọi tới: trang vừa hiện lên là tự hỏi máy chủ và đổ chuông
    }

    /** Trang đã sẵn sàng: cất hình chào, nhưng để hình hiện đủ lâu cho người xem kịp nhìn (lần đầu cài lâu hơn). */
    private fun welcomed(now: Boolean = false) {
        val v = hello ?: return
        val left = helloAt + (if (prefs.key.isEmpty()) 3500 else 1800) - SystemClock.uptimeMillis()
        if (!now && left > 0) { ui.postDelayed({ welcomed(true) }, left); return }
        hello = null
        v.animate().alpha(0f).setDuration(350).withEndAction { root.removeView(v) }
    }

    /** Được gọi lúc máy đang khoá: sáng màn và hiện Mai lên trên màn khoá cho lần này. */
    private var raisedAt = 0L
    fun raise() {
        raisedAt = SystemClock.elapsedRealtime()
        if (Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(true); setTurnScreenOn(true) }
    }

    private var goBack = false // mở lại sau khi bật máy: bật xong tai nghe thì tự lui
    private fun backSoon() {
        if (!goBack || front !== this || !EarService.wanted) return
        goBack = false
        ui.postDelayed({ if (front === this && !talking) moveTaskToBack(true) }, 1_500)
    }

    private var talking = false // đang nói chuyện: giữ màn sáng, kẻo máy tắt màn giữa câu

    fun onWake() { if (reply != null) emit(JSONObject().put("t", "wake")) else wakePending = true }

    override fun onResume() {
        super.onResume()
        if (!::root.isInitialized) return
        front = this
        lock()
        if (reply != null) emit(info("info"))
        stage.say()
        EarService.want(this, EarService.wanted)
        backSoon()
    }

    override fun onPause() {
        if (front === this) front = null
        super.onPause()
    }

    override fun onUserLeaveHint() { super.onUserLeaveHint(); if (::root.isInitialized && !prefs.dedicated && !inCall) stage.leaving() }

    override fun onPictureInPictureModeChanged(on: Boolean, c: Configuration) { super.onPictureInPictureModeChanged(on, c); if (::root.isInitialized) stage.pip(on) }

    override fun onStop() {
        if (::root.isInitialized) {
            stt?.stop(true); stt = null
            tts?.stop()
            talking = false; keepOn()
            if (!prefs.dedicated && Build.VERSION.SDK_INT >= 27 && SystemClock.elapsedRealtime() - raisedAt > 5_000) { setShowWhenLocked(false); setTurnScreenOn(false) }
            if (!inCall) EarService.background() // đang gọi thì cuộc gọi giữ micro
        }
        super.onStop()
    }

    override fun onDestroy() {
        track(false)
        netCb?.let { cb -> runCatching { (getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager).unregisterNetworkCallback(cb) } }
        ui.removeCallbacksAndMessages(null)
        tts?.shutdown()
        web?.destroy()
        inCall = false
        if (last === this) last = null
        super.onDestroy()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() { if (sheet || (::prefs.isInitialized && stage.full)) { emit(JSONObject().put("t", "back")); return }; if (::prefs.isInitialized && !prefs.dedicated) moveTaskToBack(true) }

    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        if (e.actionMasked == MotionEvent.ACTION_DOWN && ::prefs.isInitialized) { dim(false); stage.touched() }
        return super.dispatchTouchEvent(e)
    }

    override fun onWindowFocusChanged(f: Boolean) { super.onWindowFocusChanged(f); if (f && ::prefs.isInitialized) bars() }

    // ---------------------------------------------------------------- trang Mai
    @SuppressLint("SetJavaScriptEnabled")
    private fun openWeb() {
        val w = WebView(this)
        w.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false // Mai trả lời thành tiếng, mở nhạc mà không phải chạm
            allowFileAccess = false
            allowContentAccess = false
            textZoom = 100 // trang đã dùng chữ to
            userAgentString = "$userAgentString Xanh24Mai/${BuildConfig.VERSION_NAME}"
        }
        w.setBackgroundColor(Color.rgb(246, 248, 244))
        w.isLongClickable = true
        w.setOnLongClickListener { true }
        w.webChromeClient = object : WebChromeClient() {
            override fun getDefaultVideoPoster(): Bitmap = Bitmap.createBitmap(1, 1, Bitmap.Config.ARGB_8888)
            override fun onPermissionRequest(r: PermissionRequest) { ui.post { media(r) } }
            override fun onPermissionRequestCanceled(r: PermissionRequest) { if (mediaAsk === r) mediaAsk = null }
        }
        w.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                val s = r.url.scheme.orEmpty().lowercase()
                // trang con (bản đồ, ví) mở app khác: chỉ khi người dùng vừa chạm
                if (s != "https" && s != "http") { if (r.hasGesture()) leave { Link.open(this@MainActivity, r.url.toString()) }; return true }
                return r.isForMainFrame && !r.url.toString().startsWith("$origin/mai-oi")
            }
            override fun onPageStarted(v: WebView, u: String, b: Bitmap?) { failed = false; reply = null; stage.reset(); inCall = false; talking = false; sheet = false; keep = false; track(false); keepOn() }
            override fun onPageFinished(v: WebView, u: String) { if (!failed) { down?.let { root.removeView(it) }; down = null } }
            override fun onReceivedError(v: WebView, r: WebResourceRequest, e: WebResourceError) { if (r.isForMainFrame) offline() }
            override fun onReceivedHttpError(v: WebView, r: WebResourceRequest, e: WebResourceResponse) { if (r.isForMainFrame) offline() }
            override fun onRenderProcessGone(v: WebView, d: RenderProcessGoneDetail): Boolean {
                root.removeView(v); v.destroy(); web = null; reply = null
                ui.postDelayed({ if (!isDestroyed) openWeb() }, 1000)
                return true
            }
        }
        WebViewCompat.addWebMessageListener(w, "X24MaiPort", setOf(origin)) { _, m, _, mainFrame, proxy ->
            if (mainFrame) {
                reply = proxy
                runCatching { JSONObject(m.data ?: "{}") }.getOrNull()?.let { onPage(it) }
            }
        }
        root.addView(w, 0, FrameLayout.LayoutParams(-1, -1))
        web = w
        w.loadUrl("$origin/mai-oi/")
    }

    private fun reload() { web?.loadUrl("$origin/mai-oi/") }

    private fun offline() {
        failed = true
        message("Đang chờ mạng.\nCó Wi-Fi là Mai tự vào.", "Mở Wi-Fi") { leave { startActivity(Intent(Settings.ACTION_WIFI_SETTINGS)) } }
        ui.postDelayed({ if (failed) reload() }, 15_000)
    }

    private fun message(text: String, button: String, act: () -> Unit) {
        welcomed(true)
        down?.let { root.removeView(it) }
        val d = resources.displayMetrics.density
        down = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setBackgroundColor(Color.rgb(246, 248, 244)); isClickable = true
            setPadding((24 * d).toInt(), 0, (24 * d).toInt(), 0)
            addView(TextView(context).apply { this.text = text; textSize = 26f; setTextColor(Color.rgb(17, 24, 39)); gravity = Gravity.CENTER; setPadding(0, 0, 0, (28 * d).toInt()) })
            addView(Button(context).apply { this.text = button; textSize = 24f; isAllCaps = false; minHeight = (72 * d).toInt(); setOnClickListener { act() } })
        }
        root.addView(down, FrameLayout.LayoutParams(-1, -1))
    }

    private fun emit(o: JSONObject) { runCatching { reply?.postMessage(o.toString()) } }

    private fun info(t: String): JSONObject {
        val am = getSystemService(AUDIO_SERVICE) as AudioManager
        return JSONObject().put("t", t).put("dedicated", prefs.dedicated).put("sens", prefs.sens)
            .put("vol", Math.round(am.getStreamVolume(AudioManager.STREAM_MUSIC) * 10f / am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)).coerceAtLeast(1))
            .put("canCall", Phone.can(this)).put("wakeOk", EarService.micOk(this) && Ear.available(this))
            .put("overlay", Build.VERSION.SDK_INT < 29 || Settings.canDrawOverlays(this)).put("owner", owner).put("pin", prefs.pin)
            .put("always", prefs.always).put("batt", (getSystemService(POWER_SERVICE) as PowerManager).isIgnoringBatteryOptimizations(packageName))
            .put("pip", true).put("lock", true).put("zing", true).put("voiceCan", Voice.available(this)).put("voice", voice.on)
            .put("geoCan", true).put("trk", true).put("geoOk", Place.allowed(this)).put("gps", Place.on(this)).put("vc", BuildConfig.VERSION_CODE)
            .put("srcOk", Build.VERSION.SDK_INT < 26 || owner || packageManager.canRequestPackageInstalls())
    }

    private fun onPage(m: JSONObject) {
        if (stage.take(m)) return
        when (m.optString("k")) {
            "init" -> {
                emit(info("init").put("key", prefs.key).put("v", BuildConfig.VERSION_NAME).put("model", Build.MODEL ?: "")
                    .put("kind", if (resources.configuration.smallestScreenWidthDp >= 600) "tablet" else "phone"))
                welcomed(); stage.say()
                if (wakePending) { wakePending = false; emit(JSONObject().put("t", "wake")) }
            }
            "key" -> { prefs.key = m.optString("key"); if (prefs.key.isEmpty()) { EarService.quit(this); voice.wipe() } }
            "wake" -> {
                val on = m.optBoolean("on")
                EarService.want(this, on)
                talking = !on && prefs.key.isNotEmpty(); keepOn()
                backSoon()
            }
            "always" -> { prefs.always = m.optBoolean("on"); EarService.refresh(); emit(info("info")) }
            "incall" -> { inCall = m.optBoolean("on"); keepOn() }
            "listen" -> {
                EarService.want(this, false)
                stt?.stop(true)
                var one: Stt? = null
                one = Stt(this, if (voice.on) voice else null, { t -> emit(JSONObject().put("t", "partial").put("text", t)) }) { text, err ->
                    stt = null
                    emit(if (err.isEmpty()) JSONObject().put("t", "final").put("text", text).put("who", one?.who.orEmpty()) else JSONObject().put("t", "err").put("code", err))
                }
                stt = one; one.start()
            }
            "vbegin" -> voice.begin()
            "vtake" -> { // ghi một câu đọc mẫu, rút dấu giọng ngay trên máy rồi bỏ đoạn ghi
                EarService.want(this, false)
                stt?.stop(true)
                var r = "short"
                val one = Stt(this, null, {}) { _, err -> stt = null; if (err != "cancel") emit(JSONObject().put("t", "vtake").put("why", err.ifEmpty { r })) }
                one.onPcm = { r = voice.take(it) }
                stt = one; one.start()
            }
            "vsave" -> { val ok = voice.save(m.optString("code")); emit(info("info")); emit(JSONObject().put("t", "vsave").put("ok", ok)) }
            "vwipe" -> { if (voice.check(m.optString("code")) == 0) voice.wipe(); emit(info("info")) }
            "code" -> emit(JSONObject().put("t", "code").put("r", voice.check(m.optString("code"))))
            "stop" -> { val drop = m.optBoolean("drop"); if (drop) tts?.stop(); stt?.stop(drop) }
            "tts" -> if (ttsOk) tts?.speak(m.optString("text").take(3500), TextToSpeech.QUEUE_FLUSH, null, "mai")
            "vol" -> {
                val am = getSystemService(AUDIO_SERVICE) as AudioManager
                if (m.has("d")) am.adjustStreamVolume(AudioManager.STREAM_MUSIC, if (m.optInt("d") > 0) AudioManager.ADJUST_RAISE else AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI)
                else runCatching { am.setStreamVolume(AudioManager.STREAM_MUSIC, Math.round(m.optInt("v", 7).coerceIn(1, 10) * am.getStreamMaxVolume(AudioManager.STREAM_MUSIC) / 10f), 0) }
            }
            "sens" -> { prefs.sens = m.optInt("v", 3); EarService.retune() }
            "dim" -> dim(m.optBoolean("on"))
            "call" -> leave { Phone.call(this, m.optString("num")) }
            "mic" -> askMic()
            "geo" -> if (Place.allowed(this)) geo() else requestPermissions(Place.PERMS, 9)
            "track" -> track(m.optBoolean("on"))
            "sheet" -> { sheet = m.optBoolean("on"); if (!sheet) track(false) }
            "keep" -> { keep = m.optBoolean("on"); keepOn() }
            "link" -> leave { Link.open(this, m.optString("url")) }
            "zing" -> leave { com.xanh24.go.chung.Zing.open(this, m.optString("q")) }
            "save" -> { val ok = Link.save(this, m.optString("name"), m.optString("data")); emit(JSONObject().put("t", "saved").put("ok", ok)) }
            "nav" -> leave {
                val ok = Place.guide(this, m.optDouble("lat"), m.optDouble("lng"), m.optString("mode") == "foot", m.optString("url"))
                if (!ok) emit(JSONObject().put("t", "nav").put("ok", false))
            }
            "dedicated" -> { prefs.dedicated = m.optBoolean("on"); if (!prefs.dedicated) prefs.pin = false; applyMode(); lock(); if (prefs.dedicated && !owner) chooseHome() }
            "update" -> Thread {
                val r = runCatching { Updater(this).check(true) }.getOrElse { "Chưa kiểm tra được: mạng yếu hoặc máy chủ bận" }
                ui.post { emit(JSONObject().put("t", "updated").put("text", r)) }
            }.start()
            "open" -> open(m.optString("what"))
        }
    }

    private fun open(what: String) {
        val app = Uri.parse("package:$packageName")
        when (what) {
            "gps" -> leave { startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS)) }
            "app" -> leave { startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, app)) }
            "wifi" -> leave { startActivity(Intent(Settings.ACTION_WIFI_SETTINGS)) }
            "android" -> leave { startActivity(Intent(Settings.ACTION_SETTINGS)) }
            "overlay" -> { leave { startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, app)) }; overlayWait(120) }
            "batt" -> leave { startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, app)) }
            "mic" -> if (EarService.micOk(this) || !shouldAsk()) leave { startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, app)) } else askMic()
            "pin" -> { prefs.pin = !prefs.pin; if (prefs.pin) lock() else runCatching { stopLockTask() }; emit(info("info")) }
        }
    }

    /** Người cài vừa gạt bật "Xuất hiện trên cùng" thì tự quay về Mai, khỏi phải tìm nút quay lại. */
    private fun overlayWait(left: Int) {
        if (left <= 0 || Build.VERSION.SDK_INT < 29 || isDestroyed) return
        if (Settings.canDrawOverlays(this)) { if (front == null) runCatching { startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }; return }
        ui.postDelayed({ overlayWait(left - 1) }, 1_000)
    }

    // ---------------------------------------------------------------- quyền
    private var asked = false
    private fun shouldAsk() = !asked || shouldShowRequestPermissionRationale(Manifest.permission.RECORD_AUDIO)

    private fun askMic() {
        asked = true
        val l = mutableListOf(Manifest.permission.RECORD_AUDIO)
        if (packageManager.hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY)) l += Manifest.permission.CAMERA // hỏi lúc con cháu cài máy, để ông bà khỏi gặp giữa cuộc gọi
        if (packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)) l += Manifest.permission.CALL_PHONE
        if (Build.VERSION.SDK_INT >= 33) l += Manifest.permission.POST_NOTIFICATIONS
        requestPermissions(l.toTypedArray(), 7)
    }

    /** Trả vị trí cho trang, hoặc lý do chưa lấy được: perm (chưa cho phép), off (máy đang tắt vị trí), none (chưa bắt được). */
    private fun geo() {
        val bad = if (!Place.allowed(this)) "perm" else if (!Place.on(this)) "off" else ""
        if (bad.isNotEmpty()) return emit(JSONObject().put("t", "geo").put("err", bad))
        Place.find(this) { l -> emit(JSONObject().put("t", "geo").apply { if (l == null) put("err", "none") else put("lat", l.latitude).put("lng", l.longitude) }) }
    }

    fun onBattery(level: Int, say: Boolean = true) = emit(JSONObject().put("t", "batt").put("level", level).put("say", say))

    private var sheet = false // đang mở bản đồ, ví… đè lên màn Mai: nút Quay lại của máy thì đóng trang đó
    private var keep = false // đang dẫn đường: giữ màn sáng
    private var untrack: (() -> Unit)? = null
    private fun track(on: Boolean) {
        untrack?.invoke(); untrack = null
        if (on && Place.allowed(this)) untrack = Place.track(this) { l ->
            emit(JSONObject().put("t", "pos").put("lat", l.latitude).put("lng", l.longitude).put("acc", l.accuracy.toDouble())
                .apply { if (l.hasBearing()) put("head", l.bearing.toDouble()); if (l.hasSpeed()) put("spd", l.speed.toDouble()) })
        }
    }

    /** Trang xin micro / camera cho cuộc gọi với người nhà. Chỉ cho xanh24.com, và chỉ những gì Android đã cho app. */
    private var mediaAsk: PermissionRequest? = null
    private fun media(r: PermissionRequest, askFirst: Boolean = true) {
        if (r.origin.toString().trimEnd('/') != origin) return r.deny()
        val need = r.resources.mapNotNull { MEDIA[it]?.let { p -> it to p } }
        val miss = need.filter { checkSelfPermission(it.second) != PackageManager.PERMISSION_GRANTED }
        if (miss.isNotEmpty() && askFirst) { mediaAsk = r; return requestPermissions(miss.map { it.second }.toTypedArray(), 8) }
        val ok = (need - miss.toSet()).map { it.first }
        if (ok.isEmpty()) r.deny() else r.grant(ok.toTypedArray())
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        @Suppress("DEPRECATION") super.onActivityResult(code, result, data)
        if (::prefs.isInitialized) stage.answered(code)
    }

    override fun onRequestPermissionsResult(code: Int, p: Array<out String>, r: IntArray) {
        super.onRequestPermissionsResult(code, p, r)
        if (code == 8) { mediaAsk?.let { media(it, false) }; mediaAsk = null }
        EarService.want(this, EarService.wanted)
        emit(info("info"))
        if (code == 9) geo()
    }

    // ---------------------------------------------------------------- máy riêng cho Mai
    private fun applyMode() {
        val on = prefs.dedicated
        packageManager.setComponentEnabledSetting(ComponentName(this, "com.xanh24.go.mai.Home"),
            if (on) PackageManager.COMPONENT_ENABLED_STATE_ENABLED else PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP)
        keepOn()
        if (Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(on); setTurnScreenOn(on) }
        if (owner) runCatching {
            val admin = ComponentName(this, AdminReceiver::class.java)
            if (on) {
                val dialer = (getSystemService(TELECOM_SERVICE) as? android.telecom.TelecomManager)?.defaultDialerPackage
                dpm.setLockTaskPackages(admin, listOfNotNull(packageName, dialer, "com.android.phone", "com.android.server.telecom").toTypedArray())
                if (Build.VERSION.SDK_INT >= 28) dpm.setLockTaskFeatures(admin, DevicePolicyManager.LOCK_TASK_FEATURE_GLOBAL_ACTIONS or DevicePolicyManager.LOCK_TASK_FEATURE_SYSTEM_INFO)
                dpm.addPersistentPreferredActivity(admin, IntentFilter(Intent.ACTION_MAIN).apply { addCategory(Intent.CATEGORY_HOME); addCategory(Intent.CATEGORY_DEFAULT) },
                    ComponentName(this, "com.xanh24.go.mai.Home"))
                dpm.setKeyguardDisabled(admin, true)
                dpm.setPermissionGrantState(admin, packageName, Manifest.permission.RECORD_AUDIO, DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED)
                dpm.setPermissionGrantState(admin, packageName, Manifest.permission.CAMERA, DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED)
                dpm.setPermissionGrantState(admin, packageName, Manifest.permission.CALL_PHONE, DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED)
                dpm.setPermissionGrantState(admin, packageName, Manifest.permission.ACCESS_FINE_LOCATION, DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED)
            } else {
                dpm.clearPackagePersistentPreferredActivities(admin, packageName)
                dpm.setKeyguardDisabled(admin, false)
            }
        }
        bars()
        EarService.refresh()
    }

    private fun keepOn() {
        if (prefs.dedicated || inCall || talking || keep || stage.music) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    private fun lock() {
        val am = getSystemService(ACTIVITY_SERVICE) as ActivityManager
        val locked = am.lockTaskModeState != ActivityManager.LOCK_TASK_MODE_NONE
        val want = prefs.dedicated && (owner || prefs.pin)
        if (want && !locked) runCatching { startLockTask() } else if (!want && locked) runCatching { stopLockTask() }
    }

    /** Ra ngoài một lát (gọi điện, Wi-Fi, cài đặt): mở khoá, quay lại app thì onResume khoá tiếp. */
    private fun leave(go: () -> Unit) {
        runCatching { stopLockTask() }
        runCatching(go)
    }

    private fun chooseHome() { leave { startActivity(Intent(Settings.ACTION_HOME_SETTINGS)) } }

    private fun dim(on: Boolean) {
        if (!on || !prefs.dedicated) return stage.show()
        val v = 0.02f
        if (window.attributes.screenBrightness != v) window.attributes = window.attributes.apply { screenBrightness = v }
    }

    @Suppress("DEPRECATION")
    private fun bars() {
        if (stage.full) return
        window.decorView.systemUiVisibility = if (!prefs.dedicated) View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR else (View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN
            or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN)
        if (!prefs.dedicated) window.statusBarColor = Color.rgb(246, 248, 244)
    }

    companion object {
        private val MEDIA = mapOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE to Manifest.permission.RECORD_AUDIO, PermissionRequest.RESOURCE_VIDEO_CAPTURE to Manifest.permission.CAMERA)
        /** Màn hình Mai đang ở trước mặt (để dịch vụ nghe báo thẳng, khỏi mở lại). */
        var front: MainActivity? = null
            private set
        /** Màn hình Mai còn sống, kể cả khi đang ở sau. */
        var last: MainActivity? = null
            private set
        /** Đang gọi với người nhà (từ lúc đổ chuông tới khi tắt máy): không nghe "Mai ơi", không cập nhật app. */
        @Volatile var inCall = false
            private set
    }
}
