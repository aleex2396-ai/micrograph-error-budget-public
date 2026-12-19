"""The results file: every field is there, the hash follows the result, a failure is recorded."""

import hashlib
import json
import re
from datetime import datetime

import pytest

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
