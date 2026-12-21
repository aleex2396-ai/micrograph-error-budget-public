"""The results file: every field is there, the hash follows the result, a failure is recorded."""

import hashlib
import json
import multiprocessing
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

import pytest

from errorbudget import record
from errorbudget.record import recorded

FIELDS = {
    "commit",
    "uncommitted_changes",
    "command",
    "start",
    "end",
    "exit_code",
    "output_sha256",
    "result",
}


def read(folder, name):
    return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))


def test_every_field_is_written(tmp_path):
    recorded("demo", ["errorbudget", "demo", "x"], lambda: {"a": 1}, results=tmp_path)
    found = read(tmp_path, "demo")
    assert set(found) >= FIELDS
    assert found["command"] == "errorbudget demo x"
    assert found["exit_code"] == 0
    assert found["result"] == {"a": 1}
    assert found["uncommitted_changes"] in (True, False, None)


def test_start_and_end_are_clock_times_with_an_offset_in_order(tmp_path):
    recorded("demo", ["x"], lambda: {}, results=tmp_path)
    found = read(tmp_path, "demo")
    pattern = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?[+-]\d{2}:\d{2}"
    assert re.fullmatch(pattern, found["start"])
    assert re.fullmatch(pattern, found["end"])
    assert datetime.fromisoformat(found["start"]) <= datetime.fromisoformat(found["end"])
    assert datetime.fromisoformat(found["start"]).utcoffset() is not None


