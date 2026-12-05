#include <algorithm>
#include <filesystem>
#include <openvino/openvino.hpp>

#include "segment_context.hpp"
#include "speech.hpp"
namespace {
ov::Core& core() {
    static ov::Core c;
    return c;
}
using namespace genie;
using Specs = std::vector<TensorSpec>;
ElementType kind(const ov::element::Type& type) {
    if (type == ov::element::i64) return ElementType::Int64;
    if (type == ov::element::f32) return ElementType::Float32;
    throw std::runtime_error("Unexpected accelerator tensor type.");
}

class IntelSession final : public ModelSession {
    std::string path_;
    bool bert_;
    Devices& devices_;
    SessionConfig config_;
    Specs in_, out_;
    ov::CompiledModel compiled_;
    std::mutex run_mutex_;
    std::unique_ptr<ModelSession> cpu_;
    bool disabled_ = false;
    std::vector<Tensor> fallback(const TensorFeed& feed) {
        if (!cpu_) cpu_ = create_session(path_, config_);
        return cpu_->run(feed);
    }

   public:
    IntelSession(std::string path, bool bert, Devices& devices, const SessionConfig& config)
        : path_(std::move(path)), bert_(bert), devices_(devices), config_(config) {
        auto model = core().read_model(path_);
        if (bert_) {
            std::map<size_t, ov::PartialShape> shapes;
            for (size_t i = 0; i < model->inputs().size(); ++i) shapes[i] = {1, 64};
            model->reshape(shapes);
        }
        compiled_ =
            bert_ ? core().compile_model(model, "NPU")
                  : core().compile_model(model, "GPU", ov::hint::inference_precision(ov::element::f32));
        const auto actual = compiled_.get_property(ov::execution_devices);
        const std::string expected = bert_ ? "NPU" : "GPU";
        if (actual.size() != 1 || !actual.front().starts_with(expected))
            throw std::runtime_error("Unexpected execution device for " + expected);
        for (auto p : compiled_.inputs())
            in_.push_back({p.get_any_name(), kind(p.get_element_type()), {}});
        for (auto p : compiled_.outputs())
            out_.push_back({p.get_any_name(), kind(p.get_element_type()), {}});
    }
    const Specs& inputs() const override { return in_; }
    const Specs& outputs() const override { return out_; }
    const std::string& model_path() const override { return path_; }
    std::vector<Tensor> run(const TensorFeed& feed) override {
        std::lock_guard run_lock(run_mutex_);
        manbolize::SegmentContext::check();
        size_t length = bert_ ? feed.front().second.ints().size() : 0;
        if (length > 64) {
            std::lock_guard g(devices_.mutex);
            devices_.fallback = "RoBERTa exceeded the 64-token bucket. CPU handled the segment.";
        }
        if (disabled_ || length > 64) return fallback(feed);
        try {
            auto req = compiled_.create_infer_request();
            for (const auto& [name, t] : feed) {
                if (bert_) {
                    if (t.ints().size() != length)
                        throw std::runtime_error("Invalid text encoder shape.");
                    ov::Tensor padded(ov::element::i64, {1, 64});
                    auto data = padded.data<int64_t>();
                    std::fill_n(data, 64, 0);
                    std::copy(t.ints().begin(), t.ints().end(), data);
                    req.set_tensor(name, padded);
                } else {
                    ov::Shape shape(t.shape().begin(), t.shape().end());
                    auto type = t.type() == ElementType::Int64 ? ov::element::i64 : ov::element::f32;
                    req.set_tensor(name,
                                   ov::Tensor(type, shape, const_cast<std::byte*>(t.bytes().data())));
                }
            }
            req.infer();
            std::vector<Tensor> values;
            for (size_t i = 0; i < out_.size(); ++i) {
                auto t = req.get_output_tensor(i);
                auto s = t.get_shape();
                Tensor::Shape shape(s.begin(), s.end());
                if (bert_) shape.at(0) = static_cast<int64_t>(length) - 2;
                values.push_back(Tensor::from_raw(out_[i].type, shape, t.data()));
            }
            if (bert_)
                ++devices_.npu_runs;
            else
                ++devices_.gpu_runs;
            if (auto* context = manbolize::SegmentContext::current) context->used_accelerator = true;
            return values;
        } catch (const std::exception& e) {
            {
                std::lock_guard g(devices_.mutex);
                devices_.fallback = e.what();
            }
            disabled_ = true;
            return fallback(feed);
        }
    }
};
}  // namespace
void enumerate(Devices& d) {
    try {
        auto list = core().get_available_devices();
        std::lock_guard g(d.mutex);
        for (auto& s : list) {
            if (!d.inventory.empty()) d.inventory += " / ";
            d.inventory += s;
        }
    } catch (const std::exception& e) {
        std::lock_guard g(d.mutex);
        d.fallback = e.what();
    }
}
std::unique_ptr<genie::ModelSession> intel_session(const std::string& path,
                                                   const genie::SessionConfig& config, Devices& d) {
    auto file = std::filesystem::path(path).filename();
    bool bert = file == "roberta.onnx";
    if (bert || file == "t2s_encoder_fp32.onnx") {
        try {
            return std::make_unique<IntelSession>(path, bert, d, config);
        } catch (const std::exception& e) {
            std::lock_guard g(d.mutex);
            d.fallback = e.what();
        }
    }
    return genie::create_session(path, config);
}
