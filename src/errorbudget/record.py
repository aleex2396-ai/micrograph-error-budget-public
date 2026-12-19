"""Write a results file: what ran, at which commit, when, how it ended, and a hash of the output.

Every reported number comes from one of these files. A run that fails is still written, with exit
code 1 and no result, and the failure is raised again; a run cut short is never a result.
"""

import hashlib
import json
import re
import subprocess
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


def recorded(
    name: str,
    argv: list[str],
    work: Callable[[], dict],
    results: Path | None = None,
) -> dict:
    """Run `work()`, write `<results>/<name>.json`, and return what was written."""
    folder = paths.RESULTS if results is None else Path(results)
    record: dict = {
        "commit": _commit(),
        "uncommitted_changes": _uncommitted(),
        "command": " ".join(argv),
        "start": _now(),
    }
    failure: BaseException | None = None
    try:
        result = work()
    except BaseException as error:  # a run cut short by Ctrl-C is recorded as cut too
        failure = error
        result = None
        record["error"] = f"{type(error).__name__}: {error}"
    record["end"] = _now()
    record["exit_code"] = 0 if failure is None else 1
    record["output_sha256"] = output_hash(result)
    record["result"] = result
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if failure is not None:
        raise failure
    return record
