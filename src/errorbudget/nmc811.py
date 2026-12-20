"""The second, unfamiliar electrode image: a public NMC811 cathode cross-section of another
laboratory (docs/data.md, "Second electrode image"), where the question is the area of the pores,
not cracks.

No crack model reads this image: the models need the brightness of the crack sections
(`train.standard`) and were never trained on it, and nothing here imports one. What is done:

- the three files are loaded, each refused with a sentence unless its shape, type and MD5 are the
  published ones (`PUBLISHED`; the MD5s are those of `fetch.SOURCES`);
- the segmentation's three colours become three classes (`segmentation`);
- the accept-or-return check of `accept.py` is run on the image against the limits file made for
  cracks, and says so on its first line (`accept_verdict`);
- the share of pore found by the threshold of `checks.bright_solid`, at full quality and under each
  of the 18 conditions of `degrade.conditions()`, as a ratio to the share of the untouched image
  (`pore_share`, `under_conditions`), and its agreement with the segmentation (`agreement`).

`errorbudget nmc811 --layout-only` prints what the files are and nothing about the pores;
`errorbudget nmc811 --seed S` is the one recorded run.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image

from errorbudget import accept, checks, degrade, fetch, paths
from errorbudget.coarse_reading import BAND, _mark, _rounded, _share, _table

IMAGE_FILE = "kint_paper_crop.tif"
DECURTAINED_FILE = "KintsugiPaper-Cathode-Crop-Decurtain.tif"
SEGMENTATION_FILE = "kint_paper_crop segmented.png"
FILE = "nmc811"
"""The name, without its ending, of the results file the recorded run writes."""
TABLE_NAME = "second image, pore area under each condition"
SHARES_TABLE_NAME = "second image, class shares"
NOT_YET_READ = "Not yet read: `results/nmc811.json` does not exist."
NOT_FINISHED = "Not yet read: `results/nmc811.json` records a run that did not finish."


@dataclass(frozen=True)
class Published:
    """What a published file is: its MD5, the shape of the array it gives and its type (the NumPy
    type of a TIFF, the Pillow mode of the PNG)."""

    md5: str
    shape: tuple[int, ...]
    type: str


_MD5 = {s.name: s.md5 for s in fetch.SOURCES if s.dataset == "nmc811"}
PUBLISHED = {
    IMAGE_FILE: Published(_MD5[IMAGE_FILE], (2664, 5922), "uint8"),
    DECURTAINED_FILE: Published(_MD5[DECURTAINED_FILE], (3868, 5928), "uint8"),
    SEGMENTATION_FILE: Published(_MD5[SEGMENTATION_FILE], (2664, 5922), "RGB"),
}
"""The three files as published. Shapes and types were read once with `errorbudget nmc811
--layout-only` and are written here; a file that differs from them in shape, type or MD5 is
refused."""

# ---------------------------------------------------------------- where each choice was read

RECORD_PIXEL_NM: float | None = None
"""The pixel size the dataset's record gives, in nanometres. The record page of the dataset (Zenodo
record 17176861, DOI 10.5281/zenodo.17176861, "Battery Imaging Library: 2D FIB SEM NMC811 electrode
(pre-kintsugi)"), read on 20 December 2026, gives a title, a short description, a licence and
the three files, and no pixel size and no field of view; so none is given, and the TIFF has no
resolution tag (`pixel_size` reads the tags first; `tests/test_nmc811_real.py` shows there is
none)."""

CLASSES = ("pore", "dim", "bright")
"""The three classes of the segmentation, in the order of the codes 0, 1 and 2 of `segmentation`.

