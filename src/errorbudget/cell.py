"""A cell model: a charge, an optional hold, a rest and a discharge, with one added resistance.

`delivered` asks how much charge a cell gives out in a discharge after a stated charge, when a
resistance is added in series with the whole cell, the same in charge and in discharge. It scores
nothing and fits nothing. The page `docs/failed-cell.md` lists every assumed value and where it
comes from; every value used is also written into each result.

The model is the Doyle-Fuller-Newman model of PyBaMM with its Chen2020 parameter set (an LG M50
cell with a nickel-rich cathode), rescaled to a nominal capacity, kept at 25 degrees C. It is not
the pouch cell that was imaged. The added resistance is the model's own series ("contact")
resistance option, so the solver sees it in the charge and in the discharge: the terminal voltage
is current times resistance lower in discharge and higher in charge, and the voltage limits act on
that terminal voltage.

A cell's loading is its nominal capacity divided by its electrode area, in mAh per square
centimetre. A cell of another loading has both coating thicknesses scaled together and its
electrode width set so that it is still 3.4 Ah (`Cell`, `loadings`). The scoring of Prediction 4
(`lands`, `holds_for_cell`, `score`) and the command that makes its whole table (`grid`, run as
`errorbudget cell-score`) are at the end; they follow `docs/analysis-plan.md`, section 6, and the
scoring functions work on tables of percentages, with no simulation inside.

PyBaMM is imported only when a simulation is run, so this module imports without it.
"""

import math
import time
from dataclasses import dataclass
from functools import lru_cache

MODEL = "Doyle-Fuller-Newman (pybamm.lithium_ion.DFN), isothermal"
TEMPERATURE_C = 25.0
RESISTANCE = "Contact resistance [Ohm]"
CHARGED, HELD, RESTED, DISCHARGED = "charge", "hold", "rest", "discharge"

# Defaults of the protocol (all arguments of `delivered`).
CUTOFF_RATE = 1 / 20  # the hold ends when the current has fallen to this C-rate
REST_HOURS = 1.0
HOLD_LIMIT_HOURS = 10.0
LIMIT_FACTOR = 2.0  # a charge or discharge may run this many times its nominal time
RTOL, ATOL = 1e-4, 1e-6  # the package's own defaults for its default solver (IDAKLU)
PERIOD = "1 minute"  # how often a step's variables are recorded

SOURCES = {
    "model": "chosen for this project; the full model of the package, not a reduced one",
    "pybamm_version": "the installed package",
    "parameter_set": "the package's published set for an LG M50 cell (Chen2020); "
    "not the imaged cell",
    "nominal_capacity_Ah": "the stored cell's rating (3.4 Ah, from the dataset paper, as cited in "
    "docs/label-record.md); the electrode width is set so that the cell is this by the "
    "definition of its loading (the set's own 5 Ah becomes this)",
    "parameter_set_nominal_capacity_Ah": "the parameter set (Chen2020)",
    "loading_mAh_per_cm2": "nominal capacity / electrode area (the set's electrode width times its "
    "electrode height), in mAh per square centimetre: the argument, which is this project's "
    "assumption (the paper gives no loading); the parameter set's own when none is given",
    "loading_origin": "whose the loading is",
    "parameter_set_loading_mAh_per_cm2": "the parameter set: its nominal capacity / (its electrode "
    "width times its electrode height)",
    "thickness_factor": "loading / the parameter set's own loading; both coating thicknesses are "
    "multiplied by it",
    "positive_electrode_thickness_m": "the set's own value times thickness_factor",
    "negative_electrode_thickness_m": "the set's own value times thickness_factor",
    "electrode_height_m": "the parameter set's own value",
    "electrode_width_m": "nominal capacity / (loading x electrode height), so that the cell is the "
    "nominal capacity by the definition of the loading",
    "electrode_width_factor": "electrode_width_m / the set's own electrode width",
    "temperature_C": "assumed: 25 degrees C, isothermal (ambient and initial temperature)",
    "resistance_ohm": "the argument: ohms in series with the whole cell, the same in charge and "
    "discharge, set through the model's own series-resistance option",
    "rate": "the argument: the discharge, as a C-rate of the nominal capacity",
    "charge_rate": "assumed: the same C-rate as the discharge unless given; "
    "how the stored cell was charged is not published",
    "hold": "the argument: hold at the upper limit before the rest, or not",
    "cutoff_rate": "assumed: the hold ends at C/20 (the stored cell's is not published)",
    "rest_hours": "assumed: one hour",
    "lower_limit_V": "the parameter set's own lower limit unless given; the real cell's limits "
    "during its tests are not published",
    "upper_limit_V": "the parameter set's own upper limit unless given (the set is not valid up to "
    "4.35 V, the real cell's rating)",
    "start": "assumed: an empty cell, at rest in equilibrium with the voltage of the lower limit",
    "charge_limit_hours": "assumed: twice the nominal time of the charge, as the package's default",
    "hold_limit_hours": "assumed: ten hours",
    "discharge_limit_hours": "assumed: twice the nominal time of the discharge, as the package's "
    "default",
    "rtol": "the package's default for its default solver",
    "atol": "the package's default for its default solver",
    "sampling": "assumed: variables recorded every minute; a step's end is found exactly",
}


