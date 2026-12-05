#include <windows.h>

#include "core.h"

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <fstream>
#include <thread>
#include <utility>

#include "playback.hpp"
#include "service.hpp"
#include "speech.hpp"
#include "text/segmenter.hpp"

namespace genie::text {
std::vector<SegmentPrefix> synthesis_spans(std::string_view text, std::size_t max_chars);
}

namespace {
using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;
using Peaks = std::array<int16_t, 2>;

uint64_t elapsed(Clock::time_point start) {
    return static_cast<uint64_t>(
        std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - start).count());
}

template <size_t N>
void copy_text(char (&to)[N], const std::string& text) {
    auto n = std::min(text.size(), N - 1);
    while (n && n < text.size() && (static_cast<uint8_t>(text[n]) & 0xc0) == 0x80) --n;
    std::memcpy(to, text.data(), n);
    to[n] = 0;
}

std::filesystem::path absolute_path(const char* path) {
    std::filesystem::path result(wide(path));
    if (!result.is_absolute()) throw std::invalid_argument("需要本地绝对路径。");
    return result;
}

struct Take {
    const uint64_t id;
    const Clock::time_point start = Clock::now();
    std::shared_ptr<Recording> audio = std::make_shared<Recording>();
    uint64_t stride = 320, partial = 0, available = 0, segments = 0;
    uint64_t first_pcm_us = 0, synthesis_us = 0;
    std::vector<Peaks> peaks;
    Peaks tail{INT16_MAX, INT16_MIN};

    explicit Take(uint64_t id) : id(id) { peaks.reserve(8192); }

    void append(const short* data, size_t count) {
        while (count) {
            auto n = static_cast<size_t>(std::min<uint64_t>(count, stride - partial));
            auto limits = std::minmax_element(data, data + n);
            tail = {std::min(tail[0], *limits.first), std::max(tail[1], *limits.second)};
            data += n;
            count -= n;
            partial += n;
            if (partial != stride) continue;
            peaks.push_back(tail);
            tail = {INT16_MAX, INT16_MIN};
            partial = 0;
            if (peaks.size() < 8192) continue;
            for (size_t i = 0; i < peaks.size(); i += 2)
                peaks[i / 2] = {std::min(peaks[i][0], peaks[i + 1][0]),
                                std::max(peaks[i][1], peaks[i + 1][1])};
            peaks.resize(peaks.size() / 2);
            stride *= 2;
        }
    }

    uint64_t bins() const { return (available + (synthesis_us ? stride - 1 : 0)) / stride; }
};
}  // namespace

struct em_core {
    std::mutex mutex;
    std::condition_variable wake;
    std::unique_ptr<Speech> speech;
    std::unique_ptr<Service> service;
    std::jthread worker, server_job, saving, player;
    std::atomic_bool cancel{};
    const bool studio;
    bool closing = false;
    uint32_t flags = EM_INTEL, port = 0;
    uint64_t serial = 0;
    std::shared_ptr<Take> current, previous;
    Playback playback;
    std::string message;

    explicit em_core(bool studio) : studio(studio) {
        player = std::jthread([this] { pump(); });
    }

    ~em_core() {
        {
            std::lock_guard lock(mutex);
            closing = cancel = true;
            if (speech) speech->stopping = true;
            playback.control(EM_STOP, 0);
        }
        wake.notify_one();
        player.join();
        if (worker.joinable()) worker.join();
        if (server_job.joinable()) server_job.join();
        service.reset();
        if (saving.joinable()) saving.join();
    }

    void pump() {
        std::unique_lock lock(mutex);
        while (!closing) {
            if (!playback.needs_tick()) {
                wake.wait(lock, [this] { return closing || playback.needs_tick(); });
                continue;
            }
            try {
                playback.tick();
            } catch (const std::exception& e) {
                playback.control(EM_STOP, 0);
                message = e.what();
            }
            wake.wait_for(lock, 12ms);
        }
    }

    void publish(const std::shared_ptr<Take>& take, bool final) {
        take->available = take->audio->pcm.size() / 2;
        if (take->available && !take->first_pcm_us) take->first_pcm_us = elapsed(take->start);
        playback.publish(take->available, final);
        wake.notify_one();
    }

