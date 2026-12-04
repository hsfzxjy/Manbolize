#pragma once
#include <cstdint>
#include <filesystem>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>

// The OS deletes the scratch file on last close, including after abnormal termination.
class ScratchFile {
    void* handle;
    mutable std::mutex io;
    uint64_t length = 0;

   public:
    ScratchFile();
    ~ScratchFile();
    ScratchFile(const ScratchFile&) = delete;
    ScratchFile& operator=(const ScratchFile&) = delete;
    uint64_t size() const;
    void append(const void* data, size_t count);
    size_t read(uint64_t offset, char* data, size_t capacity) const;
};

struct Recording {
    ScratchFile pcm;
    std::string header;
    void finish();
    uint64_t size() const { return header.size() + pcm.size(); }
    size_t read(uint64_t offset, char* data, size_t capacity) const;
    void save(const std::filesystem::path& destination) const;
};

std::string wave_header(uint64_t bytes);
