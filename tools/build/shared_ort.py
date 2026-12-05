"""Adapt the pinned Genie CPU backend for independent exact-segment calls."""

import sys
from pathlib import Path

kind, source, output = sys.argv[1:]
text = Path(source).read_text(encoding="utf-8")


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"Unexpected pinned Genie source around {old}")
    text = text.replace(old, new)


if kind == "config":
    replace("struct SessionConfig {", "struct SessionConfig {\n    bool request_sampling = false;")
elif kind == "backend":
    replace(
        '#include "genie/session.hpp"',
        '#include "genie/session.hpp"\n#include "request_sampling.hpp"\n#include "segment_context.hpp"',
    )
    replace(
        "            session_ = std::make_unique<Ort::Session>(shared_env(), model_fs.c_str(), options);",
        """            if (config.request_sampling) {
                for (const auto& spec : manbolize::sampling_inputs) {
                    if (model_fs.filename() == spec.file) sampling_ = &spec;
                }
            }
            if (sampling_) {
                legacy_random_.seed(std::random_device{}());
                const auto graph = manbolize::graph_with_sampling_input(model_fs, *sampling_);
                session_ = std::make_unique<Ort::Session>(shared_env(), graph.data(), graph.size(),
                                                         options);
            } else {
                session_ = std::make_unique<Ort::Session>(shared_env(), model_fs.c_str(), options);
            }""",
    )
    replace(
        "        collect_specs();",
        """        collect_specs();
        if (sampling_) {
            if (inputs_.empty() || inputs_.back().name != sampling_->name)
                throw_error(ErrorCode::ModelLoadError, "Unexpected sampling input");
            inputs_.pop_back();  // The host supplies this input on every Run.
        }""",
    )
    replace(
        "        io_binding_enabled_ = config.enable_io_binding;",
        "        io_binding_enabled_ = config.enable_io_binding && !sampling_;",
    )
    replace(
        "        if (io_binding_enabled_ && binding_ready_",
        "        manbolize::SegmentContext::check();\n"
        "        if (!io_binding_enabled_) return run_normal(feed);\n"
        "        if (io_binding_enabled_ && binding_ready_",
    )
    replace(
        "        std::vector<Ort::Value> raw;",
        """        std::optional<Tensor> noise;
        if (sampling_) {
            auto* context = manbolize::SegmentContext::current;
            // Legacy streaming callers enter through the exclusive Speech slot.
            auto& stream = context ? context->random[sampling_->index] : legacy_random_;
            noise.emplace(manbolize::sampling_noise(*sampling_, feed, stream));
            input_names.push_back(sampling_->name.data());
            input_values.push_back(to_ort_value(*noise));
        }
        std::vector<Ort::Value> raw;""",
    )
    replace(
        "        result.reserve(raw.size());",
        "        manbolize::SegmentContext::check();\n        result.reserve(raw.size());",
    )
    replace(
        "    using Shape = Tensor::Shape;",
        "    const manbolize::SamplingInput* sampling_ = nullptr;\n"
        "    std::default_random_engine legacy_random_;\n"
        "    using Shape = Tensor::Shape;",
    )
else:
    raise ValueError(f"Unknown shared ORT generator target {kind}")

path = Path(output)
if not path.exists() or path.read_text(encoding="utf-8") != text:
    path.write_text(text, encoding="utf-8")
