"""Check the released text encoder and prompt against independently prepared official v2 inputs."""

import argparse
import json
from pathlib import Path

import numpy as np


def check(oracle, captures):
    rows = json.loads((oracle / "report.json").read_text(encoding="utf-8"))
    assert len(rows) == 3
    for i, row in enumerate(rows):
        directory = captures / str(i + 3)
        np.testing.assert_array_equal(np.fromfile(directory / "text_seq.bin", "<i8"), row["phones"])
        np.testing.assert_array_equal(
            np.fromfile(directory / "prompts.bin", "<i8"), np.load(oracle / "prompt.npy").ravel()
        )
        expected = np.load(oracle / f"encoder-{i}.npy")
        value = np.fromfile(directory / "x.bin", "<f4").reshape(expected.shape)
        error = float(np.linalg.norm(value - expected) / np.linalg.norm(expected))
        assert error <= 0.025, error
        print(
            row["text"], "phone IDs and prompt codes exact, encoder relative L2", error, flush=True
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("oracle", type=Path)
    p.add_argument("captures", type=Path)
    a = p.parse_args()
    check(a.oracle, a.captures)
