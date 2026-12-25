package com.xanh24.go.chung

import android.app.Activity
import android.app.PictureInPictureParams
import android.app.admin.DeviceAdminReceiver
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import android.util.Rational
import android.view.View
import android.view.WindowManager
import org.json.JSONObject

/**
 * Sân khấu cho trình phát nhạc, phim của Mai (web/js/mai-music.js), chung cho "Xanh24 Go!" và "Cho ông bà": toàn màn hình, độ sáng, tắt màn hình, và khung nổi của máy
 * để sang ứng dụng khác nhạc không ngắt. YouTube chỉ cho phát khi hình còn hiện, nên app không phát tiếng lúc tắt màn hình hay khi khung nổi bị đóng.
 */
class Stage(private val a: Activity, private val js: (String) -> Unit, admin: Class<out DeviceAdminReceiver>, private val changed: () -> Unit = {}) {
    private val lock = Lock(a, admin)
    /** Đang phát: giữ màn hình sáng, rời app thì thu vào khung nổi. */
    var music = false; private set
    var full = false; private set
    private var light = -1f // độ sáng người dùng đã chọn; -1 là theo máy
    private val pipOk = Build.VERSION.SDK_INT >= 26 && a.packageManager.hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)
    private val lp get() = a.window.attributes

    /** Trang mới hoặc trang hỏng: bỏ mọi thứ trình phát đã đổi. */
    fun reset() { music(false); full(false); set(-1f) }

    /** Tin nhắn từ trang. Trả về false nếu không phải việc của sân khấu. */
    fun take(m: JSONObject): Boolean {
        when (m.optString("k")) {
            "music" -> music(m.optBoolean("on"))
            "full" -> full(m.optBoolean("on"))
            "bright" -> bright(m.optString("to"), m.optInt("v"))
            "lock" -> lock.now()
            else -> return false
        }
        return true
    }

    /** Cho trang biết đã có quyền tắt màn hình chưa, để Mai nói đúng: tắt ngay, hay xin phép lần đầu. */
    fun say() = js("window.X24LockOk=${lock.ok()}")

    /** Kết quả màn hình xin quyền khoá máy. */
    fun answered(code: Int) = lock.answered(code).also { if (it) say() }

    private fun music(on: Boolean) {
        if (music == on) return
        music = on
        if (Build.VERSION.SDK_INT >= 31 && pipOk) runCatching { a.setPictureInPictureParams(params().setAutoEnterEnabled(on).build()) }
        changed()
    }

    private fun params() = PictureInPictureParams.Builder().setAspectRatio(Rational(16, 9))

    /** Người dùng bấm nút Home hoặc sang app khác (Android 12 trở lên tự làm việc này). */
    fun leaving() {
        if (music && pipOk && Build.VERSION.SDK_INT in 26..30) runCatching { a.enterPictureInPictureMode(params().build()) }
    }

    fun pip(on: Boolean) = js("window.x24Pip&&x24Pip($on)")

    @Suppress("DEPRECATION")
    private fun full(on: Boolean) {
        if (full == on) return
        full = on
        a.requestedOrientation = if (on) ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE else ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        a.window.decorView.systemUiVisibility = if (on) (View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
            or View.SYSTEM_UI_FLAG_LAYOUT_STABLE) else View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
        changed()
    }

    private fun bright(to: String, v: Int) {
        val now = if (light >= 0) light else runCatching { Settings.System.getInt(a.contentResolver, Settings.System.SCREEN_BRIGHTNESS) / 255f }.getOrDefault(0.5f)
        set(when (to) {
            "dim" -> (now * 0.5f).coerceAtLeast(0.01f)
            "lit" -> (now * 2f).coerceIn(0.15f, 1f)
            "dark" -> 0.01f
            "level" -> (v / 100f).coerceIn(0.01f, 1f)
            else -> -1f
        })
    }

    private fun set(v: Float) { light = v; show() }

    /** Đặt lại đúng độ sáng người dùng đã chọn. */
    fun show() { if (lp.screenBrightness != light) a.window.attributes = lp.apply { screenBrightness = light } }

    /** Chạm vào màn đang tối đen thì sáng lại, để người dùng không bị kẹt trong màn tối. */
    fun touched() { if (light in 0f..0.05f) set(-1f) else show() }

    fun keepOn(on: Boolean) {
        val f = WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
        if (on) a.window.addFlags(f) else a.window.clearFlags(f)
    }
}
