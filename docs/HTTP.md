# Local speech API v1

Enable **本地 HTTP 服务** in the desktop app. It binds only to `127.0.0.1`; the default port is `9880`. One active synthesis slot is shared by the GUI and HTTP. Closing the app also stops the listener. For a headless local session start `EasyManbo.exe --serve --port 9880`. Use `--cpu` to force CPU inference.

## Synthesize a WAV in PowerShell

```powershell
$body = @{model="gpt-sovits"; voice="mambo"; input="清晨，河边的雾散了。"; speed=1.10} | ConvertTo-Json
Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:9880/v1/audio/speech" -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body)) -OutFile "output.wav"
```

`POST /v1/audio/speech` requires UTF-8 JSON with string fields `model`, `voice` and `input`. Use `gpt-sovits` and the currently loaded voice ID. The Mambo edition starts with `mambo`. After switching to a prepared local profile, query `/v1/voices` for the active ID. An unknown model or voice returns 404.

Optional `response_format` accepts `"wav"`. Optional `speed` accepts a JSON number from 0.75 through 1.50 inclusive and defaults to 1.0. It controls pitch-preserving tempo for this request, independently of the window's selection. A string or out-of-range value returns 400 with code `invalid_speed`. A successful response is a buffered mono PCM16 WAV at 32 kHz with content type `audio/wav`.

| Method and path | Result |
| --- | --- |
| GET /health | 200 when ready, otherwise 503 |
| GET /v1/models | OpenAI-style list with model IDs |
| GET /v1/voices | Installed voice ID, display label and availability |
| GET /devices | OpenVINO device inventory, completed RoBERTa NPU and semantic-encoder GPU call counters, CPU-only request count and last recorded fallback reason |

Device counts can include the initial reference pass. To verify heterogeneous inference, record the counts immediately before and after one ordinary request. The semantic decoder and acoustic synthesis execute on CPU in either mode.

Requests are limited to 8,192 bytes, 500 UTF-16 code units of text, one active generation and a cooperative 180-second deadline. Contention returns 429 immediately. Requests with an unsafe Host or Origin are rejected. Errors have a JSON `error` object with `message`, `type` and `code`. Other statuses include 400 for malformed or unsupported fields, 404 for an unknown model or voice, 408 for cancellation, 413 for size limits, 415 for unsupported content type, 503 while unavailable and 500 on inference failure. `tools/check_http.py` exercises the API from an independent process.
