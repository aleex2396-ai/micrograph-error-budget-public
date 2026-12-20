"""Prediction 4's scoring, and the command that makes its whole table.

Nothing here runs a simulation: the scoring functions work on built tables of percentages, and the
command is run with a stand-in for `cell.delivered`. The rule they must do exactly is
`docs/analysis-plan.md`, section 6. Nothing here scores anything real.
"""

import json
import math

import pytest

from errorbudget import cell as cellmodel
from errorbudget import paths
from errorbudget.cli import main

N = 49  # resistances of the rule
LANDS = (74.0, 4.0)  # a pair of percentages (C/15, C/3) that lands
NOT = (100.0, 50.0)  # a pair that does not


def table(no_hold=(), hold=(), loading=3.0, *, split=None):
    """One cell's table: the resistances (by index) at which the pair lands, without and with a
    hold. `split` is (index at C/15, index at C/3): C/15 lands at the first only and C/3 at the
    second only, without a hold."""
    resistances = cellmodel.resistances()
    out: dict = {"loading": loading, "resistances": resistances}
    for name, landing in (("no_hold", no_hold), ("hold", hold)):
        slow = [LANDS[0] if i in landing else NOT[0] for i in range(N)]
        fast = [LANDS[1] if i in landing else NOT[1] for i in range(N)]
        out[name] = {"C/15": slow, "C/3": fast}
    if split is not None:
        slow_at, fast_at = split
        out["no_hold"] = {
            "C/15": [LANDS[0] if i == slow_at else NOT[0] for i in range(N)],
            "C/3": [LANDS[1] if i == fast_at else NOT[1] for i in range(N)],
        }
    return out


# ---- 3. The twenty loadings and the forty-nine resistances ------------------------------------


def test_3_twenty_loadings_from_2_5_to_5_in_equal_steps_and_forty_nine_resistances_by_ratio():
    loadings = cellmodel.loadings()
    assert len(loadings) == 20
    assert loadings[0] == 2.5 and loadings[-1] == 5.0
    steps = [b - a for a, b in zip(loadings, loadings[1:], strict=False)]
    assert steps == pytest.approx([2.5 / 19] * 19, rel=1e-12)
    resistances = cellmodel.resistances()
    assert len(resistances) == 49
    assert resistances[0] == 0.01 and resistances[-1] == 3.0
    ratios = [b / a for a, b in zip(resistances, resistances[1:], strict=False)]
    assert ratios == pytest.approx([300 ** (1 / 48)] * 48, rel=1e-12)
    assert all(a < b for a, b in zip(resistances, resistances[1:], strict=False))


def test_3_a_trial_has_fewer_values_between_the_same_ends_and_a_count_below_one_is_refused():
    assert cellmodel.loadings(2) == [2.5, 5.0]
    assert cellmodel.loadings(1) == [2.5]
    assert cellmodel.resistances(3) == pytest.approx([0.01, math.sqrt(0.03), 3.0])
    for bad in (0, -1, 1.5, True):
        with pytest.raises(ValueError, match="count"):
            cellmodel.loadings(bad)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="count"):
            cellmodel.resistances(bad)  # type: ignore[arg-type]


# ---- 4. A resistance lands when both percentages are in their bands, ends included ------------


def test_4_the_bands_include_their_ends_and_compare_unrounded():
    assert cellmodel.lands(69, 4) and cellmodel.lands(79, 4)
    assert not cellmodel.lands(68.999, 4) and not cellmodel.lands(79.001, 4)
    assert cellmodel.lands(74, 0) and cellmodel.lands(74, 9)
    assert not cellmodel.lands(74, 9.001) and not cellmodel.lands(74, -0.001)
    assert cellmodel.lands(69.0, 9.0) and cellmodel.lands(79.0, 0.0)  # both corners
    assert not cellmodel.lands(68.9999999, 0) and not cellmodel.lands(79.0000001, 0)


def test_4_a_missing_percentage_does_not_land():
    assert not cellmodel.lands(None, 4)
    assert not cellmodel.lands(74, None)
    assert not cellmodel.lands(None, None)
    assert not cellmodel.lands(float("nan"), 4) and not cellmodel.lands(74, float("nan"))


# ---- 5. One cell under one way of charging ----------------------------------------------------


