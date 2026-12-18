package com.ah.delta

import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * Android platform AES-256-GCM bridge for the embedded Python backend.
 * The Python and desktop implementations share the same nonce/ciphertext/tag
 * envelope and associated-data contract.
 */
object DeltaCryptoBridge {
    @JvmStatic
    fun encrypt(key: ByteArray, nonce: ByteArray, plaintext: ByteArray, aad: ByteArray): ByteArray {
        require(key.size == 32) { "AES-256 requires a 32-byte key." }
        require(nonce.size == 12) { "AES-GCM requires a 12-byte nonce." }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(
            Cipher.ENCRYPT_MODE,
            SecretKeySpec(key, "AES"),
            GCMParameterSpec(128, nonce)
        )
        cipher.updateAAD(aad)
        return cipher.doFinal(plaintext)
    }

    @JvmStatic
    fun decrypt(key: ByteArray, nonce: ByteArray, ciphertext: ByteArray, aad: ByteArray): ByteArray {
        require(key.size == 32) { "AES-256 requires a 32-byte key." }
        require(nonce.size == 12) { "AES-GCM requires a 12-byte nonce." }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(
            Cipher.DECRYPT_MODE,
            SecretKeySpec(key, "AES"),
            GCMParameterSpec(128, nonce)
        )
        cipher.updateAAD(aad)
        return cipher.doFinal(ciphertext)
    }
}
