# Google Colab provider integration

Status: provider selected by owner; preflight implementation in progress. No
Colab session has been started and no model has been transferred or loaded.

## Provider decision

Google Colab is the selected on-demand compute environment for the current
integration work. The provider-neutral Delta gateway contract remains the
application boundary. Colab-specific notebook setup must not leak into Android
client code or canonical memory formats.

Colab is an interactive notebook runtime, not an always-on service. Free-tier
GPU availability, hardware type, usage limits and runtime lifetime are
variable. A notebook runtime must therefore be treated as temporary and
reconnectable. A stopped or expired runtime must be reported as unavailable,
never as a successful inference endpoint.

## Current implementation

- scripts/colab_preflight.py reports observed disk, available system memory
  and GPU information without starting processes or changing storage.
- It verifies an owner-supplied .gguf file header and SHA-256.
- It reports whether there is enough observed free disk for an additional
  staged copy plus a configurable reserve.
- It explicitly reports inference as untested and transfer as not started.
- The preflight does not create a public endpoint, store credentials, mount
  Drive, upload files, or start a Colab session.

## Important capacity boundary

The current Qwen candidate artifact is approximately 18 GB. A standard Google
Account includes up to 15 GB shared across Drive, Gmail and Photos, so Drive
must not be assumed to have enough free space for this model. The Colab VM's
own disk and memory must be measured in the actual runtime before transfer.
No paid storage or paid compute is assumed.

## Remaining Colab integration gates

1. Owner starts a Colab notebook manually and records the actual GPU, VRAM,
   system memory and free VM disk. No hardware is assumed from a notebook
   setting alone.
2. Verify the exact model artifact, license, file layout, size and SHA-256
   against the SD-card master copy before any transfer.
3. Implement a bounded, resumable SD-to-runtime transfer path only after
   measured capacity is sufficient. Do not use Drive as an implicit staging
   requirement.
4. Load the model and record actual runtime logs, GPU placement, readiness and
   a real inference result. A checksum or successful process start is not
   inference evidence.
5. Complete reviewed authenticated HTTPS ingress for Android. The current
   Colab preflight intentionally exposes no port and is not reachable from
   Android.
6. Add runtime-expiry detection and reconnect behavior. A Colab runtime reset
   must invalidate its endpoint/session state.
7. Keep provider-specific lifecycle behavior behind the provider adapter and
   preserve a clear unavailable state when Colab is disconnected or out of
   capacity.

## Security boundaries

- Never place gateway tokens, owner passwords or recovery codes in notebook
  source, notebook outputs, Git, Drive files or ordinary logs.
- Do not create an unauthenticated public tunnel.
- Do not expose the model server directly; Android must use the reviewed Delta
  HTTPS gateway contract.
- Do not claim temporary model files were deleted unless deletion is verified.
- Do not automatically start a cloud session or transfer a large model as a
  side effect of importing this module.

## Evidence labels

preflight means only resource observation and file-integrity verification.
model_loaded, gpu_placement_verified, inference_verified and
android_remote_inference_verified require separate runtime evidence.
