package com.xanh24.go.app

import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageInstaller
import android.content.pm.PackageManager
import android.media.AudioManager
import android.net.ConnectivityManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.Calendar
import javax.net.ssl.HttpsURLConnection

/** Bản mới trên xanh24.com/tien-ich: tải, kiểm SHA-256 và chứng chỉ ký rồi mới cài. Android 12 trở lên tự cài lúc 3 giờ sáng (UpdateJob); máy cũ hơn thì người dùng bấm Cập nhật. */
class Updater(private val ctx: Context) {
    class Release(val name: String, val sha: String, val url: String)

    /** Bản mới hơn bản đang chạy, không có thì null. Gọi ở luồng phụ. */
    fun find(): Release? {
        val c = URL("${BuildConfig.SERVER_URL}/api/public/tien-ich/ban-moi?app=xanh24-go&vc=${BuildConfig.VERSION_CODE}").openConnection() as HttpURLConnection
        try {
            c.connectTimeout = 10000
            c.readTimeout = 15000
            if (c.responseCode != 200) return null
            val u = JSONObject(c.inputStream.bufferedReader().use { it.readText() }).optJSONObject("update") ?: return null
            val sha = u.optString("sha256").lowercase()
            val url = u.optString("url")
            if (u.optLong("version_code") <= BuildConfig.VERSION_CODE || sha.length != 64 || url.isEmpty()) return null
            return Release(u.optString("version_name"), sha, if (url.startsWith("/")) BuildConfig.SERVER_URL + url else url)
        } finally {
            c.disconnect()
        }
    }

    /** Tải và mở hộp thoại cài của Android. Lỗi thì ném IOException kèm câu báo cho người dùng. */
    fun install(r: Release) {
        val file = File(ctx.cacheDir, "update.apk")
        try {
            download(r.url, file)
            if (sha256(file) != r.sha) throw IOException("Tệp tải về bị lỗi, bạn thử lại nhé")
            if (!sameSigner(file)) throw IOException("Tệp tải về không đúng của Xanh24, đã huỷ")
            install(file)
        } finally {
            file.delete()
        }
    }

    private fun download(u: String, out: File) {
        val url = URL(u)
        if (url.protocol != "https") throw IOException("Chỉ tải qua HTTPS")
        val c = url.openConnection() as HttpURLConnection
        if (c !is HttpsURLConnection) throw IOException("Chỉ tải qua HTTPS")
        try {
            c.connectTimeout = 20000
            c.readTimeout = 60000
            c.instanceFollowRedirects = true
            if (c.responseCode != 200) throw IOException("Tải thất bại: ${c.responseCode}")
            var total = 0L
            c.inputStream.use { input ->
                out.outputStream().use { o ->
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        val n = input.read(buf)
                        if (n < 0) break
                        total += n
                        if (total > 200L * 1024 * 1024) throw IOException("Tệp quá lớn")
                        o.write(buf, 0, n)
                    }
                }
            }
        } finally {
            c.disconnect()
        }
    }

    private fun sha256(f: File): String {
        val md = MessageDigest.getInstance("SHA-256")
        f.inputStream().use { s ->
            val buf = ByteArray(64 * 1024)
            while (true) {
                val n = s.read(buf)
                if (n < 0) break
                md.update(buf, 0, n)
            }
        }
        return md.digest().joinToString("") { "%02x".format(it) }
    }

    @Suppress("DEPRECATION")
    private fun signers(info: PackageInfo?): Set<String> {
        if (info == null) return emptySet()
        val sigs = if (Build.VERSION.SDK_INT >= 28) info.signingInfo?.apkContentsSigners else info.signatures
        return sigs?.map { s -> MessageDigest.getInstance("SHA-256").digest(s.toByteArray()).joinToString("") { "%02x".format(it) } }?.toSet()
            ?: emptySet()
    }

    @Suppress("DEPRECATION")
    private fun sameSigner(apk: File): Boolean {
        val pm = ctx.packageManager
        val flag = if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES else PackageManager.GET_SIGNATURES
        val mine = signers(pm.getPackageInfo(ctx.packageName, flag))
        val theirs = signers(pm.getPackageArchiveInfo(apk.absolutePath, flag))
        val pkgOk = pm.getPackageArchiveInfo(apk.absolutePath, 0)?.packageName == ctx.packageName
        return pkgOk && mine.isNotEmpty() && mine == theirs
    }

    private fun install(apk: File) {
        val installer = ctx.packageManager.packageInstaller
        installer.mySessions.forEach { runCatching { installer.abandonSession(it.sessionId) } } // lần trước dở dang thì bỏ, khỏi chiếm chỗ
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        params.setAppPackageName(ctx.packageName)
        if (Build.VERSION.SDK_INT >= 31) params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        val id = installer.createSession(params)
        installer.openSession(id).use { s ->
            apk.inputStream().use { input ->
                s.openWrite("app.apk", 0, apk.length()).use { o ->
                    input.copyTo(o, 64 * 1024)
                    s.fsync(o)
                }
            }
            val flags = if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE else PendingIntent.FLAG_UPDATE_CURRENT
            val pi = PendingIntent.getBroadcast(ctx, id, Intent(ctx, UpdateReceiver::class.java), flags)
            s.commit(pi.intentSender)
        }
    }
}

