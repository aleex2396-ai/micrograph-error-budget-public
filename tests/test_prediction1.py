"""Known answers for the pooling and the pass test of Prediction 1.

Every count file here is built by hand in pytest's temporary folder, in the shape `errorbudget
coverage` writes (one test makes a real one and compares the shape). No test opens a file of the
project's results folder: an automatic fixture makes any attempt to read one fail the test. Nothing
is scored; the figures are made up so that each can be worked out in the comment beside it.
"""

import copy
import json
import math
import time
from pathlib import Path

import pytest

from errorbudget import cli, coverage, paths, prediction1, rarity
from errorbudget.record import output_hash, recorded

REAL_RESULTS = Path(paths.RESULTS).resolve()  # as the package has it, before any test redirects it

SECTIONS = ("initial", "cycled")
SHARES = (0.0005, 0.0025, 0.01)
SEEDS = (1, 2)
RULE = {"method": "log-t", "k": 0, "crops": 10, "cuts_at": [0.7, 0.9], "allocation": "neyman"}


# ---- no test opens a real results file, and the time all of them take --------------------------


@pytest.fixture(autouse=True)
def no_real_results_file(monkeypatch):
    """Reading anything inside the project's results folder fails the test."""
    real_open, real_read_bytes, real_read_text = open, Path.read_bytes, Path.read_text

    def inside(file) -> bool:
        try:
            return Path(file).resolve().is_relative_to(REAL_RESULTS)
        except (OSError, TypeError, ValueError):
            return False

    def guarded(function):
        def wrapper(first, *args, **kwargs):
            if inside(first):
                raise AssertionError(f"a test opened a file of the real results folder: {first}")
            return function(first, *args, **kwargs)

        return wrapper

    monkeypatch.setattr("builtins.open", guarded(real_open))
    monkeypatch.setattr(Path, "read_bytes", guarded(real_read_bytes))
    monkeypatch.setattr(Path, "read_text", guarded(real_read_text))


STARTED = []  # the test thread's own processor time at the start of this file's tests


@pytest.fixture(autouse=True, scope="module")
def clock():
    STARTED.append(time.thread_time())
    yield


# ---- built count files ---------------------------------------------------------------------------


def half(holds, repeats=2000, no_range=0, unbounded=0, median=0.5, k=0.0):
    """One half (corrected or uncorrected) of a count, in the fields `coverage` writes."""
    share = holds / repeats
    return {
        "k": k,
        "repeats": repeats,
        "holds": holds,
        "share_holding": share,
        "monte_carlo_error": math.sqrt(share * (1 - share) / repeats),
        "no_range": no_range,
        "share_no_range": no_range / repeats,
        "unbounded": unbounded,
        "share_unbounded": unbounded / repeats,
        "width_ratio": {"repeats": repeats - no_range, "median": median, "p90": 2 * median},
        "no_range_reasons": {"no spread among the labelled crops": no_range} if no_range else {},
    }


def population_name(section, share, seed) -> str:
    return rarity.name_of(section, share, seed) + ".json"


def count_result(section, share, seed, corrected, uncorrected, **settings):
    """The `result` of a coverage file; `settings` overrides one of the scoring settings or a field
    of the result by its name (`method`, `k`, `crops`, `cuts_at`, `allocation`, `repeats`,
    `coverage_seed`, `population_sha256`)."""
    rule = {**RULE, **{k: v for k, v in settings.items() if k in RULE}}
    repeats = settings.get("repeats", corrected["repeats"])
    return {
        "source": {
            "file": population_name(section, share, seed),
            "sha256": settings.get("population_sha256", f"{section}-{share}-{seed}".ljust(64, "0")),
            "kind": "draw-map results file",
            "coating": None,
            "crops": 3000,
        },
        "units": "pixels: built",
        "crops_per_repeat": rule["crops"],
        "rule": {
            "cuts_at": rule["cuts_at"],
            "allocation": rule["allocation"],
            "cuts": [1.0, 2.0, 3.0],
            "how": "built",
            "groups": [{"group": "group/0", "crops_in_frame": 3000, "drawn": rule["crops"]}],
        },
        "uncorrected_how": "built",
        "method": rule["method"],
        "k": rule["k"],
        "repeats": repeats,
        "seed": settings.get("coverage_seed", 1),
        "bootstrap_draws": None,
        "true_total": 1000.0,
        "model_total": 700.0,
        "corrected": {**corrected, "repeats": repeats},
        "uncorrected": {**uncorrected, "repeats": repeats},
    }


