package com.xanh24.go.kiosk

import android.app.ActivityManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.app.admin.DevicePolicyManager
import android.content.Context
import android.content.Intent
import android.net.ConnectivityManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Looper
import android.os.StatFs
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

/**
 * Dịch vụ nền chạy liên tục (foreground): ghép nối, heartbeat có ký, đồng bộ cấu hình, nhật ký, tự cập nhật hằng ngày.
 * Báo trạng thái cho MainActivity qua [listener] (cùng tiến trình).
 */
class KioskService : Service() {

    companion object {
        const val ACTION_CHECK_UPDATE = "com.xanh24.go.kiosk.CHECK_UPDATE"
        const val ACTION_UNPAIR = "com.xanh24.go.kiosk.UNPAIR"
        const val ACTION_SHOT = "com.xanh24.go.kiosk.SHOT"
        const val ACTION_POWER_PUSH = "com.xanh24.go.kiosk.POWER_PUSH"

        /** Activity đăng ký để nhận sự kiện: "pairing", "paired", "config", "revoked", "live", "status:<chữ>". */
        @Volatile var listener: ((String) -> Unit)? = null
        @Volatile var lastStatus: String = ""
        /** Kế hoạch gửi ảnh "Xem trực tiếp" của heartbeat gần nhất (sự kiện "live"). */
        @Volatile var livePlan: JSONObject? = null
        /** Mục đang phát (MainActivity cập nhật), gửi kèm heartbeat. */
        @Volatile var nowPlaying: String = ""

        fun start(ctx: Context) {
            val i = Intent(ctx, KioskService::class.java)
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
        }

        fun send(ctx: Context, action: String) {
            val i = Intent(ctx, KioskService::class.java).setAction(action)
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
        }

        /** Ghi nhật ký để gửi lên máy chủ ở lần heartbeat tới (không chứa khoá, không dữ liệu cá nhân). */
        fun logLater(ctx: Context, level: String, type: String, message: String) {
            val sp = ctx.getSharedPreferences("x24go_logs", Context.MODE_PRIVATE)
            synchronized(KioskService::class.java) {
                val arr = runCatching { JSONArray(sp.getString("q", "[]")) }.getOrElse { JSONArray() }
                if (arr.length() >= 200) return
                arr.put(JSONObject().put("level", level).put("type", type).put("message", message.take(400)).put("at", System.currentTimeMillis() / 1000))
                sp.edit().putString("q", arr.toString()).apply()
            }
        }
    }

