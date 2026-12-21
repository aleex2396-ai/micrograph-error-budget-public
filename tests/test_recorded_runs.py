"""Detection and the classifier test write their results through the recorder.

`errorbudget detect <section>` and `errorbudget realism <section>...` write `detect-<section>.json`
and `realism-<section>.json` as a record: the commit, whether the tree had uncommitted changes, the
command, the start, the end, the exit code and the hash of the result, which is the report as it
was before. An earlier file of the name is set aside, never replaced. A failed run leaves a record
with exit code 1 and no result.

No test loads trained weights, uses the graphics card or reads a real image: the network, the
classifier and the data are stand-ins, and every file lies under pytest's temporary folder. The
two stand-in worlds are those of `test_results_guard`. The model files and the training are in
`test_retrained`, the reading of a model's description there too.
"""

import json
import os

import numpy as np
import pytest

from errorbudget import cli, paths
from errorbudget.record import output_hash

pytest.importorskip("torch")
pytest.importorskip("timm")

from errorbudget import detect, realism  # noqa: E402  (need torch)

FIELDS = {
    "commit",
    "uncommitted_changes",
    "command",
    "start",
    "end",
    "set_aside",
    "exit_code",
    "output_sha256",
    "result",
}
OLD_TEXT = '{\n  "section": "initial",\n  "seed": 1,\n  "rates": {"before": "records"}\n}'


