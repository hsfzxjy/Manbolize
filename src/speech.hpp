#pragma once
#include <atomic>
#include <filesystem>
#include <functional>
#include <memory>
#include <mutex>
#include <string>

#include "genie/engine.hpp"

struct Failure : std::runtime_error {
    int status;
    std::string code;
    Failure(int s, std::string c, std::string message)
        : std::runtime_error(message), status(s), code(std::move(c)) {}
};
struct Devices {
    std::mutex mutex;
    std::string inventory, fallback;
    std::atomic_int npu_runs{}, gpu_runs{}, cpu_requests{};
};
std::unique_ptr<genie::ModelSession> intel_session(const std::string& path,
                                                   const genie::SessionConfig& config, Devices& devices);
void enumerate(Devices& devices);

class Speech {
    std::unique_ptr<genie::Engine> engine;
    std::mutex slot;

   public:
    Devices devices;
    std::atomic_bool ready{}, stopping{};
    std::string load_error;
    std::string voice_id = "formant", voice_label = "合成参考测试音色";
    void load(bool intel, const std::filesystem::path& index = "files.json");
    std::string synth(const std::string& text, const std::function<bool()>& cancelled,
                      double speed = 1.0);
};
std::wstring wide(const std::string& text);
std::string utf8(const std::wstring& text);