    void restore() {
        current = std::move(previous);
        playback.attach(current ? current->audio : nullptr, false, Clock::now());
        if (current) {
            flags |= EM_COMPLETE;
            playback.publish(current->available, true);
        }
    }
};

struct em_studio_job {
    em_core& core;
    Speech::Operation operation;
    const unsigned contexts;
    std::atomic_uint active{};

    explicit em_studio_job(em_core& core)
        : core(core), operation(*core.speech), contexts(operation.contexts()) {}
};

namespace {
template <class F>
int command(em_core* core, F&& run) noexcept {
    if (!core) return 0;
    try {
        std::lock_guard lock(core->mutex);
        if (core->closing) return 0;
        try {
            return run();
        } catch (const std::exception& e) {
            core->message = e.what();
        }
    } catch (...) {
    }
    return -1;
}
}  // namespace

namespace {
em_core* create_core(bool studio) noexcept {
    try {
        SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
        return new em_core(studio);
    } catch (...) {
        return nullptr;
    }
}
}  // namespace

em_core* em_create() noexcept { return create_core(false); }

em_core* em_create_studio() noexcept { return create_core(true); }

void em_destroy(em_core* core) noexcept { delete core; }

int em_load(em_core* core, const char* index, int intel) noexcept {
    return command(core, [&] {
        if (!index || core->port || (core->flags & (EM_LOADING | EM_GENERATING | EM_HTTP_BUSY)))
            return 0;
        auto path = absolute_path(index);
        auto speech = std::make_unique<Speech>();
        auto service = std::make_unique<Service>(*speech);
        core->service = std::move(service);
        core->speech = std::move(speech);
        auto flags = (core->flags & (EM_COMPLETE | EM_EXPORTING)) | (intel ? EM_INTEL : 0u);
        core->worker = std::jthread([core, path = std::move(path), intel] {
            core->speech->load(intel != 0, path, core->studio);
            std::lock_guard lock(core->mutex);
            core->flags &= ~EM_LOADING;
            if (core->speech->ready)
                core->flags |= EM_READY;
            else
                core->message = core->speech->load_error;
        });
        core->flags = flags | EM_LOADING;
        core->message.clear();
        return 1;
    });
}

em_studio_job* em_studio_begin(em_core* core, unsigned* contexts) noexcept {
    if (!contexts) return nullptr;
    em_studio_job* job = nullptr;
    command(core, [&] {
        if (!core->studio || !(core->flags & EM_READY) || (core->flags & EM_GENERATING)) return 0;
        auto admitted = std::make_unique<em_studio_job>(*core);
        *contexts = admitted->contexts;
        core->flags |= EM_GENERATING;
        core->message.clear();
        job = admitted.release();
        return 1;
    });
    return job;
}

int em_studio_render(em_studio_job* job, const char* text, double speed, unsigned seed, const char* path,
                     em_studio_cancelled cancelled, const void* context, char message[1024]) noexcept {
    if (!job || !text || !path || !cancelled || !message) return 0;
    message[0] = 0;
    const auto already_active = job->active.fetch_add(1, std::memory_order_relaxed);
    struct ActiveCall {
        std::atomic_uint& active;
        ~ActiveCall() { active.fetch_sub(1, std::memory_order_relaxed); }
    } call{job->active};
    if (already_active >= job->contexts) return 0;
    try {
        job->operation.render(
            text, speed, seed, [&] { return cancelled(context) != 0; }, absolute_path(path));
        return 1;
    } catch (const std::exception& e) {
        copy_text(*reinterpret_cast<char (*)[1024]>(message), e.what());
    } catch (...) {
        copy_text(*reinterpret_cast<char (*)[1024]>(message), "Local inference failed.");
    }
    return -1;
}

void em_studio_end(em_studio_job* job) noexcept {
    if (!job) return;
    auto& core = job->core;
    std::lock_guard lock(core.mutex);
    delete job;
    core.flags &= ~EM_GENERATING;
}

