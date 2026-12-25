package com.xanh24.go.app

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.math.BigInteger
import java.security.AlgorithmParameters
import java.security.KeyFactory
import java.security.KeyPairGenerator
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec
import java.security.spec.ECParameterSpec
import java.security.spec.ECPrivateKeySpec
import java.util.Base64

class PushTest {
    private fun u(s: String) = Base64.getUrlDecoder().decode(s)

    /** Ví dụ trong RFC 8291, mục 5. */
    @Test fun rfc8291() {
        val spec = AlgorithmParameters.getInstance("EC").run { init(ECGenParameterSpec("secp256r1")); getParameterSpec(ECParameterSpec::class.java) }
        val mine = KeyFactory.getInstance("EC").generatePrivate(ECPrivateKeySpec(BigInteger(1, u("q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94")), spec))
        val pub = u("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4")
        val raw = u("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
        assertEquals("When I grow up, I want to be a watermelon", String(WebPush.open(raw, mine, pub, u("BTBZMqHH6r4Tts7J_aSIgg"))))
        raw[raw.size - 1] = (raw[raw.size - 1] + 1).toByte()
        assertTrue(runCatching { WebPush.open(raw, mine, pub, u("BTBZMqHH6r4Tts7J_aSIgg")) }.isFailure)
    }

    @Test fun pointIsAlways65Bytes() {
        val g = KeyPairGenerator.getInstance("EC").apply { initialize(ECGenParameterSpec("secp256r1")) }
        repeat(600) {
            val k = g.generateKeyPair().public as ECPublicKey
            val p = WebPush.point(k)
            assertEquals(65, p.size)
            assertEquals(k.w.affineX, BigInteger(1, p.copyOfRange(1, 33))); assertEquals(k.w.affineY, BigInteger(1, p.copyOfRange(33, 65)))
        }
        assertArrayEquals(byteArrayOf(4), byteArrayOf(WebPush.point(g.generateKeyPair().public as ECPublicKey)[0]))
    }

    @Test fun token() {
        assertEquals("abc-_1:APA91b", Push.tokenOf("0:x24:abc-_1:APA91b"))
        assertNull(Push.tokenOf("0:x24"))
        assertNull(Push.tokenOf("0:x24:a/../b"))
    }
}