@dataclass(frozen=True)
class Cell:
    """What cell is simulated.

    `loading_mAh_per_cm2` is the cell's nominal capacity divided by its electrode area (the set's
    electrode width times its electrode height). A cell of loading L has both coating thicknesses
    multiplied by L over the parameter set's own loading and its electrode width set so that its
    nominal capacity is `nominal_capacity_Ah`. None means the parameter set's own thicknesses,
    with the width rescaled to the nominal capacity: the cell of the earlier pieces.
    """

    parameter_set: str = "Chen2020"
    nominal_capacity_Ah: float = 3.4
    loading_mAh_per_cm2: float | None = None


DEFAULT_CELL = Cell()


@dataclass(frozen=True)
class Plan:
    """Everything that shapes one simulation except the resistance."""

    cell: Cell
    rate: float
    charge_rate: float
    hold: bool
    cutoff_rate: float
    rest_hours: float
    lower: float
    upper: float
    hold_limit_hours: float
    rtol: float
    atol: float

    @property
    def kinds(self) -> list[str]:
        return [CHARGED, *([HELD] if self.hold else []), RESTED, DISCHARGED]


def _positive(name: str, value: float) -> None:
    if isinstance(value, bool) or not (
        isinstance(value, int | float) and math.isfinite(value) and value > 0
    ):
        raise ValueError(f"{name} must be a number above zero, not {value!r}")


def _check_cell(cell: Cell) -> None:
    _positive("nominal capacity", cell.nominal_capacity_Ah)
    if cell.loading_mAh_per_cm2 is not None:
        _positive("loading (mAh per square centimetre)", cell.loading_mAh_per_cm2)


def _set_loading(capacity_Ah: float, width_m: float, height_m: float) -> float:
    """Nominal capacity over electrode area, in mAh per square centimetre."""
    return capacity_Ah * 1000.0 / (width_m * height_m * 1e4)


def own_loading(parameter_set: str = "Chen2020") -> float:
    """The parameter set's own loading: its nominal capacity over its electrode area (mAh/cm2)."""
    import pybamm

    values = pybamm.ParameterValues(parameter_set)
    return _set_loading(
        float(values["Nominal cell capacity [A.h]"]),
        float(values["Electrode width [m]"]),
        float(values["Electrode height [m]"]),
    )


@lru_cache(maxsize=8)
def _facts(cell: Cell) -> dict:
    """What the parameter set says, and what the cell's loading makes of it."""
    import pybamm

    values = pybamm.ParameterValues(cell.parameter_set)
    own = float(values["Nominal cell capacity [A.h]"])
    width, height = float(values["Electrode width [m]"]), float(values["Electrode height [m]"])
    set_loading = _set_loading(own, width, height)
    if cell.loading_mAh_per_cm2 is None:
        loading, new_width = set_loading, width * (cell.nominal_capacity_Ah / own)
    else:
        loading = float(cell.loading_mAh_per_cm2)
        # area (cm2) = capacity (mAh) / loading; width = area / height (in metres)
        new_width = cell.nominal_capacity_Ah * 1000.0 / loading / 1e4 / height
    factor = loading / set_loading
    return {
        "parameter_set_nominal_capacity_Ah": own,
        "parameter_set_loading_mAh_per_cm2": set_loading,
        "loading_mAh_per_cm2": loading,
        "loading_origin": "the parameter set's own"
        if cell.loading_mAh_per_cm2 is None
        else "this project's assumption (the paper gives none)",
        "thickness_factor": factor,
        "positive_electrode_thickness_m": float(values["Positive electrode thickness [m]"])
        * factor,
        "negative_electrode_thickness_m": float(values["Negative electrode thickness [m]"])
        * factor,
        "electrode_height_m": height,
        "electrode_width_factor": new_width / width,
        "electrode_width_m": new_width,
        "lower_limit_V": float(values["Lower voltage cut-off [V]"]),
        "upper_limit_V": float(values["Upper voltage cut-off [V]"]),
    }


def _parameter_values(cell: Cell):
    import pybamm

    facts = _facts(cell)
    values = pybamm.ParameterValues(cell.parameter_set)
    kelvin = 273.15 + TEMPERATURE_C
    values.update(
        {
            "Electrode width [m]": facts["electrode_width_m"],
            "Positive electrode thickness [m]": facts["positive_electrode_thickness_m"],
            "Negative electrode thickness [m]": facts["negative_electrode_thickness_m"],
            "Nominal cell capacity [A.h]": cell.nominal_capacity_Ah,
            "Current function [A]": cell.nominal_capacity_Ah,
            "Ambient temperature [K]": kelvin,
            "Initial temperature [K]": kelvin,
            RESISTANCE: "[input]",
        }
    )
    return values


def _model():
    import pybamm

    return pybamm.lithium_ion.DFN(options={"contact resistance": "true"})


def _solver(rtol: float, atol: float):
    import pybamm

    return pybamm.IDAKLUSolver(rtol=rtol, atol=atol)


def _steps(plan: Plan) -> tuple:
    import pybamm

    hours = 3600.0
    steps = [
        pybamm.step.c_rate(
            -plan.charge_rate,
            termination=f"{plan.upper} V",
            duration=LIMIT_FACTOR / plan.charge_rate * hours,
            period=PERIOD,
        )
    ]
    if plan.hold:
        steps.append(
            pybamm.step.voltage(
                plan.upper,
                termination=f"{plan.cutoff_rate}C",
                duration=plan.hold_limit_hours * hours,
                period=PERIOD,
            )
        )
    steps.append(pybamm.step.rest(duration=plan.rest_hours * hours, period=PERIOD))
    steps.append(
        pybamm.step.c_rate(
            plan.rate,
            termination=f"{plan.lower} V",
            duration=LIMIT_FACTOR / plan.rate * hours,
            period=PERIOD,
        )
    )
    return tuple(steps)  # one cycle, so that a step that cannot start is shown as empty


