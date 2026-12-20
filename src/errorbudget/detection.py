"""How often is a crack whose place is known exactly still found, as image quality falls?

`detect.py` asks, for a model that never saw the section, how often it marks a real crack, a crack
drawn on a new path and a real crack's path painted elsewhere, each on the section's sharp image.
This module asks the same of the same cracks when the picture the model is handed is worse: under
each of the 18 fixed image conditions of `degrade.conditions()`, and after the whole picture was
made coarser by averaging to each of the six pixel sizes of `degrade.PIXEL_NM` and enlarged back.
Nothing here scores a prediction or sets a limit that anything depends on.

What is read, fixed before any reading. The cracks are those `detect.run` reads: the real cracks
that stand alone (`realism.stands_alone`), each with one crack drawn on a new path of the same
widths (`place.rooted_crack`) and one copied (`place.copy_of`), drawn with the same generator, in
the same order, so that at full sharpness the shares found are those of `detect.run`. The crack is
drawn into the tile at full sharpness first; then the whole tile is put under the condition
(`degrade.apply`, with the tile's own seed, `coarse_reading.tile_seed`) or coarsened and enlarged
back (`coarse_reading.at_pixel_size`), exactly as `coarse_reading.read_conditions` and Prediction
2's reading hand a picture to the model; the model then marks it. A crack is found by the rule of
the detection table: the share of the middle of its line within 3 pixels of any marked pixel
(`found_share`). Five lines are read: "real", "new", "copied", and the two drawn lines before
anything was drawn there ("new, undrawn", "copied, undrawn"), the rate of a hit by luck.

The cracks that stand alone are numbered as `detect.run` meets them. If reading every one would
take more than two hours by the count of the layout (`reading_plan`), a share of them is read, taken
by the command's seed, the same cracks under every condition, and the share is stated. The drawing
uses one generator that runs through the tiles in order, as `detect.run`'s does, so the cracks drawn
in a tile depend on the tiles met before it and on nothing else: not on the conditions read, not on
how many of the cracks are read, not on the tiles after it. The noise of a condition depends on the
command's seed and the tile alone.

This module does not import PyTorch; the reader is passed in.
"""

import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from math import floor
from pathlib import Path
from typing import NamedTuple

import numpy as np
from scipy import ndimage

from errorbudget import cracks, degrade, paths
from errorbudget.appearance import Look, Trace, traces
from errorbudget.coarse_reading import (
    GRID_FIRST,
    Reader,
    _checked,
    _holds,
    _under,
    at_pixel_size,
    limit,
    model_file,
    tile_seed,
    two,
)
from errorbudget.crops import _file_hash
from errorbudget.implant import implant
from errorbudget.place import (
    Place,
    copy_of,
    match_look,
    particle_level,
    place,
    real_widths,
    rooted_crack,
)
from errorbudget.realism import MIDDLE, stands_alone

WIDTHS = (0.0, 1.5, 2.5, 4.0, 99.0)
"""The gap-width classes, in pixels; `detect.WIDTHS` is this."""
LINES = ("real", "copied, undrawn", "copied", "new, undrawn", "new")
"""The five lines read, in the order `detect.run` lists them."""
DRAWN = ("copied", "new")
SHOWN = ("real", "new", "copied")
"""The three lines the tables show, in the order of the page: real, drawn on a new path, copied."""
ALL_WIDTHS = f"{WIDTHS[0]:g} to {WIDTHS[-1]:g} px"
BELOW = f"{WIDTHS[0]:g} to {WIDTHS[1]:g} px"

SECONDS_PER_READING = Fraction("0.24")
"""What reading one tile took on this laptop (graphics card idle), in seconds."""
READINGS_PER_CRACK = 3
"""Real and drawn on a new path and copied: three readings for each crack at each step."""
LIMIT_SECONDS = 2 * 60 * 60
"""Reading every crack that stands alone is done only if the estimate does not pass two hours."""
GRID_STEPS = 1 + len(degrade.conditions()) + len(degrade.PIXEL_NM)
"""Full sharpness, the 18 conditions and the six pixel sizes: 25."""
KEPT_ASIDE = "stored"
FILE = "detect-conditions"
"""The name of the results file, without its ending."""
TOGETHER = ("initial", "cycled")

