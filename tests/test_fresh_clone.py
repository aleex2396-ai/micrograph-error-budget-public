"""The timing of a fresh clone (`errorbudget fresh-clone-timing`) and the times on the front page.

Nothing here clones the project, downloads anything, scores anything or writes into the real
results folder. The repository cloned is a small local one (a bare repository built in a temporary
folder), `uv` is a stand-in script that logs how it was called and prints what the real programs
print (pytest's last line and skip lines, the demo's headings), and the results folder is a
temporary one. The machine's own probes are replaced where a test does not look at them.
"""

import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from test_front import BLOCK, blocks_of, built_files

from errorbudget import cli, fresh_clone, front, paths
from errorbudget.record import output_hash, recorded

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"

STAND_IN = r"""
import json, os, sys, time
from pathlib import Path

args = sys.argv[1:]
key = " ".join(args)
log = os.environ.get("FAKE_LOG")
if log:
    with open(log, "a", encoding="utf-8") as stream:
        stream.write(json.dumps({"key": key, "cwd": os.getcwd(),
                                 "home": os.environ.get("ERRORBUDGET_HOME"),
                                 "venv": os.environ.get("VIRTUAL_ENV")}) + "\n")
if os.environ.get("FAKE_SLEEP") == key:
    time.sleep(30)
failing = os.environ.get("FAKE_FAIL") == key
if key == "--version":
    print("uv 0.0.0 (a stand-in)")
elif key == "sync":
    Path(".venv").mkdir(exist_ok=True)
elif key.startswith("run python -c"):
    print(os.environ.get("FAKE_PACKAGES", ""))
elif key == "run ruff check .":
    print("All checks passed!")
elif key == "run pytest -q":
    print("..........s.s.ss")
    print("=========================== short test summary info ===========================")
    print("SKIPPED [2] tests/test_a.py:5: needs the images")
    print("SKIPPED [1] tests/test_b.py:9: a results file is not here: x.json")
    print("SKIPPED [1] tests/test_c.py:3: needs the images")
    if os.environ.get("FAKE_NO_LAST_LINE"):
        pass
    elif failing:
        print("1 failed, 39 passed, 4 skipped in 1.23s")
    else:
        print("40 passed, 4 skipped in 1.23s (0:00:01)")
elif key == "run errorbudget demo":
    skip = os.environ.get("FAKE_DEMO_WITHOUT", "@@")
    lines = [
        "Demo on an invented example: no image, no label, no model, nothing written.",
        "1. Built population, with a known answer",
        "2. A few crops drawn, with known odds (20 of 400 in each section)",
        "3. Corrected total and its range (log-t, 95%)",
        "4. Verdict between the two sections (ratio B / A)",
        "   Assumed costs, invented: wrong accept 100.",
        "6. How often the range held the known total (500 repeated draws)",
        "These figures are invented. Nothing here is a result of the project.",
    ]
    print("\n".join(line for line in lines if skip not in line))
    if os.environ.get("FAKE_DEMO_WRITES"):
        Path("stray.txt").write_text("a file the demo should not write")
else:
    print("ran " + key)
sys.exit(3 if failing else 0)
"""

STEPS = list(fresh_clone.LEVEL_ONE)
SECOND = list(fresh_clone.LEVEL_TWO)


def git(folder: Path, *words: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *words],
        cwd=folder,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


STAND_IN_MACHINE = {
    "processor": "a stand-in processor",
    "cpu_threads": 8,
    "memory_bytes": 16 * 2**30,
    "graphics_cards": [],
    "system": "a stand-in system",
    "python": "3.12",
}


@pytest.fixture(scope="module")
def stand_ins(tmp_path_factory):
    """A bare repository of one commit, the commit's name, and a stand-in for `uv`."""
    base = tmp_path_factory.mktemp("stand-ins")
    work = base / "work"
    work.mkdir()
    (work / "README.md").write_text("a stand-in repository\n", encoding="utf-8")
    (work / ".gitignore").write_text(".venv/\n", encoding="utf-8")
    git(work, "init", "-q")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "built for the test")
    bare = base / "bare.git"
    git(base, "clone", "-q", "--bare", str(work), str(bare))
    script = base / "uv.py"
    script.write_text(STAND_IN, encoding="utf-8")
    return {
        "address": str(bare),
        "commit": git(work, "rev-parse", "HEAD"),
        "uv": [sys.executable, "-S", "-E", str(script)],
    }


