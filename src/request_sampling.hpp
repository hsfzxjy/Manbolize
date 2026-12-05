#pragma once

#include <filesystem>
#include <random>
#include <string>
#include <string_view>

#include "genie/session.hpp"

namespace manbolize {

struct SamplingInput {
    std::string_view role, file, hash, op, name;
    size_t index;
    int64_t classes;
};

// These are the production graph files verified in files.json before session construction.
inline constexpr SamplingInput sampling_inputs[]{
    {"t2s_first_stage_decoder", "t2s_first_stage_decoder_fp32.onnx",
     "59c269264c950af2efde30a8fffd50767a6291e4fb70a6759ac86ff04902eb47", "RandomUniformLike",
     "/RandomNormalLike_output_0_uniform", 0, 1024},
    {"t2s_stage_decoder", "t2s_stage_decoder_fp32.onnx",
     "900b56b71207f9f662d57b677e836475c06580973bc3ba694e6e097bc88ac0ba", "RandomUniformLike",
     "/RandomNormalLike_output_0_uniform", 1, 1025},
    {"vits", "vits_fp32.onnx", "2b432a9cd7bba63ec80059cb9eb8288aab583571d41a55f25d9957ab8411575e",
     "RandomNormalLike", "/vq_model/RandomNormalLike_output_0", 2, 0},
};

std::string graph_with_sampling_input(const std::filesystem::path& path, const SamplingInput& spec);
genie::Tensor sampling_noise(const SamplingInput& spec, const genie::TensorFeed& feed,
                             std::default_random_engine& stream);

}  // namespace manbolize
