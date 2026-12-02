# Current state

Working Preview installer and ZIP in dist. Generic GPT-SoVITS v2 with an original synthetic Mandarin reference. Character-specific permissions still blocked. The fixed FP16-storage voice is the conservative default. W8 is separately tested. Do not deploy INT4.

E05 through E07 in EXPERIMENTS.md cover physical GPU/NPU parity, Win32 and HTTP, fixed-voice reduction and quantization. Both staged candidates generated speech. The packaging round trip and independent upstream v2 reference comparison are in progress. Next run the installer in a fresh repository-local Unicode path, verify contents and uninstall preservation. Then compare official v2 and native pronunciation and test activation PTQ using real input tensors. Source data, environment, temporary files and artifacts are repo-local. Clean Windows and human listening require separate acceptance.

Recovery: inspect Git, artifacts/distribution.log, artifacts/reference-data.log, .cache/models and dist. Use tools/bootstrap.py --installer, reference_data.py, stage.py and distribute.py as documented. Confirm process ownership before retrying a partial download. No release published.

E08/E09 PASS installer round trip; both activation QDQ configurations rejected. Independent official v2 reference downloaded and running locally with strict checkpoint loading. Next check exported positional indices on captured real feeds, then validate any improved variant before changing release selection. Conservative installer in dist/EasyManbo-Preview-Setup.exe stays usable. See E08 through E10.
