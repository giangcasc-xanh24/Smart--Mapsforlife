package com.xanh24.go.app

import android.Manifest
import android.app.KeyguardManager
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
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import android.util.Log
import com.xanh24.go.chung.Ear

/**
 * Chờ "Mai ơi" cả khi app đã cất hoặc màn hình đã tắt. Mở app là tự bật (MainActivity.earAuto), người dùng tắt thì thôi; đang bật thì luôn có thông báo "Mai đang chờ gọi" kèm nút Tắt.
 * Tiếng gọi được nhận ra ngay trên máy (chung/kotlin/Ear.kt), không ghi lại, không gửi đi. Trang web đang dùng micro hoặc Mai đang nói thì nhường.
 */
class EarService : Service() {
    private lateinit var ear: Ear
    private val ui = Handler(Looper.getMainLooper())
    private var lock: PowerManager.WakeLock? = null
    private var waking = false // vừa nghe gọi, đang đưa Mai lên: chờ trang mở micro
    private val again = Runnable { waking = false; apply() }
    private val power = object : BroadcastReceiver() { override fun onReceive(c: Context, i: Intent) = apply() }

    override fun onCreate() {
        super.onCreate()
        ear = Ear(this, { EarPack.ready(this) }) { ui.post { if (self === this) woke() } }
        self = this
        registerReceiver(power, IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_ON); addAction(Intent.ACTION_SCREEN_OFF)
            addAction(Intent.ACTION_POWER_CONNECTED); addAction(Intent.ACTION_POWER_DISCONNECTED)
        })
        lock = pm().newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "xanh24:ear").apply { setReferenceCounted(false) }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == OFF) { set(this, false); MainActivity.live?.earSay(); return START_NOT_STICKY }
        try {
            if (Build.VERSION.SDK_INT >= 30) startForeground(NOTE, note(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE) else startForeground(NOTE, note())
        } catch (e: Exception) { Log.w("Xanh24", "ear: $e"); stopSelf(); return START_NOT_STICKY } // Android không cho mở micro từ nền: đợi lần mở app tới
        apply()
        return START_NOT_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        self = null
        runCatching { unregisterReceiver(power) }
        ui.removeCallbacksAndMessages(null)
        ear.stop()
        lock?.release()
        super.onDestroy()
    }

    private fun pm() = getSystemService(POWER_SERVICE) as PowerManager
    private fun notes() = getSystemService(NOTIFICATION_SERVICE) as NotificationManager

    private fun apply() {
        val screen = pm().isInteractive
        val plug = (registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))?.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) ?: 0) != 0
        ear.saving = !screen && !plug // phòng yên thì bộ nhận tiếng nghỉ cho đỡ tốn pin
        // Android 9 trở xuống chỉ cho một app giữ micro: đang dùng app khác thì nhường
        val go = !busy && !waking && (Build.VERSION.SDK_INT >= 29 || !screen || MainActivity.front)
        if (go) ear.start() else ear.stop()
        if (go && !screen) lock?.acquire() else lock?.release()
    }

    private fun woke() {
        waking = true
        ui.removeCallbacks(again); ui.postDelayed(again, 15_000)
        val locked = (getSystemService(KEYGUARD_SERVICE) as KeyguardManager).isKeyguardLocked
        val main = MainActivity.live
        if (!locked && MainActivity.front && main != null) return main.wake()
        lock?.acquire(20_000)
        lit()
        val open = Intent(this, if (locked) LockActivity::class.java else MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("wake", true)
        if ((Build.VERSION.SDK_INT < 29 || Settings.canDrawOverlays(this)) && runCatching { startActivity(open) }.isSuccess) return
        // Chưa được phép tự hiện lên: màn đang khoá thì Android tự mở, đang dùng app khác thì hiện thông báo nổi để chạm
        if (!locked) prefs(this).edit().putBoolean("overWant", true).apply() // lần mở app sau hỏi quyền tự hiện lên, một lần
        val go = pending(open, 6)
        notes().notify(CALL, builder(CH_CALL, NotificationManager.IMPORTANCE_HIGH).setContentTitle("Mai nghe đây").setContentText("Chạm vào đây rồi nói với Mai nhé")
            .setAutoCancel(true).setCategory(Notification.CATEGORY_CALL).setContentIntent(go).setFullScreenIntent(go, true).build())
        ui.postDelayed({ notes().cancel(CALL) }, 15_000)
    }

    @Suppress("DEPRECATION")
    private fun lit() { runCatching { pm().newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP, "xanh24:lit").acquire(6_000) } }

    private fun pending(i: Intent, id: Int) = PendingIntent.getActivity(this, id, i, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    @Suppress("DEPRECATION")
    private fun builder(ch: String, level: Int): Notification.Builder {
        val b = if (Build.VERSION.SDK_INT >= 26) {
            notes().createNotificationChannel(NotificationChannel(ch, if (ch == CH_WAIT) "Mai đang chờ gọi" else "Mai trả lời tiếng gọi", level))
            Notification.Builder(this, ch)
        } else Notification.Builder(this).setPriority(if (ch == CH_CALL) Notification.PRIORITY_HIGH else Notification.PRIORITY_LOW)
        return b.setSmallIcon(R.drawable.ic_mai).setColor(0xFF00702F.toInt())
    }

    @Suppress("DEPRECATION")
    private fun note(): Notification {
        val off = PendingIntent.getService(this, 5, Intent(this, EarService::class.java).setAction(OFF), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        return builder(CH_WAIT, NotificationManager.IMPORTANCE_LOW).setContentTitle("Mai đang chờ gọi").setContentText("Gọi “Mai ơi” để hỏi. Máy chỉ chờ câu này, không ghi lại, không gửi đi.")
            .setOngoing(true).setContentIntent(pending(Intent(this, MainActivity::class.java), 5)).addAction(Notification.Action.Builder(0, "Tắt nghe", off).build()).build()
    }

    companion object {
        private const val NOTE = 5
        private const val CALL = 6
        private const val CH_WAIT = "nghe"
        private const val CH_CALL = "goi"
        private const val OFF = "tat"
        @Volatile private var self: EarService? = null

        /** Trang đang dùng micro, hoặc Mai đang nói, đang trả lời. */
        var busy = false
            set(v) {
                if (field == v) return
                field = v
                self?.let { s -> if (v) { s.waking = false; s.ui.removeCallbacks(s.again) }; s.apply() }
            }

        private fun prefs(c: Context) = c.getSharedPreferences("go", Context.MODE_PRIVATE)
        fun on(c: Context) = prefs(c).getBoolean("ear", false)
        fun chosen(c: Context) = prefs(c).contains("ear")
        fun running() = self != null
        fun micOk(c: Context) = c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

        fun set(c: Context, on: Boolean) {
            prefs(c).edit().putBoolean("ear", on).apply()
            if (on) start(c) else c.stopService(Intent(c, EarService::class.java))
        }

        /** Chỉ gọi lúc app đang ở trước mặt: Android không cho bật dịch vụ micro từ nền. */
        fun start(c: Context) {
            if (self != null || !on(c) || !micOk(c) || EarPack.ready(c) == null) return
            runCatching { Intent(c, EarService::class.java).let { if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(it) else c.startService(it) } }
        }

        /** App ra trước hoặc lui sau. */
        fun refresh() { self?.apply() }
    }
}

/** Bật máy hoặc app vừa tự cập nhật: đặt lại giờ cập nhật, giờ xem pin, và nếu người dùng đang bật "Mai ơi" thì mở app một lát để tai nghe chạy lại rồi tự lui. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        if (i.action != Intent.ACTION_BOOT_COMPLETED && i.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        Charge.watch(c)
        UpdateJob.plan(c)
        if (!EarService.on(c) || !EarService.micOk(c)) return
        if (Build.VERSION.SDK_INT < 29 || Settings.canDrawOverlays(c)) runCatching { c.startActivity(Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("back", true)) }
        val wait = goAsync()
        Handler(Looper.getMainLooper()).postDelayed({
            if (!EarService.running()) Charge.note(c, 7, "Mai chưa nghe được “Mai ơi”", "Máy vừa khởi động hoặc app vừa cập nhật. Chạm vào đây một lần để Mai nghe lại.")
            wait.finish()
        }, 8_000)
    }
}
