package com.xanh24.go.kiosk

import android.app.PendingIntent
import android.content.BroadcastReceiver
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
import javax.net.ssl.HttpsURLConnection

/**
 * Tự cập nhật hằng ngày từ kho bản phát hành riêng tư (xanh24.com/download, có khoá).
 * 1. Hỏi máy chủ (yêu cầu có ký) có bản mới hơn cho kênh của màn này không.
 * 2. Tải qua link sống 10 phút, kiểm SHA-256 khớp máy chủ báo.
 * 3. Kiểm chứng chỉ ký của APK mới trùng chứng chỉ của app đang chạy.
 * 4. Cài bằng PackageInstaller: im lặng nếu app là Device Owner, nếu không Android hỏi xác nhận trên màn.
 */
class Updater(private val ctx: Context, private val prefs: Prefs, private val api: Api, private val log: (String, String, String) -> Unit) {

    fun checkAndInstall(): String {
        val uid = prefs.deviceUid ?: return "chưa ghép nối"
        val res = api.postSigned("/api/device/v1/update", JSONObject().put("version_code", BuildConfig.VERSION_CODE).put("app", BuildConfig.APP_ID), uid)
        if (!res.ok) return "máy chủ trả ${res.status}"
        val j = res.json
        if (!j.optBoolean("available")) return "đang ở bản mới nhất (${BuildConfig.VERSION_NAME})"
        val vc = j.optLong("version_code")
        if (vc <= BuildConfig.VERSION_CODE) return "bản trên máy chủ không mới hơn"
        val sha = j.optString("sha256").lowercase()
        val url = j.optString("url")
        if (sha.length != 64 || url.isEmpty()) return "thông tin bản cập nhật không đủ"

        val file = File(ctx.cacheDir, "update.apk")
        download(api.absolute(url), file)
        val got = sha256(file)
        if (got != sha) {
            file.delete()
            log("security", "update.bad_hash", "SHA-256 không khớp ($got)")
            return "tệp tải về không khớp mã băm, đã huỷ"
        }
        if (!sameSigner(file)) {
            file.delete()
            log("security", "update.bad_signer", "Chứng chỉ ký APK khác app đang chạy")
            return "chứng chỉ ký không khớp, đã huỷ"
        }
        val dpm = ctx.getSystemService(Context.DEVICE_POLICY_SERVICE) as android.app.admin.DevicePolicyManager
        if (!dpm.isDeviceOwnerApp(ctx.packageName) && Build.VERSION.SDK_INT >= 26 && !ctx.packageManager.canRequestPackageInstalls()) {
            // Chưa được phép "cài app từ nguồn này": Android sẽ lặng lẽ không hiện hộp thoại cài. Mở thẳng trang cấp quyền.
            log("warn", "update.need_permission", "Chưa bật 'Cho phép cài từ nguồn này' cho app, mở trang cài đặt")
            runCatching {
                ctx.startActivity(Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, android.net.Uri.parse("package:" + ctx.packageName))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
            return "cần bật 'Cho phép cài từ nguồn này' rồi kiểm tra cập nhật lại"
        }
        install(file)
        log("info", "update.install", "Cài bản ${j.optString("version_name")} ($vc)")
        return "đang cài bản ${j.optString("version_name")}"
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

/** Nhận kết quả cài đặt. Nếu Android cần người xác nhận (chưa là Device Owner), mở hộp thoại cài. */
class UpdateReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val confirm = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                confirm?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                val r = if (confirm != null) runCatching { context.startActivity(confirm) } else Result.failure(IllegalStateException("không có hộp thoại"))
                KioskService.logLater(context, if (r.isSuccess) "info" else "error", "update.confirm",
                    if (r.isSuccess) "Đang chờ bấm Cài đặt trên màn" else "Không mở được hộp thoại cài: ${r.exceptionOrNull()?.javaClass?.simpleName}")
            }
            PackageInstaller.STATUS_SUCCESS -> Unit // MY_PACKAGE_REPLACED sẽ mở lại app
            PackageInstaller.STATUS_FAILURE_ABORTED -> KioskService.logLater(context, "warn", "update.aborted", "Người dùng bấm Huỷ hoặc hộp thoại cài bị đóng")
            else -> KioskService.logLater(context, "error", "update.failed", intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: "")
        }
    }
}
