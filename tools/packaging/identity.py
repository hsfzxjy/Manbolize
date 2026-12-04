"""CalVer and the Git declaration of voice compatibility."""

from datetime import date, datetime, timezone
import hashlib
import json
import re
import subprocess
import sys

BREAKPOINTS = "VOICE_BREAKPOINTS.txt"
SOURCE_LOCK = "tools/conversion/mambo-inputs.json"
FIELDS = ("Parent-Commit", "Commit-Message", "Reason")
CALVER = re.compile(r"v([0-9]{4})-([0-9]{2})-([0-9]{2})-([0-9]{2})")
SHA = re.compile(r"[0-9a-f]{40}")


def version_parts(version):
    match = CALVER.fullmatch(version)
    if not match:
        raise ValueError(f"Invalid release version: {version}")
    year, month, day, sequence = map(int, match.groups())
    date(year, month, day)
    return year, month * 100 + day, sequence


def tool_version(version):
    return "0.0.0" if version == "dev" else ".".join(map(str, version_parts(version)))


def allocate(occupied, now=None):
    today = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date()
    for number in range(100):
        candidate = f"v{today.isoformat()}-{number:02d}"
        if candidate not in occupied:
            return candidate
    raise ValueError(f"All 100 CalVer sequences for {today} are occupied")


def git(*args, cwd=None):
    return subprocess.check_output(["git", *args], cwd=cwd, encoding="utf-8").strip()


def parse_breakpoints(content):
    records = []
    fields = None
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line == "[Breakpoint]":
            fields = {}
            records.append(fields)
            continue
        key, sep, value = line.partition(":")
        if fields is None or not sep or key not in FIELDS or key in fields or not value.strip():
            raise ValueError(f"Invalid breakpoint line: {line}")
        fields[key] = value.strip()
    for record in records:
        if set(record) != set(FIELDS) or not SHA.fullmatch(record["Parent-Commit"]):
            raise ValueError(f"Incomplete or invalid breakpoint: {record}")
    return tuple(tuple(record[field] for field in FIELDS) for record in records)


def compatibility_id(records):
    canonical = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def history(candidate, previous=None, cwd=None):
    def read(commit):
        if commit not in revisions:
            entries = {}
            for row in git("ls-tree", commit, "--", BREAKPOINTS, SOURCE_LOCK, cwd=cwd).splitlines():
                meta, path = row.split("\t")
                mode, kind, blob = meta.split()
                if kind != "blob" or mode not in ("100644", "100755"):
                    raise ValueError(f"{path} is not a regular file at {commit}")
                entries[path] = blob
            revisions[commit] = entries
        entries = revisions[commit]
        blob = entries.get(BREAKPOINTS)
        if blob not in effective:
            effective[blob] = parse_breakpoints(git("cat-file", "blob", blob, cwd=cwd))
        return effective[blob], entries.get(SOURCE_LOCK)

    def sources(blob):
        if blob not in source_locks:
            source_locks[blob] = json.loads(git("cat-file", "blob", blob, cwd=cwd))
        return source_locks[blob]

    if previous:
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", previous, candidate], cwd=cwd
        )
        if result.returncode:
            raise ValueError(f"Previous release {previous} is not an ancestor of {candidate}")
    effective = {None: ()}
    source_locks = {None: None}
    revisions = {}
    # Check every edge entering the candidate's new history, including merged side commits.
    span = f"{previous}..{candidate}" if previous else candidate
    lines = git("rev-list", "--parents", span, "--", cwd=cwd).splitlines()
    for line in lines:
        commit, *parents = line.split()
        new, new_sources = read(commit)
        for parent in parents:
            old, old_sources = read(parent)
            if new[: len(old)] != old:
                raise ValueError(
                    f"Voice breakpoints were removed, changed or reordered at {commit}"
                )
            if (
                old_sources
                and old_sources != new_sources
                and sources(old_sources) != sources(new_sources)
            ):
                if not new_sources or new == old:
                    raise ValueError(
                        f"Official voice sources changed without a breakpoint at {commit}"
                    )
    # An identical candidate and its baseline produce an empty revision range.
    current, _ = read(candidate)
    old = read(previous)[0] if previous else ()
    return compatibility_id(current), current[len(old) :]


if __name__ == "__main__":
    print(tool_version(sys.argv[1]))
