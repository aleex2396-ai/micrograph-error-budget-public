"""The closing check (`errorbudget closing-check`, `closing.py`).

Everything here is built in a temporary folder: results files, run records, pages and a Git
repository. The real results folder is never named; where a test needs the real pages it reads only
the pages and the names in the command's table of makers, never a results file.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from errorbudget import cli, closing, coarse_reading, cracks, paths
from errorbudget.record import output_hash

ROOT = Path(__file__).resolve().parents[1]
NO_RESULTS = (
    "no results folder: nothing to check against; every table is checked only by the tests "
    "that skip without data"
)


# ---------------------------------------------------------------- built files


def recorded(folder: Path, name: str, result: dict | None = None, **changes) -> dict:
    """A results file as the recorder writes it."""
    result = {"x": 1.5, "rows": [1, 2, 3]} if result is None else result
    found = {
        "commit": "a" * 40,
        "uncommitted_changes": False,
        "command": f"errorbudget {name}",
        "start": "2026-12-20T10:00:00+08:00",
        "set_aside": None,
        "end": "2026-12-20T10:01:00+08:00",
        "exit_code": 0,
        "output_sha256": output_hash(result),
        "result": result,
    }
    found.update(changes)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")
    return found


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_record(results: Path, name: str, commit: str, outputs=(), raw=None, **changes) -> Path:
    """A run record as `tools/run_queue.py` writes it, for the files named in `outputs`; `raw`
    replaces the list of outputs by entries as given."""
    found = {
        "name": name,
        "status": "finished",
        "commit": commit,
        "tree_clean_at_start": True,
        "command": "python -m uv run --no-sync errorbudget x",
        "exit_code": 0,
        "outputs": [
            {"path": p, "bytes": (results / p).stat().st_size, "sha256": sha(results / p)}
            for p in outputs
        ],
    }
    if raw is not None:
        found["outputs"] = raw
    found.update(changes)
    folder = results / "runs"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.run.json"
    path.write_text(json.dumps(found, indent=2), encoding="utf-8")
    return path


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
def repo(tmp_path):
    """A built Git repository: `old` is in the history of HEAD, `elsewhere` is on another branch."""
    folder = tmp_path / "repo"
    folder.mkdir()
    git(folder, "init", "-q", "-b", "main")
    (folder / "a.txt").write_text("one", encoding="utf-8")
    git(folder, "add", ".")
    git(folder, "commit", "-q", "-m", "first")
    old = git(folder, "rev-parse", "HEAD")
    git(folder, "switch", "-q", "-c", "side")
    (folder / "b.txt").write_text("side", encoding="utf-8")
    git(folder, "add", ".")
    git(folder, "commit", "-q", "-m", "on another branch")
    elsewhere = git(folder, "rev-parse", "HEAD")
    git(folder, "switch", "-q", "main")
    (folder / "c.txt").write_text("two", encoding="utf-8")
    git(folder, "add", ".")
    git(folder, "commit", "-q", "-m", "second")
    return folder, old, elsewhere


@pytest.fixture
def results(tmp_path):
    folder = tmp_path / "results"
    folder.mkdir()
    return folder


def sentences(part) -> str:
    return " | ".join(part.failures)


# ---------------------------------------------------------------- 1. each results file


def test_1_a_recorded_file_whose_result_is_right_passes_and_is_counted(results):
    recorded(results, "good")
    part = closing.check_results_files(results)
    assert part.failures == [] and part.count == 1
    assert "good.json" in part.recorded


def test_1_a_recorded_file_whose_result_was_changed_by_one_digit_fails(results):
    found = recorded(results, "edited")
    text = (results / "edited.json").read_text(encoding="utf-8")
    changed = text.replace('"x": 1.5', '"x": 1.6')
    assert changed != text and found["output_sha256"] in changed
    (results / "edited.json").write_text(changed, encoding="utf-8")
    part = closing.check_results_files(results)
    assert len(part.failures) == 1 and "edited.json" in part.failures[0]
    assert "output_sha256" in part.failures[0]
    assert "edited.json" not in part.recorded


def test_1_a_recorded_file_that_is_reformatted_but_not_changed_still_passes(results):
    recorded(results, "plain")
    found = json.loads((results / "plain.json").read_text(encoding="utf-8"))
    (results / "plain.json").write_text(json.dumps(found), encoding="utf-8")  # one line, no indent
    assert closing.check_results_files(results).failures == []


def test_1_a_recorded_file_of_a_run_that_failed_fails_even_if_its_hash_is_right(results):
    recorded(results, "failed", exit_code=1)
    part = closing.check_results_files(results)
    assert len(part.failures) == 1 and "exit code 1" in part.failures[0]


def test_1_a_file_without_the_recorders_fields_is_listed_as_no_record_and_is_not_a_failure(results):
    (results / "old.json").write_text('{"counts": {"a": 1}}', encoding="utf-8")
    (results / "list.json").write_text("[1, 2]", encoding="utf-8")
    part = closing.check_results_files(results)
    assert part.failures == [] and part.count == 2
    assert part.no_record == ["list.json", "old.json"]


def test_1_a_file_that_is_not_json_fails(results):
    (results / "broken.json").write_text("{not json", encoding="utf-8")
    part = closing.check_results_files(results)
    assert len(part.failures) == 1 and "broken.json" in part.failures[0]


def test_1_a_file_set_aside_is_listed_and_the_file_that_names_it_must_exist(results):
    stamp = "20261220T103725+0800"
    (results / f"budget.{stamp}.json").write_text('{"older": true}', encoding="utf-8")
    recorded(results, "budget", set_aside=f"budget.{stamp}.json")
    part = closing.check_results_files(results)
    assert part.failures == [] and part.set_aside == [f"budget.{stamp}.json"]
    (results / "budget.json").unlink()  # nothing names it now
    part = closing.check_results_files(results)
    assert len(part.failures) == 1 and f"budget.{stamp}.json" in part.failures[0]
    assert "no file names it" in part.failures[0]


def test_1_a_recorded_file_set_aside_is_held_to_its_exit_code_and_its_hash(results):
    stamp = "20261220T103725+0800"
    recorded(results, "budget", set_aside=f"budget.{stamp}.json")
    found = recorded(results, f"budget.{stamp}")
    assert closing.check_results_files(results).failures == []
    assert f"budget.{stamp}.json" in closing.check_results_files(results).recorded
    path = results / f"budget.{stamp}.json"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"x": 1.5', '"x": 1.6'), encoding="utf-8")
    part = closing.check_results_files(results)
    assert len(part.failures) == 1 and "output_sha256" in part.failures[0]
    assert f"budget.{stamp}.json" not in part.recorded
    recorded(results, f"budget.{stamp}", exit_code=1)
    assert found["output_sha256"] == output_hash(found["result"])
    part = closing.check_results_files(results)
    assert len(part.failures) == 1 and "exit code 1" in part.failures[0]


def test_1_a_file_set_aside_at_the_end_of_a_run_is_named_and_must_exist(results):
    stamp = "20261220T103725+0800"
    recorded(results, f"budget.{stamp}")
    recorded(results, "budget", set_aside_at_end=[f"budget.{stamp}.json"])
    part = closing.check_results_files(results)
    assert part.failures == [] and part.set_aside == [f"budget.{stamp}.json"]
    (results / f"budget.{stamp}.json").unlink()
    part = closing.check_results_files(results)
    assert len(part.failures) == 1 and "is not there" in part.failures[0]


def test_1_a_file_that_names_a_file_set_aside_that_is_not_there_fails(results):
    recorded(results, "budget", set_aside="budget.20261220T103725+0800.json")
    part = closing.check_results_files(results)
    assert len(part.failures) == 1 and "is not there" in part.failures[0]


def test_1_only_the_files_directly_under_the_results_folder_are_read(results):
    recorded(results, "top")
    (results / "blind").mkdir()
    (results / "blind" / "key.json").write_text("{not json", encoding="utf-8")
    (results / "runs").mkdir()
    (results / "runs" / "x.run.json").write_text("{not json", encoding="utf-8")
    part = closing.check_results_files(results)
    assert part.failures == [] and part.count == 1


# ---------------------------------------------------------------- 2. each run record


def test_2_a_record_whose_outputs_match_passes(results, repo):
    folder, old, _ = repo
    recorded(results, "out")
    run_record(results, "step", old, ["out.json"])
    part = closing.check_run_records(results, folder)
    assert part.failures == [] and part.count == 1
    assert part.outputs == {"out.json": "step"}


def test_2_an_output_changed_by_one_byte_fails(results, repo):
    folder, old, _ = repo
    recorded(results, "out")
    run_record(results, "step", old, ["out.json"])
    with (results / "out.json").open("ab") as handle:
        handle.write(b" ")
    part = closing.check_run_records(results, folder)
    assert len(part.failures) == 1
    assert "step" in part.failures[0] and "out.json" in part.failures[0]
    assert "SHA-256" in part.failures[0]
    assert part.outputs == {}


def test_2_an_output_that_is_not_there_or_was_recorded_as_missing_fails(results, repo):
    folder, old, _ = repo
    recorded(results, "out")
    path = run_record(results, "step", old, ["out.json"])
    (results / "out.json").unlink()
    assert "is not there" in sentences(closing.check_run_records(results, folder))
    found = json.loads(path.read_text(encoding="utf-8"))
    found["outputs"] = [{"path": "gone.json", "missing": True}]
    path.write_text(json.dumps(found), encoding="utf-8")
    assert "recorded as missing" in sentences(closing.check_run_records(results, folder))


def test_2_an_output_that_leaves_the_results_folder_fails_and_is_not_opened(results, repo):
    folder, old, _ = repo
    (results.parent / "outside.txt").write_text("not a result", encoding="utf-8")
    run_record(results, "step", old, raw=[{"path": "../outside.txt", "sha256": "0" * 64}])
    assert "outside the results folder" in sentences(closing.check_run_records(results, folder))


def test_2_an_output_under_a_held_back_folder_is_not_opened(results, repo):
    folder, old, _ = repo
    run_record(results, "step", old, raw=[{"path": "blind/key.json", "sha256": "0" * 64}])
    part = closing.check_run_records(results, folder)
    assert part.failures == [] and part.not_opened == ["step: blind/key.json"]


def test_2_a_record_with_exit_code_1_or_a_status_that_is_not_finished_fails(results, repo):
    folder, old, _ = repo
    run_record(results, "bad-code", old, exit_code=1)
    run_record(results, "cut-short", old, status="started", exit_code=None)
    run_record(results, "failed", old, status="failed", exit_code=1)
    part = closing.check_run_records(results, folder)
    text = sentences(part)
    assert len(part.failures) == 3
    assert "bad-code" in text and "exit code 1" in text
    assert "cut-short" in text and "started" in text and "failed" in text


def test_2_a_record_of_a_tree_that_was_not_clean_at_the_start_fails(results, repo):
    folder, old, _ = repo
    run_record(results, "dirty", old, tree_clean_at_start=False)
    part = closing.check_run_records(results, folder)
    assert len(part.failures) == 1 and "not a clean commit" in part.failures[0]


def test_2_the_first_versions_name_of_that_field_is_read_as_the_same_fact_and_listed(results, repo):
    folder, old, _ = repo
    found = {"name": "first", "status": "finished", "commit": old, "exit_code": 0, "outputs": []}
    (results / "runs").mkdir()
    (results / "runs" / "first.run.json").write_text(
        json.dumps({**found, "tree_clean": True}), encoding="utf-8"
    )
    part = closing.check_run_records(results, folder)
    assert part.failures == [] and part.first_version == ["first"]
    (results / "runs" / "first.run.json").write_text(
        json.dumps({**found, "tree_clean": False}), encoding="utf-8"
    )
    assert len(closing.check_run_records(results, folder).failures) == 1
    (results / "runs" / "first.run.json").write_text(json.dumps(found), encoding="utf-8")
    assert "does not say" in sentences(closing.check_run_records(results, folder))


def test_2_a_commit_that_is_not_in_the_history_of_the_checked_out_commit_fails(results, repo):
    folder, old, elsewhere = repo
    run_record(results, "inside", old)
    run_record(results, "outside", elsewhere)
    run_record(results, "unknown", "f" * 40)
    part = closing.check_run_records(results, folder)
    text = sentences(part)
    assert len(part.failures) == 2
    assert "outside" in text and "unknown" in text and "inside" not in text
    assert "history" in text


def test_2_a_step_run_again_under_a_new_name_is_listed_with_its_pair_when_a_page_names_both(
    results, repo
):
    folder, old, _ = repo
    run_record(results, "draw-a", old, status="started", exit_code=None)
    run_record(results, "draw-a-again", old)
    unnamed = closing.check_run_records(results, folder, ["a page that names draw-a only"])
    assert len(unnamed.failures) == 1 and "draw-a" in unnamed.failures[0]
    named = closing.check_run_records(
        results, folder, ["`draw-a` and `draw-a-again`, both exit code 0"]
    )
    assert named.failures == [] and named.pairs == ["draw-a: run again as draw-a-again"]


def test_2_a_pair_does_not_excuse_a_second_attempt_that_did_not_finish(results, repo):
    folder, old, _ = repo
    run_record(results, "draw-a", old, status="failed", exit_code=1)
    run_record(results, "draw-a-again", old, status="failed", exit_code=1)
    part = closing.check_run_records(results, folder, ["draw-a and draw-a-again"])
    assert len(part.failures) == 2


def test_2_a_git_that_cannot_be_read_is_a_failure_not_a_pass(results, tmp_path):
    run_record(results, "step", "a" * 40)
    part = closing.check_run_records(results, tmp_path / "not a repository")
    assert len(part.failures) == 1 and "history" in part.failures[0]


def superseded_folder(results: Path, old: str) -> tuple[Path, str]:
    """`out.json` replaced by a later run: the earlier run's bytes kept as a set-aside file."""
    recorded(results, "out", {"x": 2.5})
    kept = "out.20261220T100000+0800.json"
    (results / kept).write_bytes(old.encode())
    wrote = {"path": "out.json", "sha256": hashlib.sha256(old.encode()).hexdigest()}
    run_record(results, "first", "a" * 40, raw=[wrote], end="2026-12-20T10:00:00+08:00")
    run_record(results, "second", "a" * 40, ["out.json"], end="2026-12-21T10:00:00+08:00")
    return results / kept, kept


