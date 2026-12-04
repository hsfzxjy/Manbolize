"""Prepare and verify the four delivery assets from one application and voice stage."""

import hashlib
import json
import re
import shutil
import stat
import subprocess
import zipfile
from pathlib import Path, PureWindowsPath

from tools.packaging.identity import SHA, tool_version, version_parts
from tools.packaging.stage import ROOT, complete_voice, digest, inventory, stage, write_json

APP_META = "application.json"
VOICE_META = "release.json"
RELEASE_LIMIT = 2 * 1024**3
SCHEMA = 1
APP_BINARIES = ("Manbolize.exe", "ManbolizeCore.dll", "ManbolizeStudio.exe")
BASENAME = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_.() -]*")
HASH = re.compile(r"[a-f0-9]{64}")


def read_json(path):
    return json.loads(path.read_bytes())


def asset_name(version, suffix):
    version_parts(version)
    return f"Manbolize-{version}-{suffix}"


def asset_url(repo, version, name):
    return f"https://github.com/{repo}/releases/download/{version}/{name}"


def describe(path, repo, version):
    size = path.stat().st_size
    if not 0 < size < RELEASE_LIMIT:
        raise ValueError(f"{path.name}: {size} bytes exceeds GitHub's asset limit or is empty")
    return dict(
        name=path.name, url=asset_url(repo, version, path.name), size=size, sha256=digest(path)
    )


def matches(path, asset):
    return path.stat().st_size == asset["size"] and digest(path) == asset["sha256"]


def safe_name(name):
    if any(
        not BASENAME.fullmatch(part)
        or part.endswith((".", " "))
        or PureWindowsPath(part).is_reserved()
        for part in name.split("/")
    ):
        raise ValueError(f"Unsafe distribution path: {name!r}")
    return name


def identity(version, commit, compatibility_id):
    version_parts(version)
    if not SHA.fullmatch(commit) or not HASH.fullmatch(compatibility_id):
        raise ValueError("Invalid voice commit or compatibility digest")
    return dict(
        schema_version=SCHEMA, version=version, commit=commit, compatibility_id=compatibility_id
    )


def canonical_identity(voice):
    return identity(voice["version"], voice["commit"], voice["compatibility_id"])


def voice_inventory(folder):
    rows = inventory(folder)
    rows.pop(VOICE_META, None)
    manifest = read_json(folder / "manifest.json")
    if manifest["name"] != "mambo" or manifest["model_version"] != "v2":
        raise ValueError("Expected the official Mambo v2 voice")
    roles = {
        "chinese_hubert",
        "roberta",
        "t2s_encoder",
        "t2s_first_stage_decoder",
        "t2s_stage_decoder",
        "vits",
        "g2pm",
        "jieba",
        "english_cmu_dict",
        "english_pos_tagger",
        "english_g2p_model",
    }
    for model in manifest["models"]:
        roles.discard(model["role"])
        if rows[safe_name(model["file"])][1] != model["sha256"]:
            raise ValueError(
                f"Voice graph or dictionary fails its manifest digest: {model['file']}"
            )
    required = {
        "RIGHTS.txt",
        "reference/audio.wav",
        "reference/text.txt",
        "models/t2s_shared_fp32.bin",
        "models/vits_fp32.bin",
    }
    if roles or required - rows.keys():
        raise ValueError(f"Incomplete voice pack: {roles | (required - rows.keys())}")
    for name in rows:
        safe_name(name)
    return rows


def seal_voice(folder, plan):
    complete_voice(folder)
    meta = identity(plan["version"], plan["commit"], plan["compatibility_id"])
    write_json(folder / VOICE_META, dict(meta, files=voice_inventory(folder)))


def verify_voice(folder, voice):
    installed = read_json(folder / VOICE_META)
    if installed != dict(canonical_identity(voice), files=voice_inventory(folder)):
        raise ValueError(
            "Selected voice identity or installed inventory differs from release metadata"
        )


def archive_files(path, root, rows, prefix):
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED, compresslevel=5) as out:
        for name in sorted(rows):
            safe_name(name)
            out.write(root / name, prefix + name)


def zip_entries(archive, prefix):
    entries = {}
    folded = set()
    for info in archive.infolist():
        if not info.orig_filename.startswith(prefix):
            raise ValueError(f"Expected archive root {prefix}")
        name = safe_name(info.orig_filename[len(prefix) :])
        if name.lower() in folded or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
            raise ValueError(f"Duplicate or unsupported ZIP member {name}")
        entries[name] = info
        folded.add(name.lower())
    return entries


def check_zip(archive, entries, rows):
    if set(entries) != set(rows):
        raise ValueError("ZIP and declared inventory have different members")
    for name, (size, sha) in rows.items():
        if entries[name].file_size != size:
            raise ValueError(f"Incorrect size for ZIP member {name}")
        with archive.open(entries[name]) as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                raise ValueError(f"Incorrect digest for ZIP member {name}")


