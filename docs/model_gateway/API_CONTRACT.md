# Delta Model Gateway API Contract

Version: 1.0
Status: Batch 2 - Partially verified
Owner: AH SaDiK
Project: Delta / AH Intelligence

## 1. Purpose

The Model Gateway provides a provider-neutral interface between
Delta clients and AI inference runtimes.

Supported clients:
- Android
- Desktop / PC
- Future compatible clients

The gateway must not depend on one specific model provider.

## 2. Architecture

Client -> Authentication -> Model Gateway -> Runtime Adapter -> Model

The runtime adapter isolates model-specific implementation details.

Possible runtime types:
- Local inference runtime
- Temporary remote GPU runtime
- Future compatible inference backend

A temporary compute session must never be treated as permanent hosting.

## 3. API conventions

- Base path: /v1
- Data format: JSON
- Character encoding: UTF-8
- API versioning: URL-based
- Request identifier: request_id
- Timestamps: ISO 8601 UTC
- Errors: consistent JSON error objects

## 4. Health endpoints

### GET /health/live

Confirms that the gateway process is running.

### GET /health/ready

Confirms whether the gateway can currently accept inference requests.

Readiness must reflect runtime availability.

## 5. Model discovery

### GET /v1/models

Returns models currently available through the gateway.

Response structure:

{
  "object": "list",
  "data": [
    {
      "id": "model-id",
      "status": "available",
      "capabilities": ["chat"]
    }
  ]
}

Only report models that the runtime actually makes available.

## 6. Chat completion

### POST /v1/chat/completions

Request:

{
  "model": "model-id",
  "messages": [
    {
      "role": "user",
      "content": "Hello Delta"
    }
  ],
  "max_tokens": 512,
  "temperature": 0.7,
  "stream": false
}

Supported message roles:
- system
- user
- assistant

Tool messages and agent execution require a separately versioned
extension and permission checks.

Response:

{
  "id": "response-id",
  "object": "chat.completion",
  "model": "model-id",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "Response text"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}

Token usage may be unavailable for some runtimes. In that case,
the gateway must document this rather than inventing values.

## 7. Streaming

When stream is true, the gateway may return Server-Sent Events.

Requirements:
- Send incremental response chunks.
- Support explicit completion events.
- Propagate cancellation to the runtime where supported.
- Never expose internal credentials or private runtime logs.

Streaming support must be advertised by the runtime.

## 8. Error format

{
  "error": {
    "code": "runtime_unavailable",
    "message": "The inference runtime is unavailable.",
    "request_id": "request-id",
    "retryable": true
  }
}

Initial error codes:
- invalid_request
- unauthorized
- forbidden
- model_not_found
- runtime_unavailable
- request_timeout
- context_length_exceeded
- rate_limited
- internal_error

Do not expose stack traces, secrets, local file paths, or private
infrastructure details to clients.

## 9. Security requirements

- Authenticate every non-public inference request.
- Use HTTPS for remote connections.
- Use scoped client permissions.
- Never store credentials in plaintext logs.
- Do not expose the gateway to the public internet without
  authentication and transport security.
- Apply request size and execution limits.
- Validate all client-supplied fields.
- Do not allow a client to select arbitrary filesystem paths,
  shell commands, or runtime configuration.
- Owner confirmation is required for consequential external actions.

## 10. Runtime adapter contract

Every runtime adapter must provide:

- Runtime identification
- Health/readiness status
- Model discovery
- Chat completion
- Streaming capability declaration
- Cancellation where supported
- Structured error mapping
- Resource and context-limit reporting

The gateway must not assume that active model parameters represent
the complete model storage requirement.

## 11. Reliability

- Enforce configurable request timeouts.
- Return structured errors when a runtime disconnects.
- Do not silently discard incomplete responses.
- Support cancellation.
- Avoid automatic retries for non-idempotent operations.
- Report runtime availability honestly.

## 12. Privacy and observability

Logs may contain:
- Request ID
- Timestamp
- Runtime identifier
- Duration
- Result status
- Error code

Logs must not contain:
- Passwords
- Access tokens
- Credential vault contents
- Private user documents
- Full conversation content by default

## 13. Compatibility and versioning

Breaking API changes require a new API version.

Runtime-specific features must not become mandatory fields in
the provider-neutral core contract.

## 14. Acceptance criteria

- Android and PC clients can use the same API contract.
- Runtime adapters can be replaced without rewriting clients.
- Health and readiness are separate.
- Model discovery reports actual runtime availability.
- Errors use a consistent structure.
- Authentication and privacy requirements are documented.
- Temporary GPU infrastructure is not treated as permanent hosting.

## 15. Implementation status (Batch 2)

### Implemented and locally verified (fake llama.cpp server)
- GET /health/live, GET /health/ready, GET /v1/models, POST /v1/chat/completions.
- Error normalization, bearer-token auth on /v1, loopback-only binding.
- Ready states: ready, loading, unavailable, error.
- Token limits: max_tokens above the configured limit is rejected; input is
  never truncated. If max_input_tokens is set and the runtime cannot count
  tokens, the request fails.
- Retry only when the request certainly never reached the runtime.
- Runtime JSON responses are bounded to 4 MiB; oversized responses fail closed.
- Remote model runtime URLs require HTTPS; plain HTTP is accepted only for loopback or authenticated private IPv4 LAN hosts. Private-LAN HTTP requires a bearer token and must be used only on a trusted network.
- The application API exposes `GET /api/v1/model/status` separately from process health, and the web UI displays runtime readiness rather than implying that API availability means inference is ready.

### Implemented but not runtime-verified
- llama.cpp /health, /v1/models, /props, /apply-template, /tokenize and the
  context-size error type, against the real build.
- Start llama-server with `--alias` equal to DELTA_MODEL (readiness requires
  it) and do not enable `--context-shift`.

### Android remote connection integration

- The embedded Android application API exposes owner-authenticated POST /api/v1/model/configure to configure an HTTPS remote Delta gateway at runtime.
- The remote adapter sends the configured bearer token in the Authorization header for gateway API requests; tokens are not placed in URLs or request bodies.
- Android chat remains disabled until the configured remote gateway reports ready and the configured model is discovered.
- Endpoint/token configuration is memory-only and must be entered again after the Android application process restarts.
- See docs/model_gateway/ANDROID_REMOTE_CONNECTION.md for the end-to-end connection flow and owner setup requirements.

### Limitations
- No streaming and no cancellation. A timed-out or disconnected request may
  keep generating in the runtime.
- The adapter timeout applies per socket operation; the gateway timeout is the
  overall deadline.
- `usage` is null when unreported. `capabilities` is null when unknown.
- No rate or concurrency limiting or llama-server API key support. Delta does not terminate TLS itself; remote runtime transport must use HTTPS, while local loopback may use HTTP.

### Deferred
- Real Qwen3-30B-A3B inference on Kaggle.

### Run
`DELTA_GATEWAY_TOKEN=... python -m core.model_gateway.server`
Optional: DELTA_LLAMA_URL, DELTA_MODEL, DELTA_PORT, DELTA_TIMEOUT,
DELTA_MAX_INPUT_TOKENS, DELTA_MAX_OUTPUT_TOKENS.
