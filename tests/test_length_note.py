"""The figures of the note on crack length (20 December 2026) equal the results files they cite.

Read only: the three files are opened, never written. Skipped, with the reason, where the results
folder does not hold them (a fresh checkout, or a copy without `ERRORBUDGET_HOME`).
"""

import json
from pathlib import Path

import pytest

from errorbudget import paths

CHECK = paths.RESULTS / "length-check.json"
SCORED = paths.RESULTS / "coarsen-read.json"
CORRECTED = paths.RESULTS / "coarsen-read-length-2026-12-20.json"
PAGES = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(
    not (CHECK.exists() and SCORED.exists() and CORRECTED.exists()),
    reason="a results file of the note (length-check, coarsen-read, its corrected twin) is missing",
)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))["result"]


def test_the_corrected_total_is_1_001_times_the_earlier_one_in_each_section():
    sections = load(CHECK)
    assert sorted(sections) == ["cycled", "initial", "stored"]
    for name, section in sections.items():
        assert f"{section['classes']['any']['ratio']:.3f}" == "1.001", name


def test_every_length_ratio_of_the_corrected_reading_is_within_0_002_of_the_scored_one():
    scored, corrected = load(SCORED)["score"], load(CORRECTED)["score"]
    worst = {"average": 0.0, "sample": 0.0}
    for method in worst:
        for kind, found in scored[method]["types"].items():
            here = corrected[method]["types"][kind]["ratios"]["length"]
            for a, b in zip(found["ratios"]["length"], here, strict=True):
                worst[method] = max(worst[method], abs(a - b))
    assert worst["average"] <= 0.002 and worst["sample"] <= 0.002, worst
    # the note says "within 0.002", so 0.001 must not have been enough for either method
    assert worst["average"] > 0.001 or worst["sample"] > 0.001, worst


def test_the_areas_the_limits_and_the_verdict_are_the_same():
    scored, corrected = load(SCORED)["score"], load(CORRECTED)["score"]
    assert corrected["scored_by"] == scored["scored_by"]
    for method in ("average", "sample"):
        assert corrected[method]["prediction_met"] == scored[method]["prediction_met"]
        assert corrected[method]["types_passing"] == scored[method]["types_passing"]
        for kind, found in scored[method]["types"].items():
            here = corrected[method]["types"][kind]
            assert here["ratios"]["area"] == found["ratios"]["area"], (method, kind)
            assert here["limit_index"] == found["limit_index"], (method, kind)
            assert here["steps_beyond_area"] == found["steps_beyond_area"], (method, kind)
            assert here["passes"] == found["passes"], (method, kind)
    assert corrected["prediction_met"] == scored["prediction_met"]


def test_the_pages_that_report_a_length_carry_the_note_with_these_figures():
    figures = "1.001 times this one in each of the three sections' labels"
    for page in ("docs/image-quality.md", "docs/checks.md"):
        text = " ".join((PAGES / page).read_text(encoding="utf-8").split())
        assert figures in text, page
        assert "every ratio within 0.002 of" in text, page
        assert "The result of 19 December stands as scored." in text, page
    for page in ("docs/label-record.md",):
        text = " ".join((PAGES / page).read_text(encoding="utf-8").split())
        assert "a corrected length is 1.001 times as large in total" in text, page
    # the front page reports no length result; its limits still name the loss and where it is shown
    front = (PAGES / "README.md").read_text(encoding="utf-8")
    limits = front.split("## Limits", 1)[1].split("\n## ", 1)[0]
    assert "The length measurement loses some diagonal cracks" in limits
    assert "(docs/checks.md)" in limits
