#include <jni.h>
#include <android/log.h>
#include <llama.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdint>
#include <mutex>
#include <string>
#include <vector>

#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "DeltaNative", __VA_ARGS__)

namespace {
std::mutex g_mutex;
llama_model * g_model = nullptr;
llama_context * g_context = nullptr;
const llama_vocab * g_vocab = nullptr;
std::string g_last_error = "No native error.";

void release_locked() {
    if (g_context) { llama_free(g_context); g_context = nullptr; }
    if (g_model) { llama_model_free(g_model); g_model = nullptr; }
    g_vocab = nullptr;
}

void throw_java(JNIEnv * env, const char * class_name, const char * message) {
    jclass type = env->FindClass(class_name);
    if (type) env->ThrowNew(type, message);
}

void append_utf8(std::string & out, uint32_t cp) {
    if (cp <= 0x7f) {
        out.push_back(static_cast<char>(cp));
    } else if (cp <= 0x7ff) {
        out.push_back(static_cast<char>(0xc0 | (cp >> 6)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3f)));
    } else if (cp <= 0xffff) {
        out.push_back(static_cast<char>(0xe0 | (cp >> 12)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3f)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3f)));
    } else {
        out.push_back(static_cast<char>(0xf0 | (cp >> 18)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3f)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3f)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3f)));
    }
}

// JNI's GetStringUTFChars uses modified UTF-8. Convert UTF-16 explicitly so
// supplementary characters and ordinary UTF-8 tokenizers receive standard UTF-8.
std::string from_jstring(JNIEnv * env, jstring value) {
    if (!value) return {};
    const jsize length = env->GetStringLength(value);
    const jchar * chars = env->GetStringChars(value, nullptr);
    if (!chars) return {};
    std::string result;
    result.reserve(static_cast<size_t>(length) * 3);
    for (jsize i = 0; i < length; ++i) {
        uint32_t cp = chars[i];
        if (cp >= 0xd800 && cp <= 0xdbff && i + 1 < length
                && chars[i + 1] >= 0xdc00 && chars[i + 1] <= 0xdfff) {
            cp = 0x10000 + ((cp - 0xd800) << 10) + (chars[++i] - 0xdc00);
        } else if (cp >= 0xd800 && cp <= 0xdfff) {
            cp = 0xfffd;
        }
        append_utf8(result, cp);
    }
    env->ReleaseStringChars(value, chars);
    return result;
}

// Decode standard UTF-8 into Java UTF-16. Invalid sequences are replaced,
// never passed to NewStringUTF as potentially invalid modified UTF-8.
jstring to_jstring(JNIEnv * env, const std::string & input) {
    std::u16string output;
    output.reserve(input.size());
    const auto * bytes = reinterpret_cast<const unsigned char *>(input.data());
    size_t i = 0;
    while (i < input.size()) {
        uint32_t cp = 0xfffd;
        const unsigned char first = bytes[i];
        size_t count = 0;
        if (first <= 0x7f) { cp = first; count = 1; }
        else if (first >= 0xc2 && first <= 0xdf) { cp = first & 0x1f; count = 2; }
        else if (first >= 0xe0 && first <= 0xef) { cp = first & 0x0f; count = 3; }
        else if (first >= 0xf0 && first <= 0xf4) { cp = first & 0x07; count = 4; }

        bool valid = count != 0 && i + count <= input.size();
        if (valid) {
            for (size_t j = 1; j < count; ++j) {
                const unsigned char next = bytes[i + j];
                if ((next & 0xc0) != 0x80) { valid = false; break; }
                cp = (cp << 6) | (next & 0x3f);
            }
            if ((count == 2 && cp < 0x80) || (count == 3 && cp < 0x800)
                    || (count == 4 && cp < 0x10000)
                    || cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff)) {
                valid = false;
            }
        }
        if (!valid) {
            cp = 0xfffd;
            ++i;
        } else {
            i += count;
        }

        if (cp <= 0xffff) {
            output.push_back(static_cast<char16_t>(cp));
        } else {
            cp -= 0x10000;
            output.push_back(static_cast<char16_t>(0xd800 + (cp >> 10)));
            output.push_back(static_cast<char16_t>(0xdc00 + (cp & 0x3ff)));
        }
    }
    return env->NewString(
        reinterpret_cast<const jchar *>(output.data()),
        static_cast<jsize>(output.size())
    );
}