@pytest.fixture(scope="module")
def real_run(stand_ins, tmp_path_factory):
    """The command, as the command line gives it, once, with level 2, on the stand-ins: the
    output it printed, its exit code, the record it wrote, the results folder, the stand-in's
    log of calls and the fresh folder."""
    base = tmp_path_factory.mktemp("real-run")
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(paths, "RESULTS", base / "results")
        mp.setattr(fresh_clone, "uv_command", lambda: (stand_ins["uv"], "a stand-in"))
        mp.setattr(
            fresh_clone, "machine", lambda: {**STAND_IN_MACHINE, "graphics_cards": ["a card"]}
        )
        mp.setenv("FAKE_LOG", str(base / "calls.log"))
        mp.setenv("ERRORBUDGET_HOME", str(base / "somewhere-else"))
        mp.setenv("VIRTUAL_ENV", str(base / "some-environment"))
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown):
            code = cli.main(
                ["fresh-clone-timing", stand_ins["address"], str(base / "fresh"), "--level-2"]
            )
    finally:
        mp.undo()
    record = json.loads((base / "results" / "fresh-clone.json").read_text(encoding="utf-8"))
    log = (base / "calls.log").read_text(encoding="utf-8").splitlines()
    return {
        "shown": shown.getvalue(),
        "code": code,
        "record": record,
        "result": record["result"],
        "base": base,
        "calls": [json.loads(line) for line in log],
        "folder": base / "fresh",
    }


def timing_in(stand_ins, folder, **env):
    """The steps on their own, in `folder`, with the environment words given to the stand-in."""
    return fresh_clone.Timing(
        stand_ins["address"],
        Path(folder),
        stand_ins["uv"],
        dict(fresh_clone.TIMEOUTS),
        {**fresh_clone.clean_environment(), **env},
    )


# ---------------------------------------------------------------- 1. one run, as given


def test_1_the_command_runs_every_step_in_order_and_records_each_start_end_seconds_and_exit_code(
    real_run,
):
    result, record = real_run["result"], real_run["record"]
    assert real_run["code"] == 0 and record["exit_code"] == 0
    assert [s["name"] for s in result["steps"]] == STEPS + SECOND
    for step in result["steps"]:
        assert step["exit_code"] == 0 and step["ok"] is True
        assert step["start"] <= step["end"] and step["seconds"] >= 0 and step["commands"]
    assert result["all_ok"] is True and result["failed_step"] is None and result["not_run"] == []
    assert record["output_sha256"] == output_hash(result)
    keys = [c["key"] for c in real_run["calls"]]
    ordered = [
        "sync",
        "run ruff check .",
        "run pytest -q",
        "run errorbudget demo",
        "run errorbudget fetch",
        "run errorbudget check",
        "run errorbudget demo --data",
    ]
    assert [k for k in keys if k in ordered] == ordered
    assert real_run["shown"].count(" s, ended well") == 7
    assert result["steps"][4]["depends_on_the_connection"] is True


def test_1_the_commit_cloned_the_machine_and_how_uv_was_run_are_recorded(real_run, stand_ins):
    result = real_run["result"]
    assert result["commit"] == stand_ins["commit"] == result["steps"][0]["commit"]
    assert result["address"] == stand_ins["address"] and result["level_2"] is True
    assert result["machine"]["processor"] == "a stand-in processor"
    assert result["machine"]["memory_bytes"] == 16 * 2**30
    assert result["machine"]["graphics_cards"] == ["a card"]
    assert (
        result["uv"]["how"] == "a stand-in" and result["uv"]["version"] == "uv 0.0.0 (a stand-in)"
    )
    assert result["steps"][1]["graphics_card_packages_installed"] == []


def test_1_the_check_records_both_exit_codes_the_counts_and_each_reason_for_a_skip(real_run):
    check = real_run["result"]["steps"][2]
    assert check["lint_exit_code"] == 0 and check["tests_exit_code"] == 0
    counts = check["counts"]
    assert [counts[k] for k in ("passed", "skipped", "failed", "errors")] == [40, 4, 0, 0]
    assert counts["skip_reasons"] == [
        {"reason": "a results file is not here: x.json", "tests": 1},
        {"reason": "needs the images", "tests": 3},
    ]
    assert [c["argv"][-4:] for c in check["commands"]][0] == ["run", "ruff", "check", "."]
    assert check["commands"][1]["argv"][-3:] == ["run", "pytest", "-q"]


