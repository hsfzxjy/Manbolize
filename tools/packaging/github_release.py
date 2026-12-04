"""GitHub-specific release discovery and draft publication."""

from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from tools.packaging.identity import allocate, git, history, version_parts
from tools.packaging.release_package import (
    HASH,
    RELEASE_LIMIT,
    SCHEMA,
    asset_name,
    asset_url,
    canonical_identity,
    matches,
    read_json,
)
from tools.packaging.stage import digest

MARKER = "<!-- manbolize-official-release:v1 -->"


class GitHub:
    def __init__(self, repo):
        self.repo = repo

    def api(self, route, *args):
        return json.loads(
            subprocess.check_output(
                ["gh", "api", f"repos/{self.repo}/{route}", *args], encoding="utf-8"
            )
        )

    def releases(self):
        pages = self.api("releases?per_page=100", "--paginate", "--slurp")
        return [release for page in pages for release in page]

    def download(self, version, name, directory):
        subprocess.run(
            [
                "gh",
                "release",
                "download",
                version,
                "--pattern",
                name,
                "--dir",
                directory,
                "--repo",
                self.repo,
            ],
            check=True,
        )


def official(release):
    if release["draft"] or release["prerelease"] or not release["published_at"]:
        return False
    if MARKER not in (release["body"] or ""):
        return False
    version_parts(release["tag_name"])
    return True


def remote_asset(release, name, expected=None):
    entries = [row for row in release["assets"] if row["name"] == name]
    if len(entries) != 1 or entries[0]["state"] != "uploaded":
        raise ValueError(f"{release['tag_name']} is missing uploaded asset {name}")
    entry = entries[0]
    if expected is not None:
        if entry["size"] != expected["size"]:
            raise ValueError(f"GitHub asset size disagrees with metadata: {name}")
        if entry.get("digest") not in (None, "sha256:" + expected["sha256"]):
            raise ValueError(f"GitHub asset SHA-256 disagrees with metadata: {name}")
        # GitHub can assign draft assets temporary untagged URLs until publication.
        if not release["draft"] and entry["browser_download_url"] != expected["url"]:
            raise ValueError(f"GitHub asset download URL disagrees with metadata: {name}")
    return entry


def check_asset(asset, repo, version, expected_name):
    if (
        asset["name"] != expected_name
        or asset["url"] != asset_url(repo, version, expected_name)
        or not isinstance(asset["size"], int)
        or not 0 < asset["size"] < RELEASE_LIMIT
        or not HASH.fullmatch(asset["sha256"])
    ):
        raise ValueError(f"Invalid release metadata for {expected_name}")


def check_metadata(repo, data, version, commit):
    if data["schema_version"] != SCHEMA or data["version"] != version or data["commit"] != commit:
        raise ValueError(f"{version} release metadata does not identify its source tag")
    voice = data["voice"]
    canonical_identity(voice)
    if voice["schema_version"] != SCHEMA:
        raise ValueError(f"{version} has an unsupported voice metadata schema")
    new_voice = voice["new_package"]
    if not isinstance(new_voice, bool) or new_voice != (voice["version"] == version):
        raise ValueError(f"{version} has an inconsistent voice reference")
    if voice["version"] > version or (new_voice and voice["commit"] != commit):
        raise ValueError(f"{version} has an invalid voice source")
    voice_zip = asset_name(voice["version"], "voice.zip")
    check_asset(voice["asset"], repo, voice["version"], voice_zip)
    names = {"setup": "setup.exe", "portable": "portable.zip", "update": "update.exe"}
    if new_voice:
        names["voice"] = "voice.zip"
        if voice["asset"] != data["assets"].get("voice"):
            raise ValueError("New voice asset and inventory disagree")
    else:
        names["voice_ref"] = f"voice-ref-{voice['version']}.txt"
    if names.keys() != data["assets"].keys():
        raise ValueError(f"{version} has unexpected release assets")
    for kind, suffix in names.items():
        check_asset(data["assets"][kind], repo, version, asset_name(version, suffix))


def load_metadata(client, release, cwd=None):
    version = release["tag_name"]
    sha = git("rev-parse", "--verify", f"refs/tags/{version}^{{commit}}", cwd=cwd)
    name = asset_name(version, "release.json")
    expected = remote_asset(release, name)
    if not 0 < expected["size"] < 1024**2:
        raise ValueError(f"Unexpected release JSON size for {version}")
    with tempfile.TemporaryDirectory() as tmp:
        client.download(version, name, tmp)
        path = Path(tmp) / name
        if path.stat().st_size != expected["size"] or expected.get("digest") not in (
            None,
            "sha256:" + digest(path),
        ):
            raise ValueError(f"Incomplete release JSON for {version}")
        data = read_json(path)
    check_metadata(client.repo, data, version, sha)
    for asset in data["assets"].values():
        remote_asset(release, asset["name"], asset)
    return data