bool eval_tokens(const std::vector<llama_token> & tokens, int32_t start_position = 0,
        std::string * diagnostic = nullptr) {
    if (!g_context || tokens.empty()) {
        if (diagnostic) *diagnostic = "decode unavailable: context_missing=" + std::string(g_context ? "false" : "true")
            + " token_count=" + std::to_string(tokens.size());
        return false;
    }
    const int32_t batch_limit = static_cast<int32_t>(llama_n_batch(g_context));
    if (batch_limit < 1) {
        if (diagnostic) *diagnostic = "decode unavailable: invalid_batch_limit=" + std::to_string(batch_limit);
        return false;
    }
    for (size_t offset = 0; offset < tokens.size();) {
        const int32_t count = static_cast<int32_t>(
            std::min(tokens.size() - offset, static_cast<size_t>(batch_limit)));
        llama_batch batch = llama_batch_init(count, 0, 1);
        batch.n_tokens = count;
        if (!batch.token || !batch.pos || !batch.n_seq_id || !batch.seq_id || !batch.logits) {
            llama_batch_free(batch);
            if (diagnostic) *diagnostic = "batch allocation failed: offset=" + std::to_string(offset)
                + " count=" + std::to_string(count) + " n_ctx=" + std::to_string(llama_n_ctx(g_context))
                + " n_batch=" + std::to_string(llama_n_batch(g_context));
            return false;
        }
        for (int32_t i = 0; i < count; ++i) {
            batch.token[i] = tokens[offset + i];
            batch.pos[i] = static_cast<llama_pos>(start_position + offset + i);
            batch.n_seq_id[i] = 1;
            batch.seq_id[i][0] = 0;
            batch.logits[i] = (i == count - 1) ? 1 : 0;
        }
        const int32_t status = llama_decode(g_context, batch);
        llama_batch_free(batch);
        if (status != 0) {
            LOGE("llama_decode failed: status=%d offset=%zu batch=%d n_ctx=%u n_batch=%u",
                status, offset, count, llama_n_ctx(g_context), llama_n_batch(g_context));
            g_last_error = "llama_decode status=" + std::to_string(status)
                + " offset=" + std::to_string(offset) + " batch=" + std::to_string(count)
                + " n_ctx=" + std::to_string(llama_n_ctx(g_context))
                + " n_batch=" + std::to_string(llama_n_batch(g_context));
            if (diagnostic) *diagnostic = "decode failed: status=" + std::to_string(status)
                + " offset=" + std::to_string(offset) + " count=" + std::to_string(count)
                + " n_ctx=" + std::to_string(llama_n_ctx(g_context))
                + " n_batch=" + std::to_string(llama_n_batch(g_context));
            return false;
        }
        offset += static_cast<size_t>(count);
    }
    return true;
}
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_ah_delta_NativeLlama_nativeLoad(JNIEnv * env, jobject, jstring path) {
    const std::string model_path = from_jstring(env, path);
    if (model_path.empty()) {
        throw_java(env, "java/lang/IllegalArgumentException", "Model path is empty.");
        return JNI_FALSE;
    }
    std::lock_guard<std::mutex> lock(g_mutex);
    g_last_error = "Model load started.";
    release_locked();
    llama_backend_init();
    llama_model_params model_params = llama_model_default_params();
    model_params.n_gpu_layers = 0;
    g_model = llama_model_load_from_file(model_path.c_str(), model_params);
    if (!g_model) {
        g_last_error = "llama_model_load_from_file failed; check model file, ABI and available RAM.";
        LOGE("Model load failed");
        return JNI_FALSE;
    }
    llama_context_params context_params = llama_context_default_params();
    // Symphony i68 is a low-memory ARMv7 device. Keep decode batches at one
    // token so llama.cpp never needs a multi-token activation buffer.
    context_params.n_ctx = 256;
    context_params.n_batch = 32;
    context_params.n_ubatch = 32;
    context_params.n_threads = 4;
    context_params.n_threads_batch = 4;
    context_params.offload_kqv = false;
    g_context = llama_init_from_model(g_model, context_params);
    if (!g_context) {
        g_last_error = "llama_init_from_model failed: n_ctx=256 n_batch=1 n_ubatch=1; check available RAM.";
        LOGE("Context creation failed (n_ctx=%u n_batch=%u n_ubatch=%u)",
            context_params.n_ctx, context_params.n_batch, context_params.n_ubatch);
        release_locked();
        return JNI_FALSE;
    }
    g_vocab = llama_model_get_vocab(g_model);
    g_last_error = "Native model and context loaded; inference has not yet been verified.";
    LOGE("Native context ready: n_ctx=%u n_batch=%u n_ubatch=%u threads=%d",
        llama_n_ctx(g_context), llama_n_batch(g_context), context_params.n_ubatch,
        context_params.n_threads);
    return JNI_TRUE;
}

