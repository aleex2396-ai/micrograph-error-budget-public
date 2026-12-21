"""Time a fresh clone: what a stranger meets when they start from the front page.

`errorbudget fresh-clone-timing <address> <folder> [--level-2]` clones the repository at
`<address>` into the empty `<folder>` and runs, in that folder and in this order, each step with
its start, its end, its seconds and its exit code:

1. `clone`: `git clone`;
2. `sync`: `uv sync`;
3. `check`: the one check, `uv run ruff check .` and then, if that ended with 0, `uv run pytest -q`
   (the same as the two joined by `&&`); the counts of tests passed, skipped, failed and in error,
   and the reason of each skip, are read from pytest's last line and its skip lines;
4. `demo`: `uv run errorbudget demo`, level 1 of the front page; and, only with `--level-2`,
5. `fetch`: `uv run errorbudget fetch`, the download (its time depends on the connection);
6. `data check`: `uv run errorbudget check`;
7. `demo data`: `uv run errorbudget demo --data`.

Level 3 (training, readings, draws, scores) is never run. A step that does not end well stops the
later ones: it is recorded as failed, and the steps not run are listed. A step ends well when its
exit code is 0 and, for the check, its counts could be read, and, for the demo, its output is
what the front page says it prints (`DEMO_SAYS`, below) and it left the clone's files as they
were.

The record also holds the commit cloned, the processor, the memory and the graphics cards of the
machine, and how `uv` was run (`uv` on the path, or `python -m uv`). It is a results file, written
through the recorder as `fresh-clone.json` in the results folder, and is never committed;
`front-page-text` prints the times on the front page from it. Its exit code is 0 only if every
step ended well, so a failed timing is not a result and the front page refuses it.

The steps run in a clean environment: `ERRORBUDGET_HOME` and the variables of the running virtual
environment are taken out, so that nothing in the clone reads the data or the results of the
checkout this command runs from, and nothing is written there. The one file written outside the
folder is the record.
"""

import os
import platform
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from errorbudget import paths
from errorbudget.record import recorded

NAME = "fresh-clone"
"""The results file is `fresh-clone.json`."""
LEVEL_ONE = ("clone", "sync", "check", "demo")
LEVEL_TWO = ("fetch", "data check", "demo data")
STEP_NAMES = LEVEL_ONE + LEVEL_TWO
TIMEOUTS = {
    "clone": 900,
    "sync": 1800,
    "check": 2400,
    "demo": 600,
    "fetch": 7200,
    "data check": 3600,
    "demo data": 1800,
}
"""Seconds each step may take; a step that takes longer is stopped and recorded as failed."""
TAIL_LINES = 15
"""How many of the last lines of a step's output are kept in its record."""
NOT_RUN = "level 3 is never run by this command: it needs a graphics card and many hours"

DEMO_SAYS = (
    ("it is an invented example, said in the first line", "Demo on an invented example", "first"),
    ("it writes nothing, said in the first line", "nothing written", "first"),
    ("a built population with a known answer", "1. Built population, with a known answer", "any"),
    ("a few crops drawn with known odds", "2. A few crops drawn, with known odds", "any"),
    ("the corrected total with its range", "3. Corrected total and its range", "any"),
    ("the verdict at the tolerances", "4. Verdict between the two sections", "any"),
    ("the cost table, costs marked as assumptions", "Assumed costs, invented", "any"),
    ("how often the range held the known total", "6. How often the range held", "any"),
)
"""What the front page says the first level's demo prints: (what it says, the words in the
output that show it, and where they are: the first line, or anywhere). The page says the demo is
made on an invented example and says so in its first line, that it writes nothing, and lists the
built population, the crops drawn with known odds, the corrected total with its range, the
verdict at the four tolerances, the cost table with the example costs marked as assumptions, and
how often the range held the known total."""


# ---------------------------------------------------------------- the machine


def _windows_processor() -> str | None:
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        )
        with key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    except (ImportError, OSError):
        return None


def _processor() -> str:
    found = None
    if sys.platform == "win32":
        found = _windows_processor()
    elif sys.platform == "darwin":
        found = _first_line(["sysctl", "-n", "machdep.cpu.brand_string"])
    else:
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                if line.lower().startswith("model name"):
                    found = line.split(":", 1)[1].strip()
                    break
        except OSError:
            found = None
    return found or platform.processor() or platform.machine() or "unknown"


def _first_line(command: list[str]) -> str | None:
    try:
        done = subprocess.run(
            command, capture_output=True, text=True, timeout=30, check=False, encoding="utf-8"
        )
    except (OSError, subprocess.SubprocessError):
        return None
    lines = done.stdout.strip().splitlines() if done.returncode == 0 else []
    return lines[0].strip() if lines else None


