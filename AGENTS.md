# Agent instructions

## Mission and priorities

Build and ship a compact, native-looking, local Windows TTS application for Intel AI PCs, based on GPT-SoVITS and initially focused on a Mambo voice. Read `docs/MISSION.md` first. Treat product requirements there as authoritative; proposed implementation details in other documents are hypotheses to validate, not mandatory architecture. Do not turn this into a general AI platform.

Use this priority order when tradeoffs arise: correctness, voice fidelity and safe/reliable installation are gates; then achieve demonstrable GPU/NPU cooperation and minimize the complete distribution footprint; then optimize latency, memory and usability. A working product is more valuable than an unfinished ambitious architecture. Preserve the best tested baseline at all times.

## Execution policy

- Work autonomously through `docs/ROADMAP.md`. Adapt sequencing, split tasks and prune dead ends based on evidence. Prefer short vertical slices; make a release candidate early rather than waiting for every experiment.
- Research existing GPT-SoVITS implementations, model families, licenses and runtime capabilities before reinventing them. Pin source revisions, model hashes and versions. Verify compatibility on real inputs, not just a successful export.
- Start by detecting the actual host, tools, GPU/NPU model, drivers, memory and free disk. If hardware is unavailable, do all feasible work and leave executable hardware validation scripts. Never equate compilation, emulation or fallback with execution on physical hardware.
- Quantization is explicitly authorized and encouraged. Explore weight-only, activation, mixed-precision and per-component quantization where applicable. Compare actual packed footprint, quality, throughput and device execution. No arbitrary target should force loss of voice quality.
- Keep the architecture small. Prefer a single executable/process and shared engine when practical. Native Windows widgets or a lightweight native-looking UI; no Electron or mandatory Python/PyTorch/CUDA at end-user runtime unless the owner explicitly changes the product requirement. Development-time Python is acceptable.
- No mandatory online inference, telemetry, account, background service, model registry, microservices, database, generic plugin framework or training UI. Add features only when directly serving the mission.
- Use lawful sources. Check separate code, weights, reference audio and redistribution terms; record provenance. Do not ship unverified or unlicensed voice assets. Never circumvent access restrictions. Avoid misleading endorsement or impersonation claims.
- Do not make privileged OS changes, install drivers, expose HTTP externally, spend money, upload private inputs, publish releases or push to remotes without authorization. Work inside this repository; use temporary directories for tests. Ask only for an essential blocked permission or decision; otherwise continue other useful work.

## Development discipline

- At project initialization, select the build system and establish formatting/linting rules for every source language in use. Run formatting and relevant tests before commits; record any tests that cannot run and why.
- Favor maintainable simple implementations over speculative abstraction. Avoid broad rewrites unless measurements justify them. Use pinned reproducible build and conversion commands; separate development dependencies from distribution artifacts.
- Validate against upstream reference behavior. Use real nontrivial Chinese inputs, fixed seeds where applicable, stage-level checks, and regression fixtures. Never optimize by silently dropping required functionality or hiding files in caches.
- Keep a minimal working tree; model weights, large generated files, credentials and machine-specific artifacts must not be committed. Commit small coherent changes locally if Git is available; initialize a local repository if needed. Never overwrite existing user work or rewrite history.
- Release artifacts require actual verification. Clearly distinguish PASS, FAIL, SKIP, BLOCKED and NOT RUN; never fabricate results. Keep benchmark numbers tied to hardware, settings and exact artifacts.

## Continuity protocol (including context compaction)

1. On session start or resumption, read this file, `docs/MISSION.md`, `docs/ROADMAP.md`, `worklog/STATE.md`, and the latest relevant decision/experiment records; inspect Git status and recent commits.
2. Before a risky or lengthy operation, persist its objective, expected evidence, command or script, and recovery plan. Make downloads/builds restartable when feasible.
3. After each meaningful work unit, write durable outcomes and exact reproduction commands to `worklog/EXPERIMENTS.md` or linked per-experiment records, important decisions to `worklog/DECISIONS.md`, and update `worklog/STATE.md` with current milestone, last verified result, blockers and next actionable task. Record a checkpoint before context is likely to be compacted, not after.
4. On interruption, resume from files and actual repository state, not the conversation summary. Check partially completed operations and avoid re-running costly experiments unless necessary. Keep STATE concise and current; logs may grow.
5. Once the initial product works, continue evidence-driven improvement until a sensible stop: no more materially useful, feasible work or a genuine external blocker. Never stop merely because the original milestone list is exhausted. Do not loop indefinitely on trivial edits, repeated tests or speculative features. The owner wants sustained productive work, not token consumption for its own sake.

If execution limits prevent more work, leave the latest checkpoint and a release/readiness summary. Do not claim to keep running in the background or automatically resume after a platform limit.
