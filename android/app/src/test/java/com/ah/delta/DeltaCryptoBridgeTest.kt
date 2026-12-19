package com.ah.delta

import org.junit.Assert.assertEquals
import org.junit.Test

class DeltaCryptoBridgeTest {
    @Test
    fun argon2idV13MatchesKnownCrossPlatformVector() {
        val actual = DeltaCryptoBridge.deriveArgon2idKey(
            "delta-android-argon2-self-test".toByteArray(Charsets.UTF_8),
            "delta-argon2-test".toByteArray(Charsets.UTF_8),
            32,
            2,
            1024,
            1
        ).joinToString("") { (it.toInt() and 0xff).toString(16).padStart(2, '0') }

        assertEquals(
            "a8a4388a44adccb81987340392f2d02c43f647acef3e81bdee3ef98cd93d7383",
            actual
        )
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsUnsafeArgon2Parameters() {
        DeltaCryptoBridge.deriveArgon2idKey(
            byteArrayOf(1),
            "delta-argon2-test".toByteArray(Charsets.UTF_8),
            32,
            3,
            65536,
            0
        )
    }
}
