"""The label-edge line follows the named length measurement.

Built pictures and stand-in readers only: no real section, no trained model, no graphics card.
Every file a test writes goes to a temporary results folder. `edge_line` takes the name of the way
length is measured (`measure.LENGTHS`), and `budget --length` hands it on. With the default, every
figure of the line is what it was before the name existed.
"""

import json

import numpy as np
import pytest
from scipy import ndimage
from test_budget import stand_in_section
from test_edges import crack
from test_edges_redrawn import stack, strip

from errorbudget import cli, edges
from errorbudget.cracks import CLASSES
from errorbudget.edges import SHIFTS as DEFAULT_SHIFTS
from errorbudget.edges import edge_line
from errorbudget.implant import Line, draw
from errorbudget.measure import DEFAULT_LENGTH, LENGTHS, measure

OTHER = LENGTHS[1]
SHIFTS = (-1.0, -0.5, 0.5, 1.0)
FIRST = CLASSES[0]
BAND = 100  # drawn length of the built bands, pixels


# ---- the line as it was before it took a length: a frozen copy of the function on `main` --------


def edge_line_before(labels, shifts=DEFAULT_SHIFTS, names=CLASSES) -> dict:
    """`edges.edge_line` as it stood on `main` at 7d37068 (it always measured length with the
    default), kept here word for word so that the new one can be held to it. It uses the module's
    own `_fields`, `_cut` and `_reach`, which the change does not touch."""
    labels = np.asarray(labels)
    reach = edges._reach(shifts)

    def read(share):
        cut = share >= 0.5
        now = measure(cut)
        return {
            "area": float(share.sum(dtype=np.float64)),
            "length": float(now.length),
            "count": int(now.count),
            "pixels": int(cut.sum()),
        }

    classes = {}
    for name, mask in zip(names, labels.astype(bool), strict=True):
        before = measure(mask)
        original, number = ndimage.label(mask, structure=edges._EIGHT)
        padded, windows = edges._fields(mask, reach)
        redrawn = read(edges._cut(padded, windows, 0, reach))
        rows_ = []
        for by in shifts:
            share = mask.astype(np.float32) if by == 0 else edges._cut(padded, windows, by, reach)
            found = read(share)
            left = np.bincount(original[share >= 0.5], minlength=number + 1)[1:]
            rows_.append(
                {
                    "shift": by,
                    **found,
                    "area_ratio": edges._ratio(found["area"], before.area),
                    "length_ratio": edges._ratio(found["length"], before.length),
                    "count_ratio": edges._ratio(found["count"], before.count),
                    "area_ratio_to_redrawn": edges._ratio(found["area"], redrawn["area"]),
                    "length_ratio_to_redrawn": edges._ratio(found["length"], redrawn["length"]),
                    "count_ratio_to_redrawn": edges._ratio(found["count"], redrawn["count"]),
                    "removed": int((left == 0).sum()),
                }
            )
        classes[name] = {
            "unshifted": {
                "area": float(before.area),
                "length": float(before.length),
                "count": int(before.count),
            },
            "redrawn": redrawn,
            "redrawing": {
                "area": edges._ratio(redrawn["area"], before.area),
                "length": edges._ratio(redrawn["length"], before.length),
                "count": edges._ratio(redrawn["count"], before.count),
            },
            "shifts": rows_,
        }
    return {"shifts": list(shifts), "classes": classes}


def built_label(seed: int) -> np.ndarray:
    """A small label stack of three classes: a few drawn strokes at random angles and widths, a
    disc and a one-pixel dot in some of them, so that the labels differ in every way a shift can
    tell apart (long and short cracks, diagonal ones, touching ones, an empty class)."""
    rng = np.random.default_rng(seed)
    shape = (70, 110)
    out = np.zeros((len(CLASSES), *shape), bool)
    for k in range(len(CLASSES)):
        if k == seed % len(CLASSES) and seed % 4 == 0:
            continue  # now and then a class with nothing in it
        strokes = []
        for _ in range(int(rng.integers(1, 4))):
            y, x = rng.uniform(12, shape[0] - 12), rng.uniform(15, shape[1] - 15)
            angle = rng.uniform(0, np.pi)
            half = rng.uniform(4, 14) * np.array([np.sin(angle), np.cos(angle)])
            ends = np.array([[y, x] - half, [y, x] + half])
            width = float(rng.uniform(1.5, 6))
            strokes.append(Line(ends, np.array([width, width])))
        out[k] = draw(strokes, shape).mask
        if rng.random() < 0.4:
            y, x = np.mgrid[: shape[0], : shape[1]]
            out[k] |= (y - 55) ** 2 + (x - rng.integers(10, 100)) ** 2 <= rng.uniform(2, 5) ** 2
        if rng.random() < 0.3:
            out[k, int(rng.integers(2, shape[0] - 2)), int(rng.integers(2, shape[1] - 2))] = True
    return out