def test_2_an_output_replaced_by_a_later_run_passes_when_its_set_aside_file_holds_the_bytes(
    results, repo
):
    folder, old, _ = repo
    _, kept = superseded_folder(results, "the earlier bytes")
    for stem in ("first", "second"):
        path = results / "runs" / f"{stem}.run.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["commit"] = old
        path.write_text(json.dumps(data), encoding="utf-8")
    part = closing.check_run_records(results, folder)
    assert part.failures == []
    assert part.superseded == [f"superseded: first wrote out.json, kept as {kept}"]
    assert part.outputs == {"out.json": "second"}


def test_2_the_same_with_the_set_aside_file_changed_by_one_byte_fails(results, repo):
    folder, old, _ = repo
    path, _ = superseded_folder(results, "the earlier bytes")
    path.write_bytes(b"the earlier bytez")
    for stem in ("first", "second"):
        file = results / "runs" / f"{stem}.run.json"
        data = json.loads(file.read_text(encoding="utf-8"))
        data["commit"] = old
        file.write_text(json.dumps(data), encoding="utf-8")
    part = closing.check_run_records(results, folder)
    assert len(part.failures) == 1 and "first" in part.failures[0] and part.superseded == []


def test_2_the_same_with_no_later_record_of_that_output_fails(results, repo):
    folder, old, _ = repo
    superseded_folder(results, "the earlier bytes")
    for stem in ("first", "second"):
        file = results / "runs" / f"{stem}.run.json"
        data = json.loads(file.read_text(encoding="utf-8"))
        data["commit"] = old
        if stem == "second":
            data["end"] = "2026-12-19T10:00:00+08:00"  # not later than the first
        file.write_text(json.dumps(data), encoding="utf-8")
    part = closing.check_run_records(results, folder)
    assert part.superseded == []
    assert len(part.failures) == 1 and "first" in part.failures[0]
    (results / "runs" / "second.run.json").unlink()  # no other record names it at all
    assert len(closing.check_run_records(results, folder).failures) == 1


