# Current state

1. **Mambo integration passed locally.** Project-authorized v1.2.1 checkpoints and reference are integrated in artifacts/mambo-v2. E16 records upstream verification, real GPU/NPU execution, quality measurements and real GUI/HTTP WAVs. Pilot staging lives in dist/EasyManbo-Mambo-Pilot until final cleanup.
2. **In progress — desktop polish and shared speed.** Integrate pinned native Sonic (pitch-preserving tempo, bypass at 1×). Implement and exercise the native speed selector, text count, duration, stop/play, invalid speed handling and real HTTP speeds.
3. **Pending — guest guides.** Chinese README.md and English README.en.md. Update API and build docs to match the tested Mambo edition.
4. **Pending — dist cleanup.** Old E15 fallback setup must be preserved under artifacts. Remove only verified generated candidates, keep latest tested Mambo installer and portable archive. Audit sizes and installed files before cleanup.

Source, builds, model caches, trials and output stay in this checkout. Resume from ordered list, Git and actual artifacts. Project use of the voice is authorized. General redistribution rights were not specified. Outstanding external acceptance: blind listening and clean offline Windows install on another machine; driver-level cache growth, energy and audible playback not independently measured.
