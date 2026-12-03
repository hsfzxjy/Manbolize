#include <windows.h>

#include "speech.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <sonic.h>
#include <vector>

#include "genie/json.hpp"
#include "genie/onnx_graph.hpp"
#include "genie/sha256.hpp"

using namespace std::chrono_literals;
std::wstring wide(const std::string& text) {
    if (text.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text.data(),
                                static_cast<int>(text.size()), nullptr, 0);
    if (!n) throw Failure(400, "invalid_text", "Use valid UTF-8 text.");
    std::wstring out(n, 0);
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text.data(), static_cast<int>(text.size()),
                        out.data(), n);
    return out;
}
std::string utf8(const std::wstring& text) {
    if (text.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, text.data(),
                                static_cast<int>(text.size()), nullptr, 0, nullptr, nullptr);
    if (!n) throw Failure(400, "invalid_text", "Invalid Unicode.");
    std::string out(n, 0);
    WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, text.data(), static_cast<int>(text.size()),
                        out.data(), n, nullptr, nullptr);
    return out;
}
void Speech::load(bool intel, const std::filesystem::path& index) {
    try {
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
        for (auto& model : models->as_array()) {
            auto name = field(model, "file");
            need(name);
            if (name.ends_with(".onnx")) {
                for (const auto& ext :
                     genie::scan_external_weights(utf8((root / "voice" / wide(name)).wstring()))) {
                    auto filename = fs::path(wide(ext.location));
                    if (filename.has_parent_path() || filename.has_root_path() ||
                        filename.extension() != L".bin")
                        throw std::runtime_error("Invalid external weight filename.");
                    need(utf8((fs::path(wide(name)).parent_path() / filename).generic_wstring()));
                }
            }
        }
        genie::EngineConfig config;
        config.verify_voice_package =
            false;  // The complete package digest check above includes external weights.
        config.session.intra_op_threads = 4;
        config.session.enable_io_binding = false;
        genie::SessionFactory factory = [this, intel](const std::string& path,
                                                      const genie::SessionConfig& settings) {
            if (intel) return intel_session(path, settings, devices);
            return genie::create_session(path, settings);
        };
        engine = std::make_unique<genie::Engine>(utf8((root / "voice").wstring()), factory, config);
        voice_id = id;
        if (id == "mambo") voice_label = "曼波 Mambo";
        ready = true;
    } catch (const std::exception& e) {
        load_error = e.what();
    }
}

