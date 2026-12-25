package com.xanh24.go.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioAttributes
import android.media.AudioManager
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import com.xanh24.go.chung.LowBattery
import java.util.Calendar
import java.util.Locale

/**
 * Mai nhắc cắm sạc. App đang mở thì trang tự nói và nhắn trong ô chat (web/js/x24-batt.js); app đã cất hoặc đã đóng thì báo bằng thông báo và giọng của máy.
 * Khi app đóng, Android chỉ cho ngó pin khoảng 15 phút một lần, máy để yên lâu còn thưa hơn.
 */
object Charge {
    private const val NOTE = 4
    private const val JOB = 24
    private const val CH = "pin"
    private fun prefs(c: Context) = c.getSharedPreferences("pin", Context.MODE_PRIVATE)

    fun watch(c: Context) {
        val s = c.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler
        if (s.allPendingJobs.none { it.id == JOB }) runCatching { s.schedule(JobInfo.Builder(JOB, ComponentName(c, ChargeJob::class.java)).setPeriodic(15 * 60_000L).setPersisted(true).build()) }
    }

    /** Người dùng chọn chỉ nhắc bằng chữ. */
    fun voice(c: Context, on: Boolean) { prefs(c).edit().putBoolean("voice", on).apply() }

    /** Có số pin mới. Trả về mức pin nếu cần nhắc ngay, 0 nếu vừa cắm sạc sau khi đã nhắc, null nếu không có gì để nói. */
    @Synchronized
    fun check(c: Context, i: Intent?): Int? {
        i ?: return null
        val level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) * 100 / maxOf(1, i.getIntExtra(BatteryManager.EXTRA_SCALE, 100))
        if (level < 0) return null
        val plug = i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0
        val p = prefs(c)
        val low = LowBattery(p.getInt("told", LowBattery.NONE), p.getLong("at", 0))
        val hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
        val now = System.currentTimeMillis()
        val due = low.due(level, plug, hour, now)
        if (due) {
            if ((c.getSystemService(Context.AUDIO_SERVICE) as AudioManager).mode != AudioManager.MODE_NORMAL) return null // đang gọi điện: để lần báo pin sau
            low.done(level, hour, now)
        }
        val warned = p.getBoolean("warned", false)
        val back = plug && warned
        if (low.told != p.getInt("told", LowBattery.NONE) || due || back) p.edit().putInt("told", low.told).putLong("at", low.at).putBoolean("warned", if (due) true else warned && !plug).apply()
        if (back) notes(c).cancel(NOTE)
        return if (due) level else if (back) 0 else null
    }

    fun now(c: Context): Intent? = c.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))

    private fun notes(c: Context) = c.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

    /** Thông báo thường, không kêu: app cần người dùng chạm vào một lần. */
    fun note(c: Context, id: Int, title: String, text: String, open: PendingIntent? = null) {
        if (Build.VERSION.SDK_INT >= 26) notes(c).createNotificationChannel(NotificationChannel("app", "Việc của ứng dụng", NotificationManager.IMPORTANCE_LOW))
        @Suppress("DEPRECATION")
        val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(c, "app") else Notification.Builder(c)
        val go = open ?: PendingIntent.getActivity(c, id, Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        runCatching { notes(c).notify(id, b.setSmallIcon(R.drawable.ic_mai).setContentTitle(title).setContentText(text).setStyle(Notification.BigTextStyle().bigText(text)).setAutoCancel(true).setContentIntent(go).build()) }
    }

    /** App không ở trước mặt: thông báo của máy, và đọc thành tiếng khi máy không để im lặng. */
    fun tell(c: Context, level: Int, done: () -> Unit = {}) {
        val n = notes(c)
        if (Build.VERSION.SDK_INT >= 26) n.createNotificationChannel(NotificationChannel(CH, "Mai nhắc sạc pin", NotificationManager.IMPORTANCE_HIGH))
        @Suppress("DEPRECATION")
        val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(c, CH) else Notification.Builder(c).setPriority(Notification.PRIORITY_HIGH)
        val open = PendingIntent.getActivity(c, NOTE, Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        runCatching {
            n.notify(NOTE, b.setSmallIcon(R.drawable.ic_pin).setContentTitle("Mai nhắc: máy còn $level% pin").setContentText("Bạn cắm sạc để máy không tắt giữa chừng nhé")
                .setAutoCancel(true).setContentIntent(open).build())
        }
        val audio = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        if (!prefs(c).getBoolean("voice", true) || audio.ringerMode != AudioManager.RINGER_MODE_NORMAL) return done()
        speak(c.applicationContext, "Máy còn $level phần trăm pin. Bạn cắm sạc giúp Mai nhé.", done)
    }

    private fun speak(c: Context, text: String, done: () -> Unit) {
        val ui = Handler(Looper.getMainLooper())
        var tts: TextToSpeech? = null
        var over = false
        val end = Runnable { if (!over) { over = true; runCatching { tts?.shutdown() }; done() } }
        ui.postDelayed(end, 20_000)
        tts = TextToSpeech(c) { ok ->
            ui.post {
                val t = tts
                if (t == null || ok != TextToSpeech.SUCCESS || t.setLanguage(Locale("vi", "VN")) < TextToSpeech.LANG_AVAILABLE) { end.run(); return@post } // máy không có giọng Việt: chỉ hiện thông báo
                t.setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                t.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(id: String?) {}
                    override fun onDone(id: String?) { ui.post(end) }
                    @Deprecated("Deprecated in Java") override fun onError(id: String?) { ui.post(end) }
                })
                if (t.speak(text, TextToSpeech.QUEUE_FLUSH, null, "pin") != TextToSpeech.SUCCESS) end.run()
            }
        }
    }
}

/** App đã đóng: máy đánh thức phần này theo định kỳ để ngó pin rồi ngủ lại ngay. */
class ChargeJob : JobService() {
    override fun onStartJob(p: JobParameters): Boolean {
        if (MainActivity.front) return false // app đang ở trước mặt: MainActivity tự lo
        val level = Charge.check(this, Charge.now(this)) ?: return false
        if (level == 0) return false
        Charge.tell(this, level) { jobFinished(p, false) }
        return true
    }
    override fun onStopJob(p: JobParameters) = false
}