# Where a band 4 pixels wide and `BAND` long at 45 degrees lies on the pixel grid (centre row,
# column). The default length measurement reads it at nothing, about half, or about half again.
PLACES = ((151.0, 150.5), (150.25, 150.75), (150.75, 150.25))


# 1. With the default length the line is the one `main` gives -----------------------------------


def test_with_the_default_length_the_line_equals_the_one_on_main_field_for_field_on_20_labels():
    labels = [built_label(seed) for seed in range(20)]
    assert len({label.tobytes() for label in labels}) == 20
    assert any(label.any(axis=(1, 2)).sum() < len(CLASSES) for label in labels)  # an empty class
    for label in labels:
        before = edge_line_before(label)
        assert edge_line(label) == before
        assert edge_line(label, length=DEFAULT_LENGTH) == before
        assert edge_line(label, DEFAULT_SHIFTS, CLASSES, DEFAULT_LENGTH) == before


def test_the_default_length_is_the_one_every_earlier_result_used_and_the_signature_is_in_order():
    import inspect

    given = inspect.signature(edge_line).parameters
    assert list(given) == ["labels", "shifts", "names", "length"]
    assert given["length"].default == DEFAULT_LENGTH == "2026-12-18"


# 2. The named length is used for every length row, and for nothing else -------------------------


def test_with_the_other_length_every_length_row_is_measured_that_way_and_nothing_else_changes():
    label = stack(crack(4, length=BAND, degrees=45, centre=PLACES[1]))
    old = edge_line(label)
    new = edge_line(label, length=OTHER)
    reach = edges._reach(DEFAULT_SHIFTS)
    padded, windows = edges._fields(label[0], reach)
    about = new["classes"][FIRST]
    # the label's own pixels, the re-drawing at zero shift and each shifted picture
    assert about["unshifted"]["length"] == measure(label[0], length=OTHER).length
    redrawn = edges._cut(padded, windows, 0, reach) >= 0.5
    assert about["redrawn"]["length"] == measure(redrawn, length=OTHER).length
    for row in about["shifts"]:
        cut = edges._cut(padded, windows, row["shift"], reach) >= 0.5
        assert row["length"] == measure(cut, length=OTHER).length, row["shift"]
        assert row["length_ratio_to_redrawn"] == pytest.approx(
            row["length"] / about["redrawn"]["length"]
        )
        assert row["length_ratio"] == pytest.approx(row["length"] / about["unshifted"]["length"])
    assert about["redrawing"]["length"] == pytest.approx(
        about["redrawn"]["length"] / about["unshifted"]["length"]
    )
    # the two names do read this band differently, so the test can tell them apart
    assert about["redrawn"]["length"] != old["classes"][FIRST]["redrawn"]["length"]

    def without_length(report: dict) -> dict:
        """Everything of a report that is not a length: area, count, pixels, removed, the areas'
        and counts' ratios, and the keys that say how a shift is made."""
        out = {"shifts": report["shifts"], "classes": {}}
        for name, kind in report["classes"].items():
            out["classes"][name] = {
                "unshifted": {k: v for k, v in kind["unshifted"].items() if k != "length"},
                "redrawn": {k: v for k, v in kind["redrawn"].items() if k != "length"},
                "redrawing": {k: v for k, v in kind["redrawing"].items() if k != "length"},
                "shifts": [
                    {k: v for k, v in r.items() if "length" not in k} for r in kind["shifts"]
                ],
            }
        return out

    assert without_length(new) == without_length(old)


