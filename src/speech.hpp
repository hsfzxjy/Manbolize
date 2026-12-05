#pragma once
#include <atomic>
#include <filesystem>
#include <fstream>
#include <functional>
#include <memory>
#include <mutex>
#include <string>

#include "genie/engine.hpp"
#include "recording.hpp"
#include "unicode.hpp"

using TextReader = std::function<size_t(char*, size_t)>;
TextReader from_text(const std::string& text);
inline constexpr size_t speech_segment_chars = 44;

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
    std::atomic_bool busy{};
    std::ofstream profile;
    std::mutex profile_mutex;
    bool request_sampling = false;

    std::shared_ptr<Recording> synth_segment(std::string_view text, double speed, unsigned seed,
                                             const std::function<bool()>& cancelled);

   public:
    class Operation {
        Speech& speech;

       public:
        explicit Operation(Speech& speech);
        ~Operation();
        Operation(const Operation&) = delete;
        Operation& operator=(const Operation&) = delete;

        unsigned contexts() const noexcept;
        void render(std::string_view text, double speed, unsigned seed,
                    const std::function<bool()>& cancelled, const std::filesystem::path& path);
    };

    Devices devices;
    std::atomic_bool ready{}, stopping{};
    std::string load_error;
    std::string voice_id = "formant", voice_label = "合成参考测试音色";
    void load(bool intel, const std::filesystem::path& index = "files.json", bool studio = false);
    std::shared_ptr<Recording> synth(TextReader input, const std::function<bool()>& cancelled,
                                     double speed = 1.0,
                                     const std::function<void(size_t)>& progress = {},
                                     std::shared_ptr<Recording> audio = {},
                                     const std::function<void(const short*, size_t)>& pcm = {},
                                     std::string_view exact_segment = {});
};
