"""Correct a section's crack total with the labelled crops (skeleton, not yet written)."""

from dataclasses import dataclass

import numpy as np

LEVEL = 0.95


@dataclass(frozen=True)
class Group:
    name: str
    population: int
    drawn: int
    label: np.ndarray
    model: np.ndarray


def combine(groups, model_total: float, k: float, level: float = LEVEL) -> dict:
    raise NotImplementedError


def correct_section(section: str, k: float, folder, key_path, results=None) -> dict:
    raise NotImplementedError
