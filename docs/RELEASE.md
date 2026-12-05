# Release engineering

Manbolize distributes two layers. Application files include Classic, Studio, the shared native library, the loopback service, bundled runtimes and documentation. The complete `voice/` tree carries the graphs, weights, dictionaries, reference and voice identity. Setup and portable releases use one compiled application and the same selected voice. Studio requires Windows Evergreen WebView2. Intel device drivers remain system prerequisites for acceleration.

## Build a local release candidate

Use a clean Windows x64 checkout with Visual Studio 2022 and its x64 C++ and Windows SDK components, CMake, Git, curl, Python 3.12.10 and Rust 1.100.0 for MSVC. The packager discovers the VS 17.x installation with `vswhere` and uses its v143 app-local CRT in the 14.44 family. Pinned dependency versions and the PyTorch CPU wheel are in [the app requirements](../tools/build/requirements-app.txt) and [voice requirements](../tools/build/requirements-voice.txt). FFmpeg 9.1 and NSIS 3.13 are acquired and checked by the build. Keep free disk space for the sources, conversion intermediates, build outputs and packages.

```powershell
py -3.12 -m venv .venv
$py = '.venv/Scripts/python.exe'
& $py -m pip install -r tools/build/requirements-app.txt -r tools/build/requirements-voice.txt
& $py -m unittest tests.test_release
& $py -m tools.packaging.release local v2026-12-04-00 scratch/local-release
```

The output directory must be new. Use `--prepared-voice artifacts/mambo-reference-voice` for a local candidate using a verified pre-staging pack. The official path either regenerates voice from pinned originals or downloads and verifies the published ZIP. Conversion intermediates are temporary. The pinned source cache remains available for retries. A saved official plan can be built locally with `python -m tools.packaging.release build PLAN.json OUTPUT`. Compatible reuse through GitHub CLI requires access to the repository. Verify and extract an already downloaded archive with `python -m tools.packaging.release unpack-voice RELEASE.json VOICE.zip OUTPUT/voice`.