def test_5_a_cell_holds_when_something_lands_without_a_hold_and_nothing_with_one():
    assert cellmodel.holds_for_cell(table(no_hold={7}))
    assert cellmodel.holds_for_cell(table(no_hold={3, 4, 20}))
    assert not cellmodel.holds_for_cell(table(no_hold={7}, hold={30}))  # lands with a hold too
    assert not cellmodel.holds_for_cell(table(no_hold={7}, hold={7}))
    assert not cellmodel.holds_for_cell(table())  # lands nowhere
    assert not cellmodel.holds_for_cell(table(hold={5}))  # lands only with a hold


def test_5_the_landing_value_must_be_the_same_resistance_at_both_rates():
    apart = table(split=(3, 5))  # C/15 lands at one resistance, C/3 at another
    assert not cellmodel.holds_for_cell(apart)
    assert cellmodel.landing(apart, "no_hold") == []
    assert cellmodel.holds_for_cell(table(split=(4, 4)))
    # lands at one rate where the hold is on and at the other rate where it is off: still no
    mixed = table(no_hold={7})
    mixed["hold"]["C/15"][9] = LANDS[0]
    assert cellmodel.holds_for_cell(mixed)  # a single rate landing with a hold is not a landing


def test_5_a_cell_names_the_resistances_that_land_without_a_hold_and_with_one():
    t = table(no_hold={2, 9}, hold={40})
    resistances = cellmodel.resistances()
    assert cellmodel.landing(t, "no_hold") == [resistances[2], resistances[9]]
    assert cellmodel.landing(t, "hold") == [resistances[40]]
    with pytest.raises(ValueError, match="hold"):
        cellmodel.landing(t, "held")


def test_5_a_table_with_the_wrong_shape_is_refused():
    broken = table(no_hold={1})
    broken["no_hold"]["C/3"] = broken["no_hold"]["C/3"][:-1]
    with pytest.raises(ValueError, match="resistances"):
        cellmodel.holds_for_cell(broken)


# ---- 6. Twenty cells under each way of charging -----------------------------------------------

SENTENCE = (
    "the answer depends on the charge current as well as on the hold, and the paper gives neither"
)


def tables(holding: int, cells: int = 20):
    """`cells` tables, the first `holding` of which hold. Their loadings are the rule's."""
    loadings = cellmodel.loadings()
    return [
        table(no_hold={5}, loading=loadings[i]) if i < holding else table(loading=loadings[i])
        for i in range(cells)
    ]


def test_6_met_only_if_it_holds_under_both_ways_and_each_needs_15_of_20():
    out = cellmodel.score({"own-rate": tables(15), "fixed-c3": tables(15)})
    assert out["verdict"] == "met"
    assert out["counts"] == {"own-rate": 15, "fixed-c3": 15}
    assert out["holds_under"] == ["own-rate", "fixed-c3"]
    assert out["sentence"] is None
    assert out["needed"] == 15 and out["cells"] == 20
    assert cellmodel.score({"own-rate": tables(20), "fixed-c3": tables(16)})["verdict"] == "met"


def test_6_it_holds_under_one_way_only_is_not_met_and_says_the_sentence_of_the_rule():
    for own, fixed in ((15, 14), (14, 15), (20, 0)):
        out = cellmodel.score({"own-rate": tables(own), "fixed-c3": tables(fixed)})
        assert out["verdict"] == "not met", (own, fixed)
        assert out["sentence"] == SENTENCE, (own, fixed)
        assert out["counts"] == {"own-rate": own, "fixed-c3": fixed}
    out = cellmodel.score({"own-rate": tables(15), "fixed-c3": tables(14)})
    assert out["holds_under"] == ["own-rate"]


def test_6_it_holds_under_neither_is_not_met_and_has_no_sentence():
    out = cellmodel.score({"own-rate": tables(14), "fixed-c3": tables(14)})
    assert out["verdict"] == "not met"
    assert out["sentence"] is None
    assert out["holds_under"] == []
    assert cellmodel.score({"own-rate": tables(0), "fixed-c3": tables(0)})["sentence"] is None


def test_6_the_result_shows_for_each_cell_what_lands_without_and_with_a_hold():
    cells = tables(15)
    cells[0] = table(no_hold={2, 3}, hold={40}, loading=2.5)  # lands with a hold: not held
    out = cellmodel.score({"own-rate": cells, "fixed-c3": tables(20)})
    assert out["counts"] == {"own-rate": 14, "fixed-c3": 20}
    way = out["ways"]["own-rate"]
    assert len(way["per_cell"]) == 20
    first = way["per_cell"][0]
    resistances = cellmodel.resistances()
    assert first["loading"] == 2.5 and first["holds"] is False
    assert first["lands_without_hold"] == [resistances[2], resistances[3]]
    assert first["lands_with_hold"] == [resistances[40]]
    assert way["per_cell"][1]["holds"] is True
    assert way["per_cell"][1]["lands_without_hold"] == [resistances[5]]
    assert way["cells_holding"] == 14 and way["holds"] is False
    assert out["verdict"] == "not met" and out["sentence"] == SENTENCE


