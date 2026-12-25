#include <jni.h>
#include <android/log.h>
#include <llama.h>
#include <algorithm>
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

void release_locked() {
    if (g_context) { llama_free(g_context); g_context = nullptr; }
    if (g_model) { llama_model_free(g_model); g_model = nullptr; }
    g_vocab = nullptr;
}

std::string from_jstring(JNIEnv * env, jstring value) {
    if (!value) return {};
    const char * chars = env->GetStringUTFChars(value, nullptr);
    if (!chars) return {};
    std::string result(chars);
    env->ReleaseStringUTFChars(value, chars);
    return result;
}

bool eval_tokens(const std::vector<llama_token> & tokens, int32_t start_position = 0) {
    if (!g_context || tokens.empty()) return false;
    const int32_t batch_limit = static_cast<int32_t>(llama_n_batch(g_context));
    for (size_t offset = 0; offset < tokens.size();) {
        const int32_t count = static_cast<int32_t>(
            std::min(tokens.size() - offset, static_cast<size_t>(batch_limit)));
        llama_batch batch = llama_batch_init(count, 0, 1);
        if (!batch.token || !batch.pos || !batch.n_seq_id || !batch.seq_id || !batch.logits) {
            llama_batch_free(batch);
            return false;
        }
        for (int32_t i = 0; i < count; ++i) {
            const int32_t index = i;
            batch.token[index] = tokens[offset + i];
            batch.pos[index] = static_cast<llama_pos>(start_position + offset + i);
            batch.n_seq_id[index] = 1;
            batch.seq_id[index][0] = 0;
            batch.logits[index] = (i == count - 1) ? 1 : 0;
        }
        const int32_t status = llama_decode(g_context, batch);
        llama_batch_free(batch);
        if (status != 0) return false;
        offset += static_cast<size_t>(count);
    }
    return true;
}
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_ah_delta_NativeLlama_nativeLoad(JNIEnv * env, jobject, jstring path) {
    const std::string model_path = from_jstring(env, path);
    if (model_path.empty()) return JNI_FALSE;
    std::lock_guard<std::mutex> lock(g_mutex);
    release_locked();
    llama_backend_init();
    llama_model_params model_params = llama_model_default_params();
    model_params.n_gpu_layers = 0;
    g_model = llama_model_load_from_file(model_path.c_str(), model_params);
    if (!g_model) { LOGE("Model load failed"); return JNI_FALSE; }
    llama_context_params context_params = llama_context_default_params();
    context_params.n_ctx = 512;
    context_params.n_batch = 64;
    context_params.n_ubatch = 32;
    context_params.n_threads = 2;
    context_params.n_threads_batch = 2;
    context_params.offload_kqv = false;
    g_context = llama_init_from_model(g_model, context_params);
    if (!g_context) {
        LOGE("Context creation failed");
        release_locked();
        return JNI_FALSE;
    }
    g_vocab = llama_model_get_vocab(g_model);
    return JNI_TRUE;
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_ah_delta_NativeLlama_nativeGenerate(JNIEnv * env, jobject, jstring prompt_value, jint max_tokens) {
    const std::string prompt = from_jstring(env, prompt_value);
    if (prompt.empty()) return env->NewStringUTF("");
    std::lock_guard<std::mutex> lock(g_mutex);
    if (!g_model || !g_context || !g_vocab) return env->NewStringUTF("");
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
        return env->NewStringUTF("");
    }
    tokens.resize(static_cast<size_t>(token_count));
    if (!eval_tokens(tokens)) return env->NewStringUTF("");

    llama_sampler_chain_params sampler_params = llama_sampler_chain_default_params();
    llama_sampler * sampler = llama_sampler_chain_init(sampler_params);
    llama_sampler_chain_add(sampler, llama_sampler_init_greedy());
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
        llama_token next = token;
        if (!eval_tokens(std::vector<llama_token>{next}, position)) break;
        ++position;
    }
    llama_sampler_free(sampler);
    return env->NewStringUTF(output.c_str());
}

extern "C" JNIEXPORT void JNICALL
Java_com_ah_delta_NativeLlama_nativeUnload(JNIEnv *, jobject) {
    std::lock_guard<std::mutex> lock(g_mutex);
    release_locked();
}

JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *, void *) { return JNI_VERSION_1_6; }
