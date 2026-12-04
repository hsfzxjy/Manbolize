# 007 Reproducible builds and CalVer releases

Status: In Progress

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
- Next action: rerun the clean candidate from the corrected commit in a new output directory, check both GUIs and paired synthesis and complete the artifact review. Keep the cold cache and logs for recovery.