def _build(plan: Plan):
    import pybamm

    return pybamm.Simulation(
        _model(),
        parameter_values=_parameter_values(plan.cell),
        experiment=pybamm.Experiment([_steps(plan)]),
        solver=_solver(plan.rtol, plan.atol),
    )


@lru_cache(maxsize=16)
def _built(plan: Plan):
    return _build(plan)


def _solve(plan: Plan, resistance: float, reuse: bool) -> list:
    """The solved steps of one run, in order; a step that cannot start is an empty solution."""
    simulation = _built(plan) if reuse else _build(plan)
    solution = simulation.solve(
        initial_soc=f"{plan.lower} V", inputs={RESISTANCE: float(resistance)}
    )
    return list(solution.cycles[0].steps)


def _ending(termination: str, kind: str) -> str:
    """Say in words what ended a step."""
    if termination.startswith("Event exceeded in initial conditions"):
        return "current cut-off at once" if kind == HELD else "voltage limit at once"
    if termination == "final time":
        return "end of its time" if kind == RESTED else "time limit"
    if "[experiment]" in termination:  # an event the protocol itself named
        if kind == CHARGED and "Voltage >" in termination:
            return "voltage limit"
        if kind == DISCHARGED and "Voltage <" in termination:
            return "voltage limit"
        if kind == HELD and "C-rate cut-off" in termination:
            return "current cut-off"
    return f"other event: {termination}"


def _read_step(solution, kind: str) -> dict:
    termination = str(solution.termination)
    ended = _ending(termination, kind)
    if ended.endswith("at once"):
        return {
            "name": kind,
            "ended_on": ended,
            "seconds": 0.0,
            "capacity_Ah": 0.0,
            "start_voltage_V": None,
            "end_voltage_V": None,
        }
    taken = solution["Discharge capacity [A.h]"].entries
    volts = solution["Voltage [V]"].entries
    # Discharge capacity falls in a charge; a step's capacity is what it put in or gave out.
    delta = float(taken[-1] - taken[0])
    return {
        "name": kind,
        "ended_on": ended,
        "seconds": float(solution.t[-1] - solution.t[0]),
        "capacity_Ah": -delta if kind in (CHARGED, HELD) else delta,
        "start_voltage_V": float(volts[0]),
        "end_voltage_V": float(volts[-1]),
    }


def _read_steps(solutions: list, kinds: list[str]) -> dict:
    """Turn the solved steps into numbers and a plain statement of how the run ended.

    A step that ends at once is said so; a step that is missing (the package drops the rest of
    a run after a step it could not solve, without raising) is a run that did not converge; a
    step ended by an event the protocol did not name is a run that stopped early. None of these
    is a capacity of zero.
    """
    steps = [_read_step(s, k) for s, k in zip(solutions, kinds, strict=False)]
    other = [s for s in steps if s["ended_on"].startswith("other event")]
    notes: list[str] = []
    converged = True
    if other:
        notes.append(f"stopped early: the {other[0]['name']} step ended on {other[0]['ended_on']}")
    elif len(steps) < len(kinds):
        converged = False
        notes.append(f"not converged: the {kinds[len(steps)]} step did not finish")
    else:
        for s in steps:
            if s["ended_on"] == "voltage limit at once":
                notes.append(f"{s['name']} ended on the voltage limit at once")
            elif s["ended_on"] == "current cut-off at once":
                notes.append(f"{s['name']} ended on the current cut-off at once")
            elif s["ended_on"] == "time limit":
                notes.append(f"{s['name']} ended on its time limit")
    complete = not other and len(steps) == len(kinds)
    by_name = {s["name"]: s for s in steps}
    charged = sum(by_name[k]["capacity_Ah"] for k in (CHARGED, HELD) if k in by_name)
    return {
        "status": "; ".join(notes) if notes else "complete",
        "converged": converged,
        "complete": complete,
        "capacity_charged_Ah": charged if complete else None,
        "capacity_delivered_Ah": by_name[DISCHARGED]["capacity_Ah"] if complete else None,
        "steps": steps,
    }


def _failed(message: str) -> dict:
    return {
        "status": f"not converged: {message}",
        "converged": False,
        "complete": False,
        "capacity_charged_Ah": None,
        "capacity_delivered_Ah": None,
        "steps": [],
    }


def _run_plan(plan: Plan, resistance: float, reuse: bool) -> dict:
    import pybamm

    try:
        solutions = _solve(plan, resistance, reuse)
    except pybamm.SolverError as error:
        first_line = str(error).strip().splitlines()[0][:300] if str(error).strip() else ""
        return _failed(first_line or "the solver stopped")
    return _read_steps(solutions, plan.kinds)


def _check_bare(bare: dict, plan: Plan) -> None:
    """Refuse a `bare` run that is not the same cell and protocol with no added resistance."""
    used = bare.get("used", {})
    if used.get("resistance_ohm") != 0:
        raise ValueError("`bare` must be a run with zero added resistance")
    same = (
        used.get("rate") == plan.rate
        and used.get("charge_rate") == plan.charge_rate
        and used.get("hold") == plan.hold
        and used.get("nominal_capacity_Ah") == plan.cell.nominal_capacity_Ah
        and used.get("lower_limit_V") == plan.lower
        and used.get("upper_limit_V") == plan.upper
        and used.get("cutoff_rate") == plan.cutoff_rate
        and used.get("rest_hours") == plan.rest_hours
        and used.get("loading_mAh_per_cm2") == _facts(plan.cell)["loading_mAh_per_cm2"]
        and used.get("parameter_set") == plan.cell.parameter_set
        and used.get("rtol") == plan.rtol
        and used.get("atol") == plan.atol
        and used.get("hold_limit_hours") == plan.hold_limit_hours
    )
    if not same:
        raise ValueError(
            "`bare` must be the same cell and protocol: rates, hold, limits, "
            "parameter set and tolerances"
        )


