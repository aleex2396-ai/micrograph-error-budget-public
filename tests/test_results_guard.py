"""The guard in `conftest.py`: a test session that changes the results folder fails.

Every folder used here is under pytest's temporary folder. The comparison is tested as a function
on two built folders; the hooks are tested by running a throwaway project in a separate pytest
process whose results folder (`ERRORBUDGET_HOME`) is a temporary one, so that no test of this file
can reach the project's own results folder.

The other half of the piece is that no module takes the results folder at import time, where a
test's redirection cannot reach it: one test reads every module's source for that, and each
writer that used to do so has a test that points `paths.RESULTS` at a temporary folder.
"""

import ast
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from errorbudget import paths

CONFTEST = Path(__file__).with_name("conftest.py")
SOURCE = Path(paths.__file__).parent


def load_guard():
    """A private copy of the guard's functions, loaded from the file, whatever the import mode."""
    spec = importlib.util.spec_from_file_location("results_guard_under_test", CONFTEST)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Lazily:
    """The guard's functions, loaded when first used."""

    module = None

    def __getattr__(self, name):
        if Lazily.module is None:
            Lazily.module = load_guard()
        return getattr(Lazily.module, name)


guard = Lazily()


def build(folder: Path) -> Path:
    """A stand-in results folder: two small files, a folder of runs, and the two folders whose
    files are never opened."""
    for name, text in {
        "a.json": '{"a": 1}\n',
        "b.json": '{"b": 2}\n',
        "runs/a.run.json": "{}\n",
        "blind/crops/crop-0001.png": "never opened",
        "practice/crop-0001.png": "never opened",
    }.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def kinds(before, after) -> dict[str, tuple[str, ...]]:
    found: dict[str, list[str]] = {"changed": [], "added": [], "removed": []}
    for kind, path, _ in guard.compare(before, after):
        found[kind].append(path)
    return {kind: tuple(paths_) for kind, paths_ in found.items()}


def same_time(path: Path, text: str) -> None:
    """Replace a file's content, leaving its modified time as it was."""
    stat = path.stat()
    path.write_text(text, encoding="utf-8")
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))


# ---------------------------------------------------------------- the comparison, on two folders


def test_two_snapshots_of_an_untouched_folder_do_not_differ(tmp_path):
    folder = build(tmp_path)
    assert guard.compare(guard.snapshot(folder), guard.snapshot(folder)) == []


def test_a_changed_file_is_named_even_when_its_size_and_modified_time_are_kept(tmp_path):
    folder = build(tmp_path)
    before = guard.snapshot(folder)
    same_time(folder / "a.json", '{"a": 9}\n')  # same length, same modified time
    assert kinds(before, guard.snapshot(folder)) == {
        "changed": ("a.json",),
        "added": (),
        "removed": (),
    }


def test_a_file_touched_without_changing_its_content_is_named(tmp_path):
    folder = build(tmp_path)
    before = guard.snapshot(folder)
    stat = (folder / "runs/a.run.json").stat()
    os.utime(folder / "runs/a.run.json", ns=(stat.st_atime_ns, stat.st_mtime_ns + 10**9))
    assert kinds(before, guard.snapshot(folder))["changed"] == ("runs/a.run.json",)


def test_an_added_file_is_named(tmp_path):
    folder = build(tmp_path)
    before = guard.snapshot(folder)
    (folder / "runs" / "new.json").write_text("{}", encoding="utf-8")
    assert kinds(before, guard.snapshot(folder)) == {
        "changed": (),
        "added": ("runs/new.json",),
        "removed": (),
    }


def test_an_added_folder_is_named(tmp_path):
    folder = build(tmp_path)
    before = guard.snapshot(folder)
    (folder / "models").mkdir()
    assert kinds(before, guard.snapshot(folder))["added"] == ("models",)


def test_a_removed_file_is_named(tmp_path):
    folder = build(tmp_path)
    before = guard.snapshot(folder)
    (folder / "b.json").unlink()
    assert kinds(before, guard.snapshot(folder)) == {
        "changed": (),
        "added": (),
        "removed": ("b.json",),
    }


def test_a_file_replaced_by_another_is_changed_and_all_differences_are_listed_sorted(tmp_path):
    folder = build(tmp_path)
    before = guard.snapshot(folder)
    (folder / "a.json").write_text('{"a": 1, "more": true}\n', encoding="utf-8")
    (folder / "b.json").unlink()
    (folder / "z.json").write_text("{}", encoding="utf-8")
    (folder / "c.json").write_text("{}", encoding="utf-8")
    assert kinds(before, guard.snapshot(folder)) == {
        "changed": ("a.json",),
        "added": ("c.json", "z.json"),
        "removed": ("b.json",),
    }


