"""Crops picked at random with known odds, for labelling by hand without knowing their origin.

The steps, in the order they are used:

1. `frame`: every square crop of one size that lies wholly inside the chosen coatings of a section.
2. `scores`: how much of each crop a model marks, read window by window.
3. `groups`: each crop goes in a group by its score, at cut points that are an input.
4. `draw`: a simple random sample without replacement inside each group. A crop's odds are the
   number taken over the number in its group; its weight is one over its odds. A group whose
   crops the model marks nowhere is still a group, and its odds stay above zero.
5. `export`: the picked crops as plain greyscale pictures with shuffled numbers for names, and a
   separate key that maps each name back.
6. `read_labels` and `weighted_totals`: hand-drawn labels for those names, weighted back to a
   total over the whole frame. `estimate` is the same sum for any value.

Nothing here chooses the crop size, the cut points or how many crops are taken: those are inputs.
This module does not import PyTorch; only `map_section`, which runs a model, does, inside itself.
"""

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
from PIL import Image

from errorbudget import cracks, measure, paths

COATINGS = ("top", "bottom")
WINDOW = 1024
SCORE_NAMES = (*cracks.CLASSES, "any")


@dataclass(frozen=True)
class Crop:
    """A square of the section's whole image; `row` and `col` are its top-left pixel."""

    section: str
    coating: str
    row: int
    col: int
    size: int


@dataclass(frozen=True)
class Pick:
    """One crop that was drawn: its place in the frame, its group and its odds and weight."""

    index: int
    group: int
    odds: float
    weight: float


def frame(
    section: str,
    size: int,
    coatings: Sequence[str] = COATINGS,
    shape: tuple[int, ...] | None = None,
    rows: Sequence[tuple[int, int]] | None = None,
) -> list[Crop]:
    """Every non-overlapping `size` square that lies wholly inside the chosen coatings.

    A coating covers rows [r0, r1) and every column of the section's whole image. The grid starts
    at (r0, 0); squares that do not fit whole are left out. Order: top before bottom, then by
    row, then by column. `shape` and `rows` default to the section's image and its coatings; a
    test can pass built ones.
    """
    if size < 1:
        raise ValueError("the crop size must be at least 1 pixel")
    unknown = set(coatings) - set(COATINGS)
    if unknown:
        raise ValueError(f"unknown coating {sorted(unknown)}: use {COATINGS}")
    height, width = (cracks.panorama(section).shape if shape is None else shape)[:2]
    spans = cracks.SECTIONS[section].coatings if rows is None else rows
    found = []
    for name, (first, stop) in zip(COATINGS, spans, strict=True):
        if name not in coatings:
            continue
        for row in range(first, min(stop, height) - size + 1, size):
            for col in range(0, width - size + 1, size):
                found.append(Crop(section, name, row, col, size))
    return found


def groups(scores: Sequence[float], cuts: Sequence[float]) -> np.ndarray:
    """Group of each score: the number of cut points it is at or above."""
    cuts = np.asarray(cuts, dtype=float)
    if np.any(np.diff(cuts) <= 0):
        raise ValueError(f"cut points must increase: {cuts.tolist()}")
    return np.searchsorted(cuts, np.asarray(scores, dtype=float), side="right")


def draw(group_of: Sequence[int], take: Sequence[int], seed) -> list[Pick]:
    """A simple random sample without replacement of `take[g]` crops inside each group g.

    `group_of[i]` is the group of the i-th crop of the frame. Every crop in the frame must have
    odds above zero, so a group that holds crops cannot be given 0, nor be left out of `take`.
    Groups are handled in increasing order, so the same seed gives the same picks.
    """
    group_of = np.asarray(group_of, dtype=int)
    if group_of.size and group_of.min() < 0:
        raise ValueError("a group number cannot be negative")
    if group_of.size and group_of.max() >= len(take):
        raise ValueError(f"group {group_of.max()} holds crops but take has {len(take)} entries")
    rng = np.random.default_rng(seed)
    picks = []
    for group, taken in enumerate(take):
        members = np.flatnonzero(group_of == group)
        if taken > len(members):
            raise ValueError(f"group {group} holds {len(members)} crops and {taken} were asked")
        if taken == 0 and len(members):
            raise ValueError(f"group {group} holds {len(members)} crops and none were asked")
        if not taken:
            continue
        odds = taken / len(members)
        for index in rng.choice(members, size=taken, replace=False):
            picks.append(Pick(int(index), group, odds, 1 / odds))
    return sorted(picks, key=lambda p: p.index)


