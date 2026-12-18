# Model Feasibility Assessment
Version: 0.1
Date: 2026-12-15

## Candidate
Qwen3-30B-A3B

Official sources:
- https://huggingface.co/Qwen/Qwen3-30B-A3B
- https://huggingface.co/Qwen/Qwen3-30B-A3B-GGUF

## Verified model information
- Architecture: Mixture of Experts (MoE)
- Total parameters: approximately 30.5 billion
- Active parameters: approximately 3.3 billion
- Total experts: 128
- Activated experts: 8
- Native context length: 32,768 tokens
- Extended context: up to 131,072 tokens with YaRN
- Listed license: Apache-2.0

## Important interpretation
Active parameters do not represent the total model storage requirement.
The complete model weights are still required by the runtime, subject to its
supported offloading and quantization methods.

## Device assessment

### Samsung Galaxy A10
Known device constraints:
- Android 11
- 2 GB RAM
- ARM 32-bit userspace context

Decision:
Do not plan to run the full 30B model directly on this phone.
Use it as a client and investigate a small local fallback model separately.

### PC
A PC runtime is possible only after checking:
- CPU architecture
- Available RAM
- GPU model and VRAM
- Storage capacity
- Supported inference backend
- Model quantization and context settings

No PC hardware specification has been approved yet.

### Kaggle
Kaggle free GPU notebooks are a temporary compute option.
GPU availability and weekly quotas are limited and may change.

Do not assume:
- permanent GPU access
- 24/7 runtime
- persistent notebook storage
- guaranteed inference availability
- production API uptime

## Pending experiments
1. Verify exact model artifact and quantization.
2. Verify runtime support for Qwen3 MoE.
3. Check model file size and checksum.
4. Measure RAM and VRAM usage.
5. Test prompt and response quality in Bangla and Banglish.
6. Measure inference speed.
7. Test context limits.
8. Test recovery after runtime interruption.

## Current verdict
Candidate accepted for investigation.
Production runtime approval: PENDING.
Android full-model inference: NOT FEASIBLE ON CURRENT PHONE.
Kaggle production hosting: NOT APPROVED.

## Official-source verification update — 2026-12-15

Official GGUF repository:
https://huggingface.co/Qwen/Qwen3-30B-A3B-GGUF

Verified:
- License: Apache-2.0
- Q4_K_M listed size: 18.6 GB
- Q5_K_M listed size: 21.7 GB
- Q6_K listed size: 25.1 GB
- Q8_0 listed size: 32.5 GB
- Official model card documents llama.cpp and Ollama usage.
- Official model card documents 30.5B total and 3.3B activated parameters.
- Native context: 32,768 tokens.

Kaggle references:
https://www.kaggle.com/docs/notebooks
https://www.kaggle.com/docs/efficient-gpu-usage

Additional assessment:
- A 18.6 GB Q4_K_M artifact leaves little room in a 20 GB working directory.
- T4 x2 is a documented Kaggle accelerator option, but availability is not guaranteed.
- Multi-GPU loading, VRAM overhead, context memory and inference speed require a real benchmark.
- No model artifact has been downloaded.
- No production runtime has been approved.

Verdict:
Qwen3-30B-A3B remains the primary candidate.
Kaggle inference feasibility: PENDING BENCHMARK.
PC local inference feasibility: PENDING HARDWARE SPECIFICATIONS.
Android full-model inference on the current Galaxy A10: NOT A TARGET.
