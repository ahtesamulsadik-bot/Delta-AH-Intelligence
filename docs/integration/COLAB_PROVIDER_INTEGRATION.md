# Google Colab provider integration

Status: Colab-local runtime bootstrap implemented; automated validation pending.
No Colab session has been started, no model has been transferred, and no real
model inference has been observed in an owner-started runtime.

## Provider decision

Google Colab is the selected on-demand compute environment. The
provider-neutral Delta gateway contract remains the application boundary.
Colab-specific notebook setup must not leak into Android client code or
canonical memory formats.

Colab is an interactive notebook runtime, not an always-on service. GPU
availability, hardware type, usage limits and runtime lifetime are variable.
A stopped or expired runtime must be reported as unavailable, never as a
successful inference endpoint.

## Implemented

- `scripts/colab_preflight.py` reports observed disk, available system memory
  and GPU information without starting processes or changing storage.
- It verifies an owner-supplied GGUF header and SHA-256 and reports whether an
  additional full copy plus reserve would fit.
- `scripts/colab_runtime.py` starts an already-installed `llama-server` and
  the existing Delta model gateway inside an already-running Colab VM.
- Both processes bind to loopback only. The module does not create a public
  tunnel, upload a model, start a Colab session, download a binary, or persist
  credentials.
- The gateway token is supplied at runtime and passed to the gateway process
  through its environment; it is not embedded in notebook source.
- A local inference smoke check requires the exact response marker
  `DELTA_RUNTIME_READY`. This is evidence only when it has actually run in a
  real Colab runtime; the current implementation has not been run there.
- The Colab notebook reports runtime resources, verifies an already-present
  model, starts the local runtime and offers an explicit stop cell.

## Important capacity boundary

The current Qwen candidate artifact is approximately 18 GB. A standard Google
Account includes up to 15 GB shared across Drive, Gmail and Photos, so Drive
must not be assumed to have enough free space for this model. The Colab VM's
own disk and memory must be measured in the actual runtime before transfer.
No paid storage or paid compute is assumed.

## Remaining integration gates

1. Owner starts a Colab notebook manually and records actual GPU, VRAM, system
   memory and free VM disk. No hardware is assumed from a notebook setting.
2. Verify exact model artifact, license, file layout, size and SHA-256 against
   the SD-card master copy before any transfer.
3. Implement bounded, resumable SD-to-runtime transfer only after measured
   capacity is sufficient. Do not use Drive as an implicit staging requirement.
4. Confirm a compatible `llama-server` build is available for the observed
   Colab runtime and model architecture. The bootstrap intentionally does not
   download or build a binary.
5. Run the notebook in a real Colab runtime; record model load, GPU placement,
   readiness and inference evidence. A checksum or process start is not
   inference evidence.
6. Complete reviewed authenticated HTTPS ingress for Android. The current
   runtime binds to loopback and is not reachable from Android.
7. Add runtime-expiry detection and reconnect behavior. A Colab reset must
   invalidate endpoint/session state.
8. Keep provider-specific lifecycle behaviour behind the provider adapter and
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

`preflight` means only resource observation and file-integrity verification.
`runtime_ready` means the local gateway health endpoint returned ready.
`inference_verified` requires the exact local smoke response from a real
loaded model. `android_remote_inference_verified` requires a separate
authenticated Android-to-gateway test.