def test_1_the_demo_is_judged_against_what_the_page_says_and_wrote_nothing(real_run):
    demo = real_run["result"]["steps"][3]
    assert demo["matches_front_page"] is True and demo["wrote_nothing"] is True
    assert len(demo["judged_by"]) == len(fresh_clone.DEMO_SAYS)
    assert all(j["found"] for j in demo["judged_by"])


def test_1_level_three_is_never_run(real_run):
    asked = {c["key"] for c in real_run["calls"]}
    assert asked == {
        "sync",
        "run python -c import importlib.util as u;"
        "print(','.join(m for m in ('torch','timm','pybamm') if u.find_spec(m)))",
        "run ruff check .",
        "run pytest -q",
        "run errorbudget demo",
        "run errorbudget fetch",
        "run errorbudget check",
        "run errorbudget demo --data",
        "--version",
    }
    assert "level 3 is never run" in real_run["result"]["level_3"]
    assert "level 3 is never run" in real_run["shown"]


def test_1_every_step_runs_in_the_fresh_folder_without_the_checkouts_home_or_environment(
    real_run,
):
    calls = real_run["calls"]
    assert len(calls) == 9
    assert {Path(c["cwd"]).resolve() for c in calls} == {real_run["folder"].resolve()}
    assert {c["home"] for c in calls} == {None}  # ERRORBUDGET_HOME was set around the run
    assert {c["venv"] for c in calls} == {None}  # and so was VIRTUAL_ENV


def test_1_the_only_file_written_outside_the_folder_is_the_record_through_the_recorder(real_run):
    base, record = real_run["base"], real_run["record"]
    assert sorted(p.name for p in (base / "results").iterdir()) == ["fresh-clone.json"]
    for field in ("commit", "command", "start", "end", "exit_code", "output_sha256", "result"):
        assert field in record
    assert record["command"] == (
        f"errorbudget fresh-clone-timing {real_run['result']['address']} {base / 'fresh'} --level-2"
    )
    assert (real_run["folder"] / "README.md").is_file()  # the clone is in the folder given
    assert sorted(p.name for p in base.iterdir()) == ["calls.log", "fresh", "results"]


# ---------------------------------------------------------------- 2. each step on its own


def test_2_a_check_whose_lint_fails_does_not_run_the_tests_and_is_failed(stand_ins, tmp_path):
    step = timing_in(stand_ins, tmp_path, FAKE_FAIL="run ruff check .").step("check")
    assert step["ok"] is False and step["exit_code"] == 3
    assert step["lint_exit_code"] == 3 and step["tests_exit_code"] is None
    assert len(step["commands"]) == 1 and step["counts"] is None


def test_2_a_check_whose_tests_fail_is_failed_and_still_records_its_counts(stand_ins, tmp_path):
    step = timing_in(stand_ins, tmp_path, FAKE_FAIL="run pytest -q").step("check")
    assert step["ok"] is False and step["exit_code"] == 3 and len(step["commands"]) == 2
    assert step["lint_exit_code"] == 0 and step["tests_exit_code"] == 3
    assert step["counts"]["failed"] == 1 and step["counts"]["passed"] == 39


def test_2_a_check_whose_counts_cannot_be_read_is_a_failed_step(stand_ins, tmp_path):
    step = timing_in(stand_ins, tmp_path, FAKE_NO_LAST_LINE="1").step("check")
    assert step["exit_code"] == 0 and step["counts"] is None and step["ok"] is False


def test_2_a_demo_that_does_not_say_what_the_page_says_or_writes_a_file_is_a_failed_step(
    stand_ins, tmp_path
):
    git(tmp_path, "init", "-q")
    step = timing_in(stand_ins, tmp_path, FAKE_DEMO_WITHOUT="Assumed costs").step("demo")
    assert step["exit_code"] == 0 and step["ok"] is False
    assert step["matches_front_page"] is False and step["wrote_nothing"] is True
    assert [j["says"] for j in step["judged_by"] if not j["found"]] == [
        "the cost table, costs marked as assumptions"
    ]
    step = timing_in(stand_ins, tmp_path, FAKE_DEMO_WRITES="1").step("demo")
    assert step["exit_code"] == 0 and step["ok"] is False
    assert step["wrote_nothing"] is False and step["matches_front_page"] is False
    assert all(j["found"] for j in step["judged_by"])