def _memory_bytes() -> int | None:
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("load", ctypes.c_ulong),
                    ("total", ctypes.c_ulonglong),
                    ("free", ctypes.c_ulonglong),
                    ("page_total", ctypes.c_ulonglong),
                    ("page_free", ctypes.c_ulonglong),
                    ("virtual_total", ctypes.c_ulonglong),
                    ("virtual_free", ctypes.c_ulonglong),
                    ("extended_free", ctypes.c_ulonglong),
                ]

            status = Status()
            status.length = ctypes.sizeof(Status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
                return None
            return int(status.total)
        if sys.platform == "darwin":
            found = _first_line(["sysctl", "-n", "hw.memsize"])
            return None if found is None else int(found)
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, AttributeError):
        return None
    return None


def _graphics_cards() -> list[str]:
    """The graphics cards `nvidia-smi` lists, each with its memory; an empty list where there is
    no such program or it lists none. No step of the timing uses a card."""
    try:
        done = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            encoding="utf-8",
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if done.returncode != 0:
        return []
    return [line.strip() for line in done.stdout.splitlines() if line.strip()]


def machine() -> dict:
    """The processor, the memory in bytes (None if it could not be read) and the graphics cards
    of the machine, with the system and the Python the command runs under."""
    return {
        "processor": _processor(),
        "cpu_threads": os.cpu_count(),
        "memory_bytes": _memory_bytes(),
        "graphics_cards": _graphics_cards(),
        "system": f"{platform.system()} {platform.release()} ({platform.version()})",
        "python": platform.python_version(),
    }


# ---------------------------------------------------------------- running a step


def uv_command() -> tuple[list[str], str]:
    """How `uv` is run, and which way that is: `uv` on the path; else the program the running
    `uv run` names in `UV`; else `python -m uv`."""
    on_path = shutil.which("uv")
    if on_path:
        return [on_path], "uv on the path"
    named = os.environ.get("UV")
    if named and Path(named).is_file():
        return [named], "uv named by the UV variable of a running uv run"
    return [shutil.which("python") or sys.executable, "-m", "uv"], "python -m uv"


def clean_environment() -> dict[str, str]:
    """The environment the steps run in: this one without `ERRORBUDGET_HOME`, which would point
    the clone at this checkout's data and results, and without the variables that make `uv` use
    the virtual environment this command runs in."""
    drop = ("ERRORBUDGET_HOME", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "PYTHONHOME", "PYTHONPATH")
    kept = {k: v for k, v in os.environ.items() if k not in drop}
    kept["GIT_TERMINAL_PROMPT"] = "0"  # a clone that needs a password fails; it never waits
    return kept


def _now() -> str:
    return datetime.now().astimezone().isoformat()


def _text(value) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value