def test_2_a_set_aside_file_of_another_output_does_not_excuse_a_mismatch(results, repo):
    folder, old, _ = repo
    superseded_folder(results, "the earlier bytes")
    (results / "out.20261220T100000+0800.json").rename(results / "other.20261220T100000+0800.json")
    for stem in ("first", "second"):
        file = results / "runs" / f"{stem}.run.json"
        data = json.loads(file.read_text(encoding="utf-8"))
        data["commit"] = old
        file.write_text(json.dumps(data), encoding="utf-8")
    assert len(closing.check_run_records(results, folder).failures) == 1


def _set(results: Path, stem: str, **changes) -> None:
    file = results / "runs" / f"{stem}.run.json"
    data = json.loads(file.read_text(encoding="utf-8"))
    data.update(changes)
    file.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize(
    "later",
    [
        {"tree_clean_at_start": False},
        {"commit": "f" * 40},  # a commit that is not in the history
        {"commit": "elsewhere"},  # replaced by the other branch's commit below
    ],
)
def test_2_a_later_record_that_itself_fails_does_not_excuse_the_earlier_output(
    results, repo, later
):
    """The later record names the output and ends later, but its own tree was not clean or its
    commit is not in the history: its run fails, so no "superseded" line may be printed for the
    earlier output, which stays a failure."""
    folder, old, elsewhere = repo
    superseded_folder(results, "the earlier bytes")
    later = {k: (elsewhere if v == "elsewhere" else v) for k, v in later.items()}
    _set(results, "first", commit=old)
    _set(results, "second", **{"commit": old, **later})
    part = closing.check_run_records(results, folder)
    assert part.superseded == []
    assert any("first" in f and "SHA-256" in f for f in part.failures)
    assert any("second" in f for f in part.failures)