def estimate(values: Sequence[float], picks: Sequence[Pick]) -> float:
    """The sum of value times weight over the picks: an unbiased estimate of the frame's total.

    `values[i]` belongs to `picks[i]`.
    """
    if len(values) != len(picks):
        raise ValueError(f"{len(values)} values for {len(picks)} picks")
    return float(sum(v * p.weight for v, p in zip(values, picks, strict=True)))


def _starts(first: int, stop: int, limit: int) -> list[int]:
    """Window starts every WINDOW from `first` while inside [first, stop); a start that would
    run past `limit` is shifted back so the window lies wholly inside."""
    if limit < WINDOW:
        raise ValueError(f"the image is {limit} px along one side: a window needs {WINDOW}")
    found: list[int] = []
    for start in range(first, min(stop, limit), WINDOW):
        start = min(start, limit - WINDOW)
        if start not in found:
            found.append(start)
    return found


def scores(
    section: str,
    crops: Sequence[Crop],
    reader: Callable[[np.ndarray], np.ndarray],
    image: np.ndarray | None = None,
    rows: Sequence[tuple[int, int]] | None = None,
) -> dict[Crop, dict[str, float]]:
    """For each crop, the share of its pixels that `reader` marks, per class and for any class.

    `reader(window)` reads one 1,024 x 1,024 window and returns a bool array (3, 1024, 1024),
    which stands for a segmentation model. Windows are laid per coating on a 1,024 px grid
    starting at (r0, 0); one that would run past the last row or column is shifted back to lie
    wholly inside. A crop is scored from the first window (top coating before bottom, then by
    row, then by column) of its own coating that holds it whole. `rows` defaults to the
    section's coatings, as for `frame`.
    """
    if image is None:
        image = cracks.panorama(section)
    height, width = image.shape
    spans = cracks.SECTIONS[section].coatings if rows is None else rows
    windows = {}
    for name, (first, stop) in zip(COATINGS, spans, strict=True):
        windows[name] = [
            (r, c) for r in _starts(first, stop, height) for c in _starts(0, width, width)
        ]
    belongs: dict[tuple[int, int], list[Crop]] = {}
    for crop in crops:
        for r, c in windows[crop.coating]:
            inside_rows = r <= crop.row and crop.row + crop.size <= r + WINDOW
            inside_columns = c <= crop.col and crop.col + crop.size <= c + WINDOW
            if inside_rows and inside_columns:
                belongs.setdefault((r, c), []).append(crop)
                break
        else:
            raise ValueError(f"no {WINDOW} px window holds {crop} whole")
    found: dict[Crop, dict[str, float]] = {}
    for (r, c), here in belongs.items():
        marked = np.asarray(reader(image[r : r + WINDOW, c : c + WINDOW]))
        if marked.shape != (len(cracks.CLASSES), WINDOW, WINDOW):
            raise ValueError(
                f"the reader gave an array of shape {marked.shape}, not (3, 1024, 1024)"
            )
        marked = marked.astype(bool)
        for crop in here:
            box = (
                slice(crop.row - r, crop.row - r + crop.size),
                slice(crop.col - c, crop.col - c + crop.size),
            )
            patch = marked[(slice(None), *box)]
            shares = [float(p.mean()) for p in patch]
            found[crop] = dict(zip(SCORE_NAMES, [*shares, float(patch.any(0).mean())], strict=True))
    return {crop: found[crop] for crop in crops}


def cut_of_panorama(crop: Crop) -> np.ndarray:
    """The crop's pixels, cut from the section's whole image."""
    image = cracks.panorama(crop.section)
    return image[crop.row : crop.row + crop.size, crop.col : crop.col + crop.size]