The record page of the dataset (same reading as `RECORD_PIXEL_NM`) does not say which colour of the
segmentation is which class. **Proposed, the project's own choice**, because the record is silent:
the colour whose pixels have the lowest mean grey in the image is the pore; the two others are named
only by their order of mean grey in the image, `dim` below `bright`, and the code does not say which
of them is the active material and which the carbon binder."""

BAND_WORDS = f"{BAND[0]:g} to {BAND[1]:g}"
COARSEN_FACTOR = 2
"""**Proposed, the project's own choice.** The pixel size of this image is not known, so "coarsening
to 45 nm" (the two pairs of `degrade.PAIRS` that coarsen) cannot be turned into a factor from its
own pixel. It becomes a factor of 2, which is about 45 nm over 22.3 nm, the pixel of the crack
sections; the result names the factor."""
NM_AT_FULL = 45 / COARSEN_FACTOR
"""The pixel size handed to `degrade.apply` so that a coarsening to 45 nm is a factor of
`COARSEN_FACTOR`: 22.5 nm. It is a device of the factor, not a measurement of this image."""

STATEMENT = "checked against limits made for crack measurement on another laboratory's images"
"""What the first line of the accept-or-return verdict says. **Proposed, the project's own choice**:
the image is checked against the crack limits as they are; the alternative, limits for pore area
made from this image, would be set on the image they then judge."""

# ---------------------------------------------------------------- A. the loader


def _folder(folder) -> Path:
    return paths.RAW / "nmc811" if folder is None else Path(folder)


def _expected(published) -> dict[str, Published]:
    return PUBLISHED if published is None else published


def _tiff_facts(path: Path) -> tuple[tuple[int, ...], str]:
    with tifffile.TiffFile(path) as tif:
        series = tif.series[0]
        return tuple(int(n) for n in series.shape), np.dtype(series.dtype).name


def _png_facts(path: Path) -> tuple[tuple[int, ...], str]:
    with Image.open(path) as opened:
        width, height = opened.size
        return (height, width), opened.mode


def _facts(path: Path) -> tuple[tuple[int, ...], str]:
    return _png_facts(path) if path.suffix.lower() == ".png" else _tiff_facts(path)


def _checked(name: str, folder: Path, published: dict[str, Published]) -> Path:
    """The file, once it is there and has the published MD5, shape and type; else a sentence."""
    path = folder / name
    if not path.is_file():
        raise FileNotFoundError(f"{name} is not in {folder}: run `errorbudget fetch`")
    want = published[name]
    if fetch.md5sum(path) != want.md5:
        raise ValueError(f"{name}: its MD5 is not the published one ({want.md5})")
    shape, kind = _facts(path)
    if shape != tuple(want.shape):
        raise ValueError(f"{name}: shape {shape}, not the published {tuple(want.shape)}")
    if kind != want.type:
        raise ValueError(f"{name}: type {kind}, not the published {want.type}")
    return path


def image(folder=None, published=None) -> np.ndarray:
    """`kint_paper_crop.tif` as an 8-bit array, refused with a sentence if its shape, type or MD5
    is not the published one."""
    path = _checked(IMAGE_FILE, _folder(folder), _expected(published))
    return tifffile.imread(path)


def decurtained(folder=None, published=None) -> tuple[int, ...]:
    """The shape of `KintsugiPaper-Cathode-Crop-Decurtain.tif`, and nothing else: it is a different
    crop (not the same pixels), so it is not compared pixel by pixel with the image."""
    return _facts(_checked(DECURTAINED_FILE, _folder(folder), _expected(published)))[0]


def _colour_name(key: int) -> str:
    red, green, blue, alpha = (int(b) for b in int(key).to_bytes(4, "little"))
    return f"#{red:02x}{green:02x}{blue:02x}" + ("" if alpha == 255 else f"{alpha:02x}")


def _colours(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The colour of every pixel as one number, the distinct colours, each pixel's index in them."""
    with Image.open(path) as opened:
        rgba = np.ascontiguousarray(np.asarray(opened.convert("RGBA")))
    keys = rgba.view(np.uint32).reshape(rgba.shape[:2])
    found, inverse = np.unique(keys, return_inverse=True)
    return keys, found, inverse.reshape(keys.shape)