def test_2_a_later_record_in_the_first_version_of_the_clean_field_still_excuses_it(results, repo):
    folder, old, _ = repo
    superseded_folder(results, "the earlier bytes")
    _set(results, "first", commit=old)
    file = results / "runs" / "second.run.json"
    data = json.loads(file.read_text(encoding="utf-8"))
    data["commit"] = old
    data["tree_clean"] = data.pop("tree_clean_at_start")
    file.write_text(json.dumps(data), encoding="utf-8")
    part = closing.check_run_records(results, folder)
    assert part.failures == [] and len(part.superseded) == 1


def test_2_a_finished_record_with_no_outputs_field_fails(results, repo):
    folder, old, _ = repo
    path = run_record(results, "step", old)
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["outputs"]
    path.write_text(json.dumps(data), encoding="utf-8")
    part = closing.check_run_records(results, folder)
    assert len(part.failures) == 1 and "step" in part.failures[0]
    assert "has no outputs field" in part.failures[0]
    run_record(results, "step", old)  # the same record with an empty list of outputs is fine
    assert closing.check_run_records(results, folder).failures == []


# ---------------------------------------------------------------- 3. tables rebuilt


def page(blocks: dict[str, str], kind: str = "table", head: str = "# a page\n\ntext\n") -> str:
    shown = "\n\n".join(
        f"<!-- {kind}: {n} -->\n{t}\n<!-- end {kind} -->" for n, t in blocks.items()
    )
    return head + "\n" + shown + "\n"