def export(
    picks: Sequence[Pick],
    crops: Sequence[Crop],
    image_of: Callable[[Crop], np.ndarray] | None,
    folder: Path,
    key_path: Path,
    seed,
) -> dict:
    """Write the picked crops as 8-bit greyscale PNGs named crop-0001.png, crop-0002.png, ...

    The numbering is shuffled with `default_rng(seed)`, so a number says nothing about section or
    place. Each file holds only the picture: no text or other ancillary chunk. The key, written
    at `key_path`, maps each name to section, coating, row, col, size, group, odds and weight; it
    must not lie inside `folder`. `image_of(crop)` gives the pixels; by default they are cut from
    the section's whole image.
    """
    folder, key_path = Path(folder), Path(key_path)
    if key_path.resolve().is_relative_to(folder.resolve()):
        raise ValueError(f"the key {key_path} must not lie inside the pictures' folder {folder}")
    if folder.exists() and any(folder.iterdir()):
        raise ValueError(f"{folder} already holds files: export into an empty folder")
    if len(picks) > 9999:
        raise ValueError("at most 9,999 crops can be exported")
    image_of = cut_of_panorama if image_of is None else image_of
    folder.mkdir(parents=True, exist_ok=True)
    key = {}
    for number, which in enumerate(np.random.default_rng(seed).permutation(len(picks)), start=1):
        pick = picks[int(which)]
        crop = crops[pick.index]
        pixels = np.ascontiguousarray(image_of(crop))
        if pixels.dtype != np.uint8 or pixels.shape != (crop.size, crop.size):
            raise ValueError(
                f"expected uint8 ({crop.size}, {crop.size}), got {pixels.dtype} {pixels.shape}"
            )
        name = f"crop-{number:04d}.png"
        Image.fromarray(pixels).save(folder / name, format="PNG")
        key[name] = {**asdict(crop), "group": pick.group, "odds": pick.odds, "weight": pick.weight}
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
    return key


PAINT_HIGH = 200  # a painted pixel has one channel at or above this ...
PAINT_LOW = 60  # ... and the other two at or below this
GREY_TOLERANCE = 2  # an unpainted pixel is the crop's own grey, give or take this much


def _crop_pixels(path: Path, size: int) -> np.ndarray:
    with Image.open(path) as picture:
        if picture.mode != "L":
            raise ValueError(f"{path} is {picture.mode}: a crop is an 8-bit greyscale picture")
        pixels = np.asarray(picture)
    if pixels.shape != (size, size):
        raise ValueError(f"{path} is {pixels.shape[1]} x {pixels.shape[0]}, not {size} x {size}")
    return pixels


