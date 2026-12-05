#include "request_sampling.hpp"

#include <algorithm>
#include <fstream>
#include <iterator>
#include <limits>
#include <stdexcept>

namespace manbolize {
namespace {
// Read the protobuf wire fields used by ONNX and preserve untouched fields verbatim.
// The substitution is only used for the three exact graph digests in sampling_inputs.
uint64_t read_varint(std::string_view& bytes) {
    uint64_t value = 0;
    for (unsigned shift = 0; shift < 64 && !bytes.empty(); shift += 7) {
        const auto next = static_cast<unsigned char>(bytes.front());
        bytes.remove_prefix(1);
        value |= uint64_t(next & 127) << shift;
        if (next < 128) return value;
    }
    throw std::runtime_error("Invalid ONNX varint.");
}

struct Field {
    uint64_t number;
    std::string_view payload, raw;
};

Field field(std::string_view& bytes) {
    const auto source = bytes;
    const auto key = read_varint(bytes);
    uint64_t size = 0;
    switch (key & 7) {
        case 0:
            read_varint(bytes);
            break;
        case 1:
            size = 8;
            break;
        case 2:
            size = read_varint(bytes);
            break;
        case 5:
            size = 4;
            break;
        default:
            throw std::runtime_error("Invalid ONNX wire type.");
    }
    if (size > bytes.size()) throw std::runtime_error("Truncated ONNX field.");
    auto payload = bytes.substr(0, static_cast<size_t>(size));
    bytes.remove_prefix(payload.size());
    return {key >> 3, payload, source.substr(0, source.size() - bytes.size())};
}

void varint(std::string& out, uint64_t value) {
    while (value >= 128) {
        out.push_back(static_cast<char>((value & 127) | 128));
        value >>= 7;
    }
    out.push_back(static_cast<char>(value));
}

void message(std::string& out, unsigned number, std::string_view value) {
    varint(out, (number << 3) | 2);
    varint(out, value.size());
    out.append(value);
}

bool sampling_node(std::string_view node, const SamplingInput& spec) {
    std::string_view output, op;
    while (!node.empty()) {
        auto item = field(node);
        if (item.number == 2) output = item.payload;  // NodeProto.output
        if (item.number == 4) op = item.payload;      // NodeProto.op_type
    }
    return op == spec.op && output == spec.name;
}

std::string sampling_graph(std::string_view graph, const SamplingInput& spec) {
    std::string out;
    out.reserve(graph.size());
    size_t removed = 0;
    while (!graph.empty()) {
        auto item = field(graph);
        if (item.number == 1 && sampling_node(item.payload, spec))
            ++removed;  // GraphProto.node
        else
            out.append(item.raw);
    }
    if (removed != 1) throw std::runtime_error("Unexpected ONNX sampler.");

    // GraphProto.input -> ValueInfoProto -> TypeProto.tensor_type -> TensorShapeProto.
    // Keep the original value name so every consumer remains connected.
    std::string shape;
    auto dimension = [&](uint64_t size) {
        std::string dim(1, '\x08');  // Dimension.dim_value
        varint(dim, size);
        message(shape, 1, dim);
    };
    if (spec.classes) {
        dimension(spec.classes);
    } else {
        dimension(1);
        dimension(192);
        std::string frames;
        message(frames, 2, "frames");  // Dimension.dim_param
        message(shape, 1, frames);
    }
    std::string tensor{"\x08\x01", 2};  // Tensor.elem_type = FLOAT
    message(tensor, 2, shape);
    std::string type, value;
    message(type, 1, tensor);
    message(value, 1, spec.name);
    message(value, 2, type);
    message(out, 11, value);
    return out;
}
}  // namespace

std::string graph_with_sampling_input(const std::filesystem::path& path, const SamplingInput& spec) {
    std::ifstream file(path, std::ios::binary);
    std::string model((std::istreambuf_iterator<char>(file)), {});
    std::string_view remaining(model);
    std::string out;
    out.reserve(model.size());
    size_t graphs = 0;
    while (!remaining.empty()) {
        auto item = field(remaining);
        if (item.number == 7) {  // ModelProto.graph
            message(out, 7, sampling_graph(item.payload, spec));
            ++graphs;
        } else {
            out.append(item.raw);
        }
    }
    if (graphs != 1) throw std::runtime_error("Cannot prepare the ONNX sampler.");
    return out;
}

genie::Tensor sampling_noise(const SamplingInput& spec, const genie::TensorFeed& feed,
                             std::default_random_engine& stream) {
    // Match the pinned ORT CPU kernels. Each call constructs its own distribution.
    if (spec.classes) {
        std::vector<float> values(static_cast<size_t>(spec.classes));
        std::uniform_real_distribution<float> dist(std::numeric_limits<float>::min(), 1.f);
        for (auto& v : values) v = dist(stream);
        return genie::Tensor::from_float32({spec.classes}, std::move(values));
    }
    auto semantic = std::ranges::find(feed, "pred_semantic", &genie::TensorFeed::value_type::first);
    if (semantic == feed.end() || semantic->second.shape().empty())
        throw std::runtime_error("Missing VITS semantics.");
    const auto frames = 2 * semantic->second.shape().back();
    std::vector<float> values(static_cast<size_t>(192 * frames));
    std::normal_distribution<float> dist;
    for (auto& v : values) v = dist(stream);
    return genie::Tensor::from_float32({1, 192, frames}, std::move(values));
}

}  // namespace manbolize
