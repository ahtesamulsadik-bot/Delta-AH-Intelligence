package com.ah.delta

/**
 * Minimal in-process llama.cpp bridge. Model files are app-managed local files;
 * no HTTP endpoint, API key, or external Termux process is involved.
 */
class NativeLlama {
    companion object {
        init {
            System.loadLibrary("delta_native")
        }
    }

    private external fun nativeLoad(path: String): Boolean
    private external fun nativeGenerate(prompt: String, maxTokens: Int): String
    private external fun nativeUnload()

    @Synchronized
    fun load(modelPath: String): Boolean = nativeLoad(modelPath)

    @Synchronized
    fun generate(prompt: String, maxTokens: Int = 96): String =
        nativeGenerate(prompt, maxTokens.coerceIn(1, 128))

    @Synchronized
    fun unload() = nativeUnload()
}