def _run(argv: Sequence[str], cwd: Path, env: dict[str, str], timeout: float) -> dict:
    """One command: its exit code (127 where it could not start, 124 where it was stopped for
    taking longer than `timeout` seconds), its output and the seconds it took."""
    started = time.perf_counter()
    note = None
    try:
        done = subprocess.run(
            list(argv),
            cwd=cwd,
            env=env,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        code, out, err = done.returncode, _text(done.stdout), _text(done.stderr)
    except subprocess.TimeoutExpired as stopped:
        code, out, err = 124, _text(stopped.stdout), _text(stopped.stderr)
        note = f"stopped after {timeout:g} seconds"
    except OSError as error:
        code, out, err, note = 127, "", "", f"could not start: {error}"
    return {
        "argv": list(argv),
        "exit_code": code,
        "seconds": round(time.perf_counter() - started, 2),
        "stdout": out,
        "stderr": err,
        "note": note,
    }


def _tail(*runs: dict) -> list[str]:
    lines: list[str] = []
    for one in runs:
        for stream in (one["stdout"], one["stderr"]):
            lines += [line.rstrip() for line in stream.splitlines() if line.strip()]
    return lines[-TAIL_LINES:]


def _short(one: dict) -> dict:
    return {k: one[k] for k in ("argv", "exit_code", "seconds", "note")}


# ---------------------------------------------------------------- reading the output

COUNT = re.compile(r"(\d+) (passed|skipped|failed|errors?|xfailed|xpassed|deselected)")
SKIP = re.compile(r"^SKIPPED \[(\d+)\] \S+?:\d+: (.*)$")


def pytest_counts(output: str) -> dict | None:
    """The counts on pytest's last line (`12 passed, 3 skipped in 4.5s`), and the reason of each
    skip with how many tests it covers (from the lines `SKIPPED [n] file:line: reason`, which
    the project's settings print); None where there is no such last line."""
    summary = None
    for line in output.splitlines():
        found = COUNT.findall(line)
        if found and re.search(r"\bin [\d.]+s\b", line):
            summary = (line.strip(" ="), dict((word, int(n)) for n, word in found))
    if summary is None:
        return None
    line, counts = summary
    reasons: dict[str, int] = {}
    for text in output.splitlines():
        skipped = SKIP.match(text.strip())
        if skipped:
            reasons[skipped.group(2).strip()] = reasons.get(skipped.group(2).strip(), 0) + int(
                skipped.group(1)
            )
    return {
        "passed": counts.get("passed", 0),
        "skipped": counts.get("skipped", 0),
        "failed": counts.get("failed", 0),
        "errors": counts.get("error", 0) + counts.get("errors", 0),
        "last_line": line,
        "skip_reasons": [{"reason": r, "tests": n} for r, n in sorted(reasons.items())],
    }


def demo_judged(output: str) -> list[dict]:
    """For each thing the front page says the demo prints (`DEMO_SAYS`), whether the output has
    its words, in the place named."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    first = lines[0] if lines else ""
    return [
        {
            "says": says,
            "words": words,
            "place": place,
            "found": words in (first if place == "first" else output),
        }
        for says, words, place in DEMO_SAYS
    ]


# ---------------------------------------------------------------- the steps


def _git(args: Sequence[str], cwd: Path, env: dict[str, str]) -> dict:
    return _run(["git", *args], cwd, env, 120)


def _tree(folder: Path, env: dict[str, str]) -> str | None:
    """What Git says of the clone's files (empty for a tree as it was cloned and nothing new that
    is not ignored); None where Git cannot say."""
    done = _git(["status", "--porcelain"], folder, env)
    return done["stdout"] if done["exit_code"] == 0 else None


class Timing:
    """The steps of one fresh clone, run in order; each returns its record."""

    def __init__(
        self,
        address: str,
        folder: Path,
        uv: Sequence[str],
        timeouts: dict[str, float],
        env: dict[str, str],
    ):
        self.address, self.folder, self.uv = address, folder, list(uv)
        self.timeouts, self.env = timeouts, env
        self.commit: str | None = None

    def _uv(self, name: str, *words: str) -> dict:
        return _run([*self.uv, *words], self.folder, self.env, self.timeouts[name])

    def step(self, name: str) -> dict:
        """Run one step; the record has its name, start, end, seconds, exit code, whether it
        ended well (`ok`), the commands it ran and the last lines of their output."""
        start = _now()
        began = time.perf_counter()
        runs, extra, ok = getattr(self, "_" + name.replace(" ", "_"))()
        seconds = round(time.perf_counter() - began, 2)
        code = next((r["exit_code"] for r in runs if r["exit_code"] != 0), 0)
        record = {
            "name": name,
            "start": start,
            "end": _now(),
            "seconds": seconds,
            "exit_code": code,
            "ok": bool(ok and code == 0),
            "commands": [_short(r) for r in runs],
            "output_tail": _tail(*runs),
        }
        record.update(extra)
        return record

    # each returns the commands run, what it adds to the record, and whether it ended well

    def _clone(self):
        done = _run(
            ["git", "clone", self.address, "."], self.folder, self.env, self.timeouts["clone"]
        )
        extra: dict = {"address": self.address}
        if done["exit_code"] == 0:
            head = _git(["rev-parse", "HEAD"], self.folder, self.env)
            found = head["stdout"].strip()
            self.commit = found if re.fullmatch(r"[0-9a-f]{40}", found) else None
        extra["commit"] = self.commit
        return [done], extra, done["exit_code"] == 0 and self.commit is not None

    def _sync(self):
        done = self._uv("sync", "sync")
        extra: dict = {"uv": self.uv}
        if done["exit_code"] == 0:
            probe = self._uv(
                "sync",
                "run",
                "python",
                "-c",
                "import importlib.util as u;"
                "print(','.join(m for m in ('torch','timm','pybamm') if u.find_spec(m)))",
            )
            lines = probe["stdout"].strip().splitlines()
            extra["graphics_card_packages_installed"] = (
                None
                if probe["exit_code"] != 0
                else [m for m in (lines[-1] if lines else "").split(",") if m]
            )
        return [done], extra, done["exit_code"] == 0

    def _check(self):
        lint = self._uv("check", "run", "ruff", "check", ".")
        runs = [lint]
        tests = None
        if lint["exit_code"] == 0:
            tests = self._uv("check", "run", "pytest", "-q")
            runs.append(tests)
        counts = None if tests is None else pytest_counts(tests["stdout"] + "\n" + tests["stderr"])
        extra = {
            "lint_exit_code": lint["exit_code"],
            "tests_exit_code": None if tests is None else tests["exit_code"],
            "counts": counts,
        }
        return runs, extra, tests is not None and counts is not None

    def _demo(self):
        before = _tree(self.folder, self.env)
        done = self._uv("demo", "run", "errorbudget", "demo")
        after = _tree(self.folder, self.env)
        judged = demo_judged(done["stdout"])
        wrote_nothing = before is not None and before == after
        matches = all(j["found"] for j in judged) and wrote_nothing
        extra = {
            "matches_front_page": matches,
            "judged_by": judged,
            "wrote_nothing": wrote_nothing,
        }
        return [done], extra, matches

    def _fetch(self):
        done = self._uv("fetch", "run", "errorbudget", "fetch")
        return [done], {"depends_on_the_connection": True}, done["exit_code"] == 0

    def _data_check(self):
        done = self._uv("data check", "run", "errorbudget", "check")
        return [done], {}, done["exit_code"] == 0

    def _demo_data(self):
        done = self._uv("demo data", "run", "errorbudget", "demo", "--data")
        return [done], {}, done["exit_code"] == 0


# ---------------------------------------------------------------- the whole run


def _check_folder(folder: Path) -> None:
    """Refuse a folder that is not empty or lies inside the checkout that holds the data and the
    results, so that nothing of the clone can be taken for this project's own files."""
    home = Path(paths.HOME).resolve()
    where = folder.resolve()
    if where == home or where.is_relative_to(home) or home.is_relative_to(where):
        raise ValueError(f"{folder} is, or holds, the folder of this project: name another")
    if where.exists() and not where.is_dir():
        raise ValueError(f"{folder} is not a folder")
    if where.is_dir() and any(where.iterdir()):
        raise ValueError(f"{folder} is not empty: name an empty folder")


