# Delta Kaggle Runtime & Resource Monitoring Plan

## Role

Kaggle provides temporary GPU inference/training compute. It is not the canonical data store or an always-on server. Encrypted primary storage remains on the USB profile, with an independently selected secondary backup. Kaggle copies are optional additional backups and must not be the only recoverable copy.

## Runtime

- Run the provider-neutral Delta model gateway against a Kaggle-hosted llama.cpp OpenAI-compatible endpoint over HTTPS.
- Use a user-controlled authenticated tunnel or another reviewed HTTPS ingress. Never expose an unauthenticated notebook port to the public internet.
- Keep model weights in a Kaggle dataset or other owner-controlled artifact; validate model card/license, checksum and runtime compatibility before loading.
- Start the model server only after validating available GPU memory and disk. Qwen3-30B-A3B Q4_K_M multi-GPU loading and first inference remain unverified; environment detection is not proof of inference compatibility.
- Notebook shutdown or quota exhaustion must transition the gateway to unavailable without data loss.

## Resource telemetry

Expose only measurements actually observed by the notebook: session start/uptime, heartbeat, GPU name/utilization/memory, CPU/RAM/disk, process health, model loaded state and request counters. Report source and sample timestamp.

Kaggle weekly quota remaining and reset time are not assumed to be available through a supported notebook API. Until a supported source is verified, display `unknown` and link the owner to Kaggle's own notebook/resource UI. Do not estimate an exact remaining quota from elapsed time.

## Security

- No API keys, tunnel tokens, passwords or Kaggle secrets in notebook source, Git, output cells or logs.
- Read secrets from Kaggle Secrets at runtime; do not print them.
- Require HTTPS for remote model gateway connections.
- Apply request authentication, bounded request/response sizes, timeouts and rate limits at the ingress.
- Do not store canonical personal memory or credentials in ephemeral notebook storage.

## Delivery sequence

1. Health/resource telemetry endpoint and deterministic tests.
2. Notebook runtime bootstrap using an owner-supplied model artifact and prebuilt/available llama.cpp server.
3. Authenticated HTTPS ingress and gateway connection test.
4. Actual Qwen load + first inference benchmark on the available Kaggle GPU profile.
5. Session-loss/offline UI and recovery verification.


## Bootstrap implementation checkpoint — 2026-12-18

- Added `scripts/kaggle_runtime.py` to start an owner-supplied GGUF model with a compatible `llama-server`, then start the existing Delta Model Gateway on loopback.
- The bootstrap validates the model file, executable, context/GPU-layer bounds and secret length; reads the gateway token from the process environment; does not print or place the token in command arguments; and stops child processes on startup failure or explicit shutdown.
- Added a deterministic local inference smoke request through the authenticated Delta gateway and a telemetry fetch. The result explicitly labels `network_scope=loopback_only` and `public_ingress=not_configured`.
- Added `infrastructure/kaggle/delta_runtime.ipynb` with Kaggle Secrets integration and model/source dataset prerequisites.
- Added automated validation tests for model path, executable, numeric bounds and secret handling.
- This is a runtime bootstrap implementation, not evidence of real Qwen inference. A compatible GGUF, CUDA-capable llama-server binary and Kaggle GPU session must be supplied and successfully smoke-tested. The project source must be attached to the Kaggle notebook environment.
- Public HTTPS ingress and phone-to-Kaggle connectivity remain unimplemented. No external tunnel or third-party always-on server is assumed.