TABLE_NAMES = (
    "detection, share found under each condition",
    "detection, limits for being found",
)
NOT_YET_READ = "Not yet read: `results/detect-conditions.json` does not exist."
NOT_FINISHED = "Not yet read: `results/detect-conditions.json` records a run that did not finish."


# ---------------------------------------------------------------- the rule of the detection table


def near_to(marked: np.ndarray) -> np.ndarray:
    """Every pixel within 3 px of a marked one."""
    return ndimage.binary_dilation(marked, iterations=3)


def share_near(near: np.ndarray, points: np.ndarray) -> float:
    """Share of the middle of a line lying on pixels of `near` (the result of `near_to`)."""
    at = np.rint(points).astype(int)
    at = at[max(len(at) // 2 - MIDDLE, 0) : len(at) // 2 + MIDDLE]
    return float(near[at[:, 0], at[:, 1]].mean())


def found_share(marked: np.ndarray, points: np.ndarray) -> float:
    """Share of the middle of a line lying within 3 px of a marked pixel."""
    return share_near(near_to(marked), points)


# ---------------------------------------------------------------- the cracks and the drawing


@dataclass(frozen=True)
class Prepared:
    """What a section's cracks are before any is drawn: as `detect.run` finds them."""

    section: str
    look: Look
    level: float
    by_tile: dict[cracks.Tile, list[Trace]]
    """The usable real cracks of each tile, in the order of the section's list of traces."""


def prepare(
    section: str,
    find: Callable | None = None,
    match: Callable | None = None,
    level: Callable | None = None,
) -> Prepared:
    """The section's real cracks with their widths, the matched look and the usual brightness.

    Reads the section's images and labels, as `detect.run` does; the stored section is not refused
    here (`detect.run` runs it), but `found_under` and `layouts` refuse it. `find`, `match` and
    `level` are `traces`, `match_look` and `particle_level` of this module unless others are given
    (`detect.run` gives its own, so that what is put in their place there is put here).
    """
    found, look = (traces if find is None else find)(section)
    look = (match_look if match is None else match)(found, look)
    found = [replace(t, gap=look.width(t.dark)) for t in found]
    by_tile: dict = {}
    for t in found:
        if np.isfinite(t.gap).mean() >= 0.6 and len(t.points) >= 26:
            by_tile.setdefault(t.tile, []).append(t)
    return Prepared(section, look, (particle_level if level is None else level)(section), by_tile)


def standing_alone(prepared: Prepared) -> dict[cracks.Tile, list[Trace]]:
    """The cracks of each tile that stand alone (`realism.stands_alone`); tiles with none are left
    out. Tiles and cracks keep the order in which `detect.run` meets them."""
    found: dict = {}
    for tile, here in prepared.by_tile.items():
        image = cracks.tile_image(tile)
        labels = cracks.tile_mask(tile).any(0)
        mine = [t for t in here if stands_alone(t, image, labels, prepared.level)]
        if mine:
            found[tile] = mine
    return found


@dataclass(frozen=True)
class Crack:
    """One real crack that stands alone, and what was drawn beside it."""

    kind: str
    gap: float
    """Mean width of the real crack, in pixels: the one the width classes go by."""
    real: np.ndarray
    """Points of the real crack's centre line."""
    drawn: dict[str, tuple[np.ndarray, np.ndarray]]
    """For "copied" and "new", those that could be drawn: the centre line and the whole tile with
    the crack drawn in, at full sharpness."""


def draw_cracks(
    here: Sequence[Trace], where: Place, look: Look, rng: np.random.Generator
) -> Iterator[Crack]:
    """The cracks of one tile drawn as `detect.run` draws them: the copy, then the crack on a new
    path, then each implanted, one crack after the other with the one generator."""
    for t in here:
        widths = real_widths(t)
        made = (
            ("copied", copy_of(t, where, rng, MIDDLE)),
            ("new", rooted_crack(t.kind, widths, where, rng)),
        )
        drawn = {}
        for name, crack in made:
            if crack is not None:
                drawn[name] = (crack.lines[0].points, implant(where.image, crack, look, rng))
        yield Crack(t.kind, float(widths.mean()), t.points, drawn)


def shares(crack: Crack, plain: np.ndarray, near: dict[str, np.ndarray]) -> dict[str, float]:
    """The share of each line found: `plain` is `near_to` of the marks on the tile with nothing
    drawn, `near` that of the marks on the tile with each crack drawn in. In the order of LINES."""
    out = {"real": share_near(plain, crack.real)}
    for name, (line, _) in crack.drawn.items():
        out[f"{name}, undrawn"] = share_near(plain, line)
        out[name] = share_near(near[name], line)
    return out


def _error(share: np.ndarray, axis: int = 0) -> np.ndarray:
    return share.std(axis) / np.sqrt(share.shape[axis])


def rates(rows: list[tuple[str, str, float, float]]) -> dict:
    """The table of `detect.run`: for each line and gap class, the cracks, the share found averaged
    over them and its standard error, rounded to three places. A row is (line, kind, gap, share)."""
    out: dict = {}
    gaps = np.array([r[2] for r in rows])
    which = np.array([r[0] for r in rows])
    share = np.array([r[3] for r in rows])
    for name in dict.fromkeys(which):
        for low, high in [*zip(WIDTHS[:-1], WIDTHS[1:], strict=True), (0.0, 99.0)]:
            pick = (which == name) & (gaps >= low) & (gaps < high)
            if pick.sum():
                about = {"cracks": int(pick.sum()), "found": round(float(share[pick].mean()), 3)}
                about["error"] = round(float(share[pick].std() / np.sqrt(pick.sum())), 3)
                out.setdefault(str(name), {})[f"{low:g} to {high:g} px"] = about
    return out


# ---------------------------------------------------------------- what is read


def refuse_stored(sections: str | Sequence[str]) -> None:
    """Refuse the stored section, before anything is read: choosing the real cracks reads labels."""
    named = [sections] if isinstance(sections, str) else list(sections)
    if KEPT_ASIDE in named:
        raise ValueError(
            f"the {KEPT_ASIDE} section is refused: choosing the real cracks reads its published "
            "labels, which docs/analysis-plan.md (section 2) allows only for its error budget, "
            "Prediction 3 and the corrected totals"
        )


def _named(sections: Sequence[str]) -> list[str]:
    """The sections asked for, each once, none the stored one, in the order of the project."""
    named = list(sections)
    refuse_stored(named)
    if not named or len(set(named)) != len(named) or not set(named) <= set(cracks.SECTIONS):
        raise ValueError(f"name each section of {list(cracks.SECTIONS)} once, not {named}")
    return [s for s in cracks.SECTIONS if s in named]


def check_request(sections: Sequence[str], seed: int) -> list[str]:
    """The sections in the order of the project; refuses the stored one, a section named twice or
    not at all and a seed that is not a whole number of 0 or more, before anything is read."""
    _seed(seed)
    return _named(sections)


def _seed(seed: int) -> int:
    if not isinstance(seed, int) or seed < 0:
        raise ValueError(f"the seed must be a whole number of 0 or more, not {seed!r}")
    return seed


class Step(NamedTuple):
    """One reading of a tile: a name, and what the model is handed instead of the picture."""

    label: str
    handed: Callable[[np.ndarray, cracks.Tile], np.ndarray]


def steps_of(
    conditions: Sequence[degrade.Condition], pixel_nm: Sequence[float], seed: int, native: float
) -> list[Step]:
    """Full sharpness, then each condition, then each pixel size, in this order."""

    def under(condition: degrade.Condition) -> Callable[[np.ndarray, cracks.Tile], np.ndarray]:
        return lambda image, tile: _under(image, condition, tile_seed(seed, tile), native)[0]

    def averaged(size: float) -> Callable[[np.ndarray, cracks.Tile], np.ndarray]:
        return lambda image, tile: at_pixel_size(image, size / native, "average")

    return [
        Step(GRID_FIRST, lambda image, tile: image),
        *(Step(c.name, under(c)) for c in conditions),
        *(Step(f"{float(p):g}", averaged(float(p))) for p in pixel_nm),
    ]


def chosen(section: str, count: int, how_many: int | None, seed: int) -> frozenset[int]:
    """Which of the `count` cracks that stand alone are read: all, or `how_many` of them taken
    without repeats by the seed. The same set whatever is read under, so the same cracks are read
    under every condition. A number is a place in the order `detect.run` meets the cracks."""
    if how_many is None or how_many >= count:
        return frozenset(range(count))
    if how_many < 0:
        raise ValueError(f"cannot read {how_many} cracks")
    rng = np.random.default_rng([seed, *section.encode("ascii")])
    return frozenset(int(i) for i in rng.choice(count, how_many, replace=False))


def found_under(
    section: str,
    mark: Reader,
    conditions: Sequence[degrade.Condition],
    pixel_sizes: Sequence[float],
    seed: int,
    read: int | None = None,
    prepared: Prepared | None = None,
    alone: dict[cracks.Tile, list[Trace]] | None = None,
) -> dict:
    """One section: how often each line is found at full sharpness, under each condition and at
    each pixel size (in nanometres, by averaging), by the reader `mark`.

    `read` is how many of the cracks that stand alone are read (all, if None): the draws are made
    for all of them, so that the cracks drawn are the same whichever are read. `prepared` and
    `alone` are what `prepare` and `standing_alone` give, if already at hand. The result holds a row
    for each crack read (tile, kind, mean width, and for each line its share found at full
    sharpness, then under each condition, then at each pixel size) and `summarise` of the rows.
    """
    refuse_stored(section)
    if section not in cracks.SECTIONS:
        raise ValueError(f"no section {section!r}")
    names = [c.name for c in conditions]
    if len(set(names)) != len(names):
        raise ValueError("each condition is read once: two have one name")
    seed = _seed(seed)
    prepared = prepare(section) if prepared is None else prepared
    alone = standing_alone(prepared) if alone is None else alone
    count = sum(len(v) for v in alone.values())
    take = chosen(section, count, read, seed)
    native = cracks.SECTIONS[section].nm_per_px
    sizes = [float(p) for p in pixel_sizes]
    grid = steps_of(conditions, sizes, seed, native)
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    tiles = number = 0
    for tile, here in alone.items():
        where = place(tile)
        wanted = []
        for i, crack in enumerate(draw_cracks(here, where, prepared.look, rng)):
            if number + i in take:
                wanted.append(crack)
        number += len(here)
        if not wanted:
            continue
        tiles += 1
        check = _checked(mark, where.image.shape)
        found: list[dict[str, list[float]]] = [{} for _ in wanted]
        for step in grid:
            plain = near_to(check(step.handed(where.image, tile)).any(0))
            for crack, out in zip(wanted, found, strict=True):
                near = {
                    name: near_to(check(step.handed(image, tile)).any(0))
                    for name, (_, image) in crack.drawn.items()
                }
                for line, share in shares(crack, plain, near).items():
                    out.setdefault(line, []).append(share)
        for crack, out in zip(wanted, found, strict=True):
            rows.append({"tile": tile.number, "kind": crack.kind, "gap": crack.gap, "found": out})
    return {
        "seed": seed,
        "nm_per_px": native,
        "conditions_read": names,
        "pixel_nm": sizes,
        "cracks_standing_alone": count,
        "cracks_read": len(rows),
        "share_read": len(rows) / count if count else None,
        "tiles_read": tiles,
        "cracks": rows,
        "found": summarise(rows, names, sizes),
    }


# ---------------------------------------------------------------- the means, ratios and limits


def width_classes() -> list[tuple[float, float]]:
    """The gap-width classes, then all widths together."""
    return [*zip(WIDTHS[:-1], WIDTHS[1:], strict=True), (WIDTHS[0], WIDTHS[-1])]


def _entry(values: np.ndarray, names: Sequence[str], sizes: Sequence[float]) -> dict:
    """One line in one class: `values` has a row for each crack and a column for each step."""
    mean = values.mean(0)
    error = _error(values)
    full = float(mean[0])

    def at(i: int) -> dict:
        ratio = None if not full > 0 else float(mean[i]) / full
        return {
            "found": float(mean[i]),
            "error": float(error[i]),
            "ratio": ratio,
            "holds": bool(ratio is not None and _holds(ratio)),
        }

    first = 1 + len(names)
    sizes_here = {f"{float(p):g}": at(first + j) for j, p in enumerate(sizes)}
    index = limit([float(mean[0]), *(float(mean[first + j]) for j in range(len(sizes)))])
    label = None if index is None else ([GRID_FIRST, *sizes_here][index])
    return {
        "cracks": int(values.shape[0]),
        "full_sharpness": {"found": full, "error": float(error[0])},
        "conditions": {name: at(1 + j) for j, name in enumerate(names)},
        "pixel_nm": sizes_here,
        "limit": {"index": index, "pixel_nm": label},
    }


def summarise(rows: Sequence[dict], names: Sequence[str], sizes: Sequence[float]) -> dict:
    """For each line and gap class (and all widths together): the number of cracks, the mean share
    found at full sharpness, under each condition and at each pixel size, its standard error, that
    mean as a ratio to the same line's mean at full sharpness and whether the ratio lies within the
    band (`coarse_reading.BAND`; a ratio on either edge holds, and none where the mean at full
    sharpness is zero, which does not hold), and, over the pixel sizes only, the limit by
    `coarse_reading.limit`. The mean is over the cracks of the rows, however many sections they
    come from. The standard error is the standard deviation over the cracks divided by the root of
    their number, as `detect.run` has it."""
    out: dict = {}
    for line in LINES:
        have = [r for r in rows if line in r["found"]]
        if not have:
            continue
        gaps = np.array([r["gap"] for r in have])
        values = np.array([r["found"][line] for r in have], float)
        for low, high in width_classes():
            pick = (gaps >= low) & (gaps < high)
            if pick.any():
                out.setdefault(line, {})[f"{low:g} to {high:g} px"] = _entry(
                    values[pick], names, sizes
                )
    return out


def pooled(found: dict[str, dict]) -> dict:
    """The sections added together: the cracks of all of them in one list, and the means over all
    those cracks (never the mean of the sections' means). `found` holds each section's
    `found_under`."""
    parts = [found[s] for s in cracks.SECTIONS if s in found]
    if not parts:
        raise ValueError("no section to pool")
    names, sizes = parts[0]["conditions_read"], parts[0]["pixel_nm"]
    if any(p["conditions_read"] != names or p["pixel_nm"] != sizes for p in parts):
        raise ValueError("the sections were not read under the same conditions and pixel sizes")
    rows = [r for p in parts for r in p["cracks"]]
    count = sum(p["cracks_standing_alone"] for p in parts)
    return {
        "sections": [s for s in cracks.SECTIONS if s in found],
        "cracks_standing_alone": count,
        "cracks_read": len(rows),
        "share_read": len(rows) / count if count else None,
        "found": summarise(rows, names, sizes),
    }


# ---------------------------------------------------------------- the layout and the share rule


def layout(section: str, alone: dict[cracks.Tile, list[Trace]]) -> dict:
    """What is to be read in one section: the tiles holding cracks that stand alone and those
    cracks, in all, by width class and by kind."""
    refuse_stored(section)
    gaps = [(t.kind, float(real_widths(t).mean())) for here in alone.values() for t in here]
    by_width = {
        f"{low:g} to {high:g} px": sum(low <= gap < high for _, gap in gaps)
        for low, high in width_classes()
    }
    return {
        "section": section,
        "tiles": len(alone),
        "cracks_standing_alone": len(gaps),
        "by_width": by_width,
        "by_kind": {k: sum(kind == k for kind, _ in gaps) for k in cracks.CLASSES},
    }


def seconds_per_crack(steps: int = GRID_STEPS) -> Fraction:
    """The time to read one crack at every step: three readings of a tile, 0.24 s each."""
    return READINGS_PER_CRACK * steps * SECONDS_PER_READING


def estimated_seconds(count: int, steps: int = GRID_STEPS) -> float:
    """The estimate of the time to read `count` cracks at every step, in seconds."""
    return float(count * seconds_per_crack(steps))


def reading_plan(alone: dict[str, int], steps: int = GRID_STEPS) -> dict:
    """The rule fixed before any reading: every crack that stands alone is read, unless the
    estimate (cracks x 3 readings x steps x 0.24 s) passes two hours, exactly. Then as many are read
    as two hours allow, shared among the sections by their numbers (the largest remainders take
    the last ones), and which ones is for the seed to say (`chosen`). The share stated is the
    number read over the number that stand alone. `alone` is the number of cracks of each
    section."""
    total = sum(alone.values())
    cost = seconds_per_crack(steps)
    estimate = total * cost
    taken = estimate > LIMIT_SECONDS
    if not taken:
        read = dict(alone)
    else:
        most = floor(LIMIT_SECONDS / cost)
        exact = {s: Fraction(most * n, total) for s, n in alone.items()}
        read = {s: floor(v) for s, v in exact.items()}
        order = sorted(alone, key=lambda s: (-(exact[s] - read[s]), list(alone).index(s)))
        for s in order[: most - sum(read.values())]:
            read[s] += 1
    done = sum(read.values())
    return {
        "cracks_standing_alone": dict(alone),
        "readings_per_crack": READINGS_PER_CRACK,
        "steps": steps,
        "seconds_per_reading": float(SECONDS_PER_READING),
        "estimate_seconds": float(estimate),
        "limit_seconds": LIMIT_SECONDS,
        "share_taken": taken,
        "cracks_read": read,
        "share": done / total if total else None,
        "estimate_seconds_read": float(done * cost),
    }


def layouts(
    sections: Sequence[str],
) -> tuple[dict[str, dict], dict[str, tuple[Prepared, dict]]]:
    """The layout of each named section and, beside it, what was found to make it. Reads the
    images and the labels of the sections named; loads no model."""
    named = _named(sections)
    made: dict = {}
    lay: dict = {}
    for section in named:
        ready = prepare(section)
        alone = standing_alone(ready)
        made[section] = (ready, alone)
        lay[section] = layout(section, alone)
    return lay, made


def _hours(seconds: float) -> str:
    return f"{seconds / 3600:.2f} hours"


def layout_text(lay: dict[str, dict], plan: dict, seed: int = 0) -> str:
    """What `detect-conditions --layout-only` prints: the counts, the estimate and what the rule of
    the share then orders, and the command of the one recorded run."""
    words = {
        f"{low:g} to {high:g} px": (
            "all widths"
            if (low, high) == (WIDTHS[0], WIDTHS[-1])
            else f"below {high:g} px"
            if low == WIDTHS[0]
            else f"{low:g} px or wider"
            if high == WIDTHS[-1]
            else f"{low:g} to {high:g} px"
        )
        for low, high in width_classes()
    }
    lines = [
        "Real cracks that stand alone, which each get a crack drawn on a new path and one copied; "
        "counts by the real crack's mean width:"
    ]
    for section, entry in lay.items():
        ordered = sorted(entry["by_width"].items(), key=lambda item: item[0] != ALL_WIDTHS)
        widths = ", ".join(f"{words[k]} {n}" for k, n in ordered)
        lines.append(
            f"  {section}: {entry['tiles']} tiles, "
            f"{entry['cracks_standing_alone']} cracks ({widths})"
        )
    total = sum(plan["cracks_standing_alone"].values())
    lines.append(
        f"Estimate: {total} cracks x {plan['readings_per_crack']} readings x {plan['steps']} "
        f"conditions and sizes x {plan['seconds_per_reading']:g} s = "
        f"{plan['estimate_seconds']:.0f} s "
        f"({_hours(plan['estimate_seconds'])}); the limit is {_hours(plan['limit_seconds'])}."
    )
    if plan["share_taken"]:
        read = ", ".join(
            f"{s} {n} of {plan['cracks_standing_alone'][s]}" for s, n in plan["cracks_read"].items()
        )
        lines.append(
            "The estimate passes the limit, so a share of the cracks is read, taken by the seed, "
            f"the same cracks under every condition: {sum(plan['cracks_read'].values())} of "
            f"{total} "
            f"(share {plan['share']:.4f}; {read}); estimated {plan['estimate_seconds_read']:.0f} s "
            f"({_hours(plan['estimate_seconds_read'])})."
        )
    else:
        lines.append(
            "The estimate does not pass the limit, so every crack that stands alone is read "
            "(share 1)."
        )
    sections = " ".join(lay)
    lines.append(f"The one recorded run: errorbudget detect-conditions {sections} --seed {seed}")
    return "\n".join(lines)


# ---------------------------------------------------------------- the run


def run_detection(
    sections: Sequence[str],
    seed: int,
    results: Path | None = None,
    load: Callable[[str, Path], Reader] | None = None,
    conditions: Sequence[degrade.Condition] | None = None,
    pixel_nm: Sequence[float] = degrade.PIXEL_NM,
    layout_only: bool = False,
) -> dict:
    """Read the named sections, each with its own model (the one trained with it held out, seed
    0), under every condition of the fixed list and at every pixel size.

    The sections are read in the order of SECTIONS, and their cracks are also pooled over the
    sections named. The stored section is refused. With `layout_only` the counts and the plan of
    the share are made and returned and nothing else: no model is named, hashed or loaded."""
    named = _named(sections)
    seed = _seed(seed)
    listed = tuple(degrade.conditions() if conditions is None else conditions)
    lay, made = layouts(named)
    plan = reading_plan(
        {s: lay[s]["cracks_standing_alone"] for s in named}, 1 + len(listed) + len(pixel_nm)
    )
    if layout_only:
        return {"seed": seed, "layout": lay, "plan": plan}
    from errorbudget import coarse_reading

    load = coarse_reading.load_reader if load is None else load
    read: dict[str, dict] = {}
    for section in named:
        file = model_file(section, results)
        about = {"model": {"file": file.name, "sha256": _file_hash(file)}}
        ready, alone = made[section]
        read[section] = about | found_under(
            section,
            load(section, file),
            listed,
            pixel_nm,
            seed,
            plan["cracks_read"][section],
            ready,
            alone,
        )
    return {
        "seed": seed,
        "layout": lay,
        "plan": plan,
        "sections": read,
        "over_sections": pooled(read),
    }


# ---------------------------------------------------------------- the tables as Markdown

WORDS = {"real": "real", "new": "new path", "copied": "copied"}
CLASS_WORDS = {
    ALL_WIDTHS: "All widths",
    BELOW: "Below 1.5 px",
    f"{WIDTHS[1]:g} to {WIDTHS[2]:g} px": "1.5 to 2.5 px",
    f"{WIDTHS[2]:g} to {WIDTHS[3]:g} px": "2.5 to 4 px",
    f"{WIDTHS[3]:g} to {WIDTHS[4]:g} px": "4 px or wider",
}
"""The width classes as the page writes them."""


def _table(head: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    def line(cells: Sequence[str]) -> str:
        return "| " + " | ".join(cells) + " |"

    return "\n".join([line(head), line(["---"] * len(head)), *(line(r) for r in rows)])


def _cell(entry: dict | None, where: str, name: str | None = None) -> str:
    """A share found as two decimals; a star where its ratio to full sharpness is outside the band
    or there is none (the share at full sharpness is zero); n/a where nothing was read."""
    if entry is None:
        return "n/a"
    if where == "full":
        return two(entry["full_sharpness"]["found"])
    at = entry[where][name]
    return two(at["found"]) + ("" if at["holds"] else "*")


def found_markdown(found: dict) -> str:
    """The share found, real against drawn on a new path against copied, in a row for each
    condition and pixel size: the first for all widths and the second for the cracks under 1.5 px.

    `found` is `summarise` of the cracks (`found_under`'s or `pooled`'s). The first row is the
    number of cracks, the second the share at full sharpness; then the 18 conditions in the order
    of the list and the pixel sizes. A star marks a share whose ratio to the same column's share at
    full sharpness is outside 0.75 to 1.25, or whose share at full sharpness is zero."""
    first = next(iter(next(iter(found.values())).values()))
    columns = [(ALL_WIDTHS, "All widths"), (BELOW, "Below 1.5 px")]
    head = [
        "Condition",
        *(f"{label}: {WORDS[line]}" for _, label in columns for line in SHOWN),
    ]

    def at(line: str, klass: str) -> dict | None:
        return found.get(line, {}).get(klass)

    rows = [
        [
            "Cracks",
            *(
                str(e["cracks"]) if (e := at(line, k)) else "0"
                for k, _ in columns
                for line in SHOWN
            ),
        ],
        ["Full sharpness", *(_cell(at(line, k), "full") for k, _ in columns for line in SHOWN)],
    ]
    for name in first["conditions"]:
        rows.append(
            [
                f"`{name}`",
                *(_cell(at(line, k), "conditions", name) for k, _ in columns for line in SHOWN),
            ]
        )
    for size in first["pixel_nm"]:
        rows.append(
            [
                f"{size} nm",
                *(_cell(at(line, k), "pixel_nm", size) for k, _ in columns for line in SHOWN),
            ]
        )
    return _table(head, rows)


def limits_markdown(found: dict) -> str:
    """The limit of being found, over the pixel sizes, of the three lines side by side, for each
    width class and all widths: the last size before the first share whose ratio to the share at
    full sharpness leaves the band (`coarse_reading.limit`), `full sharpness` if the first size
    already does, n/a where the share at full sharpness is zero or nothing was read."""
    head = ["Width", "Cracks (real / new path / copied)", *(WORDS[line] for line in SHOWN)]
    rows = []
    for klass, words in CLASS_WORDS.items():
        entries = [found.get(line, {}).get(klass) for line in SHOWN]
        counts = " / ".join(str(e["cracks"]) if e else "0" for e in entries)
        limits = [
            "n/a" if e is None or e["limit"]["pixel_nm"] is None else e["limit"]["pixel_nm"]
            for e in entries
        ]
        rows.append([words, counts, *limits])
    return _table(head, rows)


def result_of(folder: Path) -> dict | str:
    """The recorded result in the folder, or the sentence that says it is not yet read."""
    path = Path(folder) / f"{FILE}.json"
    if not path.is_file():
        return NOT_YET_READ
    result = json.loads(path.read_text(encoding="utf-8")).get("result")
    return NOT_FINISHED if not isinstance(result, dict) else result


def tables(results: Path | None = None) -> dict[str, str]:
    """The two tables of the page, by name (`TABLE_NAMES`), made from `detect-conditions.json` in
    the results folder: from the cracks of its sections added together, never from a mean of the
    sections' means. Until the file exists, or if its run did not finish, each says not yet read."""
    folder = paths.RESULTS if results is None else Path(results)
    result = result_of(folder)
    if isinstance(result, str):
        return dict.fromkeys(TABLE_NAMES, result)
    both = pooled(result["sections"])["found"]
    return dict(zip(TABLE_NAMES, (found_markdown(both), limits_markdown(both)), strict=True))


def table_text(result: dict) -> str:
    """What the recorded run prints: the two tables, over the sections it read."""
    both = pooled(result["sections"])
    named = " and ".join(both["sections"])
    return "\n".join(
        [
            f"Share of cracks found, {named} together: {both['cracks_read']} of "
            f"{both['cracks_standing_alone']} cracks that stand alone, seed {result['seed']}.",
            "A star marks a ratio to full sharpness outside 0.75 to 1.25.",
            found_markdown(both["found"]),
            "",
            "Limit of being found over the pixel sizes (no prediction is scored):",
            limits_markdown(both["found"]),
        ]
    )