def built_root(tmp_path: Path, pages: dict[str, str]) -> Path:
    root = tmp_path / "pages"
    for name, text in pages.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


TABLE = "| a | b |\n| --- | --- |\n| 1 | 2.50 |"


def makers(**texts):
    return {("docs/p.md", "table", name): (lambda ctx, t=t: t) for name, t in texts.items()}


def test_3_a_page_equal_to_its_makers_passes(tmp_path, results):
    root = built_root(tmp_path, {"docs/p.md": page({"one": TABLE, "two": "| c |"})})
    part = closing.check_tables(root, results, makers(one=TABLE, two="| c |"), {})
    assert part.failures == [] and part.count == 2


def test_3_a_table_that_differs_by_one_digit_from_its_maker_fails(tmp_path, results):
    changed = TABLE.replace("2.50", "2.51")
    root = built_root(tmp_path, {"docs/p.md": page({"one": changed, "two": "| c |"})})
    part = closing.check_tables(root, results, makers(one=TABLE, two="| c |"), {})
    assert len(part.failures) == 1
    assert "docs/p.md" in part.failures[0] and "'one'" in part.failures[0]
    assert "line 3" in part.failures[0]


def test_3_a_marked_block_that_no_maker_makes_fails(tmp_path, results):
    root = built_root(tmp_path, {"docs/p.md": page({"one": TABLE, "typed by hand": "| x |"})})
    part = closing.check_tables(root, results, makers(one=TABLE), {})
    assert len(part.failures) == 1 and "no maker for this table" in part.failures[0]
    assert "typed by hand" in part.failures[0]


def test_3_the_kind_of_a_block_is_part_of_what_has_a_maker(tmp_path, results):
    texts = {"docs/p.md": page({"one": "text"}, kind="text")}
    part = closing.check_tables(built_root(tmp_path, texts), results, makers(one="text"), {})
    assert len(part.failures) == 1 and "no maker" in part.failures[0]
    both = {**makers(one="text"), ("docs/p.md", "text", "one"): lambda ctx: "text"}
    assert closing.check_tables(built_root(tmp_path, texts), results, both, {}).failures == []


def test_3_a_block_that_is_opened_and_not_closed_fails(tmp_path, results):
    text = "# p\n\n<!-- table: one -->\n" + TABLE + "\n"
    part = closing.check_tables(built_root(tmp_path, {"docs/p.md": text}), results, {}, {})
    assert len(part.failures) == 1 and "not closed" in part.failures[0]


def test_3_a_block_marked_twice_on_a_page_fails(tmp_path, results):
    text = page({"one": TABLE}) + page({"one": TABLE}, head="")
    root = built_root(tmp_path, {"docs/p.md": text})
    part = closing.check_tables(root, results, makers(one=TABLE), {})
    assert len(part.failures) == 1 and "twice" in part.failures[0]


def test_3_a_maker_that_cannot_run_for_want_of_a_file_fails_and_names_why(tmp_path, results):
    def missing(ctx):
        raise FileNotFoundError("no results file coarsen-read.json in somewhere")

    root = built_root(tmp_path, {"docs/p.md": page({"one": TABLE, "two": TABLE})})
    registry = {("docs/p.md", "table", "one"): missing, ("docs/p.md", "table", "two"): missing}
    part = closing.check_tables(root, results, registry, {})
    assert len(part.failures) == 1 and part.count == 0  # one sentence for the two, none rebuilt
    assert "could not be rebuilt" in part.failures[0] and "coarsen-read.json" in part.failures[0]
    assert "'one'" in part.failures[0] and "'two'" in part.failures[0]


