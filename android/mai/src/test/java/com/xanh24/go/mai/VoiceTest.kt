package com.xanh24.go.mai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.sin

class VoiceTest {
    /** Số đối chiếu lấy từ kaldi-native-fbank (thư viện gốc) trên cùng một tín hiệu: lệch là mô hình nhận sai giọng mà không báo lỗi. */
    @Test fun featuresMatchKaldi() {
        var s = 12345L
        val x = ShortArray(8000) { i ->
            s = (s * 1103515245L + 12345L) and 0x7fffffffL
            ((8000 * sin(2 * Math.PI * 200 * i / 16000) + 3000 * sin(2 * Math.PI * 1800 * i / 16000)).toInt() + ((s shr 16) % 401).toInt() - 200).toShort()
        }
        val f = Fbank.features(x)
        assertEquals(48, f.size)
        for ((a, b, v) in listOf(Triple(0, 0, -8.992), Triple(0, 7, 1.133), Triple(0, 30, -7.268), Triple(0, 55, -3.924), Triple(0, 79, -2.631), Triple(20, 7, 1.138),
            Triple(20, 30, -9.259), Triple(20, 55, -5.517), Triple(20, 79, -3.065), Triple(47, 30, -7.634), Triple(47, 55, -4.895), Triple(47, 79, -2.145)))
            assertEquals("khung $a dải $b", v, f[a][b].toDouble(), 0.01)
    }

    @Test fun shortSpeechRepeatsAndLongSpeechIsSpread() {
        val one = Fbank.windows(120)
        assertEquals(1, one.size); assertEquals(300, one[0].size); assertEquals(119, one[0].max()); assertEquals(0, one[0][120])
        val many = Fbank.windows(1000)
        assertEquals(3, many.size); assertEquals(0, many[0][0]); assertEquals(999, many[2].last())
        assertEquals(2, Fbank.windows(301).size)
    }

    @Test fun trimDropsSilenceAtBothEnds() {
        val x = ShortArray(16000 * 3) { if (it in 16000 until 32000) (6000 * sin(it / 9.0)).toInt().toShort() else 10 }
        assertEquals(16000, Voice.trim(x).size)
        assertEquals(0, Voice.trim(ShortArray(100)).size)
    }

    @Test fun thresholdIsLooserForShortSpeech() { assertTrue(Voice.threshold(0.8) < Voice.threshold(1.2) && Voice.threshold(2.0) < Voice.threshold(4.0)) }
}