def read_labels(folder: Path, key: dict) -> dict:
    """Read the hand-drawn label of every crop in the key: crop-0001-label.png for crop-0001.png.

    One form only: the label is the crop itself with the cracks painted over in pure colour, as
    ImageJ writes it. A pixel is painted if one channel is at least 200 and the other two at most
    60: red is in_grain, green hairline, blue open (the order of `cracks.CLASSES`). Every other
    pixel must be grey (three equal channels) and within 2 of the crop's own value, so the crop
    picture must lie beside its label. A label identical to its crop, greyscale or RGB, has no
    crack in it. A pixel carries one class here, never two.

    Returns {"labels": name -> bool array (3, size, size), "missing": names with no label file}.
    A wrong size or picture type raises, naming the file and the size or type it has: a label
    that is not an RGB or greyscale picture, a label or a crop of the wrong size, a crop that is
    not an 8-bit greyscale picture. Any other pixel (a smoothed edge, another colour, a picture
    painted on a different crop) raises too, naming the file, how many pixels are wrong and the
    first of them. A crop file that is missing raises as well.
    """
    labels, missing = {}, []
    for name, about in key.items():
        path = Path(folder) / name.replace(".png", "-label.png")
        if not path.exists():
            missing.append(name)
            continue
        size = about["size"]
        crop_path = Path(folder) / name
        if not crop_path.exists():
            raise ValueError(f"{path} cannot be checked: its crop {crop_path} is not beside it")
        crop = _crop_pixels(crop_path, size).astype(int)
        with Image.open(path) as picture:
            if picture.mode not in ("RGB", "L"):
                raise ValueError(f"{path} is {picture.mode}: save the label as an RGB picture")
            pixels = np.asarray(picture.convert("RGB")).astype(int)
        if pixels.shape != (size, size, 3):
            raise ValueError(
                f"{path} is {pixels.shape[1]} x {pixels.shape[0]}, not {size} x {size}"
            )
        high, low = pixels >= PAINT_HIGH, pixels <= PAINT_LOW
        painted = np.stack([high[..., c] & np.delete(low, c, axis=-1).all(-1) for c in range(3)])
        grey = (pixels[..., 0] == pixels[..., 1]) & (pixels[..., 1] == pixels[..., 2])
        unpainted = grey & (np.abs(pixels[..., 0] - crop) <= GREY_TOLERANCE)
        wrong = ~(painted.any(0) | unpainted)
        if wrong.any():
            y, x = (int(v) for v in np.argwhere(wrong)[0])
            raise ValueError(
                f"{path} holds {int(wrong.sum())} pixel(s) that are neither pure red, green or "
                f"blue nor the crop's own grey; the first is at x={x}, y={y} (counted from 0 at "
                f"the top left) "
                f"and reads {tuple(int(v) for v in pixels[y, x])} where the crop has {crop[y, x]}"
            )
        labels[name] = painted
    return {"labels": labels, "missing": missing}


def weighted_totals(labels: dict, key: dict, length: str = measure.DEFAULT_LENGTH) -> dict:
    """Estimated total crack area (nm squared) and length (nm) over each section's frame.

    Each crop's labels are measured, converted with the section's pixel size, multiplied by the
    crop's weight and added up, per section and class (and "any"). A total from only some of the
    labelled crops would be too small, so a missing label raises. `crops` is the number of
    crops behind a section's totals, `crops_marked` how many of them mark that class at all.
    `length` names how the length is measured (`measure.LENGTHS`).
    """
    if labels["missing"]:
        raise ValueError(f"no label for {labels['missing']}")
    totals: dict = {}
    for name, mask in labels["labels"].items():
        about = key[name]
        nm = cracks.SECTIONS[about["section"]].nm_per_px
        here = totals.setdefault(
            about["section"],
            {
                "crops": 0,
                **{k: dict(area_nm2=0.0, length_nm=0.0, crops_marked=0) for k in SCORE_NAMES},
            },
        )
        here["crops"] += 1
        for k, layer in zip(SCORE_NAMES, [*mask, mask.any(0)], strict=True):
            found = measure.measure(layer, length=length)
            here[k]["area_nm2"] += found.area * nm**2 * about["weight"]
            here[k]["length_nm"] += found.length * nm * about["weight"]
            here[k]["crops_marked"] += int(layer.any())
    return totals


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def map_section(section: str, seed: int = 0, size: int = 256, results: Path | None = None) -> dict:
    """One model reads a whole section; the share each frame crop is marked is the result.

    The model is the one `errorbudget train` saved with this section held out. Needs PyTorch,
    imported here and nowhere else in this module.
    """
    import torch

    from errorbudget.train import UNet, predict

    folder = paths.RESULTS if results is None else Path(results)
    model = folder / "models" / f"{section}-seed{seed}.pt"
    device = "cuda" if torch.cuda.is_available() else "cpu"
    net = UNet(pretrained=False).to(device)
    net.load_state_dict(torch.load(model, device))
    every = frame(section, size)
    shares = scores(section, every, lambda window: predict(net, window, section) > 0.5)
    return {
        "section": section,
        "size": size,
        "model": {"file": model.name, "sha256": _file_hash(model)},
        "marked_above": 0.5,
        "crops": [{"coating": c.coating, "row": c.row, "col": c.col, **shares[c]} for c in every],
    }


