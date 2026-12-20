"""Known answers for the table commands of the scored results: `cell-tables` and `budget-tables`,
and the marker names of `label-tables` when it reads a file made with `k` 1.

No simulation, no model, no graphics card and no scoring command: every results file here is built
by hand under pytest's temporary folder, small enough to work out in the comment beside it. The
tests that put the pages beside the real results files are in `test_scored_pages.py`.
"""

import json
from pathlib import Path

import pytest

from errorbudget import budget, cell, cli, paths, tables
from errorbudget.coarse_reading import marked
from errorbudget.record import output_hash

# ---------------------------------------------------------------- a built cell-score.json
#
# Three cells (loadings 2.5, 3.0 and 5.0) and four added resistances (0.1, 0.2, 0.4 and 0.8 ohm),
# under each of the two ways of charging. Every pair of percentages is (C/15, C/3). A pair lands at
# 69 to 79 and 0 to 9, both ends in. Everything that is not named here is 100% and 50%: no landing.

LOADINGS = [2.5, 3.0, 5.0]
OHMS = [0.1, 0.2, 0.4, 0.8]
NOTHING = "discharge ended on the voltage limit at once"
FAILED = "error: RuntimeError: solver"
LAND = (74.0, 4.0)
DEAD = (75.0, 0.0)  # lands, and the discharge at C/3 delivered nothing
EDGE = (79.0, 9.0)  # on the upper edge of both bands: lands
OFF = (100.0, 50.0)

SPEC = {
    # own-rate. Cell 0: without a hold 0.2 ohm lands and 0.4 ohm lands with nothing delivered at
    # C/3; with a hold nothing lands: the prediction holds. Cell 1: without a hold 0.8 ohm lands;
    # with a hold 0.1 ohm lands (on the edges of both bands): it does not hold. Cell 2: at 0.1 ohm
    # without a hold C/15 lands and C/3 has no result: no landing, so nothing lands anywhere.
    ("own-rate", 0, False): {1: LAND, 2: DEAD},
    ("own-rate", 0, True): {},
    ("own-rate", 1, False): {3: (70.0, 8.9)},
    ("own-rate", 1, True): {0: EDGE},
    ("own-rate", 2, False): {0: (74.0, None)},
    ("own-rate", 2, True): {},
    # fixed-c3. Cell 0: nothing lands without a hold; with a hold 0.4 ohm lands with nothing
    # delivered at C/3. Cell 1: 0.1 ohm lands without a hold and nothing with one: it holds.
    # Cell 2: C/15 has no result at 0.8 ohm with a hold, and nothing lands.
    ("fixed-c3", 0, False): {},
    ("fixed-c3", 0, True): {2: DEAD},
    ("fixed-c3", 1, False): {0: LAND},
    ("fixed-c3", 1, True): {},
    ("fixed-c3", 2, False): {},
    ("fixed-c3", 2, True): {3: (None, 50.0)},
}


def row(way, li, hold, rate, index, percent, capacity, status="complete"):
    return {
        "way": way,
        "loading_index": li,
        "loading_mAh_per_cm2": LOADINGS[li],
        "hold": hold,
        "rate": rate,
        "resistance_index": index,
        "resistance_ohm": 0.0 if index is None else OHMS[index],
        "status": status,
        "converged": percent is not None,
        "capacity_delivered_Ah": capacity,
        "percent": percent,
    }


def built_rows() -> list[dict]:
    rows = []
    for (way, li, hold), landing in SPEC.items():
        for rate_at, rate in enumerate(("C/15", "C/3")):
            rows.append(row(way, li, hold, rate, None, 100.0, 3.0))
            for i in range(len(OHMS)):
                pair = landing.get(i, OFF)
                percent = pair[rate_at]
                capacity = None if percent is None else 3.0 * percent / 100
                status = "complete"
                if percent is None:
                    status = FAILED
                elif percent == 0.0:
                    status = NOTHING
                rows.append(row(way, li, hold, rate, i, percent, capacity, status))
    return rows


def built_cell(*, trial: bool = False, rows=None) -> dict:
    """A record in the layout of results/cell-score.json (or of the trial file)."""
    result = {
        "this_file": "a trial and not the score"
        if trial
        else "the table of Prediction 4 and its score (docs/analysis-plan.md, section 6)",
        "loadings": LOADINGS,
        "resistances": OHMS,
        "rows": built_rows() if rows is None else rows,
    }
    if not trial:
        result["score"] = {"verdict": "not met", "needed": 15, "cells": 3}
    return seal(result)


