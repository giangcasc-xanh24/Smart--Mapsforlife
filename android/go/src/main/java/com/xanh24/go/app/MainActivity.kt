package com.xanh24.go.app

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.BroadcastReceiver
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
import android.os.Message
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.webkit.GeolocationPermissions
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.xanh24.go.chung.Stage
import com.xanh24.go.chung.Zing
import org.json.JSONObject

/**
 * Xanh24 Go! cho mọi người: xanh24.com trong WebView, mở đầu ở tab Khám phá. App lo những việc trang web trong WebView không tự làm được:
 * quyền micro, camera, vị trí; chọn tệp; lưu ảnh; chia sẻ; mở app khác; nút Quay lại; báo mất mạng; cập nhật.
 * Trang nhận ra app qua chữ "Xanh24GoApp/<phiên bản>" trong user agent.
 */
class MainActivity : Activity() {
    private lateinit var root: FrameLayout
    private val ui = Handler(Looper.getMainLooper())
    private var web: WebView? = null
    private var hello: View? = null
    private var helloAt = 0L
    private var down: View? = null
    private var failed = false
    private var last = ""                       // địa chỉ đang xem, để mở lại đúng chỗ
    private var netCb: ConnectivityManager.NetworkCallback? = null
    private var files: ValueCallback<Array<Uri>>? = null
    private var media: PermissionRequest? = null
    private var geo: Pair<String, GeolocationPermissions.Callback>? = null
    private var full: View? = null              // video toàn màn hình
    private var fullCb: WebChromeClient.CustomViewCallback? = null
    private var pushKey: String? = null         // đang hỏi quyền thông báo theo yêu cầu của trang
    private var joining = false                 // đang đăng ký nhận tin với dịch vụ Google
    private var updating = false
    private var update: Updater.Release? = null // đang chờ người dùng bật "Cho phép từ nguồn này"
    private var allowing = false                // như trên, nhưng chỉ để từ nay tự cập nhật
    private var pageMic = false                 // trang đang mở micro
    private var pageBusy = false                // Mai đang nói hoặc đang trả lời
    private var earLoad = -1                    // phần trăm bộ nghe đã tải
    private var waking = 0                      // số lần còn thử gọi trang mở tai nghe
    private var guide = false                   // đang dẫn người dùng bật các quyền để gọi được lúc tắt màn hình
    private val guided = HashSet<String>()
    private var guideBox: AlertDialog? = null
    private val stage: Stage by lazy { Stage(this, { web?.evaluateJavascript(it, null) }, AdminReceiver::class.java, ::keepOn) }
    private val battery = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            val level = Charge.check(this@MainActivity, i) ?: return
            val w = web
            if (level > 0 && (!front || failed || w == null)) return Charge.tell(this@MainActivity, level)
            // Trang cũ còn mở từ trước bản có x24-batt.js thì trả lời không phải true: để máy tự báo
            w?.evaluateJavascript("!!(window.x24Batt&&window.x24Batt($level))") { ok -> if (level > 0 && ok != "true") Charge.tell(this@MainActivity, level) }
        }
    }
    private val origin = BuildConfig.SERVER_URL.trimEnd('/')
    private val host = Uri.parse(origin).host.orEmpty().removePrefix("www.")

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        live = this
        root = FrameLayout(this).apply { setBackgroundColor(Color.WHITE) }
        setContentView(root)
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
        window.statusBarColor = Color.WHITE
        last = state?.getString("url").orEmpty()
        if (state == null) {
            hello = Welcome(this).also { root.addView(it, FrameLayout.LayoutParams(-1, -1)) }
            helloAt = SystemClock.uptimeMillis()
            ui.postDelayed({ welcomed(true) }, 9_000)
        }
        openWeb()
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(n: Network) { ui.postDelayed({ if (failed) reload() }, 1500) }
        }
        runCatching { (getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager).registerDefaultNetworkCallback(cb); netCb = cb }
        ui.postDelayed({ checkUpdate() }, 6_000)
        registerReceiver(battery, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        Charge.watch(this)
        UpdateJob.plan(this)
        askNotes()
        if (state == null) take(intent)
    }

    override fun onNewIntent(i: Intent) { super.onNewIntent(i); setIntent(i); take(i) }

    /** Mở từ tiếng gọi "Mai ơi", từ màn hỏi Mai lúc máy khoá (kèm câu vừa hỏi), hoặc tự mở sau khi bật máy để tai nghe chạy lại. */
    private fun take(i: Intent) {
        val wake = i.getBooleanExtra("wake", false); val q = i.getStringExtra("q").orEmpty(); val back = i.getBooleanExtra("back", false); val to = Push.target(this, i)
        i.removeExtra("wake"); i.removeExtra("q"); i.removeExtra("back")
        if (to != null) { i.removeExtra("to"); welcomed(true); web?.loadUrl(origin + to) }
        else if (wake) { welcomed(true); wake() }
        else if (q.isNotEmpty()) { welcomed(true); web?.loadUrl("$origin/guest/?q=${Uri.encode(q)}") }
        else if (back) for (t in 1..12) ui.postDelayed({ if (front && EarService.running()) moveTaskToBack(true) }, t * 500L)
    }

    override fun onSaveInstanceState(out: Bundle) { super.onSaveInstanceState(out); out.putString("url", last) }

    override fun onResume() {
        super.onResume()
        EarService.start(this)
        stage.say() // quyền khoá máy có thể vừa bật tắt trong Cài đặt
        if (pushKey == null && !joining) pushSay() // vừa bật tắt thông báo trong Cài đặt
        if (guide) guideSoon()
        if (allowing) { allowing = false; if (canInstall()) toast("Xong rồi. Từ nay Xanh24 Go! tự cập nhật lúc 3 giờ sáng") }
        val r = update ?: return
        if (canInstall()) { update = null; runUpdate(r) }
    }

    /** Android 13 trở lên phải xin quyền mới hiện được thông báo: hỏi một lần, từ lần mở app thứ hai. */
    private fun askNotes() {
        val p = getSharedPreferences("go", MODE_PRIVATE)
        val n = p.getInt("opens", 0)
        if (n < 3) p.edit().putInt("opens", n + 1).apply()
        if (n >= 2) ui.postDelayed({ offerEar() }, 9_000)
        if (Build.VERSION.SDK_INT >= 33 && n == 1 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            ui.postDelayed({ if (front && media == null && geo == null) requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), NOTE_ASK) }, 4_000)
    }

    override fun onStart() { super.onStart(); front = true; web?.onResume(); EarService.refresh() }

    /** Khung nổi (nhạc, phim của Mai) vẫn hiện hình nên trang chạy tiếp; tắt màn hình hoặc đóng khung nổi mới tới đây. */
    override fun onStop() {
        front = false; web?.onPause()
        if ((getSystemService(AUDIO_SERVICE) as AudioManager).mode == AudioManager.MODE_NORMAL) { pageMic = false; pageBusy = false; EarService.busy = false } // trang bị ẩn đã tự nhả micro
        EarService.refresh()
        super.onStop()
    }

    override fun onUserLeaveHint() { super.onUserLeaveHint(); stage.leaving() }

    override fun onPictureInPictureModeChanged(on: Boolean, c: Configuration) { super.onPictureInPictureModeChanged(on, c); stage.pip(on) }

    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        if (e.actionMasked == MotionEvent.ACTION_DOWN) stage.touched()
        return super.dispatchTouchEvent(e)
    }

    private fun keepOn() { stage.keepOn(stage.music || full != null) }

    override fun onDestroy() {
        front = false
        if (live === this) live = null
        runCatching { unregisterReceiver(battery) }
        netCb?.let { cb -> runCatching { (getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager).unregisterNetworkCallback(cb) } }
        ui.removeCallbacksAndMessages(null)
        web?.destroy()
        super.onDestroy()
    }

    /** Quay lại: đóng video toàn màn hình, rồi cửa sổ đang mở trong trang (window.x24Back), rồi lùi trang; hết đường lùi thì cất app. */
    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (full != null) { fullCb?.onCustomViewHidden(); return }
        val w = web
        if (w == null || failed) { moveTaskToBack(true); return }
        w.evaluateJavascript("!!(window.x24Back&&window.x24Back())") { done ->
            if (done != "true") { if (w.canGoBack()) w.goBack() else moveTaskToBack(true) }
        }
    }

    // ---------------------------------------------------------------- trang web
    private fun ours(u: Uri) = u.scheme == "https" && u.host.orEmpty().removePrefix("www.") == host

    @SuppressLint("SetJavaScriptEnabled")
    private fun openWeb() {
        val w = WebView(this)
        w.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false // Mai trả lời thành tiếng, phim phát ngay
            allowFileAccess = false
            allowContentAccess = false
            setSupportMultipleWindows(true)          // liên kết mở thẻ mới: xem onCreateWindow
            javaScriptCanOpenWindowsAutomatically = false
            textZoom = textZoom.coerceIn(100, 115)   // theo cỡ chữ của máy nhưng không để vỡ thanh tab
            userAgentString = "$userAgentString Xanh24GoApp/${BuildConfig.VERSION_NAME}"
        }
        w.setBackgroundColor(Color.WHITE)
        w.webChromeClient = chrome
        w.webViewClient = client
        w.setDownloadListener { url, _, _, _, _ -> download(w, url) }
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(w, "X24GoPort", setOf(origin)) { _, m, _, mainFrame, _ ->
                if (mainFrame) runCatching { JSONObject(m.data ?: "{}") }.getOrNull()?.let { onPage(it) }
            }
            if (WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) WebViewCompat.addDocumentStartJavaScript(w, "window.X24GoCan={bri:1,pip:1,zing:1,batt:1,ear:1,upd:2,push:1,lock:1${if (Build.VERSION.SDK_INT >= 29) ",img:1" else ""}};$SHARE_JS;$MIC_JS", setOf(origin))
        }
        root.addView(w, 0, FrameLayout.LayoutParams(-1, -1))
        web = w
        w.loadUrl(last.ifEmpty { "$origin/kham-pha" })
    }

    private val client = object : WebViewClient() {
        override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
            if (ours(r.url) && !r.url.path.orEmpty().endsWith(".apk")) return false
            val s = r.url.scheme.orEmpty().lowercase()
            if (!r.isForMainFrame && (s == "https" || s == "http" || s == "about")) return false // khung YouTube, bản đồ nằm trong trang
            // Khung con chỉ được mở app khác khi người dùng vừa chạm
            if (r.isForMainFrame || r.hasGesture()) leave(r.url.toString())
            return true
        }
        override fun onPageStarted(v: WebView, u: String, b: Bitmap?) { failed = false; stage.reset(); pageMic = false; pageBusy = false; EarService.busy = false; if (u.startsWith("http")) last = u }
        override fun doUpdateVisitedHistory(v: WebView, u: String, again: Boolean) { if (u.startsWith("http")) last = u }
        override fun onPageFinished(v: WebView, u: String) { if (!failed) { down?.let { root.removeView(it) }; down = null; welcomed(); stage.say() } }
        override fun onReceivedError(v: WebView, r: WebResourceRequest, e: WebResourceError) { if (r.isForMainFrame) offline() }
        override fun onRenderProcessGone(v: WebView, d: RenderProcessGoneDetail): Boolean {
            root.removeView(v); v.destroy(); web = null; stage.reset()
            ui.postDelayed({ if (!isDestroyed) openWeb() }, 500)
            return true
        }
    }

    private val chrome = object : WebChromeClient() {
        override fun getDefaultVideoPoster(): Bitmap = Bitmap.createBitmap(1, 1, Bitmap.Config.ARGB_8888)

        override fun onShowFileChooser(v: WebView, cb: ValueCallback<Array<Uri>>, p: FileChooserParams): Boolean {
            files?.onReceiveValue(null)
            files = cb
            return runCatching {
                val i = p.createIntent()
                if (p.mode == FileChooserParams.MODE_OPEN_MULTIPLE) i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
                @Suppress("DEPRECATION") startActivityForResult(i, FILES); true
            }.getOrElse { files = null; false }
        }

        /** Liên kết mở thẻ mới: trang của Xanh24 thì mở ngay trong app, trang khác thì ra trình duyệt. */
        override fun onCreateWindow(v: WebView, dialog: Boolean, gesture: Boolean, msg: Message): Boolean {
            if (!gesture) return false
            val tmp = WebView(this@MainActivity)
            tmp.webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(t: WebView, r: WebResourceRequest): Boolean {
                    if (ours(r.url) && !r.url.path.orEmpty().endsWith(".apk")) web?.loadUrl(r.url.toString()) else leave(r.url.toString())
                    ui.post { t.destroy() }
                    return true
                }
            }
            (msg.obj as WebView.WebViewTransport).webView = tmp
            msg.sendToTarget()
            return true
        }

        override fun onPermissionRequest(r: PermissionRequest) { ui.post { grant(r, true) } }
        override fun onPermissionRequestCanceled(r: PermissionRequest) { if (media === r) media = null }

        override fun onGeolocationPermissionsShowPrompt(o: String, cb: GeolocationPermissions.Callback) {
            if (!ours(Uri.parse(o))) return cb.invoke(o, false, false)
            if (GEO.any { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }) return cb.invoke(o, true, false)
            geo = o to cb
            requestPermissions(GEO, GEO_ASK)
        }

        override fun onShowCustomView(v: View, cb: CustomViewCallback) {
            if (full != null) return cb.onCustomViewHidden()
            full = v; fullCb = cb
            root.addView(v.apply { setBackgroundColor(Color.BLACK) }, FrameLayout.LayoutParams(-1, -1))
            window.addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN); keepOn()
        }
        override fun onHideCustomView() {
            root.removeView(full ?: return); full = null; fullCb = null
            window.clearFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN); keepOn()
        }
    }

    private fun leave(url: String) { if (!Link.open(this, url)) toast("Máy chưa có ứng dụng để mở liên kết này") }

    private fun reload() { failed = false; web?.loadUrl(last.ifEmpty { "$origin/kham-pha" }) }

    // ---------------------------------------------------------------- quyền, tệp
    /** Trang xin micro / camera (hỏi Mai, quét QR, gọi video). Chỉ cho xanh24.com, và chỉ những gì Android đã cho app. */
    private fun grant(r: PermissionRequest, ask: Boolean) {
        if (!ours(r.origin)) return r.deny()
        val need = r.resources.mapNotNull { MEDIA[it]?.let { p -> it to p } }
        val miss = need.filter { checkSelfPermission(it.second) != PackageManager.PERMISSION_GRANTED }
        if (miss.isNotEmpty() && ask) { media = r; return requestPermissions(miss.map { it.second }.toTypedArray(), MEDIA_ASK) }
        val ok = (need - miss.toSet()).map { it.first }
        if (ok.isEmpty()) { r.deny(); toast("Bật quyền micro, camera cho Xanh24 Go! trong Cài đặt của máy để dùng tính năng này") } else r.grant(ok.toTypedArray())
    }

    override fun onRequestPermissionsResult(code: Int, p: Array<out String>, r: IntArray) {
        super.onRequestPermissionsResult(code, p, r)
        if (code == MEDIA_ASK) { media?.let { grant(it, false) }; media = null }
        if (code == EAR_ASK) { if (EarService.micOk(this)) earOn() else { EarService.set(this, false); earSay("mic") } }
        if (code == NOTE_ASK) { Push.asked(this); if (guide) guideSoon(); pushKey?.let { pushKey = null; if (Push.allowed(this) == "ok") pushOn(it) else pushSay() } }
        if (code == GEO_ASK) { geo?.let { (o, cb) -> cb.invoke(o, r.any { it == PackageManager.PERMISSION_GRANTED }, false) }; geo = null }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        @Suppress("DEPRECATION") super.onActivityResult(code, result, data)
        if (stage.answered(code) || code != FILES) return
        val many = data?.clipData?.takeIf { result == RESULT_OK }?.let { c -> Array(c.itemCount) { c.getItemAt(it).uri } }
        files?.onReceiveValue(many ?: WebChromeClient.FileChooserParams.parseResult(result, data))
        files = null
    }

    /** Ảnh trang tự tạo (mã QR nạp Xu…) thì lưu vào Thư viện; tệp trên mạng thì để trình duyệt tải. */
    private fun download(w: WebView, url: String) {
        when {
            url.startsWith("data:") -> saved(Link.save(this, "xanh24-${System.currentTimeMillis()}.png", url))
            url.startsWith("blob:") -> w.evaluateJavascript("fetch(${JSONObject.quote(url)}).then(r=>r.blob()).then(b=>{const f=new FileReader();f.onload=()=>X24GoPort.postMessage(JSON.stringify({k:'save',data:f.result}));f.readAsDataURL(b)})", null)
            else -> leave(url)
        }
    }
    private fun saved(ok: Boolean) = toast(if (ok) "Đã lưu vào Thư viện ảnh" else "Chưa lưu được, bạn chụp màn hình giúp nhé")

    private fun onPage(m: JSONObject) {
        if (stage.take(m)) return
        when (m.optString("k")) {
            "mic" -> { pageMic = m.optBoolean("on"); EarService.busy = pageMic || pageBusy }
            "ear" -> ear(m)
            "update" -> updateNow()
            "push" -> push(m)
            "zing" -> Zing.open(this, m.optString("q"))
            "batt" -> Charge.voice(this, m.optBoolean("voice"))
            "save" -> saved(Link.save(this, m.optString("name").ifEmpty { "xanh24-${System.currentTimeMillis()}.png" }, m.optString("data")))
            "shareimg" -> if (!Link.share(this, m.optString("name", "xanh24.png"), m.optString("data"))) saved(false)
            "share" -> {
                val text = listOf(m.optString("text").ifEmpty { m.optString("title") }, m.optString("url")).filter { it.isNotEmpty() }.joinToString("\n").take(4000)
                if (text.isNotEmpty()) runCatching { startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), null)) }
            }
        }
    }

    // ---------------------------------------------------------------- thông báo tin nhắn, cuộc gọi (Push.kt, web/js/x24-notify.js)
    private fun push(m: JSONObject) {
        when {
            m.has("clear") -> Push.clear(this, m.optInt("clear"))
            m.optBoolean("settings") -> runCatching {
                startActivity(if (Build.VERSION.SDK_INT >= 26) Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
                    else Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
            }
            !m.has("on") -> pushSay()
            !m.optBoolean("on") -> { Push.leave(this); pushSay() }
            Push.allowed(this) == "ok" -> pushOn(m.optString("key"))
            Build.VERSION.SDK_INT >= 33 && Push.allowed(this) == "ask" -> { pushKey = m.optString("key"); requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), NOTE_ASK) }
            else -> pushSay()
        }
    }

    private fun pushOn(key: String) { joining = true; Push.join(this, key) { e -> joining = false; if (!isDestroyed) pushSay(e) } }

    private fun pushSay(err: String? = null) {
        val s = JSONObject().put("perm", Push.allowed(this)).put("sub", Push.sub(this) ?: JSONObject.NULL).put("err", err ?: "")
        web?.evaluateJavascript("window.X24PushSay&&X24PushSay($s)", null)
    }

    /** App đang mở mà có tin: để trang tự báo. Trang không nhận thì ok(false), app hiện thông báo của máy. */
    fun pushGot(d: JSONObject, ok: (Boolean) -> Unit) {
        val w = web
        if (w == null || failed) return ok(false)
        w.evaluateJavascript("!!(window.X24PushGot&&X24PushGot($d))") { ok(it == "true") }
    }

    // ---------------------------------------------------------------- gọi "Mai ơi" (EarService)
    private fun ear(m: JSONObject) {
        if (m.has("busy")) { pageBusy = m.optBoolean("busy"); EarService.busy = pageMic || pageBusy }
        else if (!m.has("on")) earSay()
        else if (m.optBoolean("on")) earOn()
        else { guide = false; EarService.set(this, false) }
    }

    /** Báo trạng thái cho trang (cả khung trò chuyện nằm trong trang): new chưa chọn, on, off, load NN, mic chưa có quyền, err tải lỗi. */
    fun earSay(s: String = if (earLoad >= 0) "load $earLoad" else if (EarService.on(this)) "on" else if (EarService.chosen(this)) "off" else "new") {
        web?.evaluateJavascript("window.X24EarSay&&X24EarSay('$s')", null)
    }

    private fun earOn() {
        if (earLoad >= 0) return earSay()
        if (!EarService.micOk(this)) return requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), EAR_ASK)
        if (EarPack.ready(this) != null) return earReady()
        earLoad = 0; earSay()
        Thread {
            val ok = runCatching { EarPack.fetch(applicationContext) { n -> if (n > earLoad) { earLoad = n; ui.post { if (earLoad >= 0) earSay() } } } }.isSuccess
            ui.post { earLoad = -1; if (!isDestroyed) { if (ok) earReady() else earSay("err") } }
        }.start()
    }

    private fun earReady() {
        val first = !EarService.on(this)
        EarService.set(this, true)
        earSay()
        if (first) { guide = true; guided.clear(); guideSoon() }
    }

    private val guideStep = Runnable { guideNext() }
    private fun guideSoon() { ui.removeCallbacks(guideStep); ui.postDelayed(guideStep, 700) }

    /** Lần lượt: thông báo, tự hiện lên trên ứng dụng khác, không bị máy cho ngủ. Bỏ qua bước nào thì vẫn dùng được phần còn lại. */
    private fun guideNext() {
        if (!guide || !front || isDestroyed || guideBox?.isShowing == true) return
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED && guided.add("note"))
            return requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), NOTE_ASK)
        if (Build.VERSION.SDK_INT >= 29 && !Settings.canDrawOverlays(this) && guided.add("over")) {
            guideBox = AlertDialog.Builder(this).setTitle("Để Mai tự hiện lên khi được gọi")
                .setMessage("Ở màn hình sắp mở, bạn bật cho Xanh24 Go! quyền hiện trên ứng dụng khác. Nếu mục này bị mờ: vào Thông tin ứng dụng, chạm dấu ba chấm, chọn cho phép chế độ cài đặt bị hạn chế.")
                .setPositiveButton("Mở cài đặt") { _, _ -> if (runCatching { startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName"))) }.isFailure) guideSoon() }
                .setNegativeButton("Bỏ qua") { _, _ -> guideSoon() }.setCancelable(false).show()
            return
        }
        @SuppressLint("BatteryLife")
        if (!(getSystemService(POWER_SERVICE) as PowerManager).isIgnoringBatteryOptimizations(packageName) && guided.add("batt") &&
            runCatching { startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName"))) }.isSuccess) return
        guide = false
        toast("Xong rồi. Bạn tắt màn hình rồi gọi thử “Mai ơi” nhé")
    }

    /** Mời bật một lần, từ lần mở app thứ ba; sau đó người dùng tự bật tắt bằng nút trong ô chat Mai. */
    private fun offerEar() {
        val p = getSharedPreferences("go", MODE_PRIVATE)
        if (!front || EarService.chosen(this) || p.getBoolean("earAsk", false) || !WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) return
        p.edit().putBoolean("earAsk", true).apply()
        AlertDialog.Builder(this).setTitle("Gọi “Mai ơi” cả khi tắt màn hình?")
            .setMessage("Bạn chỉ cần gọi “Mai ơi” là Mai thưa, kể cả lúc app đã đóng. Micro mở suốt để chờ câu gọi này, nhận ra ngay trên máy, không ghi lại và không gửi đi. Máy sẽ tốn pin hơn một chút, lần đầu tải khoảng 18 MB.")
            .setPositiveButton("Bật") { _, _ -> earOn() }.setNegativeButton("Để sau", null).show()
    }

    /** Vừa nghe "Mai ơi": bảo trang mở ô chat và nghe câu hỏi. Trang chưa tải xong thì thử lại; trang không có ô chat thì sang trang Mai. */
    fun wake() { waking = 40; ui.removeCallbacks(knock); knock.run() }
    private val knock: Runnable = object : Runnable {
        override fun run() {
            val w = web
            if (waking-- <= 0 || isDestroyed) return
            if (failed || w == null) { ui.postDelayed(this, 500); return }
            val left = waking
            w.evaluateJavascript("!!(window.x24Wake&&x24Wake())") { ok ->
                if (ok == "true") { waking = 0; return@evaluateJavascript }
                if (left == 24) w.loadUrl("$origin/guest/")
                ui.postDelayed(this, 500)
            }
        }
    }

    // ---------------------------------------------------------------- hình chào, mất mạng
    /** Trang đã hiện: cất hình chào, nhưng để đủ lâu cho người xem kịp nhìn. */
    private fun welcomed(now: Boolean = false) {
        val v = hello ?: return
        val left = helloAt + 1800 - SystemClock.uptimeMillis()
        if (!now && left > 0) { ui.postDelayed({ welcomed(true) }, left); return }
        hello = null
        v.animate().alpha(0f).setDuration(300).withEndAction { root.removeView(v) }
    }

    private fun offline() {
        failed = true
        welcomed(true)
        if (down != null) return
        val d = resources.displayMetrics.density
        down = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setBackgroundColor(Color.WHITE); isClickable = true
            setPadding((28 * d).toInt(), 0, (28 * d).toInt(), 0)
            addView(TextView(context).apply { text = "Chưa có mạng"; textSize = 23f; setTextColor(Color.rgb(17, 24, 39)); gravity = Gravity.CENTER; typeface = android.graphics.Typeface.DEFAULT_BOLD })
            addView(TextView(context).apply { text = "Bạn bật Wi-Fi hoặc dữ liệu di động, Xanh24 Go! sẽ tự vào lại."; textSize = 16f; setTextColor(Color.rgb(91, 100, 112)); gravity = Gravity.CENTER; setPadding(0, (8 * d).toInt(), 0, (22 * d).toInt()) })
            addView(Button(context).apply {
                text = "Thử lại"; textSize = 17f; isAllCaps = false; setTextColor(Color.WHITE); minHeight = (52 * d).toInt(); stateListAnimator = null
                background = android.graphics.drawable.GradientDrawable().apply { setColor(Color.rgb(255, 85, 0)); cornerRadius = 26 * d }
                setOnClickListener { reload() }
            }, LinearLayout.LayoutParams((190 * d).toInt(), -2))
        }
        root.addView(down, FrameLayout.LayoutParams(-1, -1))
    }

    private fun toast(s: String) = Toast.makeText(this, s, Toast.LENGTH_LONG).show()

    // ---------------------------------------------------------------- cập nhật
    private fun canInstall() = Build.VERSION.SDK_INT < 26 || packageManager.canRequestPackageInstalls()

    /**
     * Máy tự cập nhật được (Android 12 trở lên, đã cho phép) thì không hỏi gì, UpdateJob lo lúc 3 giờ sáng. Chưa cho phép thì khi có bản mới xin bật một lần.
     * Android 11 trở xuống luôn đòi người xác nhận, và có máy không cho tự cài: mỗi ngày nhắc nhiều nhất một lần.
     */
    private fun checkUpdate() {
        if (UpdateJob.silent(this) && Updater.lastError(this) == null) return
        val p = getSharedPreferences("go", MODE_PRIVATE)
        if (System.currentTimeMillis() - p.getLong("asked", 0) < 20 * 3600_000L) return
        Thread {
            val r = runCatching { Updater(this).find() }.getOrNull() ?: return@Thread
            ui.post {
                if (isFinishing || isDestroyed) return@post
                p.edit().putLong("asked", System.currentTimeMillis()).apply()
                if (Build.VERSION.SDK_INT >= 31 && !canInstall()) {
                    AlertDialog.Builder(this).setTitle("Cho Xanh24 Go! tự cập nhật").setMessage("Bạn bật “Cho phép từ nguồn này” một lần. Từ đó app tự cập nhật lúc 3 giờ sáng, không hỏi lại nữa.")
                        .setPositiveButton("Bật") { _, _ -> allowing = true; runCatching { startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName"))) } }
                        .setNegativeButton("Để sau", null).show()
                    return@post
                }
                AlertDialog.Builder(this).setTitle("Có bản Xanh24 Go! mới").setMessage("Bản ${r.name} đã sẵn sàng. Cập nhật chỉ mất khoảng một phút.")
                    .setPositiveButton("Cập nhật") { _, _ -> startUpdate(r) }.setNegativeButton("Để sau", null).show()
            }
        }.start()
    }

    /** Nút Cập nhật ở trang Tiện ích: hỏi máy chủ và cài ngay, không chờ 3 giờ sáng. */
    private fun updateNow() {
        if (updating) return
        updating = true
        Thread {
            val r = runCatching { Updater(this).find() }
            ui.post {
                updating = false
                if (isFinishing || isDestroyed) return@post
                val n = r.getOrNull()
                if (n != null) startUpdate(n) else upSay("loi", if (r.isSuccess) "Bạn đang dùng bản mới nhất" else "Chưa kiểm tra được bản mới, bạn xem lại mạng nhé")
            }
        }.start()
    }

    private fun startUpdate(r: Updater.Release) {
        if (canInstall()) return runUpdate(r)
        update = r
        upSay("quyen")
        toast("Bật “Cho phép từ nguồn này” rồi quay lại app nhé")
        runCatching { startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName"))) }
    }

    private fun runUpdate(r: Updater.Release) {
        if (updating) return
        updating = true
        toast("Đang tải bản mới…")
        Thread {
            val f = runCatching { Updater(applicationContext).fetch(r) { p -> ui.post { upSay("tai", "$p") } } }
            ui.post {
                updating = false
                if (isDestroyed) return@post
                val apk = f.getOrNull()
                val e = f.exceptionOrNull()
                when {
                    apk == null -> upSay("loi", e?.message?.takeIf { e is java.io.IOException && it.startsWith("Tệp") } ?: "Chưa tải được bản mới, bạn xem lại mạng rồi thử lại nhé")
                    runCatching { startActivity(Updater(this).screen(apk)) }.isSuccess -> upSay("mo")
                    else -> { upSay("loi", "Máy không mở được trình cài đặt, app chuyển sang tải bằng trình duyệt"); leave("$origin/tien-ich/tai/xanh24-go.apk") }
                }
            }
        }.start()
    }

    /** Báo cho nút Cập nhật ở trang Tiện ích: tai (kèm phần trăm), quyen, mo, loi (kèm câu báo). */
    private fun upSay(s: String, t: String = "") {
        if (isDestroyed) return
        if (s == "loi") toast(t)
        web?.evaluateJavascript("window.X24UpSay&&X24UpSay(${JSONObject.quote(s)},${JSONObject.quote(t)})", null)
    }

    companion object {
        private const val FILES = 1
        private const val MEDIA_ASK = 2
        private const val GEO_ASK = 3
        private const val NOTE_ASK = 4
        private const val EAR_ASK = 5
        var live: MainActivity? = null; private set
        /** App đang ở trước mặt người dùng. */
        @Volatile var front = false
        private val GEO = arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
        private val MEDIA = mapOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE to Manifest.permission.RECORD_AUDIO, PermissionRequest.RESOURCE_VIDEO_CAPTURE to Manifest.permission.CAMERA)
        /** WebView không có bảng chia sẻ của máy: nối navigator.share sang app (chữ và đường link, không gửi tệp). */
        private const val SHARE_JS = "if(!navigator.share&&window.X24GoPort&&window.top===window){navigator.share=function(d){d=d||{};" +
            "if(d.files&&d.files.length)return Promise.reject(new TypeError('files'));" +
            "X24GoPort.postMessage(JSON.stringify({k:'share',title:d.title||'',text:d.text||'',url:d.url?new URL(d.url,location.href).href:''}));return Promise.resolve()};" +
            "navigator.canShare=function(d){return !(d&&d.files&&d.files.length)}}"
        /** Báo cho app lúc trang (hoặc khung trò chuyện trong trang) mở micro, để tai nghe "Mai ơi" nhường; và chuyển lời của app tới MaiWake (web/js/mai-wake.js). */
        private const val MIC_JS = "(function(){var T=window.top,M=navigator.mediaDevices;if(!M||window.X24MicOn)return;window.X24MicOn=1;" +
            "if(T===window){window.X24Mics=[];window.X24MicN=0;var on=false;window.X24MicTick=function(){X24Mics=X24Mics.filter(function(t){return t.readyState==='live'});" +
            "var v=X24MicN>0||X24Mics.length>0;if(v!==on){on=v;X24GoPort.postMessage(JSON.stringify({k:'mic',on:v}))}};setInterval(X24MicTick,400);" +
            "window.X24EarSay=function(s){var w=[window];for(var i=0;i<frames.length;i++)w.push(frames[i]);w.forEach(function(x){try{if(x.MaiWake&&x.MaiWake.ear)x.MaiWake.ear(s)}catch(e){}})}}" +
            "var g=M.getUserMedia.bind(M);M.getUserMedia=function(c){if(!c||!c.audio)return g(c);T.X24MicN++;T.X24MicTick();" +
            "return new Promise(function(k){setTimeout(k,150)}).then(function(){return g(c)}).then(function(s){s.getAudioTracks().forEach(function(t){T.X24Mics.push(t)});return s})" +
            ".finally(function(){T.X24MicN--;T.X24MicTick()})}})()"
    }
}
