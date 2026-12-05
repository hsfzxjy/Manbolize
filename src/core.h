#pragma once
#include <stdint.h>

#ifdef EM_CORE_BUILD
#define EM_CORE __declspec(dllexport)
#else
#define EM_CORE __declspec(dllimport)
#endif

#ifdef __cplusplus
#define EM_NOEXCEPT noexcept
extern "C" {
#else
#define EM_NOEXCEPT
#endif

typedef struct em_core em_core;

enum em_flags {
    EM_LOADING = 1u << 0,
    EM_READY = 1u << 1,
    EM_GENERATING = 1u << 2,
    EM_CANCELLING = 1u << 3,
    EM_COMPLETE = 1u << 4,
    EM_CANCELLED = 1u << 5,
    EM_EXPORTING = 1u << 6,
    EM_HTTP_BUSY = 1u << 7,
    EM_INTEL = 1u << 8,
};
enum em_transport { EM_STOPPED, EM_PLAYING, EM_PAUSED, EM_BUFFERING, EM_ENDED };
enum em_action { EM_PLAY, EM_PAUSE, EM_STOP, EM_SEEK };

typedef struct em_state {
    uint64_t take, segments, available, position, stride, bins;
    uint64_t first_pcm_us, first_device_us, synthesis_us, underruns;
    uint32_t flags, transport, port, npu_runs, gpu_runs, cpu_requests;
    char voice[96], devices[128], fallback[256], message[1024];
} em_state;

// v1: all strings are NUL-terminated UTF-8. Paths must be absolute. The handle owns its
// model, service, audio device and scratch recordings. Calls on a live handle are serialized
// internally. The caller must quiesce all calls before destroy, which cancels and joins workers.
// Functions never retain pointers supplied by callers or call back into their code.
// Commands return 1 when accepted, 0 on invalid input or current state, -1 on internal failure.
// State/message reports asynchronous failures. Position, stride and available are 32 kHz frames.
EM_CORE em_core* em_create(void) EM_NOEXCEPT;
EM_CORE void em_destroy(em_core* core) EM_NOEXCEPT;
EM_CORE int em_load(em_core* core, const char* index, int intel) EM_NOEXCEPT;
EM_CORE int em_generate(em_core* core, const char* source, int file, double speed,
                        int autoplay) EM_NOEXCEPT;
EM_CORE int em_cancel(em_core* core) EM_NOEXCEPT;

EM_CORE int em_snapshot(em_core* core, em_state* out) EM_NOEXCEPT;
EM_CORE int em_control(em_core* core, uint32_t action, uint64_t frame) EM_NOEXCEPT;
EM_CORE int em_export(em_core* core, const char* path) EM_NOEXCEPT;
// Zero disables the service. Binding and draining clients happen asynchronously.
EM_CORE int em_http(em_core* core, uint32_t port) EM_NOEXCEPT;
// Copy at most capacity [min,max] pairs, starting at offset. -1 means take/stride changed.
EM_CORE int em_waveform(em_core* core, uint64_t take, uint64_t stride, uint64_t offset,
                        uint32_t capacity, int16_t* pairs) EM_NOEXCEPT;

// Studio's pure splitter writes up to capacity UTF-8 byte [begin,end) pairs and
// returns the total required pair count, or -1 on failure.
EM_CORE int em_segment_spans(const char* source, uint64_t capacity, uint64_t* pairs) EM_NOEXCEPT;
// Render exactly one splitter unit to a private WAV without attaching it to playback.
// EM_GENERATING remains set through file publication. A failure is reported in message.
EM_CORE int em_render_segment(em_core* core, const char* source, double speed,
                              const char* destination) EM_NOEXCEPT;
EM_CORE uint32_t em_segment_silence_ms(void) EM_NOEXCEPT;

// Private Studio API. One admitted operation owns the engine's synthesis slot.
// Render calls may overlap up to the returned context count. Join all calls and
// end the operation before destroying the core. Use a separate message buffer per call.
// The cancellation callback runs synchronously on the calling thread.
typedef struct em_studio_job em_studio_job;
typedef int (*em_studio_cancelled)(const void* context);
EM_CORE em_core* em_create_studio(void) EM_NOEXCEPT;
EM_CORE em_studio_job* em_studio_begin(em_core* core, unsigned* contexts) EM_NOEXCEPT;
EM_CORE int em_studio_render(em_studio_job* job, const char* text, double speed, unsigned seed,
                             const char* path, em_studio_cancelled cancelled, const void* context,
                             char message[1024]) EM_NOEXCEPT;
EM_CORE void em_studio_end(em_studio_job* job) EM_NOEXCEPT;

#ifdef __cplusplus
}
#endif
