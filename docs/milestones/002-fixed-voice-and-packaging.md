# 002 Fixed voice and packaging

Status: Completed

M06–M09 and the delivered portion of M10 specialized the v2 graph for fixed voice packs, established offline per-user setup, and switched the product to the [project-authorized Mambo assets](../voices/mambo.txt). The classic picker opens prepared profiles for the current session. Generic checkpoint import and arbitrary reference conditioning were deferred.

- Freezing the fixed HuBERT output preserved all 205,056 float32 values in the initial comparison and eliminated roughly 188 MB of reference-only data. Mambo E16 verified target phones and prompt codes against the upstream reference and measured encoder relative L2 .000612–.000814, with seven physical NPU and six GPU calls.
- E21–E24 corrected categorical sampling, masked first-step EOS and excluded the EOS draw at the native decoder boundary. Mambo W8 reduced the ZIP by about 281 MB. Ten of eleven seeded pairs were byte-identical. The held-out multi-segment passage changed and incurred more ASR edits, so the shipped graph stays conservative. Formant INT4, activation PTQ and decoder compression outcomes are summarized in [Performance](../PERFORMANCE.md#compression-evidence).
- E26 retained zlib for NSIS and Deflate for ZIP. The LZMA trial saved 29,628,660 bytes and added 101 seconds to the test installation, above the 20-second allowance. Zlib installed in 8.85 s and solid LZMA in 110.03 s. Both matched the full 54-file payload. The trial timed the silent NSIS call against isolated Unicode targets and compared SHA-256 for every installed file. Its definition changed only the compressor to `SetCompressor /FINAL /SOLID lzma` for the comparison.

Relevant commits include `13d613e`, `fd5615c`, `c367fd6`, `4e7ffda`, `723bfc6` and `0e92990`. The [model workflow](../MAMBO.md) reproduces the shipped fixed pack. See `git show d2ff00a:worklog/EXPERIMENTS.md` for E04, E07–E09, E13 and E15–E26. Blinded listening and independent clean-host installation remain open.