def read(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def assert_whole_record(found: dict, command: str) -> None:
    """Every field the recorder writes, a finished run, and a hash that is the result's."""
    assert set(found) >= FIELDS
    assert found["command"] == command
    assert found["exit_code"] == 0 and "error" not in found
    assert found["output_sha256"] == output_hash(found["result"])
    assert found["start"] <= found["end"] and found["start"].count("T") == 1
    assert found["set_aside"] is None
    assert isinstance(found["uncommitted_changes"], bool | type(None))


# ---------------------------------------------------------------- detection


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


class NoWeights(StandInTorch):
    @staticmethod
    def load(path, device):
        raise FileNotFoundError(f"no weights at {path}")


@pytest.fixture
def detecting(monkeypatch, tmp_path):
    """`detect.run` on a section with no crack, the network and the card replaced."""
    results = tmp_path / "results"
    results.mkdir()
    monkeypatch.setattr(paths, "RESULTS", results)
    monkeypatch.setattr(detect, "UNet", StandInNet)
    monkeypatch.setattr(detect, "torch", StandInTorch)
    monkeypatch.setattr(detect, "traces", lambda section: ([], None))
    monkeypatch.setattr(detect, "match_look", lambda found, look: look)
    monkeypatch.setattr(detect, "particle_level", lambda section: 100.0)
    return results


def test_detection_writes_a_record_with_every_field_and_the_report_as_its_result(detecting):
    report = detect.run("initial", seed=3)
    assert [p.name for p in detecting.iterdir()] == ["detect-initial.json"]
    found = read(detecting / "detect-initial.json")
    assert_whole_record(found, "errorbudget detect initial")
    assert found["result"] == report == {"section": "initial", "seed": 3, "rates": {}}


def test_the_detect_command_records_the_command_it_was_given(detecting, capsys):
    assert cli.main(["detect", "cycled"]) == 0
    assert_whole_record(read(detecting / "detect-cycled.json"), "errorbudget detect cycled")
    assert '"section": "cycled"' in capsys.readouterr().out


def test_a_detection_run_that_fails_leaves_exit_code_1_and_no_result(detecting, monkeypatch):
    monkeypatch.setattr(detect, "torch", NoWeights)
    with pytest.raises(FileNotFoundError, match="no weights"):
        detect.run("initial")
    found = read(detecting / "detect-initial.json")
    assert set(found) >= FIELDS
    assert found["exit_code"] == 1 and found["result"] is None
    assert found["error"].startswith("FileNotFoundError")
    assert found["output_sha256"] == output_hash(None)


def test_an_earlier_detection_file_is_set_aside_not_replaced(detecting):
    (detecting / "detect-initial.json").write_text(OLD_TEXT, encoding="utf-8")
    detect.run("initial")
    found = read(detecting / "detect-initial.json")
    kept = found["set_aside"]
    assert kept and kept != "detect-initial.json" and kept.startswith("detect-initial.")
    assert (detecting / kept).read_text(encoding="utf-8") == OLD_TEXT
    assert found["exit_code"] == 0 and found["result"]["seed"] == 0


# ---------------------------------------------------------------- the classifier test


def realism_sets() -> dict[str, dict]:
    kinds = np.array(["open", "hairline"] * 20)
    return {
        name: {
            "x": np.arange(40 * 6 * 6, dtype=np.float32).reshape(40, 6, 6),
            "kind": kinds,
            "gap": np.arange(40, dtype=float),
        }
        for name in ("real", "real_small", "copied", "new", "no_blur")
    }


@pytest.fixture
def classifying(monkeypatch, tmp_path):
    """`realism.run` with the data and the classifier replaced; the folder does not exist yet."""
    results = tmp_path / "results"
    monkeypatch.setattr(paths, "RESULTS", results)
    sets = realism_sets()
    monkeypatch.setattr(realism, "collect", lambda section, seed=0: (sets, {"runs": 7}))
    monkeypatch.setattr(realism, "classify", lambda real, drawn: np.arange(80, dtype=float) % 7)
    return results


PINNED_REALISM_RESULT_HASH = "64f293ee3937d5ebf3e5b3f9235fc24f54476a4dede3fce92cb7502f66b92d28"


def test_the_classifier_test_gives_the_figures_it_gave_before(classifying):
    """Pinned: the hash of what `realism.run` reports on built data and a stand-in classifier,
    computed before the change on the unchanged `run`; the record holds the same figures."""
    report = realism.run(["initial"])
    assert output_hash(report["initial"]) == PINNED_REALISM_RESULT_HASH
    found = read(classifying / "realism-initial.json")
    assert found["result"] == report["initial"]
    assert found["output_sha256"] == PINNED_REALISM_RESULT_HASH


def test_the_classifier_test_writes_a_record_for_each_section_and_keeps_its_squares(classifying):
    report = realism.run(["initial", "cycled"])
    assert sorted(p.name for p in classifying.iterdir()) == [
        "realism-cycled.json",
        "realism-cycled.npz",
        "realism-initial.json",
        "realism-initial.npz",
    ]
    for section in ("initial", "cycled"):
        found = read(classifying / f"realism-{section}.json")
        assert_whole_record(found, "errorbudget realism initial cycled")
        assert found["result"] == report[section]
        assert found["result"]["runs"] == 7 and set(found["result"]["told_apart"]) == {
            "no_blur",
            "copied",
            "new",
        }
    with np.load(classifying / "realism-initial.npz") as kept:
        assert len(kept.files) == 15


def test_a_classifier_run_that_fails_leaves_exit_code_1_and_no_result(classifying, monkeypatch):
    def collect(section, seed=0):
        if section == "cycled":
            raise RuntimeError("the images are not there")
        return realism_sets(), {"runs": 7}

    monkeypatch.setattr(realism, "collect", collect)
    with pytest.raises(RuntimeError, match="not there"):
        realism.run(["initial", "cycled"])
    assert read(classifying / "realism-initial.json")["exit_code"] == 0
    failed = read(classifying / "realism-cycled.json")
    assert set(failed) >= FIELDS
    assert failed["exit_code"] == 1 and failed["result"] is None
    assert failed["error"] == "RuntimeError: the images are not there"
    assert not (classifying / "realism-cycled.npz").exists()


def test_the_classifier_command_records_the_command_it_was_given(classifying, capsys):
    assert cli.main(["realism", "stored"]) == 0
    assert_whole_record(read(classifying / "realism-stored.json"), "errorbudget realism stored")


def test_an_earlier_classifier_file_and_its_squares_are_set_aside_not_replaced(classifying):
    classifying.mkdir()
    (classifying / "realism-initial.json").write_text(OLD_TEXT, encoding="utf-8")
    (classifying / "realism-initial.npz").write_bytes(b"the squares of the first run")
    earlier = (classifying / "realism-initial.npz").stat().st_mtime - 3600
    os.utime(
        classifying / "realism-initial.npz", (earlier, earlier)
    )  # a stamp from it would differ
    realism.run(["initial"])
    found = read(classifying / "realism-initial.json")
    kept = found["set_aside"]
    assert (classifying / kept).read_text(encoding="utf-8") == OLD_TEXT
    squares = [p for p in classifying.glob("realism-initial.*.npz")]
    assert len(squares) == 1
    assert squares[0].read_bytes() == b"the squares of the first run"
    assert squares[0].name.split(".")[1] == kept.split(".")[1]  # the same time stamp as its record
    with np.load(classifying / "realism-initial.npz") as new:
        assert "new_x" in new.files  # the file at the name is the new run's


def test_squares_that_appear_while_a_run_works_are_kept_not_replaced(classifying, monkeypatch):
    sets = realism_sets()

    def collect(section, seed=0):
        (classifying / "realism-initial.npz").write_bytes(b"another run's squares")
        return sets, {"runs": 7}

    monkeypatch.setattr(realism, "collect", collect)
    realism.run(["initial"])
    [kept] = list(classifying.glob("realism-initial.*.npz"))
    assert kept.read_bytes() == b"another run's squares"
    with np.load(classifying / "realism-initial.npz") as new:
        assert "new_x" in new.files  # the file at the name is this run's
    assert not list(classifying.glob("*.partial"))


def test_a_classifier_run_with_no_earlier_squares_sets_nothing_aside(classifying):
    realism.run(["initial"])
    assert read(classifying / "realism-initial.json")["set_aside"] is None
    assert sorted(p.name for p in classifying.iterdir()) == [
        "realism-initial.json",
        "realism-initial.npz",
    ]
