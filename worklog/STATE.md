# Current verified release

The dual-interface Mambo release is in `dist/`. Launch `EasyManboStudio.exe` for the Studio timeline and `EasyManbo.exe` for the classic Win32 window. Both stream through one native core implementation and share one staged voice and runtime tree. The prior E30 release is available in `artifacts/release-e30/`. No remote release was made.

| Deliverable | Verification |
| --- | --- |
| Installer and portable ZIP | 811,649,410 and 813,501,966 bytes. Installed payload 952,716,863 bytes. Both installed interfaces passed from a Unicode path. All 58 payload files matched, occupied install refused, user WAV preserved on uninstall. |
| Streaming and Studio | Portable Studio's first playable PCM was 2.23 s, first audio-device position 2.32 s and full synthesis 10.65 s. Native transport test recovered two underruns; the real WASAPI endpoint probe captured the first matched signal at 3.24 s. |
| Large manuscripts | The 605-character file passed in Win32, Studio and HTTP. Studio exported 155.498 s and passed waveform coarsening. The HTTP route physically executed 34 NPU and 34 GPU stages with no fallback. |
| Fidelity and performance | All five E30 seeded holdouts were byte-identical. The matched four-segment AR optimization moved synthesis from 15.56 to 12.32 s. Conservative weights, four CPU threads and ordinary output allocation passed. |
| Cleanup | E37 removed 1,613 legacy files and 518 empty directories, freeing 12.71 GB on D:. The active and rollback packages, voice build inputs and benchmark evidence passed the integrity audit. |

See [the refactoring roadmap](../docs/REFACTOR.md), [E31–E36](EXPERIMENTS.md) for commands, artifact hashes, timing and runtime evidence, and `artifacts/refactor-studio-final/` for actual screenshots. The clean-host and blinded voice acceptance checks remain open. See [voice rights](../docs/voices/mambo.txt) for the scope of the project's authorization.