def write_count(folder: Path, result: dict, *, exit_code=0, hashed=True, name=None) -> Path:
    """A coverage file as `record.recorded` writes it, named as `coverage.name_of` names it."""
    rule = {
        "method": result["method"],
        "k": result["k"],
        "crops": result["crops_per_repeat"],
        "seed": result["seed"],
        "cuts_at": result["rule"]["cuts_at"],
        "allocation": result["rule"]["allocation"],
    }
    path = folder / ((name or coverage.name_of(result["source"]["file"], **rule)) + ".json")
    folder.mkdir(parents=True, exist_ok=True)
    record = {
        "commit": "0" * 40,
        "uncommitted_changes": False,
        "command": "errorbudget coverage built",
        "start": "2026-12-20T10:00:00+08:00",
        "set_aside": None,
        "end": "2026-12-20T10:01:00+08:00",
        "exit_code": exit_code,
        "output_sha256": output_hash(None if exit_code else result),
        "result": None if exit_code else result,
    }
    if not hashed:
        record["output_sha256"] = "f" * 64
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path


def scoring_name(section, share, seed) -> str:
    """The name `coverage` gives the count of a scoring population."""
    return coverage.name_of(
        population_name(section, share, seed), "log-t", 0, 10, 1, [0.7, 0.9], "neyman"
    )


def twelve(folder: Path, corrected=1900, uncorrected=1000, change=None) -> list[Path]:
    """The twelve scoring counts. `corrected` and `uncorrected` are repeats holding the truth out
    of 2,000 in each file (a number, or a function of section, share and seed); `change` may alter
    the result of one file: `change(section, share, seed, result)` returns the result to write."""
    made = []
    for section in SECTIONS:
        for share in SHARES:
            for seed in SEEDS:
                args = (section, share, seed)
                c = corrected(*args) if callable(corrected) else corrected
                u = uncorrected(*args) if callable(uncorrected) else uncorrected
                result = count_result(*args, half(c), half(u))
                if change is not None:
                    result = change(*args, result)
                made.append(write_count(folder, result, name=scoring_name(*args)))
    return made


def only(section, share, seed):
    """A `change` that touches one file."""

    def decorate(function):
        def change(s, sh, se, result):
            return function(result) if (s, sh, se) == (section, share, seed) else result

        return change

    return decorate


# ---- 1. pool -------------------------------------------------------------------------------------


def test_1_pooling_1900_of_2000_and_1700_of_2000_gives_0_9_from_the_sums():
    a = count_result("initial", 0.01, 1, half(1900), half(100))
    b = count_result("cycled", 0.01, 2, half(1700), half(300))
    pooled = prediction1.pool([a, b])
    assert pooled["files"] == 2
    corrected = pooled["corrected"]
    assert corrected["repeats"] == 4000 and corrected["holds"] == 3600
    assert corrected["share_holding"] == pytest.approx(0.9)
    assert pooled["uncorrected"]["holds"] == 400
    assert pooled["uncorrected"]["share_holding"] == pytest.approx(0.1)


def test_1_the_pooled_share_is_the_sum_of_holds_over_the_sum_of_repeats_never_a_mean_of_shares():
    # 1,000 of 1,000 (share 1) and 100 of 2,000 (share 0.05): the sums give 1,100 of 3,000; the
    # mean of the two shares would give 0.525, and of the two rounded ones 0.53.
    a = count_result("initial", 0.01, 1, half(1000, repeats=1000), half(0, repeats=1000))
    b = count_result("initial", 0.01, 2, half(100), half(0))
    pooled = prediction1.pool([a, b])
    assert pooled["corrected"]["repeats"] == 3000 and pooled["corrected"]["holds"] == 1100
    assert pooled["corrected"]["share_holding"] == 1100 / 3000
    assert pooled["corrected"]["share_holding"] != pytest.approx(0.525)


def test_1_no_range_and_unbounded_repeats_add_up_and_are_carried_apart():
    a = count_result("initial", 0.0005, 1, half(1800, no_range=60, unbounded=25), half(500))
    b = count_result(
        "cycled", 0.0005, 2, half(1900, no_range=20, unbounded=5), half(600, unbounded=7)
    )
    pooled = prediction1.pool([a, b])
    corrected, uncorrected = pooled["corrected"], pooled["uncorrected"]
    assert corrected["no_range"] == 80 and corrected["share_no_range"] == 80 / 4000
    assert corrected["unbounded"] == 30 and corrected["share_unbounded"] == 30 / 4000
    assert corrected["holds"] == 3700  # no range is already not holding; unbounded already holds
    assert uncorrected["no_range"] == 0 and uncorrected["unbounded"] == 7
    assert uncorrected["share_unbounded"] == 7 / 4000


def test_1_pooling_nothing_is_refused():
    with pytest.raises(ValueError, match="nothing"):
        prediction1.pool([])


# ---- 2. passes, at the edges ---------------------------------------------------------------------


def pooled_of(corrected_holds, uncorrected_holds, repeats=100_000):
    """A pooled count of `repeats` repeats, from the sums."""
    one = count_result(
        "initial", 0.01, 1, half(corrected_holds, repeats), half(uncorrected_holds, repeats)
    )
    return prediction1.pool([one])


