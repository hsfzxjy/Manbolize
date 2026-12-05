#include <windows.h>

#include "speech.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <sonic.h>
#include <thread>
#include <vector>

#include "genie/json.hpp"
#include "genie/onnx_graph.hpp"
#include "genie/sha256.hpp"
#include "request_sampling.hpp"
#include "segment_context.hpp"
#include "text/segmenter.hpp"

using namespace std::chrono_literals;
namespace {
using Clock = std::chrono::steady_clock;
double milliseconds(Clock::time_point start) {
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}
}  // namespace

void Speech::load(bool intel, const std::filesystem::path& index, bool studio) {
    try {
        auto start = Clock::now();
        wchar_t profile_path[32768];
        auto length = GetEnvironmentVariableW(L"MANBOLIZE_PROFILE", profile_path, 32768);
        if (length && length < 32768) profile.open(std::filesystem::path(profile_path), std::ios::app);
        enumerate(devices);
        namespace fs = std::filesystem;
        auto root = fs::absolute(index).parent_path();
        if (index.filename() != L"files.json" || GetDriveTypeW(root.root_path().c_str()) == DRIVE_REMOTE)
            throw std::runtime_error("Select files.json from a local prepared voice package.");
        auto files = genie::json::parse_file(utf8((root / "files.json").wstring()));
        if (!files.find("voice/manifest.json"))
            throw std::runtime_error("Incomplete installation manifest.");
        for (const auto& [path, meta] : files.as_object()) {
            if (!path.starts_with("voice/")) continue;
            fs::path relative(wide(path));
            if (relative.has_root_path() || relative.lexically_normal().generic_wstring() != wide(path))
                throw std::runtime_error("Invalid voice file path.");
            auto file = root / relative;
            auto& row = meta.as_array();
            if (row.size() != 2 || !row[1].is_string() || !fs::is_regular_file(file) ||
                genie::to_hex(genie::sha256_file(utf8(file.wstring()))) != row[1].as_string())
                throw std::runtime_error("Voice file damaged or missing. Extract a fresh copy: " + path);
        }
        auto need = [&](const std::string& name) {
            if (!files.find("voice/" + name)) throw std::runtime_error("Unlisted voice asset: " + name);
        };
        need("reference/audio.wav");
        need("reference/text.txt");
        need("models/vocab.txt");
        auto manifest = genie::json::parse_file(utf8((root / "voice/manifest.json").wstring()));
        auto field = [](const auto& obj, const char* key) -> std::string {
            auto v = obj.find(key);
            if (!v || !v->is_string()) throw std::runtime_error("Invalid voice manifest.");
            return v->as_string();
        };
        auto id = field(manifest, "name");
        if ((id != "formant" && id != "mambo") || field(manifest, "model_version") != "v2")
            throw std::runtime_error("This build supports prepared formant and Mambo v2 profiles.");
        if (id == "mambo") need("RIGHTS.txt");
        auto models = manifest.find("models");
        if (!models || !models->is_array()) throw std::runtime_error("Missing voice model list.");
        std::array<unsigned, std::size(manbolize::sampling_inputs)> roles{};
        std::array<bool, std::size(manbolize::sampling_inputs)> supported{};
        for (auto& model : models->as_array()) {
            auto name = field(model, "file");
            auto role = field(model, "role");
            need(name);
            if (name.ends_with(".onnx")) {
                const auto path = root / "voice" / wide(name);
                bool packed = true;
                for (const auto& ext : genie::scan_external_weights(utf8(path.wstring()))) {
                    auto filename = fs::path(wide(ext.location));
                    if (filename.has_parent_path() || filename.has_root_path() ||
                        filename.extension() != L".bin")
                        throw std::runtime_error("Invalid external weight filename.");
                    need(utf8((fs::path(wide(name)).parent_path() / filename).generic_wstring()));
                    if (studio)
                        packed &= genie::classify_external_weights(
                                      ext, fs::file_size(path.parent_path() / filename)) ==
                                  genie::ExternalWeightLayout::Fp16Packed;
                }
                for (const auto& spec : manbolize::sampling_inputs) {
                    if (role == spec.role) {
                        ++roles[spec.index];
                        supported[spec.index] =
                            name == std::string("models/") + std::string(spec.file) && packed &&
                            files.find("voice/" + name)->as_array()[1].as_string() == spec.hash;
                    }
                }
            }
        }
        genie::EngineConfig config;
        config.verify_voice_package =
            false;  // The complete package digest check above includes external weights.
        config.session.intra_op_threads = 4;
        config.session.enable_io_binding = false;
#ifdef EM_EXPERIMENTS
        wchar_t binding[3];
        config.session.enable_io_binding =
            GetEnvironmentVariableW(L"MANBOLIZE_ORT_BINDING", binding, 3) == 1 && binding[0] == L'1';
        wchar_t threads[4];
        if (GetEnvironmentVariableW(L"MANBOLIZE_ORT_THREADS", threads, 4) == 1 && threads[0] >= L'1' &&
            threads[0] <= L'8')
            config.session.intra_op_threads = threads[0] - L'0';
#endif
        config.session.request_sampling =
            studio && !config.session.enable_io_binding &&
            std::ranges::all_of(roles, [](unsigned count) { return count == 1; }) &&
            std::ranges::all_of(supported, [](bool available) { return available; });
        auto startup = profile.is_open() ? milliseconds(start) : 0.0;
        genie::SessionFactory factory = [this, intel](const std::string& path,
                                                      const genie::SessionConfig& settings) {
            auto start = Clock::now();
            auto session =
                intel ? intel_session(path, settings, devices) : genie::create_session(path, settings);
            std::lock_guard lock(profile_mutex);
            if (profile.is_open())
                profile << "{\"model\":"
                        << genie::json::Value(std::filesystem::path(path).filename().string()).dump()
                        << ",\"init_ms\":" << milliseconds(start) << "}\n";
            return session;
        };
        const auto voice_root = utf8((root / "voice").wstring());
        try {
            engine = std::make_unique<genie::Engine>(voice_root, factory, config);
        } catch (const std::exception& e) {
            if (!config.session.request_sampling) throw;
            config.session.request_sampling = false;
            engine = std::make_unique<genie::Engine>(voice_root, factory, config);
            std::lock_guard lock(devices.mutex);
            if (!devices.fallback.empty()) devices.fallback += '\n';
            devices.fallback +=
                std::string("Parallel session setup failed. Serial synthesis: ") + e.what();
        }
        request_sampling = config.session.request_sampling;
        voice_id = id;
        if (id == "mambo") voice_label = "曼波 Mambo";
        if (profile.is_open())
            profile << "{\"startup_ms\":" << milliseconds(start) << ",\"verify_ms\":" << startup
                    << ",\"engine\":" << engine->load_timing().to_json() << "}" << std::endl;
        ready = true;
    } catch (const std::exception& e) {
        load_error = e.what();
    }
}

