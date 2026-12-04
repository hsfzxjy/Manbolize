#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

#include "recording.hpp"
namespace {
void check(bool condition) {
    if (!condition) throw std::runtime_error("Recording check failed");
}
uint64_t little(const std::string& header, size_t offset, int bytes) {
    uint64_t n = 0;
    while (bytes) n = n * 256 + static_cast<unsigned char>(header.at(offset + --bytes));
    return n;
}
}  // namespace
int wmain(int argc, wchar_t** argv) {
    if (argc != 2 || std::filesystem::exists(argv[1])) return 2;
    constexpr uint64_t boundary = uint64_t{1} << 32;
    auto ordinary = wave_header(boundary - 38);
    check(ordinary.size() == 44 && ordinary.substr(0, 4) == "RIFF" &&
          little(ordinary, 4, 4) == boundary - 2);
    auto large = wave_header(boundary - 36);
    check(large.size() == 80 && large.substr(0, 4) == "RF64" && large.substr(12, 4) == "ds64" &&
          little(large, 20, 8) == boundary + 36 && little(large, 28, 8) == boundary - 36 &&
          little(large, 36, 8) == (boundary - 36) / 2 && little(large, 76, 4) == UINT32_MAX);
    Recording sample;
    std::vector<char> pcm(160000);
    for (size_t i = 0; i < pcm.size(); ++i) pcm[i] = static_cast<char>((i * 7) % 251);
    sample.pcm.append(pcm.data(), 203);
    sample.pcm.append(pcm.data() + 203, pcm.size() - 203);
    sample.finish();
    std::string expected = wave_header(pcm.size()) + std::string(pcm.begin(), pcm.end());
    std::array<char, 13> part;
    for (size_t i = 0; i <= expected.size(); i += 7) {
        auto n = sample.read(i, part.data(), part.size());
        check(expected.substr(i, 13) == std::string_view(part.data(), n));
    }
    sample.save(argv[1]);
    std::ifstream result(std::filesystem::path(argv[1]), std::ios::binary);
    const std::string exported{std::istreambuf_iterator<char>(result), {}};
    check(exported == expected);
    std::cout << "PASS RIFF/RF64 boundary, random reads and complete WAV export\n";
}