@pytest.mark.parametrize(
    ("corrected_holds", "ok"),
    [
        (92_000, True),  # 0.92 exactly: in, both ends included
        (98_000, True),  # 0.98 exactly: in
        (91_999, False),  # 0.91999
        (98_001, False),  # 0.98001
        (95_000, True),
    ],
)
def test_2_the_corrected_share_must_lie_from_0_92_to_0_98_both_ends_included(corrected_holds, ok):
    assert prediction1.passes(pooled_of(corrected_holds, 50_000)) is ok


@pytest.mark.parametrize(
    ("uncorrected_holds", "ok"),
    [(79_999, True), (80_000, False), (0, True), (100_000, False)],  # below 0.80, never at it
)
def test_2_the_uncorrected_share_must_be_below_0_80(uncorrected_holds, ok):
    assert prediction1.passes(pooled_of(95_000, uncorrected_holds)) is ok


def test_2_the_edges_are_compared_unrounded():
    # 7,359 of 8,000 is 0.919875, which rounds to 0.92 at two places and to 91.99% at four digits
    assert prediction1.passes(pooled_of(7_359, 0, repeats=8_000)) is False
    assert prediction1.passes(pooled_of(7_360, 0, repeats=8_000)) is True  # 0.92 exactly
    assert prediction1.passes(pooled_of(7_840, 0, repeats=8_000)) is True  # 0.98 exactly
    assert prediction1.passes(pooled_of(7_841, 0, repeats=8_000)) is False  # 0.980125
    assert prediction1.passes(pooled_of(0, 6_400, repeats=8_000)) is False  # 0.80 exactly


# ---- 3. score on twelve built files --------------------------------------------------------------


def test_3_all_three_shares_passing_is_met(tmp_path):
    found = prediction1.score(twelve(tmp_path))  # 0.95 corrected, 0.5 uncorrected everywhere
    assert found["met"] is True and found["shares_passing"] == 3
    assert [s["share"] for s in found["shares"]] == list(SHARES)
    for one in found["shares"]:
        assert one["passes"] is True and one["failed"] == []
        assert len(one["files"]) == 4
        assert one["pooled"]["corrected"]["repeats"] == 8000
        assert one["pooled"]["corrected"]["holds"] == 7600
        assert one["pooled"]["uncorrected"]["holds"] == 4000


def test_3_each_share_is_pooled_over_its_own_four_files_and_shows_each_files_figures(tmp_path):
    # corrected holds 1,800 + 1,820 + 1,840 + 1,860 of 8,000 at the share 0.0025 only
    values = {("initial", 1): 1800, ("initial", 2): 1820, ("cycled", 1): 1840, ("cycled", 2): 1860}
    found = prediction1.score(
        twelve(
            tmp_path,
            corrected=lambda s, share, seed: values[(s, seed)] if share == 0.0025 else 1900,
        )
    )
    middle = found["shares"][1]
    assert middle["share"] == 0.0025
    assert middle["pooled"]["corrected"]["holds"] == 7320 and middle["passes"] is False
    assert middle["failed"] == ["corrected"]  # 0.915 is below 0.92
    own = {(f["section"], f["population_seed"]): f for f in middle["files"]}
    assert own[("initial", 1)]["corrected"]["holds"] == 1800
    assert own[("cycled", 2)]["corrected"]["share_holding"] == 1860 / 2000
    assert own[("cycled", 2)]["corrected"]["width_median"] == 0.5
    assert found["shares"][0]["passes"] is True and found["shares"][2]["passes"] is True
    assert found["met"] is False and found["shares_passing"] == 2


def test_3_one_share_failing_on_the_uncorrected_half_only_is_not_met_and_says_which(tmp_path):
    found = prediction1.score(
        twelve(
            tmp_path,
            uncorrected=lambda s, share, seed: 1700 if share == 0.01 else 1000,  # 0.85 at 0.01
        )
    )
    assert found["met"] is False
    last = found["shares"][2]
    assert last["share"] == 0.01 and last["passes"] is False
    assert last["failed"] == ["uncorrected"]
    assert "uncorrected" in last["why"]["uncorrected"] and "0.8" in last["why"]["uncorrected"]
    assert found["shares"][0]["failed"] == [] and found["shares"][1]["failed"] == []


def test_3_both_halves_failing_names_both(tmp_path):
    found = prediction1.score(twelve(tmp_path, corrected=2000, uncorrected=1700))
    assert all(s["failed"] == ["corrected", "uncorrected"] for s in found["shares"])
    assert found["met"] is False and found["shares_passing"] == 0