static void put(std::string& out, uint32_t value, int bytes) {
    for (int i = 0; i < bytes; ++i) out.push_back(static_cast<char>(value >> (8 * i)));
}
static std::vector<short> change_tempo(const std::vector<short>& input, double speed,
                                       const std::function<bool()>& interrupted) {
    std::unique_ptr<sonicStreamStruct, decltype(&sonicDestroyStream)> stream(sonicCreateStream(32000, 1),
                                                                             sonicDestroyStream);
    if (!stream) throw Failure(500, "tempo_error", "Cannot initialize speech tempo.");
    sonicSetSpeed(stream.get(), static_cast<float>(speed));
    sonicSetQuality(stream.get(), 1);
    std::vector<short> output;
    for (size_t pos = 0; pos < input.size();) {
        if (interrupted()) throw Failure(408, "cancelled", "Synthesis cancelled or timed out.");
        int count = static_cast<int>(std::min<size_t>(4096, input.size() - pos));
        if (!sonicWriteShortToStream(stream.get(), input.data() + pos, count))
            throw Failure(500, "tempo_error", "Cannot adjust speech tempo.");
        pos += count;
        if (pos == input.size() && !sonicFlushStream(stream.get()))
            throw Failure(500, "tempo_error", "Cannot finish speech tempo.");
        int available = sonicSamplesAvailable(stream.get());
        if (!available) continue;
        auto start = output.size();
        if (start + available > 16 * 1024 * 1024)
            throw Failure(500, "invalid_audio", "Adjusted audio exceeds size limit.");
        output.resize(start + available);
        if (sonicReadShortFromStream(stream.get(), output.data() + start, available) != available)
            throw Failure(500, "tempo_error", "Incomplete adjusted speech.");
    }
    return output;
}
std::string Speech::synth(const std::string& text, const std::function<bool()>& cancelled,
                          double speed) {
    if (!std::isfinite(speed) || speed < 0.75 || speed > 1.5)
        throw Failure(400, "invalid_speed", "Speed must be between 0.75 and 1.50.");
    auto w = wide(text);
    if (w.empty() || w.find(L'\0') != w.npos || w.find_first_not_of(L" \t\r\n　") == w.npos)
        throw Failure(400, "invalid_text", "Enter Chinese text.");
    if (w.size() > 500) throw Failure(413, "text_too_long", "Maximum input is 500 UTF-16 code units.");
    if (!ready) throw Failure(503, "not_ready", "Voice is loading or unavailable.");
    std::unique_lock lock(slot, std::try_to_lock);
    if (!lock.owns_lock()) throw Failure(429, "busy", "Another synthesis is in progress.");
    if (stopping || cancelled()) throw Failure(408, "cancelled", "Synthesis cancelled.");
    auto deadline = std::chrono::steady_clock::now() + 180s;
    genie::SynthesisOptions options;
    options.language = genie::Language::Chinese;
    genie::StreamOptions segments;
    segments.max_segment_chars = 44;
    const auto before = devices.npu_runs.load() + devices.gpu_runs.load();
    auto channel = engine->synthesize_streaming(text, options, segments);
    std::vector<short> pcm;
    std::exception_ptr failure;
    while (!channel->drained()) {
        if (!failure && (stopping || cancelled() || std::chrono::steady_clock::now() > deadline)) {
            engine->cancel_streaming();
            failure =
                std::make_exception_ptr(Failure(408, "cancelled", "Synthesis cancelled or timed out."));
        }
        genie::AudioBuffer chunk;
        if (!channel->pop(chunk, 50ms) || failure) continue;
        if (chunk.sample_rate != 32000 || pcm.size() + chunk.samples.size() > 16 * 1024 * 1024 ||
            !std::all_of(chunk.samples.begin(), chunk.samples.end(),
                         [](float s) { return std::isfinite(s); })) {
            engine->cancel_streaming();
            failure =
                std::make_exception_ptr(Failure(500, "invalid_audio", "Invalid or oversized audio."));
            continue;
        }
        for (float s : chunk.samples)
            pcm.push_back(static_cast<short>(std::lrint(std::clamp(s, -1.f, 1.f) * 32767.f)));
    }
    if (failure) std::rethrow_exception(failure);
    if (auto* f = channel->footer(); f && f->error) {
        if (f->error->code() == genie::ErrorCode::InvalidArgument ||
            f->error->code() == genie::ErrorCode::Unsupported)
            throw Failure(400, "unsupported_input", f->error->what());
        throw Failure(500, "inference_error", "Local inference failed.");
    }
    if (speed != 1.0)
        pcm = change_tempo(pcm, speed, [&] {
            return stopping || cancelled() || std::chrono::steady_clock::now() > deadline;
        });
    if (pcm.empty()) throw Failure(500, "empty_audio", "Engine returned empty audio.");
    if (before == devices.npu_runs.load() + devices.gpu_runs.load()) ++devices.cpu_requests;
    std::string wav = "RIFF";
    static_assert(sizeof(short) == 2);
    auto bytes = static_cast<uint32_t>(pcm.size() * sizeof(short));
    put(wav, 36 + bytes, 4);
    wav += "WAVEfmt ";
    put(wav, 16, 4);
    put(wav, 1, 2);
    put(wav, 1, 2);
    put(wav, 32000, 4);
    put(wav, 64000, 4);
    put(wav, 2, 2);
    put(wav, 16, 2);
    wav += "data";
    put(wav, bytes, 4);
    wav.append(reinterpret_cast<const char*>(pcm.data()), bytes);
    return wav;
}
