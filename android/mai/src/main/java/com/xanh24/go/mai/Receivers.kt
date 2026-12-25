package com.xanh24.go.mai

import android.app.admin.DeviceAdminReceiver
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.provider.Settings

/** Bật máy hoặc vừa cập nhật xong. Máy riêng cho Mai thì mở Mai ngay; điện thoại thường đã được phép tự hiện lên thì Mai mở ra một lát để bật lại
 * tai nghe rồi tự lui (Android không cho mở micro từ nền). */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        UpdateJob.plan(context)
        val p = Prefs(context)
        val open = Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (p.dedicated) runCatching { context.startActivity(open) }
        else if (p.always && p.key.isNotEmpty() && EarService.micOk(context) && (Build.VERSION.SDK_INT < 29 || Settings.canDrawOverlays(context)))
            runCatching { context.startActivity(open.putExtra("back", true)) }
    }
}

class AdminReceiver : DeviceAdminReceiver()
