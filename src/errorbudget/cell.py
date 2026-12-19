"""Time a two-rate discharge of a cell model: C/15, then C/3, from full, in one experiment each.

Only the running time matters here. The parameters are a published set for another cell
(Chen2020, an LG M50 with a nickel-rich cathode), not those of the pouch cell that was imaged.
"""

import json
import platform
import time
from dataclasses import dataclass

from errorbudget.paths import RESULTS

WINDOW = "Discharge at {rate} until 3.0 V"


@dataclass(frozen=True)
class Cell:
    parameter_set: str = "Chen2020"
    nominal_capacity_Ah: float = 3.4
    cathode_thickness_m: float | None = None
    cathode_areal_loading: float | None = None


DEFAULT_CELL = Cell()


def delivered(rate, resistance, hold, cell=DEFAULT_CELL, **options):
    return {}


def discharge_voltage(rate, resistance, start_voltage, cell=DEFAULT_CELL):
    return None


def _read_steps(solutions, kinds, hi, lo):
    return {}


def discharge(model: str, rate: str) -> dict:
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


def run() -> dict:
    import pybamm

    runs = [discharge(m, r) for m in ("SPMe", "DFN") for r in ("C/15", "C/3")]
    report = {"pybamm": pybamm.__version__, "machine": platform.processor(), "runs": runs}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "cell-timing.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for line in runs:
        print(line)
    return report


if __name__ == "__main__":
    run()