def test_6_the_rule_is_for_twenty_cells_under_each_of_the_two_ways():
    with pytest.raises(ValueError, match="twenty"):
        cellmodel.score({"own-rate": tables(15, 19), "fixed-c3": tables(15)})
    with pytest.raises(ValueError, match="own-rate"):
        cellmodel.score({"own-rate": tables(15)})
    with pytest.raises(ValueError, match="own-rate"):
        cellmodel.score({"own-rate": tables(15), "fixed-c3": tables(15), "third": tables(15)})


def test_6_tables_that_are_not_the_rules_are_refused_by_score():
    rules = cellmodel.loadings()
    ok = {"own-rate": tables(15), "fixed-c3": tables(15)}
    assert cellmodel.score(ok)["verdict"] == "met"  # the rule's own tables are taken
    twice = tables(15)
    twice[7] = {**twice[7], "loading": twice[3]["loading"]}  # a cell given twice, one left out
    three = [{**t, "resistances": cellmodel.resistances(3)} for t in tables(15)]
    for t in three:
        for name in ("no_hold", "hold"):
            t[name] = {rate: values[:3] for rate, values in t[name].items()}
    strange = [table(no_hold={5}, loading=2.5 + i) for i in range(20)]
    assert [t["loading"] for t in strange] != rules
    reordered = list(reversed(tables(15)))  # the rule's loadings, in another order
    for bad in (twice, three, strange, reordered):
        with pytest.raises(ValueError, match="twenty loadings and 49 resistances"):
            cellmodel.score({"own-rate": bad, "fixed-c3": tables(15)})
        with pytest.raises(ValueError, match="twenty loadings and 49 resistances"):
            cellmodel.score({"own-rate": tables(15), "fixed-c3": bad})


# ---- 7. The command, on a stand-in for `delivered` ---------------------------------------------


class StandIn:
    """What `cell.delivered` is replaced by: it records every call and invents a smooth,
    deterministic table. It can be told to fail some of the calls that have a resistance."""

    def __init__(self, fail_calls=(), raise_calls=(), upper=4.2):
        self.calls: list = []
        self.fail_calls = set(fail_calls)
        self.raise_calls = set(raise_calls)
        self.upper = upper

    def __call__(self, rate, resistance, hold, cell=cellmodel.DEFAULT_CELL, **kw):
        number = len(self.calls)
        self.calls.append((rate, resistance, hold, cell, kw))
        charge = kw.get("charge_rate")
        charge = rate if charge is None else charge
        used = {
            "loading_mAh_per_cm2": cell.loading_mAh_per_cm2,
            "rate": rate,
            "charge_rate": charge,
            "hold": hold,
            "cutoff_rate": 1 / 20,
            "rest_hours": 1.0,
            "lower_limit_V": 2.5,
            "upper_limit_V": self.upper,
            "temperature_C": 25.0,
            "resistance_ohm": resistance,
        }
        result = {
            "status": "complete",
            "converged": True,
            "complete": True,
            "capacity_charged_Ah": 3.3,
            "capacity_delivered_Ah": 3.0 / (1 + 3 * resistance * rate * 10),
            "capacity_delivered_no_resistance_Ah": 3.0,
            "used": used,
            "sources": {"loading_mAh_per_cm2": "stand-in"},
        }
        result["delivered_percent_of_no_resistance"] = 100 * result["capacity_delivered_Ah"] / 3.0
        if number in self.raise_calls:
            raise RuntimeError("the stand-in broke")
        if number in self.fail_calls:
            result.update(
                status="not converged: stand-in",
                converged=False,
                complete=False,
                capacity_delivered_Ah=None,
                capacity_charged_Ah=None,
                delivered_percent_of_no_resistance=None,
            )
        return result


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    return tmp_path / "results"


def read(home, name):
    return json.loads((home / name).read_text(encoding="utf-8"))


