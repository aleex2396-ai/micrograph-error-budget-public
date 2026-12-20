"""One error budget per measurement: count, length and area of each crack class, a line per source.

Study 2 asks how wrong a crack number is and where the error comes from. A budget answers it with
one table for each measurement and a column for each crack class. Every row is a line: one source
of error, as a share of the measurement itself.

A line is one of three kinds.

- `random`: a spread, a relative standard error (0.05 is 5%). Lines of this kind are combined.
- `bias`: a signed shift, (changed - reference) / reference, one value for each setting of the
  source (a label edge moved by -1 pixel is one setting). Lines of this kind are listed beside the
  combined figure with their sign and are never added into it: a signed shift is not a spread, and
  adding it in would claim that its size is known to be the error.
- `not measured`: the source is named and the reason it has no figure is given in words. A line
  that cannot be worked out (one block, one seed, a total of zero) is this kind too, never a 0.

The lines made here, for each measurement and class:

- area imaged (`random`): how much the measurement depends on which part of the section was
  imaged, from the spread between separate blocks (`blocks.spread`: the standard deviation over
  the root of their number, as a share of the mean). No model of how neighbouring blocks depend on
  each other is made.
- segmentation, model against labels (`bias`): the model's total over the labels' total, minus
  one, over the same blocks, for one named seed (the first given).
- segmentation, between seeds (`random`): the standard deviation (n - 1) of each seed's total over
  the blocks, as a share of their mean.
- label edges (`bias`, four settings): the change of the measurement when every label edge is
  moved by -1, -0.5, +0.5 and +1 pixel, from `edges.edge_line` on the label picture, as the ratio
  to the label re-drawn with no shift, minus one (`edge_line`'s `*_ratio_to_redrawn`). A shifted
  label is the label traced, smoothed and moved, so this is the effect of the move alone; the ratio
  to the label's own pixels would hold the re-drawing as well and is not used. The line is of the
  whole label picture, not of the kept blocks only (the edge line says what happens at the
  picture's border and between classes).
  Its length rows are measured the way the budget's length names (`--length`), the label's own
  pixels, the re-drawing and every shifted label alike.
- label edges, re-drawing at zero shift (`bias`): the re-drawn label over the label's own pixels,
  minus one (`edge_line`'s `redrawing`): what the re-drawing alone does to the measurement, shown
  so that nothing is hidden. Like every bias it is listed and never added in.
- image quality, one step coarser (`bias`): from a coarsening result of the shape
  `coarse_reading.run` returns, the ratio at the first coarser pixel size minus one. That ratio is
  taken over the three sections together, not over this section.
- four sources stated as `not measured`, each with its reason (`STATED`).

`combine` adds the random lines in quadrature, one measurement and class at a time; it never mixes
them. This module computes nothing from a real section by itself: `run` is the command's body and
is run for a real section only as a separate, recorded step. It loads no model library; the
readers come from `coarse_reading.load_reader`, which imports it inside itself.
"""

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from errorbudget import blocks, coarse_reading, cracks, edges, paths
from errorbudget.crops import _file_hash
from errorbudget.measure import DEFAULT_LENGTH

MEASURES = ("count", "length", "area")
KEYS = {"count": "count", "length": "length_nm", "area": "area_nm2"}
RANDOM, BIAS, NOT_MEASURED = "random", "bias", "not measured"
KINDS = (RANDOM, BIAS, NOT_MEASURED)

NAME_AREA = "area imaged"
NAME_MODEL = "segmentation, model against labels"
NAME_SEEDS = "segmentation, between seeds"
NAME_EDGES = "label edges"
NAME_REDRAWING = "label edges, re-drawing at zero shift"
NAME_QUALITY = "image quality, one step coarser"
STATED = (
    ("labelling, person against person", "no second reader of the labels"),
    (
        "labelling, a new reader against the published labels",
        "waits for the blind labels, which a second reader makes",
    ),
    ("settings (cut-off and smallest object)", "a later piece of work"),
    ("section to section and cell to cell", "one section per condition, so no spread between them"),
)
NO_LABEL = "no labelled crack of this class"
NO_REDRAWN = "the re-drawn label has none of this measurement"
NO_OWN = "the label's own pixels have none of this measurement"
NO_TOTAL = "the coarsening result has no total for this class and measurement"
NO_RANDOM = "no random line measured"
COARSE_FILE = "coarsen-read"
EDGES_NOTE = (
    "Label edges: each shifted line is the measurement of the label moved by that many pixels over "
    "the same label re-drawn with no shift, minus one, so it is the effect of the move alone. The "
    "re-drawing line is that re-drawn label over the label's own pixels, minus one: what the "
    "re-drawing alone does, a bias that is shown and never added in."
)


