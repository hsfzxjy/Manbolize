#include "playback.hpp"

#include <algorithm>
#include <stdexcept>

namespace {
void check(MMRESULT result) {
    if (result != MMSYSERR_NOERROR) throw std::runtime_error("无法播放，请检查音频输出设备。");
}
}  // namespace

Playback::~Playback() { close(); }

void Playback::close() {
    if (!device) return;
    waveOutReset(device);
    for (auto& block : blocks) {
        if (block.header.dwFlags & WHDR_PREPARED)
            waveOutUnprepareHeader(device, &block.header, sizeof(WAVEHDR));
        block.header = {};
    }
    waveOutClose(device);
    device = nullptr;
}

void Playback::attach(std::shared_ptr<Recording> source, bool play, Clock::time_point start) {
    seek(0);
    audio = std::move(source);
    wanted = play;
    paused = complete = in_underrun = false;
    available = underruns = first_device_us = 0;
    started = start;
}

void Playback::publish(uint64_t frames, bool final) {
    available = frames;
    complete = final;
}

void Playback::seek(uint64_t frame) {
    close();
    origin = sent = position = frame;
    ended = in_underrun = false;
    previous_raw = 0;
    device_base = 0;
    position_type = 0;
}

bool Playback::control(uint32_t action, uint64_t frame) {
    if (!audio) return false;
    switch (action) {
        case EM_PLAY:
            if (ended || (complete && position >= available)) seek(0);
            if (paused && device) check(waveOutRestart(device));
            wanted = true;
            paused = false;
            return true;
        case EM_PAUSE:
            if (!wanted || paused) return false;
            if (device) {
                check(waveOutPause(device));
                read_position();
            }
            paused = true;
            return true;
        case EM_STOP:
            wanted = paused = false;
            seek(0);
            return true;
        case EM_SEEK:
            if (frame > available) return false;
            seek(frame);
            return true;
        default:
            return false;
    }
}

void Playback::read_position() {
    MMTIME clock{};
    clock.wType = TIME_SAMPLES;
    if (waveOutGetPosition(device, &clock, sizeof(clock)) != MMSYSERR_NOERROR) return;
    uint32_t raw;
    switch (clock.wType) {
        case TIME_SAMPLES:
            raw = clock.u.sample;
            break;
        case TIME_BYTES:
            raw = clock.u.cb;
            break;
        case TIME_MS:
            raw = clock.u.ms;
            break;
        default:
            return;
    }
    if (position_type == clock.wType && raw < previous_raw) {
        if (previous_raw - raw < UINT32_MAX / 2) return;
        device_base += uint64_t{1} << 32;
    } else if (position_type != clock.wType) {
        device_base = 0;
    }
    position_type = static_cast<WORD>(clock.wType);
    previous_raw = raw;
    auto frames = device_base + raw;
    if (clock.wType == TIME_BYTES) frames /= 2;
    if (clock.wType == TIME_MS) frames *= 32;
    position = std::max(position, std::min(sent, origin + frames));
    if (frames && !first_device_us)
        first_device_us = static_cast<uint64_t>(
            std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - started).count());
}

void Playback::tick() {
    if (!active()) return;
    if (!device && sent < available) {
        WAVEFORMATEX format{WAVE_FORMAT_PCM, 1, 32000, 64000, 2, 16, 0};
        check(waveOutOpen(&device, WAVE_MAPPER, &format, 0, 0, CALLBACK_NULL));
    }
    if (device) {
        read_position();
        for (auto& block : blocks) {
            if (block.header.dwFlags & WHDR_INQUEUE) continue;
            if (block.header.dwFlags & WHDR_PREPARED) {
                check(waveOutUnprepareHeader(device, &block.header, sizeof(WAVEHDR)));
                block.header = {};
            }
            if (sent == available) continue;
            auto count = std::min<uint64_t>(block.bytes.size(), (available - sent) * 2);
            auto n = audio->pcm.read(sent * 2, block.bytes.data(), static_cast<size_t>(count));
            if (n != count) throw std::runtime_error("播放缓冲区读取失败。");
            block.header.lpData = block.bytes.data();
            block.header.dwBufferLength = static_cast<DWORD>(n);
            check(waveOutPrepareHeader(device, &block.header, sizeof(WAVEHDR)));
            check(waveOutWrite(device, &block.header, sizeof(WAVEHDR)));
            sent += n / 2;
        }
        if (std::any_of(blocks.begin(), blocks.end(),
                        [](const auto& block) { return block.header.dwFlags & WHDR_INQUEUE; })) {
            in_underrun = false;
            return;
        }
        // Completed headers also anchor position for drivers returning coarse MMTIME values.
        if (!first_device_us && sent > origin)
            first_device_us = static_cast<uint64_t>(
                std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - started).count());
        position = sent;
        if (!complete && sent && !in_underrun) {
            ++underruns;
            in_underrun = true;
        }
    }
    if (complete && sent == available) {
        close();
        ended = true;
        wanted = false;
    }
}

void Playback::snapshot(em_state& out) const {
    out.available = available;
    out.position = position;
    out.first_device_us = first_device_us;
    out.underruns = underruns;
    out.transport = paused                     ? EM_PAUSED
                    : ended                    ? EM_ENDED
                    : !wanted                  ? EM_STOPPED
                    : (device && !in_underrun) ? EM_PLAYING
                                               : EM_BUFFERING;
}