def timed(
    address: str,
    folder: Path,
    level_2: bool = False,
    uv: Sequence[str] | None = None,
    timeouts: dict[str, float] | None = None,
) -> dict:
    """Run the steps in `folder` and return what was measured (the `result` of the record)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    how = "given"
    if uv is None:
        uv, how = uv_command()
    limits = {**TIMEOUTS, **(timeouts or {})}
    timing = Timing(address, folder.resolve(), uv, limits, clean_environment())
    wanted = LEVEL_ONE + (LEVEL_TWO if level_2 else ())
    steps: list[dict] = []
    for name in wanted:
        steps.append(timing.step(name))
        if not steps[-1]["ok"]:
            break
    stopped = steps[-1]["name"] if not steps[-1]["ok"] else None
    version = _run([*timing.uv, "--version"], timing.folder, timing.env, 60)
    return {
        "level_2": level_2,
        "address": address,
        "commit": timing.commit,
        "machine": machine(),
        "uv": {
            "command": list(timing.uv),
            "how": how,
            "version": version["stdout"].strip() or None,
        },
        "steps": steps,
        "failed_step": stopped,
        "not_run": [n for n in wanted if n not in {s["name"] for s in steps}],
        "all_ok": stopped is None and len(steps) == len(wanted),
        "level_3": NOT_RUN,
    }


def run(
    address: str,
    folder: Path,
    level_2: bool = False,
    uv: Sequence[str] | None = None,
    timeouts: dict[str, float] | None = None,
    results: Path | None = None,
) -> dict:
    """`timed`, written through the recorder as `fresh-clone.json`; returns what was written. The
    exit code of the record is 0 only if every step ended well."""
    folder = Path(folder)
    _check_folder(folder)
    words = ["errorbudget", "fresh-clone-timing", address, str(folder)]
    if level_2:
        words.append("--level-2")
    return recorded(
        NAME,
        words,
        lambda: timed(address, folder, level_2, uv, timeouts),
        results=results,
        exit_code_of=lambda result: 0 if result["all_ok"] else 1,
    )


def summary(result: dict) -> str:
    """The steps, one line each, as the command prints them."""
    lines = []
    for one in result["steps"]:
        word = "ended well" if one["ok"] else f"FAILED (exit code {one['exit_code']})"
        lines.append(f"{one['name']}: {one['seconds']:g} s, {word}")
    if result["not_run"]:
        lines.append("not run: " + ", ".join(result["not_run"]))
    lines.append(NOT_RUN)
    return "\n".join(lines)