def _segment(folder, published, grey=None) -> tuple[np.ndarray, dict[str, str]]:
    """The class map and the colour of each class, from the image and the segmentation. `grey` is
    the image if the caller has read it already; it is not read again."""
    folder, published = _folder(folder), _expected(published)
    if grey is None:
        grey = image(folder, published)
    path = _checked(SEGMENTATION_FILE, folder, published)
    _, found, inverse = _colours(path)
    if inverse.shape != grey.shape:
        raise ValueError(
            f"{SEGMENTATION_FILE}: shape {inverse.shape}, not the shape of the image {grey.shape}"
        )
    if len(found) != len(CLASSES):
        raise ValueError(
            f"{SEGMENTATION_FILE}: {len(found)} colours, not {len(CLASSES)}: "
            f"{', '.join(_colour_name(k) for k in found)}"
        )
    counts = np.bincount(inverse.ravel(), minlength=len(found))
    means = np.bincount(inverse.ravel(), weights=grey.ravel(), minlength=len(found)) / counts
    order = np.argsort(means)  # darkest first: pore, then dim, then bright
    if len(set(means.tolist())) < len(means):
        raise ValueError(
            f"{SEGMENTATION_FILE}: two colours lie over the same mean grey of the image, so the "
            "pore cannot be told from the others by its darkness"
        )
    code = np.empty(len(found), np.uint8)
    code[order] = np.arange(len(found), dtype=np.uint8)
    classes = code[inverse]
    colour_of = {CLASSES[int(c)]: _colour_name(found[i]) for i, c in enumerate(code)}
    return classes, colour_of


def segmentation(folder=None, published=None) -> np.ndarray:
    """`kint_paper_crop segmented.png` as a class map of the shape of the image: 0 for the pore,
    1 for `dim` and 2 for `bright` (`CLASSES`). The file is refused with a sentence unless its
    mode and MD5 are the published ones, its shape is the image's and it holds exactly three
    colours; which colour is the pore is the rule written at `CLASSES`."""
    return _segment(folder, published)[0]


def class_shares(classes: np.ndarray) -> dict[str, float]:
    """The share of the image in each class; the three add to 1."""
    counts = np.bincount(classes.ravel(), minlength=len(CLASSES))
    return {name: float(n) / classes.size for name, n in zip(CLASSES, counts, strict=True)}


def reference_share(classes: np.ndarray) -> float:
    """The share of pore in the segmentation."""
    return class_shares(classes)["pore"]


def pixel_size(folder=None) -> float | None:
    """The pixel size in nanometres: the image's own TIFF tags (`accept.pixel_size`) if it has
    them, else the dataset's record (`RECORD_PIXEL_NM`), else None: not given."""
    found = accept.pixel_size(_folder(folder) / IMAGE_FILE)
    return RECORD_PIXEL_NM if found is None else found


def pixel_size_source(folder=None) -> str | None:
    """Where `pixel_size` read it: "the TIFF tags", "the dataset's record", or None."""
    if accept.pixel_size(_folder(folder) / IMAGE_FILE) is not None:
        return "the TIFF tags"
    return None if RECORD_PIXEL_NM is None else "the dataset's record"


def layout(folder=None, published=None) -> dict:
    """What the three files are, and nothing about the pores: for each its shape, type and whether
    its MD5 is the published one (None for a file that is not there); the colours the segmentation
    holds; the pixel size found, or None."""
    folder, published = _folder(folder), _expected(published)
    files: dict[str, dict | None] = {}
    for name, want in published.items():
        path = folder / name
        if not path.is_file():
            files[name] = None
            continue
        shape, kind = _facts(path)
        files[name] = {
            "shape": list(shape),
            "type": kind,
            "md5_as_published": fetch.md5sum(path) == want.md5,
        }
    seg = folder / SEGMENTATION_FILE
    colours = [_colour_name(k) for k in _colours(seg)[1]] if seg.is_file() else None
    tif = folder / IMAGE_FILE
    return {
        "files": files,
        "colours": colours,
        "pixel_size_nm": pixel_size(folder) if tif.is_file() else None,
        "pixel_size_from": pixel_size_source(folder) if tif.is_file() else None,
    }


def layout_lines(found: dict) -> list[str]:
    """The layout as the lines `errorbudget nmc811 --layout-only` prints."""
    lines = []
    for name, facts in found["files"].items():
        if facts is None:
            lines.append(f"{name}: missing")
            continue
        md5 = "MD5 as published" if facts["md5_as_published"] else "MD5 DIFFERS from the published"
        lines.append(f"{name}: shape {tuple(facts['shape'])}, type {facts['type']}, {md5}")
    if found["colours"] is not None:
        lines.append(
            f"colours found in the segmentation: {len(found['colours'])}: "
            + ", ".join(found["colours"])
        )
    size = found["pixel_size_nm"]
    lines.append(
        "pixel size: not given"
        if size is None
        else f"pixel size: {size:g} nm (from {found['pixel_size_from']})"
    )
    return lines