def seal(result: dict, exit_code: int = 0) -> dict:
    return {
        "commit": "0" * 40,
        "exit_code": exit_code,
        "output_sha256": output_hash(result),
        "result": result,
    }


def lay(folder: Path, name: str, record: dict) -> Path:
    path = folder / name
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


# ---------------------------------------------------------------- what the table counts


def test_the_rows_counted_by_status_and_the_runs_with_no_result_equal_a_hand_count():
    # 2 ways x 3 cells x 2 holds x 2 rates x (1 bare + 4 resistances) = 120 rows. Not complete:
    # own-rate cell 0 without a hold, C/3, 0.4 ohm (nothing delivered); fixed-c3 cell 0 with a
    # hold, C/3, 0.4 ohm (the same); own-rate cell 2 without a hold, C/3, 0.1 ohm (no result);
    # fixed-c3 cell 2 with a hold, C/15, 0.8 ohm (no result).
    counted = cell.summary(built_cell()["result"])
    assert counted["rows"] == 120
    assert counted["statuses"] == [
        ("complete", 116, 58, 58),
        (NOTHING, 2, 1, 1),
        (FAILED, 2, 1, 1),
    ]
    assert counted["no_result"] == (2, 1, 1)


def test_a_row_with_no_percentage_is_counted_as_no_result_whatever_its_status_says():
    rows = built_rows()
    rows[7]["percent"] = None  # a row that says "complete" and gives no percentage
    counted = cell.summary(built_cell(rows=rows)["result"])
    assert counted["no_result"][0] == 3
    assert counted["statuses"][0] == ("complete", 116, 58, 58)  # the status is counted as written


def test_the_cells_where_it_holds_and_where_something_lands_equal_a_hand_count():
    ways = cell.summary(built_cell()["result"])["ways"]
    # own-rate: holds in cell 0 only; something lands without a hold in cells 0 and 1 (cell 2's
    # C/3 has no result); something lands with a hold in cell 1
    assert ways["own-rate"]["holds"] == 1
    assert ways["own-rate"]["lands_without"] == 2
    assert ways["own-rate"]["lands_with"] == 1
    # fixed-c3: holds in cell 1 only; lands without a hold in cell 1; with a hold in cell 0
    assert ways["fixed-c3"]["holds"] == 1
    assert ways["fixed-c3"]["lands_without"] == 1
    assert ways["fixed-c3"]["lands_with"] == 1


def test_the_lowest_and_highest_resistance_that_lands_are_each_way_and_hold_across_the_cells():
    ways = cell.summary(built_cell()["result"])["ways"]
    assert ways["own-rate"]["lowest_highest"] == {"no_hold": (0.2, 0.8), "hold": (0.1, 0.1)}
    assert ways["fixed-c3"]["lowest_highest"] == {"no_hold": (0.1, 0.1), "hold": (0.4, 0.4)}


def test_a_way_with_no_landing_has_no_lowest_and_no_highest_resistance():
    rows = built_rows()
    for r in rows:
        if r["way"] == "fixed-c3" and r["resistance_index"] is not None:
            r["percent"], r["capacity_delivered_Ah"] = OFF[r["rate"] == "C/3"], 1.0
    ways = cell.summary(built_cell(rows=rows)["result"])["ways"]
    assert ways["fixed-c3"]["lowest_highest"] == {"no_hold": None, "hold": None}
    assert ways["fixed-c3"]["holds"] == 0
    assert ways["own-rate"]["holds"] == 1  # the other way is not touched


def test_a_landing_whose_discharge_at_c3_delivered_nothing_is_counted():
    ways = cell.summary(built_cell()["result"])["ways"]
    # landings are resistances that land, summed over the cells, under one way and one hold
    # own-rate without a hold: 0.2 and 0.4 (cell 0) and 0.8 (cell 1) land, one of them (0.4, with
    # a capacity of 0.0 Ah at C/3) delivered nothing; with a hold: 0.1 in cell 1, which delivered
    # 0.27 Ah (9% of 3 Ah). fixed-c3 without a hold: 0.1 in cell 1, which delivered; with a hold:
    # 0.4 in cell 0, which delivered nothing
    assert ways["own-rate"]["landings"] == {"no_hold": 3, "hold": 1}
    assert ways["own-rate"]["empty_at_c3"] == {"no_hold": 1, "hold": 0}
    assert ways["fixed-c3"]["landings"] == {"no_hold": 1, "hold": 1}
    assert ways["fixed-c3"]["empty_at_c3"] == {"no_hold": 0, "hold": 1}