def test_a_file_in_the_two_folders_that_is_changed_is_still_named(tmp_path):
    """Changes under `blind` and `practice` count: their names, sizes and times are compared."""
    folder = build(tmp_path)
    before = guard.snapshot(folder)
    (folder / "blind" / "crops" / "crop-0001.png").write_text("rewritten, longer", encoding="utf-8")
    (folder / "practice" / "crop-0002.png").write_text("new", encoding="utf-8")
    assert kinds(before, guard.snapshot(folder)) == {
        "changed": ("blind/crops/crop-0001.png",),
        "added": ("practice/crop-0002.png",),
        "removed": (),
    }


def test_a_file_over_the_size_limit_is_compared_by_size_and_time_alone(tmp_path):
    folder = build(tmp_path)
    big = folder / "models" / "big.pt"
    big.parent.mkdir()
    big.write_bytes(bytes(guard.HASH_LIMIT))  # exactly the limit: not under it
    before = guard.snapshot(folder)
    assert before["models/big.pt"][3] is None  # no hash
    assert guard.compare(before, guard.snapshot(folder)) == []
    stat = big.stat()
    big.write_bytes(bytes(guard.HASH_LIMIT + 1))
    os.utime(big, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert kinds(before, guard.snapshot(folder))["changed"] == ("models/big.pt",)  # size differs


def test_a_small_file_just_under_the_limit_is_hashed(tmp_path):
    folder = build(tmp_path)
    just = folder / "models" / "just.json"
    just.parent.mkdir()
    just.write_bytes(bytes(guard.HASH_LIMIT - 1))
    assert len(guard.snapshot(folder)["models/just.json"][3]) == 64


# ---------------------------------------------------------------- what is never opened

opened: list[str] = []
watching = False


def _watch(event, args):
    if watching and event == "open":
        opened.append(str(args[0]))


sys.addaudithook(_watch)


def test_nothing_under_blind_or_practice_and_no_large_file_is_opened(tmp_path):
    global watching
    folder = build(tmp_path)
    (folder / "models").mkdir()
    (folder / "models" / "big.pt").write_bytes(bytes(guard.HASH_LIMIT))
    opened.clear()
    watching = True
    try:
        snapshot = guard.snapshot(folder)
    finally:
        watching = False
    assert "blind/crops/crop-0001.png" in snapshot and "practice/crop-0001.png" in snapshot
    mine = [Path(p) for p in opened if str(folder) in p]
    assert mine, "the small files are hashed, so some are opened"
    assert {p.name for p in mine} == {"a.json", "b.json", "a.run.json"}


def test_a_folder_that_does_not_exist_has_no_snapshot(tmp_path):
    assert guard.snapshot(tmp_path / "missing") is None
    assert guard.snapshot(None) is None


def make_junction(link: Path, target: Path) -> bool:
    """A folder junction `link` to `target` (Windows only); False where one cannot be made."""
    if os.name != "nt":
        return False
    done = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, check=False
    )
    return done.returncode == 0 and link.exists()


def test_a_folder_junction_inside_the_folder_is_not_entered(tmp_path):
    folder = tmp_path / "results"
    folder.mkdir()
    build(folder)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "inner.txt").write_text("outside the folder\n", encoding="utf-8")
    link = folder / "link"
    if not make_junction(link, outside):
        pytest.skip("a folder junction cannot be made here (Windows only)")
    try:
        before = guard.snapshot(folder)
        assert not [key for key in before if key.startswith("link/")]  # nothing under it is listed
        (outside / "inner.txt").write_text("changed outside the folder\n", encoding="utf-8")
        (outside / "new.txt").write_text("added outside the folder\n", encoding="utf-8")
        assert guard.compare(before, guard.snapshot(folder)) == []  # and a change there is not seen
    finally:
        os.rmdir(link)  # takes the junction away and leaves what it points to


def test_the_guard_has_no_switch():
    """No option, no environment variable and no list of ignored paths to turn it off."""
    source = CONFTEST.read_text(encoding="utf-8")
    for word in ("addoption", "os.environ", "getenv", "IGNORE", "ignore", "skip_guard"):
        assert word not in source


# ---------------------------------------------------------------- the hooks, in a throwaway project