def delivered(
    rate: float,
    resistance: float,
    hold: bool,
    cell: Cell = DEFAULT_CELL,
    *,
    charge_rate: float | None = None,
    cutoff_rate: float = CUTOFF_RATE,
    rest_hours: float = REST_HOURS,
    lower_limit: float | None = None,
    upper_limit: float | None = None,
    hold_limit_hours: float = HOLD_LIMIT_HOURS,
    rtol: float = RTOL,
    atol: float = ATOL,
    reuse: bool = True,
    bare: dict | None = None,
) -> dict:
    """The capacity a cell gives out in a discharge at C-rate `rate` after a stated charge.

    The cell starts empty (at rest, at the voltage of its lower limit). It is charged at constant
    current (`charge_rate`, a C-rate; the discharge's own rate if not given) to the upper limit;
    with `hold` true it is then held at that voltage until the current has fallen to
    `cutoff_rate` (a C-rate); it rests `rest_hours`; then it is discharged at `rate` to the lower
    limit. `resistance` ohms are in series with the whole cell in every step. The limits are the
    parameter set's own unless given. `reuse` keeps the built model between calls (only the
    resistance changes); the numbers are the same without it. `bare` is the result of an earlier
    call with no added resistance and every other argument the same: its capacity is then the
    one the percentage is of, and the run with no added resistance is not made again.

    Returns plain numbers: the capacity charged and delivered in Ah (None when the run did not
    finish, never 0.0 for that), the delivered capacity as a percentage of the same cell and
    protocol with no added resistance, each step (how it ended, seconds, Ah, voltages), a
    `status`, whether the run `converged` and is `complete`, every value used (`used`) and where
    each comes from (`sources`).
    """
    _positive("rate", rate)
    if isinstance(resistance, bool) or not (
        isinstance(resistance, int | float) and math.isfinite(resistance) and resistance >= 0
    ):
        raise ValueError(f"resistance must be a number of ohms, zero or more, not {resistance!r}")
    charge = rate if charge_rate is None else charge_rate
    _positive("charge_rate", charge)
    _positive("cutoff_rate", cutoff_rate)
    _positive("rest_hours", rest_hours)
    _positive("hold_limit_hours", hold_limit_hours)
    _positive("rtol", rtol)
    _positive("atol", atol)
    _check_cell(cell)
    if None not in (lower_limit, upper_limit) and not lower_limit < upper_limit:  # type: ignore[operator]
        raise ValueError(f"the lower limit {lower_limit} V must be below the upper limit")

    facts = _facts(cell)
    lower = facts["lower_limit_V"] if lower_limit is None else float(lower_limit)
    upper = facts["upper_limit_V"] if upper_limit is None else float(upper_limit)
    if not lower < upper:
        raise ValueError(f"the lower limit {lower} V must be below the upper limit {upper} V")
    if upper > facts["upper_limit_V"]:
        raise ValueError(
            f"the upper limit {upper} V is above the parameter set's own "
            f"{facts['upper_limit_V']} V, which the set is not valid beyond"
        )
    plan = Plan(
        cell=cell,
        rate=float(rate),
        charge_rate=float(charge),
        hold=bool(hold),
        cutoff_rate=float(cutoff_rate),
        rest_hours=float(rest_hours),
        lower=lower,
        upper=upper,
        hold_limit_hours=float(hold_limit_hours),
        rtol=float(rtol),
        atol=float(atol),
    )
    if bare is not None:
        _check_bare(bare, plan)
    result = _run_plan(plan, float(resistance), reuse)

    reference = None
    if result["complete"]:
        if resistance == 0:
            reference = result["capacity_delivered_Ah"]
        elif bare is not None:
            reference = bare["capacity_delivered_Ah"]
        else:
            again = _run_plan(plan, 0.0, reuse)
            reference = again["capacity_delivered_Ah"] if again["complete"] else None
    result["capacity_delivered_no_resistance_Ah"] = reference
    result["delivered_percent_of_no_resistance"] = (
        100 * result["capacity_delivered_Ah"] / reference if reference else None
    )

    import pybamm

    result["used"] = {
        "model": MODEL,
        "pybamm_version": pybamm.__version__,
        "parameter_set": cell.parameter_set,
        "nominal_capacity_Ah": cell.nominal_capacity_Ah,
        "parameter_set_nominal_capacity_Ah": facts["parameter_set_nominal_capacity_Ah"],
        "loading_mAh_per_cm2": facts["loading_mAh_per_cm2"],
        "loading_origin": facts["loading_origin"],
        "parameter_set_loading_mAh_per_cm2": facts["parameter_set_loading_mAh_per_cm2"],
        "thickness_factor": facts["thickness_factor"],
        "positive_electrode_thickness_m": facts["positive_electrode_thickness_m"],
        "negative_electrode_thickness_m": facts["negative_electrode_thickness_m"],
        "electrode_height_m": facts["electrode_height_m"],
        "electrode_width_factor": facts["electrode_width_factor"],
        "electrode_width_m": facts["electrode_width_m"],
        "temperature_C": TEMPERATURE_C,
        "resistance_ohm": float(resistance),
        "rate": plan.rate,
        "charge_rate": plan.charge_rate,
        "hold": plan.hold,
        "cutoff_rate": plan.cutoff_rate,
        "rest_hours": plan.rest_hours,
        "lower_limit_V": plan.lower,
        "upper_limit_V": plan.upper,
        "start": "empty, at rest at the voltage of the lower limit",
        "charge_limit_hours": LIMIT_FACTOR / plan.charge_rate,
        "hold_limit_hours": plan.hold_limit_hours,
        "discharge_limit_hours": LIMIT_FACTOR / plan.rate,
        "rtol": plan.rtol,
        "atol": plan.atol,
        "sampling": PERIOD,
    }
    result["sources"] = {name: SOURCES[name] for name in result["used"]}
    return result