def test_7_the_full_grid_has_exactly_ways_cells_holds_rates_resistances_rows_plus_the_bare_runs(
    home, monkeypatch, capsys
):
    stand = StandIn()
    monkeypatch.setattr(cellmodel, "delivered", stand)
    assert main(["cell-score"]) == 0
    record = read(home, "cell-score.json")
    assert record["command"] == "errorbudget cell-score"
    result = record["result"]
    with_resistance = [r for r in result["rows"] if r["resistance_ohm"] > 0]
    bare = [r for r in result["rows"] if r["resistance_ohm"] == 0]
    assert len(with_resistance) == 2 * 20 * 2 * 2 * 49 == 3920 * 2 == 7840
    assert len(bare) == 2 * 20 * 2 * 2 == 160
    assert len(result["rows"]) == 8000
    assert len(stand.calls) == 8000  # one call per row: nothing is run twice or left out
    assert result["counts"]["simulations_with_resistance"] == 7840
    assert result["counts"]["simulations_without_resistance"] == 160
    # every combination once
    keys = {
        (r["way"], r["loading_index"], r["hold"], r["rate"], r["resistance_index"])
        for r in with_resistance
    }
    assert len(keys) == 7840
    assert {r["way"] for r in result["rows"]} == {"own-rate", "fixed-c3"}
    assert {r["rate"] for r in result["rows"]} == {"C/15", "C/3"}
    assert not result["this_file"].startswith("a trial")
    assert result["score"]["verdict"] in ("met", "not met")
    out = capsys.readouterr().out
    assert "%" not in out  # nothing shown as a percentage of anything


def test_7_the_two_ways_charge_as_the_rule_says(home, monkeypatch):
    stand = StandIn()
    monkeypatch.setattr(cellmodel, "delivered", stand)
    assert main(["cell-score", "--loadings", "1", "--resistances", "2"]) == 0
    seen = {}
    for rate, _, _hold, cell, kw in stand.calls:
        seen.setdefault(kw["charge_rate"], set()).add(rate)
        assert cell.loading_mAh_per_cm2 == 2.5
        assert cell.nominal_capacity_Ah == 3.4
    # the own-rate way passes no charge rate (the model's default), the fixed way passes C/3
    assert set(seen) == {None, 1 / 3}
    assert seen[None] == {1 / 15, 1 / 3}
    assert seen[1 / 3] == {1 / 15, 1 / 3}
    protocol = read(home, "cell-score-trial.json")["result"]["protocol"]
    assert protocol["cutoff_rate"] == 1 / 20 and protocol["rest_hours"] == 1.0
    assert protocol["lower_limit_V"] == 2.5 and protocol["upper_limit_V"] == 4.2
    assert protocol["temperature_C"] == 25.0
    assert protocol["ways"]["own-rate"] != protocol["ways"]["fixed-c3"]


def test_7_a_protocol_that_is_not_the_one_of_the_rule_stops_the_run(home, monkeypatch):
    monkeypatch.setattr(cellmodel, "delivered", StandIn(upper=4.1))
    with pytest.raises(RuntimeError, match="upper_limit_V"):
        main(["cell-score", "--loadings", "1", "--resistances", "2"])
    record = read(home, "cell-score-trial.json")  # a run cut short is recorded as cut
    assert record["exit_code"] == 1 and record["result"] is None


def test_7_a_failed_row_is_kept_with_its_status_and_counted(home, monkeypatch, capsys):
    # trial: 1 loading x 2 ways x 2 holds x 2 rates x 3 resistances + 16 bare... call numbers are
    # in order bare, then each resistance; call 1 and 2 are the first two with a resistance
    stand = StandIn(fail_calls={1}, raise_calls={2})
    monkeypatch.setattr(cellmodel, "delivered", stand)
    code = main(["cell-score", "--loadings", "1", "--resistances", "3"])
    result = read(home, "cell-score-trial.json")["result"]
    assert len(result["rows"]) == 2 * 2 * 2 * (3 + 1) == 32
    failed = [r for r in result["rows"] if r["percent"] is None]
    assert len(failed) == result["counts"]["failed_rows"] == 2
    assert any(r["status"].startswith("not converged") for r in failed)
    assert any(r["status"].startswith("error") and "stand-in broke" in r["status"] for r in failed)
    assert all(r["capacity_delivered_Ah"] is None for r in failed)
    ok = [r for r in result["rows"] if r["percent"] is not None]
    assert all(r["status"] == "complete" for r in ok)
    assert code != 0 and result["counts"]["failed_share"] == pytest.approx(2 / 32)
    assert "failed" in capsys.readouterr().err


