# Symphony model candidate record

**Decision state:** Candidate only — not yet accepted as the production default.  
**Target:** Symphony i68, Android 9 / ARM32 / 1.5 GB reported RAM.

## Candidate A — Qwen3-0.6B GGUF Q4_0

- Repository: `ggml-org/Qwen3-0.6B-GGUF`
- File: `Qwen3-0.6B-Q4_0.gguf`
- Pinned repository revision: `a41486f827d17edd055fe6b3b0ba3f8d427c0519`
- Immutable download URL: `https://huggingface.co/ggml-org/Qwen3-0.6B-GGUF/resolve/a41486f827d17edd055fe6b3b0ba3f8d427c0519/Qwen3-0.6B-Q4_0.gguf`
- Published size: 429 MB
- Published SHA-256: `da2572f16c06133561ce56accaa822216f2391ef4d37fba427801cd6736417d4`
- License displayed by the model repository: Apache-2.0
- Format: GGUF, Q4_0
- Model family: Qwen3-0.6B

The repository file page exposes the exact file size and SHA-256. The repository commit is pinned in the URL to avoid following a moving `main` branch. Keep the checksum as the activation gate; do not trust the file name or HTTP response alone.

## Why it is the first candidate

- It is substantially smaller than the previous Qwen3-30B-A3B artifact and is a realistic first local-runtime candidate for constrained storage.
- Qwen3 is the preferred multilingual family to evaluate for Bengali, Banglish and English.
- The 429 MB file size does **not** imply 429 MB peak RAM. Runtime memory includes model tensors, context/KV cache, compute buffers, Python/app overhead and Android services.

## Acceptance remains blocked on actual-device evidence

Do not mark this model as selected or auto-activate it until Symphony tests record:

1. Download completion and SHA-256 verification.
2. Successful ARM32 model load without process termination.
3. Peak memory and available-memory margin.
4. First-token latency and sustained tokens/second.
5. At least 20 consecutive turns without crash or growing memory use.
6. Useful responses in Bangla, Banglish and English.
7. Background/foreground recovery and safe unload/reload.

If Q4_0 does not fit or is unstable, compare a smaller, separately checksum-verified fallback. Do not silently substitute another artifact under the same model name.
