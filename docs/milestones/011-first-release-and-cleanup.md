# 011 Publish the first release and clean local outputs

Status: Completed

## Objective and scope

Publish the first official CalVer release with the draft-verification fix. Review the entire `artifacts/`, `dist/`, and `scratch/` trees after publication and reclaim space from verified obsolete output.

## Acceptance and plan

- Start from the current remote `master`, apply only the release fix and its tests and guide, and verify that the push excludes unrelated local work.
- Start a fresh default-branch Actions run. Monitor the run through publication and verify the tag, five release assets, and published metadata.
- Inventory all three output trees. Preserve the supported voice and package baselines, user-owned data, and useful evidence. Verify deletion paths, record actual reclaimed bytes, and recheck affected workflows.

## Progress and decisions

- The user authorized pushing the release-only fix and starting a run that can publish. The previous run reserved `v2026-12-04-00` at `e902a3e`. Remote `master` initially pointed to that commit, with no public release. Local `master` also contains unpublished Studio and contributor-guide commits.
- Use a separate worktree under `scratch/publish-hotfix` to apply the three release-fix files and run `python -m unittest tests.test_release` before an explicit fast-forward push. Preserve the prior draft. If dispatch becomes blocked, retain the hotfix and resume from the last Actions state. Defer deletions until the release is verified.
- The isolated tests passed. Pushed `8ca91e9361852019e958e6c186f34fc2e8dc87c8` to GitHub's `master`. The diff against `e902a3e` contains only the verifier, its tests and the release guide. The approved [workflow run 47355188033](https://github.com/hsfzxjy/Manbolize/actions/runs/47355188033) checked out the hotfix, completed planning and began the Windows build.
- Inventory all three output trees while the run builds. Studio is running from `scratch/segment-palette-stage`. Exclude that active stage and preserve local synthesis evidence. Start deletion only after verifying the published release against its metadata.
- The cleanup preview identifies 48 named targets totaling 52,236,867,121 logical bytes. Both pre-CalVer archives matched their staged trees member by member and their historic installer and ZIP digests. The local v00 rehearsal matched its metadata. Archive cold-build reports and paired seed graphs, runtimes, and inventories before removing the expanded stages. Retain the E30 rollback, the rebrand and pre-CalVer runnable stages, the verified v00 stage, original inputs, and the active Studio palette stage.
- The hosted plan, Windows build and Mandarin installation check, and Linux publish job passed. [v2026-12-04-01](https://github.com/hsfzxjy/Manbolize/releases/tag/v2026-12-04-01) was published at 22:51 China time. Its public tag points to the hotfix. The downloaded release JSON equals the hosted build manifest, and GitHub's published SHA-256 digests match all five entries. The old draft still reserves v00. An unchanged-tree merge brought the remote hotfix into local `master`.

## Validation and results

| Published asset | Bytes |
| --- | ---: |
| Setup | 811,752,722 |
| Portable ZIP | 813,562,750 |
| Application update | 31,917,384 |
| Voice ZIP | 781,417,617 |
| Release JSON | 1,951 |

The public tag is a lightweight tag at `8ca91e9361852019e958e6c186f34fc2e8dc87c8`. The [public release](https://github.com/hsfzxjy/Manbolize/releases/tag/v2026-12-04-01) appeared in the release feed. Its five published paths and SHA-256 digests matched the hosted build and the downloaded release JSON.

| Cleanup root | Before bytes | After bytes | Logical bytes removed |
| --- | ---: | ---: | ---: |
| `artifacts/` | 11,155,234,506 | 7,091,322,800 | 4,063,911,706 |
| `dist/` | 2,577,811,041 | 952,659,665 | 1,625,151,376 |
| `scratch/` | 48,810,419,150 | 2,262,615,111 | 46,547,804,039 |

Removed all 48 reviewed targets. Measured D: free space increased by **49,481,125,888 bytes** during cleanup. The runnable baselines and active Studio stage remain available. Retained the original Mambo downloads, conversion reports, release inventories, and the paired benchmark WAVs, seed graphs and executables. The before/after inventory, scripts and public verification evidence are under `scratch/release-cleanup-011`.

Post-cleanup validation matched five retained package trees against their file inventories and verified the prepared Mambo graphs and archived paired evidence. All 11 release tests passed. The retained v00 stage passed a fresh Mandarin HTTP smoke check, with nine CPU requests and zero accelerator calls. The active Studio stage and user workspaces were excluded from cleanup.