def test_3_the_verdict_is_a_sentence_and_the_pass_marks_are_in_the_result(tmp_path):
    found = prediction1.score(twelve(tmp_path))
    assert found["pass_marks"] == {
        "corrected_at_least": 0.92,
        "corrected_at_most": 0.98,
        "uncorrected_below": 0.8,
    }
    assert "met" in found["verdict"] and "3 of 3" in found["verdict"]


def test_3_the_order_the_files_are_given_in_does_not_matter(tmp_path):
    files = twelve(tmp_path)
    assert prediction1.score(files) == prediction1.score(list(reversed(files)))


# ---- 4. the refusals -----------------------------------------------------------------------------

WRONG = {
    "method": ("t", "field method"),
    "k": (1, "field k"),
    "crops": (20, "field crops"),
    "cuts_at": ([0.5, 0.9], "field cuts"),
    "allocation": ("equal", "field allocation"),
    "repeats": (1000, "field repeats"),
    "coverage_seed": (0, "field seed"),
}


@pytest.mark.parametrize("field", list(WRONG))
def test_4_a_file_with_a_wrong_setting_is_refused_naming_the_file_and_the_field(tmp_path, field):
    value, word = WRONG[field]
    odd = ("cycled", 0.0025, 2)

    def wrong(result):
        return count_result(*odd, result["corrected"], result["uncorrected"], **{field: value})

    files = twelve(tmp_path, change=only(*odd)(wrong))
    with pytest.raises(ValueError) as refused:
        prediction1.score(files)
    sentence = str(refused.value)
    assert scoring_name(*odd) in sentence
    assert word in sentence


def test_4_a_development_population_of_seed_0_is_refused(tmp_path):
    def zero(result):
        shown = {**result["source"], "file": population_name("initial", 0.0005, 0)}
        return {**result, "source": shown}

    files = twelve(tmp_path, change=only("initial", 0.0005, 1)(zero))
    with pytest.raises(ValueError, match=r"seed 0.*development|development.*seed 0") as refused:
        prediction1.score(files)
    assert "draw-map-initial-0.0005-seed0" in str(refused.value)


def test_4_a_population_of_another_seed_is_refused(tmp_path):
    def three(result):
        shown = {**result["source"], "file": population_name("initial", 0.0005, 3)}
        return {**result, "source": shown}

    with pytest.raises(ValueError, match="seed 3"):
        prediction1.score(twelve(tmp_path, change=only("initial", 0.0005, 1)(three)))


def test_4_the_stored_section_is_refused(tmp_path):
    def stored(result):
        shown = {**result["source"], "file": population_name("stored", 0.0005, 1)}
        return {**result, "source": shown}

    files = twelve(tmp_path, change=only("initial", 0.0005, 1)(stored))
    with pytest.raises(ValueError, match="stored") as refused:
        prediction1.score(files)
    assert "stored" in str(refused.value) and "coverage-draw-map-initial-0.0005-seed1" in str(
        refused.value
    )


def test_4_a_share_that_is_not_one_of_the_three_is_refused(tmp_path):
    def other(result):
        shown = {**result["source"], "file": population_name("initial", 0.001, 1)}
        return {**result, "source": shown}

    with pytest.raises(ValueError, match="0.001"):
        prediction1.score(twelve(tmp_path, change=only("initial", 0.0005, 1)(other)))


def test_4_a_file_whose_population_is_not_named_as_a_draw_map_is_refused(tmp_path):
    def plain(result):
        return {**result, "source": {**result["source"], "file": "plain.json"}}

    with pytest.raises(ValueError, match="plain.json"):
        prediction1.score(twelve(tmp_path, change=only("initial", 0.0005, 1)(plain)))


def test_4_eleven_files_are_refused(tmp_path):
    files = twelve(tmp_path)
    with pytest.raises(ValueError, match="eleven"):
        prediction1.score(files[:-1])


def test_4_thirteen_files_are_refused(tmp_path):
    files = twelve(tmp_path)
    extra = tmp_path / "other"
    again = write_count(extra, count_result("initial", 0.0005, 1, half(1900), half(1000)))
    with pytest.raises(ValueError, match="thirteen"):
        prediction1.score([*files, again])


def test_4_a_doubled_combination_is_refused_and_the_missing_one_named(tmp_path):
    def copy_of_first(result):
        return count_result(
            "initial", 0.0005, 1, result["corrected"], result["uncorrected"]
        )  # the file of (cycled, 0.01, 2) says it is (initial, 0.0005, 1)

    files = twelve(tmp_path, change=only("cycled", 0.01, 2)(copy_of_first))
    with pytest.raises(ValueError) as refused:
        prediction1.score(files)
    sentence = str(refused.value)
    assert "twice" in sentence or "doubled" in sentence
    assert "cycled" in sentence and "0.01" in sentence  # the one that is missing