def test_on_a_straight_strip_along_the_rows_the_other_length_agrees_with_the_default():
    """Both names read a strip along the pixel rows alike: the figures the page states for it (the
    re-drawing leaves the length within 0.2%, the move alone within 2%) hold for both, and so does
    each length against the default's, within the 2% of the move."""
    label = stack(strip(120))
    old = edge_line(label, shifts=SHIFTS)["classes"][FIRST]
    new = edge_line(label, shifts=SHIFTS, length=OTHER)["classes"][FIRST]
    assert new["redrawing"]["length"] == pytest.approx(1.0, abs=0.002)
    assert new["redrawn"]["length"] == pytest.approx(old["redrawn"]["length"], rel=0.02)
    for a, b in zip(old["shifts"], new["shifts"], strict=True):
        assert b["length"] == pytest.approx(a["length"], rel=0.02), a["shift"]
        assert b["length_ratio_to_redrawn"] == pytest.approx(1.0, abs=0.02), a["shift"]


def test_a_4_pixel_band_at_45_degrees_reads_differently_and_the_other_stays_in_its_limits():
    """The default reads this band at a fraction, or at a multiple, of its length, depending on
    where it lies on the pixel grid; the other name reads it within the limits `measure.py` states
    for `2026-12-20`: no more than 10% too long, and no more than 10% plus one width (as a share
    of the length) too short, the allowance `tests/test_measure.py` makes for the ends. A shift
    moves each end by the shift, so the drawn length of a shifted band is `BAND + 2 * shift`
    (the ends are square to the band)."""
    width = 4
    found = {}
    for centre in PLACES:
        label = stack(crack(width, length=BAND, degrees=45, centre=centre))
        found[centre] = (
            edge_line(label, shifts=SHIFTS)["classes"][FIRST],
            edge_line(label, shifts=SHIFTS, length=OTHER)["classes"][FIRST],
        )
    for old, new in found.values():
        assert abs(old["redrawn"]["length"] / new["redrawn"]["length"] - 1) > 0.2
        for kind, drawn in [(new["redrawn"], BAND)] + [
            (r, BAND + 2 * r["shift"]) for r in new["shifts"]
        ]:
            error = kind["length"] / drawn - 1
            assert -(0.10 + width / drawn) <= error <= 0.10, (kind, error)


# 3. An unknown length name is refused ----------------------------------------------------------


@pytest.mark.parametrize("name", ["2026-12-19", "2026-12-21", "", "default", None])
def test_an_unknown_length_name_is_refused_and_the_message_names_the_two_that_exist(name):
    for label in (stack(strip(40)), np.zeros((len(CLASSES), 20, 20), bool)):
        with pytest.raises(ValueError) as refused:
            edge_line(label, length=name)
        for known in LENGTHS:
            assert known in str(refused.value)


def test_a_length_name_is_refused_before_anything_is_worked_on_and_both_known_names_are_taken():
    with pytest.raises(ValueError):
        edge_line(np.zeros((0, 5, 5), bool), names=(), length="2026-12-19")
    for name in LENGTHS:
        assert edge_line(stack(strip(30)), length=name)["classes"][FIRST]["unshifted"]["count"] == 1


# 4. `budget --length` hands the name to the line -------------------------------------------------


def test_budget_hands_its_length_to_the_edge_line_and_the_results_file_says_which(
    monkeypatch, tmp_path
):
    _, _, results, _ = stand_in_section(monkeypatch, tmp_path)
    given = []
    real = edges.edge_line

    def stand_in(labels, *args, **kwargs):
        given.append((args, kwargs))
        return real(labels, *args, **kwargs)

    monkeypatch.setattr(edges, "edge_line", stand_in)
    flags = ["--width", "1024", "--top", "0", "--bottom", "1024", "--share", "0.5"]
    assert cli.main(["budget", "initial", *flags, "--seeds", "0", "1", "--length", OTHER]) == 0
    assert [(args, kwargs.get("length")) for args, kwargs in given] == [((), OTHER)]
    name = f"budget-initial-length-{OTHER}"
    written = json.loads((results / f"{name}.json").read_text(encoding="utf-8"))["result"]
    assert written["length"] == OTHER
    assert written["edge_line_over"] == (
        "edges.edge_line of the whole label picture, not only the kept blocks; "
        f"length as of {OTHER}"
    )
