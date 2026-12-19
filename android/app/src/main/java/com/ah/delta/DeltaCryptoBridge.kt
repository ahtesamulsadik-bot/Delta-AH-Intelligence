package com.ah.delta

import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec
import org.bouncycastle.crypto.generators.Argon2BytesGenerator
import org.bouncycastle.crypto.params.Argon2Parameters

/**
 * Android platform AES-256-GCM bridge for the embedded Python backend.
 * The Python and desktop implementations share the same nonce/ciphertext/tag
 * envelope and associated-data contract.
 */
object DeltaCryptoBridge {
    /** Argon2id v1.3 KDF used by portable backups when Python cryptography is unavailable. */
    @JvmStatic
    fun deriveArgon2idKey(
        password: ByteArray,
        salt: ByteArray,
        keyLength: Int,
        iterations: Int,
        memoryKiB: Int,
        parallelism: Int
    ): ByteArray {
        require(password.isNotEmpty()) { "Argon2id password cannot be empty." }
        require(salt.size >= 8) { "Argon2id salt must contain at least 8 bytes." }
        require(keyLength in 16..64) { "Argon2id key length is invalid." }
        require(iterations in 1..10) { "Argon2id iteration count is invalid." }
        require(memoryKiB >= 8 * parallelism && memoryKiB <= 262144) {
            "Argon2id memory cost is invalid."
        }
        require(parallelism in 1..8) { "Argon2id parallelism is invalid." }

        val parameters = Argon2Parameters.Builder(Argon2Parameters.ARGON2_id)
            .withVersion(Argon2Parameters.ARGON2_VERSION_13)
            .withIterations(iterations)
            .withMemoryAsKB(memoryKiB)
            .withParallelism(parallelism)
            .withSalt(salt)
            .build()
        val generator = Argon2BytesGenerator()
        generator.init(parameters)
        return ByteArray(keyLength).also { output ->
            generator.generateBytes(password, output)
        }
    }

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