def test_4_a_file_that_records_a_failed_run_is_refused(tmp_path):
    files = twelve(tmp_path)
    failed = write_count(
        tmp_path,
        count_result("initial", 0.0005, 1, half(1900), half(1000)),
        exit_code=1,
    )
    assert failed in files
    with pytest.raises(ValueError, match="exit_code") as refused:
        prediction1.score(files)
    assert failed.name in str(refused.value)


def test_4_a_file_changed_after_it_was_written_is_refused(tmp_path):
    files = twelve(tmp_path)
    changed = write_count(
        tmp_path, count_result("initial", 0.0005, 1, half(1900), half(1000)), hashed=False
    )
    assert changed in files
    with pytest.raises(ValueError, match="output_sha256") as refused:
        prediction1.score(files)
    assert changed.name in str(refused.value)


def test_4_two_hashes_for_one_population_are_refused(tmp_path):
    def other_hash(result):
        return count_result(
            "initial",
            0.0005,
            1,
            result["corrected"],
            result["uncorrected"],
            population_sha256="b" * 64,
        )

    # the file of (cycled, 0.01, 2) names the same population as the file of (initial, 0.0005, 1)
    # but gives another hash for it
    files = twelve(tmp_path, change=only("cycled", 0.01, 2)(other_hash))
    with pytest.raises(ValueError, match="sha256|hash") as refused:
        prediction1.score(files)
    assert "draw-map-initial-0.0005-seed1" in str(refused.value)


def test_4_one_population_under_two_names_is_refused(tmp_path):
    def same_hash_as_the_first(result):
        return count_result(
            "cycled",
            0.01,
            2,
            result["corrected"],
            result["uncorrected"],
            population_sha256="initial-0.0005-1".ljust(64, "0"),
        )

    # the population of (cycled, 0.01, 2) has the hash of the population of (initial, 0.0005, 1)
    files = twelve(tmp_path, change=only("cycled", 0.01, 2)(same_hash_as_the_first))
    with pytest.raises(ValueError, match="under two names") as refused:
        prediction1.score(files)
    assert "draw-map-initial-0.0005-seed1" in str(refused.value)
    assert "draw-map-cycled-0.01-seed2" in str(refused.value)


def test_4_a_missing_combination_is_refused_even_when_none_is_given_twice(tmp_path, monkeypatch):
    def another_share(result):
        return count_result("initial", 0.005, 1, result["corrected"], result["uncorrected"])

    # the check of one population is let through, so that what is left is the check of the set:
    # twelve distinct combinations, one of them not wanted, so one wanted one is missing
    monkeypatch.setattr(prediction1, "check_population", lambda loaded: None)
    files = twelve(tmp_path, change=only("initial", 0.0005, 1)(another_share))
    with pytest.raises(ValueError, match="missing") as refused:
        prediction1.score(files)
    sentence = str(refused.value)
    assert "twice" not in sentence
    assert "initial, share 0.0005, population seed 1" in sentence  # the one that is missing
    assert "initial, share 0.005, population seed 1 is not one of the twelve" in sentence


def test_4_counts_that_record_different_coatings_are_refused_naming_file_and_field(tmp_path):
    def top(result):
        return {**result, "source": {**result["source"], "coating": "top"}}

    odd = ("cycled", 0.01, 1)
    files = twelve(tmp_path, change=only(*odd)(top))  # eleven say null, one says top
    with pytest.raises(ValueError, match=r"source\.coating") as refused:
        prediction1.score(files)
    assert scoring_name(*odd) in str(refused.value)
    same = twelve(tmp_path / "same", change=lambda s, sh, se, r: top(r))  # all say top: fine
    assert prediction1.score(same)["met"] is True


def test_4_a_file_that_is_not_a_results_file_is_refused(tmp_path):
    files = twelve(tmp_path)
    files[0].write_text("not json", encoding="utf-8")
    with pytest.raises(ValueError, match=files[0].name):
        prediction1.score(files)


def test_4_a_real_count_file_has_the_fields_the_built_ones_have(tmp_path):
    rows = [
        {
            "section": "initial",
            "coating": "top",
            "row": i,
            "col": 0,
            "size": 256,
            "truth_area_px": float(i % 7) * 3,
            "marked_before_px": 5.0,
            "marked_after_px": 5.0 + float(i % 11),
            "marked_difference_px": float(i % 11),
        }
        for i in range(80)
    ]
    results = tmp_path / "results"
    name = rarity.name_of("initial", 0.01, 1)
    recorded(
        name, ["errorbudget", "draw-map"], lambda: {"section": "initial", "crops": rows}, results
    )
    real = coverage.run(
        results / f"{name}.json",
        10,
        0,
        "log-t",
        3,
        1,
        cuts_at=[0.7, 0.9],
        allocation="neyman",
        results=results,
    )
    built = json.loads(
        write_count(tmp_path, count_result("initial", 0.01, 1, half(5), half(1))).read_text()
    )
    assert set(real) == set(built)
    assert set(real["result"]) == set(built["result"])
    assert set(real["result"]["source"]) == set(built["result"]["source"])
    assert set(real["result"]["corrected"]) == set(built["result"]["corrected"])
    assert set(real["result"]["rule"]) == set(built["result"]["rule"])
    written = results / f"{scoring_name('initial', 0.01, 1)}.json"
    loaded = prediction1.read_count(written)  # reads, and checks the recorded hash of the output
    assert loaded["population"] == {"section": "initial", "share": 0.01, "seed": 1}
    with pytest.raises(ValueError, match="repeats"):  # only the number of repeats differs
        prediction1.check_scoring(loaded)


