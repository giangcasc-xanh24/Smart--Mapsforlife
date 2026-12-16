package com.xanh24.go.kiosk

import android.app.admin.DeviceAdminReceiver
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Bật máy hoặc vừa cập nhật xong: chạy dịch vụ nền và mở lại màn hình kiosk. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        KioskService.start(context)
        runCatching { Power.apply(context) } // khởi động trong giờ ngủ: tắt màn lại, hẹn chuông giờ bật
        if (intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            KioskService.logLater(context, "info", "update.done", "Đã cập nhật lên ${BuildConfig.VERSION_NAME}")
        }
        val i = Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        runCatching { context.startActivity(i) }
    }
}

/** Đầu mối quản trị thiết bị (Device Owner): khoá màn, cập nhật im lặng. */
class AdminReceiver : DeviceAdminReceiver()
