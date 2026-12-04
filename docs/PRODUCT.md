# Product requirements

Manbolize is a compact Windows 11 x64 application for turning Chinese text into local GPT-SoVITS speech. The initial voice is the [project-authorized Mambo profile](voices/mambo.txt). A creator should be able to open the app, paste or load a manuscript, generate, listen and save a recording without developer tools.

- Prioritize correctness, voice fidelity and reliable installation. Demonstrate real Intel GPU and NPU execution on a Core Ultra-class PC while retaining CPU fallback. Optimize the complete distribution footprint, then latency, memory and usability. Count required dependencies and first-run caches.
- Provide a responsive native-looking GUI with voice and device status, progress, cancellation, playback, WAV export and supported tempo settings. Provide a stable [loopback HTTP API](HTTP.md) sharing the GUI's loaded engine and synthesis slot.
- In Studio, persist multiple scripts and their independently generated takes. Let creators edit free-form text, reuse unaffected audio, audition takes and export the current complete rendition. Keep workspace data independent of program and voice updates.
- Support simple, standard-user installation and a portable package. Include all permissible offline inference files. State any missing system prerequisite or separate voice authorization clearly. Keep model weights, reference recordings and code rights separate.
- Pin the GPT-SoVITS family to a verified version. Evaluate revised conversions and quantization on real Mandarin against the reference. Voice quality gates apply before promoting smaller candidates. See [architecture](ARCHITECTURE.md) and [performance](PERFORMANCE.md).

Product scope covers local single-voice synthesis and compatible, prepared fixed profiles. Training, cloud inference, telemetry, accounts, external service exposure, system daemons and generic model serving are outside scope. Additional voices require compatible and authorized inputs. Public voice redistribution requires separate rights verification.

Release acceptance includes both desktop and HTTP synthesis, physical device and fallback evidence, footprint and quality measurements, and standard-user installation. Independent clean-host installation and blinded human listening remain open for the current package. See [release evidence](milestones/004-shared-core-and-studio.md).