# ---------------------------------------------------------------- D. the pore area


def pore_share(image: np.ndarray) -> float | None:
    """The share of the image that is not bright solid by the split of `checks.solid_and_thin`:
    `checks.bright_solid`, the image smoothed by a Gaussian of 1 pixel and set against Otsu's
    threshold of the image. Nothing else: no closing (the closing of `solid_and_thin` is not
    applied), and no smoothing beyond that one. An image of one grey level has no threshold: None.
    """
    image = np.asarray(image)
    if image.ndim != 2:
        raise ValueError(f"an image has two axes, not {image.ndim}")
    if image.dtype != np.uint8:
        raise ValueError(f"an 8-bit image is needed, not {image.dtype}")
    if image.min() == image.max():
        return None
    return float((~checks.bright_solid(image)).mean())


def holds(ratio: float | None) -> bool:
    """A ratio on either edge of the band holds; no ratio never does."""
    return ratio is not None and BAND[0] <= ratio <= BAND[1]


def under_conditions(image: np.ndarray, seed: int, conditions=None) -> dict:
    """The pore share of the image under each condition (`degrade.conditions()`, or `conditions`),
    made by `degrade.apply`, as a ratio to the share of the untouched image.

    Per condition: the share (None for an image that became one grey level), the ratio (None where
    either share is None or the untouched share is 0), whether it lies in the band `BAND`, the share
    cut off at black or white at each step (`degrade`'s own count) and the shape of the image. The
    coarsening steps use a factor of `COARSEN_FACTOR`, named in the result."""
    full = pore_share(image)
    found = {}
    for condition in degrade.conditions() if conditions is None else conditions:
        made, cut = degrade.apply(image, condition, seed, NM_AT_FULL, count=True)
        share = pore_share(made)
        ratio = share / full if share is not None and full else None
        found[condition.name] = {
            "pore_share": share,
            "ratio": ratio,
            "holds": holds(ratio),
            "share_cut_off": [float(c) for c in cut],
            "shape": [int(n) for n in made.shape],
        }
    return {
        "seed": seed,
        "band": list(BAND),
        "coarsen_factor": COARSEN_FACTOR,
        "pore_share_untouched": full,
        "conditions": found,
    }


def agreement(image: np.ndarray, classes: np.ndarray) -> dict:
    """The thresholded pore against the segmentation's pore at full quality: the two shares and the
    Dice score (`checks.dice`). The only check that the threshold finds the pores at all."""
    found = ~checks.bright_solid(image)
    pore = classes == CLASSES.index("pore")
    return {
        "threshold_pore_share": float(found.mean()),
        "segmentation_pore_share": reference_share(classes),
        "dice": checks.dice(found, pore),
    }


# ---------------------------------------------------------------- C. accept or return


def accept_verdict(
    image: np.ndarray, nm_per_px: float | None, limits_path=None, limits=None
) -> dict:
    """The verdict of `accept` (its own `measure`, `read_limits` and `verdict`, not a copy) on this
    image against the limits file made for cracks, with `STATEMENT`. With no pixel size the
    headline is "returned: pixel size not given"."""
    measured = accept.measure(image, nm_per_px)
    limits = accept.read_limits(limits_path) if limits is None else limits
    made = accept.verdict(measured, limits)
    if made["verdict"] == "accepted":
        headline = "accepted"
    elif nm_per_px is None:
        headline = "returned: pixel size not given"
    else:
        headline = "returned"
    return {
        "image": IMAGE_FILE,
        "statement": STATEMENT,
        "headline": headline,
        "measured": measured,
        "limits": limits,
        **made,
    }


def accept_text(made: dict) -> str:
    """What the command prints of the verdict: a first line that says what it was checked against,
    then `accept.report` (every measurement beside its limit), its verdict line giving the
    headline."""
    lines = accept.report(made).splitlines()[1:]  # the report's own first line names the image
    lines = [
        f"Verdict: {made['headline']}" if x == f"Verdict: {made['verdict']}" else x for x in lines
    ]
    return "\n".join([f"Image {made['image']}: {made['statement']}.", *lines])