def unpack_voice(path, dest, voice):
    if not matches(path, voice["asset"]):
        raise ValueError("Published voice ZIP size or checksum mismatch")
    with zipfile.ZipFile(path) as archive:
        entries = zip_entries(archive, "voice/")
        if VOICE_META not in entries or entries[VOICE_META].file_size > 1024**2:
            raise ValueError("Voice ZIP is missing its identity or its metadata is too large")
        meta = json.loads(archive.read(entries[VOICE_META]))
        rows = meta.pop("files")
        if (
            meta != canonical_identity(voice)
            or VOICE_META in rows
            or set(entries) != rows.keys() | {VOICE_META}
        ):
            raise ValueError("Voice ZIP identity or inventory mismatch")
        if sum(row.file_size for row in entries.values()) > 4 * 1024**3:
            raise ValueError("Voice ZIP expands beyond the supported maximum")
        dest.mkdir(parents=True, exist_ok=False)
        for name, entry in entries.items():
            if name != VOICE_META and entry.file_size != rows[name][0]:
                raise ValueError(f"Voice ZIP size mismatch: {name}")
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
    verify_voice(dest, voice)


def installer(directory, path, owned, version, *, update=False):
    directory, path = directory.resolve(), path.resolve()
    # These paths come from the inventory used to generate and validate all package formats.
    names = [Path(safe_name(name)) for name in sorted(owned)]
    dirs = sorted(
        {parent for name in names for parent in name.parents if parent != Path(".")},
        key=lambda part: (-len(part.parts), str(part)),
    )
    listing = path.parent.parent / "uninstall-files.nsh"
    listing.write_text(
        "\n".join(
            [f'Delete "$INSTDIR\\{name}"' for name in names]
            + [f'RMDir "$INSTDIR\\{name}"' for name in dirs]
        ),
        encoding="utf-8-sig",
    )
    subprocess.run(
        [
            ROOT / ".cache/nsis-3.13/makensis.exe",
            "/V2",
            "/INPUTCHARSET",
            "UTF8",
            "/DRELEASE",
            "/DMAMBO",
            "/DSTUDIO",
            *(["/DUPDATE"] if update else []),
            f"/DVERSION={version}",
            f"/DNUMERIC={tool_version(version)}.0",
            f"/DPACKAGE={directory}",
            f"/DOWNED={listing}",
            f"/DOUTPUT={path}",
            ROOT / "packaging/setup.nsi",
        ],
        check=True,
    )


def package(output, plan, voice_dir, native, studio):
    version, repo = plan["version"], plan["repo"]
    assets = output / "assets"
    assets.mkdir(parents=True, exist_ok=False)
    voice = plan.get("voice")
    if voice is None:
        voice = read_json(voice_dir / VOICE_META)
        expected = identity(version, plan["commit"], plan["compatibility_id"])
        if canonical_identity(voice) != expected:
            raise ValueError("New voice identity differs from the build plan")
        voice = dict(expected, new_package=True)
        path = assets / asset_name(version, "voice.zip")
        verify_voice(voice_dir, voice)
        rows = inventory(voice_dir)
        archive_files(path, voice_dir, rows, "voice/")
        with zipfile.ZipFile(path) as archive:
            check_zip(archive, zip_entries(archive, "voice/"), rows)
        voice["asset"] = describe(path, repo, version)
        voice_key = "voice"
    else:
        if voice["compatibility_id"] != plan["compatibility_id"]:
            raise ValueError("Reused voice has a different compatibility identity")
        verify_voice(voice_dir, voice)
        voice = dict(voice, new_package=False)
        path = assets / asset_name(version, f"voice-ref-{voice['version']}.txt")
        path.write_text(
            f"Application release {version}\nCompatible voice release {voice['version']}\n"
            f"Voice source commit {voice['commit']}\nVoice package {voice['asset']['name']}\n"
            f"Download {voice['asset']['url']}\nCompatibility ID {voice['compatibility_id']}\n"
            "Voice data is unchanged in this release. Complete packages include this exact voice.\n",
            encoding="utf-8",
        )
        voice_key = "voice_ref"
    descriptions = {voice_key: describe(path, repo, version)}
    dest = output / "Manbolize"
    stage(dest, voice_dir, native=native, studio=studio, sealed=True)
    files = read_json(dest / "files.json")
    app = {name: row for name, row in files.items() if not name.startswith("voice/")}
    if not set(APP_BINARIES) <= app.keys():
        raise ValueError("Staged application is missing a GUI or the shared engine")
    write_json(
        dest / APP_META,
        dict(
            schema_version=SCHEMA,
            version=version,
            commit=plan["commit"],
            voice_compatibility_id=voice["compatibility_id"],
            files=app,
        ),
    )
    files[APP_META] = [(dest / APP_META).stat().st_size, digest(dest / APP_META)]
    write_json(dest / "files.json", files)
    files = inventory(dest)
    portable = assets / asset_name(version, "portable.zip")
    archive_files(portable, dest, files, "Manbolize/")
    with zipfile.ZipFile(portable) as archive:
        check_zip(archive, zip_entries(archive, "Manbolize/"), files)
    descriptions["portable"] = describe(portable, repo, version)

    app_only = output / "application"
    app_only.mkdir()
    for name in [*app, APP_META]:
        target = app_only / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dest / name, target)
    if inventory(app_only) != {name: files[name] for name in [*app, APP_META]}:
        raise ValueError("Application-only files differ from the complete distribution")
    for kind, directory in (("setup", dest), ("update", app_only)):
        path = assets / asset_name(version, f"{kind}.exe")
        installer(directory, path, files, version, update=kind == "update")
        descriptions[kind] = describe(path, repo, version)
    release = dict(
        schema_version=SCHEMA,
        version=version,
        commit=plan["commit"],
        voice=voice,
        assets=descriptions,
    )
    write_json(assets / asset_name(version, "release.json"), release)
    return release
