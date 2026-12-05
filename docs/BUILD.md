# Build, test and package on Windows

Run commands from the repository root in PowerShell. The tested stack is Windows 11 x64, Visual Studio 2022 Build Tools with C++ and Windows SDK, CMake 4.4.4, Rust 1.100.0 with the MSVC x64 toolchain, Python 3.12.10 and FFmpeg. The installer uses NSIS 3.13. Studio uses Windows Evergreen WebView2. Compatible Intel GPU and NPU drivers are system prerequisites for those routes.

## Prepare and build

```powershell
New-Item -ItemType Directory -Force .cache/tmp, artifacts, scratch | Out-Null
$env:TEMP = "$pwd/.cache/tmp"
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = "$pwd/.cache/pip"
$env:HF_HOME = "$pwd/.cache/hf"
$env:TORCH_HOME = "$pwd/.cache/torch"
$env:NUMBA_CACHE_DIR = "$pwd/.cache/numba"
$env:RUFF_CACHE_DIR = "$pwd/.cache/ruff"
$env:PYTHONUTF8 = "1"
py -3.12 -m venv .venv
$py = "$pwd/.venv/Scripts/python.exe"
& $py -m pip install numpy==1.26.4 onnx==1.19.1 ml_dtypes==0.5.3 onnxruntime==1.32.0 openvino==2026.3.1 espeakng-loader==0.2.4 torch==2.3.0 psutil==5.9.8
& $py -m tools.build.bootstrap --installer

$ov = & $py -c "import pathlib,openvino;print(pathlib.Path(openvino.__file__).parent)"
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 "-DOPENVINO_ROOT=$ov" "-DPython3_EXECUTABLE=$py"
cmake --build build --config Release --target Manbolize -j 4
cargo build --manifest-path studio/Cargo.toml --release --locked -j 4
```

CMake builds the native engine and application from `src/` and pinned dependencies in `.cache/`. The scripts under [tools/build](../tools/build) are its upstream source generators and bootstrap. Cargo uses the checked-in Studio lockfile. The package stage reads native binaries from `build/Release`, Studio from `studio/target/release`, and app-local MSVC runtime 14.44.35112 from the tested VS Build Tools installation. Python and Rust are development dependencies.

Build Genie from the pinned sources. The upstream v0.5.0 Windows archives used the debug CRT and failed Release linking. The pinyin generator splits oversized string literals for MSVC. Update the Tauri dependency graph together and verify the resulting lockfile with a locked Release build.

Use a verified local pack at `artifacts/mambo-reference-voice` or follow [model preparation](MAMBO.md) to produce one. Weights, graph inputs and reference sources are pinned by revision and digest. Downloads retain partial files for retry.

## Build a development distribution

For CalVer installers, updates and voice assets, use [Release engineering](RELEASE.md). These commands stage an ordinary development build.

```powershell
$candidate = "artifacts/new-release"
$package = "$candidate/Manbolize-Mambo"
& $py -m tools.packaging.stage --name Manbolize-Mambo --voice artifacts/mambo-reference-voice --output-dir $candidate
& $py -m tools.packaging.distribute $package
```

Use a new stage. The same staged inventory supplies the offline, non-elevated NSIS installer and portable ZIP. Preserve the last verified distribution in `dist/` until the candidate passes. Setup requires an empty target. `--native-only` on the staging command can build a development fixture without Studio. Public voice distribution requires a separate rights check. See the [voice record](voices/mambo.txt).