@lru_cache(maxsize=16)
def _built_discharge(
    cell: Cell, rate: float, seconds: float, start: float, rtol: float, atol: float
):
    import pybamm

    step = pybamm.step.c_rate(rate, duration=seconds, period="1 second")
    return pybamm.Simulation(
        _model(),
        parameter_values=_parameter_values(cell),
        experiment=pybamm.Experiment([step]),
        solver=_solver(rtol, atol),
    )


def discharge_voltage(
    rate: float,
    resistance: float,
    start_voltage: float,
    cell: Cell = DEFAULT_CELL,
    *,
    seconds: float = 1.0,
) -> float:
    """The terminal voltage `seconds` into a discharge at C-rate `rate`, from a cell at rest at
    `start_voltage` (its open-circuit voltage), with `resistance` ohms in series.

    The same cell, the same state and the same current for any resistance, so the difference
    between two resistances is what the resistance alone does to the terminal voltage.
    """
    _positive("rate", rate)
    _positive("seconds", seconds)
    _check_cell(cell)
    if not (math.isfinite(resistance) and resistance >= 0):
        raise ValueError(f"resistance must be a number of ohms, zero or more, not {resistance!r}")
    import numpy as np

    simulation = _built_discharge(
        cell, float(rate), 10.0 * seconds, float(start_voltage), RTOL, ATOL
    )
    solution = simulation.solve(
        initial_soc=f"{start_voltage} V", inputs={RESISTANCE: float(resistance)}
    )
    step = solution.cycles[0].steps[0]
    return float(
        np.interp(
            seconds,
            step["Time [s]"].entries - step["Time [s]"].entries[0],
            step["Voltage [V]"].entries,
        )
    )


# ---- The timing run (`errorbudget cell-timing`) ----------------------------------------------

WINDOW = "Discharge at {rate} until 3.0 V"


def discharge(model: str, rate: str) -> dict:
    """Time one discharge from full of the parameter set as it is (5 Ah, no added resistance)."""
    import pybamm

    kind = {"SPMe": pybamm.lithium_ion.SPMe, "DFN": pybamm.lithium_ion.DFN}[model]
    start = time.perf_counter()
    run = pybamm.Simulation(
        kind(),
        parameter_values=pybamm.ParameterValues("Chen2020"),
        experiment=pybamm.Experiment([WINDOW.format(rate=rate)], period="1 minute"),
    ).solve(initial_soc=1.0)
    return {
        "model": model,
        "rate": rate,
        "seconds": round(time.perf_counter() - start, 2),
        "capacity_Ah": round(float(run["Discharge capacity [A.h]"].entries[-1]), 5),
        "end_V": round(float(run["Voltage [V]"].entries[-1]), 3),
    }


def timing() -> dict:
    """Two models at two rates, the machine and the package version (to be recorded)."""
    import platform

    import pybamm

    runs = [discharge(m, r) for m in ("SPMe", "DFN") for r in ("C/15", "C/3")]
    return {"pybamm": pybamm.__version__, "machine": platform.processor(), "runs": runs}


# ---- Prediction 4: the loadings, the scoring and the table (`errorbudget cell-score`) ----------

RULE = "docs/analysis-plan.md, section 6"
LOADING_RANGE, LOADING_COUNT = (2.5, 5.0), 20  # mAh per square centimetre: an assumption
RESISTANCE_RANGE, RESISTANCE_COUNT = (0.01, 3.0), 49  # ohms, in equal ratio steps
SLOW, FAST = "C/15", "C/3"
RATES = ((SLOW, 1 / 15), (FAST, 1 / 3))
SLOW_BAND, FAST_BAND = (69.0, 79.0), (0.0, 9.0)  # percent of the same cell with no added resistance
CELLS_NEEDED = 15  # of the twenty, under each way of charging
FAILED_LIMIT = 0.05  # more failed rows than this share and the command exits with a code of 1
NO_HOLD, HOLD = "no_hold", "hold"
SENTENCE = (
    "the answer depends on the charge current as well as on the hold, and the paper gives neither"
)
WAYS = {
    "own-rate": {
        "charge_rate": None,
        "says": "each discharge follows a charge at that discharge's own current (the model's "
        "default)",
    },
    "fixed-c3": {
        "charge_rate": 1 / 3,
        "says": "both discharges follow the same charge, at C/3",
    },
}
RULE_PROTOCOL = {  # typed from the rule, and compared with what every run says it used
    "cutoff_rate": 1 / 20,
    "rest_hours": 1.0,
    "lower_limit_V": 2.5,
    "upper_limit_V": 4.2,
    "temperature_C": 25.0,
}


