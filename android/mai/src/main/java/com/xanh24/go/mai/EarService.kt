package com.xanh24.go.mai

import com.xanh24.go.chung.Ear
import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.RingtoneManager
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.speech.tts.TextToSpeech
import android.util.Log
import com.xanh24.go.chung.LowBattery
import org.json.JSONObject
import java.util.Calendar
import java.util.Locale

/**
 * Giữ cho "Mai ơi" nghe được cả khi app không ở trước mặt. Luôn có thông báo "Mai đang chờ gọi" để mọi người biết micro đang mở.
 * Máy riêng cho Mai: nghe suốt. Điện thoại thường: cũng nghe suốt (tắt được trong Cài đặt, khi đó chỉ nghe
 * lúc màn hình sáng hoặc đang cắm sạc); màn hình tắt mà chạy pin thì phòng yên là bộ nhận tiếng nghỉ (Quiet).
 */
class EarService : Service() {
    private lateinit var prefs: Prefs
    private lateinit var ear: Ear
    private val ui = Handler(Looper.getMainLooper())
    private var lock: PowerManager.WakeLock? = null

    private val power = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) = apply()
    }

    /** Máy sắp hết pin: Mai nhắc bằng lời. App đang mở thì trang tự nói (đúng cách xưng hô), không thì máy nói thẳng. */
    private val low = LowBattery()
    private var warned = false
    private val battery = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            val level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) * 100 / maxOf(1, i.getIntExtra(BatteryManager.EXTRA_SCALE, 100))
            val plug = i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0
            if (level < 0 || prefs.key.isEmpty()) return
            if (plug && warned) { warned = false; MainActivity.last?.onBattery(0); (getSystemService(NOTIFICATION_SERVICE) as NotificationManager).cancel(4) }
            val hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
            val now = SystemClock.elapsedRealtime()
            if (!low.due(level, plug, hour, now)) return
            val quiet = (getSystemService(AUDIO_SERVICE) as AudioManager).mode == AudioManager.MODE_NORMAL
            if (MainActivity.inCall || !quiet) return // đang nghe điện thoại: để lần báo pin sau
            low.done(level, hour, now); warned = true
            val main = MainActivity.front
            if (main != null) { main.onBattery(level); return }
            MainActivity.last?.onBattery(level, say = false)
            lit()
            say("Máy sắp hết pin rồi ạ, còn $level phần trăm. Cắm sạc giúp Mai nhé.")
            (getSystemService(NOTIFICATION_SERVICE) as NotificationManager).notify(4, builder(CH_CALL)
                .setContentTitle("Máy sắp hết pin, còn $level%").setContentText("Cắm sạc để vẫn gọi được Mai và người nhà").setAutoCancel(true)
                .setContentIntent(pending(Intent(this@EarService, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), 4)).build())
        }
    }

    override fun onCreate() {
        super.onCreate()
        prefs = Prefs(this)
        ear = Ear(this, { Ear.fromAssets(this) }) { ui.post { woke() } }
        self = this
        ui.postDelayed(poll, RING_MS)
        registerReceiver(power, IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_ON); addAction(Intent.ACTION_SCREEN_OFF)
            addAction(Intent.ACTION_POWER_CONNECTED); addAction(Intent.ACTION_POWER_DISCONNECTED)
        })
        registerReceiver(battery, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        lock = (getSystemService(POWER_SERVICE) as PowerManager).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "mai:ear").apply { setReferenceCounted(false) }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        try {
            if (Build.VERSION.SDK_INT >= 30) startForeground(1, note(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE) else startForeground(1, note())
        } catch (e: Exception) { // Android không cho mở micro từ nền: đợi lần mở app tới
            Log.w("Mai", "fgs: $e"); stopSelf(); return START_NOT_STICKY
        }
        apply()
        return START_NOT_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        runCatching { unregisterReceiver(power) }; runCatching { unregisterReceiver(battery) }
        ui.removeCallbacksAndMessages(null)
        ear.stop()
        mouth?.shutdown()
        lock?.release()
        self = null
        super.onDestroy()
    }

    private fun charging(): Boolean =
        (registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))?.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) ?: 0) != 0

    fun apply() {
        val screen = (getSystemService(POWER_SERVICE) as PowerManager).isInteractive
        val plug = charging()
        idle = !screen && !plug
        ear.saving = idle
        val go = wanted && prefs.key.isNotEmpty() && (prefs.dedicated || prefs.always || screen || plug)
        ear.sens = prefs.sens
        if (go) { ear.start(); if (!screen) lock?.acquire() else lock?.release() } else { ear.stop(); lock?.release() }
    }

    private var idle = false // màn hình tắt và đang chạy bằng pin

    /** Sáng màn hình rồi đưa Mai lên trước mặt. Trả về false khi Android chưa cho app tự hiện lên. */
    private fun rise(open: Intent): Boolean {
        lock?.acquire(20_000)
        MainActivity.last?.raise() // màn Mai đang nằm sau màn khoá phải được phép hiện lên trước khi gọi, nếu không Android giữ lời gọi lại
        lit()
        if (Build.VERSION.SDK_INT >= 29 && !Settings.canDrawOverlays(this) && !prefs.dedicated) return false
        return runCatching { startActivity(open) }.isSuccess
    }

    @Suppress("DEPRECATION")
    private fun lit() {
        runCatching {
            (getSystemService(POWER_SERVICE) as PowerManager)
                .newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP, "mai:lit").acquire(6_000)
        }
    }

    /** Chưa tự hiện lên được thì ít nhất cũng thưa thành tiếng. */
    private var mouth: TextToSpeech? = null
    private fun say(text: String) {
        mouth?.shutdown()
        mouth = TextToSpeech(this) { ok -> mouth?.let { t ->
            if (ok == TextToSpeech.SUCCESS && t.setLanguage(Locale("vi", "VN")) >= 0) t.speak(text, TextToSpeech.QUEUE_FLUSH, null, "mai")
        } }
    }

    private fun woke() {
        wanted = false // trang tự bật lại khi nói chuyện xong
        val main = MainActivity.front
        if (main != null) { main.onWake(); return }
        val open = Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("wake", true)
        if (!rise(open)) {
            // chưa được phép tự hiện lên: màn đang khoá thì Android tự mở, đang dùng máy thì hiện thông báo nổi để chạm
            say("Dạ, Mai nghe đây ạ. Chạm vào dòng chữ trên đầu màn hình để nói chuyện với Mai nhé.")
            (getSystemService(NOTIFICATION_SERVICE) as NotificationManager).notify(2, builder(CH_CALL)
                .setContentTitle("Mai nghe đây ạ").setContentText("Chạm vào đây để nói chuyện với Mai").setAutoCancel(true)
                .setCategory(Notification.CATEGORY_CALL).setContentIntent(pending(open, 2)).setFullScreenIntent(pending(open, 2), true).build())
        }
        ui.postDelayed({ if (MainActivity.front == null) { wanted = true; apply() } }, 15_000)
    }

    // ---------------------------------------------------------------- người nhà gọi tới lúc app không ở trước mặt (ở trước mặt thì trang tự hỏi)
    private var ringId = 0
    private val poll = object : Runnable {
        override fun run() {
            ui.postDelayed(this, if (idle) RING_SAVE_MS else RING_MS)
            if (MainActivity.front != null || MainActivity.inCall || prefs.key.isEmpty() || asking) { if (ringId != 0) hush(); return }
            asking = true
            Thread {
                val c = runCatching { Net.json("/api/public/mai-app/ring", JSONObject().put("key", prefs.key), readMs = 7_000).optJSONObject("call") }
                ui.post { asking = false; if (self === this@EarService && c.isSuccess) c.getOrNull().let { if (it == null) hush() else ringing(it) } }
            }.start()
        }
    }
    private var asking = false

    private fun hush() { ringId = 0; (getSystemService(NOTIFICATION_SERVICE) as NotificationManager).cancel(3) }

    private fun ringing(c: JSONObject) {
        if (MainActivity.front != null || c.optInt("id") == ringId) return
        ringId = c.optInt("id")
        val open = Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("ring", true)
        if (rise(open)) return
        val n = builder(CH_RING).setContentTitle("${c.optString("name")} đang gọi").setContentText("Chạm vào đây để nghe máy").setAutoCancel(true)
            .setCategory(Notification.CATEGORY_CALL).setContentIntent(pending(open, 3)).setFullScreenIntent(pending(open, 3), true).build()
        n.flags = n.flags or Notification.FLAG_INSISTENT // chuông lặp tới khi chạm vào hoặc bên kia thôi gọi
        (getSystemService(NOTIFICATION_SERVICE) as NotificationManager).notify(3, n)
    }

    private fun pending(i: Intent, id: Int) = PendingIntent.getActivity(this, id, i, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    @Suppress("DEPRECATION")
    private fun builder(ch: String): Notification.Builder {
        val b = if (Build.VERSION.SDK_INT >= 26) {
            val nm = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
            nm.createNotificationChannel(NotificationChannel(CH_WAIT, "Mai đang chờ gọi", NotificationManager.IMPORTANCE_LOW))
            nm.createNotificationChannel(NotificationChannel(CH_CALL, "Mai trả lời", NotificationManager.IMPORTANCE_HIGH))
            nm.createNotificationChannel(NotificationChannel(CH_RING, "Người nhà gọi tới", NotificationManager.IMPORTANCE_HIGH).apply {
                setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE), AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE).build())
                enableVibration(true); vibrationPattern = longArrayOf(0, 600, 300, 600)
            })
            Notification.Builder(this, ch)
        } else Notification.Builder(this).setPriority(if (ch != CH_WAIT) Notification.PRIORITY_HIGH else Notification.PRIORITY_LOW)
        return b.setSmallIcon(R.drawable.ic_mai).setColor(0xFF00702F.toInt())
    }

    private fun note() = builder(CH_WAIT).setContentTitle("Mai đang chờ gọi").setContentText("Gọi “Mai ơi” để nói chuyện. Máy chỉ nghe câu này, không gửi tiếng đi đâu.")
        .setOngoing(true).setContentIntent(pending(Intent(this, MainActivity::class.java), 1)).build()

    companion object {
        private const val CH_WAIT = "wait"
        private const val CH_CALL = "call"
        private const val CH_RING = "ring"
        private const val RING_MS = 8_000L
        private const val RING_SAVE_MS = 16_000L // màn tắt, chạy pin: hỏi thưa hơn cho đỡ tốn, chuông bên gọi kéo dài 45 giây nên vẫn kịp
        private var self: EarService? = null
        /** Trang (hoặc đồng hồ) muốn máy chờ câu gọi; lúc Mai nói hoặc đang nghe câu hỏi thì tắt. */
        @Volatile var wanted = false
            private set

        fun micOk(ctx: Context) = ctx.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

        /** Chỉ gọi lúc app đang ở trước mặt: Android không cho bật dịch vụ micro từ nền. */
        fun want(ctx: Context, on: Boolean) {
            wanted = on
            val s = self
            if (s != null) s.apply()
            else if (on && MainActivity.front != null && micOk(ctx) && Ear.available(ctx) && Prefs(ctx).key.isNotEmpty()) runCatching {
                val i = Intent(ctx, EarService::class.java)
                if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
            }
        }

        fun refresh() { self?.apply() }
        /** App vừa lui ra sau: dịch vụ đang chạy thì chờ câu gọi tiếp, chưa chạy thì thôi (không được bật từ nền). */
        fun background() { if (self != null) { wanted = true; self?.apply() } }
        /** Đổi độ nhạy: nghe lại từ đầu với mức mới. */
        fun retune() { self?.let { it.ear.stop(); it.apply() } }
        fun quit(ctx: Context) { wanted = false; ctx.stopService(Intent(ctx, EarService::class.java)) }
    }
}
