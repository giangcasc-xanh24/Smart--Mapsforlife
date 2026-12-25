package com.xanh24.go.mai

import android.app.admin.DeviceAdminReceiver
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Bật máy hoặc vừa cập nhật xong. Máy riêng cho Mai thì mở Mai ngay; điện thoại thường chỉ hẹn lại việc cập nhật. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        UpdateJob.plan(context)
        if (Prefs(context).dedicated) runCatching { context.startActivity(Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
    }
}

class AdminReceiver : DeviceAdminReceiver()