    private lateinit var prefs: Prefs
    private lateinit var api: Api
    private lateinit var worker: Handler
    private val main = Handler(Looper.getMainLooper())
    private val startedAt = SystemClock.elapsedRealtime()
    private var checkedThisBoot = false
    private lateinit var store: PlaylistStore
    private lateinit var cache: MediaCache
    private var lastPlaylistSync = 0L

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        prefs = Prefs(this)
        api = Api(prefs)
        store = PlaylistStore(this)
        cache = MediaCache(this)
        startForeground(24, notification())
        val t = HandlerThread("x24go-worker").apply { start() }
        worker = Handler(t.looper)
        worker.post(loop)
        // Có mạng trở lại: chạy ngay heartbeat + đồng bộ lịch phát + tải video thiếu, không chờ hết chu kỳ
        runCatching {
            (getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager).registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: android.net.Network) {
                    worker.removeCallbacks(kick)
                    worker.postDelayed(kick, 3000)
                }
            })
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_CHECK_UPDATE -> worker.post { runUpdate("menu") }
            ACTION_UNPAIR -> worker.post { forget("unpair") }
            ACTION_SHOT -> worker.post { prefs.deviceUid?.let { uid -> runCatching { ScreenShot.upload(api, uid) } } }
            ACTION_POWER_PUSH -> worker.post { prefs.deviceUid?.let { uid -> runCatching { pushPower(uid) } } }
        }
        return START_STICKY
    }

    private fun notification(): Notification {
        val b = if (Build.VERSION.SDK_INT >= 26) {
            val nm = getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(NotificationChannel("kiosk", "Xanh24 Go! Kiosk", NotificationManager.IMPORTANCE_MIN))
            Notification.Builder(this, "kiosk")
        } else {
            @Suppress("DEPRECATION") Notification.Builder(this)
        }
        return b.setContentTitle("Xanh24 Go! Kiosk").setContentText("Đang chạy").setSmallIcon(android.R.drawable.ic_media_play).setOngoing(true).build()
    }

    private fun emit(ev: String) {
        if (ev.startsWith("status:")) lastStatus = ev.removePrefix("status:")
        main.post { listener?.invoke(ev) }
    }

    /** Chạy vòng chính ngay (bỏ lượt đang hẹn) — chỉ một vòng tồn tại tại mỗi thời điểm. */
    private val kick = Runnable {
        lastPlaylistSync = 0L
        worker.removeCallbacks(loop)
        loop.run()
    }

    private val loop = object : Runnable {
        override fun run() {
            var next = 60_000L
            try {
                next = if (prefs.paired) tick() else pairStep()
            } catch (e: Exception) {
                emit("status:Không kết nối được máy chủ, thử lại sau")
                next = 30_000L
            }
            worker.postDelayed(this, next)
        }
    }

    // ---------------------------------------------------------------- ghép nối
    private fun pairStep(): Long {
        val now = System.currentTimeMillis() / 1000
        val pid = prefs.pairId
        if (pid == null || prefs.pairExpires < now + 15) {
            val body = JSONObject()
                .put("public_key", DeviceKeys.publicKeyB64())
                .put("model", Build.MODEL).put("manufacturer", Build.MANUFACTURER)
                .put("android", Build.VERSION.RELEASE).put("app_version", BuildConfig.VERSION_NAME)
                .put("version_code", BuildConfig.VERSION_CODE).put("screen", screen())
                .put("profile_hint", BuildConfig.PROFILE).put("app", BuildConfig.APP_ID)
                .put("abi", Build.SUPPORTED_ABIS.firstOrNull() ?: "")
            val r = api.postPlain("/api/device/v1/pair/start", body)
            if (!r.ok) {
                emit("status:Máy chủ từ chối yêu cầu ghép nối (${r.status})")
                return 30_000L
            }
            prefs.pairId = r.json.getString("pair_id")
            prefs.pairCode = r.json.getString("code")
            prefs.pairExpires = r.json.getLong("expires_at")
            emit("pairing")
            return 5_000L
        }
        val r = api.postSigned("/api/device/v1/pair/status", JSONObject(), pid)
        when (r.json.optString("status")) {
            "claimed" -> {
                prefs.deviceUid = r.json.getString("device_uid")
                prefs.configJson = r.json.getJSONObject("config").toString()
                prefs.clearPairing()
                logLater(this, "info", "pair.done", "Đã ghép nối")
                emit("paired")
                return 1_000L
            }
            "expired", "revoked" -> { prefs.clearPairing(); return 1_000L }
            "pending" -> { emit("pairing"); return 5_000L }
        }
        if (r.status == 404 || r.status == 401) prefs.clearPairing()
        return 10_000L
    }

    private fun forget(reason: String) {
        prefs.resetIdentity()
        DeviceKeys.destroy()
        store.clear()
        PlayLog.drop(this, PlayLog.pending(this, Int.MAX_VALUE).map { it.optString("ev") }.toSet())
        emit("revoked")
        emit("status:" + if (reason == "revoked") "Màn hình đã bị thu hồi, đang chờ ghép nối lại" else "Đã huỷ ghép nối")
    }

    // ---------------------------------------------------------------- heartbeat + cập nhật
    private fun tick(): Long {
        val uid = prefs.deviceUid ?: return 1_000L
        val r = api.postSigned("/api/device/v1/heartbeat", metrics(), uid)
        if (r.status == 401 && (r.code == "revoked" || r.code == "unknown")) {
            forget("revoked")
            return 1_000L
        }
        if (r.status == 401 && r.code == "clock") emit("status:Đồng hồ của máy lệch, hãy bật giờ tự động")
        if (r.ok) {
            val cfg = r.json.optJSONObject("config")
            if (cfg != null && cfg.toString() != prefs.configJson) {
                prefs.configJson = cfg.toString()
                emit("config")
            }
            runCatching { pushPower(uid) }
            emit("status:Trực tuyến")
            // Lệnh từ quản trị (vd. "Chụp ngay")
            r.json.optJSONArray("commands")?.let { arr ->
                for (i in 0 until arr.length()) if (arr.optJSONObject(i)?.optString("type") == "shot") emit("shot")
            }
            // Có người đang mở trang "Xem trực tiếp": MainActivity bắt đầu gửi ảnh nhỏ (tự dừng khi hết người xem)
            livePlan = r.json.optJSONObject("live")
            if (livePlan != null) emit("live")
            runCatching { ScreenShot.upload(api, uid) } // ảnh chụp trước đó chưa gửi được (mất mạng)
            flushLogs(uid)
            runCatching { syncPlaylist(uid) }.onFailure { logLater(this, "warn", "playlist.sync", it.javaClass.simpleName) }
            runCatching { while (PlayLog.flush(this, api, uid) > 0 && PlayLog.count(this) > 0) Unit }
        }
        runCatching { Power.apply(this) } // hẹn giờ bật/tắt: kiểm tra lại mỗi heartbeat (kể cả khi mất mạng)
        maybeDailyUpdate()
        val hb = prefs.config()?.optInt("heartbeat_sec", 60) ?: 60
        return hb.coerceIn(20, 600) * 1000L
    }

    /** Lịch hẹn giờ kỹ thuật viên sửa trên máy chưa có trên máy chủ: gửi lên (máy chủ nhận nếu mới hơn bản đang lưu). */
    private fun pushPower(uid: String) {
        if (!Power.pendingPush(this)) return
        val loc = Power.local(this) ?: return
        val r = api.postSigned("/api/device/v1/power", JSONObject().put("power", loc), uid)
        if (r.ok) logLater(this, "info", "power.push", if (r.json.optBoolean("applied")) "Đã gửi lịch hẹn giờ sửa trên máy" else "Máy chủ có lịch mới hơn")
    }

    private fun maybeDailyUpdate() {
        val today = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())
        if (prefs.lastUpdateCheckDay == today) return
        val c = Calendar.getInstance()
        val minute = c.get(Calendar.HOUR_OF_DAY) * 60 + c.get(Calendar.MINUTE)
        val inWindow = minute >= 120 + prefs.updateMinute && minute < 240
        // Kiểm tra trong khung 2–4 giờ sáng, hoặc một lần ngay sau khi khởi động nếu hôm nay chưa kiểm tra.
        if (inWindow || !checkedThisBoot) {
            checkedThisBoot = true
            prefs.lastUpdateCheckDay = today
            runUpdate(if (inWindow) "daily" else "boot")
        }
    }

    private fun runUpdate(source: String) {
        val msg = runCatching { Updater(this, prefs, api) { l, t, m -> logLater(this, l, t, m) }.checkAndInstall() }
            .getOrElse { "lỗi: ${it.javaClass.simpleName}" }
        logLater(this, "info", "update.check", "$source: $msg")
        emit("status:Cập nhật: $msg")
    }

    /** Lấy danh sách phát (gửi kèm version: không đổi thì máy chủ không gửi lại), rồi tải ảnh/video còn thiếu. */
    private fun syncPlaylist(uid: String) {
        val now = SystemClock.elapsedRealtime()
        if (now - lastPlaylistSync < 55_000L && lastPlaylistSync != 0L) return
        lastPlaylistSync = now
        val r = api.postSigned("/api/device/v1/playlist", JSONObject().put("version", store.version() ?: ""), uid)
        if (!r.ok) return
        var changed = false
        if (!r.json.optBoolean("unchanged")) {
            store.save(r.json)
            changed = true
        }
        val got = cache.sync(store.items()) { l, t, m -> logLater(this, l, t, m) }
        if (changed || got > 0) emit("playlist")
    }

    private fun flushLogs(uid: String) {
        val sp = getSharedPreferences("x24go_logs", Context.MODE_PRIVATE)
        val arr = synchronized(KioskService::class.java) { runCatching { JSONArray(sp.getString("q", "[]")) }.getOrElse { JSONArray() } }
        if (arr.length() == 0) return
        val batch = JSONArray()
        for (i in 0 until minOf(50, arr.length())) batch.put(arr.get(i))
        val r = api.postSigned("/api/device/v1/logs", JSONObject().put("items", batch), uid)
        if (r.ok) synchronized(KioskService::class.java) {
            val cur = runCatching { JSONArray(sp.getString("q", "[]")) }.getOrElse { JSONArray() }
            val rest = JSONArray()
            for (i in batch.length() until cur.length()) rest.put(cur.get(i))
            sp.edit().putString("q", rest.toString()).apply()
        }
    }

    private fun screen(): String {
        val m = resources.displayMetrics
        return "${m.widthPixels}x${m.heightPixels}"
    }

    @Suppress("DEPRECATION")
    private fun metrics(): JSONObject {
        val am = getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val mi = ActivityManager.MemoryInfo().also { am.getMemoryInfo(it) }
        val st = StatFs(filesDir.absolutePath)
        val cm = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val net = cm.activeNetworkInfo?.typeName?.lowercase() ?: "none"
        val dpm = getSystemService(Context.DEVICE_POLICY_SERVICE) as DevicePolicyManager
        return JSONObject()
            .put("app_version", BuildConfig.VERSION_NAME).put("version_code", BuildConfig.VERSION_CODE)
            .put("android", Build.VERSION.RELEASE).put("model", "${Build.MANUFACTURER} ${Build.MODEL}")
            .put("uptime_s", SystemClock.elapsedRealtime() / 1000)
            .put("app_uptime_s", (SystemClock.elapsedRealtime() - startedAt) / 1000)
            .put("ram_free_mb", mi.availMem / 1048576).put("ram_total_mb", mi.totalMem / 1048576)
            .put("storage_free_mb", st.availableBytes / 1048576).put("storage_total_mb", st.totalBytes / 1048576)
            .put("net", net).put("screen", screen())
            .put("device_owner", dpm.isDeviceOwnerApp(packageName))
            .put("lock_task", am.lockTaskModeState != ActivityManager.LOCK_TASK_MODE_NONE)
            .put("now_playing", nowPlaying.ifEmpty { if (prefs.profile() == "lcd" || prefs.profile() == "sb") "kiosk-web" else "standby" })
            .put("plays_pending", PlayLog.count(this))
            .put("power", Power.report(this))
            .put("live", 1) // biết gửi ảnh "Xem trực tiếp"
    }
}
