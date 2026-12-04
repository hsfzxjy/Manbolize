# 007 Reproducible builds and CalVer releases

Status: Completed

## Objective and scope

Build the native application and Studio once per release. Ship a complete installer and portable ZIP, a compatible application-only update, and a new or referenced voice ZIP. Allocate releases from the default branch and leave automatic updating to a later milestone.

## Acceptance and plan

- Validate CalVer ordering, version injection, default-branch publication, unchanged-commit skips and append-only breakpoint history using synthetic Git repositories and release fixtures.
- Recreate the selected Mambo voice from pinned inputs with CPU-only conversion and compare it with the verified distribution. Keep physical GPU and NPU validation executable separately.
- Verify the published and installed inventories, download and reuse the exact compatible ZIP, and exercise setup, portable, compatible update and replacement against isolated locations with Mandarin synthesis and the loopback API.
- Verify CI syntax and publication preconditions locally. Live dispatch and publication require authorization. Public redistribution must have documented approval for checkpoints and recordings.
- Review the entire artifact tree after integration, preserve useful baselines and record the cleanup and post-cleanup checks.

## Progress and decisions

- Started from clean `master` at `12a1268dbd9e82b96eeec5f9880522853a109d65`. The remote default branch is `master`. There are no local release tags or existing Actions definitions.
- The verified baseline is `artifacts/manbolize-rebrand/Manbolize-Mambo` (59 files, including 18 voice files). Its ZIP and Setup are 813,545,786 and 811,725,208 bytes. Preserve this baseline and the prior rollback in `dist/`. A CPU API baseline run is underway in `scratch/calver/baseline-cpu`.
- The shipped pack uses MamboTTS v1.2.1 and the conservative encoder. Conversion already uses pinned upstream resources, but captures are currently coupled to the physical Intel gate, and packaging adds three dictionaries under `voice/`. NSIS only accepts empty directories. Native, Studio and Setup contain static version fields.
- The request gives both 09:00 UTC and a 09:30 UTC cron example. Use 09:00 UTC, which the trigger requirement and definition of done both specify.
- Implemented the compatibility and packaging tools, CPU-only voice build, NSIS transaction, and hosted release workflow. The warm conversion used a fresh work directory and reproduced the established model, dictionary and reference-audio bytes. Only the source rights text differed before packaging. The independent oracle matched prompt codes and phones with final encoder relative L2 below 0.000263.
- The baseline passed the CPU HTTP check. A staging candidate passed CPU and physical GPU/NPU HTTP tests with 11 NPU and 9 GPU calls and no fallback. Fixed a Setup error caused by the 32-bit Windows PowerShell module path by using .NET SHA-256. Fresh NSIS setup and portable inventory comparison then reached successful Mandarin HTTP synthesis in a Unicode path.
- An isolated clone at `scratch/calver/clean` acquired fresh native source archives, original Mambo checkpoints and the pinned Hugging Face inputs. The clean Python dependency installation produced a Windows wheel for jieba-fast.
- The first isolated build compiled native and Studio from a fresh Cargo cache and Rust 1.100.0, then converted the original models and produced CPU captures. The first oracle process failed while importing SciPy because `.cache/tmp` did not exist. Create it before importing the oracle stack and retry the full candidate. Installer fixtures passed compatibility refusals, locked-file rollback and complete replacement. Fixed Studio's About dialog opening asynchronously and updated its integration check to verify the displayed and HTTP version.
- The corrected clean command `python -m tools.packaging.release local v2026-12-04-00 artifacts/cold-verified` passed from `377d83e` using the acquired inputs in the isolated checkout. The final CPU comparison matched phone IDs and prompt codes. Isolating the oracle frontend in a fresh work directory reproduced all six saved conditioning arrays.
- Five seed-4177 holdouts matched the rebrand baseline byte for byte. Classic passed portable export, cancellation, playback and concurrent HTTP. Studio verified the About and HTTP CalVer, playback, seeking, export and close with 5 NPU and 4 GPU calls.
- Fixed a native-process detection gap in the x86 installer stub. The retest refused an update while the x64 program's HTTP listener was active, then upgraded v00 directly to v02 after exit. All selected voice hashes and user settings were preserved, and the updated application synthesized Mandarin.

## Validation and results