WRITES = """
from errorbudget import paths


def test_it_writes():
    {action}
"""


@pytest.fixture
def project(pytester, monkeypatch, tmp_path):
    """A throwaway project with the guard, whose results folder (found as the package finds it,
    through `ERRORBUDGET_HOME`) is a temporary one holding two files."""
    home = tmp_path / "home"
    monkeypatch.setenv("ERRORBUDGET_HOME", str(home))
    (home / "results").mkdir(parents=True)
    (home / "results" / "kept.json").write_text("{}\n", encoding="utf-8")
    (home / "results" / "other.json").write_text("{}\n", encoding="utf-8")
    pytester.makeconftest(CONFTEST.read_text(encoding="utf-8"))

    def run(action: str):
        pytester.makepyfile(WRITES.format(action=action))
        return pytester.runpytest_subprocess("-q", "-p", "no:cacheprovider")

    run.home = home
    return run


def test_a_session_that_changes_a_file_fails_and_names_it(project):
    done = project("(paths.RESULTS / 'kept.json').write_text('{\"changed\": true}\\n')")
    assert done.ret != 0
    done.stdout.fnmatch_lines(["*1 passed*"])  # the test itself passed: the guard failed it
    done.stdout.re_match_lines([r".*changed: kept\.json"])
    done.stdout.fnmatch_lines(["*a test wrote into the results folder*"])
    assert "other.json" not in done.stdout.str().split("a test wrote")[1]


def test_a_session_that_adds_a_file_fails_and_names_it(project):
    done = project("(paths.RESULTS / 'added.json').write_text('{}')")
    assert done.ret != 0
    done.stdout.re_match_lines([r".*added: added\.json"])
    done.stdout.fnmatch_lines(["*a test wrote into the results folder*"])


def test_a_session_that_removes_a_file_fails_and_names_it(project):
    done = project("(paths.RESULTS / 'other.json').unlink()")
    assert done.ret != 0
    done.stdout.re_match_lines([r".*removed: other\.json"])
    done.stdout.fnmatch_lines(["*a test wrote into the results folder*"])


def test_the_failure_says_to_compare_with_another_jobs_files(project):
    done = project("(paths.RESULTS / 'added.json').write_text('{}')")
    text = " ".join(done.stdout.str().split())
    assert (
        "if another job was writing results during this session, compare the list with "
        "that job's own files"
    ) in text


def test_a_session_that_writes_only_elsewhere_passes_without_a_word_from_the_guard(
    project, tmp_path
):
    done = project(f"open({str(tmp_path / 'elsewhere.json')!r}, 'w').write('{{}}')")
    assert done.ret == 0
    done.stdout.fnmatch_lines(["*1 passed*"])
    assert "results folder" not in done.stdout.str()


def test_a_session_that_reads_the_folder_and_writes_nothing_passes(project):
    done = project("assert (paths.RESULTS / 'kept.json').read_text() == '{}\\n'")
    assert done.ret == 0


def test_a_session_whose_results_folder_does_not_exist_passes_and_says_nothing(project, tmp_path):
    (project.home / "results" / "kept.json").unlink()
    (project.home / "results" / "other.json").unlink()
    (project.home / "results").rmdir()
    done = project("pass")
    assert done.ret == 0
    assert "results folder" not in done.stdout.str()


def test_a_failing_test_is_still_a_failure_and_the_guard_still_reports(project):
    done = project("(paths.RESULTS / 'added.json').write_text('{}'); assert False")
    assert done.ret != 0
    done.stdout.fnmatch_lines(["*1 failed*"])
    done.stdout.re_match_lines([r".*added: added\.json"])


# ---------------------------------------------------------------- no module takes the folder early


def modules():
    return sorted(p for p in SOURCE.glob("*.py") if p.name != "paths.py")


def early_names(tree: ast.AST) -> list[str]:
    """Where a module takes the results folder (or the home it hangs from) when it is imported:
    the names of `RESULTS` and `HOME` in anything that runs at import (module level, class bodies,
    default values of arguments, decorators), and every `from ... import RESULTS`."""
    found: list[str] = []

    def visit(node: ast.AST) -> None:
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name in {"RESULTS", "HOME"}:
                    found.append(f"line {node.lineno}: from {node.module} import {alias.name}")
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            args = node.args
            for early in [*args.defaults, *[d for d in args.kw_defaults if d is not None]]:
                visit(early)
            for decorator in getattr(node, "decorator_list", []):
                visit(decorator)
            return  # the body runs when called, which is when the folder is looked up
        if isinstance(node, ast.Name) and node.id in {"RESULTS", "HOME"}:
            found.append(f"line {node.lineno}: {node.id}")
        if isinstance(node, ast.Attribute) and node.attr in {"RESULTS", "HOME"}:
            found.append(f"line {node.lineno}: .{node.attr}")
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(tree)
    return found