@dataclass(frozen=True)
class Line:
    """One source of error for one measurement ("count", "length" or "area") and one crack class.

    `value` is a share of the measurement (None for `not measured`, which gives `reason` instead),
    `samples` the number of things behind it (blocks, seeds, cracks, tiles; None if not given),
    `source` where it came from, `setting` which setting of the source a `bias` value is for.
    """

    measure: str
    crack: str
    name: str
    kind: str
    value: float | None
    samples: int | None
    source: str
    setting: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if self.measure not in MEASURES:
            raise ValueError(f"the measurement must be one of {MEASURES}, not {self.measure!r}")
        if self.kind not in KINDS:
            raise ValueError(f"the kind must be one of {KINDS}, not {self.kind!r}")
        if self.kind == NOT_MEASURED:
            if self.value is not None:
                raise ValueError("a line not measured has no value")
            if not self.reason:
                raise ValueError("a line not measured needs its reason")
        elif self.value is None or not math.isfinite(self.value):
            raise ValueError(f"a {self.kind} line needs a finite value, not {self.value!r}")
        if self.kind == RANDOM and self.value < 0:
            raise ValueError("a random line is a spread and cannot be negative")

    @property
    def label(self) -> str:
        return self.name if self.setting is None else f"{self.name}, {self.setting}"


@dataclass(frozen=True)
class Combined:
    """The random lines of one measurement and class in quadrature, and what went beside them.

    `value` is None, and `words` says "no random line measured", when there is no random line.
    `random` are the labels of the lines that went in, `bias` the labels and signed values of the
    bias lines (not added in), `not_measured` the labels of the lines with no figure.
    """

    value: float | None
    words: str | None
    random: tuple[str, ...]
    bias: tuple[tuple[str, float], ...]
    not_measured: tuple[str, ...]


@dataclass(frozen=True)
class Budget:
    """Every line, the crack classes (the columns), the number of blocks and the seeds read."""

    lines: tuple[Line, ...]
    classes: tuple[str, ...]
    blocks: int
    seeds: tuple[int, ...]


# ------------------------------------------------------------------ the lines


def area_imaged(values: Sequence[float], measure: str, crack: str) -> Line:
    """From the value of one measure of one class in each block (`blocks.column`)."""
    found = blocks.spread(values)
    source = "blocks.spread of the blocks of the label picture"
    if found.share_of_mean is None:
        return Line(
            measure, crack, NAME_AREA, NOT_MEASURED, None, found.blocks, source, None, found.why
        )
    return Line(measure, crack, NAME_AREA, RANDOM, found.share_of_mean, found.blocks, source)


def model_against_labels(
    label_total: float, model_total: float, measure: str, crack: str, seed: int, samples: int
) -> Line:
    """Both totals are over the same blocks. `samples` is the number of blocks."""
    source = f"measure_blocks of the label picture and of the marks of seed {seed}"
    setting = f"seed {seed}"
    if label_total == 0:
        return Line(
            measure, crack, NAME_MODEL, NOT_MEASURED, None, samples, source, setting, NO_LABEL
        )
    return Line(
        measure, crack, NAME_MODEL, BIAS, model_total / label_total - 1, samples, source, setting
    )


def between_seeds(totals: Sequence[float], measure: str, crack: str) -> Line:
    """From each seed's total over the blocks: the standard deviation (n - 1) over their mean."""
    x = np.asarray(totals, dtype=float)
    n = len(x)
    source = "the totals of marks_picture over the blocks, for each seed"

    def none(reason: str) -> Line:
        return Line(measure, crack, NAME_SEEDS, NOT_MEASURED, None, n, source, None, reason)

    if n < 2:
        return none("only one seed was read" if n == 1 else "no seed was read")
    mean = float(x.mean())
    if mean == 0:
        return none("the mean of the totals between seeds is zero, so no share of it")
    return Line(measure, crack, NAME_SEEDS, RANDOM, float(x.std(ddof=1)) / mean, n, source)