def _clock() -> float:
    return time.monotonic()


def _spaced(first: float, last: float, count: int, ratio: bool) -> list[float]:
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError(f"the count must be a whole number of one or more, not {count!r}")
    if count == 1:
        return [first]
    if ratio:
        values = [first * (last / first) ** (i / (count - 1)) for i in range(count)]
    else:
        values = [first + (last - first) * i / (count - 1) for i in range(count)]
    values[-1] = last  # both ends are exactly the ends of the rule
    return values


def loadings(count: int = LOADING_COUNT) -> list[float]:
    """The cells' loadings, mAh per square centimetre: 2.5 to 5.0 in equal steps, both ends in.

    `count` below the rule's twenty is for a trial (one is the first value alone)."""
    return _spaced(*LOADING_RANGE, count, ratio=False)


def resistances(count: int = RESISTANCE_COUNT) -> list[float]:
    """The added resistances, ohms: 0.01 to 3 in equal ratio steps, both ends in.

    `count` below the rule's forty-nine is for a trial (one is the first value alone)."""
    return _spaced(*RESISTANCE_RANGE, count, ratio=True)


def _within(value, band: tuple[float, float]) -> bool:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False  # a missing percentage (None) is not within anything
    return band[0] <= value <= band[1]  # both ends in, unrounded; nan is within nothing


def lands(slow, fast) -> bool:
    """One resistance lands when the percentage at C/15 is within 69 to 79 and the percentage at
    C/3 within 0 to 9, both ends included, compared unrounded. A missing one does not land."""
    return _within(slow, SLOW_BAND) and _within(fast, FAST_BAND)


def _check_table(table: dict) -> None:
    count = len(table["resistances"])
    for hold in (NO_HOLD, HOLD):
        for rate in (SLOW, FAST):
            if len(table[hold][rate]) != count:
                raise ValueError(
                    f"the table has {count} resistances but {len(table[hold][rate])} percentages "
                    f"at {rate} ({hold})"
                )


def landing(table: dict, hold: str) -> list[float]:
    """The resistances of one cell's table that land, `hold` being "no_hold" or "hold".

    A table is `{"resistances": [...], "no_hold": {"C/15": [...], "C/3": [...]}, "hold": {...}}`,
    the percentages (None for a run with no result) in the order of the resistances. A resistance
    lands only if the same one lands at both rates."""
    if hold not in (NO_HOLD, HOLD):
        raise ValueError(f"which of {NO_HOLD!r} or {HOLD!r}, not {hold!r}")
    _check_table(table)
    return [
        r
        for r, slow, fast in zip(
            table["resistances"], table[hold][SLOW], table[hold][FAST], strict=True
        )
        if lands(slow, fast)
    ]


def holds_for_cell(table: dict) -> bool:
    """For one cell under one way of charging: some resistance lands without a hold and none
    lands with one."""
    return bool(landing(table, NO_HOLD)) and not landing(table, HOLD)


def score(tables: dict[str, list[dict]]) -> dict:
    """Score Prediction 4 by the rule (`docs/analysis-plan.md`, section 6): `tables` holds, under
    each of the two ways of charging, the tables of the twenty cells. Under one way the prediction
    holds when it holds for at least 15 of the 20 cells; it is met only if it holds under both."""
    if set(tables) != set(WAYS):
        raise ValueError(
            f"the rule has two ways of charging, {' and '.join(WAYS)}; got {sorted(tables)}"
        )
    ways: dict[str, dict] = {}
    for name in WAYS:
        cells = tables[name]
        if len(cells) != LOADING_COUNT:
            raise ValueError(
                f"the rule is for twenty cells under each way of charging; {name} has {len(cells)}"
            )
        if [t.get("loading") for t in cells] != loadings() or any(
            list(t["resistances"]) != resistances() for t in cells
        ):
            raise ValueError(
                f"{name}: the tables are not the rule's twenty loadings and 49 resistances"
            )
        per_cell = []
        for table in cells:
            without, with_hold = landing(table, NO_HOLD), landing(table, HOLD)
            per_cell.append(
                {
                    "loading": table.get("loading"),
                    "lands_without_hold": without,
                    "lands_with_hold": with_hold,
                    "holds": bool(without) and not with_hold,
                }
            )
        count = sum(cell["holds"] for cell in per_cell)
        ways[name] = {"cells_holding": count, "holds": count >= CELLS_NEEDED, "per_cell": per_cell}
    holds_under = [name for name, way in ways.items() if way["holds"]]
    return {
        "rule": RULE,
        "cells": LOADING_COUNT,
        "needed": CELLS_NEEDED,
        "counts": {name: way["cells_holding"] for name, way in ways.items()},
        "holds_under": holds_under,
        "verdict": "met" if len(holds_under) == len(WAYS) else "not met",
        "sentence": SENTENCE if len(holds_under) == 1 else None,
        "ways": ways,
    }


def _first_line(error: BaseException) -> str:
    text = str(error).strip()
    return (text.splitlines()[0] if text else "")[:300]


def _row(way, loading_index, loading, hold, rate, index, resistance, result, status=None) -> dict:
    return {
        "way": way,
        "loading_index": loading_index,
        "loading_mAh_per_cm2": loading,
        "hold": hold,
        "rate": rate,
        "resistance_index": index,
        "resistance_ohm": resistance,
        "status": status if result is None else result["status"],
        "converged": False if result is None else result["converged"],
        "capacity_delivered_Ah": None if result is None else result["capacity_delivered_Ah"],
        "percent": None if result is None else result["delivered_percent_of_no_resistance"],
    }


