"""One error budget per measurement: count, length and area of each crack class, a line per source.

Empty functions: the tests are written first.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

MEASURES = ("count", "length", "area")
KEYS = {"count": "count", "length": "length_nm", "area": "area_nm2"}
RANDOM, BIAS, NOT_MEASURED = "random", "bias", "not measured"
KINDS = (RANDOM, BIAS, NOT_MEASURED)

NAME_AREA = "area imaged"
NAME_MODEL = "segmentation, model against labels"
NAME_SEEDS = "segmentation, between seeds"
NAME_EDGES = "label edges"
NAME_QUALITY = "image quality, one step coarser"
STATED = ()


@dataclass(frozen=True)
class Line:
    measure: str
    crack: str
    name: str
    kind: str
    value: float | None
    samples: int | None
    source: str
    setting: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class Combined:
    value: float | None
    words: str | None
    random: tuple[str, ...]
    bias: tuple[tuple[str, float], ...]
    not_measured: tuple[str, ...]


@dataclass(frozen=True)
class Budget:
    lines: tuple[Line, ...]
    classes: tuple[str, ...]
    blocks: int
    seeds: tuple[int, ...]


def area_imaged(values: Sequence[float], measure: str, crack: str) -> Line:
    raise NotImplementedError


def model_against_labels(
    label_total: float, model_total: float, measure: str, crack: str, seed: int, samples: int
) -> Line:
    raise NotImplementedError


def between_seeds(totals: Sequence[float], measure: str, crack: str) -> Line:
    raise NotImplementedError


def edge_lines(edge: dict, measure: str, crack: str) -> list[Line]:
    raise NotImplementedError


def image_quality(found: dict | None, how: str, measure: str, crack: str) -> Line:
    raise NotImplementedError


def stated_lines(measure: str, crack: str) -> list[Line]:
    raise NotImplementedError


def combine(lines: Sequence[Line]) -> Combined:
    raise NotImplementedError


def build(
    label_blocks: dict,
    seed_blocks: dict[int, dict],
    edge: dict,
    coarse: dict | None,
    how: str = "average",
) -> Budget:
    raise NotImplementedError


def table(budget: Budget) -> str:
    raise NotImplementedError


def result(budget: Budget) -> dict:
    raise NotImplementedError


def run(
    section: str,
    width: int,
    top: int,
    bottom: int,
    share: float,
    seeds: Sequence[int],
    length: str = "2026-12-18",
    results: Path | None = None,
    **hooks,
) -> dict:
    raise NotImplementedError
