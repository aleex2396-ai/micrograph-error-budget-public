"""The cell model: a charge, an optional hold, a rest and a discharge with one added resistance.

The tests that need the battery-simulation package (PyBaMM) are skipped, with a stated reason,
where it is not installed; the automatic run on GitHub does not install it. Nothing here compares
the model with the stored cell.
"""

import dataclasses
import importlib.util
import subprocess
import sys
from itertools import pairwise

import numpy as np
import pytest

from errorbudget import cell as cellmodel
from errorbudget import paths

HAS_PYBAMM = importlib.util.find_spec("pybamm") is not None
needs_pybamm = pytest.mark.skipif(
    not HAS_PYBAMM, reason="PyBaMM is not installed (optional group `cell`: uv sync --group cell)"
)

SLOW, FAST = 1 / 15, 1 / 3  # the two discharge rates, as C-rates
RESISTANCES = [0.0, 0.02, 0.04, 0.06, 0.08, 0.1, 0.15, 0.2]  # ohms, six or more
CHARGE_STEPS = ("charge", "hold")


def step(result: dict, name: str) -> dict:
    return next(s for s in result["steps"] if s["name"] == name)


# ---- 1. A healthy cell loses little between a slow and a moderate discharge ----------------


@needs_pybamm
@pytest.mark.parametrize(
    ("hold", "charge"),
    [(False, FAST), (True, FAST), (True, None)],
    ids=["no hold, same charge", "hold, same charge", "hold, charge at the discharge rate"],
)
def test_1_no_resistance_loses_little_between_the_rates(hold, charge):
    """The charge is the same for both discharges, or has a hold that evens it out: without
    either, a charge at the discharge's own rate stops at a different state (see the page)."""
    slow = cellmodel.delivered(SLOW, 0.0, hold, charge_rate=charge)["capacity_delivered_Ah"]
    fast = cellmodel.delivered(FAST, 0.0, hold, charge_rate=charge)["capacity_delivered_Ah"]
    assert slow > 3.0  # a 3.4 Ah cell, so a real discharge and not a stub
    loss = 100 * (slow - fast) / slow
    assert 0 <= loss <= 3.0, f"lost {loss:.2f}% between C/15 and C/3"


# ---- 2. The resistance is in the model: the terminal voltage drops by current x resistance ---


@needs_pybamm
@pytest.mark.parametrize("rate", [FAST, SLOW])
@pytest.mark.parametrize("resistance", [0.03, 0.08])
def test_2_voltage_in_the_first_second_drops_by_current_times_resistance(rate, resistance):
    nominal = cellmodel.DEFAULT_CELL.nominal_capacity_Ah
    without = cellmodel.discharge_voltage(rate, 0.0, 3.9)
    with_r = cellmodel.discharge_voltage(rate, resistance, 3.9)
    assert without - with_r == pytest.approx(rate * nominal * resistance, abs=1e-3)


# ---- 3. Capacity delivered never rises as the resistance rises ------------------------------


@needs_pybamm
@pytest.mark.parametrize("hold", [False, True])
@pytest.mark.parametrize("rate", [SLOW, FAST])
def test_3_capacity_never_rises_with_resistance(rate, hold):
    delivered = []
    for resistance in RESISTANCES:
        result = cellmodel.delivered(rate, resistance, hold)
        assert result["complete"], (resistance, result["status"])
        delivered.append(result["capacity_delivered_Ah"])
    assert len(delivered) >= 6
    assert all(later <= earlier for earlier, later in pairwise(delivered)), delivered
    assert delivered[-1] < delivered[0] - 0.05  # and it does fall: the test is not vacuous


# ---- 4. With a hold the charge put in does not depend on the resistance; without it it falls --


HOLD_RANGE = [0.0, 0.02, 0.04, 0.06, 0.08, 0.1]  # ohms: the hold ends on its current cut-off


@needs_pybamm
def test_4_with_a_hold_the_charge_put_in_does_not_depend_on_the_resistance():
    runs = [cellmodel.delivered(FAST, r, True) for r in HOLD_RANGE]
    assert all(step(run, "hold")["ended_on"] == "current cut-off" for run in runs)
    charged = [run["capacity_charged_Ah"] for run in runs]
    assert min(charged) > 3.0
    assert (max(charged) - min(charged)) / max(charged) <= 0.01, charged


