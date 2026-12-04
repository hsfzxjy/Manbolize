"""Focused release tests with temporary Git repositories and small assets."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

from tools.packaging.github_release import MARKER, plan_release, publish, remote_asset
from tools.packaging.identity import (
    BREAKPOINTS,
    SOURCE_LOCK,
    allocate,
    compatibility_id,
    git,
    history,
    parse_breakpoints,
    tool_version,
)
from tools.packaging.release_package import (
    asset_name,
    asset_url,
    identity,
    unpack_voice,
    zip_entries,
)

DAY = datetime(2026, 12, 4, 0, 1, tzinfo=timezone.utc)
VERSION = "v2026-12-04-00"
REPO = "owner/project"


def breakpoint(parent, message, reason):
    return f"[Breakpoint]\nParent-Commit: {parent}\nCommit-Message: {message}\nReason: {reason}\n"


def asset(version, suffix, data=b"asset"):
    name = asset_name(version, suffix)
    return dict(
        name=name,
        url=asset_url(REPO, version, name),
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )


class Releases:
    repo = REPO

    def __init__(self):
        self.rows = []
        self.data = {}

    def releases(self):
        return self.rows

    def download(self, version, name, directory):
        (Path(directory) / name).write_bytes(self.data[version])

    def add(self, version, commit, compat, voice=None):
        if voice is None:
            voice = dict(
                identity(version, commit, compat),
                new_package=True,
                asset=asset(version, "voice.zip"),
            )
        else:
            voice = dict(voice, new_package=False)
        assets = {
            key: asset(version, f"{key}.{'zip' if key == 'portable' else 'exe'}")
            for key in ("setup", "portable", "update")
        }
        if voice["new_package"]:
            assets["voice"] = voice["asset"]
        else:
            assets["voice_ref"] = asset(version, f"voice-ref-{voice['version']}.txt")
        data = dict(schema_version=1, version=version, commit=commit, voice=voice, assets=assets)
        self.data[version] = json.dumps(data).encode()
        meta = asset(version, "release.json", self.data[version])
        self.rows.append(
            dict(
                tag_name=version,
                draft=False,
                prerelease=False,
                published_at="2026-12-04",
                body=MARKER,
                assets=[
                    dict(
                        name=a["name"],
                        browser_download_url=a["url"],
                        size=a["size"],
                        state="uploaded",
                        digest="sha256:" + a["sha256"],
                    )
                    for a in [*assets.values(), meta]
                ],
            )
        )
        return voice


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "--quiet")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.base = self.commit(
            "Initial release files", {BREAKPOINTS: "# Empty\n", SOURCE_LOCK: "{}"}
        )
        self.compat = compatibility_id(())

    def git(self, *args):
        return git(*args, cwd=self.root)

    def commit(self, message, files=None):
        for name, content in (files or {}).items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", message, "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def planned(self, client, commit):
        return plan_release(client, commit, cwd=self.root, now=DAY)

    def test_utc_sequence_and_tool_versions(self):
        self.assertEqual(allocate(set(), DAY), VERSION)
        yesterday_local = DAY.astimezone(timezone(-timedelta(hours=8)))
        self.assertEqual(allocate({VERSION}, yesterday_local), "v2026-12-04-01")
        self.assertEqual(
            allocate({f"v2026-12-04-{i:02d}" for i in range(99)}, DAY), "v2026-12-04-99"
        )
        with self.assertRaisesRegex(ValueError, "100"):
            allocate({f"v2026-12-04-{i:02d}" for i in range(100)}, DAY)
        self.assertEqual(tool_version("v2026-12-04-09"), "2026.1204.9")
        self.assertEqual(tool_version("dev"), "0.0.0")
        with self.assertRaises(ValueError):
            tool_version("v2026-02-30-00")

    def test_provenance_and_intermediate_breakpoints(self):
        self.assertEqual(history(self.base, cwd=self.root), (self.compat, ()))
        first_record = breakpoint(self.base, "Intent before rebase", "New model source")
        first = self.commit(
            "Amended title", {BREAKPOINTS: first_record, SOURCE_LOCK: '{"weight": "new"}'}
        )
        ordinary = self.commit("Some unrelated changes")
        second_record = breakpoint(ordinary, "New dictionary", "More entries: with reasons")
        final = self.commit("New dictionary", {BREAKPOINTS: first_record + second_record})
        expected = parse_breakpoints(first_record + second_record)
        self.assertEqual(expected[0], (self.base, "Intent before rebase", "New model source"))
        self.assertEqual(
            history(final, self.base, self.root), (compatibility_id(expected), expected)
        )
        self.assertEqual(history(ordinary, first, self.root), (compatibility_id(expected[:1]), ()))
        self.assertEqual(
            parse_breakpoints("# comment\r\n" + first_record.replace("\n", "\r\n")), expected[:1]
        )

    def test_reject_transient_edits_and_non_ancestry(self):
        one = breakpoint(self.base, "First", "New weight")
        append = self.commit("First", {BREAKPOINTS: one})
        two = breakpoint(append, "Second", "New encoding")
        both = self.commit("Second", {BREAKPOINTS: one + two})
        for text in ("", two + one, (one + two).replace("New weight", "Edited")):
            self.git("-c", "advice.detachedHead=false", "checkout", "-q", "--detach", both)
            invalid = self.commit("Changed history", {BREAKPOINTS: text})
            self.commit("Restore final state", {BREAKPOINTS: one + two})
            with self.assertRaisesRegex(ValueError, "removed, changed or reordered"):
                history(self.git("rev-parse", "HEAD"), self.base, self.root)
            with self.assertRaisesRegex(ValueError, "not an ancestor"):
                history(self.base, invalid, self.root)

    def test_reject_source_switch_without_breakpoint(self):
        candidate = self.commit("Changed source", {SOURCE_LOCK: '{"weight": "other"}'})
        with self.assertRaisesRegex(ValueError, "sources changed without a breakpoint"):
            history(candidate, self.base, self.root)

    def test_merge_cannot_discard_side_branch_breakpoint(self):
        self.git("switch", "-qc", "voice")
        change = breakpoint(self.base, "Voice change", "New features")
        self.commit("Voice change", {BREAKPOINTS: change})
        self.git("switch", "-qc", "release", self.base)
        self.git("merge", "--no-ff", "-s", "ours", "-qm", "Merge without the declaration", "voice")
        with self.assertRaisesRegex(ValueError, "removed, changed or reordered"):
            history(self.git("rev-parse", "HEAD"), self.base, self.root)

    def test_same_day_collision_unchanged_and_retry(self):
        client = Releases()
        self.assertNotIn("voice", self.planned(client, self.base))
        self.git("tag", VERSION, self.base)
        client.rows.append(dict(tag_name="v2026-12-04-01", draft=True, prerelease=False))
        self.assertEqual(self.planned(client, self.base)["version"], "v2026-12-04-02")
        client.add(VERSION, self.base, self.compat)
        self.assertIsNone(self.planned(client, self.base))
        next_commit = self.commit("Fix GUI")
        retry = self.planned(client, next_commit)
        self.assertEqual(retry["version"], "v2026-12-04-02")
        self.assertEqual(retry["voice"]["version"], VERSION)
        self.assertEqual(self.planned(client, next_commit), retry)

    def test_direct_voice_reuse_across_releases_and_missing_zip(self):
        client = Releases()
        self.git("tag", "-a", VERSION, "-m", "Annotated", self.base)
        voice = client.add(VERSION, self.base, self.compat)
        second = self.commit("Second application")
        tag = "v2026-12-04-01"
        self.git("tag", tag, second)
        client.add(tag, second, self.compat, voice)
        third = self.commit("Third application")
        self.assertEqual(self.planned(client, third)["voice"]["asset"], voice["asset"])
        fourth = self.commit(
            "New voice", {BREAKPOINTS: breakpoint(third, "New voice", "Fresh models")}
        )
        self.assertNotIn("voice", self.planned(client, fourth))
        client.rows[0]["assets"].pop(-2)  # the original voice ZIP
        with self.assertRaisesRegex(ValueError, "missing uploaded asset"):
            self.planned(client, third)

    def test_wrong_voice_zip_and_unsafe_paths(self):
        path = self.root / "bad.zip"
        for unsafe in ("voice/../other", "voice/CON.txt", "voice/c:/abc", "other/file"):
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr(unsafe, "contents")
            with zipfile.ZipFile(path) as archive:
                with self.assertRaises(ValueError):
                    zip_entries(archive, "voice/")
        with self.assertRaisesRegex(ValueError, "checksum"):
            unpack_voice(path, self.root / "output", {"asset": asset(VERSION, "voice.zip")})
        self.assertFalse((self.root / "output").exists())

    def publication_fixture(self):
        releases = Releases()
        releases.add(VERSION, self.base, self.compat)
        published = releases.rows[0]
        draft = dict(
            published,
            draft=True,
            assets=[
                dict(
                    row,
                    browser_download_url=asset_url(
                        REPO, "untagged-0123456789abcdef0123", row["name"]
                    ),
                )
                for row in published["assets"]
            ],
        )
        assets = self.root / "assets"
        assets.mkdir()
        notes = self.root / "notes.md"
        notes.write_text(MARKER, encoding="utf-8")
        data = releases.data[VERSION]
        (assets / asset_name(VERSION, "release.json")).write_bytes(data)
        for item in json.loads(data)["assets"].values():
            (assets / item["name"]).write_bytes(b"asset")
        return draft, assets, notes

    def test_publication_accepts_temporary_draft_asset_urls(self):
        draft, assets, notes = self.publication_fixture()
        client = Mock(repo=REPO)
        client.releases.side_effect = [[], [draft]]
        with (
            patch("tools.packaging.github_release.git", return_value=self.base),
            patch("tools.packaging.github_release.subprocess.run") as gh,
        ):
            publish(client, assets, notes, VERSION, self.base)
            self.assertEqual(
                [c.args[0][2] for c in gh.call_args_list], ["create", "upload", "edit"]
            )
        client.api.assert_called_once_with(
            "git/refs", "-X", "POST", "-f", f"ref=refs/tags/{VERSION}", "-f", f"sha={self.base}"
        )

    def test_publication_stops_at_an_invalid_draft(self):
        draft, assets, notes = self.publication_fixture()
        first, *rest = draft["assets"]
        for rows, error in (
            (rest, "missing uploaded asset"),
            ([dict(first, state="starter"), *rest], "missing uploaded asset"),
            ([dict(first, size=1), *rest], "size"),
            ([dict(first, digest="sha256:" + "0" * 64), *rest], "SHA-256"),
        ):
            with self.subTest(error=error, rows=rows):
                client = Mock(repo=REPO)
                client.releases.side_effect = [[], [dict(draft, assets=rows)]]
                with (
                    patch("tools.packaging.github_release.git", return_value=self.base),
                    patch("tools.packaging.github_release.subprocess.run") as gh,
                ):
                    with self.assertRaisesRegex(ValueError, error):
                        publish(client, assets, notes, VERSION, self.base)
                    self.assertEqual(
                        [c.args[0][2] for c in gh.call_args_list], ["create", "upload"]
                    )

    def test_published_assets_require_canonical_urls(self):
        releases = Releases()
        voice = releases.add(VERSION, self.base, self.compat)
        published = releases.rows[0]
        expected = voice["asset"]
        entry = remote_asset(published, expected["name"], expected)
        entry["browser_download_url"] = asset_url(
            REPO, "untagged-0123456789abcdef0123", expected["name"]
        )
        with self.assertRaisesRegex(ValueError, "download URL"):
            remote_asset(published, expected["name"], expected)


if __name__ == "__main__":
    unittest.main()