def _shift_name(shift: float) -> str:
    return f"{shift:+g} px"


EDGE_SOURCE = "edges.edge_line of the label picture"


def edge_lines(edge: dict, measure: str, crack: str) -> list[Line]:
    """One bias line for each shift of an `edges.edge_line` result: the ratio of the label moved
    by that shift to the same label re-drawn with no shift (`<measure>_ratio_to_redrawn`), minus
    one. That is the effect of moving the edge; the re-drawing itself is `redrawing_line`."""
    about = edge["classes"][crack]
    source = f"{EDGE_SOURCE}: the ratio to the label re-drawn at zero shift, minus one"
    cracks_labelled = int(about["unshifted"]["count"])
    lines = []
    for row in about["shifts"]:
        setting = _shift_name(row["shift"])
        ratio = row[f"{measure}_ratio_to_redrawn"]
        if ratio is None:
            why = NO_LABEL if cracks_labelled == 0 else NO_REDRAWN
            lines.append(
                Line(
                    measure, crack, NAME_EDGES, NOT_MEASURED, None, cracks_labelled, source,
                    setting, why,
                )
            )  # fmt: skip
        else:
            lines.append(
                Line(measure, crack, NAME_EDGES, BIAS, ratio - 1, cracks_labelled, source, setting)
            )
    return lines


def redrawing_line(edge: dict, measure: str, crack: str) -> Line:
    """What the re-drawing alone does: the re-drawn label over the label's own pixels (the
    `redrawing` of an `edges.edge_line` result), minus one. One value, so no setting."""
    about = edge["classes"][crack]
    source = f"{EDGE_SOURCE}: the re-drawn label over the unshifted label, minus one"
    cracks_labelled = int(about["unshifted"]["count"])
    ratio = about["redrawing"][measure]
    if ratio is None:
        why = NO_LABEL if cracks_labelled == 0 else NO_OWN
        return Line(
            measure, crack, NAME_REDRAWING, NOT_MEASURED, None, cracks_labelled, source, None, why
        )
    return Line(measure, crack, NAME_REDRAWING, BIAS, ratio - 1, cracks_labelled, source)


def image_quality(found: dict | None, how: str, measure: str, crack: str) -> Line:
    """From a coarsening result, or a whole `coarsen-read.json` holding one in its `result`, and
    the name of the way the images were made coarser in it ("average" or "sample"): the ratio at
    the first coarser pixel size minus one. The ratio is over the three sections together."""
    source = "the totals of the coarsening result (coarse_reading.run)"
    if isinstance(found, dict) and "totals" not in found and "result" in found:
        found = found["result"]
    if not found:
        return Line(
            measure,
            crack,
            NAME_QUALITY,
            NOT_MEASURED,
            None,
            None,
            source,
            None,
            "no coarsening result",
        )
    by_way = found["totals"]["coarsened"]
    if how not in by_way:
        raise ValueError(f"the coarsening result has no method {how!r}, only {list(by_way)}")
    size = min(by_way[how], key=float)
    setting = f"to {size} nm pixels ({how}), three sections together"
    tiles = sum(s.get("tiles_used", 0) for s in found.get("sections", {}).values()) or None
    key = KEYS[measure]

    def total(where: dict) -> float | None:
        """The total of this class and measurement, or None if the class or the total is missing."""
        return (where.get(crack) or {}).get(key)

    full = total(found["totals"]["full_sharpness"])
    coarser = total(by_way[how][size])
    if full is None or coarser is None:
        return Line(
            measure, crack, NAME_QUALITY, NOT_MEASURED, None, tiles, source, setting, NO_TOTAL
        )
    if not full > 0:
        return Line(
            measure, crack, NAME_QUALITY, NOT_MEASURED, None, tiles, source, setting,
            "the total at full sharpness is zero",
        )  # fmt: skip
    return Line(measure, crack, NAME_QUALITY, BIAS, coarser / full - 1, tiles, source, setting)


