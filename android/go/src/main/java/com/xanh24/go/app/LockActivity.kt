package com.xanh24.go.app

import android.annotation.SuppressLint
import android.app.Activity
import android.app.KeyguardManager
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.WindowManager
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.xanh24.go.chung.Lock
import org.json.JSONObject

/**
 * Gọi "Mai ơi" lúc máy đang khoá: hiện trên màn khoá một trang hỏi đáp riêng (/mai-nghe, web/mai-nghe) không gửi tài khoản, nên người khác cầm máy
 * không xem được ví, lịch sử hay hồ sơ. Muốn làm tiếp thì phải mở khoá.
 */
class LockActivity : Activity() {
    private var web: WebView? = null
    private val ui = Handler(Looper.getMainLooper())
    private val origin = BuildConfig.SERVER_URL.trimEnd('/')
    private var asking = false

    @Suppress("DEPRECATION")
    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        if (Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(true); setTurnScreenOn(true) }
        else window.addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.statusBarColor = Color.rgb(0, 60, 27); window.navigationBarColor = Color.rgb(0, 60, 27)
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) return unlock("")
        val w = WebView(this)
        w.settings.apply { javaScriptEnabled = true; domStorageEnabled = true; mediaPlaybackRequiresUserGesture = false; allowFileAccess = false; allowContentAccess = false
            userAgentString = "$userAgentString Xanh24GoApp/${BuildConfig.VERSION_NAME}" }
        w.setBackgroundColor(Color.rgb(0, 60, 27))
        w.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest) = true // không đi đâu khỏi trang này khi máy còn khoá
            override fun onReceivedError(v: WebView, r: WebResourceRequest, e: WebResourceError) { if (r.isForMainFrame) quit("Mai chưa có mạng, bạn gọi lại sau nhé") }
        }
        w.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(r: PermissionRequest) { ui.post {
                val mine = r.origin.scheme == "https" && r.origin.host == Uri.parse(origin).host
                if (mine && EarService.micOk(this@LockActivity) && PermissionRequest.RESOURCE_AUDIO_CAPTURE in r.resources) r.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) else r.deny()
            } }
        }
        WebViewCompat.addWebMessageListener(w, "X24LockPort", setOf(origin)) { _, m, _, top, _ ->
            val j = runCatching { JSONObject(m.data ?: "{}") }.getOrNull()
            if (top && j != null) when (j.optString("k")) { "unlock" -> unlock(j.optString("q").take(300)); "off" -> { Lock.now(this, AdminReceiver::class.java); finish() }; "close" -> finish() }
        }
        setContentView(w)
        web = w
        w.loadUrl("$origin/mai-nghe")
        ui.postDelayed({ finish() }, 4 * 60_000L) // phòng khi trang kẹt: không giữ màn hình sáng mãi
    }

    override fun onNewIntent(i: Intent) { super.onNewIntent(i); web?.reload() }

    // Lúc màn hình vừa sáng, Android có thể dừng rồi mở lại màn này ngay: đợi một nhịp mới đóng hẳn
    private val gone = Runnable { if (!asking) finish() }

    override fun onStart() { super.onStart(); ui.removeCallbacks(gone); EarService.busy = true }

    override fun onStop() {
        super.onStop()
        EarService.busy = false
        ui.postDelayed(gone, 1_500)
    }

    override fun onDestroy() { ui.removeCallbacksAndMessages(null); web?.destroy(); web = null; super.onDestroy() }

    private fun quit(s: String) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); finish() }

    private fun unlock(q: String) {
        val go = {
            startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("q", q))
            finish()
        }
        val k = getSystemService(KEYGUARD_SERVICE) as KeyguardManager
        if (!k.isKeyguardLocked) return go()
        if (Build.VERSION.SDK_INT < 26) { @Suppress("DEPRECATION") window.addFlags(WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD); return go() }
        asking = true
        k.requestDismissKeyguard(this, object : KeyguardManager.KeyguardDismissCallback() {
            override fun onDismissSucceeded() { asking = false; go() }
            override fun onDismissCancelled() { asking = false }
            override fun onDismissError() { asking = false }
        })
    }
}