@needs_pybamm
def test_4_without_a_hold_the_charge_put_in_and_the_time_fall_as_the_resistance_rises():
    runs = [cellmodel.delivered(FAST, r, False) for r in HOLD_RANGE]
    charged = [run["capacity_charged_Ah"] for run in runs]
    seconds = [step(run, "charge")["seconds"] for run in runs]
    assert all(b < a - 0.01 for a, b in pairwise(charged)), charged
    assert all(b < a - 10 for a, b in pairwise(seconds)), seconds
    assert all(step(run, "charge")["ended_on"] == "voltage limit" for run in runs)


# ---- 5. A charge that ends at once is reported as that, with the capacity charged ----------


@needs_pybamm
def test_5_a_charge_that_ends_at_once_is_reported_as_such():
    result = cellmodel.delivered(FAST, 5.0, False)  # 5 ohm: 1.1 A x 5 ohm is far above 4.2 V
    assert result["converged"] and result["complete"]
    assert "charge ended on the voltage limit at once" in result["status"]
    assert step(result, "charge")["ended_on"] == "voltage limit at once"
    assert result["capacity_charged_Ah"] == 0.0  # a measured zero, said as one
    assert result["capacity_delivered_Ah"] is not None
    # With a hold, the cell is still charged at the limit, and that charge is counted.
    held = cellmodel.delivered(FAST, 5.0, True)
    assert step(held, "charge")["ended_on"] == "voltage limit at once"
    assert held["capacity_charged_Ah"] > 0
    # A resistance that lets the charge run for a while is not reported as at once.
    normal = cellmodel.delivered(FAST, 0.06, False)
    assert normal["status"] == "complete"
    assert step(normal, "charge")["ended_on"] == "voltage limit"


# ---- 6. A simulation that does not converge is reported as that -----------------------------


@needs_pybamm
def test_6_a_run_that_does_not_converge_is_reported_as_not_converged():
    result = cellmodel.delivered(FAST, 0.06, False, rtol=1e-30, atol=1e-30)  # impossible
    assert result["converged"] is False
    assert result["complete"] is False
    assert result["status"].startswith("not converged")
    assert result["capacity_delivered_Ah"] is None  # not 0.0
    assert result["capacity_charged_Ah"] is None
    assert result["delivered_percent_of_no_resistance"] is None


class FakeStep:
    """What the report reads of one solved step: its ending, its time and a few variables."""

    def __init__(self, termination, seconds=60.0, capacity=0.0, volts=(3.5, 3.6)):
        self.termination = termination
        self.t = np.array([0.0, seconds])
        self._variables = {
            "Discharge capacity [A.h]": np.array([0.0, capacity]),
            "Voltage [V]": np.array(volts),
        }

    def __getitem__(self, name):
        return type("Entries", (), {"entries": self._variables[name]})()


def test_6_steps_missing_after_a_failure_are_reported_not_converged():
    kinds = ["charge", "rest", "discharge"]
    charge = FakeStep("event: Voltage > 4.2 [V] [experiment]", capacity=-2.0)
    rest = FakeStep("final time")
    report = cellmodel._read_steps([charge, rest], kinds)
    assert report["status"].startswith("not converged")
    assert report["complete"] is False
    assert [s["name"] for s in report["steps"]] == ["charge", "rest"]  # what did run is kept


def test_6_a_step_ended_by_an_event_the_protocol_did_not_name_is_reported_as_stopped():
    kinds = ["charge", "rest", "discharge"]
    charge = FakeStep("event: Minimum positive particle surface concentration [mol.m-3]")
    report = cellmodel._read_steps([charge], kinds)
    assert report["status"].startswith("stopped early")
    assert report["converged"] is True and report["complete"] is False


# ---- 7. The same arguments give the same numbers ---------------------------------------------


@needs_pybamm
def test_7_the_same_arguments_give_the_same_numbers_twice():
    first = cellmodel.delivered(FAST, 0.06, True)
    second = cellmodel.delivered(FAST, 0.06, True)
    assert first == second
    # A model built afresh, not reused, gives the same numbers as the reused one.
    fresh = cellmodel.delivered(FAST, 0.06, True, reuse=False)
    again = cellmodel.delivered(FAST, 0.06, True, reuse=False)
    assert fresh == again
    assert fresh["capacity_delivered_Ah"] == pytest.approx(first["capacity_delivered_Ah"], abs=1e-6)
    assert fresh["capacity_charged_Ah"] == pytest.approx(first["capacity_charged_Ah"], abs=1e-6)


# ---- What else is promised --------------------------------------------------------------------


