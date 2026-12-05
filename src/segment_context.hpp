#pragma once

#include <array>
#include <cstdint>
#include <functional>
#include <random>

namespace manbolize {

// The SDK invokes each model synchronously on the exact-segment caller's thread.
// The scoped pointer lets both inference backends see that request's state.
class SegmentContext {
    std::function<void()> check_;
    SegmentContext* previous_;

   public:
    std::array<std::default_random_engine, 3> random;
    bool used_accelerator = false;
    static inline thread_local SegmentContext* current = nullptr;

    SegmentContext(unsigned seed, std::function<void()> check)
        : check_(std::move(check)),
          previous_(current),
          random{std::default_random_engine(seed), std::default_random_engine(seed + 1),
                 std::default_random_engine(seed + 2)} {
        current = this;
    }
    ~SegmentContext() { current = previous_; }
    SegmentContext(const SegmentContext&) = delete;
    SegmentContext& operator=(const SegmentContext&) = delete;

    static void check() {
        if (current) current->check_();
    }
};

}  // namespace manbolize
