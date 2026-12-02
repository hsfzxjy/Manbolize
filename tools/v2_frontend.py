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
target.write_text(text, encoding="utf-8")
