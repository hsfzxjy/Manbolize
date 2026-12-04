"""Measure first generated signal at the default WASAPI render endpoint."""

import argparse
import ctypes as c
import json
import math
import time
from pathlib import Path

import numpy as np
import pyaudiowpatch as pa
from scipy.signal import correlate, resample_poly

from tests.integration.check_gui import wait
from tests.integration.check_stream import (
    COMPLETE,
    EXPORTING,
    GENERATING,
    LOADING,
    READY,
    TEXT,
    State,
    configure,
)


def check(package, out):
    out.mkdir(parents=True, exist_ok=False)
    dll = configure(package)
    core = dll.em_create()
    assert core

    def state():
        s = State()
        assert dll.em_snapshot(core, c.byref(s)) == 1
        return s

    try:
        assert dll.em_load(core, str(package / "files.json").encode(), 1) == 1
        s = wait(lambda: s if not (s := state()).flags & LOADING else None)
        assert s.flags & READY, s.message
        chunks = []
        with pa.PyAudio() as audio:
            endpoint = audio.get_default_wasapi_loopback()
            rate = int(endpoint["defaultSampleRate"])
            channels = int(endpoint["maxInputChannels"])

            def capture(data, frames, timestamps, status):
                chunks.append((time.perf_counter(), data))
                return None, pa.paContinue

            with audio.open(
                format=pa.paInt16,
                channels=channels,
                rate=rate,
                input=True,
                input_device_index=endpoint["index"],
                frames_per_buffer=256,
                stream_callback=capture,
            ):
                time.sleep(0.25)
                start = time.perf_counter()
                assert dll.em_generate(core, TEXT.encode(), 0, 1.0, 1) == 1
                complete = wait(lambda: s if not (s := state()).flags & GENERATING else None)
            assert complete.flags & COMPLETE, complete.message
        assert chunks, "No WASAPI loopback samples. Verify the default audio device."
        samples = []
        for _, data in chunks:
            mono = np.frombuffer(data, dtype="<i2").reshape(-1, channels).mean(axis=1)
            samples.append(mono)
        target = out / "source.wav"
        assert dll.em_export(core, str(target).encode()) == 1
        wait(lambda: not state().flags & EXPORTING)
        pcm = np.frombuffer(target.read_bytes()[44:], dtype="<i2").astype(float)
        gcd = math.gcd(rate, 32000)
        reference = resample_poly(pcm[:16000], rate // gcd, 32000 // gcd)
        reference -= reference.mean()
        recorded = np.concatenate(samples)[: rate * 8]
        corr = correlate(recorded, reference, mode="valid", method="fft")
        power = np.concatenate(([0.0], np.cumsum(recorded**2)))
        energy = power[len(reference) :] - power[: -len(reference)]
        normalized = abs(corr) / np.sqrt(np.maximum(energy, 1.0) * np.dot(reference, reference))
        sample = int(np.argmax(normalized))
        matching_audio = recorded[sample : sample + len(reference)]
        similarity = abs(float(np.corrcoef(matching_audio, reference)[0, 1]))
        envelope_frames = rate // 100
        cycles = len(reference) // envelope_frames

        def envelope(wave):
            blocks = wave[: cycles * envelope_frames].reshape(cycles, -1)
            return np.sqrt((blocks**2).mean(axis=1))

        envelope_similarity = float(
            np.corrcoef(envelope(reference), envelope(matching_audio))[0, 1]
        )
        assert similarity > 0.65 or (similarity > 0.35 and envelope_similarity > 0.75), (
            similarity,
            envelope_similarity,
        )
        # Locate the matched speech in a capture callback. Other system sounds can
        # precede this signal in the default endpoint mix.
        frame = sample + int(np.flatnonzero(np.abs(matching_audio) > 800)[0])
        for (stamp, _), block in zip(chunks, samples):
            if frame < len(block):
                first = stamp - start - (len(block) - frame) / rate
                break
            frame -= len(block)
        else:
            raise AssertionError("Matched frame missing from loopback capture")
        assert 0 < first < complete.synthesis_us / 1e6, first
        report = {
            "endpoint": endpoint["name"],
            "rate": rate,
            "first_playable_s": complete.first_pcm_us / 1e6,
            "first_device_position_s": complete.first_device_us / 1e6,
            "first_wasapi_signal_s": first,
            "synthesis_s": complete.synthesis_us / 1e6,
            "captured_to_export_correlation": similarity,
            "captured_to_export_envelope_correlation": envelope_similarity,
        }
        (out / "loopback.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(report, flush=True)
    finally:
        dll.em_destroy(core)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    check(a.package.resolve(), a.output.resolve())
