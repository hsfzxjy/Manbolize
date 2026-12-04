# 003 Long manuscripts

Status: Completed

The long-form follow-up added UTF-8 file mode to Win32, disk-backed manuscript upload and PCM, RF64 export, and bounded scheduler records. The upstream request-level timing behavior truncated a long comparison around 60 seconds. The desktop engine instead verifies each completed segment and spools results in order. The HTTP watchdog resets on completed audio segments. See the current [HTTP contract](../HTTP.md).

E27–E30 verified a 605-character manuscript through Win32 and HTTP. The E30 HTTP run produced 117.03 seconds of speech with 34 physical calls on each accelerator and no fallback. Disconnecting a CPU client released its scratch files and allowed an immediate new request. The 40,000-task probe initially grew private commit by 12,632,064 bytes. The corrected scheduler removed completed records and passed the 4 MiB regression gate without growth in the final E30 check.

E30 setup matched all 54 portable files on the development host, refused an occupied path and preserved the exported WAV on uninstall. The retained baseline is `artifacts/release-e30/`. ZIP is 811,358,424 bytes, SHA-256 `b18810243233597e96d96225f3fa86f54bad6ba13176fd0d2f075f70d0424993`. Setup is 809,528,069 bytes, SHA-256 `4f79c4619c46e320861316501acf20a6bcc403b64288776531a83b739d8bfb73`.

Commits `2b74949`, `aeb9ae2`, `c24e029` and `73bed8d` contain the implementation and release handoff. See `git show d2ff00a:worklog/EXPERIMENTS.md` for E27–E30.
