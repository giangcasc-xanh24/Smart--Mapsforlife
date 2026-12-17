package com.xanh24.go.kiosk

import android.app.Activity
import android.app.KeyguardManager
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.WindowManager

/**
 * Màn trong suốt dùng để BẬT lại màn hình khi đến giờ bật theo lịch.
 *
 * Trên OP-01 (MediaTek MTK9679, Android 14) sau khi tắt màn bằng lockNow(), wakelock ACQUIRE_CAUSES_WAKEUP không làm
 * sáng màn lại (17/12: app ghi "màn bật lại" lúc 09:00 nhưng màn vẫn tối). Cách Android khuyên dùng là mở một Activity
 * có turnScreenOn + showWhenLocked: hệ thống tự bật màn khi Activity này hiện lên. Mở xong thì quay về MainActivity.
 */
class WakeActivity : Activity() {
    @Suppress("DEPRECATION")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= 27) {
            setShowWhenLocked(true)
            setTurnScreenOn(true)
        }
        window.addFlags(
            WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON or
                WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD or WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
        )
        if (Build.VERSION.SDK_INT >= 26) {
            runCatching { (getSystemService(Context.KEYGUARD_SERVICE) as KeyguardManager).requestDismissKeyguard(this, null) }
        }
        Handler(Looper.getMainLooper()).postDelayed({
            runCatching { startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)) }
            finish()
            overridePendingTransition(0, 0)
        }, 1500)
    }
}