def test_delivered_nothing_is_a_capacity_of_zero_and_not_a_percentage_that_rounds_to_it():
    rows = built_rows()
    for r in rows:  # the dead landing of own-rate cell 0: a tiny capacity that is still something
        if (r["way"], r["loading_index"], r["hold"], r["rate"], r["resistance_index"]) == (
            "own-rate", 0, False, "C/3", 2):  # fmt: skip
            r["capacity_delivered_Ah"] = 1e-9
            r["percent"] = 1e-7 / 3
    ways = cell.summary(built_cell(rows=rows)["result"])["ways"]
    assert ways["own-rate"]["landings"]["no_hold"] == 3
    assert ways["own-rate"]["empty_at_c3"]["no_hold"] == 0


def test_the_counts_do_not_use_the_score_the_file_holds():
    record = built_cell()
    record["result"]["score"] = {"verdict": "met", "cells": 3, "counts": {"own-rate": 3}}
    assert cell.summary(record["result"])["ways"]["own-rate"]["holds"] == 1


def test_the_landing_resistances_found_are_those_of_the_scoring_function_of_the_rule():
    result = built_cell()["result"]
    tables_ = cell._tables(result["rows"], result["loadings"], result["resistances"])
    for way, cells in tables_.items():
        found = cell.summary(result)["ways"][way]
        for hold, key in ((cell.NO_HOLD, "lands_without"), (cell.HOLD, "lands_with")):
            assert sum(bool(cell.landing(t, hold)) for t in cells) == found[key]


# ---------------------------------------------------------------- the table as it is printed


def test_the_cell_tables_equal_hand_made_ones_on_the_built_file():
    made = tables.cell_tables(built_cell()["result"])
    assert tuple(made) == tables.CELL_TABLE_NAMES
    assert made["prediction 4, cells by way of charging"] == "\n".join(
        [
            "| Way of charging | Cells | Prediction holds | Some resistance lands without a hold"
            " | Some resistance lands with a hold |",
            "| --- | --- | --- | --- | --- |",
            "| own-rate | 3 | 1 | 2 | 1 |",
            "| fixed-c3 | 3 | 1 | 1 | 1 |",
            "| Prediction 4 |  |  |  | not met |",
        ]
    )
    assert made["prediction 4, resistances that land"] == "\n".join(
        [
            "| Way of charging | Hold | Landings | Lowest resistance (ohm) |"
            " Highest resistance (ohm) |",
            "| --- | --- | --- | --- | --- |",
            "| own-rate | without | 3 | 0.200 | 0.800 |",
            "| own-rate | with | 1 | 0.100 | 0.100 |",
            "| fixed-c3 | without | 1 | 0.100 | 0.100 |",
            "| fixed-c3 | with | 1 | 0.400 | 0.400 |",
        ]
    )
    assert made["prediction 4, rows by status"] == "\n".join(
        [
            "| Status | Rows | Without a hold | With a hold |",
            "| --- | --- | --- | --- |",
            "| complete | 116 | 58 | 58 |",
            f"| {NOTHING} | 2 | 1 | 1 |",
            f"| {FAILED} | 2 | 1 | 1 |",
            "| Runs with no result (no percentage) | 2 | 1 | 1 |",
        ]
    )
    assert made["prediction 4, landings with nothing delivered at C/3"] == "\n".join(
        [
            "| Way of charging | Hold | Landings |"
            " Landings whose discharge at C/3 delivered nothing |",
            "| --- | --- | --- | --- |",
            "| own-rate | without | 3 | 1 |",
            "| own-rate | with | 1 | 0 |",
            "| fixed-c3 | without | 1 | 0 |",
            "| fixed-c3 | with | 1 | 1 |",
        ]
    )


def test_a_file_that_does_not_hold_every_row_of_the_rule_is_refused():
    rows = [r for r in built_rows() if not (r["way"] == "fixed-c3" and r["hold"])]
    with pytest.raises(ValueError, match="rows"):
        cell.summary(built_cell(rows=rows)["result"])
    twice = built_rows() + built_rows()[:1]
    with pytest.raises(ValueError, match="rows"):
        cell.summary(built_cell(rows=twice)["result"])


