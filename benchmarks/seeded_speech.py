"""Compare voice packs on real requests with a repeatable per-phrase AR and VITS random stream."""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

import onnx
from onnx import helper

from tests.integration.check_http import TEXTS, measure, payload, request
from tests.integration.run_candidate import server
from tools.conversion.semantic_sampler import DECODERS

HOLDOUT = [
    "音乐会结束以后，他沿着长街走回银行。",
    "十月二十三日上午九点，列车从南京南站出发。",
    "请打开 USB 接口旁边的蓝色按钮。",
    "嗯，好。",
    "山里的雨停了，屋檐上的水还在往下滴。她合上手里的书，走到窗边听了一会儿。远处传来一声汽笛，晚班车已经过桥了。",
]


def seeded_stage(source, dest, seed):
    graphs = [*DECODERS, "vits_fp32.onnx"]
    shutil.copytree(
        source,
        dest,
        dirs_exist_ok=True,
        copy_function=os.link,
        ignore=shutil.ignore_patterns(*graphs, "manifest.json", "files.json"),
    )
    inventory = json.loads((source / "files.json").read_bytes())
    manifest = json.loads((source / "voice/manifest.json").read_bytes())
    for i, name in enumerate(graphs):
        rel = "voice/models/" + name
        model = onnx.load(source / rel, load_external_data=False)
        (random,) = [
            n for n in model.graph.node if n.op_type in ("RandomUniformLike", "RandomNormalLike")
        ]
        assert not any(a.name == "seed" for a in random.attribute)
        random.attribute.append(helper.make_attribute("seed", float(seed + i)))
        onnx.save(model, dest / rel)
        data = (dest / rel).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        inventory[rel] = [len(data), digest]
        next(r for r in manifest["models"] if r["file"] == "models/" + name)["sha256"] = digest
    data = json.dumps(manifest, indent=2).encode()
    (dest / "voice/manifest.json").write_bytes(data)
    inventory["voice/manifest.json"] = [len(data), hashlib.sha256(data).hexdigest()]
    (dest / "files.json").write_text(json.dumps(inventory), encoding="utf-8")
    return manifest["name"]


def run(source, output, seeds, repeat_first, texts):
    output.mkdir(parents=True, exist_ok=False)
    for seed in seeds:
        folder = output / str(seed)
        folder.mkdir()
        with tempfile.TemporaryDirectory(dir=output) as scratch:
            root = Path(scratch)
            voice = seeded_stage(source, root, seed)
            rows = []
            for index, text in enumerate(texts):
                count = 2 if repeat_first and index == 0 and seed == seeds[0] else 1
                for run_index in range(count):
                    # Reset all three random streams for this phrase by reloading the sessions.
                    with server(root, folder, "intel") as (port, _, _):
                        initial = json.loads(request(port, "GET", "/devices")[2])
                        status, kind, audio = request(
                            port, "POST", "/v1/audio/speech", payload(text, voice)
                        )
                        assert status == 200 and kind == "audio/wav", (status, audio[:200])
                        final = json.loads(request(port, "GET", "/devices")[2])
                        assert not final["fallback"] and all(
                            final[k] > initial[k]
                            for k in ("roberta_npu_runs", "semantic_encoder_gpu_runs")
                        )
                    path = folder / f"{index}.wav"
                    if run_index:
                        assert path.read_bytes() == audio, "Same-seed, same-model repeat differs"
                        print("Same-seed WAV byte-identical", flush=True)
                    else:
                        path.write_bytes(audio)
                        rows.append(
                            dict(
                                text=text,
                                seed=seed,
                                sha256=hashlib.sha256(audio).hexdigest(),
                                **measure(audio),
                            )
                        )
                        print(seed, index, rows[-1]["seconds"], flush=True)
            (folder / "report.json").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--seeds", nargs="+", type=int, default=[731, 1949])
    p.add_argument("--repeat-first", action="store_true")
    p.add_argument(
        "--holdout",
        action="store_true",
        help="Use the separate mixed, polyphonic and long-text corpus.",
    )
    args = p.parse_args()
    run(
        args.stage.resolve(),
        args.out.resolve(),
        args.seeds,
        args.repeat_first,
        HOLDOUT if args.holdout else TEXTS,
    )
