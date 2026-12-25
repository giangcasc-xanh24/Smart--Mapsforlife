package com.xanh24.go.mai

import com.xanh24.go.chung.Quiet
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class QuietTest {
    @Test fun quietRoomSkips() { val q = Quiet(); repeat(600) { assertFalse(q.heard(40.0 + it % 5)) } }

    @Test fun softCallIsHeardThenSkipsAgain() {
        val q = Quiet(); repeat(100) { q.heard(40.0) }
        assertTrue(q.heard(150.0))
        assertEquals(14, (0 until 100).count { q.heard(40.0) })
    }

    @Test fun callOverSteadyNoiseIsHeard() {
        val q = Quiet(); repeat(3000) { q.heard(if (it % 7 == 0) 500.0 else 620.0) }
        assertTrue(q.heard(1800.0))
    }
}
