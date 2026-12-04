# Milestones

| ID | Milestone | Status | Result |
| --- | --- | --- | --- |
| 001 | [Native baseline](001-native-baseline.md) | Completed | Pinned v2 reference, desktop and HTTP, physical Intel GPU and NPU. |
| 002 | [Fixed voice and packaging](002-fixed-voice-and-packaging.md) | Completed | Corrected Mambo voice and conservative per-user distribution. |
| 003 | [Long manuscripts](003-long-manuscripts.md) | Completed | Disk-backed text and audio, long-form regression gates and E30 release. |
| 004 | [Shared core and Studio](004-shared-core-and-studio.md) | Completed | Dual-interface streaming release and measured decoder improvement. |
| 005 | [Repository consolidation](005-repository-consolidation.md) | Completed | Current documentation, test layout and generated-file review. |
| 006 | [Manbolize rebranding](006-manbolize-rebranding.md) | Completed | Shared logo, two rebranded GUIs and verified local Mambo distribution. |
| 007 | [Reproducible builds and CalVer releases](007-reproducible-releases.md) | Completed | Cold voice rebuild, verified CalVer packages and a default-branch release workflow. |
| 008 | [Studio workspaces and incremental synthesis](008-studio-workspaces.md) | Completed | Persistent scripts, incremental takes, and verified Studio playback and export. |
| 009 | [Studio segment coloring](009-studio-segment-coloring.md) | Completed | CSS marks color the editable text directly, including on wrapped lines. |
| 010 | [Verify GitHub release drafts](010-release-draft-verification.md) | Completed | Accept GitHub's temporary draft URLs while checking artifact integrity. |
| 011 | [Publish the first release and clean local outputs](011-first-release-and-cleanup.md) | Completed | Published v2026-12-04-01 and reclaimed 49.48 GB on D:. |

The original M00–M05 are covered by 001, M06–M09 and the shipped portion of M10 by 002, the unnumbered long-form follow-up by 003, and R00–R07 by 004. E-numbers identify measurements and remain stable in the corresponding records. Arbitrary voice import was outside the delivered portion of M10.

## Start and finish a milestone

1. Take the next unused three-digit number and copy [TEMPLATE.md](TEMPLATE.md) to `NNN-short-name.md`. Add the index row and define the scope, acceptance checks and baseline. Use `Planned`, `In Progress`, `Completed`, `Blocked` or `Superseded` in both places.
2. Work in small verifiable steps. Checkpoint significant decisions, actual results, blockers and the next action in the milestone itself. Before long or risky operations record the command, expected evidence and recovery route. Resume from the document, Git status and actual outputs.
3. Run the acceptance checks and record PASS, FAIL, SKIP, BLOCKED or NOT RUN with reasons as applicable. Move evergreen findings into the appropriate guide and leave the milestone as a historical record.
4. Review new tests, tools and artifacts for continuing value. Preserve required inputs, known-good baselines and irreplaceable evidence. Remove demonstrably obsolete generated work after checking dependencies and permissions. Record relevant cleanup and any open limitations, update the index and commit the completed work.