| Check | Evidence |
| --- | --- |
| Release policy and CI | PASS. Nine tests cover UTC allocation and exhaustion, tag and draft collisions, unchanged skips, amended messages, branch merges, source changes, transient or reordered breakpoints, direct compatibility reuse, invalid ZIP paths and failed draft inventory. actionlint 1.7.12 validated the workflow. |
| Cold acquisition and conversion | PASS. The isolated clone started with an empty project resource cache, a new Python 3.12.10 environment and a new Cargo cache. It verified the Mambo archive, the pinned Genie and CPU-oracle inputs, and the Gyan FFmpeg 9.1 full archive. The initial failure and full retry are recorded above. The generated graphs, weight files, dictionary data and recording match the selected baseline. |
| Runtime versions | PASS. Classic and the shared DLL expose public CalVer in their version resources. Studio used the ordered numeric Windows version and matched its About and loopback API strings to the public version. |
| Final installer and portable inventory | PASS. `tests.integration.check_release_install` installed the final v00 candidate in a Unicode path, matched installed file hashes against the portable ZIP, synthesized on CPU, refused update of the running application, and removed the test installation. Its update fixtures also passed with paths relative to the checkout. |
| Mandarin and device execution | PASS. CPU made 9 CPU-only requests and zero accelerator calls. The matched Intel HTTP package made 11 NPU and 9 GPU calls with no fallback. Classic and Studio both synthesized and played Mandarin from portable staging. The CPU release-conversion gate made zero accelerator calls. |
| Voice fidelity | PASS. All five held-out seed-4177 WAVs matched the baseline. The separate repeated multi-segment case also matched across the baseline and candidate. Final text encoder relative L2 was below 0.000263 against the independent reference. |
| Application-only upgrade | PASS. The real v00-to-v02 upgrade refused an active process, preserved every installed voice SHA-256 and user settings, then synthesized over HTTP. NSIS fixtures exercised a skipped sequence, missing and unidentified voice, incompatible rejection, rollback on a locked file, obsolete-file removal, portable update, complete replacement and uninstall. |
| Compatible voice reuse | PASS. A simulated release downloaded the selected first-version ZIP through the downloader interface, verified the ZIP and payload and generated a 473-byte direct reference. There were zero public Manbolize releases when checked, so there was no live release asset to reuse. |
| Static and native probes | PASS. Ruff lint and formatting, Cargo formatting, JavaScript syntax, Git whitespace, the 40,000-task scheduler probe and RIFF/RF64 recording checks passed. |

Live GitHub Actions execution and public distribution are pending authorization and the separate Mambo rights grant. Independent installation on a fresh Windows host remains unverified. See [Release engineering](../RELEASE.md) for the first-release configuration.

The final local candidate uses the corrected source at `cf228fa13daa243cd26e21cbdceb48fd5facdcf1` and the voice rebuilt from the isolated downloads. Its voice payload matches the complete cold run. The stand-alone ZIP gained the final build's own commit identity, as required.

| Asset | Bytes |
| --- | ---: |
| `Manbolize-v2026-12-04-00-setup.exe` | 811,748,150 |
| `Manbolize-v2026-12-04-00-portable.zip` | 813,562,096 |
| `Manbolize-v2026-12-04-00-update.exe` | 31,912,840 |
| `Manbolize-v2026-12-04-00-voice.zip` | 781,417,626 |
| `Manbolize-v2026-12-04-00-release.json` | 1,951 |

## Artifact review

The review found no tracked files in `artifacts/`. Cleanup removed the superseded warm CalVer fixture, regenerated Mambo fixed and acoustic intermediates, the rejected W8 package, old installer test directories and the rebrand's temporary browser profile. The cold fixed and acoustic inventories differ only in historical rights text, which was retained separately. The only model difference between the rejected W8 and promoted voice is its RoBERTa graph. Its exact graph survives in `artifacts/quant/roberta-int8.onnx`, and the removed ZIP's inventory and the prior installer result files are retained with the validation logs. The preview checked every named path and its descendants for reparse points. The working Mambo profile, both formant profiles, E30 and rebrand rollbacks, oracle and paired captures, quantization reports, and user-owned material remain available.

The whole tree went from **16,923,185,651** to **11,163,550,756** logical bytes. The 17 reviewed targets reclaimed **5,759,634,895** logical bytes. Measured free space on D: increased by **5,760,409,600** bytes during deletion. The final candidate under `artifacts/release-v2026-12-04-00` was present during both measurements.

This revises 005's decision to retain the converted fixed and acoustic Mambo intermediates and the corrected W8 distribution. The now-tested cold conversion reproduces those intermediates. The W8 comparison can be reconstructed using the retained encoder and baseline. The baseline installers, prepared profiles, original inputs, reports, failure logs and snapshots with continuing value were retained. Exact cleanup targets and retired inventories are under `scratch/calver`.

Post-cleanup checks verified every final distribution asset against release JSON, extracted and verified the standalone voice archive, and rechecked the retained encoder and prepared profile. The physical semantic-boundary gate passed with 7 NPU and 6 GPU calls and no fallback. The final package also passed the CPU HTTP smoke with 9 requests and no accelerator calls. The final installer and update test ran again from the retained artifact directory.
