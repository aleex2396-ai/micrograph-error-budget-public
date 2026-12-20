"""A test session fails if it changes anything in the project's results folder.

Results files are the record every reported number rests on, and several commands write into
`results/`. A test that runs one of them with the real folder in reach can replace a results file
without anyone noticing. At the start of every session this takes a snapshot of the folder the
package writes to by default (`paths.RESULTS`, before any test has redirected it); at the end it
takes another, and if any file or folder was changed, added or removed it names each one, says "a
test wrote into the results folder", and makes the session exit with 1 even if every test passed.

For each file the snapshot holds its size and modified time and, for a file under 5 MB, its
SHA-256. Nothing under `blind` or `practice` is ever opened (names, sizes and times only), and no
file of 5 MB or more is (so a trained model of 130 MB costs nothing). A file replaced by another
of the same size, with its modified time put back, is therefore seen only if it is under 5 MB and
not under those two folders. Nothing is changed, and no result is read beyond the hash.

The guard cannot tell whose write a change was. A training or reading job that runs while the
tests do (it adds files under `runs` and `models`, and results files of its own) is reported like
a test. There is no option, variable or list of paths of its own that turns it off (pytest's
`--noconftest` skips it), and no list of paths it leaves out. If the results folder
does not exist when the session starts, it does nothing.
"""

import hashlib
import os
import stat
from pathlib import Path

import pytest

from errorbudget import paths

pytest_plugins = ["pytester"]  # the guard's own tests run a throwaway project

HASH_LIMIT = 5 * 1024 * 1024
"""A file is hashed only if it is smaller than this many bytes."""
NEVER_OPENED = ("blind", "practice")
"""Folders whose files are only listed: a name, a size and a modified time."""

Entry = tuple  # ("dir",) or ("file", size, modified time in ns, SHA-256 or None)


def _sha256(path: str) -> str:
    """The SHA-256 of a file, or a note of why it could not be read (a file that is being
    written, or one that has gone since it was listed, is then still compared by the rest)."""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as stream:
            for block in iter(lambda: stream.read(1 << 20), b""):
                digest.update(block)
    except OSError as error:
        return f"unreadable: {type(error).__name__}"
    return digest.hexdigest()


def snapshot(folder) -> dict[str, Entry] | None:
    """Every file and folder under `folder`, by path (with `/`) from it, or None if there is no
    such folder. Links are not followed."""
    if folder is None or not Path(folder).is_dir():
        return None
    found: dict[str, Entry] = {}

    def walk(path: str, parents: tuple[str, ...], sealed: bool) -> None:
        try:
            with os.scandir(path) as listing:
                entries = sorted(listing, key=lambda entry: entry.name)
        except OSError:
            return
        for entry in entries:
            key = "/".join((*parents, entry.name))
            try:
                if entry.is_dir(follow_symlinks=False) and not entry.is_junction():
                    found[key] = ("dir",)
                    walk(entry.path, (*parents, entry.name), sealed or entry.name in NEVER_OPENED)
                    continue
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue  # gone since it was listed: it will show as removed, if it was there
            plain = stat.S_ISREG(info.st_mode)
            hashed = plain and not sealed and info.st_size < HASH_LIMIT
            digest = _sha256(entry.path) if hashed else None
            found[key] = ("file", info.st_size, info.st_mtime_ns, digest)

    walk(str(folder), (), False)
    return found


def _what(before: Entry, after: Entry) -> str:
    if before[0] != after[0]:
        return f"was a {_kind(before)}, now a {_kind(after)}"
    parts = []
    if before[1] != after[1]:
        parts.append(f"size {before[1]} -> {after[1]} bytes")
    if before[3] != after[3]:
        parts.append("content")
    if before[2] != after[2]:
        parts.append("modified time")
    return ", ".join(parts)


def _kind(entry: Entry) -> str:
    return "folder" if entry[0] == "dir" else "file"


def compare(before: dict[str, Entry], after: dict[str, Entry]) -> list[tuple[str, str, str]]:
    """What differs, as (kind, path, detail) in order of path; kind is "changed", "added" or
    "removed". A folder is compared by its being there, not by its modified time."""
    found = []
    for key in sorted(set(before) | set(after)):
        if key not in before:
            found.append(("added", key, _kind(after[key])))
        elif key not in after:
            found.append(("removed", key, _kind(before[key])))
        elif before[key] != after[key]:
            found.append(("changed", key, _what(before[key], after[key])))
    return found


BEFORE = pytest.StashKey[tuple]()
DIFFERENCES = pytest.StashKey[list]()


def pytest_sessionstart(session):
    folder = paths.RESULTS  # as the package has it, before any test redirects it
    session.config.stash[BEFORE] = (folder, snapshot(folder))


def pytest_sessionfinish(session, exitstatus):
    folder, before = session.config.stash.get(BEFORE, (None, None))
    if before is None:
        return
    found = compare(before, snapshot(folder) or {})
    if found:
        session.config.stash[DIFFERENCES] = found
        if exitstatus in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED):
            session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    found = config.stash.get(DIFFERENCES, None)
    if not found:
        return
    folder = config.stash[BEFORE][0]
    terminalreporter.section("results folder", sep="=", red=True, bold=True)
    terminalreporter.line(f"a test wrote into the results folder ({folder}):", red=True, bold=True)
    for kind, path, detail in found:
        terminalreporter.line(f"  {kind}: {path} ({detail})", red=True)
    terminalreporter.line(
        "if another job was writing results during this session, compare the list with that "
        "job's own files"
    )
    terminalreporter.line("the session fails whatever the tests said", red=True)