def test_2_a_step_that_takes_too_long_is_stopped_and_recorded_as_failed(stand_ins, tmp_path):
    timing = timing_in(stand_ins, tmp_path, FAKE_SLEEP="sync")
    timing.timeouts["sync"] = 0.3
    step = timing.step("sync")
    assert step["exit_code"] == 124 and step["ok"] is False
    assert step["commands"][0]["note"] == "stopped after 0.3 seconds"
    assert step["seconds"] < 10


def test_2_a_clone_that_fails_is_recorded_without_a_commit(stand_ins, tmp_path):
    timing = timing_in(stand_ins, tmp_path)
    timing.address = str(tmp_path / "there-is-no-repository")
    step = timing.step("clone")
    assert step["exit_code"] != 0 and step["ok"] is False and step["commit"] is None


# ---------------------------------------------------------------- 3. the order and the stopping


def canned_steps(monkeypatch, failing=None):
    """`Timing.step` answers at once, as if each step ended well except `failing`; and no program
    is run for the version of `uv`."""
    ran = []

    def step(self, name):
        ran.append(name)
        ok = name != failing
        return {"name": name, "ok": ok, "exit_code": 0 if ok else 3, "seconds": 0.0}

    monkeypatch.setattr(fresh_clone.Timing, "step", step)
    monkeypatch.setattr(
        fresh_clone, "_run", lambda *a, **k: {"stdout": "uv 0.0.0\n", "exit_code": 0}
    )
    monkeypatch.setattr(fresh_clone, "machine", lambda: STAND_IN_MACHINE)
    return ran


def test_3_without_the_flag_only_level_one_runs_and_with_it_level_two_follows(
    monkeypatch, tmp_path
):
    ran = canned_steps(monkeypatch)
    result = fresh_clone.timed("x", tmp_path / "a", uv=["uv"])
    assert ran == STEPS and result["all_ok"] is True and result["level_2"] is False
    ran.clear()
    result = fresh_clone.timed("x", tmp_path / "b", level_2=True, uv=["uv"])
    assert ran == STEPS + SECOND and result["not_run"] == [] and result["level_2"] is True


@pytest.mark.parametrize("failing", STEPS + SECOND)
def test_3_a_step_that_fails_stops_the_later_ones_and_is_named(monkeypatch, tmp_path, failing):
    ran = canned_steps(monkeypatch, failing)
    result = fresh_clone.timed("x", tmp_path / "a", level_2=True, uv=["uv"])
    every = STEPS + SECOND
    assert ran == every[: every.index(failing) + 1]
    assert result["failed_step"] == failing and result["all_ok"] is False
    assert result["not_run"] == every[every.index(failing) + 1 :]
    assert [s["name"] for s in result["steps"]] == ran


def test_3_the_record_has_exit_code_1_for_a_failed_step_and_0_for_none(monkeypatch, tmp_path):
    canned_steps(monkeypatch, "check")
    done = fresh_clone.run("x", tmp_path / "a", uv=["uv"], results=tmp_path / "r")
    assert done["exit_code"] == 1 and done["result"]["failed_step"] == "check"
    canned_steps(monkeypatch)
    done = fresh_clone.run("x", tmp_path / "b", uv=["uv"], results=tmp_path / "r")
    assert done["exit_code"] == 0
    assert (tmp_path / "r" / "fresh-clone.json").is_file()
    assert len(list((tmp_path / "r").iterdir())) == 2  # the failed one was set aside, not lost


# ---------------------------------------------------------------- 4. refusals, small parts


def remove_tree(folder: Path) -> None:
    def writable(function, path, *_):
        os.chmod(path, stat.S_IWRITE)
        function(path)

    shutil.rmtree(folder, onexc=writable)


def test_4_a_folder_that_is_not_empty_or_lies_in_the_project_is_refused_before_anything_runs(
    stand_ins, tmp_path, capsys
):
    full = tmp_path / "full"
    full.mkdir()
    (full / "x.txt").write_text("x", encoding="utf-8")
    inside = paths.HOME / "a-folder-the-test-must-not-make"
    try:
        for folder, words in ((full, "not empty"), (inside, "of this project")):
            with pytest.raises(ValueError, match=words):
                fresh_clone.run(
                    stand_ins["address"], folder, uv=stand_ins["uv"], results=tmp_path / "results"
                )
        assert not (tmp_path / "results").exists() and not inside.exists()
    finally:
        if inside.exists():
            remove_tree(inside)
    assert cli.main(["fresh-clone-timing", "x", str(full)]) == 1
    assert "not empty" in capsys.readouterr().err
    assert [p.name for p in full.iterdir()] == ["x.txt"]