def test_the_hash_is_of_the_result_and_follows_it(tmp_path):
    def sha(result):
        text = json.dumps(result, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    recorded("one", ["x"], lambda: {"b": [1, 2], "a": 1.5}, results=tmp_path)
    recorded("two", ["x"], lambda: {"b": [1, 3], "a": 1.5}, results=tmp_path)
    one, two = read(tmp_path, "one"), read(tmp_path, "two")
    assert one["output_sha256"] == sha({"a": 1.5, "b": [1, 2]})
    assert two["output_sha256"] == sha({"a": 1.5, "b": [1, 3]})
    assert one["output_sha256"] != two["output_sha256"]


def test_a_failed_run_leaves_a_file_with_exit_code_one_and_raises_again(tmp_path):
    def work():
        raise RuntimeError("out of memory")

    with pytest.raises(RuntimeError, match="out of memory"):
        recorded("broken", ["x"], work, results=tmp_path)
    found = read(tmp_path, "broken")
    assert found["exit_code"] == 1
    assert found["result"] is None
    assert "out of memory" in found["error"]
    assert set(found) >= FIELDS


def test_the_commit_is_forty_hex_characters_or_unknown(tmp_path):
    recorded("demo", ["x"], lambda: {}, results=tmp_path)
    commit = read(tmp_path, "demo")["commit"]
    assert commit == "unknown" or re.fullmatch(r"[0-9a-f]{40}", commit)


def set_aside_names(folder, name="demo"):
    return sorted(p.name for p in folder.glob(f"{name}.*.json"))


def earlier_file(folder, name="demo", **fields):
    """A results file as an earlier run left it, with the given fields and nothing else."""
    path = folder / f"{name}.json"
    path.write_text(json.dumps({"command": "earlier", **fields}, indent=2) + "\n", "utf-8")
    return path.read_bytes()


def test_a_repeated_run_keeps_the_earlier_file_byte_for_byte_and_names_it(tmp_path):
    first = recorded("demo", ["x"], lambda: {"n": 1}, results=tmp_path)
    kept = (tmp_path / "demo.json").read_bytes()
    assert first["set_aside"] is None
    assert set_aside_names(tmp_path) == []
    second = recorded("demo", ["x"], lambda: {"n": 2}, results=tmp_path)
    (name,) = set_aside_names(tmp_path)
    assert (tmp_path / name).read_bytes() == kept
    assert second["set_aside"] == name
    assert read(tmp_path, "demo")["set_aside"] == name
    assert read(tmp_path, "demo")["result"] == {"n": 2}
    assert json.loads(kept)["result"] == {"n": 1}


def test_the_new_name_carries_the_earlier_files_end_time(tmp_path):
    earlier_file(tmp_path, start="2026-01-01T11:00:00+00:00", end="2026-01-01T12:34:56+00:00")
    recorded("demo", ["x"], lambda: {}, results=tmp_path)
    assert set_aside_names(tmp_path) == ["demo.20260101T123456+0000.json"]


def test_a_file_that_never_ended_is_named_by_its_start_time(tmp_path):
    earlier_file(tmp_path, start="2026-02-03T04:05:06+08:00")
    recorded("demo", ["x"], lambda: {}, results=tmp_path)
    assert set_aside_names(tmp_path) == ["demo.20260203T040506+0800.json"]


def test_a_file_with_no_times_is_still_kept(tmp_path):
    (tmp_path / "demo.json").write_bytes(b"not json at all")
    recorded("demo", ["x"], lambda: {}, results=tmp_path)
    (name,) = set_aside_names(tmp_path)
    assert (tmp_path / name).read_bytes() == b"not json at all"


def test_repeats_in_the_same_second_do_not_collide_and_nothing_is_deleted(tmp_path):
    same = {"end": "2026-01-01T12:00:00+00:00"}
    kept = []
    for n in range(3):
        kept.append(earlier_file(tmp_path, result=n, **same))
        recorded("demo", ["x"], lambda: {}, results=tmp_path)
    names = set_aside_names(tmp_path)
    assert len(names) == len(set(names)) == 3
    assert sorted((tmp_path / n).read_bytes() for n in names) == sorted(kept)
    assert len(list(tmp_path.iterdir())) == 4  # the three kept and the newest record


def test_a_failed_repeat_leaves_the_finished_record_readable_under_its_new_name(tmp_path):
    recorded("demo", ["x"], lambda: {"n": 1}, results=tmp_path)
    finished = (tmp_path / "demo.json").read_bytes()

    def work():
        raise RuntimeError("out of memory")

    with pytest.raises(RuntimeError, match="out of memory"):
        recorded("demo", ["x"], work, results=tmp_path)
    (name,) = set_aside_names(tmp_path)
    assert (tmp_path / name).read_bytes() == finished
    kept = json.loads((tmp_path / name).read_text("utf-8"))
    assert kept["exit_code"] == 0 and kept["result"] == {"n": 1}
    now = read(tmp_path, "demo")
    assert now["exit_code"] == 1 and now["result"] is None and now["set_aside"] == name


def test_another_names_files_are_left_alone(tmp_path):
    recorded("other", ["x"], lambda: {}, results=tmp_path)
    before = (tmp_path / "other.json").read_bytes()
    recorded("demo", ["x"], lambda: {}, results=tmp_path)
    recorded("demo", ["x"], lambda: {}, results=tmp_path)
    assert (tmp_path / "other.json").read_bytes() == before
    assert set_aside_names(tmp_path, "other") == []


def test_two_overlapping_runs_of_one_name_both_keep_their_result(tmp_path):
    """The second run starts and ends while the first is still running, so neither saw a file at
    its start; the one that ends later must not replace the finished result of the other."""
    inner = {}

    def outer_work():
        inner["record"] = recorded("demo", ["inner"], lambda: {"who": "inner"}, results=tmp_path)
        inner["bytes"] = (tmp_path / "demo.json").read_bytes()
        return {"who": "outer"}

    outer = recorded("demo", ["outer"], outer_work, results=tmp_path)
    assert inner["record"]["set_aside"] is None and "set_aside_at_end" not in inner["record"]
    (name,) = set_aside_names(tmp_path)
    assert (tmp_path / name).read_bytes() == inner["bytes"]
    assert json.loads(inner["bytes"])["result"] == {"who": "inner"}
    assert read(tmp_path, "demo")["result"] == {"who": "outer"}
    assert outer["set_aside"] is None
    assert outer["set_aside_at_end"] == [name]
    assert read(tmp_path, "demo")["set_aside_at_end"] == [name]


def test_a_file_that_appears_between_the_second_look_and_the_write_is_kept(tmp_path, monkeypatch):
    """The second look finds nothing; a file appears right after it. The write must not replace
    it: it is set aside and named, and the write is tried again."""
    real, calls = record._set_aside, []

    def looking(path):
        calls.append(path)
        found = real(path)
        if len(calls) == 2:  # the look just before the final write
            path.write_bytes(b"appeared after the look")
        return found

    monkeypatch.setattr(record, "_set_aside", looking)
    made = recorded("demo", ["x"], lambda: {"n": 1}, results=tmp_path)
    (name,) = set_aside_names(tmp_path)
    assert (tmp_path / name).read_bytes() == b"appeared after the look"
    assert made["set_aside_at_end"] == [name]
    assert read(tmp_path, "demo")["result"] == {"n": 1}


def test_a_run_that_overlaps_nothing_writes_the_fields_it_always_wrote(tmp_path):
    first = recorded("demo", ["x"], lambda: {"n": 1}, results=tmp_path)
    assert set(first) == FIELDS | {"set_aside"} and first["set_aside"] is None
    kept = (tmp_path / "demo.json").read_bytes()
    second = recorded("demo", ["x"], lambda: {"n": 2}, results=tmp_path)
    (name,) = set_aside_names(tmp_path)
    assert set(second) == FIELDS | {"set_aside"}
    assert second["set_aside"] == name  # the file found at the start, as before
    assert (tmp_path / name).read_bytes() == kept
    assert set(read(tmp_path, "demo")) == set(second)


def git_head(folder, **env):
    """What Git itself says HEAD is for a folder, or None where Git finds no checkout."""
    try:
        done = subprocess.run(
            ["git", "-C", str(folder), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def test_the_commit_is_what_git_says_head_is_where_there_is_a_checkout(tmp_path):
    head = git_head(Path(record.__file__).resolve().parent)
    recorded("demo", ["x"], lambda: {}, results=tmp_path)
    found = read(tmp_path, "demo")["commit"]
    if head is None:  # Git finds no checkout here: nothing can be named
        assert found == "unknown"
    else:
        assert re.fullmatch(r"[0-9a-f]{40}", head)
        assert found == head


def test_the_commit_is_unknown_where_git_finds_no_checkout(tmp_path, monkeypatch):
    here = tmp_path / "source"
    here.mkdir()
    monkeypatch.setattr(record, "__file__", str(here / "record.py"))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "no-such-git-folder"))
    assert git_head(here) is None  # Git itself finds nothing from this folder
    recorded("demo", ["x"], lambda: {}, results=tmp_path)
    assert read(tmp_path, "demo")["commit"] == "unknown"


def _end_at(folder: str, who: int, deadline: float) -> None:
    """One run in its own process: it waits until `deadline`, so that all end at once."""
    record._commit = lambda: "a" * 40
    record._uncommitted = lambda: False

    def work():
        while time.time() < deadline:
            time.sleep(0.001)
        return {"who": who, "pad": list(range(200000))}  # a few milliseconds to write

    recorded("demo", [str(who)], work, results=Path(folder))


def test_runs_of_one_name_in_their_own_processes_that_end_at_once_all_keep_their_result(tmp_path):
    # On Windows a file still being written by one process cannot be moved by another; before the
    # retry, one of two such runs raised and its result was lost in every trial.
    runs = 3
    deadline = time.time() + 6.0
    context = multiprocessing.get_context("spawn")
    started = [
        context.Process(target=_end_at, args=(str(tmp_path), who, deadline)) for who in range(runs)
    ]
    for process in started:
        process.start()
    for process in started:
        process.join(60)
    assert [process.exitcode for process in started] == [0] * runs
    found = sorted(
        json.loads(p.read_text(encoding="utf-8"))["result"]["who"] for p in tmp_path.iterdir()
    )
    assert found == list(range(runs))


def test_a_folder_that_refuses_every_write_raises_and_does_not_retry_forever(tmp_path, monkeypatch):
    monkeypatch.setattr(record, "TRIES", 3)
    monkeypatch.setattr(record, "PAUSE_SECONDS", 0.0)
    calls = []
    real_open = open

    def refuse(path, mode="r", *args, **kwargs):
        if "x" in mode:
            calls.append(path)
            raise PermissionError("refused")
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr("builtins.open", refuse)
    with pytest.raises(PermissionError):
        recorded("demo", ["demo"], lambda: {"x": 1}, results=tmp_path)
    assert len(calls) == 3


def test_a_set_aside_at_the_start_that_meets_another_run_is_tried_again(tmp_path, monkeypatch):
    monkeypatch.setattr(record, "PAUSE_SECONDS", 0.0)
    (tmp_path / "demo.json").write_text('{"start": "2026-12-20T10:00:00+08:00"}', encoding="utf-8")
    real, failed = record._set_aside, []

    def busy_once(path):
        if not failed:
            failed.append(path)
            raise PermissionError("still being written by another run")
        return real(path)

    monkeypatch.setattr(record, "_set_aside", busy_once)
    made = recorded("demo", ["demo"], lambda: {"x": 1}, results=tmp_path)
    assert failed and made["set_aside"] == "demo.20261220T100000+0800.json"
    assert (tmp_path / made["set_aside"]).exists()


def test_a_set_aside_name_taken_between_the_look_and_the_move_is_never_replaced(
    tmp_path, monkeypatch
):
    # Another run sets aside its file under the same name after this run looked and found it free:
    # the look is made stale here. On Linux a plain move replaced that file.
    old = tmp_path / "demo.json"
    old.write_text(json.dumps({"start": "2026-12-20T05:00:00+08:00"}), encoding="utf-8")
    taken = tmp_path / f"demo.{record._stamp(old)}.json"
    taken.write_text("another run's result", encoding="utf-8")
    real = Path.exists
    monkeypatch.setattr(Path, "exists", lambda self: self.name == "demo.json" and real(self))
    monkeypatch.setattr(record, "TRIES", 2)
    kept = record._set_aside_when_free(old)
    monkeypatch.undo()
    assert taken.read_text(encoding="utf-8") == "another run's result"
    assert kept == f"demo.{record._stamp(tmp_path / kept)}-2.json"
    assert json.loads((tmp_path / kept).read_text(encoding="utf-8"))["start"].startswith("2026")
    assert not old.exists()


def test_a_set_aside_that_fails_leaves_no_reserved_name_behind(tmp_path, monkeypatch):
    old = tmp_path / "demo.json"
    old.write_text(json.dumps({"start": "2026-12-20T05:00:00+08:00"}), encoding="utf-8")

    def refused(source, target):
        raise PermissionError("the file is still open in another process")

    monkeypatch.setattr(record.os, "replace", refused)
    with pytest.raises(PermissionError):
        record._set_aside(old)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["demo.json"]


def test_a_file_beside_a_record_is_placed_with_the_hash_of_what_this_run_wrote(tmp_path):
    final, seen = tmp_path / "weights.pt", []

    def write(partial):
        seen.append(partial.name)
        partial.write_bytes(b"this run's weights")

    digest = record.write_and_place(final, write, lambda: None)
    assert final.read_bytes() == b"this run's weights"
    assert digest == hashlib.sha256(b"this run's weights").hexdigest()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["weights.pt"]  # no partial left
    final.unlink()
    record.write_and_place(final, write, lambda: None)
    assert seen[0] != seen[1]  # each run of one name has a partial name of its own
    assert str(os.getpid()) in seen[0]


def test_the_hash_is_of_what_this_run_wrote_even_if_the_name_changes_hands_at_once(
    tmp_path, monkeypatch
):
    final, real = tmp_path / "weights.pt", os.link

    def link_then_another_run_places_its_own(source, target):
        real(source, target)
        (tmp_path / "theirs").write_bytes(b"another run's weights")
        os.replace(tmp_path / "theirs", target)

    monkeypatch.setattr(record.os, "link", link_then_another_run_places_its_own)
    digest = record.write_and_place(final, lambda p: p.write_bytes(b"this run's"), lambda: None)
    assert digest == hashlib.sha256(b"this run's").hexdigest()


def test_a_file_that_takes_the_name_while_placing_is_set_aside_and_placing_is_tried_again(
    tmp_path, monkeypatch
):
    final, asides, real = tmp_path / "squares.npz", [], os.link

    def link_after_another(source, target):
        if not asides[1:]:  # first try: another run's file takes the name just now
            Path(target).write_bytes(b"another run's squares")
        return real(source, target)

    def set_aside():
        asides.append(1)
        if final.exists():
            final.rename(tmp_path / "squares.kept.npz")

    monkeypatch.setattr(record.os, "link", link_after_another)
    record.write_and_place(final, lambda p: p.write_bytes(b"this run's squares"), set_aside)
    assert len(asides) == 2
    assert (tmp_path / "squares.kept.npz").read_bytes() == b"another run's squares"
    assert final.read_bytes() == b"this run's squares"


def test_a_write_or_a_placing_that_fails_leaves_no_partial_file(tmp_path, monkeypatch):
    def broken(partial):
        partial.write_bytes(b"half")
        raise MemoryError("the card ran out of memory")

    with pytest.raises(MemoryError):
        record.write_and_place(tmp_path / "weights.pt", broken, lambda: None)
    assert list(tmp_path.iterdir()) == []
    monkeypatch.setattr(record, "TRIES", 2)
    monkeypatch.setattr(record, "PAUSE_SECONDS", 0)
    (tmp_path / "weights.pt").write_bytes(b"held by another run")
    with pytest.raises(FileExistsError):
        record.write_and_place(tmp_path / "weights.pt", lambda p: p.write_bytes(b"x"), lambda: None)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["weights.pt"]
    assert (tmp_path / "weights.pt").read_bytes() == b"held by another run"
