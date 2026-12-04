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
text = text.replace(
    "StageState read_output(const std::vector<Tensor>& outputs,",
    "StageState read_output(auto& outputs,",
)
text = text.replace(
    "    while (executions < options_.max_iterations) {",
    """#ifdef EM_EXPERIMENTS
    const bool trial_copy = std::getenv("EASYMANBO_KV_COPY") != nullptr;
#endif
    double prepare_ms = 0, model_ms = 0, state_ms = 0;
    auto now = std::chrono::steady_clock::now;
    auto ms = [](auto time) {
        return std::chrono::duration<double, std::milli>(time).count();
    };
    while (executions < options_.max_iterations) {""",
)
text = text.replace(
    "        const auto feed = build_stage_feed(stage, state);\n"
    "        const auto outputs = stage.run(feed);",
    """        auto began = now();
        const auto feed = build_stage_feed(stage, state);
        auto bound = now();
        auto outputs = stage.run(feed);
        auto inferred = now();
        prepare_ms += ms(bound - began);
        model_ms += ms(inferred - bound);""",
)
text = text.replace(
    '        state = read_output(outputs, stage_specs, "stage decoder");\n'
    "        stopped = read_stop_condition(outputs, stage_specs);",
    """        stopped = read_stop_condition(outputs, stage_specs);
        // Moving a const Tensor copies its entire buffer. These outputs are dead after this step.
#ifdef EM_EXPERIMENTS
        if (trial_copy)
            state = read_output(std::as_const(outputs), stage_specs, "stage decoder");
        else
#endif
            state = read_output(outputs, stage_specs, "stage decoder");
        state_ms += ms(now() - inferred);""",
)
text = text.replace(
    "    result.iterations = executions;",
    """    report.record("t2s/stage_feed", prepare_ms, executions);
    report.record("t2s/stage_model", model_ms, executions);
    report.record("t2s/stage_output", state_ms, executions);
    result.iterations = executions;""",
)
text = "#include <cstdlib>\n#include <utility>\n" + text
target.write_text(text, encoding="utf-8")