def stated_lines(measure: str, crack: str) -> list[Line]:
    """The sources named in the budget that nothing here measures, each with its reason."""
    return [
        Line(measure, crack, name, NOT_MEASURED, None, None, "stated", None, reason)
        for name, reason in STATED
    ]


# ------------------------------------------------------------------ combining


def combine(lines: Sequence[Line]) -> Combined:
    """The root of the sum of squares of the `random` lines, and what is beside it.

    The lines are of one measurement and one class. A `bias` line is listed with its sign and never
    added in; a line not measured is listed by name; no random line gives words, not 0.
    """
    lines = list(lines)
    if len({line.measure for line in lines}) > 1:
        raise ValueError("combine takes the lines of one measurement, not of several")
    if len({line.crack for line in lines}) > 1:
        raise ValueError("combine takes the lines of one crack class, not of several")
    random = [line for line in lines if line.kind == RANDOM]
    value = math.sqrt(sum(line.value**2 for line in random)) if random else None
    return Combined(
        value,
        None if random else NO_RANDOM,
        tuple(line.label for line in random),
        tuple((line.label, line.value) for line in lines if line.kind == BIAS),
        tuple(line.label for line in lines if line.kind == NOT_MEASURED),
    )


# ------------------------------------------------------------------ the budget


def _same_blocks(a: dict, b: dict) -> bool:
    keys = ("top", "bottom", "left", "right")
    return [[x[k] for k in keys] for x in a["blocks"]] == [
        [x[k] for k in keys] for x in b["blocks"]
    ]


def build(
    label_blocks: dict,
    seed_blocks: dict[int, dict],
    edge: dict,
    coarse: dict | None,
    how: str = coarse_reading.SCORING_WAY,
) -> Budget:
    """Every line for every measurement and class.

    `label_blocks` is `blocks.measure_blocks` of the label picture, `seed_blocks` the same of what
    each seed's reader marked, by seed, over the same blocks (the first seed is the one the model
    line is for), `edge` an `edges.edge_line` result of the label picture and `coarse` a coarsening
    result or None.
    """
    if not seed_blocks:
        raise ValueError("at least one seed is needed")
    for seed, found in seed_blocks.items():
        if not _same_blocks(label_blocks, found) or found["length"] != label_blocks["length"]:
            raise ValueError(f"seed {seed} was measured over other blocks or another length")
        if found["nm_per_px"] != label_blocks["nm_per_px"]:
            raise ValueError(f"seed {seed} was measured at another pixel size")
    seeds = tuple(seed_blocks)
    n = len(label_blocks["blocks"])
    lines: list[Line] = []
    for measure in MEASURES:
        for crack in cracks.CLASSES:
            key = KEYS[measure]
            totals = {
                seed: sum(blocks.column(found, crack, key)) for seed, found in seed_blocks.items()
            }
            label_total = sum(blocks.column(label_blocks, crack, key))
            lines += [
                area_imaged(blocks.column(label_blocks, crack, key), measure, crack),
                model_against_labels(label_total, totals[seeds[0]], measure, crack, seeds[0], n),
                between_seeds(list(totals.values()), measure, crack),
                *edge_lines(edge, measure, crack),
                redrawing_line(edge, measure, crack),
                image_quality(coarse, how, measure, crack),
                *stated_lines(measure, crack),
            ]
    return Budget(tuple(lines), tuple(cracks.CLASSES), n, seeds)


# ------------------------------------------------------------------ the table


