"""Run recorded jobs one after the other, each with its own record file.

This is the script that wrote every run record under `results/runs/`. A record's fields are
described in `docs/checks.md`. Usage:
    python run_queue.py <checkout> <home> <exit-file> [--after <file>] <step> [<step> ...]
A step is "name|needs|outputs|command":
    needs    the name of an earlier step that must have exited 0, or empty
    outputs  the files the step is expected to write, relative to <home>/results,
             separated by ";" (glob patterns allowed). Only these are hashed.
Each step writes <home>/results/runs/<name>.run.json and <name>.log.
`--after <file>` waits until that file exists (the exit file of the queue before this one).

How it was called for every record: one step at a time, from a wrapper that (1) refused a step
name already used (a second attempt gets a new name), (2) took a lock, a folder made with `mkdir`,
that the whole test run and every recorded step also take, so that only one of them runs at a
time, (3) passed as <checkout> a clean copy of one commit made under a folder of its own, and the
repository's own folder as <home>, so that the data and the results are the repository's while
the code is the commit's, (4) set each file the step wrote, its record and its log read-only
afterwards, and (5) removed the lock.

A record is written with status "started" before the command runs and rewritten when it
ends. A record still saying "started" after the process has gone is a run cut short.
Before a step, the queue waits while the graphics card holds more than BUSY_MIB of memory
(another heavy job); after WAIT_MINUTES it records the step as "not run".

Second version, 19 Dec 2026, after an audit of the first: it names its outputs instead of
listing every file that changed, a missing output is recorded as missing instead of
stopping the queue, the tree is checked at the end of a step as well, and the installed
packages are hashed.
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BUSY_MIB = int(os.environ.get("QUEUE_BUSY_MIB", "4500"))
WAIT_MINUTES = 45


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def said(*command: str, cwd: Path | None = None) -> str:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=True).stdout


def clean(checkout: Path) -> bool:
    return said("git", "-C", str(checkout), "status", "--porcelain").strip() == ""


def card() -> tuple[int | None, str]:
    """Memory in use on the card in MiB, and the line it was read from."""
    try:
        line = said(
            "nvidia-smi",
            "--query-gpu=memory.used,memory.total,utilization.gpu",
            "--format=csv,noheader",
        ).strip()
        return int(line.split()[0]), line
    except Exception as problem:  # the record still gets written
        return None, f"nvidia-smi failed: {problem}"


def packages(checkout: Path) -> str:
    try:
        frozen = said(sys.executable, "-m", "pip", "freeze", cwd=checkout)
    except Exception:
        try:
            frozen = said("python", "-m", "uv", "pip", "freeze", cwd=checkout)
        except Exception as problem:
            return f"not read: {problem}"
    return hashlib.sha256(frozen.encode()).hexdigest()


def outputs(results: Path, patterns: str, since: float) -> list[dict]:
    listed = []
    for pattern in filter(None, patterns.split(";")):
        found = sorted(results.glob(pattern))
        if not found:
            listed.append({"path": pattern, "missing": True})
        for path in found:
            try:
                entry = {
                    "path": str(path.relative_to(results)).replace("\\", "/"),
                    "bytes": path.stat().st_size,
                    "written_during_step": path.stat().st_mtime >= since,
                    "sha256": sha256(path),
                }
            except OSError as problem:
                entry = {"path": str(path), "missing": True, "why": str(problem)}
            listed.append(entry)
    return listed


def main() -> int:
    args = sys.argv[1:]
    checkout, home, exit_file = Path(args[0]), Path(args[1]), Path(args[2])
    rest = args[3:]
    if rest and rest[0] == "--after":
        while not Path(rest[1]).exists():
            time.sleep(20)
        rest = rest[2:]
    steps = [s.split("|", 3) for s in rest]
    results = home / "results"
    runs = results / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "ERRORBUDGET_HOME": str(home), "PYTHONUNBUFFERED": "1"}
    codes: dict[str, int | None] = {}
    for name, needs, expected, command in steps:
        record_path, log_path = runs / f"{name}.run.json", runs / f"{name}.log"

        def write(record: dict, path: Path = record_path) -> None:
            path.write_text(json.dumps(record, indent=2), encoding="utf-8")

        record = {
            "name": name,
            "status": "started",
            "commit": said("git", "-C", str(checkout), "rev-parse", "HEAD").strip(),
            "tree_clean_at_start": clean(checkout),
            "command": command,
            "run_from": str(checkout),
            "ERRORBUDGET_HOME": str(home),
            "packages_sha256": packages(checkout),
            "machine_shared": "yes: other programs and the test suite may run beside it, "
            "so its timings are not clean timings",
            "queued": now(),
        }
        if needs and codes.get(needs) != 0:
            record.update(status="not run", why=f"step '{needs}' did not exit 0", end=now())
            write(record)
            codes[name] = None
            continue
        if not record["tree_clean_at_start"]:
            record.update(status="not run", why="the checkout is not a clean commit", end=now())
            write(record)
            codes[name] = None
            continue
        waited = 0.0
        used, line = card()
        while used is not None and used > BUSY_MIB and waited < WAIT_MINUTES:
            time.sleep(60)
            waited += 1
            used, line = card()
        record.update(card_before=line, minutes_waited_for_card=waited)
        if used is not None and used > BUSY_MIB:
            record.update(status="not run", why="the graphics card stayed busy", end=now())
            write(record)
            codes[name] = None
            continue
        record["start"] = now()
        write(record)
        began = time.time()
        with log_path.open("wb") as log:
            code = subprocess.run(
                command, shell=True, cwd=checkout, env=env, stdout=log, stderr=subprocess.STDOUT
            ).returncode
        record.update(
            status="finished" if code == 0 else "failed",
            end=now(),
            exit_code=code,
            tree_clean_at_end=clean(checkout),
            card_after=card()[1],
            log={"path": f"runs/{name}.log", "sha256": sha256(log_path)},
            outputs=outputs(results, expected, began),
        )
        write(record)
        codes[name] = code
    exit_file.write_text(json.dumps({"ended": now(), "exit_codes": codes}), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