# ---- 5. beside never changes the verdict ---------------------------------------------------------


def beside_files(folder: Path, corrected, uncorrected) -> list[Path]:
    """Counts of every kind `beside` shows, with the corrected and uncorrected holds given."""
    made = []
    for settings in (
        {"k": 1},
        {"method": "t"},
        {"method": "rescaled-bootstrap"},
        {"crops": 20},
        {"crops": 40},
    ):
        for section in SECTIONS:
            for share in SHARES:
                for seed in SEEDS:
                    result = count_result(
                        section, share, seed, half(corrected), half(uncorrected), **settings
                    )
                    made.append(write_count(folder, result))
    return made


@pytest.mark.parametrize(("corrected", "uncorrected"), [(1900, 1000), (1000, 1900), (2000, 2000)])
def test_5_beside_counts_that_would_pass_or_fail_leave_the_score_as_it_was(
    tmp_path, corrected, uncorrected
):
    scoring = twelve(tmp_path / "score")
    alone = prediction1.score(scoring)
    extra = beside_files(tmp_path / "beside", corrected, uncorrected)
    shown = prediction1.beside([*scoring, *extra])
    assert prediction1.score(scoring) == alone
    assert alone["met"] is True
    assert shown["variants"]  # the counts were read and pooled


def test_5_beside_never_scores_and_has_no_verdict_field(tmp_path):
    scoring = twelve(tmp_path / "score")
    shown = prediction1.beside([*scoring, *beside_files(tmp_path / "b", 1900, 1000)])

    def keys(value):
        if isinstance(value, dict):
            for key, inner in value.items():
                yield key
                yield from keys(inner)
        elif isinstance(value, list):
            for inner in value:
                yield from keys(inner)

    assert not {"passes", "met", "failed", "verdict"} & set(keys(shown))


def test_5_beside_pools_each_section_alone_and_each_other_setting(tmp_path):
    scoring = twelve(
        tmp_path / "score",
        corrected=lambda s, share, seed: 1900 if s == "initial" else 1700,
    )
    extra = beside_files(tmp_path / "b", 1500, 800)
    shown = prediction1.beside([*scoring, *extra])
    labels = [v["label"] for v in shown["variants"]]
    assert labels[0] == "the scoring settings"
    assert set(labels[1:]) == {
        "k 1",
        "method t",
        "method rescaled-bootstrap",
        "20 crops",
        "40 crops",
    }
    base = shown["variants"][0]["shares"][0]
    assert base["sections"]["initial"]["pooled"]["corrected"]["holds"] == 3800  # 2 x 1,900
    assert base["sections"]["cycled"]["pooled"]["corrected"]["holds"] == 3400
    assert base["pooled"]["corrected"]["holds"] == 7200
    crops20 = next(v for v in shown["variants"] if v["label"] == "20 crops")["shares"][2]
    assert crops20["pooled"]["corrected"]["holds"] == 6000  # 4 x 1,500
    assert crops20["files_found"] == 4 and crops20["files_expected"] == 4


def test_5_beside_shows_each_files_median_width_and_says_the_pooled_one_cannot_be_made(tmp_path):
    scoring = twelve(tmp_path / "score")
    shown = prediction1.beside(scoring)
    assert "cannot" in shown["median_width_note"]
    base = shown["variants"][0]["shares"][0]
    assert [f["corrected"]["width_median"] for f in base["files"]] == [0.5] * 4
    assert "width_median" not in base["pooled"]["corrected"]


def test_5_beside_with_only_some_files_says_how_many_it_found(tmp_path):
    scoring = twelve(tmp_path / "score")
    some = beside_files(tmp_path / "b", 1900, 1000)[
        :3
    ]  # k 1: two files of the first share, one of the next
    shown = prediction1.beside([*scoring, *some])
    found = next(v for v in shown["variants"] if v["label"] == "k 1")
    assert found["shares"][0]["files_found"] == 2 and found["shares"][0]["files_expected"] == 4
    assert found["shares"][1]["files_found"] == 1


