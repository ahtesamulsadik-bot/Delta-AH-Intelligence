package com.ah.delta

/**
 * Minimal in-process llama.cpp bridge. Model files are app-managed local files;
 * no HTTP endpoint, API key, or external Termux process is involved.
 */
class NativeModelStateException(message: String) : IllegalStateException(message)
class NativePromptEvaluationException(message: String) : IllegalStateException(message)
class NativeSamplerInitializationException(message: String) : IllegalStateException(message)

class NativeLlama {
    companion object {
        init {
            System.loadLibrary("delta_native")
        }
    }

    private external fun nativeLoad(path: String): Boolean
    private external fun nativeGenerate(prompt: String, maxTokens: Int): String
    private external fun nativeCountTokens(prompt: String): Int
    private external fun nativeUnload()
    private external fun nativeLastError(): String

    @Volatile
    private var loaded = false

    @Synchronized
    fun load(modelPath: String): Boolean {
        loaded = false
        loaded = nativeLoad(modelPath)
        return loaded
    }

    @Synchronized
    fun isLoaded(): Boolean = loaded

    @Synchronized
    fun countTokens(prompt: String): Int {
        if (!loaded) throw NativeModelStateException("Native model is not marked loaded.")
        return nativeCountTokens(prompt)
    }

    @Synchronized
    fun generate(prompt: String, maxTokens: Int = 96): String {
        if (!loaded) throw NativeModelStateException("Native model is not marked loaded.")
        return nativeGenerate(prompt, maxTokens.coerceIn(1, 64))
    }

    @Synchronized
    fun lastError(): String = nativeLastError()

    @Synchronized
    fun unload() {
        if (loaded) nativeUnload()
        loaded = false
    }
}
