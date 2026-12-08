package com.xanh24.go.kiosk

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.PrivateKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec

/**
 * Danh tính màn hình: cặp khoá EC P-256 sinh trong Android Keystore.
 * Khoá bí mật không bao giờ rời khỏi phần cứng bảo mật của máy; máy chủ chỉ giữ khoá công khai.
 */
object DeviceKeys {
    private const val ALIAS = "x24go_device"
    private const val STORE = "AndroidKeyStore"

    private fun ks(): KeyStore = KeyStore.getInstance(STORE).apply { load(null) }

    fun ensure() {
        if (ks().containsAlias(ALIAS)) return
        val gen = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, STORE)
        gen.initialize(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_SIGN)
                .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
                .setDigests(KeyProperties.DIGEST_SHA256)
                .build()
        )
        gen.generateKeyPair()
    }

    /** Khoá công khai dạng SubjectPublicKeyInfo DER, base64 (đúng định dạng máy chủ chờ). */
    fun publicKeyB64(): String {
        ensure()
        val cert = ks().getCertificate(ALIAS)
        return Base64.encodeToString(cert.publicKey.encoded, Base64.NO_WRAP)
    }

    fun sign(data: ByteArray): String {
        ensure()
        val key = ks().getKey(ALIAS, null) as PrivateKey
        val s = Signature.getInstance("SHA256withECDSA")
        s.initSign(key)
        s.update(data)
        return Base64.encodeToString(s.sign(), Base64.NO_WRAP)
    }

    /** Xoá khoá khi bị thu hồi hoặc huỷ ghép: lần ghép sau dùng khoá hoàn toàn mới. */
    fun destroy() {
        runCatching { ks().deleteEntry(ALIAS) }
    }
}