Setup defaults to `%LOCALAPPDATA%\Manbolize\Mambo` or `%LOCALAPPDATA%\Manbolize\Preview` and registers one Start Menu folder and one Installed Apps entry per edition for the current user. The most recent installation of an edition owns those entries. Older directories can still be launched and uninstalled directly. The uninstaller leaves user-created files in place. For a first CalVer install alongside a legacy installation, use a fresh directory. See [release package compatibility](RELEASE.md#packages-and-installation).

## Regenerate the app icons

The [vector master](../studio/ui/manbolize.svg) also supplies the Studio toolbar and the README logo. The Win32 resources in [window.rc](../src/window.rc), Studio and NSIS use the committed [multi-size ICO](../studio/icons/manbolize.ico). Studio also lists the [256 px PNG](../studio/icons/manbolize.png) in its bundle configuration. The NSIS welcome and finish pages use the generated [wizard BMP](../packaging/manbolize-wizard.bmp). To regenerate or verify the assets after editing the SVG, use Node and the pinned development-only renderer.

```powershell
npm install --prefix scratch/manbolize-brand-tools --save-exact --ignore-scripts @resvg/resvg-js@2.6.2
node tools/build/brand_icons.cjs scratch/manbolize-brand-tools/node_modules/@resvg/resvg-js
node tools/build/brand_icons.cjs scratch/manbolize-brand-tools/node_modules/@resvg/resvg-js --check
```

## Regenerate the Studio editor

Cargo embeds the checked-in [CodeMirror 6 bundle](../studio/ui/codemirror.js). Use Node and npm when changing the editor dependencies or bundle recipe. The [npm lockfile](../studio/editor/package-lock.json) pins CodeMirror and esbuild. The recipe regenerates both the bundle and its [license notices](../studio/licenses/editor-notices.txt), and `npm run check` compares both against the tracked files.

```powershell
Push-Location studio/editor
npm ci --no-audit --no-fund
npm run build
npm run check
Pop-Location
```

## Test entry points

Match validation to the affected surfaces. Use link, anchor and reference checks for documentation, focused UI or regression checks for local changes, and model, performance, installer or integration checks when the corresponding behavior changes. For design and release acceptance, follow the applicable gates in [Product](PRODUCT.md), [Performance](PERFORMANCE.md) and [Release engineering](RELEASE.md). The commands below are entry points for those checks.

Check Python with `ruff check tools tests benchmarks` and `ruff format --check tools tests benchmarks`. Check Studio with `cargo fmt --manifest-path studio/Cargo.toml --check`, `node --check studio/ui/editor.js` and `node --check studio/ui/studio.js`. Use the tracked C++ formatting rules in `.clang-format` for native source edits.

Native regression checks require the build dependencies and no voice weights or accelerators.

```powershell
cmake --build build --config Release --target CheckScheduler CheckRecording
build/Release/CheckScheduler.exe
build/Release/CheckRecording.exe artifacts/recording-retest.wav
```

Use a new WAV filename for each recording check. The scheduler probe checks that private commit grows by no more than 4 MiB after warmup and 40,000 tasks. The recording probe covers RIFF/RF64 and exported bytes. The default native build does not package the probes.

Package integration checks launch the actual executables with an available voice. Use fresh output paths. The GUI and installer checks need an interactive Windows desktop. The installer check installs and removes shell entries for its edition, so run it under a test account where those entries are absent. Studio needs WebView2. The Studio and installer checks use the Python test packages below. Run interactive checks sequentially so their dialogs do not compete for focus.

```powershell
& $py -m pip install websocket-client==1.8.0 pywin32==306
& $py -m tests.integration.run_candidate $package artifacts/api-cpu --mode cpu
& $py -m tests.integration.run_candidate $package artifacts/api-intel --mode intel
& $py -m tests.integration.check_gui "$package/Manbolize.exe" --intel --out artifacts/native-retest.wav
& $py -m tests.integration.check_stream $package artifacts/stream-retest
& $py -m tests.integration.check_workspaces "$package/ManbolizeStudio.exe" scratch/studio-retest --screenshots --require-parallel
& $py -m tests.integration.check_install "$candidate/Manbolize-Mambo-Setup.exe" "$candidate/Manbolize-Mambo.zip"
```

| Entry point | Scope |
| --- | --- |
| `tests.integration.check_http` | API contract against an already running loopback listener. `run_candidate` starts its own clean-PATH listener. |
| `tests.integration.check_profile` | Actual Win32 picker, draft and tempo preservation, and PowerShell synthesis on a prepared pack. Arguments are executable and pack `files.json`. |
| `tests.integration.check_long` | Package and output directory. Uses a 605-character manuscript, validates upload boundaries and requires actual GPU and NPU counters. Use `--disconnect-only` for the model-backed CPU spool and cancellation check. |
| `tests.integration.check_gui` | Optional `--manuscript FILE` for native file-picker testing and `--paste FILE` for native editor input. |
| `tests.integration.check_workspaces` | Studio workspace, engine, WebView2 playback, IME event, restart and export checks against a development package. Creates isolated workspaces. Use `--require-parallel` when testing a route configured for multiple contexts. |
| `tests.integration.check_studio` | Legacy Studio integration and performance comparison for packages before workspace support. |
| `tests.integration.check_tempo` | Synthesis-independent pitch and tempo analysis using the `TempoProbe` target. Run with `--help` for input WAV and transcript arguments. |
| `tests.hardware.check_loopback` | Real Windows render endpoint timing. Requires `PyAudioWPatch==0.2.12.9`, SciPy, a package and output directory. |
| `StageGate`, `tests.hardware.check_semantic_boundary` | Physical device and model conversion gates. See [model preparation](MAMBO.md). |

For independent installation acceptance, transfer the installer to a fresh Windows 11 x64 standard-user host. Disconnect networking, install into an empty path with spaces and Chinese characters, then generate and export using both interfaces. Record device counters before and after synthesis, test CPU without accelerators, and verify an exported WAV survives uninstall. Record driver versions, cache growth and peak memory. Development-host round trips do not establish clean-host acceptance.

Run the Studio storage, reconciliation, scheduler and cancellation unit checks with the staged program directory on `PATH` so the test executable can load the shared core.

```powershell
$env:PATH = "$(Resolve-Path $package);$env:PATH"
cargo test --manifest-path studio/Cargo.toml --release --locked
```

## File lifecycle

| Location | Purpose |
| --- | --- |
| `src/`, `studio/`, `packaging/` | Maintained product code, locked Studio dependencies and NSIS installer definition. |
| `tests/`, `benchmarks/`, `tools/` | Maintained checks, benchmark entry points and reusable engineering tools. Commit small fixtures or reference summaries with continuing value. |
| `.cache/`, `.venv/` | Ignored dependency downloads, source checkouts, model inputs and development environment. Use the pinned download scripts for recreation. |
| `build/`, `studio/target/`, `dist/` | Ignored build outputs and verified local distribution. |
| `artifacts/` | Ignored prepared profiles, named candidates, retained rollback and intentional validation evidence. |
| `scratch/` | Ignored exploratory scripts, logs, screenshots and temporary validation stages. |
| `.work/` | Ignored plans, checkpoints and handoff notes when useful. Keep active working records with their worktree and retain them while they support recovery. |

Keep secrets, model weights, user media, build outputs and raw profiling dumps out of Git. Retain published measurements with their inputs and hashes. For routine tasks, review the temporary files they create and remove those with no continuing use. Broaden the review across `artifacts/`, `dist/` or `scratch/` when a release, substantial implementation, exploration, cleanup request or accumulation of obsolete outputs warrants it. Before discarding material, check named and dynamically discovered dependencies, compare manifests where applicable, and preserve irreplaceable inputs, user data, active worktree and build resources, valuable baselines and reproduction evidence. Recheck any workflow affected by cleanup.
