"""Apply the pinned official v2 reference's generated-token boundary to the native SDK."""

import hashlib
import sys
from pathlib import Path

source, target = map(Path, sys.argv[1:])
text = source.read_text(encoding="utf-8")
if (
    hashlib.sha256(text.encode()).hexdigest()
    != "3c15b73c13e9bf470facdec8bfb428c40e4b5750806d4d7389c955eff109e007"
):
    raise ValueError("Unexpected pinned t2s.cpp")
start = text.index("    // 上游：`y[0, -1] = 0`")
end = text.index("    return result;", start)
text = (
    text[:start]
    + """    // 20240821v2 infer_panel_naive returns y[:, :-1] and idx-1.
    // The first draw is the prefill, followed by one draw per stage execution.
    // On immediate stop, return just the generated prefill instead of the reference.
    if (executions > 0 && state.tokens.size() >= static_cast<std::size_t>(executions) + 1) {
        auto last = state.tokens.end() - 1;
        auto count = std::max(1, idx);
        result.semantic_tokens.assign(last - count, last);
    }
"""
    + text[end:]
)
target.write_text(text, encoding="utf-8")
