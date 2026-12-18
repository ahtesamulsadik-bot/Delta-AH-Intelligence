package com.ah.delta

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import java.util.Locale

internal class DeltaVoiceController(
    context: Context,
    private val onResult: (String) -> Unit,
    private val onStatus: (String) -> Unit
) {
    private val app = context.applicationContext
    private var recognizer: SpeechRecognizer? = null
    private var tts: TextToSpeech? = null
    private var ready = false
    private var destroyed = false

    init {
        tts = TextToSpeech(app) {
            if (destroyed) return@TextToSpeech
            ready = it == TextToSpeech.SUCCESS
            onStatus(if (ready) "Voice output ready" else "Voice output unavailable")
        }
    }

    private fun stopListening() {
        val old = recognizer
        recognizer = null
        try { old?.cancel() } catch (_: Exception) {}
        try { old?.destroy() } catch (_: Exception) {}
    }

    fun listen(language: String) {
        if (destroyed) return
        stopSpeaking()

        if (!SpeechRecognizer.isRecognitionAvailable(app)) {
            onStatus("Speech recognition unavailable")
            return
        }

        try {
            val engine = SpeechRecognizer.createSpeechRecognizer(app)
            recognizer = engine

            engine.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) {
                    if (recognizer === engine) onStatus("Listening")
                }
                override fun onBeginningOfSpeech() {
                    if (recognizer === engine) onStatus("Listening")
                }
                override fun onRmsChanged(value: Float) {}
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {
                    if (recognizer === engine) onStatus("Processing")
                }
                override fun onError(error: Int) {
                    if (recognizer === engine) {
                        recognizer = null
                        engine.destroy()
                        onStatus("Voice input stopped")
                    }
                }
                override fun onResults(results: Bundle?) {
                    if (recognizer !== engine) return
                    recognizer = null
                    engine.destroy()
                    val text = results?.getStringArrayList(
                        SpeechRecognizer.RESULTS_RECOGNITION
                    )?.firstOrNull().orEmpty()
                    if (text.isNotBlank()) onResult(text)
                    onStatus(if (text.isBlank()) "No speech detected" else "Speech captured")
                }
                override fun onPartialResults(results: Bundle?) {}
                override fun onEvent(type: Int, params: Bundle?) {}
            })

            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(
                    RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                    RecognizerIntent.LANGUAGE_MODEL_FREE_FORM
                )
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, language)
            }
            engine.startListening(intent)
        } catch (_: Exception) {
            stopListening()
            onStatus("Voice input unavailable")
        }
    }

    fun speak(text: String, language: String) {
        if (destroyed || !ready || text.isBlank()) return

        // Speaking interrupts any active microphone recognition.
        stopListening()

        val locale = when (language) {
            "bn-BD" -> Locale.forLanguageTag("bn-BD")
            "en-US" -> Locale.US
            else -> Locale.US
        }

        val result = tts?.setLanguage(locale)
        if (result == TextToSpeech.LANG_MISSING_DATA ||
            result == TextToSpeech.LANG_NOT_SUPPORTED) {
            onStatus("Selected voice language unsupported")
            return
        }

        tts?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "delta-response")
    }

    // STOP interrupts both input and output.
    fun stopSpeaking() {
        try { tts?.stop() } catch (_: Exception) {}
        stopListening()
    }

    fun destroy() {
        if (destroyed) return
        destroyed = true
        stopListening()
        ready = false
        try { tts?.stop() } catch (_: Exception) {}
        try { tts?.shutdown() } catch (_: Exception) {}
        tts = null
    }
}
