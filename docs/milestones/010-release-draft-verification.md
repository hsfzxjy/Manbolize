# 010 Verify GitHub release drafts

Status: Completed

## Objective and scope

Fix the first official release's publish failure while preserving artifact integrity checks and the public asset URLs in release metadata.

## Acceptance and plan

- Reproduce the failure using a complete draft with GitHub's temporary asset URLs.
- Verify that the publisher accepts that draft and rejects missing assets, size differences and SHA-256 differences. Verify canonical asset URLs for published releases.
- Keep the verified local package and the existing GitHub draft available for recovery.

## Progress and decisions

- Local `master` was at `997a92c`, five commits ahead of the release run's `e902a3e`, with untracked attachments. No release files differed between those commits.
- [Actions run 47303878039](https://github.com/hsfzxjy/Manbolize/actions/runs/47303878039) passed the hosted Windows package build, Mandarin CPU installation check and asset upload. Publish failed in `remote_asset` after upload. The log identified the draft as `untagged-70c018aaa57ff7830f26`. The public tag `v2026-12-04-00` points to `e902a3e`, and the public release list was empty.
- GitHub draft assets can have temporary `releases/download/untagged-…` URLs. The draft verifier compared that phase's URL against the canonical published URL. No model or voice changes are required.
- `remote_asset` now applies the URL check to published releases. It validates draft filenames, upload state, byte counts and available SHA-256 digests, with an error that identifies the mismatched field.

## Validation and results

- PASS. The regression with temporary GitHub draft URLs failed before the fix and reached the mocked publish command after it. The suite also rejects missing and partially uploaded assets, size differences, SHA-256 differences, and temporary URLs on published releases. All 11 release tests, Ruff lint and formatting, actionlint and Git whitespace checks passed.
- PASS. `python -m tests.integration.run_candidate scratch/calver/final-release/Manbolize scratch/release-draft-fix/mandarin --mode cpu` synthesized Mandarin, returned the expected release version and passed the HTTP validation and contention checks. Device counters recorded nine CPU requests and zero accelerator calls.
- The artifact review covered 297 top-level entries and 2,152 files totaling 11,155,234,506 logical bytes. Prior release packages, voice profiles and Studio evidence remain useful. No obsolete outputs were identified. The new smoke evidence is under `scratch/release-draft-fix`.
- Live publication with the fix remains pending. The failed run reserved `v2026-12-04-00`. A fresh workflow run after the fix lands on `master` can allocate a free version. GitHub reruns load the original commit.
