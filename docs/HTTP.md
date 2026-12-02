# Minimal local HTTP contract (v1)

Aim for compatibility with the core OpenAI Speech API request shape, not full OpenAI API compatibility. Document and test any divergence. GUI and service share the same engine and bounded scheduling path. Default address: `127.0.0.1:9880` (configurable, loopback only). No network service exposure by default. Service runs only while the app is active unless owner explicitly approves another mode.

## Synthesis

`POST /v1/audio/speech`, JSON UTF-8:

```json
{
  "model": "gpt-sovits",
  "voice": "mambo",
  "input": "你好，欢迎收看今天的视频。",
  "response_format": "wav",
  "speed": 1.0
}
```

`model`, `voice`, `input` required; `response_format` defaults to `wav`; `speed` defaults to 1.0. Document supported voice IDs, formats, speed range and length limits. If speed is not yet correctly supported, accept 1.0 only and return an explicit error for other values. Return `200` with `Content-Type: audio/wav` and WAV bytes, or `audio/mpeg` if MP3 is implemented. Do not advertise streaming unless genuine incremental playback semantics and disconnect behavior are tested. The buffered response is sufficient for v1.

Additional endpoints:

- `GET /health`: readiness (200 ready / 503 not ready), meaningful status but no sensitive details.
- `GET /v1/models`: minimal OpenAI-style model list (`object: list`, `data` entries with model ID).
- `GET /v1/voices`: custom endpoint listing installed voice IDs and display labels, availability.
- `GET /devices`: custom endpoint reporting available hardware and selected/actual execution route, with fallback reasons if known. Do not claim an execution device before verified.

## Behavior

Return JSON errors with `error.message`, `error.type`, `error.code` and appropriate HTTP status, including invalid input (400), unknown model or voice (404), unsupported media (415), request too large (413), busy (429), unready (503) and internal failure (500). Bound body size before allocation, input length, active generation count, queue depth and execution time; select reasonable limits and document them. No arbitrary file paths, unsafe remote model URLs, pickle loading, arbitrary shell commands or remote inference. Reject unsafe Host/Origin combinations; no permissive CORS. Optional local token support only if it does not complicate initial use; do not require a fake cloud key. GUI must remain responsive during HTTP requests. Cancellation/disconnection must release resources promptly when feasible.

## Acceptance example (after actual implementation)

```sh
curl -f http://127.0.0.1:9880/v1/audio/speech -H 'Content-Type: application/json' -d '{"model":"gpt-sovits","voice":"mambo","input":"你好，曼波。","response_format":"wav"}' -o output.wav
```

Provide a working Windows-friendly PowerShell example and optional OpenAI SDK example after testing against the chosen implementation. Test HTTP status, valid audio, UTF-8, error cases, bounded contention and service binding from an independent process. Keep the public contract small.
