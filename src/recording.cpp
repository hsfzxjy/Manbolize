#include <windows.h>

#include "recording.hpp"

#include <algorithm>
#include <array>
#include <cstring>
#include <fstream>
#include <objbase.h>
#include <stdexcept>

namespace {
std::filesystem::path unique_name(const std::filesystem::path& folder) {
    GUID guid{};
    wchar_t name[40]{};
    if (FAILED(CoCreateGuid(&guid)) || !StringFromGUID2(guid, name, 40))
        throw std::runtime_error("无法创建临时文件名。");
    return folder / (std::wstring(L"Manbolize-") + name + L".tmp");
}
void seek(HANDLE handle, uint64_t offset) {
    LARGE_INTEGER pos;
    pos.QuadPart = offset;
    if (!SetFilePointerEx(handle, pos, nullptr, FILE_BEGIN))
        throw std::runtime_error("无法定位临时文件。");
}
void write_bytes(HANDLE file, const void* data, size_t bytes) {
    DWORD n = 0;
    if (bytes > MAXDWORD || !WriteFile(file, data, static_cast<DWORD>(bytes), &n, nullptr) || n != bytes)
        throw std::runtime_error("写入失败，请检查可用磁盘空间。");
}
}  // namespace
ScratchFile::ScratchFile() {
    handle = CreateFileW(unique_name(std::filesystem::temp_directory_path()).c_str(),
                         GENERIC_READ | GENERIC_WRITE | DELETE, 0, nullptr, CREATE_NEW,
                         FILE_FLAG_DELETE_ON_CLOSE | FILE_ATTRIBUTE_TEMPORARY, nullptr);
    if (handle == INVALID_HANDLE_VALUE)
        throw std::runtime_error("无法创建临时文件，请检查临时目录和可用空间。");
}
ScratchFile::~ScratchFile() { CloseHandle(handle); }
uint64_t ScratchFile::size() const {
    std::lock_guard lock(io);
    return length;
}
void ScratchFile::append(const void* data, size_t count) {
    std::lock_guard lock(io);
    seek(handle, length);
    write_bytes(handle, data, count);
    length += count;
}
size_t ScratchFile::read(uint64_t offset, char* data, size_t capacity) const {
    std::lock_guard lock(io);
    if (offset >= length || !capacity) return 0;
    auto count = static_cast<DWORD>(std::min<uint64_t>({capacity, length - offset, MAXDWORD}));
    seek(handle, offset);
    DWORD n = 0;
    if (!ReadFile(handle, data, count, &n, nullptr) || n != count)
        throw std::runtime_error("读取临时文件失败。");
    return n;
}
std::string wave_header(uint64_t bytes) {
    std::string out;
    auto number = [&](uint64_t n, int width) {
        for (int i = 0; i < width; ++i) out.push_back(static_cast<char>(n >> (8 * i)));
    };
    bool large = bytes > UINT32_MAX - 36;
    out += large ? "RF64" : "RIFF";
    number(large ? UINT32_MAX : bytes + 36, 4);
    out += "WAVE";
    if (large) {
        out += "ds64";
        number(28, 4);
        number(bytes + 72, 8);
        number(bytes, 8);
        number(bytes / 2, 8);
        number(0, 4);
    }
    out += "fmt ";
    number(16, 4);
    number(1, 2);
    number(1, 2);
    number(32000, 4);
    number(64000, 4);
    number(2, 2);
    number(16, 2);
    out += "data";
    number(large ? UINT32_MAX : bytes, 4);
    return out;
}
void Recording::finish() { header = wave_header(pcm.size()); }
size_t Recording::read(uint64_t offset, char* data, size_t capacity) const {
    size_t prefix = 0;
    if (offset < header.size()) {
        prefix = std::min<size_t>(capacity, header.size() - offset);
        std::memcpy(data, header.data() + offset, prefix);
        if (prefix == capacity) return prefix;
    }
    return prefix + pcm.read(offset + prefix - header.size(), data + prefix, capacity - prefix);
}
void Recording::save(const std::filesystem::path& destination) const {
    auto temp = unique_name(destination.parent_path());
    auto file =
        CreateFileW(temp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) throw std::runtime_error("无法保存，请选择可写入的文件夹。");
    try {
        std::array<char, 65536> buffer;
        for (uint64_t pos = 0; pos < size();) {
            auto n = read(pos, buffer.data(), buffer.size());
            write_bytes(file, buffer.data(), n);
            pos += n;
        }
        if (!FlushFileBuffers(file)) throw std::runtime_error("无法完成文件写入，请检查磁盘空间。");
        CloseHandle(file);
        file = INVALID_HANDLE_VALUE;
        if (!MoveFileExW(temp.c_str(), destination.c_str(),
                         MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
            throw std::runtime_error("无法保存到所选位置，请检查文件是否正在使用。");
    } catch (...) {
        if (file != INVALID_HANDLE_VALUE) CloseHandle(file);
        DeleteFileW(temp.c_str());
        throw;
    }
}