def _share(value: float, signed: bool) -> str:
    """A share as a percentage with one decimal, with its sign if `signed`. A value that rounds to
    zero is `0.0%`, never `+0.0%` or `-0.0%`: a sign would claim a direction that is not shown."""
    if f"{value * 100:.1f}" in ("0.0", "-0.0"):
        return "0.0%"
    return f"{value * 100:+.1f}%" if signed else f"{value * 100:.1f}%"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _names(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def table(budget: Budget) -> str:
    """One Markdown table for each measurement: a row for each line, a column for each crack
    class, the combined random lines last. The number of blocks and of seeds is in the text, every
    line not measured is listed with its reason, and so is what went into each combined figure."""
    out: list[str] = []
    for measure in MEASURES:
        mine = [line for line in budget.lines if line.measure == measure]
        if not mine:
            continue
        classes = budget.classes
        rows: dict[tuple[str, str | None], dict[str, Line]] = {}
        for line in mine:
            rows.setdefault((line.name, line.setting), {})[line.crack] = line
        seeds = ", ".join(str(s) for s in budget.seeds)
        about = (
            f"{_plural(budget.blocks, 'block')}, {_plural(len(budget.seeds), 'seed')} ({seeds})."
        )
        out += [
            f"### {measure.capitalize()}",
            "",
            f"{about} Every figure is a share of the measurement itself; the model-against-labels "
            f"line is for seed {budget.seeds[0]}.",
            "",
            f"| Line | {' | '.join(classes)} |",
            f"| --- | {' | '.join('---' for _ in classes)} |",
        ]
        reasons: dict[tuple[str, str], list[str]] = {}
        for (name, setting), by_class in rows.items():
            label = name if setting is None else f"{name}, {setting}"
            kinds = [line.kind for line in by_class.values() if line.kind != NOT_MEASURED]
            cells = []
            for crack in classes:
                line = by_class.get(crack)
                if line is None:
                    cells.append("-")
                elif line.kind == NOT_MEASURED:
                    cells.append(NOT_MEASURED)
                    reasons.setdefault((label, line.reason), []).append(crack)
                else:
                    cells.append(_share(line.value, signed=line.kind == BIAS))
            out.append(f"| {label} ({kinds[0] if kinds else NOT_MEASURED}) | {' | '.join(cells)} |")
        combined = {
            crack: combine([line for line in mine if line.crack == crack]) for crack in classes
        }
        cells = [
            combined[c].words if combined[c].value is None else _share(combined[c].value, False)
            for c in classes
        ]
        went = " ".join(f"{c}: {'; '.join(combined[c].random) or 'none'}." for c in classes)
        out += [
            f"| combined random lines | {' | '.join(cells)} |",
            "",
            "Combined: the root of the sum of squares of the random lines only. "
            f"{went} A bias is shown with its sign and is never added in.",
        ]
        if any(line.name in (NAME_EDGES, NAME_REDRAWING) for line in mine):
            out += ["", EDGES_NOTE]
        if reasons:
            out += ["", "Not measured:"]
            out += [f"- {label}, {_names(c)}: {why}" for (label, why), c in reasons.items()]
        out.append("")
    return "\n".join(out)


def result(budget: Budget) -> dict:
    """The budget as plain numbers and words, ready for `record.recorded`."""
    combined: dict = {}
    for measure in MEASURES:
        for crack in budget.classes:
            mine = [x for x in budget.lines if (x.measure, x.crack) == (measure, crack)]
            if mine:
                found = combine(mine)
                combined.setdefault(measure, {})[crack] = {
                    "value": found.value,
                    "words": found.words,
                    "random": list(found.random),
                    "bias": [[name, value] for name, value in found.bias],
                    "not_measured": list(found.not_measured),
                }
    return {
        "blocks": budget.blocks,
        "seeds": list(budget.seeds),
        "model_seed": budget.seeds[0],
        "lines": [asdict(line) for line in budget.lines],
        "combined": combined,
        "table": table(budget),
    }


# ------------------------------------------------------------------ the command


def _block(b: blocks.Block) -> dict:
    return {"top": b.top, "bottom": b.bottom, "left": b.left, "right": b.right, "share": b.share}


def run(
    section: str,
    width: int,
    top: int,
    bottom: int,
    share: float,
    seeds: Sequence[int],
    length: str = DEFAULT_LENGTH,
    results: Path | None = None,
    *,
    how: str = coarse_reading.SCORING_WAY,
    load: Callable[[str, Path], Callable] | None = None,
    tiles: Sequence[cracks.Tile] | None = None,
    mask_of: Callable | None = None,
    image_of: Callable | None = None,
    shape: tuple[int, int] | None = None,
) -> dict:
    """The budget of one section, for the results file.

    The label picture of the section's labelled tiles is laid out in blocks (`blocks.layout`: no
    argument of the layout has a default) and read by the model of each seed, found where
    `paths.model_file` puts it and loaded by `load` (default `coarse_reading.load_reader`). The
    coarsening result is read from `<results>/coarsen-read.json` (with the length's name for any
    length but the default) if it is there, and is none if it is not. The results folder is
    looked up now, not when this module is imported. `tiles`, `mask_of`, `image_of` and `shape`
    stand in for the section's real labelled tiles, labels, images and panorama size.
    """
    seeds = list(seeds)
    if not seeds:
        raise ValueError("at least one seed is needed")
    if len(set(seeds)) != len(seeds):
        raise ValueError(f"a seed is given more than once: {seeds}")
    if section not in cracks.SECTIONS:
        raise ValueError(f"no section named {section!r}")
    nm = cracks.SECTIONS[section].nm_per_px
    tiles = list(cracks.tiles(section) if tiles is None else tiles)
    shape = tuple(cracks.panorama(section).shape) if shape is None else shape
    label = blocks.label_picture(tiles, mask_of, shape)
    laid = blocks.layout(label.labelled, width, top, bottom, share)
    if not laid.blocks:
        raise ValueError(
            f"the layout keeps no block ({len(laid.dropped)} laid and dropped): a block needs at "
            f"least {share} of its pixels labelled"
        )
    folder = paths.RESULTS if results is None else Path(results)
    files = {seed: paths.model_file(section, seed, None, folder) for seed in seeds}
    models = {str(seed): {"file": f.name, "sha256": _file_hash(f)} for seed, f in files.items()}
    label_blocks = blocks.measure_blocks(label, laid.blocks, nm, length)
    from errorbudget.cli import file_name  # looked up here: cli imports this module when it runs

    coarse_file = folder / f"{file_name(COARSE_FILE, length)}.json"
    coarse = json.loads(coarse_file.read_text(encoding="utf-8")) if coarse_file.exists() else None
    edge = edges.edge_line(label.classes, length=length)
    read_blocks = {}
    for seed, file in files.items():
        reader = (load or coarse_reading.load_reader)(section, file)
        marks = blocks.marks_picture(tiles, reader, image_of, shape)
        read_blocks[seed] = blocks.measure_blocks(marks, laid.blocks, nm, length)
        del marks
    found = build(label_blocks, read_blocks, edge, coarse, how)
    return {
        "section": section,
        "length": length,
        "nm_per_px": nm,
        "layout": {
            "width": width,
            "top": top,
            "bottom": bottom,
            "share": share,
            "left": laid.left,
            "right": laid.right,
            "leftover": laid.leftover,
            "blocks": [_block(b) for b in laid.blocks],
            "dropped": [_block(b) for b in laid.dropped],
        },
        "models": models,
        "coarsen_file": coarse_file.name if coarse is not None else None,
        "edge_line_over": (
            "edges.edge_line of the whole label picture, not only the kept blocks; "
            f"length as of {length}"
        ),
        **result(found),
    }


# ---- the table of a recorded budget, for a page (`errorbudget budget-tables`) --------------------


def table_marker(section: str, length: str) -> str:
    """The name a budget's table is marked with on a page: the section, and the length when it is
    not the default."""
    return f"budget, {section}" + ("" if length == DEFAULT_LENGTH else f", length {length}")


def recorded_table(record: dict, section: str, length: str, name: str = "the file") -> str:
    """The `table` field of a recorded budget, which must be of `section` and made with `length`.

    Refuses a record of a run that did not finish, one changed after it was written, one of
    another section or another length, and one with no table. Nothing is worked out: the text is
    the one the run wrote."""
    from errorbudget.record import output_hash

    result = record.get("result")
    if record.get("exit_code") != 0 or not isinstance(result, dict):
        raise ValueError(f"{name} records a run that did not finish: it is not a result")
    if record.get("output_sha256") != output_hash(result):
        raise ValueError(f"{name}: its recorded hash does not match its result")
    if result.get("section") != section:
        raise ValueError(
            f"{name} is the budget of the {result.get('section')!r} section, not the {section!r}"
        )
    if result.get("length") != length:
        raise ValueError(
            f"{name} was made with the length {result.get('length')!r}, not {length!r}"
        )
    if not isinstance(result.get("table"), str):
        raise ValueError(f"{name} holds no table")
    return result["table"]
