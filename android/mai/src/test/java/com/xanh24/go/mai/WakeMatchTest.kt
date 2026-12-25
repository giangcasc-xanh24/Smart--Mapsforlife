package com.xanh24.go.mai

import com.xanh24.go.chung.WakeMatch
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WakeMatchTest {
    /** Số lần nghe liên tiếp cho đến khi thưa. */
    private fun steps(sens: Int): Int { val m = WakeMatch(sens); var n = 1; while (!m.partial("mai ơi")) n++; return n }

    @Test fun moreSensitiveAnswersSooner() = assertEquals(listOf(9, 6, 4, 3, 2), (1..5).map { steps(it) })

    @Test fun brokenRunStartsOver() {
        val m = WakeMatch(3)
        repeat(3) { assertFalse(m.partial("mai ơi")) }
        assertFalse(m.partial("[unk]")); assertFalse(m.partial("mai ơi"))
    }

    @Test fun callOpensTheSentence() {
        for (t in listOf("mai ơi", "Mà ơi", "máy ơi hôm nay", "này mai ơi", "ngày mà ơi", "[unk] mai ơi")) assertTrue(t, WakeMatch.called(t))
        assertTrue("đúng y ở cuối câu", WakeMatch.called("có không là mai ơi"))
    }

    @Test fun ordinaryTalkIsNotACall() {
        for (t in listOf("", "mai", "ai ơi", "mẹ ơi", "ngày mai", "hoa mai", "trời ơi", "hôm nay có mà ơi là", "bà ơi mày ơi có", "mai anh ấy")) assertFalse(t, WakeMatch.called(t))
    }

    @Test fun finalNeedsConfidence() {
        assertTrue(WakeMatch(3).final("mai ơi", 0.8)); assertFalse(WakeMatch(3).final("mai ơi", 0.5)); assertFalse(WakeMatch(1).final("mai ơi", 0.9))
    }
}
