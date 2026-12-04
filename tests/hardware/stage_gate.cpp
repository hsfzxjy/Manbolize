#include <algorithm>
// Compare real stage feeds inside a complete native request.
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>

#include "genie/t2s.hpp"
#include "speech.hpp"
namespace {
using namespace genie;
// Collect actual sampled tokens before the native decoder selects the suffix for VITS.
class Trace final : public ModelSession {
    std::unique_ptr<ModelSession> session_;
    std::vector<int64_t>& draws_;

   public:
    Trace(std::unique_ptr<ModelSession> session, std::vector<int64_t>& draws)
        : session_(std::move(session)), draws_(draws) {}
    const std::vector<TensorSpec>& inputs() const override { return session_->inputs(); }
    const std::vector<TensorSpec>& outputs() const override { return session_->outputs(); }
    const std::string& model_path() const override { return session_->model_path(); }
    std::vector<Tensor> run(const TensorFeed& feed) override {
        auto result = session_->run(feed);
        auto* y = find_output(result, outputs(), "y");
        if (!y || y->ints().empty()) throw std::runtime_error("Missing sampled token");
        draws_.push_back(y->ints().back());
        return result;
    }
};
class Paired final : public ModelSession {
    std::unique_ptr<ModelSession> accel_, ref_;
    std::filesystem::path captures_;
    int index_ = 0;

   public:
    Paired(std::unique_ptr<ModelSession> a, std::unique_ptr<ModelSession> r,
           std::filesystem::path captures)
        : accel_(std::move(a)), ref_(std::move(r)), captures_(std::move(captures)) {}
    const std::vector<TensorSpec>& inputs() const override { return ref_->inputs(); }
    const std::vector<TensorSpec>& outputs() const override { return ref_->outputs(); }
    const std::string& model_path() const override { return ref_->model_path(); }
    std::vector<Tensor> run(const TensorFeed& feed) override {
        auto reference = ref_->run(feed);
        if (!captures_.empty()) {
            auto dir = captures_ / std::to_string(index_++);
            if (!std::filesystem::create_directories(dir))
                throw std::runtime_error("Choose a fresh capture directory");
            auto save = [&](const std::string& name, const Tensor& tensor) {
                std::ofstream file(dir / (name + ".bin"), std::ios::binary);
                file.exceptions(std::ios::badbit | std::ios::failbit);
                auto bytes = tensor.bytes();
                file.write(reinterpret_cast<const char*>(bytes.data()), bytes.size());
                std::ofstream dims(dir / (name + ".shape"));
                dims.exceptions(std::ios::badbit | std::ios::failbit);
                for (auto n : tensor.shape()) dims << n << ' ';
            };
            for (const auto& [name, tensor] : feed) save(name, tensor);
            for (size_t i = 0; i < reference.size(); ++i) save(outputs()[i].name, reference[i]);
        }
        if (!accel_) return reference;
        auto candidate = accel_->run(feed);
        if (candidate.size() != reference.size()) throw std::runtime_error("Output count mismatch");
        for (size_t i = 0; i < candidate.size(); ++i) {
            auto& a = candidate[i];
            auto& b = reference[i];
            if (a.shape() != b.shape() || a.type() != b.type())
                throw std::runtime_error("Tensor contract mismatch");
            double distance = 0, energy = 0;
            if (a.type() == ElementType::Float32) {
                auto x = a.floats(), y = b.floats();
                for (size_t j = 0; j < x.size(); ++j) {
                    distance += std::pow(x[j] - y[j], 2);
                    energy += std::pow(y[j], 2);
                }
                auto rel = std::sqrt(distance / std::max(1e-12, energy));
                std::cout << outputs()[i].name << " rel_l2 " << rel << "\n";
                if (!std::isfinite(rel) || rel > 0.025) throw std::runtime_error("Float parity failed");
            } else if (!std::ranges::equal(a.bytes(), b.bytes())) {
                throw std::runtime_error("Discrete output differs: " + outputs()[i].name);
            } else
                std::cout << outputs()[i].name << " equal\n";
        }
        return candidate;
    }
};
}  // namespace
int main(int argc, char** argv) {
    const bool cpu_capture = argc == 4 && std::string_view(argv[3]) == "--cpu-capture";
    if (argc != 2 && argc != 3 && !cpu_capture) return 2;
    try {
        Devices d;
        std::vector<int64_t> draws;
        const bool trace = argc == 3 && std::string_view(argv[2]) == "--trace";
        genie::SessionConfig config;
        config.intra_op_threads = 4;
        config.enable_io_binding = false;
        genie::Engine engine(
            argv[1],
            [&](const std::string& p,
                const genie::SessionConfig& c) -> std::unique_ptr<genie::ModelSession> {
                auto name = std::filesystem::path(p).filename();
                auto ref = genie::create_session(p, c);
                if (trace && (name == "t2s_first_stage_decoder_fp32.onnx" ||
                              name == "t2s_stage_decoder_fp32.onnx"))
                    return std::make_unique<Trace>(std::move(ref), draws);
                auto captures = argc >= 3 && !trace && name == "t2s_encoder_fp32.onnx" ? argv[2] : "";
                if (cpu_capture && *captures)
                    return std::make_unique<Paired>(nullptr, std::move(ref), captures);
                if (!cpu_capture && (name == "roberta.onnx" || name == "t2s_encoder_fp32.onnx")) {
                    return std::make_unique<Paired>(intel_session(p, c, d), std::move(ref), captures);
                }
                return ref;
            },
            config);
        for (const char* text : {"窗边的雨停了。", "四月六日，他们一起出发。", "这本书有二十三页。",
                                 "重庆的银行今天几点开门？", "清晨，河边的雾散了。",
                                 "请在十二月二日下午三点，到车站的东门等我。"}) {
            draws.clear();
            auto result = engine.synthesize(text);
            if (result.audio.duration_seconds() <= 0 || result.semantic_tokens.empty())
                throw std::runtime_error("No speech produced");
            if (trace) {
                if (draws.size() < 2) throw std::runtime_error("Missing autoregressive trace");
                // Upstream infer_panel_naive returns y[:, :-1] and idx-1.
                // For normal requests the VITS input is the interior of the generated draws.
                auto first = draws.begin() + (draws.size() > 2 ? 1 : 0);
                if (!std::equal(first, draws.end() - 1, result.semantic_tokens.begin(),
                                result.semantic_tokens.end()))
                    throw std::runtime_error("VITS semantic suffix differs from the upstream boundary");
                std::cout << "Confirmed upstream boundary on " << draws.size() << " actual draws\n";
            }
            std::cout << result.semantic_tokens.size() << " tokens, " << result.audio.duration_seconds()
                      << " seconds\n";
        }
        std::cout << "NPU " << d.npu_runs << " GPU " << d.gpu_runs << " fallback " << d.fallback << "\n";
        return cpu_capture || (d.npu_runs >= 7 && d.gpu_runs >= 6 && d.fallback.empty()) ? 0 : 1;
    } catch (const std::exception& e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