# ---------------------------------------------------------------- the command


def load(folder=None, published=None, limits_path=None) -> dict:
    """Everything the recorded run reads, refused with a sentence before anything is recorded."""
    folder, published = _folder(folder), _expected(published)
    grey = image(folder, published)
    classes, colour_of = _segment(folder, published, grey)
    return {
        "image": grey,
        "classes": classes,
        "colours": colour_of,
        "layout": layout(folder, published),
        "decurtained_shape": list(decurtained(folder, published)),
        "pixel_size_nm": pixel_size(folder),
        "pixel_size_from": pixel_size_source(folder),
        "limits": accept.read_limits(limits_path),
    }


def run(loaded: dict, seed: int) -> dict:
    """The recorded run: class shares, the verdict, the agreement and the 18 conditions."""
    grey, classes = loaded["image"], loaded["classes"]
    return {
        "image": IMAGE_FILE,
        "shape": [int(n) for n in grey.shape],
        "layout": loaded["layout"],
        "decurtained_shape": loaded["decurtained_shape"],
        "colour_of_class": loaded["colours"],
        "class_shares": class_shares(classes),
        "pixel_size_nm": loaded["pixel_size_nm"],
        "pixel_size_from": loaded["pixel_size_from"],
        "accept": accept_verdict(grey, loaded["pixel_size_nm"], limits=loaded["limits"]),
        "agreement": agreement(grey, classes),
        "under_conditions": under_conditions(grey, seed),
        "seed": seed,
    }


# ---------------------------------------------------------------- the tables


def conditions_markdown(under: dict) -> str:
    """One row per condition: the ratio of the pore share to the untouched image's (two decimals,
    half away from zero, a star after one outside the band), whether it lies in the band and the
    share cut off at black or white at each step."""
    head = [
        "Condition",
        "Ratio of pore share to the untouched image",
        f"Within {BAND_WORDS}",
        "Cut off at black or white, per step",
    ]
    rows = [
        [
            f"`{name}`",
            _mark(entry),
            "yes" if entry["holds"] else "no",
            _share(entry["share_cut_off"]),
        ]
        for name, entry in under["conditions"].items()
    ]
    return _table(head, rows)


def shares_markdown(shares: dict[str, float]) -> str:
    """The share of the image in each class, as a percentage of two decimals."""
    rows = [[name, _rounded(share * 100, 2) + "%"] for name, share in shares.items()]
    return _table(["Class", "Share of the image"], rows)


def result_of(folder: Path) -> dict | str:
    """The recorded result in the folder, or the sentence that says it is not yet read."""
    path = Path(folder) / f"{FILE}.json"
    if not path.is_file():
        return NOT_YET_READ
    result = json.loads(path.read_text(encoding="utf-8")).get("result")
    return NOT_FINISHED if not isinstance(result, dict) else result


def tables(results: Path | None = None) -> dict[str, str]:
    """The table of the results pages, by name (`TABLE_NAME`), made from `nmc811.json` in the
    results folder; until the file exists, or if its run did not finish, it says not yet read."""
    folder = paths.RESULTS if results is None else Path(results)
    result = result_of(folder)
    if isinstance(result, str):
        return {TABLE_NAME: result}
    return {TABLE_NAME: conditions_markdown(result["under_conditions"])}


def printed(result: dict) -> str:
    """What the recorded run prints after the verdict: the agreement, then the class shares and the
    conditions as tables, each marked as `coarse_reading.marked` marks a table for a page."""
    from errorbudget.coarse_reading import marked

    both = result["agreement"]
    seen = result["under_conditions"]
    return "\n".join(
        [
            "Threshold against segmentation at full quality: pore share "
            f"{both['threshold_pore_share']:.4f} against {both['segmentation_pore_share']:.4f}, "
            f"Dice {both['dice']:.4f}.",
            f"Coarsening to 45 nm is a factor of {seen['coarsen_factor']} here (pixel size not "
            f"known). Seed {seen['seed']}. A star marks a ratio outside {BAND_WORDS}.",
            marked(
                {
                    SHARES_TABLE_NAME: shares_markdown(result["class_shares"]),
                    TABLE_NAME: conditions_markdown(seen),
                }
            ).rstrip("\n"),
        ]
    )