def plan_release(client, candidate, *, cwd=None, now=None):
    now = now or datetime.now(timezone.utc)
    all_releases = client.releases()
    published = {r["tag_name"]: r for r in all_releases if official(r)}
    previous = load_metadata(client, published[max(published)], cwd) if published else None
    # Always validate ancestry and history before using a published release as the baseline.
    compatible, changes = history(candidate, previous["commit"] if previous else None, cwd=cwd)
    if previous:
        old_id, _ = history(previous["commit"], previous["commit"], cwd=cwd)
        if previous["voice"]["compatibility_id"] != old_id:
            raise ValueError("Previous official version has an unexpected voice compatibility ID")
        if previous["commit"] == candidate:
            return None
    occupied = {r["tag_name"] for r in all_releases} | set(
        git("tag", "--list", cwd=cwd).splitlines()
    )
    plan = dict(
        repo=client.repo,
        version=allocate(occupied, now),
        commit=candidate,
        compatibility_id=compatible,
        previous=previous,
        breakpoints=changes,
    )
    if previous and not changes:
        voice = previous["voice"]
        start = published.get(voice["version"])
        if start is None:
            raise ValueError(f"Missing compatible voice release {voice['version']}")
        original = previous if voice["new_package"] else load_metadata(client, start, cwd)
        source = original["voice"]
        if not source["new_package"] or dict(source, new_package=voice["new_package"]) != voice:
            raise ValueError("Voice reference does not resolve directly to its published ZIP")
        source_id, extra = history(previous["commit"], source["commit"], cwd=cwd)
        if extra or source_id != compatible:
            raise ValueError("Voice ZIP source is outside the compatible release interval")
        plan["voice"] = voice
    return plan


def notes(plan, release):
    version, commit, voice = release["version"], release["commit"], release["voice"]
    repo = plan["repo"]
    previous = plan.get("previous")
    lines = [
        MARKER,
        f"# Manbolize {version}",
        "",
        f"Application source commit `{commit}`.",
        f"Voice package {voice['version']} from `{voice['commit']}`.",
        f"Voice compatibility ID `{voice['compatibility_id']}`.",
        "",
    ]
    if previous:
        compare = f"https://github.com/{repo}/compare/{previous['version']}...{commit}"
        lines.extend(
            [
                f"Changes since [{previous['version']}]({compare}) (`{previous['commit']}`)",
                "",
                *[
                    f"- {entry}"
                    for entry in git(
                        "log",
                        "--topo-order",
                        "--abbrev=12",
                        "--format=%h %s",
                        f"{previous['commit']}..{commit}",
                    ).splitlines()
                ],
                "",
            ]
        )
    else:
        lines.extend(["This is the first official Manbolize release.", ""])
    for _, subject, reason in plan.get("breakpoints", ()):
        lines.append(f"- Voice breakpoint **{subject}** — {reason}")
    if voice["new_package"]:
        voice_line = f"- Voice ZIP contains the new complete voice package {voice['version']}."
    else:
        version_url = f"https://github.com/{repo}/releases/tag/{voice['version']}"
        voice_line = (
            f"- Voice reference points to [{voice['version']}]({version_url}). "
            f"[Download the compatible voice ZIP]({voice['asset']['url']})."
        )
    lines.extend(
        [
            "",
            "## Downloads",
            "",
            "- Setup installs or repairs both desktop interfaces and all offline voice files.",
            "- Portable ZIP runs after extraction and includes both interfaces and the voice.",
            "- Update replaces the application files in a compatible CalVer installation.",
            voice_line,
            "- Release JSON lists the published asset sizes, SHA-256 digests and voice identity.",
            "",
        ]
    )
    return "\n".join(lines)


def publish(client, assets, notes_path, version, commit):
    if git("rev-parse", "HEAD") != commit:
        raise ValueError("Publication checkout does not match the frozen commit")
    data = read_json(assets / asset_name(version, "release.json"))
    check_metadata(client.repo, data, version, commit)
    metadata = assets / asset_name(version, "release.json")
    paths = [assets / asset["name"] for asset in data["assets"].values()]
    for path, asset in zip(paths, data["assets"].values(), strict=True):
        if not matches(path, asset):
            raise ValueError(f"Local artifact validation failed: {path.name}")
    # The concurrency group covers discovery through publication. Recheck with the write
    # token because read-only runs cannot necessarily see an unfinished draft.
    if any(row["tag_name"] == version for row in client.releases()):
        raise ValueError(f"A release or draft already occupies {version}")
    client.api("git/refs", "-X", "POST", "-f", f"ref=refs/tags/{version}", "-f", f"sha={commit}")
    subprocess.run(
        [
            "gh",
            "release",
            "create",
            version,
            "--draft",
            "--verify-tag",
            "--title",
            f"Manbolize {version}",
            "--notes-file",
            notes_path,
            "--repo",
            client.repo,
        ],
        check=True,
    )
    subprocess.run(
        ["gh", "release", "upload", version, *paths, metadata, "--repo", client.repo], check=True
    )
    (draft,) = [r for r in client.releases() if r["tag_name"] == version and r["draft"]]
    for asset in data["assets"].values():
        remote_asset(draft, asset["name"], asset)
    uploaded = remote_asset(draft, metadata.name)
    if (
        uploaded["size"] != metadata.stat().st_size
        or uploaded.get("digest") not in (None, "sha256:" + digest(metadata))
        or len(draft["assets"]) != len(paths) + 1
    ):
        raise ValueError("Draft inventory is incomplete")
    subprocess.run(
        ["gh", "release", "edit", version, "--draft=false", "--repo", client.repo], check=True
    )


def approval_digest():
    from tools.packaging.stage import ROOT

    def text_digest(file):
        return hashlib.sha256((ROOT / file).read_text(encoding="utf-8").encode("utf-8")).hexdigest()

    rights = text_digest("docs/voices/mambo.txt")
    inputs = text_digest("tools/conversion/mambo-inputs.json")
    return hashlib.sha256(f"{rights}:{inputs}".encode("ascii")).hexdigest()


def check_publication_rights():
    # Revisit the grant whenever the declared inputs or rights record change.
    key = approval_digest()
    if os.getenv("MANBOLIZE_VOICE_RIGHTS_SHA256") != key:
        raise ValueError(
            "Public redistribution approval is required for the recorded voice inputs. "
            f"See docs/RELEASE.md. Current approval digest: {key}"
        )
