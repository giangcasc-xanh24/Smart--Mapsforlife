package com.xanh24.go.chung

import android.app.Activity
import android.app.SearchManager
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.MediaStore
import android.widget.Toast

/**
 * Nhờ app Zing MP3 trên máy tìm và phát nhạc, bằng lệnh chuẩn "phát nhạc theo lời tìm" của Android. Zing MP3 không có cổng kết nối công khai,
 * nên Xanh24 không lấy nhạc của Zing: app Zing tự phát, tắt màn hình vẫn nghe được là nhờ app đó.
 */
object Zing {
    private const val APP = "com.zing.mp3"
    private const val WEB = "https://zingmp3.vn/"

    /** Thử lần lượt: phát đúng bài trong app Zing, mở app Zing (đã chép sẵn tên bài), trang web của Zing. */
    fun open(a: Activity, query: String): Boolean {
        val q = query.trim().take(80)
        if (q.isNotEmpty() && go(a, Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH).setPackage(APP)
                .putExtra(SearchManager.QUERY, q).putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/*"))) return true
        val home = a.packageManager.getLaunchIntentForPackage(APP)
        if (home != null && go(a, home)) {
            if (q.isNotEmpty()) runCatching {
                (a.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("Tên bài", q))
                Toast.makeText(a, "Đã chép “$q”. Bạn dán vào ô tìm của Zing MP3 nhé", Toast.LENGTH_LONG).show()
            }
            return true
        }
        val u = if (q.isEmpty()) WEB else WEB + "tim-kiem/tat-ca?q=" + Uri.encode(q)
        return go(a, Intent(Intent.ACTION_VIEW, Uri.parse(u)).addCategory(Intent.CATEGORY_BROWSABLE))
    }

    private fun go(a: Activity, i: Intent) = runCatching { a.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); true }.getOrDefault(false)
}