def test_4_uv_is_run_by_the_program_on_the_path_or_python_dash_m_uv(monkeypatch):
    monkeypatch.setattr(
        fresh_clone.shutil, "which", lambda name: "/bin/uv" if name == "uv" else None
    )
    assert fresh_clone.uv_command() == (["/bin/uv"], "uv on the path")
    monkeypatch.setattr(fresh_clone.shutil, "which", lambda name: None)
    monkeypatch.delenv("UV", raising=False)
    command, how = fresh_clone.uv_command()
    assert command == [sys.executable, "-m", "uv"] and how == "python -m uv"


def test_4_the_environment_of_the_steps_has_no_home_and_no_virtual_environment(monkeypatch):
    for name in ("ERRORBUDGET_HOME", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH"):
        monkeypatch.setenv(name, "somewhere")
    monkeypatch.setenv("KEPT", "yes")
    made = fresh_clone.clean_environment()
    assert made["KEPT"] == "yes" and made["GIT_TERMINAL_PROMPT"] == "0"
    for name in ("ERRORBUDGET_HOME", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH"):
        assert name not in made


def test_4_the_machine_is_read_with_a_processor_a_memory_and_the_cards_nvidia_smi_lists(
    monkeypatch,
):
    monkeypatch.setattr(fresh_clone, "_graphics_cards", lambda: ["no real look at a card"])
    seen = fresh_clone.machine()
    assert seen["processor"] and isinstance(seen["processor"], str)
    assert seen["memory_bytes"] is None or seen["memory_bytes"] > 2**28
    assert seen["graphics_cards"] == ["no real look at a card"]
    monkeypatch.undo()

    class Done:
        returncode, stdout = 0, "NVIDIA a card, 8188 MiB\n"

    monkeypatch.setattr(fresh_clone.subprocess, "run", lambda *a, **k: Done)
    assert fresh_clone._graphics_cards() == ["NVIDIA a card, 8188 MiB"]
    monkeypatch.setattr(
        fresh_clone.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError)
    )
    assert fresh_clone._graphics_cards() == []


def test_4_pytests_last_line_and_skip_lines_are_read_into_counts():
    text = (
        "SKIPPED [3] tests/a.py:1: needs the images\nSKIPPED [1] tests/b.py:2: needs the images\n"
        "== 5 passed, 4 skipped, 1 warning in 2.00s ==\n"
    )
    counts = fresh_clone.pytest_counts(text)
    assert (counts["passed"], counts["skipped"]) == (5, 4)
    assert counts["skip_reasons"] == [{"reason": "needs the images", "tests": 4}]
    assert fresh_clone.pytest_counts("no summary at all") is None
    assert fresh_clone.pytest_counts("1 error in 0.5s")["errors"] == 1


def test_4_the_phrases_the_demo_is_judged_by_are_in_the_demos_code_and_the_pages_description():
    from errorbudget import demo

    source = Path(demo.__file__).read_text(encoding="utf-8")
    assert len(fresh_clone.DEMO_SAYS) == 8
    for _, words, _ in fresh_clone.DEMO_SAYS:
        assert words in source, words
    page = README.read_text(encoding="utf-8")
    for needle in ("invented example", "writes nothing", "known odds", "range", "tolerances"):
        assert needle in page
    assert fresh_clone.demo_judged("")[0]["found"] is False
    assert fresh_clone.demo_judged("x\nDemo on an invented example")[0]["found"] is False


# ---------------------------------------------------------------- 5. the front page's times


def built_result(level_2=False, **changes):
    steps = [
        {"name": "clone", "seconds": 3.4, "start": "2026-12-22T09:00:00+08:00", "exit_code": 0},
        {"name": "sync", "seconds": 38.2, "start": "2026-12-22T09:00:04+08:00", "exit_code": 0},
        {
            "name": "check",
            "seconds": 125.7,
            "start": "x",
            "exit_code": 0,
            "counts": {"passed": 1500, "skipped": 234},
        },
        {"name": "demo", "seconds": 9.0, "start": "x", "exit_code": 0},
    ]
    if level_2:
        steps += [
            {"name": "fetch", "seconds": 612.0, "start": "x", "exit_code": 0},
            {"name": "data check", "seconds": 31.0, "start": "x", "exit_code": 0},
            {"name": "demo data", "seconds": 12.4, "start": "x", "exit_code": 0},
        ]
    result = {
        "level_2": level_2,
        "commit": "0123456789abcdef0123456789abcdef01234567",
        "machine": {
            "processor": "A Stand-in 9000",
            "memory_bytes": 32 * 2**30,
            "graphics_cards": ["A Card, 8188 MiB"],
        },
        "steps": steps,
    }
    result.update(changes)
    return result


def write_timing(folder: Path, result: dict, exit_code=0) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    record = {
        "commit": "c",
        "command": "errorbudget fresh-clone-timing",
        "start": "s",
        "end": "e",
        "exit_code": exit_code,
        "output_sha256": output_hash(result),
        "result": result,
    }
    path = folder / front.TIMING_FILE
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def test_5_without_the_file_every_time_reads_not_yet_timed():
    blocks = front.blocks(built_files())
    for name in front.TIME_BLOCKS:
        assert "not yet timed" in blocks[name], name
    assert blocks["time first level"] == "**Time:** not yet timed."
    assert blocks["time third level"] == "**Time:** not yet timed for any step."
    assert "results/fresh-clone.json" not in "".join(blocks.values())
    assert list(blocks) == list(front.BLOCK_NAMES)


def test_5_with_the_file_the_times_are_printed_with_the_machine_the_date_and_the_commit():
    files = {**built_files(), "timing": built_result()}
    blocks = front.blocks(files)
    first = blocks["time first level"]
    for text in ("`git clone` 3.4 s", "`uv sync` 38 s", "the one check 126 s"):
        assert text in first
    assert "1500 tests passed, 234 skipped, exit code 0" in first and "`demo` 9.0 s" in first
    note = blocks["times note"]
    for text in (
        "22 December 2026",
        "`0123456789ab`",
        "A Stand-in 9000, 32 GB of memory, graphics card: A Card, 8188 MiB",
        "download time depends on the connection",
        "`uv sync` used the packages already in uv's cache on this machine; a first install "
        "downloads them.",
        "`results/fresh-clone.json`",
    ):
        assert text in note, text
    assert blocks["time second level"] == "**Time:** not yet timed."
    assert "not yet timed" not in first + note
    assert blocks["time third level"] == (
        "**Time:** not timed: `errorbudget fresh-clone-timing` does not run any step of this level."
    )


def test_5_with_level_two_its_times_are_printed_and_the_download_is_said_to_depend_on_the_line():
    blocks = front.blocks({**built_files(), "timing": built_result(level_2=True)})
    second = blocks["time second level"]
    assert "`fetch` 612 s (this depends on the connection)" in second
    assert "`check` 31 s (exit code 0)" in second and "`demo --data` 12 s" in second


def test_5_a_machine_without_a_card_or_a_memory_reading_says_so():
    files = built_result(machine={"processor": "P", "memory_bytes": None, "graphics_cards": []})
    note = front.blocks({**built_files(), "timing": files})["times note"]
    assert "P, memory not read, no graphics card found" in note


def test_5_the_page_reads_the_file_only_from_the_results_folder_it_is_given(tmp_path):
    assert front.read_timing(tmp_path) is None
    write_timing(tmp_path, built_result())
    assert front.read_timing(tmp_path)["commit"].startswith("0123")


def test_5_a_timing_of_a_failed_or_changed_run_is_refused(tmp_path):
    write_timing(tmp_path, built_result(), exit_code=1)
    with pytest.raises(ValueError, match="did not finish"):
        front.read_timing(tmp_path)
    path = write_timing(tmp_path, built_result())
    record = json.loads(path.read_text(encoding="utf-8"))
    record["result"]["steps"][2]["seconds"] = 1.0
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        front.read_timing(tmp_path)


def write_four(folder: Path) -> None:
    """The four files the page reads, and the conditions reading the pixel-size limit needs."""
    folder.mkdir(parents=True, exist_ok=True)
    names = {**front.FILE_NAMES, "conditions": front.CONDITIONS_FILE}
    for key, name in names.items():
        write = built_files()[key]
        (folder / name).write_text(
            json.dumps({"exit_code": 0, "output_sha256": output_hash(write), "result": write}),
            encoding="utf-8",
        )


def test_5_read_files_gives_the_timing_beside_the_four_files_and_none_without_it(tmp_path):
    write_four(tmp_path)
    assert front.read_files(tmp_path)["timing"] is None
    write_timing(tmp_path, built_result())
    assert front.read_files(tmp_path)["timing"]["level_2"] is False


def test_5_the_command_prints_the_times_from_the_file_and_not_yet_timed_without_it(
    tmp_path, monkeypatch
):
    results = tmp_path / "results"
    monkeypatch.setattr(paths, "RESULTS", results)
    write_four(results)
    out = tmp_path / "front.md"
    assert cli.main(["front-page-text", "--out", str(out)]) == 0
    without = blocks_of(out.read_text(encoding="utf-8"))
    assert without["time first level"] == "**Time:** not yet timed."
    write_timing(results, built_result(level_2=True))
    assert cli.main(["front-page-text", "--out", str(out)]) == 0
    with_file = blocks_of(out.read_text(encoding="utf-8"))
    assert "`git clone` 3.4 s" in with_file["time first level"]
    assert "`fetch` 612 s" in with_file["time second level"]
    assert {k: v for k, v in with_file.items() if k not in front.TIME_BLOCKS} == {
        k: v for k, v in without.items() if k not in front.TIME_BLOCKS
    }
    write_timing(results, built_result(), exit_code=1)
    assert cli.main(["front-page-text", "--out", str(out)]) == 1  # a failed timing is refused


def test_5_the_blocks_of_a_page_made_with_the_file_differ_from_those_made_without_it():
    page = front.front_page_text({**built_files(), "timing": built_result()})
    assert blocks_of(page) == front.blocks({**built_files(), "timing": built_result()})
    assert blocks_of(page) != front.blocks(built_files())
    assert len(BLOCK.findall(page)) == len(front.BLOCK_NAMES)


def test_5_a_timing_written_through_the_recorder_is_read_by_the_page(tmp_path):
    recorded(
        fresh_clone.NAME,
        ["errorbudget", "fresh-clone-timing"],
        lambda: built_result(),
        results=tmp_path,
        exit_code_of=lambda r: 0,
    )
    assert front.read_timing(tmp_path)["machine"]["processor"] == "A Stand-in 9000"


# ---------------------------------------------------------------- 6. what a fresh clone can do


PAGE = README.read_text(encoding="utf-8")


def flat(text: str) -> str:
    return " ".join(text.split())


def test_6_the_front_page_says_what_a_fresh_clone_holds_can_and_cannot_remake():
    text = flat(PAGE)
    for sentence in (
        "A fresh clone holds the code, the tests and the pages, and none of the images, the "
        "trained models or the results files; the one exception is `docs/demo/data.json`, which "
        "holds recorded rows that the demo page looks up.",
        "It can run every test that needs no data and the first level of the demo, and, with the "
        "download, check the data and remake the published labels' table at coarser pixels.",
        "It cannot remake the models, any model's readings, any draw on the published labels "
        "(each starts from a trained model's reading of the whole section), "
        "any verdict or any prediction's score without a graphics card and many hours:",
        "every table on these pages was made from results files on one laptop, and is held to "
        "them by tests that skip without those files.",
    ):
        assert sentence in text, sentence
    assert (ROOT / "docs" / "demo" / "data.json").is_file()  # the exception the page names


def test_6_the_front_page_never_says_a_fresh_clone_reproduces_the_results():
    import re

    forbidden = re.compile(r"reproduc\w*\s+(the\s+|these\s+|all\s+|our\s+)?results", re.I)
    assert forbidden.search(PAGE) is None
    assert forbidden.search("a fresh clone reproduces the results") is not None
    assert forbidden.search("A fresh clone can reproduce these results.") is not None


def test_6_the_page_has_no_time_typed_outside_its_markers():
    from test_front import figures_outside_markers

    assert figures_outside_markers(PAGE) == []
    stripped = BLOCK.sub("", PAGE)
    assert "Time:" not in stripped and "not yet timed" not in stripped
    for name in front.TIME_BLOCKS:
        assert f"<!-- front: {name} -->" in PAGE