@pytest.mark.parametrize(("failures", "code_is_zero"), [(2, True), (3, False)])
def test_7_more_than_five_percent_failed_gives_a_code_other_than_zero_and_still_writes(
    home, monkeypatch, capsys, failures, code_is_zero
):
    # 1 loading x 2 ways x 2 x 2 x 5 resistances = 40 rows + 8 bare = 48; 5% of 48 is 2.4
    with_resistance_calls = [n for n in range(1, 6)]  # calls 1..5 are the first group's runs
    stand = StandIn(fail_calls=set(with_resistance_calls[:failures]))
    monkeypatch.setattr(cellmodel, "delivered", stand)
    code = main(["cell-score", "--loadings", "1", "--resistances", "5"])
    record = read(home, "cell-score-trial.json")  # written in both cases
    result = record["result"]
    assert len(result["rows"]) == 48
    assert result["counts"]["failed_rows"] == failures
    assert (code == 0) is code_is_zero
    assert result["too_many_failed"] is (not code_is_zero)
    captured = capsys.readouterr()
    assert ("more than 5%" in captured.err) is (not code_is_zero)


def test_7_a_full_grid_with_more_than_five_percent_failed_is_not_called_the_score(
    home, monkeypatch, capsys
):
    # the full grid has 8000 rows; 5% of them is 400, so 401 failed rows is too many
    monkeypatch.setattr(cellmodel, "delivered", StandIn(fail_calls=range(401)))
    code = main(["cell-score"])
    record = read(home, "cell-score.json")
    result = record["result"]
    assert result["counts"]["failed_rows"] == 401 and result["too_many_failed"] is True
    assert next(iter(result)) == "this_file"  # the first field
    assert result["this_file"] == (
        "more than 5% of the runs failed; the command exited 1; not to be reported as the score"
    )
    assert "the table of Prediction 4 and its score" not in result["this_file"]
    assert record["exit_code"] != 0  # the file records what the command did
    assert code == 1
    assert "exit code 1" in capsys.readouterr().err


def test_7_a_full_grid_with_exactly_five_percent_failed_is_still_the_score(home, monkeypatch):
    monkeypatch.setattr(cellmodel, "delivered", StandIn(fail_calls=range(400)))
    code = main(["cell-score"])
    record = read(home, "cell-score.json")
    assert record["result"]["counts"]["failed_rows"] == 400
    assert record["result"]["too_many_failed"] is False
    assert record["result"]["this_file"] == (
        f"the table of Prediction 4 and its score ({cellmodel.RULE})"
    )
    assert record["exit_code"] == 0 and code == 0


class Dividing:
    """A stand-in for `cell.delivered` that gives each cell, way of charging, hold and rate a
    capacity of its own and takes every percentage of the run with no added resistance that it
    is handed (`bare`): a percentage is right only when the run handed over is its own group's."""

    def __init__(self):
        self.calls = 0

    @staticmethod
    def capacity(rate, resistance, hold, cell, charge_rate):
        group = 1.0 + cell.loading_mAh_per_cm2 + 0.37 * hold + 3 * rate + 0.11 * (charge_rate or 0)
        return group / (1 + 5 * resistance)

    def __call__(self, rate, resistance, hold, cell=cellmodel.DEFAULT_CELL, **kw):
        self.calls += 1
        charge = kw.get("charge_rate")
        capacity = self.capacity(rate, resistance, hold, cell, charge)
        bare = kw.get("bare")
        reference = capacity if resistance == 0 else bare["capacity_delivered_Ah"]
        return {
            "status": "complete",
            "converged": True,
            "complete": True,
            "capacity_charged_Ah": capacity,
            "capacity_delivered_Ah": capacity,
            "capacity_delivered_no_resistance_Ah": reference,
            "delivered_percent_of_no_resistance": 100 * capacity / reference,
            "used": {
                "loading_mAh_per_cm2": cell.loading_mAh_per_cm2,
                "rate": rate,
                "charge_rate": rate if charge is None else charge,
                "hold": hold,
                "cutoff_rate": 1 / 20,
                "rest_hours": 1.0,
                "lower_limit_V": 2.5,
                "upper_limit_V": 4.2,
                "temperature_C": 25.0,
                "resistance_ohm": resistance,
            },
            "sources": {"loading_mAh_per_cm2": "stand-in"},
        }