TextReader from_text(const std::string& text) {
    return [&text, pos = size_t{}](char* out, size_t capacity) mutable {
        auto n = std::min(text.size() - pos, capacity);
        std::memcpy(out, text.data() + pos, n);
        pos += n;
        return n;
    };
}
namespace {
void check_speed(double speed) {
    if (!std::isfinite(speed) || speed < 0.75 || speed > 1.5)
        throw Failure(400, "invalid_speed", "Speed must be between 0.75 and 1.50.");
}

class PcmWriter {
    using Sonic = std::unique_ptr<sonicStreamStruct, decltype(&sonicDestroyStream)>;
    Sonic tempo;
    Recording& audio;
    const std::function<void(const short*, size_t)>& pcm;

    void append(const short* data, size_t count) {
        audio.pcm.append(data, count * sizeof(short));
        if (pcm) pcm(data, count);
    }

    void drain() {
        std::array<short, 4096> buffer;
        while (sonicSamplesAvailable(tempo.get())) {
            int n =
                sonicReadShortFromStream(tempo.get(), buffer.data(), static_cast<int>(buffer.size()));
            if (n <= 0) throw Failure(500, "tempo_error", "Incomplete tempo output.");
            append(buffer.data(), n);
        }
    }

   public:
    PcmWriter(Recording& audio, double speed, const std::function<void(const short*, size_t)>& pcm)
        : tempo(speed == 1.0 ? nullptr : sonicCreateStream(32000, 1), sonicDestroyStream),
          audio(audio),
          pcm(pcm) {
        if (speed != 1.0 && !tempo) throw Failure(500, "tempo_error", "Cannot initialize tempo.");
        if (tempo) {
            sonicSetSpeed(tempo.get(), static_cast<float>(speed));
            sonicSetQuality(tempo.get(), 1);
        }
    }

    void write(const short* data, int count) {
        if (!tempo) {
            append(data, count);
        } else {
            if (!sonicWriteShortToStream(tempo.get(), data, count))
                throw Failure(500, "tempo_error", "Cannot adjust tempo.");
            drain();
        }
    }

