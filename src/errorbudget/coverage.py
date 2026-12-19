"""How often a range holds the true total (stub: empty functions)."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Population:
    truth: np.ndarray
    model: np.ndarray
    score: np.ndarray
    source: object
    units: str = "the table's own units"


def count_holds(true_total, found):
    raise NotImplementedError


def read_population(path, coating=None):
    raise NotImplementedError


def design(score, crops):
    raise NotImplementedError


def one_repeat(population, group_of, take, k, method, seed, draws=2000):
    raise NotImplementedError


def simulate(population, group_of, take, k, method, repeats, seed, draws=2000):
    raise NotImplementedError


def coverage(population, crops, k, method, repeats, seed, draws=2000):
    raise NotImplementedError
