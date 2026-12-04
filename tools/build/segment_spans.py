"""Expose trimmed byte ranges from the pinned splitter without changing its decisions."""

import sys
from pathlib import Path

source, target = map(Path, sys.argv[1:])
text = source.read_text(encoding="utf-8")
for old, new in [
    (
        "std::size_t max_chars) {\n    std::vector<std::string> segments;",
        "std::size_t max_chars, std::vector<SegmentPrefix>* spans) {\n"
        "    std::vector<std::string> segments;",
    ),
    (
        "            segments.emplace_back(text.substr(begin, tail - begin));",
        "            if (spans) spans->push_back({begin, tail});\n"
        "            else segments.emplace_back(text.substr(begin, tail - begin));",
    ),
    (
        "                seg_start = last_soft_end;\n                char_count = 0;",
        "                seg_start = last_soft_end;\n"
        "                if (spans) pos = seg_start;  // Recount the Studio suffix from the cut.\n"
        "                char_count = 0;",
    ),
    (
        "SegmentPrefix complete_prefix(",
        "std::vector<std::string> split_for_synthesis(std::string_view text, std::size_t max_chars) {\n"
        "    return split_for_synthesis(text, max_chars, nullptr);\n"
        "}\n\n"
        "std::vector<SegmentPrefix> synthesis_spans(std::string_view text, std::size_t max_chars) {\n"
        "    std::vector<SegmentPrefix> spans;\n"
        "    split_for_synthesis(text, max_chars, &spans);\n"
        "    return spans;\n"
        "}\n\n"
        "SegmentPrefix complete_prefix(",
    ),
]:
    if text.count(old) != 1:
        raise RuntimeError(f"Unexpected pinned segmenter source around {old}")
    text = text.replace(old, new)
target.write_text(text, encoding="utf-8")
