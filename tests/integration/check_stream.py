"""Exercise the shared Windows ABI with real speech and verify stream metrics and PCM peaks."""

import argparse
import array
import ctypes as c
import json
import os
import time
from pathlib import Path

from tests.integration.check_gui import wait
from tests.integration.check_http import measure

LOADING, READY, GENERATING, CANCELLING, COMPLETE, CANCELLED, EXPORTING = (1 << x for x in range(7))
STOPPED, PLAYING, PAUSED, BUFFERING, ENDED = range(5)
PLAY, PAUSE, STOP, SEEK = range(4)
TEXT = "清晨，我推开窗。河边的雾散了，远处传来渡船的汽笛声。\n\n我带着笔记本，走过雨后的石板路。山谷里传来一阵鸟鸣。"


class State(c.Structure):
    _fields_ = (
        [
            (name, c.c_uint64)
            for name in (
                "take segments available position stride bins first_pcm_us first_device_us "
                "synthesis_us underruns"
            ).split()
        ]
        + [
            (name, c.c_uint32)
            for name in "flags transport port npu_runs gpu_runs cpu_requests".split()
        ]
        + [
            ("voice", c.c_char * 96),
            ("devices", c.c_char * 128),
            ("fallback", c.c_char * 256),
            ("message", c.c_char * 1024),
        ]
    )


def configure(root):
    library = root / "ManbolizeCore.dll"
    if not library.is_file():
        library = root / "EasyManboCore.dll"
    dll = c.CDLL(str(library), winmode=0x100 | 0x800)
    h, u, n, s = c.c_void_p, c.c_uint32, c.c_uint64, c.c_char_p
    signatures = {
        "create": (h, []),
        "destroy": (None, [h]),
        "load": (c.c_int, [h, s, c.c_int]),
        "generate": (c.c_int, [h, s, c.c_int, c.c_double, c.c_int]),
        "cancel": (c.c_int, [h]),
        "snapshot": (c.c_int, [h, c.POINTER(State)]),
        "control": (c.c_int, [h, u, n]),
        "export": (c.c_int, [h, s]),
        "http": (c.c_int, [h, u]),
        "waveform": (c.c_int, [h, n, n, n, u, c.POINTER(c.c_int16)]),
    }
    for name, (returns, args) in signatures.items():
        fn = getattr(dll, f"em_{name}")
        fn.restype, fn.argtypes = returns, args
    return dll


def check(root, output, cpu):
    output.mkdir(parents=True, exist_ok=False)
    dll = configure(root)
    core = dll.em_create()
    assert core

    def snapshot():
        state = State()
        assert dll.em_snapshot(core, c.byref(state)) == 1
        return state

    def when(predicate, timeout=90):
        return wait(lambda: s if predicate(s := snapshot()) else None, timeout)

    def start(text, speed, autoplay=1):
        assert dll.em_generate(core, text.encode(), 0, speed, autoplay) == 1

    def control(action, frame=0):
        assert dll.em_control(core, action, frame) == 1

    try:
        t0 = time.perf_counter()
        assert dll.em_load(core, str(root / "files.json").encode(), not cpu) == 1
        loaded = when(lambda s: not s.flags & LOADING)
        load_s = time.perf_counter() - t0
        assert loaded.flags & READY, loaded.message
        start(TEXT, 1.50)
        overlap = when(lambda s: s.flags & GENERATING and s.position > 0)
        assert (
            overlap.available > 0
            and overlap.position <= overlap.available
            and overlap.segments >= 1
        )
        control(PAUSE)
        paused = snapshot()
        assert paused.transport == PAUSED
        time.sleep(0.2)
        assert snapshot().position == paused.position
        desired = paused.available // 3
        control(SEEK, desired)
        assert snapshot().position == desired
        assert dll.em_control(core, SEEK, (1 << 64) - 1) == 0
        control(PLAY)
        complete = when(lambda s: not s.flags & GENERATING)
        assert complete.flags & COMPLETE, complete.message
        assert 0 < overlap.first_pcm_us <= overlap.first_device_us < complete.synthesis_us
        path = output / "streamed.wav"
        assert dll.em_export(core, str(path).encode()) == 1
        exported = when(lambda s: not s.flags & EXPORTING)
        assert path.is_file(), exported.message
        wav = path.read_bytes()
        pcm = array.array("h")
        pcm.frombytes(wav[44:])
        assert len(pcm) == complete.available
        peaks = (c.c_int16 * (2 * complete.bins))()
        assert (
            dll.em_waveform(core, complete.take, complete.stride, 0, complete.bins, peaks)
            == complete.bins
        )
        expected = [
            value
            for i in range(0, len(pcm), complete.stride)
            for value in (min(pcm[i : i + complete.stride]), max(pcm[i : i + complete.stride]))
        ]
        assert list(peaks) == expected
        control(STOP)
        assert snapshot().transport == STOPPED and snapshot().position == 0

        start(TEXT * 5, 0.75)
        again = when(lambda s: s.flags & GENERATING and s.position > 0)
        assert again.take != complete.take
        assert dll.em_waveform(core, complete.take, complete.stride, 0, 1, peaks) == -1
        assert dll.em_cancel(core) == 1
        assert snapshot().transport == STOPPED
        cancelled = when(lambda s: not s.flags & GENERATING)
        assert cancelled.flags & CANCELLED and cancelled.take == complete.take

        start("好！", 1.0)
        short = when(lambda s: not s.flags & GENERATING)
        assert short.take != complete.take and short.flags & COMPLETE
        end = when(lambda s: s.transport == ENDED)
        assert end.position == end.available
        if not cpu:
            assert short.npu_runs and short.gpu_runs and not short.fallback, short.fallback

        report = {
            "load_s": load_s,
            "first_playable_s": overlap.first_pcm_us / 1e6,
            "first_device_position_s": overlap.first_device_us / 1e6,
            "synthesis_s": complete.synthesis_us / 1e6,
            "underruns": complete.underruns,
            "segments": complete.segments,
            "npu_runs": short.npu_runs,
            "gpu_runs": short.gpu_runs,
            "audio": measure(wav),
        }
        start(TEXT * 2, 1.0)
        when(lambda s: s.flags & GENERATING and s.position > 0)
        close = time.perf_counter()
        dll.em_destroy(core)
        core = None
        report["active_close_s"] = time.perf_counter() - close
        assert report["active_close_s"] < 20
        (output / "stream.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)
    finally:
        if core:
            dll.em_destroy(core)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args()
    os.environ["PATH"] = str(Path(os.environ["WINDIR"]) / "System32")
    check(args.package.resolve(), args.output.resolve(), args.cpu)
