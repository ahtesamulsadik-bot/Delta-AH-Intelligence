# Android-to-Kaggle Model Gateway Connection

Status: client and application-side integration implemented; external ingress and real inference remain owner-environment gates.

## Connection path

1. The Kaggle notebook starts llama.cpp on loopback and the Delta Model Gateway on loopback.
2. The gateway requires a bearer token for every /v1/* request and does not bind a public interface.
3. An owner-controlled HTTPS ingress/reverse proxy may forward to the notebook gateway only after the owner selects and reviews that ingress. The repository does not create a public tunnel or expose an unauthenticated port.
4. In the Android app, open MODEL SETTINGS and enter the exact HTTPS gateway base URL, the model ID reported by the gateway, and the same bearer token supplied through Kaggle Secrets.
5. The Android embedded application API validates the configuration, installs an authenticated remote adapter, and checks readiness/model discovery before chat is enabled.

## Direct Symphony / private-LAN llama.cpp connection

The Android MODEL SETTINGS form also supports a direct llama.cpp server on a trusted private IPv4 LAN.

1. Start Symphony's llama-server bound to the LAN interface and protect it with a strong API key (at least 32 characters), using llama.cpp's `--api-key` option.
2. Keep both phones on the same trusted Wi-Fi network. Do not expose port 8080 to the public internet or guest Wi-Fi.
3. In Delta MODEL SETTINGS, enter `http://<Symphony-private-IPv4>:8080`, enter the same API key, and leave Model ID blank for automatic discovery (or enter the exact ID from `GET /v1/models`).
4. Delta validates that plain HTTP is being used only with a private IPv4 address and requires a bearer token. The token is sent in the Authorization header and stored in the encrypted owner vault.
5. Delta checks llama.cpp `/health`, `/v1/models`, and readiness before enabling chat. If Symphony is asleep, disconnected, or its IP changes, status becomes unavailable; update the URL and reconnect.

**Transport limitation:** private-LAN HTTP is not encrypted. Bearer authentication prevents unauthenticated use but does not prevent a trusted-network observer from capturing traffic. Use only on a trusted private Wi-Fi network. Use an HTTPS Delta Gateway for untrusted networks or internet access.

## Security properties

- Remote model URLs must use HTTPS. URLs containing embedded credentials, query strings or fragments are rejected by the runtime adapter.
- The bearer token is sent only in the HTTP Authorization header, never in the URL or model request body.
- The Android configuration endpoint is available only through the loopback application API and requires the authenticated owner session plus the per-install local client token.
- Endpoint, model ID, and token are stored in the encrypted owner credential vault; they are not written to the Android journal, ordinary preferences, Git, or logs. They are restored after owner authentication.
- Chat is enabled only when /health/ready and model discovery confirm that the configured model is available.
- Gateway errors are surfaced as unavailable/error states; the app does not treat the local application API being online as proof that inference is ready.

## Model ID

The Kaggle bootstrap starts llama-server with --alias equal to the GGUF filename. Configure Android with the model ID returned by GET /v1/models (normally that filename). The model file itself must be a compatible, licensed Qwen3-30B-A3B GGUF and its SHA-256 must match the owner-provided expected digest.

## Not yet verified

- No HTTPS ingress provider or tunnel is selected or deployed by the project.
- No Kaggle session, actual Qwen GGUF, or compatible CUDA llama-server binary has been run for this integration in the owner environment.
- No real phone-to-Kaggle request has been completed.
- The Kaggle notebook is temporary compute, not an always-on backend. If the session stops, Android must report the model unavailable.

## Owner setup still required

Create a Kaggle Secret named DELTA_GATEWAY_TOKEN with a random token of at least 32 characters, and set DELTA_MODEL_SHA256 to the verified model file digest. Select a reviewed HTTPS ingress that forwards only to the loopback gateway, preserve bearer authentication, and do not expose the llama.cpp port directly. Enter the resulting HTTPS base URL, model ID, and token in Android Model Settings.
