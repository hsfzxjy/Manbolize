# 001 Native baseline

Status: Completed

M00–M05 established an offline Windows GPT-SoVITS v2 engine, Win32 window and an independent loopback client. The synthetic eSpeak formant profile gave the project a lawful baseline while Mambo rights were unresolved. Commits `9d075a3`, `bbade1e`, `4d20fc2` and `ddb00db` capture the transition from bootstrap through reference alignment.

- Genie v0.5.0 at `f13a491f9307da258c1471237addd184dcf7254f` supplied the frontend and model sessions. Its upstream Windows static libraries used debug CRT and failed Release linking. Building from pinned sources and splitting oversized pinyin literals fixed the build. Genie-TTS conversion is pinned at `276da5c73bfa7aee58a3da1f2f785c53adf43979`.
- The upstream 20240821v2 oracle at `6d51ffceafbf240145619af4c92408a6e54b7924` uses the original CPU models and g2pW. Replacing one-based exported positional indices reduced matched-input encoder relative L2 from .153–.157 to about 1.8e-7 or below. Applying the reference punctuation and quiet-padding rules yielded 141 prompt codes. Fixed acoustic style reproduced reference acoustic means and log-scales within 2.57e-7. See E02–E05, E10–E12.
- Default Arc precision changed discrete prompt codes. Explicit FP32 restored exact code parity. The independently prepared formant holdouts matched all target phones and prompt tokens and measured encoder relative L2 .000731–.000928. CPU, GPU+CPU, NPU+CPU and sequential GPU+NPU+CPU all produced valid audio on the development host. See E12–E14.

Use the [formant conversion and checks](../MAMBO.md#reproduce-the-development-formant-profile). Original detailed captures and run paths are in `git show d2ff00a:worklog/EXPERIMENTS.md`.
