"""Write a results file: what ran, at which commit, when, how it ended, and a hash of the output.

Every reported number comes from one of these files. A run that fails is still written, with exit
code 1 and no result, and the failure is raised again; a run cut short is never a result.

A file is never overwritten: when a run starts and `<name>.json` is there, it is set aside in the
same folder as `<name>.<its end time>.json` (its start time if it never ended), byte for byte,
and the new record names it in `set_aside`. Nothing is deleted. The set-aside name is reserved
before the move, so a file another run set aside a moment earlier is never replaced.

Another run of the same name may finish while this one works, so the same is done again just
before the final write: whatever `<name>.json` is there by then is set aside, and the record names
it in `set_aside_at_end` (a list, present only when there was one). The write itself creates the
file exclusively; if a file has appeared since the look, that one is set aside too and the write
is tried again.
"""

import hashlib
import json
import os
import re
import subprocess
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from errorbudget import paths


def _git(*args: str) -> str | None:
    """Output of a Git command in the folder holding this package's source, or None."""
    try:
        done = subprocess.run(
            ["git", "-C", str(Path(__file__).resolve().parent), *args],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _commit() -> str:
    found = (_git("rev-parse", "HEAD") or "").strip()
    return found if re.fullmatch(r"[0-9a-f]{40}", found) else "unknown"


def _uncommitted() -> bool | None:
    found = _git("status", "--porcelain")
    return None if found is None else bool(found.strip())


def _now() -> str:
    return datetime.now().astimezone().isoformat()


def output_hash(result) -> str:
    text = json.dumps(result, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _stamp(path: Path) -> str:
    """The earlier file's end time (else its start, else its change time) for use in a name."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        when = datetime.fromisoformat(found.get("end") or found["start"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        when = datetime.fromtimestamp(path.stat().st_mtime).astimezone()
    if when.tzinfo is None:
        when = when.astimezone()
    return when.strftime("%Y%m%dT%H%M%S%z")


def _set_aside(path: Path) -> str | None:
    """Move an earlier results file to a name of its own, which no other file has. Returns it.

    The name is reserved first by creating it exclusively, so that no other run can take it, and
    the file is then moved onto that reserved, empty name. Looking for a free name and then moving
    would not do: on Linux a move onto a name another run took in between replaces that file."""
    if not path.exists():
        return None
    return move_to_reserved_name(path, f"{path.stem}.{_stamp(path)}", ".json")


def move_to_reserved_name(path: Path, stem: str, suffix: str) -> str:
    """Move `path` to `<stem><suffix>`, or `<stem>-2<suffix>` and so on, onto a name reserved by
    creating it exclusively, so that a file another run moved there a moment earlier is never
    replaced; if the move fails the reservation is removed. Returns the name."""
    kept, count = path.with_name(f"{stem}{suffix}"), 1
    while True:
        try:
            open(kept, "x").close()
            break
        except FileExistsError:
            count += 1
            kept = path.with_name(f"{stem}-{count}{suffix}")
    try:
        os.replace(path, kept)  # onto this run's own reserved name only
    except BaseException:
        kept.unlink(missing_ok=True)  # the reservation is not left behind
        raise
    return kept.name


BUSY = (FileNotFoundError, FileExistsError, PermissionError)
"""What another run of the same name can cause at the same moment: the file is taken away
between a look and a move, a set-aside name is taken first, or the file is still open for writing
(on Windows a file open in another process cannot be moved). Each is tried again."""
TRIES, PAUSE_SECONDS = 400, 0.05


def _set_aside_when_free(path: Path) -> str | None:
    """`_set_aside`, tried again while another run of one name is moving or writing the file."""
    for _ in range(TRIES - 1):
        try:
            return _set_aside(path)
        except BUSY:
            time.sleep(PAUSE_SECONDS)
    return _set_aside(path)


def _write_without_replacing(target: Path, record: dict) -> None:
    """Set aside whatever is at `target`, then create it exclusively with `record`; a file that
    appears in between is set aside in its turn. The names set aside go in `set_aside_at_end`."""
    aside: list[str] = []
    for tried in range(1, TRIES + 1):
        found = _set_aside_when_free(target)
        if found is not None:
            aside.append(found)
        if aside:
            record["set_aside_at_end"] = list(aside)
        try:
            with open(target, "x", encoding="utf-8") as stream:
                stream.write(json.dumps(record, indent=2) + "\n")
            return
        except (FileExistsError, PermissionError):
            # another run took the name first, or the name is still held by a file being moved
            # away; a refusal that lasts (a folder that cannot be written to) is raised at the end
            if tried == TRIES:
                raise
            time.sleep(PAUSE_SECONDS)


def write_and_place(
    final: Path, write: Callable[[Path], object], set_aside: Callable[[], object]
) -> str:
    """Write a file beside a record, such as weights or squares, without replacing a file at its
    name; return the SHA-256 of what was written.

    `write` writes to a partial file whose name is this run's own (the process and a random part),
    so two runs never share it; its hash is taken before it is placed. It is then linked to
    `final`, which fails if the name is taken and never replaces: `set_aside` moves away whatever
    is at the name first, and again if a file appears in between. If anything fails, the partial
    file is removed and nothing is placed."""
    partial = final.with_name(f"{final.name}.{os.getpid()}-{uuid.uuid4().hex[:8]}.partial")
    try:
        write(partial)
        digest = hashlib.sha256(partial.read_bytes()).hexdigest()
        for tried in range(1, TRIES + 1):
            set_aside()
            try:
                os.link(partial, final)  # fails if the name is taken; never replaces
                break
            except (FileExistsError, PermissionError):
                if tried == TRIES:
                    raise
                time.sleep(PAUSE_SECONDS)
    finally:
        partial.unlink(missing_ok=True)
    return digest


def recorded(
    name: str,
    argv: list[str],
    work: Callable[[], dict],
    results: Path | None = None,
    exit_code_of: Callable[[dict], int] | None = None,
) -> dict:
    """Run `work()`, write `<results>/<name>.json`, and return what was written. A run that did
    not raise has exit code 0 unless `exit_code_of`, given its result, says otherwise."""
    folder = paths.RESULTS if results is None else Path(results)
    folder.mkdir(parents=True, exist_ok=True)
    kept = _set_aside_when_free(folder / f"{name}.json")
    record: dict = {
        "commit": _commit(),
        "uncommitted_changes": _uncommitted(),
        "command": " ".join(argv),
        "start": _now(),
        "set_aside": kept,
    }
    failure: BaseException | None = None
    try:
        result = work()
    except BaseException as error:  # a run cut short by Ctrl-C is recorded as cut too
        failure = error
        result = None
        record["error"] = f"{type(error).__name__}: {error}"
    record["end"] = _now()
    record["exit_code"] = (
        1 if failure is not None else (0 if exit_code_of is None else exit_code_of(result))
    )
    record["output_sha256"] = output_hash(result)
    record["result"] = result
    _write_without_replacing(folder / f"{name}.json", record)
    if failure is not None:
        raise failure
    return record
