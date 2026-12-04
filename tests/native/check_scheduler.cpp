#include <windows.h>

#include <chrono>
#include <iostream>
#include <psapi.h>
#include <stdexcept>

#include "genie/scheduler.hpp"

static size_t committed() {
    PROCESS_MEMORY_COUNTERS_EX memory{};
    if (!GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&memory),
                              sizeof(memory)))
        throw std::runtime_error("Cannot measure process");
    return memory.PrivateUsage;
}
int main() {
    auto& scheduler = genie::Scheduler::instance();
    scheduler.initialize({});
    genie::Scheduler::TaskId first{};
    size_t warm = 0;
    for (int i = 0; i < 40000; ++i) {
        auto id = scheduler.submit([](const genie::CancellationToken&) {});
        if (!scheduler.wait(id, std::chrono::seconds(10))) return 1;
        if (i == 0) first = id;
        if (i == 3999) warm = committed();
    }
    auto end = committed();
    if (!scheduler.wait(first, std::chrono::milliseconds(0)) || scheduler.cancel(first)) return 2;
    std::cout << "40000 completed tasks. Private bytes after warmup " << warm << ", end " << end
              << ", change " << static_cast<long long>(end) - static_cast<long long>(warm) << "\n";
    scheduler.shutdown();
    // The unmodified registry grew by over 12 MB in this interval on the target host.
    return end > warm + 4 * 1024 * 1024 ? 3 : 0;
}
