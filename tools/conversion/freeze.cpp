// Write the exact native HuBERT input and output for a fixed v2 voice.
#include <filesystem>
#include <fstream>
#include <iostream>

#include "genie/onnx_graph.hpp"
#include "genie/reference.hpp"
#include "genie/session.hpp"

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    try {
        using namespace genie;
        const std::string root = argv[1];
        const std::filesystem::path dest = argv[2];
        std::filesystem::create_directories(dest);
        auto front = text::make_frontend(Language::Chinese);
        auto ref = load_reference(root, *front);
        std::string name = "chinese-hubert-base_weights.bin";
        auto weights = read_fp16_weights_as_fp32(root + "/models/" + name);
        SessionConfig config;
        config.intra_op_threads = 4;
        auto model = create_session(root + "/models/chinese-hubert-base.onnx", config,
                                    {{name, weights.data.get(), weights.size_bytes()}});
        auto& samples = ref.audio_16k.samples;
        auto result =
            model->run({{"input_values",
                         Tensor::from_float32({1, static_cast<int64_t>(samples.size())}, samples)}});
        if (result.size() != 1 || result[0].dim(1) != 768) return 1;
        auto write = [&](const char* file, const void* data, size_t size) {
            std::ofstream out(dest / file, std::ios::binary);
            out.write(static_cast<const char*>(data), size);
            if (!out) throw std::runtime_error("Cannot write fixture");
        };
        write("hubert-input.f32", samples.data(), samples.size() * sizeof(float));
        auto data = result[0].bytes();
        write("hubert-output.f32", data.data(), data.size());
        std::cout << result[0].shape_string() << "\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