def test_3_a_whole_page_is_compared_byte_for_byte_with_its_maker(tmp_path, results):
    whole = {"docs/request.md": lambda ctx: b"Provisional.\n\nOne page.\n"}
    good = built_root(tmp_path, {"docs/request.md": "Provisional.\n\nOne page.\n"})
    assert closing.check_tables(good, results, {}, whole).failures == []
    assert closing.check_tables(good, results, {}, whole).count == 1
    wrong = built_root(tmp_path / "b", {"docs/request.md": "Provisional.\n\nOne page!\n"})
    part = closing.check_tables(wrong, results, {}, whole)
    assert len(part.failures) == 1 and "docs/request.md" in part.failures[0]


def test_3_the_other_kinds_of_marker_are_found_and_the_tables_of_text_are_not_blocks(tmp_path):
    text = (
        "<!-- front: a -->\nx\n<!-- end front -->\n"
        "<!-- text: b -->\ny\n<!-- end text -->\n"
        "<!-- demo table: c -->\nz\n<!-- end demo table -->\n"
        "<!-- text table: d -->\nnot a block\n<!-- end text table -->\n"
    )
    root = built_root(tmp_path, {"README.md": text})
    found = closing.page_blocks(root)
    assert [(p, k, n) for p, k, n, _ in found] == [
        ("README.md", "front", "a"),
        ("README.md", "text", "b"),
        ("README.md", "demo table", "c"),
    ]


def test_3_every_block_marked_on_a_real_page_has_a_maker_and_every_maker_has_a_block():
    """The tables cannot be on a page without a maker, and no maker is left without its table."""
    found = {(p, k, n) for p, k, n, _ in closing.page_blocks(ROOT)}
    assert found, "no block was found on the pages"
    registry = set(closing.registry())
    assert found - registry == set(), "marked on a page and made by nothing"
    assert registry - found == set(), "a maker for a table that is on no page"
    assert all((ROOT / page).is_file() for page in closing.whole_pages())


def test_3_the_makers_of_the_real_pages_are_the_commands_own(tmp_path, results):
    """The registry holds, for the tables of `result-tables` and the front page, the commands'
    own function: a name is made by the module that owns the name."""
    from errorbudget import front, prediction1, readout

    names = {n for p, k, n in closing.registry() if p == "docs/image-quality.md"}
    assert names == set(coarse_reading.TABLE_NAMES)
    assert {n for p, k, n in closing.registry() if p == "README.md"} == set(front.BLOCK_NAMES)
    assert {n for p, k, n in closing.registry() if p == "docs/readout.md"} == set(readout.NAMES)
    on_blind = {n for p, k, n in closing.registry() if p == "docs/blind-labels.md"}
    assert set(prediction1.TABLE_NAMES) <= on_blind


# ---------------------------------------------------------------- 4. the files a page cites


def cite(*names: str, extra: str = "") -> str:
    return "# p\n\n" + "".join(f"It is `results/{n}`.\n\n" for n in names) + extra


def test_4_a_page_that_cites_a_recorded_file_that_is_there_passes(tmp_path, results):
    recorded(results, "good")
    root = built_root(tmp_path, {"docs/p.md": cite("good.json")})
    part = closing.check_citations(root, results, {"good.json"}, {})
    assert part.failures == [] and part.count == 1


def test_4_a_page_that_cites_a_results_file_that_does_not_exist_fails(tmp_path, results):
    root = built_root(tmp_path, {"docs/p.md": cite("gone.json")})
    part = closing.check_citations(root, results, set(), {})
    assert len(part.failures) == 1
    assert "gone.json" in part.failures[0] and "docs/p.md" in part.failures[0]
    assert "is not there" in part.failures[0]


def test_4_a_page_that_cites_a_file_without_a_record_that_it_does_not_list_fails(tmp_path, results):
    (results / "old.json").write_text('{"counts": 1}', encoding="utf-8")
    root = built_root(tmp_path, {"docs/p.md": cite("old.json")})
    part = closing.check_citations(root, results, set(), {})
    assert len(part.failures) == 1 and "old.json" in part.failures[0]
    assert "no record" in part.failures[0]


def test_4_the_same_file_is_not_a_failure_when_the_page_lists_it_as_written_before_records(
    tmp_path, results
):
    (results / "old.json").write_text('{"counts": 1}', encoding="utf-8")
    listed = "`results/old.json` was written before records existed.\n\n"
    root = built_root(tmp_path, {"docs/p.md": "# p\n\n" + listed})
    assert closing.check_citations(root, results, set(), {}).failures == []
    other = (
        "`results/old.json` is cited here.\n\nSomething else was written before records existed.\n"
    )
    root = built_root(tmp_path / "b", {"docs/p.md": "# p\n\n" + other})
    assert len(closing.check_citations(root, results, set(), {}).failures) == 1


