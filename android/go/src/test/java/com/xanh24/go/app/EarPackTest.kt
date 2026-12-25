package com.xanh24.go.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.nio.file.Files
import java.security.MessageDigest
import java.util.zip.GZIPInputStream

/** App tải đúng các tệp đang nằm ở web/vendor/mai-nghe: đổi mô hình trên web mà quên đổi mã băm trong app thì báo ngay ở đây. */
class EarPackTest {
    private val web = File("../../web/vendor/mai-nghe")

    @Test fun modelMatchesAndUnpacks() {
        val all = ByteArrayOutputStream().also { o -> (0..4).forEach { o.write(File(web, "vi.$it.bin").readBytes()) } }.toByteArray()
        assertEquals(EarPack.SHA, MessageDigest.getInstance("SHA-256").digest(all).joinToString("") { "%02x".format(it) })
        val out = Files.createTempDirectory("nghe").toFile()
        try {
            EarPack.untar(GZIPInputStream(ByteArrayInputStream(all)), out)
            for (f in listOf("am/final.mdl", "graph/HCLr.fst", "graph/Gr.fst", "graph/phones/word_boundary.int", "ivector/final.ie", "conf/model.conf")) assertTrue(f, File(out, f).length() > 0)
        } finally { out.deleteRecursively() }
    }

    @Test(expected = SecurityException::class) fun refusesPathsOutside() {
        val h = ByteArray(1024)
        "a/../../ngoai.txt".toByteArray().copyInto(h); "00000000000".toByteArray().copyInto(h, 124); h[156] = '0'.code.toByte()
        val out = Files.createTempDirectory("nghe").toFile()
        try { EarPack.untar(ByteArrayInputStream(h), out) } finally { out.deleteRecursively() }
    }
}
