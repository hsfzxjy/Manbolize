#pragma once

#include <windows.h>

#include <array>
#include <chrono>
#include <mmsystem.h>

#include "core.h"
#include "recording.hpp"

// All methods, including tick(), run under the owning core's mutex.
class Playback {
    using Clock = std::chrono::steady_clock;
    struct Block {
        WAVEHDR header{};
        std::array<char, 8192> bytes;
    };
    std::array<Block, 3> blocks{};
    std::shared_ptr<Recording> audio;
    HWAVEOUT device{};
    uint64_t origin{}, sent{}, position{}, available{}, device_base{};
    uint32_t previous_raw{};
    WORD position_type{};
    bool complete{}, wanted{}, paused{}, ended{};
    bool in_underrun{};
    uint64_t underruns{}, first_device_us{};
    Clock::time_point started{};

    void close();
    void read_position();
    void seek(uint64_t frame);

   public:
    ~Playback();
    void attach(std::shared_ptr<Recording> source, bool play, Clock::time_point start);
    void publish(uint64_t frames, bool final);
    bool control(uint32_t action, uint64_t frame);
    void tick();
    bool active() const { return wanted && !paused; }
    bool needs_tick() const {
        return active() && (sent < available || complete || (device && !in_underrun));
    }
    void snapshot(em_state& out) const;
};