def test_4_a_file_without_a_record_that_a_passing_run_record_names_counts_as_recorded(
    tmp_path, results
):
    (results / "old.json").write_text('{"counts": 1}', encoding="utf-8")
    root = built_root(tmp_path, {"docs/p.md": cite("old.json")})
    part = closing.check_citations(root, results, set(), {"old.json": "step"})
    assert part.failures == []


def test_4_names_with_a_placeholder_a_cut_off_name_and_held_back_folders_are_not_looked_for(
    tmp_path, results
):
    held = ("blind/key.json", "practice/crop.json", "budget-<section>.json", "map-*.json")
    root = built_root(tmp_path, {"docs/p.md": cite(*held, "label-draws-cycled-")})
    part = closing.check_citations(root, results, set(), {})
    assert part.failures == [] and part.count == 0


def test_4_a_cited_file_in_the_runs_folder_must_be_there(tmp_path, results):
    run_record(results, "there", "a" * 40)
    root = built_root(tmp_path, {"docs/p.md": cite("runs/there.run.json", "runs/gone.run.json")})
    part = closing.check_citations(root, results, set(), {})
    assert len(part.failures) == 1 and "gone.run.json" in part.failures[0]


def test_4_a_file_of_another_kind_is_looked_for_but_needs_no_record(tmp_path, results):
    (results / "pic.npz").write_bytes(b"x")
    root = built_root(tmp_path, {"docs/p.md": cite("pic.npz")})
    assert closing.check_citations(root, results, set(), {}).failures == []


# ---------------------------------------------------------------- 5. no scoring step can run

SCORING = (
    ("errorbudget.prediction1", "run"),
    ("errorbudget.choose", "run"),
    ("errorbudget.choose", "verdicts_run"),
    ("errorbudget.choose", "prediction_3"),
    ("errorbudget.cell", "grid"),
    ("errorbudget.cell", "score"),
    ("errorbudget.coverage", "run"),
    ("errorbudget.rarity", "run"),
    ("errorbudget.coarse_reading", "run"),
    ("errorbudget.coarse_reading", "run_retrained"),
    ("errorbudget.coarse_reading", "run_conditions"),
    ("errorbudget.budget", "run"),
)


def stand_in(name):
    def raises(*args, **kwargs):
        raise AssertionError(f"a scoring step was called: {name}")

    return raises


def built_coarsen(results: Path):
    """`coarsen-initial.json` and `coarsen-cycled.json`, small, as the recorder writes them."""
    for section in ("initial", "cycled"):
        full = {
            name: {"count": 10, "length_nm": 100.0, "area_nm2": 50.0} for name in cracks.CLASSES
        }
        step = {name: {"count": 9, "length_nm": 90.0, "area_nm2": 49.0} for name in cracks.CLASSES}
        result = {
            "pixel_nm": [45, 90],
            "full_sharpness": full,
            "classes": {
                name: {way: {"45": step[name], "90": step[name]} for way in coarse_reading.WAYS}
                for name in cracks.CLASSES
            },
        }
        recorded(results, f"coarsen-{section}", result)


def test_5_with_every_scoring_entry_point_replaced_by_a_stand_in_that_raises_the_command_ends_0(
    tmp_path, results, repo, monkeypatch, capsys
):
    folder, old, _ = repo
    built_coarsen(results)
    run_record(results, "coarsen", old, ["coarsen-initial.json", "coarsen-cycled.json"])
    from errorbudget import demo

    table = demo.recorded_table(results)
    text = "# c\n\n" + page({demo.TABLE_NAME: table}, kind="demo table")
    root = built_root(tmp_path, {"docs/commands.md": text})
    for module, name in SCORING:
        monkeypatch.setattr(f"{module}.{name}", stand_in(f"{module}.{name}"))
    if "errorbudget.train" in sys.modules:  # not imported here: it would load the whole of torch
        monkeypatch.setattr("errorbudget.train.run", stand_in("errorbudget.train.run"))
    monkeypatch.setattr(paths, "RESULTS", results)
    report = closing.run_all(results, root, folder)
    assert report.failures == [] and report.tables == 1 and report.records == 1
    monkeypatch.setattr(closing, "ROOT", root)
    monkeypatch.setattr(closing, "REPOSITORY", folder)
    assert cli.main(["closing-check"]) == 0
    assert "failures 0" in capsys.readouterr().out


def test_5_the_stand_ins_are_each_a_real_name_in_the_code(monkeypatch):
    for module, name in SCORING:
        monkeypatch.setattr(f"{module}.{name}", stand_in(name), raising=True)