To check the resulting installer, use the test-account setup in [Build](BUILD.md#test-entry-points) and run `python -m tests.integration.check_release_install scratch/local-release/assets v2026-12-04-00 scratch/local-release-check`. This compares installed and portable files, synthesizes Mandarin on CPU and exercises update and rollback fixtures.

The [Mambo input lock](../tools/conversion/mambo-inputs.json) records the v1.2.1 Mambo checkpoints, reference and transcript from Tsukimisaka/MamboTTS, the pinned Genie ONNX inputs, GPT-SoVITS CPU reference weights and g2pW, and the template, oracle and dictionary source revisions. The [voice record](voices/mambo.txt) and [runtime notices](notices/Voice-and-runtime.txt) track code, model and recording provenance separately. [Model preparation](MAMBO.md) documents the graph transformations and physical accelerator gates. The release path captures native CPU tensors, compares against the upstream CPU reference, specializes the same graphs and runs final real-Mandarin parity checks. Releases retain the conservative encoder and the existing packed FP16 and sampler configuration.

The official workflow pins the source, model resources, Actions, conversion packages, Rust compiler and Cargo dependencies. The hosted Windows image, SDK and redistributable servicing versions can change. Validation compares payload integrity and inference behavior. Build processes use a fresh stage and may produce different binary or archive bytes on different hosts. Keep the temporary directory creation before loading the CPU oracle's scientific Python dependencies. A clean checkout has no pre-existing conversion temp directory.

## Version and compatibility

The public version is `vYYYY-MM-DD-NN`, with a UTC date and a two-digit sequence from `00` through `99`. Classic and Studio show it in About. The shared service includes it in `GET /health`, and Setup records it in Windows Installed Apps. Tauri tooling uses numeric SemVer `YYYY.MMDD.N` and Windows numeric resources use `YYYY.MMDD.N.0`. For example, `v2026-12-04-09` maps to `2026.1204.9` and `2026.1204.9.0`. Studio's Windows version strings use the numeric tooling value. Ordinary builds report `dev`, with numeric version zero.

For a change that requires a new distributed voice, append a block to [VOICE_BREAKPOINTS.txt](../VOICE_BREAKPOINTS.txt) in the same commit as the change.

```text
[Breakpoint]
Parent-Commit: <full SHA from git rev-parse HEAD before committing>
Commit-Message: Adopt the approved voice weight revision
Reason: The official weight revision changed.
```

Field values are provenance. History checks compare the effective sequences and verify that every inherited sequence is a prefix on every Git parent edge, including merged intermediate commits. Blank lines, comments, surrounding whitespace and field order within a record carry no meaning. The compatibility ID is lowercase SHA-256 of UTF-8 compact JSON containing an array of records, with each record represented as `[Parent-Commit, Commit-Message, Reason]` in that order. Unicode stays literal and the JSON has no trailing newline. The empty sequence hashes `[]`. Reordering, changing, or removing earlier records fails the release. A changed declared source requires a breakpoint in the same commit. Once a release exists, its commit must be an ancestor of the candidate.

## Packages and installation

| Asset suffix after `Manbolize-<version>-` | Contents and use |
| --- | --- |
| `setup.exe` | Per-user NSIS installation, repair or complete upgrade. Use an empty directory for a new install or an identified CalVer directory for an upgrade. |
| `portable.zip` | Complete runnable `Manbolize/` directory. Extract into a fresh location. |
| `update.exe` | All application files. Close both GUIs and select a compatible CalVer directory, including an extracted portable installation. Intermediate updates can be skipped. |
| `voice.zip` | Standalone `voice/` tree on the first release and after every new breakpoint. |
| `voice-ref-<voice-version>.txt` | On a compatible release, names and links directly to the release containing the actual voice ZIP. |
| `release.json` | A versioned schema for the release and its assets. |

Setup verifies its payload before making changes. An update verifies the existing voice identity, file sizes and SHA-256 digests. Missing, unidentified and incompatible data require the complete package. Installers journal the replacement of owned files, check for running applications, preserve user-created files and remove obsolete owned files. The process check must find the native x64 apps from the x86 Setup stub, including a Classic process running the listener. If an installation is interrupted, run the same installer again to recover the file set. Setup errors in silent mode are recorded in `%TEMP%\Manbolize-<version>-<mode>-error.log`.

Studio workspaces and takes live in `%LOCALAPPDATA%\local.easymanbo.studio\workspaces`, independently of all package inventories. Application updates, voice replacement and uninstall leave this directory available to Studio. The workspace schema and take provenance are separate from the released voice compatibility ID. See [workspace data](ARCHITECTURE.md#user-data-format).

`application.json` at the root carries `schema_version`, application `version` and `commit`, `voice_compatibility_id` and the application inventory. `voice/release.json` carries `schema_version`, actual voice `version` and `commit`, `compatibility_id` and its inventory. Inventories map relative filenames to `[byte size, SHA-256]`. The directory-local voice inventory excludes its own metadata. `files.json` is the composite profile inventory used by the existing engine and picker. A compatible update regenerates the composite inventory while preserving all installed voice files and their metadata.

Schema 1 release JSON exposes application `version` and `commit`, a `voice` object with the actual voice identity, `new_package` and its direct ZIP `asset`, and an `assets` object keyed by `setup`, `portable`, `update` and either `voice` or `voice_ref`. Asset descriptors contain `name`, `url`, byte `size` and lowercase `sha256`. Full SHAs identify Git commits. The release JSON has no self checksum. A future client can compare the installed voice compatibility ID with the release ID and check the downloaded asset hashes.

## GitHub Actions

[Manbolize release](../.github/workflows/release.yml) runs on the default branch daily at 09:00 UTC and through **Run workflow**. Both triggers freeze the triggering SHA and use the latest published official CalVer and its resolved tag as the baseline. An unchanged commit exits after discovery. The workflow reserves an unused daily sequence across tags and releases, including drafts, then builds on hosted Windows without accelerator requirements. New voice intervals run conversion. Compatible releases validate and unpack the existing published ZIP. Missing or mismatched assets stop packaging.

Discovery needs visibility into draft releases and publication needs tag and release write access. The Windows build job has read access. Publication verifies the generated inventory, creates a tag for the frozen commit, uploads to a draft, compares the uploaded assets and publishes. Failed drafts and their tags reserve their versions. A subsequent run compares against the last published release and can retry the same candidate under a free version.

GitHub can give a draft's assets temporary `untagged-…` download URLs. The publisher checks the draft's filenames, upload state, sizes and available SHA-256 digests. The release JSON uses the final CalVer download URLs, which the workflow checks when loading a published release. After a publish code fix, start a new workflow run on the fixed commit. A rerun of an old job uses its original commit and version.

For the first release, obtain and record public redistribution clearance for the complete voice, including the source checkpoints, derived weights and reference recording. Project-use authorization alone leaves public redistribution unresolved. Enable GitHub Actions and permit the workflow's `GITHUB_TOKEN` to create the CalVer tag and release under the repository and organization rules. After reviewing the input lock and rights record, compute and set the repository Actions variable `MANBOLIZE_VOICE_RIGHTS_SHA256`.

```powershell
python -c 'from tools.packaging.github_release import approval_digest; print(approval_digest())'
```

The approval digest combines the SHA-256 of the rights text and input lock with LF line endings. Refresh approval when either changes.

Once the workflow is on the default branch and approval is in place, open **Actions → Manbolize release → Run workflow** on that branch, or let the next schedule run it. Inspect the resulting tag, five assets and release notes. The [GitHub release API](https://docs.github.com/en/rest/releases/releases) describes draft visibility and the publication fields.

## Historical package validation

The E30 long-manuscript and first dual-interface packages are reference points for [historical performance measurements](PERFORMANCE.md#historical-native-baselines). Their development-host installer checks matched the portable payload in a Unicode destination, rejected an occupied destination and preserved the user's exported WAV on uninstall.

| Baseline | Setup SHA-256 | Portable ZIP SHA-256 |
| --- | --- | --- |
| E30 at `73bed8d` | `4f79c4619c46e320861316501acf20a6bcc403b64288776531a83b739d8bfb73` | `b18810243233597e96d96225f3fa86f54bad6ba13176fd0d2f075f70d0424993` |
| Dual-interface at `3654f95` | `4dfacedbb1fbfa33f31e1575205e136dd8eeab6038282de9bfb96c7ec5903a45` | `b5d7232b6cc957fb4d34e9216856ca8faadb7c11df6e08180ec48b4229c09031` |

E26 retained NSIS zlib and ZIP Deflate. Solid LZMA saved 29,628,660 bytes and increased silent installation time from 8.85 s to 110.03 s, above the 20 s allowance for added time. To repeat the comparison, stage a common payload and change only NSIS to `SetCompressor /FINAL /SOLID lzma` for the alternate installer. Time silent installs into separate Unicode destinations and compare SHA-256 for every installed file.

The CalVer rehearsal at `cf228fa` tested a skipped-sequence update, running-process refusal, locked-file rollback, obsolete-file removal and preservation of existing voice files and user settings. The first public release built from `8ca91e9361852019e958e6c186f34fc2e8dc87c8` passed the hosted Windows Mandarin CPU installation check. Its release JSON provides the asset identities and hashes. [Manbolize v2026-12-04-01](https://github.com/hsfzxjy/Manbolize/releases/tag/v2026-12-04-01)
