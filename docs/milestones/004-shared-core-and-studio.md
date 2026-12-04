# 004 Shared core and Studio

Status: Completed

R00–R07 moved the engine, HTTP lifecycle and audio transport to a common native DLL, added Tauri Studio, enabled playback while segments synthesize, and packaged both interfaces with one voice and runtime tree. A coordinated locked Tauri 2.13 dependency graph built after an earlier mixed dependency graph failed. See [architecture](../ARCHITECTURE.md) and [performance evidence](../PERFORMANCE.md).

- E32 Studio produced first playable PCM at 2.23 s, first waveOut position at 2.32 s and completed synthesis at 10.65 s for the test utterance. Its transport passed pause, seek, cancel, retry and close. Win32 recovered from two underruns in the transport test. A separate endpoint probe correlated the first actual render signal with the WAV at 3.24 s.
- E33 removed copies during the decoder output handoff. The matched four-segment trial improved wall time from 15.56 to 12.32 s with identical WAVs. E34 also matched all five E30 seeded holdouts byte for byte. Four AR threads and ordinary output allocation remained the release defaults.
- E34 setup matched 58 files, ran both interfaces from a Unicode path with spaces, refused an occupied target, and preserved the user's export during uninstall. E36 confirmed both GUIs on a 605-character manuscript. Studio completed 34 segments and exported 155.498 s at 0.75×. HTTP advanced each physical accelerator count by 34 without fallback.
- E37 reclaimed 12.71 GB by removing superseded stages and caches after comparing manifests and contents. The current package and E30 rollback were verified after cleanup.

The promoted payload at `dist/EasyManbo-Mambo` is 952,659,665 bytes. Installed size with uninstaller was 952,716,863 bytes. ZIP is 813,501,966 bytes, SHA-256 `b5d7232b6cc957fb4d34e9216856ca8faadb7c11df6e08180ec48b4229c09031`. Setup is 811,649,410 bytes, SHA-256 `4dfacedbb1fbfa33f31e1575205e136dd8eeab6038282de9bfb96c7ec5903a45`. Verification was on the development host. Independent clean Windows installation, blinded listening and public voice redistribution rights remain open.

Relevant commits are `66d3c54`, `3654f95` and `d2ff00a`. For the recorded E31–E37 commands and raw evidence paths run `git show d2ff00a:worklog/EXPERIMENTS.md`.