    void write(const genie::AudioBuffer& chunk) {
        if (chunk.sample_rate != 32000 || chunk.samples.empty())
            throw Failure(500, "invalid_audio", "Invalid audio format.");
        std::array<short, 4096> block;
        for (size_t i = 0; i < chunk.samples.size();) {
            auto count = std::min(block.size(), chunk.samples.size() - i);
            for (size_t j = 0; j < count; ++j) {
                auto s = chunk.samples[i + j];
                if (!std::isfinite(s)) throw Failure(500, "invalid_audio", "Invalid audio sample.");
                block[j] = static_cast<short>(std::lrint(std::clamp(s, -1.f, 1.f) * 32767.f));
            }
            write(block.data(), static_cast<int>(count));
            i += count;
        }
    }

    void finish() {
        if (tempo) {
            if (!sonicFlushStream(tempo.get()))
                throw Failure(500, "tempo_error", "Cannot finish tempo.");
            drain();
        }
        if (!audio.pcm.size()) throw Failure(500, "empty_audio", "Engine returned empty audio.");
        audio.finish();
    }
};

// Preserve incomplete UTF-8 scalars and unfinished sentences between reads.
class Passages {
    TextReader read;
    std::string pending;
    bool eof = false, first = true;

   public:
    explicit Passages(TextReader source) : read(std::move(source)) {}
    std::string next(const std::function<bool()>& cancelled) {
        for (;;) {
            if (cancelled()) throw Failure(408, "cancelled", "朗读已取消。");
            if (eof && pending.empty()) return {};
            std::array<char, 8192> buffer;
            if (!eof) {
                auto n = read(buffer.data(), buffer.size());
                pending.append(buffer.data(), n);
                eof = n == 0;
            }
            if (first && (pending.size() >= 3 || eof)) {
                first = false;
                if (pending.starts_with("\xef\xbb\xbf")) pending.erase(0, 3);
            }
            auto end = pending.size();
            if (!eof && end) {
                --end;
                while (end && (static_cast<unsigned char>(pending[end]) & 0xc0) == 0x80) --end;
                if (pending.size() - end > 4)
                    throw Failure(400, "invalid_text", "Use valid UTF-8 text.");
            }
            auto text = pending.substr(0, end);
            auto decoded = wide(text);
            if (decoded.find(L'\0') != decoded.npos)
                throw Failure(400, "invalid_text", "Text contains a null character.");
            if (!eof && end && decoded.find_first_not_of(L" \t\r\n　") != decoded.npos) {
                size_t used = 0;
                while (used < end) {
                    auto cut = genie::text::complete_prefix(std::string_view(text).substr(used),
                                                            speech_segment_chars);
                    if (!cut.end || used + cut.end == end) break;
                    used += cut.end;
                }
                if (used || end < 8192) end = used;
                text.resize(end);
            }
            pending.erase(0, end);
            if (!genie::text::split_for_synthesis(text, speech_segment_chars).empty()) return text;
        }
    }
};
}  // namespace
std::shared_ptr<Recording> Speech::synth(TextReader input, const std::function<bool()>& cancelled,
                                         double speed, const std::function<void(size_t)>& progress,
                                         std::shared_ptr<Recording> audio,
                                         const std::function<void(const short*, size_t)>& pcm,
                                         std::string_view exact_segment) {
    check_speed(speed);
    Operation operation(*this);
    auto interrupted = [&] { return stopping || cancelled(); };
    auto start = Clock::now();
    double pcm_ms = 0;
    Passages source(std::move(input));
    if (interrupted()) throw Failure(408, "cancelled", "朗读已取消。");
    const bool exact = !exact_segment.empty();
    auto batch = exact ? std::string(exact_segment) : source.next(interrupted);
    if (batch.empty()) throw Failure(400, "invalid_text", "请输入要朗读的文字。");
    if (!audio) audio = std::make_shared<Recording>();
    PcmWriter output(*audio, speed, pcm);
    genie::SynthesisOptions options;
    options.language = genie::Language::Chinese;
    genie::StreamOptions segments;
    segments.max_segment_chars = exact ? 0 : speech_segment_chars;
    const auto before = devices.npu_runs.load() + devices.gpu_runs.load();
    size_t completed = 0;
    while (!batch.empty()) {
        auto expected =
            completed +
            (exact ? 1 : genie::text::split_for_synthesis(batch, segments.max_segment_chars).size());
        auto channel = engine->synthesize_streaming(batch, options, segments);
        try {
            auto deadline = std::chrono::steady_clock::now() + 180s;
            while (!channel->drained()) {
                if (interrupted()) throw Failure(408, "cancelled", "朗读已取消。");
                if (std::chrono::steady_clock::now() > deadline)
                    throw Failure(408, "segment_timeout", "这一句等待时间过长，请重试。");
                genie::AudioBuffer chunk;
                if (!channel->pop(chunk, 50ms)) continue;
                auto pcm_start = Clock::now();
                output.write(chunk);
                ++completed;
                if (progress) progress(completed);
                pcm_ms += milliseconds(pcm_start);
                deadline = std::chrono::steady_clock::now() + 180s;
            }
        } catch (...) {
            engine->cancel_streaming();
            while (!channel->drained()) {
                genie::AudioBuffer ignored;
                (void)channel->pop(ignored, 50ms);
            }
            throw;
        }
        if (auto* f = channel->footer()) {
            if (f->error) {
                if (f->error->code() == genie::ErrorCode::InvalidArgument ||
                    f->error->code() == genie::ErrorCode::Unsupported)
                    throw Failure(400, "unsupported_input", f->error->what());
                throw Failure(500, "inference_error", "Local inference failed.");
            }
            if (profile.is_open()) profile << "{\"batch\":" << f->timing.to_json() << "}\n";
        }
        if (completed != expected) throw Failure(500, "incomplete_audio", "朗读未完成，请重新生成。");
        batch = exact ? std::string{} : source.next(interrupted);
        if (!batch.empty()) {
            std::array<short, 4800> silence{};
            output.write(silence.data(), static_cast<int>(silence.size()));
        }
    }
    output.finish();
    if (before == devices.npu_runs.load() + devices.gpu_runs.load()) ++devices.cpu_requests;
    if (profile.is_open())
        profile << "{\"synthesis_ms\":" << milliseconds(start) << ",\"pcm_ms\":" << pcm_ms
                << ",\"segments\":" << completed << "}" << std::endl;
    return audio;
}