@needs_pybamm
def test_every_assumed_value_is_in_the_result_with_where_it_comes_from():
    result = cellmodel.delivered(FAST, 0.06, True)
    used, sources = result["used"], result["sources"]
    for name in [
        "parameter_set",
        "model",
        "nominal_capacity_Ah",
        "electrode_width_factor",
        "temperature_C",
        "rate",
        "charge_rate",
        "hold",
        "cutoff_rate",
        "rest_hours",
        "lower_limit_V",
        "upper_limit_V",
        "start",
        "hold_limit_hours",
        "rtol",
        "atol",
        "resistance_ohm",
        "pybamm_version",
        "loading_mAh_per_cm2",
        "loading_origin",
        "thickness_factor",
        "positive_electrode_thickness_m",
        "negative_electrode_thickness_m",
        "electrode_width_m",
    ]:
        assert name in used, name
        assert sources.get(name), f"no source given for {name}"
    assert used["lower_limit_V"] == 2.5 and used["upper_limit_V"] == 4.2  # the set's own
    assert used["charge_rate"] == pytest.approx(FAST)  # follows the discharge rate
    assert used["nominal_capacity_Ah"] == 3.4


@needs_pybamm
def test_the_percentage_is_of_the_same_cell_with_no_added_resistance():
    none = cellmodel.delivered(SLOW, 0.0, True)
    some = cellmodel.delivered(SLOW, 0.15, True)
    assert none["delivered_percent_of_no_resistance"] == 100.0
    assert some["capacity_delivered_no_resistance_Ah"] == none["capacity_delivered_Ah"]
    assert some["delivered_percent_of_no_resistance"] == pytest.approx(
        100 * some["capacity_delivered_Ah"] / none["capacity_delivered_Ah"]
    )


@needs_pybamm
def test_the_limits_and_the_charge_rate_are_arguments_and_are_written_into_the_result():
    result = cellmodel.delivered(
        FAST, 0.0, False, charge_rate=SLOW, lower_limit=2.8, upper_limit=4.1, rest_hours=0.5
    )
    used = result["used"]
    assert (used["charge_rate"], used["lower_limit_V"], used["upper_limit_V"]) == (SLOW, 2.8, 4.1)
    assert used["rest_hours"] == 0.5
    assert step(result, "rest")["seconds"] == pytest.approx(1800)
    assert step(result, "charge")["end_voltage_V"] == pytest.approx(4.1, abs=1e-3)
    assert step(result, "discharge")["end_voltage_V"] == pytest.approx(2.8, abs=1e-3)


@needs_pybamm
def test_a_discharge_ended_at_once_is_reported_as_such_and_not_as_a_failure():
    result = cellmodel.delivered(FAST, 5.0, False)
    assert step(result, "discharge")["ended_on"] == "voltage limit at once"
    assert "discharge ended on the voltage limit at once" in result["status"]
    assert result["capacity_delivered_Ah"] == 0.0


def test_arguments_are_checked_and_a_loading_that_is_not_a_number_above_zero_is_refused():
    with pytest.raises(ValueError, match="resistance"):
        cellmodel.delivered(FAST, -0.01, False)
    with pytest.raises(ValueError, match="rate"):
        cellmodel.delivered(0.0, 0.01, False)
    with pytest.raises(ValueError, match="limit"):
        cellmodel.delivered(FAST, 0.0, False, lower_limit=4.3, upper_limit=4.2)
    for bad in (0.0, -1.0, float("nan"), float("inf"), True, "4"):
        with pytest.raises(ValueError, match="loading"):
            cellmodel.delivered(FAST, 0.0, False, cell=cellmodel.Cell(loading_mAh_per_cm2=bad))
        with pytest.raises(ValueError, match="loading"):
            cellmodel.discharge_voltage(
                FAST, 0.0, 3.9, cell=cellmodel.Cell(loading_mAh_per_cm2=bad)
            )


def test_the_cell_is_a_frozen_description_with_the_defaults_of_the_timing_run():
    default = cellmodel.DEFAULT_CELL
    assert default == cellmodel.Cell()
    assert (default.parameter_set, default.nominal_capacity_Ah) == ("Chen2020", 3.4)
    assert default.loading_mAh_per_cm2 is None
    assert not hasattr(default, "cathode_thickness_m")  # the two coatings are not set apart
    assert not hasattr(default, "cathode_areal_loading")
    with pytest.raises(dataclasses.FrozenInstanceError):
        default.nominal_capacity_Ah = 5.0  # type: ignore[misc]


def test_importing_the_cell_module_does_not_need_the_battery_package():
    code = "import sys; sys.modules['pybamm'] = None; import errorbudget.cell"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr


