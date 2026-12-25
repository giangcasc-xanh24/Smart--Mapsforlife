package com.xanh24.go.mai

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
import android.os.Build
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.Calendar
import javax.net.ssl.HttpsURLConnection

/**
 * Tự cập nhật từ kho bản phát hành riêng tư (xanh24.com/download), như app kiosk: tải qua link sống 10 phút, kiểm SHA-256 và chứng chỉ ký, rồi cài.
 * Device Owner, hoặc Android 12 trở lên khi app đã tự cài một lần: cài im lặng. Còn lại Android hỏi xác nhận trên màn.
 */
class Updater(private val ctx: Context) {
    private val prefs = Prefs(ctx)

    /** ask: con cháu đang bấm "Kiểm tra bản mới" nên được mở trang cấp quyền; chạy ngầm thì không làm phiền ông bà. */
    fun check(ask: Boolean): String {
        if (prefs.key.isEmpty()) return "Máy chưa gắn với tài khoản nào"
        val j = Net.json("/api/public/mai-app/hello", JSONObject().put("key", prefs.key).put("v", BuildConfig.VERSION_NAME).put("vc", BuildConfig.VERSION_CODE), readMs = 20_000)
        prefs.updateAt = System.currentTimeMillis()
        val u = j.optJSONObject("update") ?: return "Máy đang ở bản mới nhất (${BuildConfig.VERSION_NAME})"
        if (MainActivity.inCall) return "Đang có cuộc gọi, để lát nữa cập nhật"
        val sha = u.optString("sha256").lowercase()
        val url = u.optString("url")
        if (u.optLong("version_code") <= BuildConfig.VERSION_CODE || sha.length != 64 || url.isEmpty()) return "Máy đang ở bản mới nhất (${BuildConfig.VERSION_NAME})"
        val dpm = ctx.getSystemService(Context.DEVICE_POLICY_SERVICE) as android.app.admin.DevicePolicyManager
        if (!dpm.isDeviceOwnerApp(ctx.packageName) && Build.VERSION.SDK_INT >= 26 && !ctx.packageManager.canRequestPackageInstalls()) {
            if (ask) runCatching {
                ctx.startActivity(Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, android.net.Uri.parse("package:" + ctx.packageName))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
            return "Có bản ${u.optString("version_name")}. Bật “Cho phép từ nguồn này” rồi kiểm tra lại nhé"
        }
        val file = File(ctx.cacheDir, "update.apk")
        try {
            download(if (url.startsWith("/")) BuildConfig.SERVER_URL + url else url, file)
            if (sha256(file) != sha) return "Tệp tải về bị lỗi, đã huỷ"
            if (!sameSigner(file)) return "Tệp tải về không đúng của Xanh24, đã huỷ"
            install(file)
        } finally {
            file.delete()
        }
        return "Đang cài bản ${u.optString("version_name")}"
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

/** Android cần người xác nhận: mở hộp thoại cài (chỉ hiện được khi app đang ở trước mặt). */
class UpdateReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE) != PackageInstaller.STATUS_PENDING_USER_ACTION) return
        @Suppress("DEPRECATION")
        val confirm = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT) ?: return
        runCatching { context.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
    }
}

/** Chạy ngầm vài giờ một lần, chỉ cập nhật lúc 1 đến 5 giờ sáng để không cắt ngang lúc ông bà đang nói chuyện; quá 3 ngày chưa kiểm tra được thì làm luôn. */
class UpdateJob : JobService() {
    override fun onStartJob(p: JobParameters): Boolean {
        val h = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
        if (h !in 1..4 && System.currentTimeMillis() - Prefs(this).updateAt < 3 * 86_400_000L) return false
        Thread {
            runCatching { Updater(this).check(false) }
            jobFinished(p, false)
        }.start()
        return true
    }

    override fun onStopJob(p: JobParameters) = false

    companion object {
        fun plan(ctx: Context) {
            val js = ctx.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler
            if (js.allPendingJobs.any { it.id == 24 }) return
            js.schedule(JobInfo.Builder(24, ComponentName(ctx, UpdateJob::class.java)).setPeriodic(3 * 3600_000L)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build())
        }
    }
}