def _assert_protocol(used: dict, charge: float | None, rate: float, hold: bool) -> None:
    """The runs must be the protocol of the rule: assert it, do not assume it."""
    wanted = {**RULE_PROTOCOL, "rate": rate, "hold": hold}
    wanted["charge_rate"] = rate if charge is None else charge
    for name, value in wanted.items():
        if used.get(name) != value:
            raise RuntimeError(
                f"the run is not the protocol of the rule: {name} is {used.get(name)!r}, "
                f"the rule says {value!r}"
            )


def grid(
    loadings_count: int = LOADING_COUNT, resistances_count: int = RESISTANCE_COUNT, say=print
) -> dict:
    """Run every combination of the rule and score it: ways of charging x cells x with and
    without a hold x the two rates x resistances, and each cell's run with no added resistance.

    With fewer loadings or resistances than the rule's it is a trial: the result says so in its
    first field and `score` is not called. A run that fails or raises is a row with its status and
    no percentage, and the run goes on. Progress goes to `say` at least once a minute."""
    cell_loadings, added = loadings(loadings_count), resistances(resistances_count)
    trial = (loadings_count, resistances_count) != (LOADING_COUNT, RESISTANCE_COUNT)
    cells_total = len(cell_loadings) * len(WAYS)
    sims_total = cells_total * len(RATES) * 2 * (len(added) + 1)
    rows: list[dict] = []
    used_by_group: list[dict] = []
    seconds: list[dict] = []
    sources: dict = {}
    state = {"cells": 0, "sims": 0, "failed": 0, "said": _clock()}

    def progress(force: bool = False) -> None:
        if force or _clock() - state["said"] >= 30.0:
            state["said"] = _clock()
            say(
                f"{state['cells']} of {cells_total} cells done, "
                f"{state['sims']} of {sims_total} simulations done, {state['failed']} failed",
                flush=True,
            )

    def simulate(way, li, loading, cell, hold, rate_name, rate, index, resistance, bare):
        charge = WAYS[way]["charge_rate"]
        extra = {} if bare is None else {"bare": bare}
        where = (way, li, loading, hold, rate_name, index, resistance)
        try:
            # `delivered` is looked up here, so that a test can stand in for it
            result = delivered(rate, resistance, hold, cell, charge_rate=charge, **extra)
        except Exception as error:  # a run that fails is a row, not the end of the run
            result = None
            status = f"error: {type(error).__name__}: {_first_line(error)}"
            row = _row(*where, None, status=status)
        else:
            _assert_protocol(result["used"], charge, rate, hold)  # a wrong protocol stops the run
            row = _row(*where, result)
        rows.append(row)
        state["sims"] += 1
        state["failed"] += row["percent"] is None
        progress()
        return result

    for li, loading in enumerate(cell_loadings):
        cell = Cell(loading_mAh_per_cm2=loading)
        for way in WAYS:
            began = _clock()
            for hold in (False, True):
                for rate_name, rate in RATES:
                    bare = simulate(way, li, loading, cell, hold, rate_name, rate, None, 0.0, None)
                    if bare is not None:
                        used_by_group.append(
                            {
                                "way": way,
                                "loading_index": li,
                                "hold": hold,
                                "rate": rate_name,
                                "used": bare["used"],
                            }
                        )
                        sources = sources or bare["sources"]
                    for index, resistance in enumerate(added):
                        simulate(
                            way, li, loading, cell, hold, rate_name, rate, index, resistance, bare
                        )
            state["cells"] += 1
            seconds.append({"way": way, "loading_index": li, "seconds": _clock() - began})
            progress(force=True)
        _built.cache_clear()  # the built models of this cell are not needed again
        _built_discharge.cache_clear()
        _facts.cache_clear()

    failed = state["failed"]
    too_many = bool(rows) and failed / len(rows) > FAILED_LIMIT
    result = {
        "this_file": "a trial and not the score"
        if trial
        else (
            "more than 5% of the runs failed; the command exited 1; not to be reported as the score"
            if too_many
            else f"the table of Prediction 4 and its score ({RULE})"
        ),
        "rule": RULE,
        "loadings": cell_loadings,
        "resistances": added,
        "rates": dict(RATES),
        "protocol": {
            **RULE_PROTOCOL,
            "ways": {name: way["says"] for name, way in WAYS.items()},
            "hold": "with a hold, a hold ends at the cut-off rate; without one, none",
        },
        "counts": {
            "cells": cells_total,
            "rows": len(rows),
            "simulations_with_resistance": sum(r["resistance_index"] is not None for r in rows),
            "simulations_without_resistance": sum(r["resistance_index"] is None for r in rows),
            "failed_rows": failed,
            "failed_share": failed / len(rows) if rows else 0.0,
        },
        "too_many_failed": too_many,
        "seconds_per_cell": seconds,
        "rows": rows,
        "used_by_group": used_by_group,
        "sources": sources,
    }
    if not trial:
        result["score"] = score(_tables(rows, cell_loadings, added))
    return result


