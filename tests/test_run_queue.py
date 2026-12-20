"""The script that writes the run records under `results/runs/` (`tools/run_queue.py`).

It is run here on a stand-in step in a temporary folder with a Git repository built for the test: a
command that writes one small file. Nothing real is touched, no graphics card is asked (the wait is
given a stand-in that reports an idle card) and the project's own checkout and results folder are
never named.
"""

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "run_queue.py"

CHECKS = Path(__file__).resolve().parents[1] / "docs" / "checks.md"


def fields_on_the_checks_page() -> dict[str, str]:
    """Each field of a run record in the table of `docs/checks.md`, and when it is there."""
    rows = [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in CHECKS.read_text(encoding="utf-8").splitlines()
        if line.startswith("| `")
    ]
    return {cells[0].strip("`"): cells[1] for cells in rows if len(cells) == 4}


def load_script():
    spec = importlib.util.spec_from_file_location("run_queue_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(folder: Path, *words: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *words],
        cwd=folder,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


@pytest.fixture
def built(tmp_path):
    """A checkout (a Git repository of one commit holding the two step scripts) and a home."""
    checkout, home = tmp_path / "checkout", tmp_path / "home"
    checkout.mkdir()
    home.mkdir()
    (checkout / "write.py").write_text(
        "import os\n"
        "from pathlib import Path\n"
        "folder = Path(os.environ['ERRORBUDGET_HOME']) / 'results'\n"
        "folder.mkdir(parents=True, exist_ok=True)\n"
        "(folder / 'small.txt').write_text('one small file', encoding='utf-8')\n"
        "print('wrote it')\n",
        encoding="utf-8",
    )
    (checkout / "fail.py").write_text("import sys\nprint('about to fail')\nsys.exit(3)\n")
    git(checkout, "init", "-q")
    git(checkout, "add", ".")
    git(checkout, "commit", "-q", "-m", "built for the test")
    return checkout, home


def run_steps(monkeypatch, checkout, home, *steps):
    script = load_script()
    monkeypatch.setattr(script, "card", lambda: (0, "0 MiB, 8188 MiB, 0 %  (a stand-in: idle)"))
    exit_file = home.parent / "queue.exit"
    monkeypatch.setattr(
        sys, "argv", ["run_queue.py", str(checkout), str(home), str(exit_file), *steps]
    )
    assert script.main() == 0
    return json.loads(exit_file.read_text(encoding="utf-8"))


def record_of(home: Path, name: str) -> dict:
    return json.loads((home / "results" / "runs" / f"{name}.run.json").read_text(encoding="utf-8"))


def python(script: str) -> str:
    return f'"{sys.executable}" {script}'


def test_a_step_that_writes_one_file_gives_a_record_with_every_field_and_the_files_hash(
    built, monkeypatch
):
    checkout, home = built
    ended = run_steps(monkeypatch, checkout, home, f"one||small.txt|{python('write.py')}")
    assert ended["exit_codes"] == {"one": 0}
    found = record_of(home, "one")
    table = fields_on_the_checks_page()
    due = {
        f for f, when in table.items() if when not in ("a step not run", "the first version only")
    }
    assert due and due <= set(found)  # every field the table gives a finished step is there
    assert set(found) <= set(table)  # and the table names every field the record holds
    assert found["status"] == "finished" and found["exit_code"] == 0
    assert found["commit"] == git(checkout, "rev-parse", "HEAD")
    assert found["tree_clean_at_start"] is True and found["tree_clean_at_end"] is True
    assert found["ERRORBUDGET_HOME"] == str(home) and found["run_from"] == str(checkout)
    [entry] = found["outputs"]
    written = home / "results" / "small.txt"
    assert entry["path"] == "small.txt" and entry["bytes"] == written.stat().st_size
    assert entry["written_during_step"] is True
    assert entry["sha256"] == hashlib.sha256(written.read_bytes()).hexdigest()
    log = home / "results" / "runs" / "one.log"
    assert "wrote it" in log.read_text(encoding="utf-8")
    assert found["log"] == {
        "path": "runs/one.log",
        "sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
    }
    assert found["packages_sha256"]


def test_a_step_that_fails_gives_its_exit_code_and_the_step_that_needs_it_is_not_run(
    built, monkeypatch
):
    checkout, home = built
    ended = run_steps(
        monkeypatch,
        checkout,
        home,
        f"bad|||{python('fail.py')}",
        f"after|bad|small.txt|{python('write.py')}",
        f"alone||small.txt|{python('write.py')}",
    )
    assert ended["exit_codes"] == {"bad": 3, "after": None, "alone": 0}
    bad, after = record_of(home, "bad"), record_of(home, "after")
    assert bad["status"] == "failed" and bad["exit_code"] == 3
    assert after["status"] == "not run" and "exit_code" not in after
    assert after["why"] == "step 'bad' did not exit 0"
    table = fields_on_the_checks_page()
    assert {"why", "end"} <= set(after) and table["why"] == "a step not run"
    assert set(after) <= set(table)
    assert "outputs" not in after
    assert record_of(home, "alone")["status"] == "finished"  # a step with no need still runs


def test_a_step_is_not_run_from_a_checkout_that_is_not_a_clean_commit(built, monkeypatch):
    checkout, home = built
    (checkout / "write.py").write_text("print('changed after the commit')\n", encoding="utf-8")
    ended = run_steps(monkeypatch, checkout, home, f"dirty||small.txt|{python('write.py')}")
    found = record_of(home, "dirty")
    assert ended["exit_codes"] == {"dirty": None}
    assert found["status"] == "not run" and found["tree_clean_at_start"] is False
    assert not (home / "results" / "small.txt").exists()


def test_the_record_says_started_before_the_command_runs(built, monkeypatch):
    checkout, home = built
    script = load_script()
    seen = {}
    real = script.subprocess.run

    def watching(command, *args, **kwargs):
        if kwargs.get("shell"):  # the step's own command, not a Git call
            seen["status"] = record_of(home, "early")["status"]
        return real(command, *args, **kwargs)

    monkeypatch.setattr(script.subprocess, "run", watching)
    monkeypatch.setattr(script, "card", lambda: (0, "idle"))
    exit_file = home.parent / "queue.exit"
    argv = ["run_queue.py", str(checkout), str(home), str(exit_file)]
    monkeypatch.setattr(sys, "argv", [*argv, f"early||small.txt|{python('write.py')}"])
    assert script.main() == 0
    assert seen == {"status": "started"}
    assert record_of(home, "early")["status"] == "finished"