def _plan(path: Path) -> dict:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(plan.get("result"), dict) and "plan" in plan["result"]:
        # the results file `errorbudget plan` wrote: take the plan out of the finished record
        if plan.get("exit_code") != 0:
            raise ValueError(f"{path} is not the record of a finished run")
        plan = plan["result"]["plan"]
    for field in ("size", "coatings", "seed", "sections"):
        if field not in plan:
            raise ValueError(f"the plan has no '{field}'")
    if not set(plan["coatings"]) <= set(COATINGS) or not plan["coatings"]:
        raise ValueError(f"coatings must be a non-empty part of {COATINGS}")
    for section, how in plan["sections"].items():
        if section not in cracks.SECTIONS:
            raise ValueError(f"unknown section {section}")
        if isinstance(how["take"], dict):
            if set(how["take"]) != set(plan["coatings"]):
                raise ValueError(
                    f"{section}: take must hold one list for each of {plan['coatings']}"
                )
            lists = how["take"].values()
        else:
            lists = [how["take"]]
        for take in lists:
            if len(take) != len(how["cuts"]) + 1:
                raise ValueError(
                    f"{section}: {len(how['cuts'])} cuts make {len(how['cuts']) + 1} groups"
                )
    return plan


def read_map(folder: Path, section: str) -> tuple[Path, dict]:
    """The file `<folder>/map-<section>.json` and the result in it, if it records a finished run."""
    file = Path(folder) / f"map-{section}.json"
    record = json.loads(file.read_text(encoding="utf-8"))
    if record.get("exit_code") != 0 or record.get("result") is None:
        raise ValueError(f"{file} is not the record of a finished run")
    return file, record["result"]


def pick(
    plan_path: Path,
    out: Path,
    results: Path | None = None,
    image_of: Callable[[Crop], np.ndarray] | None = None,
) -> dict:
    """Draw from the plan's sections and export every pick into one blind folder.

    The plan holds `size`, `coatings`, `seed` and, per section, `cuts` and `take`; a crop's score
    is the share of it the model marks as any class. Reads `<results>/map-<section>.json`. The
    pictures go to `<out>/crops/` and the key to `<out>/key.json`. Returns what is recorded
    in the results file (the plan, the map files' hashes, the counts), never the key.

    `take` is one list for the section, drawn over all the plan's coatings together, or a dict
    with one list for each coating: then each coating of the section is drawn on its own, with
    the same cut points. The results file `errorbudget plan` writes can be given as the plan.
    """
    if Path(out).exists() and any(Path(out).iterdir()):
        raise ValueError(f"{out} already holds files: pick into a new folder")
    folder = paths.RESULTS if results is None else Path(results)
    plan = _plan(plan_path)
    every: list[Crop] = []
    picks: list[Pick] = []
    maps, counts = {}, {}
    cell = 0
    for section, how in plan["sections"].items():
        file, mapped = read_map(folder, section)
        if mapped["size"] != plan["size"]:
            raise ValueError(
                f"{file} is for crops of size {mapped['size']}, the plan says {plan['size']}"
            )
        if isinstance(how["take"], dict):
            parts = [(c, how["take"][c]) for c in COATINGS if c in plan["coatings"]]
        else:
            parts = [(None, how["take"])]
        here_counts = {}
        for coating, take in parts:
            wanted = plan["coatings"] if coating is None else [coating]
            found = [c for c in mapped["crops"] if c["coating"] in wanted]
            here = [Crop(section, c["coating"], c["row"], c["col"], plan["size"]) for c in found]
            group_of = groups([c["any"] for c in found], how["cuts"])
            for p in draw(group_of, take, [plan["seed"], 1, cell]):
                picks.append(replace(p, index=p.index + len(every)))
            here_counts[coating] = [
                {"group": g, "crops": int((group_of == g).sum()), "taken": t}
                for g, t in enumerate(take)
            ]
            every += here
            cell += 1
        counts[section] = here_counts.get(None, here_counts)
        maps[section] = {"file": file.name, "sha256": _file_hash(file)}
    export(picks, every, image_of, Path(out) / "crops", Path(out) / "key.json", [plan["seed"], 2])
    return {"plan": plan, "maps": maps, "counts": counts, "exported": len(picks)}
