"""Local and CI entry points for the CalVer distribution."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.packaging.github_release import (
    GitHub,
    check_publication_rights,
    notes,
    plan_release,
    publish,
)
from tools.packaging.identity import git, history, tool_version, version_parts
from tools.packaging.release_package import package, read_json, seal_voice, unpack_voice
from tools.packaging.stage import ROOT, write_json


def compile_app(directory, version, new_voice):
    import openvino

    from tools.build.bootstrap import bootstrap

    bootstrap(installer=True, voice=new_voice)
    openvino_root = Path(openvino.__file__).parent
    native = directory / "native"
    subprocess.run(
        [
            "cmake",
            "-S",
            ROOT,
            "-B",
            native,
            "-G",
            "Visual Studio 17 2022",
            "-A",
            "x64",
            f"-DOPENVINO_ROOT={openvino_root}",
            f"-DPython3_EXECUTABLE={sys.executable}",
            f"-DMANBOLIZE_VERSION={version}",
            "-DMANBOLIZE_EXPERIMENTS=OFF",
        ],
        check=True,
    )
    targets = ["Manbolize", *(["FreezeVoice", "StageGate"] if new_voice else [])]
    subprocess.run(
        ["cmake", "--build", native, "--config", "Release", "--target", *targets, "-j", "4"],
        check=True,
    )
    native = native / "Release"
    studio = directory / "studio"
    env = dict(
        os.environ,
        MANBOLIZE_VERSION=version,
        MANBOLIZE_NATIVE_DIR=str(native),
        TAURI_CONFIG=json.dumps({"version": tool_version(version)}),
    )
    subprocess.run(
        [
            "cargo",
            "build",
            "--manifest-path",
            ROOT / "studio/Cargo.toml",
            "--release",
            "--locked",
            "--target-dir",
            studio,
            "-j",
            "4",
        ],
        check=True,
        env=env,
    )
    return native, studio / "release/ManbolizeStudio.exe"


def reuse_voice(plan, directory, dest):
    voice = plan["voice"]
    client = GitHub(plan["repo"])
    filename = voice["asset"]["name"]
    client.download(voice["version"], filename, directory)
    unpack_voice(directory / filename, dest, voice)


def build(plan, output, *, prepared=None):
    if git("rev-parse", "HEAD") != plan["commit"]:
        raise ValueError("Checkout does not match the frozen release commit")
    if git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("Release packaging requires an unchanged tracked checkout")
    version_parts(plan["version"])
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    new_voice = "voice" not in plan
    voice = output / "voice"
    if not new_voice:
        reuse_voice(plan, output, voice)
    os.environ.pop("GH_TOKEN", None)
    native, studio = compile_app(output / "build", plan["version"], new_voice and prepared is None)
    if new_voice:
        if prepared is not None:
            shutil.copytree(prepared, voice)
        else:
            from tools.conversion.mambo import build_voice

            with tempfile.TemporaryDirectory(prefix="model-work-", dir=output) as work:
                build_voice(Path(work) / "conversion", voice, native)
        seal_voice(voice, plan)
    release = package(output, plan, voice, native, studio)
    (output / "notes.md").write_text(notes(plan, release), encoding="utf-8")
    print(json.dumps(release, indent=2))
    return release


def plan_ci(destination):
    commit = os.environ["GITHUB_SHA"]
    if git("rev-parse", "HEAD") != commit:
        raise ValueError("Checkout does not match the triggering commit")
    client = GitHub(os.environ["GITHUB_REPOSITORY"])
    plan = plan_release(client, commit)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as handle:
        if plan is None:
            print("The candidate commit is already published.")
            print("release=false", file=handle)
            return
        check_publication_rights()
        write_json(destination, plan)
        print("release=true", file=handle)
        print(f"version={plan['version']}", file=handle)
        print(f"commit={commit}", file=handle)
        print(f"new_voice={str('voice' not in plan).lower()}", file=handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    local = commands.add_parser("local", help="Build a complete local CalVer candidate")
    local.add_argument("version")
    local.add_argument("output", type=Path)
    local.add_argument("--repo", default="hsfzxjy/Manbolize")
    local.add_argument("--prepared-voice", type=Path, help="Use a verified pre-staging Mambo pack")
    ci_plan = commands.add_parser(
        "plan", help="Freeze an official CI release or report an unchanged commit"
    )
    ci_plan.add_argument("plan", type=Path)
    ci_build = commands.add_parser("build", help="Build from a frozen release plan")
    ci_build.add_argument("plan", type=Path)
    ci_build.add_argument("output", type=Path)
    extract = commands.add_parser(
        "unpack-voice", help="Verify a released voice ZIP and extract voice files"
    )
    extract.add_argument("release_json", type=Path)
    extract.add_argument("zip", type=Path)
    extract.add_argument("voice_directory", type=Path)
    ci_publish = commands.add_parser("publish", help="Upload a verified draft and publish it in CI")
    ci_publish.add_argument("assets", type=Path)
    ci_publish.add_argument("notes", type=Path)
    args = parser.parse_args()
    if args.command == "local":
        commit = git("rev-parse", "HEAD")
        compatible, changes = history(commit)
        plan = dict(
            repo=args.repo,
            version=args.version,
            commit=commit,
            compatibility_id=compatible,
            breakpoints=changes,
        )
        build(plan, args.output, prepared=args.prepared_voice)
    elif args.command == "plan":
        plan_ci(args.plan)
    elif args.command == "build":
        build(read_json(args.plan), args.output)
    elif args.command == "unpack-voice":
        unpack_voice(args.zip, args.voice_directory, read_json(args.release_json)["voice"])
    elif args.command == "publish":
        publish(
            GitHub(os.environ["GITHUB_REPOSITORY"]),
            args.assets,
            args.notes,
            os.environ["RELEASE_VERSION"],
            os.environ["GITHUB_SHA"],
        )


if __name__ == "__main__":
    main()
