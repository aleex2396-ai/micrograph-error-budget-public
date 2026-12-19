"""Move the edges of a label by a fraction of a pixel and measure what changes (stub)."""

import numpy as np

SCALE = 4
SHIFTS = (-1, -0.5, 0.5, 1)


def _shift_fine(fine: np.ndarray, steps: int) -> np.ndarray:
    raise NotImplementedError


def shift_edges(mask: np.ndarray, by: float) -> np.ndarray:
    raise NotImplementedError


def edge_line(labels: np.ndarray, shifts=SHIFTS, names=None) -> dict:
    raise NotImplementedError