def test_5_beside_refuses_a_development_population_and_two_hashes(tmp_path):
    scoring = twelve(tmp_path / "score")

    def zero(result):
        return {
            **result,
            "source": {**result["source"], "file": population_name("initial", 0.01, 0)},
        }

    odd = write_count(tmp_path / "b", zero(count_result("initial", 0.01, 1, half(1), half(1), k=1)))
    with pytest.raises(ValueError, match="development"):
        prediction1.beside([*scoring, odd])
    other = write_count(
        tmp_path / "c",
        count_result("initial", 0.0005, 1, half(1), half(1), k=1, population_sha256="c" * 64),
    )
    with pytest.raises(ValueError, match="sha256|hash"):
        prediction1.beside([*scoring, other])


# ---- 6. the command ------------------------------------------------------------------------------


def lay(folder: Path, **kwargs) -> Path:
    """A built results folder: the twelve counts under the names `coverage` gives them."""
    twelve(folder, **kwargs)
    return folder


def test_6_the_command_writes_prediction_1_json_through_the_recorder_and_prints_the_table(
    tmp_path, capsys
):
    results = lay(tmp_path / "results")
    assert cli.main(["prediction-1", "--results", str(results)]) == 0
    written = json.loads((results / "prediction-1.json").read_text(encoding="utf-8"))
    assert written["exit_code"] == 0 and written["commit"] and written["start"] and written["end"]
    assert written["command"].startswith("errorbudget prediction-1")
    assert written["output_sha256"] == output_hash(written["result"])
    assert written["result"]["scored"]["met"] is True
    assert len(written["result"]["files"]) == 12
    assert {f["name"] for f in written["result"]["files"]} == {
        p.stem for p in results.glob("coverage-*.json")
    }
    shown = capsys.readouterr().out
    assert "0.0005" in shown and "0.0025" in shown and "0.01" in shown
    assert "met" in shown.lower()


def test_6_the_command_finds_the_files_by_the_names_coverage_gives_them(tmp_path):
    results = lay(tmp_path / "results")
    first = next(iter(sorted(results.glob("coverage-draw-map-initial-0.0005-seed1-*"))))
    assert first.stem == coverage.name_of(
        results / population_name("initial", 0.0005, 1), "log-t", 0, 10, 1, [0.7, 0.9], "neyman"
    )
    assert prediction1.scoring_names() and len(set(prediction1.scoring_names())) == 12
    assert set(prediction1.scoring_names()) == {p.stem for p in results.glob("coverage-*.json")}


def test_6_a_second_run_is_refused_and_leaves_the_file_as_it_was(tmp_path, capsys):
    results = lay(tmp_path / "results")
    assert cli.main(["prediction-1", "--results", str(results)]) == 0
    capsys.readouterr()
    before = (results / "prediction-1.json").read_bytes()
    assert cli.main(["prediction-1", "--results", str(results)]) == 1
    assert "once" in capsys.readouterr().err
    assert (results / "prediction-1.json").read_bytes() == before
    assert sorted(p.name for p in results.glob("prediction-1*")) == ["prediction-1.json"]


def test_6_a_refused_set_of_files_writes_nothing_and_so_does_not_use_up_the_one_scoring(
    tmp_path, capsys
):
    results = lay(tmp_path / "results")
    next(iter(results.glob("coverage-draw-map-cycled-0.01-seed2-*"))).unlink()
    assert cli.main(["prediction-1", "--results", str(results)]) == 1
    assert "cycled-0.01-seed2" in capsys.readouterr().err
    assert not (results / "prediction-1.json").exists()
    lay(results)  # put it back
    assert cli.main(["prediction-1", "--results", str(results)]) == 0


def test_6_a_file_that_breaks_a_rule_is_refused_by_the_command_and_nothing_is_written(
    tmp_path, capsys
):
    results = lay(
        tmp_path / "results",
        change=only("initial", 0.0005, 1)(
            lambda r: count_result("initial", 0.0005, 1, r["corrected"], r["uncorrected"], k=1)
        ),
    )  # the file has the name of the count with k 0, and says k 1
    assert cli.main(["prediction-1", "--results", str(results)]) == 1
    assert scoring_name("initial", 0.0005, 1) in capsys.readouterr().err
    assert not (results / "prediction-1.json").exists()


def test_6_the_command_reads_beside_files_that_are_there_and_says_which_are_not(tmp_path, capsys):
    results = lay(tmp_path / "results")
    beside_files(results, 1900, 1000)  # k 1, t, rescaled bootstrap, 20 and 40 crops
    assert cli.main(["prediction-1", "--results", str(results)]) == 0
    written = json.loads((results / "prediction-1.json").read_text(encoding="utf-8"))["result"]
    labels = [v["label"] for v in written["beside"]["variants"]]
    assert "20 crops" in labels and "k 1" in labels
    assert len(written["files"]) == 12 + 5 * 12
    assert written["beside_not_found"] == []


