"""Adapt the pinned Genie engine's per-utterance prefix rule to official GPT-SoVITS v2."""

from pathlib import Path
import sys

source, target = map(Path, sys.argv[1:])
text = source.read_text(encoding="utf-8")


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise RuntimeError("Unexpected pinned engine source around: " + old)
    text = text.replace(old, new)


replace("std::string(kUpstreamTextPrefix) + std::string(text)", "std::string(text)")
replace("std::string(kUpstreamTextPrefix) + segment", "segment")
replace(
    "Engine::synthesize_one(const std::string& prepared_text",
    "Engine::synthesize_one(const std::string& input_text",
)
replace(
    "    text::PhonemeSequence phonemes;",
    "    std::string prepared_text = input_text;\n    text::PhonemeSequence phonemes;",
)
replace(
    "        phonemes = frontend.convert(prepared_text);",
    """        phonemes = frontend.convert(prepared_text);
        // Official 20240821v2 adds one leading stop only for short phoneme sequences.
        if (phonemes.ids.size() < 6) {
            prepared_text = std::string(kUpstreamTextPrefix) + input_text;
            phonemes = frontend.convert(prepared_text);
        }""",
)
replace(
    "sequence, impl->reference.text);",
    "sequence, text::normalize(impl->reference.text, impl->manifest.language));",
)
# The upstream cleanup task treats a 60-second observation timeout as worker completion.
# Wait for the actual worker before closing the channel (also handles pre-start cancellation).
replace(
    "(void)Scheduler::instance().wait(task_id, std::chrono::seconds(60));",
    "while (!Scheduler::instance().wait(task_id, std::chrono::seconds(1))) {}",
)
target.write_text(text, encoding="utf-8")