Speech::Operation::Operation(Speech& speech) : speech(speech) {
    if (!speech.ready) throw Failure(503, "not_ready", "Voice is loading or unavailable.");
    if (speech.busy.exchange(true)) throw Failure(429, "busy", "Another synthesis is in progress.");
}

Speech::Operation::~Operation() { speech.busy.store(false); }

unsigned Speech::Operation::contexts() const noexcept {
    if (!speech.request_sampling) return 1;
    wchar_t setting[2]{};
    if (GetEnvironmentVariableW(L"MANBOLIZE_SYNTH_CONTEXTS", setting, 2) == 1 &&
        (setting[0] == L'1' || setting[0] == L'2' || setting[0] == L'4'))
        return static_cast<unsigned>(setting[0] - L'0');
    MEMORYSTATUSEX memory{sizeof(memory)};
    if (!GlobalMemoryStatusEx(&memory)) return 1;
    constexpr auto gib = 1ull << 30;
    const auto cpus = std::thread::hardware_concurrency();
    if (cpus >= 16 && memory.ullTotalPhys >= 24 * gib && memory.ullAvailPhys >= 5 * gib) return 4;
    if (cpus >= 8 && memory.ullTotalPhys >= 12 * gib && memory.ullAvailPhys >= 2 * gib) return 2;
    return 1;
}

void Speech::Operation::render(std::string_view text, double speed, unsigned seed,
                               const std::function<bool()>& cancelled,
                               const std::filesystem::path& path) {
    auto audio = speech.synth_segment(text, speed, seed, cancelled);
    if (cancelled()) throw Failure(408, "cancelled", "朗读已取消。");
    audio->save(path);
}

std::shared_ptr<Recording> Speech::synth_segment(std::string_view text, double speed, unsigned seed,
                                                 const std::function<bool()>& cancelled) {
    check_speed(speed);
    const auto start = Clock::now();
    manbolize::SegmentContext context(seed, [&] {
        if (stopping || cancelled()) throw Failure(408, "cancelled", "朗读已取消。");
        if (Clock::now() - start > 180s)
            throw Failure(408, "segment_timeout", "这一句等待时间过长，请重试。");
    });
    context.check();
    genie::SynthesisOptions options;
    options.language = genie::Language::Chinese;
    auto result = engine->synthesize(text, options);
    context.check();
    auto audio = std::make_shared<Recording>();
    const std::function<void(const short*, size_t)> no_stream;
    PcmWriter output(*audio, speed, no_stream);
    output.write(result.audio);
    output.finish();
    context.check();
    if (!context.used_accelerator) ++devices.cpu_requests;
    std::lock_guard lock(profile_mutex);
    if (profile.is_open())
        profile << "{\"segment_ms\":" << milliseconds(start)
                << ",\"segment\":" << result.timing.to_json() << "}" << std::endl;
    return audio;
}