def test_the_scan_finds_a_folder_taken_at_import_and_not_one_looked_up_when_called():
    early = ast.parse("from errorbudget.paths import RESULTS\nOUT = paths.RESULTS / 'x'\n")
    assert early_names(early) == [
        "line 1: from errorbudget.paths import RESULTS",
        "line 2: .RESULTS",
    ]
    default = ast.parse("def f(folder=paths.RESULTS):\n    return folder\n")
    assert early_names(default) == ["line 1: .RESULTS"]
    late = ast.parse("def f(folder=None):\n    return paths.RESULTS if folder else folder\n")
    assert early_names(late) == []


@pytest.mark.parametrize("path", modules(), ids=lambda p: p.name)
def test_no_module_takes_the_results_folder_when_it_is_imported(path):
    assert early_names(ast.parse(path.read_text(encoding="utf-8"))) == []


# ------------------------------------------------------------ each writer that did so, redirected


def test_the_detection_report_goes_where_the_package_results_folder_points(monkeypatch, tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("timm")
    from errorbudget import detect

    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    (tmp_path / "results").mkdir()
    monkeypatch.setattr(detect, "UNet", StandInNet)
    monkeypatch.setattr(detect, "torch", StandInTorch)
    monkeypatch.setattr(detect, "traces", lambda section: ([], None))
    monkeypatch.setattr(detect, "match_look", lambda found, look: look)
    monkeypatch.setattr(detect, "particle_level", lambda section: 100.0)
    assert not hasattr(detect, "RESULTS")
    report = detect.run("initial", seed=3)
    written = tmp_path / "results" / "detect-initial.json"
    assert [p.name for p in (tmp_path / "results").iterdir()] == ["detect-initial.json"]
    assert report == {"section": "initial", "seed": 3, "rates": {}}
    text = written.read_text(encoding="utf-8")  # line ends as the platform writes them
    assert text == '{\n  "section": "initial",\n  "seed": 3,\n  "rates": {}\n}'  # no final newline


class StandInNet:
    """A network that is nothing: no weights are loaded and nothing goes to a card."""

    def __init__(self, pretrained=False):
        pass

    def to(self, device):
        return self

    def load_state_dict(self, weights):
        pass


class StandInTorch:
    cuda = type("Cuda", (), {"is_available": staticmethod(lambda: False)})

    @staticmethod
    def load(path, device):
        return {}


def realism_sets() -> dict[str, dict]:
    kinds_ = np.array(["open", "hairline"] * 20)
    return {
        name: {
            "x": np.arange(40 * 6 * 6, dtype=np.float32).reshape(40, 6, 6),
            "kind": kinds_,
            "gap": np.arange(40, dtype=float),
        }
        for name in ("real", "real_small", "copied", "new", "no_blur")
    }


def test_the_realism_files_go_where_the_package_results_folder_points(monkeypatch, tmp_path):
    from errorbudget import realism

    home = tmp_path / "results"  # does not exist yet: the command makes it
    monkeypatch.setattr(paths, "RESULTS", home)
    sets = realism_sets()
    monkeypatch.setattr(realism, "collect", lambda section, seed=0: (sets, {"runs": 7}))
    monkeypatch.setattr(realism, "classify", lambda real, drawn: np.arange(80, dtype=float) % 7)
    assert not hasattr(realism, "RESULTS")
    report = realism.run(["initial"])
    assert sorted(p.name for p in home.iterdir()) == [
        "realism-initial.json",
        "realism-initial.npz",
    ]
    text = (home / "realism-initial.json").read_text(encoding="utf-8")
    start = '{\n  "runs": 7,\n  "told_apart": {\n    "no_blur": {\n      "drawn": 40,'
    assert text.startswith(start)
    assert not text.endswith("\n")  # as before: no newline at the end
    assert report["initial"]["runs"] == 7
    kept = np.load(home / "realism-initial.npz")
    assert sorted(kept.files) == sorted(f"{k}_{n}" for k, d in sets.items() for n in d)
    assert (kept["new_x"] == sets["new"]["x"]).all()
    assert list(kept["real_kind"]) == list(sets["real"]["kind"])