def test_7_every_percentage_is_of_the_run_with_no_added_resistance_of_its_own_group(
    home, monkeypatch
):
    stand = Dividing()
    monkeypatch.setattr(cellmodel, "delivered", stand)
    assert main(["cell-score", "--loadings", "3", "--resistances", "4"]) == 0
    result = read(home, "cell-score-trial.json")["result"]
    rows = result["rows"]
    assert len(rows) == stand.calls == 3 * 2 * 2 * 2 * (4 + 1)
    charge = {name: way["charge_rate"] for name, way in cellmodel.WAYS.items()}
    rates = dict(cellmodel.RATES)
    capacities = set()
    for row in rows:
        cell = cellmodel.Cell(loading_mAh_per_cm2=row["loading_mAh_per_cm2"])
        args = (rates[row["rate"]], row["resistance_ohm"], row["hold"], cell, charge[row["way"]])
        own = Dividing.capacity(*args)
        no_added = Dividing.capacity(args[0], 0.0, *args[2:])
        assert row["capacity_delivered_Ah"] == pytest.approx(own, rel=1e-12)
        assert row["percent"] == pytest.approx(100 * own / no_added, rel=1e-12)
        capacities.add(round(no_added, 9))
    assert len(capacities) == 3 * 2 * 2 * 2  # eight groups of its own cell, way, hold and rate


def test_7_a_trial_is_named_as_a_trial_and_holds_no_score(home, monkeypatch, capsys):
    monkeypatch.setattr(cellmodel, "delivered", StandIn())
    assert main(["cell-score", "--loadings", "2", "--resistances", "3"]) == 0
    assert not (home / "cell-score.json").exists()
    record = read(home, "cell-score-trial.json")
    result = record["result"]
    assert next(iter(result)) == "this_file"  # the first field
    assert result["this_file"] == "a trial and not the score"
    assert "score" not in result
    assert record["command"] == "errorbudget cell-score --loadings 2 --resistances 3"
    assert result["loadings"] == [2.5, 5.0]
    assert len(result["resistances"]) == 3
    assert len(result["rows"]) == 2 * 2 * 2 * 2 * 3 + 2 * 2 * 2 * 2
    assert "verdict" not in capsys.readouterr().out


def test_7_the_trial_does_not_call_score(home, monkeypatch):
    monkeypatch.setattr(cellmodel, "delivered", StandIn())

    def refuse(*args, **kwargs):
        raise AssertionError("score was called on a trial")

    monkeypatch.setattr(cellmodel, "score", refuse)
    assert main(["cell-score", "--loadings", "1", "--resistances", "2"]) == 0


def test_7_counts_above_the_rules_are_refused_and_nothing_is_written(home, monkeypatch, capsys):
    monkeypatch.setattr(cellmodel, "delivered", StandIn())
    for flags in (["--loadings", "21"], ["--resistances", "50"], ["--loadings", "0"]):
        with pytest.raises(SystemExit) as stop:
            main(["cell-score", *flags])
        assert stop.value.code == 2
    assert not home.exists() or not list(home.iterdir())


def test_7_nothing_is_written_until_the_run_has_finished(home, monkeypatch):
    seen = []

    class Watching(StandIn):
        def __call__(self, *args, **kwargs):
            seen.append(sorted(p.name for p in home.glob("*")) if home.exists() else [])
            return super().__call__(*args, **kwargs)

    monkeypatch.setattr(cellmodel, "delivered", Watching())
    assert main(["cell-score", "--loadings", "1", "--resistances", "2"]) == 0
    assert all(names == [] for names in seen)


def test_7_progress_is_printed_at_least_once_a_minute_and_says_no_percentage(
    home, monkeypatch, capsys
):
    clock = {"now": 0.0}

    class Slow(StandIn):
        def __call__(self, *args, **kwargs):
            clock["now"] += 20.0  # twenty seconds a simulation
            return super().__call__(*args, **kwargs)

    monkeypatch.setattr(cellmodel, "delivered", Slow())
    monkeypatch.setattr(cellmodel, "_clock", lambda: clock["now"])
    assert main(["cell-score", "--loadings", "1", "--resistances", "3"]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if "simulations done" in line]
    assert len(lines) >= 32 * 20 // 60  # one every minute of the 640 s run, at the least
    assert all("cells done" in line and "failed" in line for line in lines)
    assert not any("%" in line for line in lines)
    last = lines[-1]
    assert "2 of 2 cells done" in last and "32 of 32 simulations done" in last


def test_7_the_command_line_counts_are_the_rules_counts():
    from errorbudget import cli

    assert (cli.CELL_LOADINGS, cli.CELL_RESISTANCES) == (
        cellmodel.LOADING_COUNT,
        cellmodel.RESISTANCE_COUNT,
    )
    assert (cellmodel.LOADING_COUNT, cellmodel.RESISTANCE_COUNT) == (20, 49)
