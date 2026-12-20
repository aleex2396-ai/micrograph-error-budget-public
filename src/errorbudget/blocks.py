"""A section's labels as one picture, measured in separate blocks."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from errorbudget.cracks import Tile
from errorbudget.measure import DEFAULT_LENGTH


@dataclass(frozen=True)
class Block:
    top: int
    bottom: int
    left: int
    right: int
    share: float | None = None


@dataclass(frozen=True)
class Layout:
    blocks: tuple[Block, ...]
    dropped: tuple[Block, ...]
    left: int
    right: int
    leftover: int


@dataclass(frozen=True)
class LabelPicture:
    classes: np.ndarray
    labelled: np.ndarray
    covered_more_than_once: int
    labels_differ: int


@dataclass(frozen=True)
class Spread:
    blocks: int
    mean: float | None
    sd: float | None
    sd_over_root_n: float | None
    share_of_mean: float | None
    why: str | None


def label_picture(
    tiles: Sequence[Tile],
    mask_of: Callable[[Tile], np.ndarray] | None = None,
    shape: tuple[int, int] | None = None,
) -> LabelPicture:
    raise NotImplementedError


def marks_picture(
    tiles: Sequence[Tile],
    reader: Callable[[np.ndarray], np.ndarray],
    image_of: Callable[[Tile], np.ndarray] | None = None,
    shape: tuple[int, int] | None = None,
) -> LabelPicture:
    raise NotImplementedError


def layout(labelled: np.ndarray, width: int, top: int, bottom: int, min_share: float) -> Layout:
    raise NotImplementedError


def measure_blocks(
    picture: "np.ndarray | LabelPicture",
    blocks: Sequence[Block],
    nm_per_px: float,
    length: str = DEFAULT_LENGTH,
) -> dict:
    raise NotImplementedError


def column(result: dict, name: str, quantity: str) -> list[float]:
    raise NotImplementedError


def spread(values: Sequence[float]) -> Spread:
    raise NotImplementedError