def _tables(rows: list[dict], cell_loadings: list[float], added: list[float]) -> dict:
    """The tables `score` reads, from the rows of a run."""
    percent = {
        (r["way"], r["loading_index"], r["hold"], r["rate"], r["resistance_index"]): r["percent"]
        for r in rows
        if r["resistance_index"] is not None
    }
    return {
        way: [
            {
                "loading": loading,
                "resistances": added,
                **{
                    (HOLD if hold else NO_HOLD): {
                        rate: [percent.get((way, li, hold, rate, i)) for i in range(len(added))]
                        for rate in (SLOW, FAST)
                    }
                    for hold in (False, True)
                },
            }
            for li, loading in enumerate(cell_loadings)
        ]
        for way in WAYS
    }


# ---- The counts behind the tables of the page (`errorbudget cell-tables`) ----------------------


def _check_rows(result: dict) -> None:
    """The rows of a file of the rule: every way, cell, hold, rate and resistance once, and each
    group's run with no added resistance once. Anything else is not the table of the rule."""
    rows, added, cell_loadings = result["rows"], result["resistances"], result["loadings"]
    keys = {
        (r["way"], r["loading_index"], r["hold"], r["rate"], r["resistance_index"]) for r in rows
    }
    wanted = {
        (way, li, hold, rate, index)
        for way in WAYS
        for li in range(len(cell_loadings))
        for hold in (False, True)
        for rate, _ in RATES
        for index in (None, *range(len(added)))
    }
    if len(rows) != len(keys) or keys != wanted:
        raise ValueError(
            f"the file does not hold each of the {len(wanted)} rows of the rule once "
            f"({len(rows)} rows, {len(keys)} different)"
        )


def landing_indices(table: dict, hold: str) -> list[int]:
    """Where in `table["resistances"]` the resistances that land are (`landing` gives them)."""
    if hold not in (NO_HOLD, HOLD):
        raise ValueError(f"which of {NO_HOLD!r} or {HOLD!r}, not {hold!r}")
    _check_table(table)
    return [
        i
        for i, (slow, fast) in enumerate(zip(table[hold][SLOW], table[hold][FAST], strict=True))
        if lands(slow, fast)
    ]


def delivered_nothing(row: dict) -> bool:
    """A discharge delivered nothing when its row's capacity is exactly 0.0 Ah. A run with no
    result (no capacity) did not deliver nothing: it has no result."""
    capacity = row["capacity_delivered_Ah"]
    return not isinstance(capacity, bool) and isinstance(capacity, int | float) and capacity == 0


def summary(result: dict) -> dict:
    """The counts the tables of the page show, worked from the rows of a `cell-score` file alone
    (the file's own `score` is not read), with no simulation.

    Per way of charging: the cells for which the prediction holds, the cells in which some
    resistance lands without a hold and the cells in which some lands with one; the lowest and
    highest resistance that lands, over the cells, without and with a hold; the landings (a cell's
    resistance that lands) and, of them, those whose discharge at C/3 delivered nothing
    (`delivered_nothing` on that resistance's row at C/3). Over all rows: the rows by status, each
    split by hold, and the runs with no result (no percentage)."""
    _check_rows(result)
    rows = result["rows"]
    ohms = result["resistances"]
    c3 = {
        (r["way"], r["loading_index"], r["hold"], r["resistance_index"]): r
        for r in rows
        if r["rate"] == FAST and r["resistance_index"] is not None
    }
    found = _tables(rows, result["loadings"], ohms)
    ways: dict[str, dict] = {}
    for way, cells in found.items():
        at = {
            hold: [(li, i) for li, t in enumerate(cells) for i in landing_indices(t, hold)]
            for hold in (NO_HOLD, HOLD)
        }
        values = {hold: [ohms[i] for _, i in pairs] for hold, pairs in at.items()}
        ways[way] = {
            "cells": len(cells),
            "holds": sum(
                bool(landing_indices(t, NO_HOLD)) and not landing_indices(t, HOLD) for t in cells
            ),
            "lands_without": len({li for li, _ in at[NO_HOLD]}),
            "lands_with": len({li for li, _ in at[HOLD]}),
            "lowest_highest": {hold: (min(v), max(v)) if v else None for hold, v in values.items()},
            "landings": {hold: len(pairs) for hold, pairs in at.items()},
            "empty_at_c3": {
                hold: sum(delivered_nothing(c3[(way, li, hold == HOLD, i)]) for li, i in pairs)
                for hold, pairs in at.items()
            },
        }
    by_status: dict[str, list[int]] = {}
    for r in rows:
        counts = by_status.setdefault(r["status"], [0, 0, 0])
        counts[0] += 1
        counts[2 if r["hold"] else 1] += 1
    none = [r for r in rows if r["percent"] is None]
    return {
        "rows": len(rows),
        "ways": ways,
        "statuses": [
            (status, *counts)
            for status, counts in sorted(by_status.items(), key=lambda kv: (-kv[1][0], kv[0]))
        ],
        "no_result": (len(none), sum(not r["hold"] for r in none), sum(r["hold"] for r in none)),
    }


def read_score_file(record: dict, name: str = "cell-score.json") -> dict:
    """The `result` of a `cell-score` file, refusing a record of a run that did not finish, one
    changed after it was written, a trial and anything that holds no score."""
    from errorbudget.record import output_hash

    result = record.get("result")
    if record.get("exit_code") != 0 or not isinstance(result, dict):
        raise ValueError(f"{name} records a run that did not finish: it is not a result")
    if record.get("output_sha256") != output_hash(result):
        raise ValueError(f"{name}: its recorded hash does not match its result")
    if str(result.get("this_file", "")).startswith("a trial") or "score" not in result:
        raise ValueError(f"{name} is a trial, not the score of the rule: it holds no table")
    return result
