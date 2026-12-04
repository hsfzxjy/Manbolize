# Local speech API v1

Enable **本地 HTTP 服务** in the desktop app. It binds only to `127.0.0.1`; the default port is `9880`. One active synthesis slot is shared by the GUI and HTTP. Closing the app also stops the listener. For a headless local session start `Manbolize.exe --serve --port 9880`. Use `--cpu` to force CPU inference.

The service identifies itself with the `Server: Manbolize` response header.

## Synthesize a WAV in PowerShell

```powershell
$body = @{model="gpt-sovits"; voice="mambo"; input="清晨，河边的雾散了。"; speed=1.10} | ConvertTo-Json
Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:9880/v1/audio/speech" -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body)) -OutFile "output.wav"
```

`POST /v1/audio/speech` accepts UTF-8 JSON with string fields `model`, `voice` and `input`. Use `gpt-sovits` and the currently loaded voice ID. The Mambo edition starts with `mambo`. After switching to a prepared local profile, query `/v1/voices` for the active ID. An unknown model or voice returns 404.

Optional `response_format` accepts `"wav"`. Optional `speed` accepts a JSON number from 0.75 through 1.50 inclusive and defaults to 1.0. It controls pitch-preserving tempo for this request, independently of the window's selection. A string or out-of-range value returns 400 with code `invalid_speed`. A successful response is a file-backed mono PCM16 WAV at 32 kHz with content type `audio/wav`.

## Send a manuscript from disk

Save the text as UTF-8 in `manuscript.txt`. With the local service enabled, run this from the same folder:

```powershell
curl.exe --fail --header "Content-Type: text/plain; charset=utf-8" --data-binary "@manuscript.txt" --output "reading.wav" "http://127.0.0.1:9880/v1/audio/speech?speed=1.10"
```

The plain-text body is the manuscript itself. A UTF-8 BOM and Windows or Unix line endings are accepted. The optional query parameters are `voice` (defaults to the loaded voice) and `speed` (defaults to 1.0). The server accepts Content-Length or chunked transfer encoding and spools the upload to disk. There is no application-level length ceiling on this route. JSON requests have a 16 MiB body limit. No text field has a 500-character limit.

Keep the connection open until generation finishes. The engine checks each segment, joins the audio and sends one completed WAV with its Content-Length. A slow manuscript can take minutes or hours. Configure the client timeout accordingly. Closing the client connection cancels an in-flight generation. The server releases its temporary files after the response or cancellation. A one-hour recording occupies about 230 MB of scratch space, plus the uploaded text and the client’s output file. Files above the RIFF size limit have an RF64 header.

| Method and path | Result |
| --- | --- |
| GET /health | 200 when ready, otherwise 503. JSON contains `status` and the application `version`. |
| GET /v1/models | OpenAI-style list with model IDs |
| GET /v1/voices | Installed voice ID, display label and availability |
| GET /devices | OpenVINO device inventory, completed RoBERTa NPU and semantic-encoder GPU call counters, CPU-only request count and last recorded fallback reason |

Device counts can include the initial reference pass. To verify heterogeneous inference, record the counts immediately before and after one ordinary request. The semantic decoder and acoustic synthesis execute on CPU in either mode.

One synthesis slot is shared with the desktop. Competing synthesis calls return 429. A 180-second watchdog resets after each completed audio segment. The whole manuscript has no generation deadline. Requests with an unsafe Host or Origin are rejected. Errors have a JSON `error` object with `message`, `type` and `code`. Other statuses include 400 for malformed or unsupported fields, 404 for an unknown model or voice, 408 for cancellation, 413 for size limits, 415 for unsupported content type, 503 while unavailable and 500 on inference failure. In a source checkout, run `python -m tests.integration.check_http` to exercise the API from an independent process.