def test_6_the_command_without_beside_files_still_scores_and_lists_what_it_did_not_find(
    tmp_path,
):
    results = lay(tmp_path / "results")
    assert cli.main(["prediction-1", "--results", str(results)]) == 0
    written = json.loads((results / "prediction-1.json").read_text(encoding="utf-8"))["result"]
    assert written["scored"]["met"] is True
    assert len(written["beside_not_found"]) == 5 * 12
    assert all(n.startswith("coverage-draw-map-") for n in written["beside_not_found"])


def test_6_the_command_takes_the_results_folder_when_it_is_not_given(tmp_path, monkeypatch):
    results = lay(tmp_path / "results")
    monkeypatch.setattr(paths, "RESULTS", results)
    assert cli.main(["prediction-1"]) == 0
    assert (results / "prediction-1.json").is_file()


# ---- 6. the tables -------------------------------------------------------------------------------


def test_6_the_tables_are_made_from_prediction_1_json_and_print_each_figure(tmp_path, capsys):
    results = lay(
        tmp_path / "results",
        corrected=lambda s, share, seed: 1860 if share == 0.0005 else 1900,  # 0.93 at 0.0005
    )
    assert cli.main(["prediction-1", "--results", str(results)]) == 0
    capsys.readouterr()
    before = {p.name: p.read_bytes() for p in results.iterdir()}
    assert cli.main(["prediction-1-tables", "--results", str(results)]) == 0
    shown = capsys.readouterr().out
    assert {p.name: p.read_bytes() for p in results.iterdir()} == before  # nothing written
    for name in prediction1.TABLE_NAMES:
        assert f"<!-- table: {name} -->" in shown
    assert "| 0.0005 |" in shown
    assert "93.0%" in shown and "7440" in shown  # 4 x 1,860 of 8,000
    assert "95.0%" in shown and "50.0%" in shown
    assert "met" in shown


def test_6_the_tables_say_which_half_failed(tmp_path, capsys):
    results = lay(tmp_path / "results", uncorrected=lambda s, share, seed: 1700)
    cli.main(["prediction-1", "--results", str(results)])
    capsys.readouterr()
    assert cli.main(["prediction-1-tables", "--results", str(results)]) == 0
    shown = capsys.readouterr().out
    assert "not met" in shown and "uncorrected" in shown


def test_6_the_tables_go_to_a_file_outside_the_results_folder_and_never_inside(tmp_path):
    results = lay(tmp_path / "results")
    cli.main(["prediction-1", "--results", str(results)])
    out = tmp_path / "tables.md"
    assert cli.main(["prediction-1-tables", "--results", str(results), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("<!-- table: prediction 1")
    inside = results / "tables.md"
    assert cli.main(["prediction-1-tables", "--results", str(results), "--out", str(inside)]) == 1
    assert not inside.exists()


def test_6_the_tables_without_a_prediction_1_file_say_so_and_fail(tmp_path, capsys):
    results = lay(tmp_path / "results")
    assert cli.main(["prediction-1-tables", "--results", str(results)]) == 1
    assert "prediction-1.json" in capsys.readouterr().err


def test_6_the_tables_of_a_run_that_did_not_finish_are_refused(tmp_path, capsys):
    results = tmp_path / "results"
    results.mkdir()
    record = {"exit_code": 1, "result": None, "output_sha256": output_hash(None)}
    (results / "prediction-1.json").write_text(json.dumps(record), encoding="utf-8")
    assert cli.main(["prediction-1-tables", "--results", str(results)]) == 1
    assert "did not finish" in capsys.readouterr().err


# ---- 7. nothing real is opened, and the time -----------------------------------------------------


def test_7_the_guard_against_a_real_results_file_works():
    some = REAL_RESULTS / "no-such-file-of-a-test.json"
    with pytest.raises(AssertionError, match="real results folder"):
        some.read_text()
    with pytest.raises(AssertionError, match="real results folder"):
        some.read_bytes()
    with pytest.raises(AssertionError, match="real results folder"):
        open(some)  # noqa: SIM115


def test_7_the_module_has_no_real_path_in_it():
    source = Path(prediction1.__file__).read_text(encoding="utf-8")
    assert "RESULTS" in source  # the default folder is taken when the command runs ...
    assert "paths.RESULTS" not in source.split("def ")[0]  # ... never when the module is read in


def test_7_every_test_before_this_one_took_under_5_seconds_together():
    # The test thread's own processor time, not the wall clock: other programs on the machine
    # cannot fail it. Time spent waiting (a disk, another thread) is not counted.
    assert time.thread_time() - STARTED[0] < 5.0


def test_7_the_inputs_are_not_changed_by_scoring(tmp_path):
    files = twelve(tmp_path)
    before = {p.name: p.read_bytes() for p in files}
    prediction1.score(files)
    prediction1.beside(files)
    assert {p.name: p.read_bytes() for p in files} == before
    assert copy.deepcopy(before) == before