int em_generate(em_core* core, const char* source, int file, double speed, int autoplay) noexcept {
    return command(core, [&] {
        if (!source || !(core->flags & EM_READY) || (core->flags & EM_GENERATING)) return 0;
        std::string text(source);
        auto path = file ? absolute_path(source) : std::filesystem::path{};
        auto take = std::make_shared<Take>(++core->serial);
        core->worker = std::jthread([core, take, text = std::move(text), path = std::move(path), speed] {
            // The command publishes the new take and resets its cancellation before reading.
            {
                std::lock_guard lock(core->mutex);
            }
            std::string failure;
            try {
                auto read = from_text(text);
                std::ifstream stream;
                if (!path.empty()) {
                    stream.open(path, std::ios::binary);
                    if (!stream) throw std::runtime_error("无法打开文稿，请检查文件位置。");
                    read = [&](char* data, size_t capacity) {
                        stream.read(data, static_cast<std::streamsize>(capacity));
                        if (stream.bad()) throw std::runtime_error("无法读取文稿。");
                        return static_cast<size_t>(stream.gcount());
                    };
                }
                core->speech->synth(
                    std::move(read), [core] { return core->cancel.load(); }, speed,
                    [core, take](size_t done) {
                        std::lock_guard lock(core->mutex);
                        take->segments = done;
                        core->publish(take, false);
                    },
                    take->audio,
                    [core, take](const short* data, size_t count) {
                        std::lock_guard lock(core->mutex);
                        take->append(data, count);
                    });
            } catch (const std::exception& e) {
                failure = e.what();
            } catch (...) {
                failure = "本地引擎出错。";
            }
            std::lock_guard lock(core->mutex);
            core->flags &= ~(EM_GENERATING | EM_CANCELLING);
            if (core->cancel || !failure.empty()) {
                if (core->cancel) core->flags |= EM_CANCELLED;
                core->message = core->cancel ? "朗读已取消。" : std::move(failure);
                core->restore();
            } else {
                take->synthesis_us = elapsed(take->start);
                core->publish(take, true);
                core->flags |= EM_COMPLETE;
                core->previous.reset();
            }
        });
        // The previous worker has finished before the new worker takes the shared synthesis slot.
        core->previous = std::exchange(core->current, take);
        core->cancel = false;
        core->flags = (core->flags & ~(EM_COMPLETE | EM_CANCELLED)) | EM_GENERATING;
        core->message.clear();
        core->playback.attach(take->audio, autoplay != 0, take->start);
        core->wake.notify_one();
        return 1;
    });
}

int em_segment_spans(const char* source, uint64_t capacity, uint64_t* pairs) noexcept {
    try {
        if (!source || (capacity && !pairs)) return -1;
        auto spans = genie::text::synthesis_spans(source, speech_segment_chars);
        for (size_t i = 0; i < std::min<uint64_t>(capacity, spans.size()); ++i) {
            pairs[2 * i] = spans[i].skip;
            pairs[2 * i + 1] = spans[i].end;
        }
        return spans.size() <= INT_MAX ? static_cast<int>(spans.size()) : -1;
    } catch (...) {
        return -1;
    }
}

uint32_t em_segment_silence_ms() noexcept {
    return static_cast<uint32_t>(genie::StreamOptions{}.sentence_silence_ms);
}

int em_render_segment(em_core* core, const char* source, double speed,
                      const char* destination) noexcept {
    return command(core, [&] {
        if (!source || !*source || !destination || !(core->flags & EM_READY) ||
            (core->flags & EM_GENERATING))
            return 0;
        auto path = absolute_path(destination);
        core->worker = std::jthread([core, text = std::string(source), path = std::move(path), speed] {
            {
                std::lock_guard lock(core->mutex);
            }
            std::string failure;
            try {
                auto audio = core->speech->synth(
                    {}, [core] { return core->cancel.load(); }, speed, {}, {}, {}, text);
                if (!core->cancel) audio->save(path);
            } catch (const std::exception& e) {
                failure = e.what();
            } catch (...) {
                failure = "本地引擎出错。";
            }
            std::lock_guard lock(core->mutex);
            core->flags &= ~(EM_GENERATING | EM_CANCELLING);
            if (core->cancel) {
                core->flags |= EM_CANCELLED;
                core->message = "朗读已取消。";
            } else {
                core->message = std::move(failure);
            }
        });
        core->cancel = false;
        core->flags = (core->flags & ~EM_CANCELLED) | EM_GENERATING;
        core->message.clear();
        return 1;
    });
}

