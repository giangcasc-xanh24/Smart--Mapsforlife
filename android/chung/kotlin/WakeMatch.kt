package com.xanh24.go.chung

/**
 * Quyết định "đã gọi Mai ơi chưa" từ chữ mà bộ nghe trên máy trả ra. Tách riêng, không dính Android, để kiểm tra được bằng máy tính.
 *
 * Mô hình tiếng Việt nhỏ hay nghe "mai ơi" thành "mà ơi", "mày ơi", "máy ơi", nên các cách nghe đó đều tính là gọi. Bù lại, tiếng gọi phải đứng
 * đầu câu (sau một khoảng lặng), hoặc nghe đúng y "mai ơi" ở cuối câu đang nói; và phải đứng yên qua vài lần nghe liên tiếp (0,1 giây một lần).
 * Nhờ vậy nói chuyện bình thường, tivi đang nói thì ít khi bị thưa nhầm. DECOYS là các câu na ná để bộ nghe có chỗ khác mà chọn.
 */
class WakeMatch(sens: Int = 3) {
    private val s = sens.coerceIn(1, 5) - 1
    private var run = 0

    fun partial(text: String): Boolean {
        run = if (called(text)) run + 1 else 0
        return run >= STEADY[s]
    }

    fun final(text: String, conf: Double): Boolean {
        run = 0
        return called(text) && conf >= SURE[s]
    }

    companion object {
        private val STEADY = intArrayOf(9, 6, 4, 3, 2)
        private val SURE = doubleArrayOf(0.95, 0.85, 0.7, 0.6, 0.5)
        val CALLS = listOf("mai ơi", "mà ơi", "mày ơi", "máy ơi", "mài ơi", "may ơi")
        val DECOYS = listOf("ai ơi", "mẹ ơi", "bà ơi", "ông ơi", "con ơi", "em ơi", "anh ơi", "trời ơi", "bố ơi", "cháu ơi", "chị ơi", "bạn ơi", "ơi",
            "ngày mai", "sáng mai", "hoa mai", "mai", "mai anh ấy", "mai tôi về", "mai mốt", "may quá", "thời sự", "tại sao", "hai ơi", "hôm nay",
            "mới", "có", "không", "là", "của", "này")
        /** Tiếng đệm hay đứng trước lời gọi: "Này, Mai ơi". */
        private val LEAD = setOf("này", "nay", "ngày", "mẹ", "ơi", "ờ", "à")

        fun called(text: String): Boolean {
            val w = text.lowercase().replace("[unk]", " ").split(' ').filter { it.isNotEmpty() }
            if (w.size < 2) return false
            return w.take(2).joinToString(" ") in CALLS || (w.size == 3 && w[0] in LEAD && w.drop(1).joinToString(" ") in CALLS) || w.takeLast(2).joinToString(" ") == CALLS[0]
        }
    }
}