/** Android vẫn đòi người xác nhận: app đang ở trước mặt thì mở hộp thoại cài, đang chạy ngầm thì để lại một thông báo, không bật gì lên giữa đêm. */
class UpdateReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE) != PackageInstaller.STATUS_PENDING_USER_ACTION) return
        @Suppress("DEPRECATION")
        val confirm = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT) ?: return
        confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (MainActivity.front) { runCatching { context.startActivity(confirm) }; return }
        Charge.note(context, 8, "Có bản Xanh24 Go! mới", "Máy này cần bạn chạm vào đây để cài.",
            PendingIntent.getActivity(context, 8, confirm, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
    }
}

/**
 * Tự cập nhật mỗi ngày lúc 3 giờ sáng, không hỏi (Giang 26/12/2026). Android hẹn giờ không chính xác từng phút: máy ngủ sâu thì trễ, máy tắt nguồn thì làm
 * sau khi bật lại, lúc màn hình tắt. Cần Android 12 trở lên và người dùng đã bật "Cho phép từ nguồn này" một lần (MainActivity.checkUpdate).
 */
class UpdateJob : JobService() {
    override fun onStartJob(p: JobParameters): Boolean {
        Thread {
            val again = runCatching { run() }.getOrDefault(true)
            Handler(Looper.getMainLooper()).post { jobFinished(p, false); schedule(this, if (again) 3600_000L else tillThree()) }
        }.start()
        return true
    }

    override fun onStopJob(p: JobParameters) = true

    /** Trả về true nếu cần thử lại sau một giờ. */
    private fun run(): Boolean {
        if (!silent(this)) return false
        val calling = (getSystemService(AUDIO_SERVICE) as AudioManager).mode != AudioManager.MODE_NORMAL
        val night = Calendar.getInstance().get(Calendar.HOUR_OF_DAY) in 3..4
        if (MainActivity.front || EarService.busy || calling || (!night && (getSystemService(POWER_SERVICE) as PowerManager).isInteractive)) return true
        val prefs = getSharedPreferences("go", MODE_PRIVATE)
        // Đang dùng dữ liệu di động: chờ Wi-Fi, quá 3 ngày mới tải
        val since = prefs.getLong("upAt", 0).let { if (it == 0L) System.currentTimeMillis().also { t -> prefs.edit().putLong("upAt", t).apply() } else it }
        if ((getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager).isActiveNetworkMetered && System.currentTimeMillis() - since < 3 * 86_400_000L) return false
        val u = Updater(applicationContext)
        val r = u.find()
        prefs.edit().putLong("upAt", System.currentTimeMillis()).apply()
        if (r != null) u.install(r)
        return false
    }

    companion object {
        private const val JOB = 25

        fun silent(c: Context) = Build.VERSION.SDK_INT >= 31 && c.packageManager.canRequestPackageInstalls()

        fun plan(c: Context) {
            if ((c.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler).allPendingJobs.none { it.id == JOB }) schedule(c, tillThree())
        }

        private fun schedule(c: Context, wait: Long) {
            runCatching {
                (c.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler).schedule(JobInfo.Builder(JOB, ComponentName(c, UpdateJob::class.java))
                    .setMinimumLatency(wait).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build())
            }
        }

        private fun tillThree(): Long {
            val now = Calendar.getInstance()
            val at = (now.clone() as Calendar).apply { set(Calendar.HOUR_OF_DAY, 3); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0) }
            if (at.timeInMillis - now.timeInMillis < 60_000L) at.add(Calendar.DAY_OF_MONTH, 1)
            return at.timeInMillis - now.timeInMillis
        }
    }
}