extern "C" JNIEXPORT jint JNICALL
Java_com_ah_delta_NativeLlama_nativeCountTokens(JNIEnv * env, jobject, jstring prompt_value) {
    const std::string prompt = from_jstring(env, prompt_value);
    if (prompt.empty()) {
        throw_java(env, "java/lang/IllegalArgumentException", "Prompt is empty.");
        return -1;
    }
    std::lock_guard<std::mutex> lock(g_mutex);
    if (!g_model || !g_context || !g_vocab) {
        throw_java(env, "com/ah/delta/NativeModelStateException", "Local model is not loaded.");
        return -1;
    }
    std::vector<llama_token> tokens(4096);
    int32_t count = llama_tokenize(g_vocab, prompt.c_str(),
        static_cast<int32_t>(prompt.size()), tokens.data(),
        static_cast<int32_t>(tokens.size()), true, true);
    if (count < 0) {
        const size_t required = static_cast<size_t>(-count);
        if (required > 100000) {
            throw_java(env, "java/lang/IllegalArgumentException", "Prompt token count exceeds the safe limit.");
            return -1;
        }
        tokens.resize(required);
        count = llama_tokenize(g_vocab, prompt.c_str(),
            static_cast<int32_t>(prompt.size()), tokens.data(),
            static_cast<int32_t>(tokens.size()), true, true);
    }
    if (count <= 0) {
        throw_java(env, "java/lang/IllegalArgumentException", "Prompt tokenization failed.");
        return -1;
    }
    return count;
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_ah_delta_NativeLlama_nativeGenerate(JNIEnv * env, jobject, jstring prompt_value, jint max_tokens) {
    const std::string prompt = from_jstring(env, prompt_value);
    if (prompt.empty()) {
        throw_java(env, "java/lang/IllegalArgumentException", "Prompt is empty.");
        return nullptr;
    }
    std::lock_guard<std::mutex> lock(g_mutex);
    if (!g_model || !g_context || !g_vocab) {
        throw_java(env, "com/ah/delta/NativeModelStateException", "Native model state is unavailable during generation.");
        return nullptr;
    }
    llama_memory_clear(llama_get_memory(g_context), true);

    std::vector<llama_token> tokens(4096);
    int32_t token_count = llama_tokenize(g_vocab, prompt.c_str(),
        static_cast<int32_t>(prompt.size()), tokens.data(),
        static_cast<int32_t>(tokens.size()), true, true);
    if (token_count < 0) {
        tokens.resize(static_cast<size_t>(-token_count));
        token_count = llama_tokenize(g_vocab, prompt.c_str(),
            static_cast<int32_t>(prompt.size()), tokens.data(),
            static_cast<int32_t>(tokens.size()), true, true);
    }
    if (token_count <= 0 || token_count >= static_cast<int32_t>(llama_n_ctx(g_context))) {
        throw_java(env, "java/lang/IllegalArgumentException", "Prompt exceeds the local context limit.");
        return nullptr;
    }
    tokens.resize(static_cast<size_t>(token_count));
    std::string eval_diagnostic;
    const auto started = std::chrono::steady_clock::now();
    if (!eval_tokens(tokens, 0, &eval_diagnostic)) {
        const std::string detail = "prompt " + eval_diagnostic
            + " prompt_tokens=" + std::to_string(token_count);
        throw_java(env, "com/ah/delta/NativePromptEvaluationException", detail.c_str());
        return nullptr;
    }

    const auto prompt_done = std::chrono::steady_clock::now();

    llama_sampler_chain_params sampler_params = llama_sampler_chain_default_params();
    llama_sampler * sampler = llama_sampler_chain_init(sampler_params);
    if (!sampler) {
        throw_java(env, "com/ah/delta/NativeSamplerInitializationException", "Could not initialize local sampler.");
        return nullptr;
    }
    llama_sampler * greedy = llama_sampler_init_greedy();
    if (!greedy) {
        llama_sampler_free(sampler);
        throw_java(env, "com/ah/delta/NativeSamplerInitializationException", "Could not initialize greedy sampler.");
        return nullptr;
    }
    llama_sampler_chain_add(sampler, greedy);
    std::string output;
    std::vector<char> piece(256);
    const int32_t limit = std::max(1, std::min(static_cast<int32_t>(max_tokens), 128));
    int32_t position = token_count;
    for (int32_t i = 0; i < limit && position < static_cast<int32_t>(llama_n_ctx(g_context)); ++i) {
        const llama_token token = llama_sampler_sample(sampler, g_context, -1);
        if (llama_vocab_is_eog(g_vocab, token)) break;
        int32_t length = llama_token_to_piece(g_vocab, token, piece.data(),
            static_cast<int32_t>(piece.size()), 0, true);
        if (length < 0) {
            piece.resize(static_cast<size_t>(-length));
            length = llama_token_to_piece(g_vocab, token, piece.data(),
                static_cast<int32_t>(piece.size()), 0, true);
        }
        if (length > 0) output.append(piece.data(), static_cast<size_t>(length));
        std::string generation_diagnostic;
        if (!eval_tokens(std::vector<llama_token>{token}, position, &generation_diagnostic)) {
            llama_sampler_free(sampler);
            const std::string detail = "generation " + generation_diagnostic
                + " prompt_tokens=" + std::to_string(token_count);
            throw_java(env, "com/ah/delta/NativePromptEvaluationException", detail.c_str());
            return nullptr;
        }
        ++position;
    }
    llama_sampler_free(sampler);
    const auto finished = std::chrono::steady_clock::now();
    char stats[160];
    std::snprintf(stats, sizeof(stats), "read %d tokens: %.1fs | wrote %d tokens: %.1fs",
        static_cast<int>(token_count),
        std::chrono::duration<double>(prompt_done - started).count(),
        static_cast<int>(position - token_count),
        std::chrono::duration<double>(finished - prompt_done).count());
    g_last_error = stats;
    return to_jstring(env, output);
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_ah_delta_NativeLlama_nativeLastError(JNIEnv * env, jobject) {
    std::lock_guard<std::mutex> lock(g_mutex);
    return to_jstring(env, g_last_error);
}

extern "C" JNIEXPORT void JNICALL
Java_com_ah_delta_NativeLlama_nativeUnload(JNIEnv *, jobject) {
    std::lock_guard<std::mutex> lock(g_mutex);
    release_locked();
}

JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *, void *) { return JNI_VERSION_1_6; }