def test_a_way_without_a_landing_prints_none_for_its_lowest_and_highest():
    rows = built_rows()
    for r in rows:
        if r["way"] == "fixed-c3" and r["hold"] is False and r["resistance_index"] == 0:
            r["percent"], r["capacity_delivered_Ah"] = OFF[r["rate"] == "C/3"], 1.0
    shown = tables.cell_tables(built_cell(rows=rows)["result"])[
        "prediction 4, resistances that land"
    ]
    assert "| fixed-c3 | without | 0 | none | none |" in shown


# ---------------------------------------------------------------- what the command refuses


def run_cell(monkeypatch, tmp_path, record, *args):
    results = tmp_path / "results"
    results.mkdir(exist_ok=True)
    monkeypatch.setattr(paths, "RESULTS", results)
    lay(results, "cell-score.json", record)
    return cli.main(["cell-tables", *args])


def test_the_command_prints_the_marked_tables_from_the_file(monkeypatch, tmp_path, capsys):
    assert run_cell(monkeypatch, tmp_path, built_cell()) == 0
    assert capsys.readouterr().out == marked(tables.cell_tables(built_cell()["result"]))


def test_the_command_writes_nothing_into_the_results_folder(monkeypatch, tmp_path, capsys):
    run_cell(monkeypatch, tmp_path, built_cell())
    results = tmp_path / "results"
    before = {p.name: p.read_bytes() for p in results.iterdir()}
    assert cli.main(["cell-tables"]) == 0
    assert {p.name: p.read_bytes() for p in results.iterdir()} == before
    out = tmp_path / "cell.md"
    assert cli.main(["cell-tables", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == marked(tables.cell_tables(built_cell()["result"]))
    assert cli.main(["cell-tables", "--out", str(results / "cell.md")]) == 1
    assert "inside the results folder" in capsys.readouterr().err
    assert sorted(p.name for p in results.iterdir()) == sorted(before)


def test_a_trial_file_is_refused(monkeypatch, tmp_path, capsys):
    assert run_cell(monkeypatch, tmp_path, built_cell(trial=True)) == 1
    assert "trial" in capsys.readouterr().err


def test_a_file_that_is_not_a_finished_run_or_was_changed_is_refused(monkeypatch, tmp_path, capsys):
    assert run_cell(monkeypatch, tmp_path, seal({"rows": []}, exit_code=1)) == 1
    assert "did not finish" in capsys.readouterr().err
    changed = built_cell()
    changed["result"]["rows"][0]["percent"] = 99.0  # changed after it was written
    assert run_cell(monkeypatch, tmp_path, changed) == 1
    assert "hash" in capsys.readouterr().err


def test_a_missing_file_is_named_and_nothing_is_made(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    assert cli.main(["cell-tables"]) == 1
    assert "cell-score.json" in capsys.readouterr().err


def test_the_file_is_named_on_the_command_line_when_it_is_not_the_default(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    (tmp_path / "elsewhere").mkdir()
    other = lay(tmp_path / "elsewhere", "x.json", built_cell())
    assert cli.main(["cell-tables", str(other)]) == 0
    assert "<!-- table: prediction 4, cells by way of charging -->" in capsys.readouterr().out


# ---------------------------------------------------------------- a built budget file


def built_budget(
    section="initial", length="2026-12-18", table="### Count\n\n| Line | x |\n| 1 | 2 |"
):
    return seal({"section": section, "length": length, "table": table, "lines": []})


def test_the_budget_command_prints_the_table_field_of_the_named_file_between_markers(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    file = lay(tmp_path, "budget-initial.json", built_budget())
    assert cli.main(["budget-tables", str(file), "--section", "initial"]) == 0
    assert capsys.readouterr().out == (
        "<!-- table: budget, initial -->\n### Count\n\n| Line | x |\n| 1 | 2 |\n"
        "<!-- end table -->\n"
    )


def test_a_budget_of_another_length_has_the_length_in_its_marker(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    file = lay(tmp_path, "b.json", built_budget(length="2026-12-20"))
    assert (
        cli.main(["budget-tables", str(file), "--section", "initial", "--length", "2026-12-20"])
        == 0
    )
    assert capsys.readouterr().out.startswith(
        "<!-- table: budget, initial, length 2026-12-20 -->\n"
    )


def test_a_file_of_another_section_than_asked_for_is_refused(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    file = lay(tmp_path, "budget-cycled.json", built_budget(section="cycled"))
    assert cli.main(["budget-tables", str(file), "--section", "initial"]) == 1
    err = capsys.readouterr().err
    assert "cycled" in err and "initial" in err


def test_a_file_of_another_length_than_asked_for_is_refused_both_ways(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    corrected = lay(tmp_path, "a.json", built_budget(length="2026-12-20"))
    default = lay(tmp_path, "b.json", built_budget())
    assert cli.main(["budget-tables", str(corrected), "--section", "initial"]) == 1
    assert "2026-12-20" in capsys.readouterr().err
    assert (
        cli.main(["budget-tables", str(default), "--section", "initial", "--length", "2026-12-20"])
        == 1
    )
    assert "2026-12-18" in capsys.readouterr().err


def test_a_budget_that_did_not_finish_or_was_changed_or_has_no_table_is_refused(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    cut = lay(tmp_path, "cut.json", seal({"section": "initial"}, exit_code=1))
    assert cli.main(["budget-tables", str(cut), "--section", "initial"]) == 1
    assert "did not finish" in capsys.readouterr().err
    changed = built_budget()
    changed["result"]["table"] = "### Count\n\n| other |"
    file = lay(tmp_path, "changed.json", changed)
    assert cli.main(["budget-tables", str(file), "--section", "initial"]) == 1
    assert "hash" in capsys.readouterr().err
    bare = lay(tmp_path, "bare.json", seal({"section": "initial", "length": "2026-12-18"}))
    assert cli.main(["budget-tables", str(bare), "--section", "initial"]) == 1
    assert "table" in capsys.readouterr().err


def test_the_budget_command_writes_nothing_into_the_results_folder(monkeypatch, tmp_path, capsys):
    results = tmp_path / "results"
    results.mkdir()
    monkeypatch.setattr(paths, "RESULTS", results)
    file = lay(results, "budget-initial.json", built_budget())
    before = {p.name: p.read_bytes() for p in results.iterdir()}
    out = tmp_path / "b.md"
    assert cli.main(["budget-tables", str(file), "--section", "initial", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("<!-- table: budget, initial -->")
    inside = results / "b.md"
    assert cli.main(["budget-tables", str(file), "--section", "initial", "--out", str(inside)]) == 1
    assert "inside the results folder" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in results.iterdir()} == before


def test_a_section_the_project_does_not_have_is_refused_by_the_command_line(capsys):
    with pytest.raises(SystemExit):
        cli.main(["budget-tables", "x.json", "--section", "middle"])
    assert "middle" in capsys.readouterr().err


def test_the_budget_table_function_is_the_one_the_command_uses():
    record = built_budget()
    assert budget.table_marker("initial", "2026-12-18") == "budget, initial"
    assert budget.table_marker("stored", "2026-12-20") == "budget, stored, length 2026-12-20"
    assert budget.recorded_table(record, "initial", "2026-12-18") == record["result"]["table"]


# ---------------------------------------------------------------- label tables made with k = 1


def found_with(k: float) -> dict:
    return {
        "k": k,
        "method": "log-t",
        "repeats": 2000,
        "tolerances": [1.1, 1.2],
        "costs": {"wrong_accept": 20.0, "wrong_reject": 5.0, "more_imaging": 1.0},
        "prediction_3": {"scored": False, "problems": ["no run"]},
        "corrected_totals": {},
        "verdicts": [],
    }


def test_a_file_made_with_k_one_marks_its_tables_with_k_one_so_that_both_can_be_on_a_page():
    zero, one = tables.named_tables(found_with(0.0)), tables.named_tables(found_with(1.0))
    assert tuple(zero) == tables.TABLE_NAMES
    assert tuple(one) == tuple(f"{name}, k 1" for name in tables.TABLE_NAMES)
    assert not set(zero) & set(one)
    assert tables.markdown(found_with(1.0)) == marked(one)
    assert tables.markdown(found_with(0.0)) == marked(zero)
    # the text of a table does not depend on the marker
    assert list(zero.values())[1].splitlines()[0] == list(one.values())[1].splitlines()[0]
