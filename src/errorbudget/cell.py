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
    "docs/label-record.md); "
    "the set is rescaled to it by electrode width, so its own 5 Ah becomes this",
    "parameter_set_nominal_capacity_Ah": "the parameter set (Chen2020)",
    "electrode_width_m": "the set's electrode width times electrode_width_factor",
    "electrode_width_factor": "nominal capacity asked for / the set's own nominal capacity",
    "temperature_C": "assumed: 25 degrees C, isothermal (ambient and initial temperature)",
    "cathode_thickness_m": "the parameter set's own value (varying it is not built yet)",
    "cathode_areal_loading": "the parameter set's own value (varying it is not built yet)",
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
    """What cell is simulated. None means the parameter set's own value."""

    parameter_set: str = "Chen2020"
    nominal_capacity_Ah: float = 3.4
    cathode_thickness_m: float | None = None
    cathode_areal_loading: float | None = None  # its unit is fixed by the piece that uses it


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
    if not (isinstance(value, int | float) and math.isfinite(value) and value > 0):
        raise ValueError(f"{name} must be a number above zero, not {value!r}")


def _refuse_unbuilt(cell: Cell) -> None:
    if cell.cathode_thickness_m is not None:
        raise NotImplementedError(
            "varying the cathode coating thickness is not built: a thicker coating changes the "
            "capacity, so what 'nominal capacity' then means has to be decided first"
        )
    if cell.cathode_areal_loading is not None:
        raise NotImplementedError(
            "varying the cathode loading is not built: its unit and how it is set apart from "
            "the thickness have to be decided first"
        )


@lru_cache(maxsize=8)
def _facts(cell: Cell) -> dict:
    """What the parameter set says, and the rescaling to the nominal capacity."""
    import pybamm

    values = pybamm.ParameterValues(cell.parameter_set)
    own = float(values["Nominal cell capacity [A.h]"])
    factor = cell.nominal_capacity_Ah / own
    return {
        "parameter_set_nominal_capacity_Ah": own,
        "electrode_width_factor": factor,
        "electrode_width_m": float(values["Electrode width [m]"]) * factor,
        "lower_limit_V": float(values["Lower voltage cut-off [V]"]),
        "upper_limit_V": float(values["Upper voltage cut-off [V]"]),
        "cathode_thickness_m": float(values["Positive electrode thickness [m]"]),
    }


def _parameter_values(cell: Cell):
    import pybamm

    facts = _facts(cell)
    values = pybamm.ParameterValues(cell.parameter_set)
    kelvin = 273.15 + TEMPERATURE_C
    values.update(
        {
            "Electrode width [m]": facts["electrode_width_m"],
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
) -> dict:
    """The capacity a cell gives out in a discharge at C-rate `rate` after a stated charge.

    The cell starts empty (at rest, at the voltage of its lower limit). It is charged at constant
    current (`charge_rate`, a C-rate; the discharge's own rate if not given) to the upper limit;
    with `hold` true it is then held at that voltage until the current has fallen to
    `cutoff_rate` (a C-rate); it rests `rest_hours`; then it is discharged at `rate` to the lower
    limit. `resistance` ohms are in series with the whole cell in every step. The limits are the
    parameter set's own unless given. `reuse` keeps the built model between calls (only the
    resistance changes); the numbers are the same without it.

    Returns plain numbers: the capacity charged and delivered in Ah (None when the run did not
    finish, never 0.0 for that), the delivered capacity as a percentage of the same cell and
    protocol with no added resistance, each step (how it ended, seconds, Ah, voltages), a
    `status`, whether the run `converged` and is `complete`, every value used (`used`) and where
    each comes from (`sources`).
    """
    _positive("rate", rate)
    if not (isinstance(resistance, int | float) and math.isfinite(resistance) and resistance >= 0):
        raise ValueError(f"resistance must be a number of ohms, zero or more, not {resistance!r}")
    charge = rate if charge_rate is None else charge_rate
    _positive("charge_rate", charge)
    _positive("cutoff_rate", cutoff_rate)
    _positive("rest_hours", rest_hours)
    _positive("hold_limit_hours", hold_limit_hours)
    _positive("rtol", rtol)
    _positive("atol", atol)
    _positive("nominal capacity", cell.nominal_capacity_Ah)
    if None not in (lower_limit, upper_limit) and not lower_limit < upper_limit:  # type: ignore[operator]
        raise ValueError(f"the lower limit {lower_limit} V must be below the upper limit")
    _refuse_unbuilt(cell)

    facts = _facts(cell)
    lower = facts["lower_limit_V"] if lower_limit is None else float(lower_limit)
    upper = facts["upper_limit_V"] if upper_limit is None else float(upper_limit)
    if not lower < upper:
        raise ValueError(f"the lower limit {lower} V must be below the upper limit {upper} V")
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
    result = _run_plan(plan, float(resistance), reuse)

    reference = None
    if result["complete"]:
        if resistance == 0:
            reference = result["capacity_delivered_Ah"]
        else:
            bare = _run_plan(plan, 0.0, reuse)
            reference = bare["capacity_delivered_Ah"] if bare["complete"] else None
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
        "electrode_width_factor": facts["electrode_width_factor"],
        "electrode_width_m": facts["electrode_width_m"],
        "temperature_C": TEMPERATURE_C,
        "cathode_thickness_m": facts["cathode_thickness_m"],
        "cathode_areal_loading": None,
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
    _refuse_unbuilt(cell)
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