@needs_pybamm
def test_cell_timing_writes_through_the_recorder_to_the_results_folder(
    tmp_path, monkeypatch, capsys
):
    from errorbudget.cli import main

    monkeypatch.setattr(paths, "RESULTS", tmp_path / "results")
    assert main(["cell-timing"]) == 0
    written = tmp_path / "results" / "cell-timing.json"
    import json

    record = json.loads(written.read_text(encoding="utf-8"))
    assert record["exit_code"] == 0
    assert record["command"] == "errorbudget cell-timing"
    assert len(record["commit"]) == 40 or record["commit"] == "unknown"
    assert len(record["output_sha256"]) == 64
    runs = record["result"]["runs"]
    assert [(r["model"], r["rate"]) for r in runs] == [
        ("SPMe", "C/15"),
        ("SPMe", "C/3"),
        ("DFN", "C/15"),
        ("DFN", "C/3"),
    ]
    assert all(r["capacity_Ah"] > 4 for r in runs)  # the 5 Ah set, from full to 3.0 V
    assert "DFN" in capsys.readouterr().out


# ---- Loadings: a cell's loading is its nominal capacity over its electrode area ---------------

THICKNESSES = ("Positive electrode thickness [m]", "Negative electrode thickness [m]")


def stand_in_run(monkeypatch, calls=None):
    """Replace the solver with a finished run that holds nothing but a capacity: what is checked
    is then what `delivered` writes down about the cell, not what the solver makes of it."""

    def run(plan, resistance, reuse):
        if calls is not None:
            calls.append((plan, resistance))
        return {
            "status": "complete",
            "converged": True,
            "complete": True,
            "capacity_charged_Ah": 3.3,
            "capacity_delivered_Ah": 3.0 - resistance,
            "steps": [],
        }

    monkeypatch.setattr(cellmodel, "_run_plan", run)


@needs_pybamm
def test_L1_a_cell_of_the_sets_own_loading_is_todays_default_cell():
    own = cellmodel.own_loading()
    assert own == pytest.approx(4.87, abs=0.01)  # 5 Ah over 1.58 m by 0.065 m, computed
    same = cellmodel.Cell(loading_mAh_per_cm2=own)
    default_values = cellmodel._parameter_values(cellmodel.DEFAULT_CELL)
    same_values = cellmodel._parameter_values(same)
    for name in (*THICKNESSES, "Electrode width [m]", "Nominal cell capacity [A.h]"):
        assert same_values[name] == pytest.approx(default_values[name], rel=1e-12), name
    # and the model gives the same capacity (the one comparison of two real runs: a few seconds)
    first = cellmodel.delivered(FAST, 0.0, False)
    second = cellmodel.delivered(FAST, 0.0, False, cell=same)
    assert second["complete"]
    assert second["capacity_delivered_Ah"] == pytest.approx(
        first["capacity_delivered_Ah"], rel=2 * cellmodel.RTOL
    )
    assert second["used"]["thickness_factor"] == 1.0


@needs_pybamm
def test_L2_half_the_loading_halves_both_coatings_and_doubles_the_width(monkeypatch):
    stand_in_run(monkeypatch)
    own = cellmodel.own_loading()
    plain = cellmodel.delivered(FAST, 0.0, False)["used"]
    half = cellmodel.delivered(FAST, 0.0, False, cell=cellmodel.Cell(loading_mAh_per_cm2=own / 2))
    used, sources = half["used"], half["sources"]
    assert used["loading_mAh_per_cm2"] == pytest.approx(own / 2)
    assert used["thickness_factor"] == pytest.approx(0.5)
    assert used["positive_electrode_thickness_m"] == pytest.approx(
        0.5 * plain["positive_electrode_thickness_m"]
    )
    assert used["negative_electrode_thickness_m"] == pytest.approx(
        0.5 * plain["negative_electrode_thickness_m"]
    )
    assert used["electrode_width_m"] == pytest.approx(2 * plain["electrode_width_m"])
    # nominal capacity 3.4 Ah by the definition: loading (mAh/cm2) x area (cm2) / 1000
    area_cm2 = used["electrode_width_m"] * used["electrode_height_m"] * 1e4
    assert used["loading_mAh_per_cm2"] * area_cm2 / 1000 == pytest.approx(3.4)
    assert used["nominal_capacity_Ah"] == 3.4
    assert "project's assumption" in used["loading_origin"]
    assert "paper gives none" in used["loading_origin"]
    for name in (
        "loading_mAh_per_cm2",
        "thickness_factor",
        "positive_electrode_thickness_m",
        "negative_electrode_thickness_m",
        "electrode_width_m",
        "electrode_height_m",
    ):
        assert sources.get(name), name
    assert "assumption" in sources["loading_mAh_per_cm2"]
    # nothing else of the set changed
    assert used["lower_limit_V"] == plain["lower_limit_V"] == 2.5
    assert used["upper_limit_V"] == plain["upper_limit_V"] == 4.2
    # the default cell says it is the set's own loading
    assert plain["thickness_factor"] == 1.0
    assert plain["loading_mAh_per_cm2"] == pytest.approx(own)
    assert "parameter set's own" in plain["loading_origin"]


