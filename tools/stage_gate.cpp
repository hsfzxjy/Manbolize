#include <algorithm>
// Compare real stage feeds inside a complete native request.
#include <cmath>
#include <filesystem>
#include <iostream>

#include "speech.hpp"
namespace {
using namespace genie;
class Paired final : public ModelSession {
    std::unique_ptr<ModelSession> accel_, ref_;

   public:
    Paired(std::unique_ptr<ModelSession> a, std::unique_ptr<ModelSession> r)
        : accel_(std::move(a)), ref_(std::move(r)) {}
    const std::vector<TensorSpec>& inputs() const override { return ref_->inputs(); }
    const std::vector<TensorSpec>& outputs() const override { return ref_->outputs(); }
    const std::string& model_path() const override { return ref_->model_path(); }
    std::vector<Tensor> run(const TensorFeed& feed) override {
        auto candidate = accel_->run(feed);
        auto reference = ref_->run(feed);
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
    if (argc != 2) return 2;
    try {
        Devices d;
        genie::SessionConfig config;
        config.intra_op_threads = 4;
        genie::Engine engine(
            argv[1],
            [&](const std::string& p,
                const genie::SessionConfig& c) -> std::unique_ptr<genie::ModelSession> {
                auto name = std::filesystem::path(p).filename();
                auto ref = genie::create_session(p, c);
                if (name == "roberta.onnx" || name == "t2s_encoder_fp32.onnx") {
                    return std::make_unique<Paired>(intel_session(p, c, d), std::move(ref));
                }
                return ref;
            },
            config);
        for (const char* text :
             {"重庆的银行今天几点开门？", "好！", "十二月二日下午三点，行李已经送到车站了。"}) {
            auto result = engine.synthesize(text);
            std::cout << result.semantic_tokens.size() << " tokens, " << result.audio.duration_seconds()
                      << " seconds\n";
        }
        std::cout << "NPU " << d.npu_runs << " GPU " << d.gpu_runs << " fallback " << d.fallback << "\n";
        return d.npu_runs >= 3 && d.gpu_runs >= 3 && d.fallback.empty() ? 0 : 1;
    } catch (const std::exception& e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
}
