#include "speech.hpp"

#include <windows.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <filesystem>

#include "genie/json.hpp"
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
void Speech::load(bool intel) {
    try {
        enumerate(devices);
        auto files = genie::json::parse_file("files.json");
        if (!files.find("voice/manifest.json"))
            throw std::runtime_error("Incomplete installation manifest.");
        for (const auto& [path, meta] : files.as_object()) {
            if (!path.starts_with("voice/")) continue;
            auto& row = meta.as_array();
            if (row.size() != 2 || !row[1].is_string() || !std::filesystem::is_regular_file(path) ||
                genie::to_hex(genie::sha256_file(path)) != row[1].as_string())
                throw std::runtime_error("Voice file damaged or missing. Extract a fresh copy: " + path);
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
        engine = std::make_unique<genie::Engine>("voice", factory, config);
        ready = true;
    } catch (const std::exception& e) {
        load_error = e.what();
    }
}

static void put(std::string& out, uint32_t value, int bytes) {
    for (int i = 0; i < bytes; ++i) out.push_back(static_cast<char>(value >> (8 * i)));
}
std::string Speech::synth(const std::string& text, const std::function<bool()>& cancelled) {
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
    std::string pcm;
    std::exception_ptr failure;
    while (!channel->drained()) {
        if (!failure && (stopping || cancelled() || std::chrono::steady_clock::now() > deadline)) {
            engine->cancel_streaming();
            failure =
                std::make_exception_ptr(Failure(408, "cancelled", "Synthesis cancelled or timed out."));
        }
        genie::AudioBuffer chunk;
        if (!channel->pop(chunk, 50ms) || failure) continue;
        if (chunk.sample_rate != 32000 || pcm.size() + chunk.samples.size() * 2 > 32 * 1024 * 1024 ||
            !std::all_of(chunk.samples.begin(), chunk.samples.end(),
                         [](float s) { return std::isfinite(s); })) {
            engine->cancel_streaming();
            failure =
                std::make_exception_ptr(Failure(500, "invalid_audio", "Invalid or oversized audio."));
            continue;
        }
        for (float s : chunk.samples)
            put(pcm, static_cast<uint16_t>(std::lrint(std::clamp(s, -1.f, 1.f) * 32767.f)), 2);
    }
    if (failure) std::rethrow_exception(failure);
    if (auto* f = channel->footer(); f && f->error) {
        if (f->error->code() == genie::ErrorCode::InvalidArgument ||
            f->error->code() == genie::ErrorCode::Unsupported)
            throw Failure(400, "unsupported_input", f->error->what());
        throw Failure(500, "inference_error", "Local inference failed.");
    }
    if (pcm.empty()) throw Failure(500, "empty_audio", "Engine returned empty audio.");
    if (before == devices.npu_runs.load() + devices.gpu_runs.load()) ++devices.cpu_requests;
    std::string wav = "RIFF";
    put(wav, static_cast<uint32_t>(36 + pcm.size()), 4);
    wav += "WAVEfmt ";
    put(wav, 16, 4);
    put(wav, 1, 2);
    put(wav, 1, 2);
    put(wav, 32000, 4);
    put(wav, 64000, 4);
    put(wav, 2, 2);
    put(wav, 16, 2);
    wav += "data";
    put(wav, static_cast<uint32_t>(pcm.size()), 4);
    wav += pcm;
    return wav;
}