@needs_pybamm
def test_L2_both_coatings_reach_the_model(monkeypatch):
    own = cellmodel.own_loading()
    values = cellmodel._parameter_values(cellmodel.Cell(loading_mAh_per_cm2=own * 0.6))
    plain = cellmodel._parameter_values(cellmodel.DEFAULT_CELL)
    for name in THICKNESSES:
        assert values[name] == pytest.approx(0.6 * plain[name])


@needs_pybamm
def test_L8_a_cell_of_another_loading_runs_and_gives_100_at_no_added_resistance():
    """The one real simulation of a non-default loading (a few seconds)."""
    result = cellmodel.delivered(
        FAST, 0.0, False, cell=cellmodel.Cell(loading_mAh_per_cm2=cellmodel.loadings()[0])
    )
    assert result["converged"] and result["complete"], result["status"]
    assert result["delivered_percent_of_no_resistance"] == 100.0
    assert result["capacity_delivered_Ah"] > 2.5  # a 3.4 Ah cell, so a real discharge


@needs_pybamm
def test_L_a_percentage_can_be_taken_of_a_run_already_made(monkeypatch):
    """With the zero-resistance run given, it is not run again; the number is the same."""
    calls: list = []
    stand_in_run(monkeypatch, calls)
    bare = cellmodel.delivered(FAST, 0.0, True)
    assert len(calls) == 1
    again = cellmodel.delivered(FAST, 0.5, True, bare=bare)
    assert len(calls) == 2  # one more run, not two
    assert again["delivered_percent_of_no_resistance"] == pytest.approx(100 * 2.5 / 3.0)
    assert again["capacity_delivered_no_resistance_Ah"] == 3.0
    other = cellmodel.delivered(SLOW, 0.0, True)
    with pytest.raises(ValueError, match="same"):
        cellmodel.delivered(FAST, 0.5, True, bare=other)  # not the same rate
    with pytest.raises(ValueError, match="zero"):
        cellmodel.delivered(FAST, 0.5, True, bare=again)  # not run with no added resistance


@needs_pybamm
@pytest.mark.parametrize("bad", [True, False])
def test_L_a_boolean_is_not_a_resistance(monkeypatch, bad):
    calls: list = []
    stand_in_run(monkeypatch, calls)
    with pytest.raises(ValueError, match="resistance"):
        cellmodel.delivered(FAST, bad, False)
    assert calls == []  # refused before anything ran


@needs_pybamm
@pytest.mark.parametrize(
    ("name", "other"),
    [
        ("parameter_set", "Marquis2019"),
        ("rtol", 1e-6),
        ("atol", 1e-9),
        ("hold_limit_hours", 5.0),
    ],
)
def test_L_a_run_made_with_another_parameter_set_tolerance_or_hold_limit_is_not_reused(
    monkeypatch, name, other
):
    stand_in_run(monkeypatch)
    bare = cellmodel.delivered(FAST, 0.0, True)
    assert cellmodel.delivered(FAST, 0.5, True, bare=bare)["complete"]  # its own: taken
    assert bare["used"][name] != other
    changed = {**bare, "used": {**bare["used"], name: other}}
    with pytest.raises(ValueError, match="same"):
        cellmodel.delivered(FAST, 0.5, True, bare=changed)


# ---- Two refusals carried from the check of the cell model ------------------------------------


@needs_pybamm
def test_R9_an_upper_limit_above_the_sets_own_is_refused():
    with pytest.raises(ValueError, match=r"upper limit.*4\.5.*4\.2"):
        cellmodel.delivered(FAST, 0.0, False, upper_limit=4.5)


@pytest.mark.parametrize("bad", [True, False])
def test_R9_a_boolean_is_not_a_rate(bad):
    with pytest.raises(ValueError, match="rate"):
        cellmodel.delivered(bad, 0.0, False)
    with pytest.raises(ValueError, match="charge_rate"):
        cellmodel.delivered(FAST, 0.0, False, charge_rate=bad)