def test_5_the_closing_module_does_not_import_the_training_code_or_a_model_library():
    source = Path(closing.__file__).read_text(encoding="utf-8")
    for word in ("import torch", "import timm", "errorbudget.train", "import train", "detect"):
        assert word not in source


# ---------------------------------------------------------------- 6. no results folder


def test_6_with_no_results_folder_it_says_so_and_exits_0(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "absent")
    assert cli.main(["closing-check"]) == 0
    assert capsys.readouterr().out.strip() == NO_RESULTS


def test_6_with_an_empty_results_folder_it_says_so_and_exits_0(results, monkeypatch, capsys):
    monkeypatch.setattr(paths, "RESULTS", results)
    assert cli.main(["closing-check"]) == 0
    out = capsys.readouterr().out.strip()
    assert out.startswith("empty results folder: nothing to check against")
    assert "tests that skip without data" in out


def test_6_with_no_results_folder_a_file_asked_for_with_out_is_still_not_written_into_it(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "absent")
    assert cli.main(["closing-check", "--out", str(tmp_path / "out.md")]) == 0
    assert NO_RESULTS in (tmp_path / "out.md").read_text(encoding="utf-8")
    assert not (tmp_path / "absent").exists()


# ---------------------------------------------------------------- the command


def listing(folder: Path) -> dict:
    return {
        str(p.relative_to(folder)): (p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
    }


def test_the_command_reports_each_failure_in_a_sentence_and_exits_2(
    tmp_path, results, repo, monkeypatch, capsys
):
    folder, old, _ = repo
    recorded(results, "good")
    recorded(results, "bad", exit_code=1)
    run_record(results, "step", old, ["good.json"])
    root = built_root(tmp_path, {"docs/p.md": cite("gone.json")})
    monkeypatch.setattr(paths, "RESULTS", results)
    monkeypatch.setattr(closing, "ROOT", root)
    monkeypatch.setattr(closing, "REPOSITORY", folder)
    before = listing(results)
    assert cli.main(["closing-check"]) == 2
    shown = capsys.readouterr().out
    lines = shown.splitlines()
    assert lines[-1].startswith("files checked 2, records checked 1, tables rebuilt 0, failures 2")
    assert any("bad.json" in line and "exit code 1" in line for line in lines)
    assert any("gone.json" in line and "is not there" in line for line in lines)
    assert listing(results) == before  # nothing was written into the results folder


def test_the_command_writes_the_same_as_markdown_with_out_and_refuses_a_file_inside_results(
    tmp_path, results, repo, monkeypatch, capsys
):
    folder, old, _ = repo
    recorded(results, "good")
    root = built_root(tmp_path, {"docs/p.md": "# nothing\n"})
    monkeypatch.setattr(paths, "RESULTS", results)
    monkeypatch.setattr(closing, "ROOT", root)
    monkeypatch.setattr(closing, "REPOSITORY", folder)
    out = tmp_path / "elsewhere" / "closing.md"
    assert cli.main(["closing-check", "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    written = out.read_text(encoding="utf-8")
    assert written.startswith("# Closing check") and "failures 0" in written
    assert "files checked 1" in written and "files checked 1" in printed
    before = listing(results)
    for inside in (results / "c.md", results / "runs" / ".." / "c.md"):
        assert cli.main(["closing-check", "--out", str(inside)]) == 1
    assert listing(results) == before and "inside the results folder" in capsys.readouterr().err


def test_an_error_in_the_check_itself_exits_1_not_2(tmp_path, results, monkeypatch, capsys):
    recorded(results, "good")
    monkeypatch.setattr(paths, "RESULTS", results)

    def broken(*args, **kwargs):
        raise RuntimeError("it broke")

    monkeypatch.setattr(closing, "run_all", broken)
    assert cli.main(["closing-check"]) == 1
    assert "it broke" in capsys.readouterr().err


def test_the_command_is_in_the_list_of_commands_and_the_table_of_run_record_fields_is_there():
    commands = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    assert "errorbudget closing-check" in commands
    checks = (ROOT / "docs" / "checks.md").read_text(encoding="utf-8")
    rows = [line.split("|")[1:-1] for line in checks.splitlines() if line.startswith("| `")]
    fields = {cells[0].strip(" `"): cells for cells in rows if len(cells) == 4}
    read = {name for name, cells in fields.items() if cells[3].strip() == "yes"}
    assert read == set(closing.RUN_RECORD_FIELDS)
    assert any(line.startswith("| `errorbudget closing-check` (") for line in checks.splitlines())


def test_the_closing_module_takes_no_results_folder_at_import_time():
    source = Path(closing.__file__).read_text(encoding="utf-8")
    head = source.split("\ndef ", 1)[0]
    assert "paths.RESULTS" not in head
