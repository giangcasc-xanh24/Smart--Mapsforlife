package com.xanh24.go.mai

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.telephony.TelephonyManager

/** Gọi điện bằng SIM của máy. */
object Phone {
    fun can(ctx: Context): Boolean = ctx.packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY) &&
        (ctx.getSystemService(Context.TELEPHONY_SERVICE) as? TelephonyManager)?.simState == TelephonyManager.SIM_STATE_READY

    /** Gọi thẳng khi được phép. Số khẩn cấp thì Android bắt mở bàn phím gọi sẵn số, người dùng bấm thêm nút gọi. */
    fun call(a: Activity, num: String) {
        val n = num.filter { it.isDigit() || it == '+' }
        if (n.length !in 3..15) return
        val uri = Uri.parse("tel:$n")
        val tm = a.getSystemService(Context.TELEPHONY_SERVICE) as? TelephonyManager
        val sos = Build.VERSION.SDK_INT >= 29 && runCatching { tm?.isEmergencyNumber(n) }.getOrNull() == true
        val direct = !sos && a.checkSelfPermission(Manifest.permission.CALL_PHONE) == PackageManager.PERMISSION_GRANTED
        if (direct && runCatching { a.startActivity(Intent(Intent.ACTION_CALL, uri)) }.isSuccess) return
        runCatching { a.startActivity(Intent(Intent.ACTION_DIAL, uri)) }
    }
}
