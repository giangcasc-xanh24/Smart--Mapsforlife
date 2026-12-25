package com.xanh24.go.chung

/**
 * Lúc máy tắt màn hình: phòng đang yên thì không chạy bộ nhận tiếng cho đỡ tốn pin, có tiếng động mới chạy. Không dính Android, để kiểm tra được.
 * Mức nền tự theo phòng: hạ xuống ngay khi yên hơn, nhích lên từ từ khi ồn kéo dài. Mỗi lần gọi là 0,1 giây tiếng.
 */
class Quiet {
    private var floor = 0.0
    private var hold = 0

    /** Đoạn này có đáng nghe không. Hết tiếng động vẫn nghe thêm HOLD nhịp để bộ nhận tiếng chốt được câu. */
    fun heard(level: Double): Boolean {
        floor = if (floor == 0.0 || level < floor) level.coerceAtLeast(1.0) else floor * RISE
        if (level > maxOf(floor * OVER, LEAST)) hold = HOLD else if (hold > 0) hold--
        return hold > 0
    }

    companion object {
        private const val RISE = 1.01
        private const val OVER = 1.6
        private const val LEAST = 25.0
        private const val HOLD = 15
        /** Số nhịp giữ lại từ trước lúc có tiếng, để không mất đầu chữ "Mai". */
        const val PRE = 6

        fun level(b: ShortArray, n: Int): Double {
            var s = 0.0
            for (i in 0 until n) s += b[i].toDouble() * b[i]
            return if (n == 0) 0.0 else Math.sqrt(s / n)
        }
    }
}
