package com.xanh24.go.kiosk

import android.app.Activity
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.util.Base64
import android.view.View
import org.json.JSONObject

/**
 * Xem trực tiếp (admin → "Xem trực tiếp"). Khi có người mở trang, heartbeat trả về "live" (nhịp, cỡ ảnh) → [start].
 * Từ đó cứ mỗi nhịp chụp một ảnh nhỏ và gửi lên; mỗi trả lời của máy chủ cho nhịp kế tiếp, live=null là không ai xem → dừng.
 * Ảnh giống hệt ảnh trước thì chỉ báo "same". Mất mạng vài lần liên tiếp thì dừng, heartbeat sau sẽ bật lại.
 * Gửi trên luồng riêng để không chặn heartbeat; ảnh sau chỉ chụp khi ảnh trước đã gửi xong nên không dồn hàng.
 */
class LiveShot(private val activity: Activity, private val root: View, private val ui: Handler, private val prefs: Prefs) {
    private val api = Api(prefs)
    private val thread = HandlerThread("x24go-live").apply { start() }
    private val net = Handler(thread.looper)
    @Volatile private var running = false
    private var everyMs = 5000L
    private var side = 480
    private var quality = 55
    private var lastHash = 0
    private var fails = 0
    private var startedAt = 0L

    /** Gọi trên luồng giao diện. Đang chạy rồi thì bỏ qua. */
    fun start(plan: JSONObject) {
        if (running || Power.asleep || !prefs.paired) return
        running = true
        lastHash = 0
        fails = 0
        apply(plan)
        ui.removeCallbacks(tick)
        ui.post(tick)
    }

    fun stop() {
        running = false
        ui.removeCallbacks(tick)
    }

    fun destroy() {
        stop()
        thread.quitSafely()
    }

    private fun apply(p: JSONObject) {
        everyMs = p.optLong("every_ms", 5000L).coerceIn(1000L, 60_000L)
        side = p.optInt("side", 480).coerceIn(240, 1080)
        quality = p.optInt("quality", 55).coerceIn(20, 85)
    }

    private val tick = object : Runnable {
        override fun run() {
            if (!running) return
            if (Power.asleep || !prefs.paired) { stop(); return }
            startedAt = SystemClock.elapsedRealtime()
            val adId = ScreenShot.currentAdId
            val rot = ScreenShot.contentRot
            ScreenShot.grab(activity, root, ui, side, quality) { jpeg ->
                if (!running) return@grab
                if (jpeg == null) { next(false); return@grab }
                net.post { send(jpeg, adId, rot) }
            }
        }
    }

    private fun send(jpeg: ByteArray, adId: Long, rot: Int) {
        val uid = prefs.deviceUid
        if (uid == null) { ui.post { stop() }; return }
        val hash = jpeg.contentHashCode()
        val body = JSONObject()
        if (hash == lastHash) body.put("same", true)
        else {
            body.put("ad_id", adId).put("jpeg", Base64.encodeToString(jpeg, Base64.NO_WRAP))
            if (rot >= 0) body.put("rot", rot)
        }
        val r = runCatching { api.postSigned("/api/device/v1/live", body, uid) }.getOrNull()
        ui.post {
            if (!running) return@post
            if (r == null || !r.ok) { next(false); return@post }
            val plan = r.json.optJSONObject("live")
            if (plan == null) { stop(); return@post } // không còn ai xem
            lastHash = if (r.json.optBoolean("resend")) 0 else hash
            apply(plan)
            next(true)
        }
    }

    private fun next(ok: Boolean) {
        fails = if (ok) 0 else fails + 1
        if (fails >= 4) { stop(); return }
        val spent = SystemClock.elapsedRealtime() - startedAt
        ui.removeCallbacks(tick) // dừng rồi bật lại khi ảnh cũ còn đang gửi: vẫn chỉ một chuỗi
        ui.postDelayed(tick, (everyMs * (1 + fails) - spent).coerceAtLeast(500L))
    }
}