int em_cancel(em_core* core) noexcept {
    return command(core, [&] {
        if (!(core->flags & EM_GENERATING)) return 0;
        core->flags |= EM_CANCELLING;
        core->cancel = true;
        core->playback.control(EM_STOP, 0);
        return 1;
    });
}

int em_snapshot(em_core* core, em_state* out) noexcept {
    return command(core, [&] {
        if (!out) return 0;
        *out = {};
        out->flags = core->flags;
        out->port = core->port;
        core->playback.snapshot(*out);
        if (auto& take = core->current) {
            out->take = take->id;
            out->segments = take->segments;
            out->stride = take->stride;
            out->bins = take->bins();
            out->first_pcm_us = take->first_pcm_us;
            out->synthesis_us = take->synthesis_us;
        }
        if (core->speech) {
            if (core->flags & EM_READY) copy_text(out->voice, core->speech->voice_label);
            auto& d = core->speech->devices;
            std::lock_guard lock(d.mutex);
            copy_text(out->devices, d.inventory);
            copy_text(out->fallback, d.fallback);
            out->npu_runs = d.npu_runs;
            out->gpu_runs = d.gpu_runs;
            out->cpu_requests = d.cpu_requests;
        }
        copy_text(out->message, core->message);
        return 1;
    });
}

int em_control(em_core* core, uint32_t action, uint64_t frame) noexcept {
    return command(core, [&] {
        if (core->flags & EM_CANCELLING) return 0;
        if (!core->playback.control(action, frame)) return 0;
        core->wake.notify_one();
        return 1;
    });
}

int em_export(em_core* core, const char* path) noexcept {
    return command(core, [&] {
        if (!path || !(core->flags & EM_COMPLETE) || (core->flags & EM_EXPORTING)) return 0;
        auto destination = absolute_path(path);
        core->saving = std::jthread([core, audio = core->current->audio, destination] {
            std::string message = "音频已保存。";
            try {
                audio->save(destination);
            } catch (const std::exception& e) {
                message = e.what();
            }
            std::lock_guard lock(core->mutex);
            core->flags &= ~EM_EXPORTING;
            core->message = std::move(message);
        });
        core->flags |= EM_EXPORTING;
        core->message.clear();
        return 1;
    });
}

int em_http(em_core* core, uint32_t port) noexcept {
    return command(core, [&] {
        if (!core->service || port > 65535 || (core->flags & (EM_LOADING | EM_HTTP_BUSY)) ||
            (core->port && port))
            return 0;
        core->server_job = std::jthread([core, port] {
            std::string error;
            try {
                if (!port)
                    core->service->stop();
                else if (!core->service->start(static_cast<int>(port)))
                    error = "无法监听该端口，请选择其他端口。";
            } catch (const std::exception& e) {
                error = e.what();
            }
            std::lock_guard lock(core->mutex);
            core->flags &= ~EM_HTTP_BUSY;
            core->port = error.empty() ? port : 0;
            core->message = std::move(error);
        });
        core->flags |= EM_HTTP_BUSY;
        core->message.clear();
        return 1;
    });
}

int em_waveform(em_core* core, uint64_t take, uint64_t stride, uint64_t offset, uint32_t capacity,
                int16_t* pairs) noexcept {
    return command(core, [&] {
        auto& current = core->current;
        if (!current || current->id != take || current->stride != stride) return -1;
        if (!pairs || offset >= current->bins()) return 0;
        auto n = std::min<uint64_t>(capacity, current->bins() - offset);
        for (uint64_t i = 0; i < n; ++i) {
            auto index = offset + i;
            auto peak = index < current->peaks.size() ? current->peaks[index] : current->tail;
            pairs[2 * i] = peak[0];
            pairs[2 * i + 1] = peak[1];
        }
        return static_cast<int>(n);
    });
}
