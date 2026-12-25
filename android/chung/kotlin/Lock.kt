package com.xanh24.go.chung

import android.app.Activity
import android.app.AlertDialog
import android.app.admin.DeviceAdminReceiver
import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Build
import android.widget.Toast

/**
 * "Mai ơi, tắt màn hình": khoá máy thật như bấm nút nguồn. Android chỉ cho app khoá máy khi người dùng bật quyền Quản trị thiết bị (một lần);
 * app chỉ dùng đúng quyền force-lock. Khoá bằng cách này thì lần mở khoá kế tiếp máy hỏi PIN hoặc hình vẽ thay cho vân tay, nên phải nói trước.
 */
class Lock(private val a: Activity, private val who: Class<out DeviceAdminReceiver>) {
    private var asking = false

    fun ok() = ok(a, who)

    fun now() { if (!now(a, who)) ask() }

    private fun ask() {
        if (asking || a.isFinishing) return
        asking = true
        val why = "Lần này máy cần bạn cho phép Mai tắt màn hình. Mai chỉ dùng quyền này để khoá máy khi bạn bảo.\n\nSau khi Mai tắt màn hình, lần mở khoá kế tiếp máy sẽ hỏi mã PIN hoặc hình vẽ thay cho vân tay (nếu máy có đặt khoá)."
        AlertDialog.Builder(a).setTitle("Cho Mai tắt màn hình?")
            .setMessage(why + if (Build.VERSION.SDK_INT >= 35) "\n\nNếu máy báo mục này bị hạn chế: vào Cài đặt, Ứng dụng, chọn Xanh24 Go!, chạm dấu ba chấm, chọn cho phép chế độ cài đặt bị hạn chế, rồi bảo Mai lần nữa." else "")
            .setPositiveButton("Tiếp tục") { _, _ ->
                val i = Intent(DevicePolicyManager.ACTION_ADD_DEVICE_ADMIN).putExtra(DevicePolicyManager.EXTRA_DEVICE_ADMIN, ComponentName(a, who))
                    .putExtra(DevicePolicyManager.EXTRA_ADD_EXPLANATION, "Để Mai khoá máy, tắt màn hình khi bạn bảo “tắt màn hình”.")
                runCatching { a.stopLockTask() } // máy đang ghim màn hình thì không mở được Cài đặt; về lại app sẽ ghim tiếp
                @Suppress("DEPRECATION") if (runCatching { a.startActivityForResult(i, CODE) }.isFailure) refused()
            }
            .setNegativeButton("Để sau") { _, _ -> refused() }.setOnCancelListener { refused() }.show()
    }

    /** Người dùng vừa trả lời màn hình xin quyền của Android. Trả về false nếu không phải việc này. */
    fun answered(code: Int): Boolean {
        if (code != CODE) return false
        if (ok()) { asking = false; now(a, who) } else refused()
        return true
    }

    private fun refused() {
        asking = false
        Toast.makeText(a, "Chưa có quyền nên Mai chưa tắt được màn hình. Bạn bấm nút nguồn giúp Mai nhé", Toast.LENGTH_LONG).show()
    }

    companion object {
        const val CODE = 7024
        private fun dpm(c: Context) = c.getSystemService(Context.DEVICE_POLICY_SERVICE) as? DevicePolicyManager
        fun ok(c: Context, who: Class<out DeviceAdminReceiver>) = runCatching { dpm(c)?.isAdminActive(ComponentName(c, who)) == true }.getOrDefault(false)
        /** Khoá ngay. Trả về false nếu chưa có quyền hoặc máy không cho. */
        fun now(c: Context, who: Class<out DeviceAdminReceiver>) = ok(c, who) && runCatching { dpm(c)!!.lockNow() }.isSuccess
    }
}
