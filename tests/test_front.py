"""The front page (`README.md`): its blocks, its figure, its word count and its links.

Every block between markers is compared, byte for byte, with `errorbudget front-page-text` on the
real results files, and the figure file with `front-page-figure`'s output; where a results file is
not there those tests are skipped, with the reason, and a run that reports a skip has not checked
the page. The rules about the page (words before the figure, no figure outside markers, every link
reaches a page) are tried on built text as well as on the real page, so that each can fail. No test
here runs a model, a simulation or a scoring command; the real results are only read.
"""

import json
import re
from pathlib import Path

import built_limits
import pytest

from errorbudget import choose, cli, front, limits, paths, readout

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
FIGURE = ROOT / "docs" / "figures" / front.FIGURE_NAME
BLOCK = re.compile(r"<!-- front: (.+?) -->\n(.*?)\n<!-- end front -->", re.S)
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK = re.compile(r"\]\(([^)\s]+)\)")


# ---------------------------------------------------------------- the rules, as functions of text


def words_before_the_figure(text: str) -> int:
    """The words (a run of characters with a letter or digit in it) before the first figure."""
    found = IMAGE.search(text)
    assert found, "the page has no figure"
    head = re.sub(r"<!--.*?-->", "", text[: found.start()], flags=re.S)
    return sum(1 for w in head.split() if re.search(r"[A-Za-z0-9]", w))


def figures_outside_markers(text: str) -> list[str]:
    """The digits left on the page once the marked blocks, the code, the link targets, the
    dates and the names (`Prediction 2`, the licence) are taken out."""
    text = BLOCK.sub("", text)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`]*`", "", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    months = "January|February|March|April|May|June|July|August|September|October|November|December"
    text = re.sub(rf"\b\d{{1,2}} (?:{months}) (?:19|20)\d\d\b", "", text)
    text = re.sub(r"\b(?:Prediction|Study) \d\b|\bCC BY 4\.0\b|\b(?:19|20)\d\d\b", "", text)
    return re.findall(r"\S*\d\S*", text)


def broken_links(text: str, root: Path = ROOT) -> list[str]:
    missing = []
    for target in LINK.findall(text):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        if not (root / target.split("#")[0]).exists():
            missing.append(target)
    return missing


def blocks_of(text: str) -> dict[str, str]:
    return dict(BLOCK.findall(text))


# ---------------------------------------------------------------- built files and built pages


def entry(
    cls, lower, upper, answer, higher=None, no_range=None, ratio=1.0, shares=None, crops=(10, 11)
):
    shares = shares or {"real difference": 0.1, "no difference that matters": 0.2}
    shares = {**shares, "cannot tell": 1 - sum(shares.values())}
    shares = {"real_higher_A": 0.0, "real_higher_B": shares["real difference"], **shares}
    return {
        "sections": ["initial", "cycled"],
        "class": cls,
        "level": "scored" if tuple(crops) == (10, 11) else str(crops[0]),
        "crops": list(crops),
        "first_repeat": {
            "ratio": ratio,
            "lower": lower,
            "upper": upper,
            "no_range": no_range,
            "answers": {"1.2": {"answer": answer, "higher": higher}},
        },
        "over_repeats": {"repeats": 2000, "shares": {"1.2": shares}},
    }


def corrected(estimate: float) -> dict:
    """What `readout.no_range_words` reads of a section's corrected total, at each number of
    crops and for each class."""
    one = {"first_repeat": {"estimate": estimate}}
    return {
        "runs": {
            str(n): {"open": one, "hairline": one, "in_grain": one} for n in (10, 11, 20, 40, 80)
        }
    }


def built_levels(settled_at=40):
    """Levels of crops for the pair: open cracks are settled (a real difference, B higher, in 85%
    of the repeats) from `settled_at` crops, and hairline cracks are never (95% cannot tell)."""
    found = []
    for crops in ((20, 20), (40, 40), (80, 80)):
        real = 0.85 if crops[0] >= settled_at else 0.5
        found.append(
            entry(
                "open",
                1.5,
                3.0,
                "real difference",
                "B",
                crops=crops,
                shares={"real difference": real, "no difference that matters": 0.0},
            )
        )
        found.append(
            entry(
                "hairline",
                0.5,
                2.0,
                "cannot tell",
                crops=crops,
                shares={"real difference": 0.05, "no difference that matters": 0.0},
            )
        )
    return found


def built_pixel_reading(pixel=built_limits.one):
    """The scored reading at coarser pixels, built, with the part of the score `predictions` reads;
    `pixel(section, size, crack, measure)` gives each ratio to full sharpness (1 for none)."""
    return built_limits.pixel_result(pixel)


def built_files(met=(False, False, False, False), pixel=built_limits.one, conditions=None):
    p2_types = {k: {} for k in ("in_grain", "hairline", "open")}
    return {
        "conditions": conditions or built_limits.conditions_result(),
        "coarsen": {
            **built_pixel_reading(pixel),
            "score": {
                "scored_by": "average",
                "types_passing": 1 if met[1] else 0,
                "prediction_met": met[1],
                "average": {"types": p2_types},
            },
        },
        "prediction 1": {
            "scored": {
                "pass_marks": {
                    "corrected_at_least": 0.92,
                    "corrected_at_most": 0.98,
                    "uncorrected_below": 0.8,
                },
                "met": met[0],
                "shares": [
                    {
                        "share": 0.0005,
                        "passes": met[0],
                        "failed": [] if met[0] else ["uncorrected"],
                        "pooled": {
                            "corrected": {"share_holding": 0.95, "holds": 7600, "repeats": 8000},
                            "uncorrected": {"share_holding": 0.9, "holds": 7200, "repeats": 8000},
                        },
                    }
                ],
            }
        },
        "verdicts": {
            "tolerances": [1.1, 1.2, 1.3, 1.5],
            "repeats": 2000,
            "corrected_totals": {"initial": corrected(300.0), "cycled": corrected(300.0)},
            "verdicts": [
                entry("open", 1.5, "unbounded", "real difference", "B", ratio=2.0),
                entry("hairline", 0.9, 1.1, "no difference that matters", ratio=1.0),
                *built_levels(),
            ],
            "prediction_3": {
                "met": met[2],
                "needed": 2,
                "sections_narrower": ["cycled"],
                "per_section": {"initial": {}, "cycled": {}, "stored": {}},
            },
        },
        "cell score": {
            "score": {
                "needed": 15,
                "cells": 20,
                "counts": {"own-rate": 0, "fixed-c3": 0},
                "verdict": "met" if met[3] else "not met",
            }
        },
    }


def built_page(words: int) -> str:
    return "# t\n\n" + " ".join(["word"] * (words - 1)) + "\n\n![a figure](docs/figures/x.svg)\n"


# ---------------------------------------------------------------- real files


def real_files():
    try:
        found = front.read_files()
    except FileNotFoundError as missing:
        pytest.skip(f"a results file is not here: {missing}")
    if found["conditions"] is None:
        pytest.skip(f"a results file is not here: {front.CONDITIONS_FILE}")
    return found


# ---------------------------------------------------------------- 1. the blocks


def test_1_every_block_of_the_front_page_is_the_commands_output_byte_for_byte():
    made = front.blocks(real_files())
    on_page = blocks_of(README.read_text(encoding="utf-8"))
    assert list(on_page) == list(front.BLOCK_NAMES)
    for name, text in made.items():
        assert on_page[name] == text, f"the block {name!r} is not the command's output"


def test_1_one_digit_changed_in_a_block_fails_the_comparison():
    files = built_files()
    page = front.front_page_text(files)
    assert blocks_of(page) == front.blocks(files)
    for i, ch in enumerate(page):
        if ch.isdigit() and i > 40:
            changed = page[:i] + str((int(ch) + 1) % 10) + page[i + 1 :]
            assert blocks_of(changed) != front.blocks(files)
            break


def test_1_the_command_prints_the_blocks_and_writes_a_file_outside_results_only(tmp_path, capsys):
    real_files()
    assert cli.main(["front-page-text"]) == 0
    shown = capsys.readouterr().out
    assert blocks_of(shown) == blocks_of(README.read_text(encoding="utf-8"))
    out = tmp_path / "t.md"
    assert cli.main(["front-page-text", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == shown
    inside = paths.RESULTS / "front-test-must-not-exist.md"
    assert cli.main(["front-page-text", "--out", str(inside)]) == 1
    assert not inside.exists()


def test_1_the_answer_counts_the_predictions_met_and_gives_the_cases_answers():
    for met in ((False,) * 4, (True, False, True, False)):
        text = front.answer_text(built_files(met))
        assert f"{sum(met)} were met" in text
    text = front.answer_text(built_files())
    # each share is the share of the answer given, not always that of "cannot tell"
    assert "10.0% and 20.0% of the draws give the same answer" in text
    assert "give the same answer (corrected towards the dataset's published labels, not " in text
    assert "open cracks, real difference, section B higher" in text
    assert "hairline cracks, no difference that matters" in text
    assert "10 and 11 labelled crops" in text and "tolerance of 20%" in text


def test_1_an_answer_the_file_records_that_its_range_does_not_give_is_refused():
    files = built_files()
    files["verdicts"]["verdicts"][1]["first_repeat"]["answers"]["1.2"]["answer"] = "cannot tell"
    with pytest.raises(ValueError, match="is not the answer"):
        front.answer_text(files)


def test_1_a_record_of_a_changed_or_unfinished_run_is_refused():
    with pytest.raises(ValueError, match="did not finish"):
        front._finished({"exit_code": 1, "result": {}}, "x.json")
    with pytest.raises(ValueError, match="hash"):
        front._finished({"exit_code": 0, "result": {"a": 1}, "output_sha256": "0"}, "x.json")


def test_1_the_prediction_table_has_one_row_each_with_met_or_not_met_written_as_a_result():
    rows = front.predictions(built_files((True, False, False, False)))
    assert [r["number"] for r in rows] == [1, 2, 3, 4]
    assert [r["met"] for r in rows] == [True, False, False, False]
    table = front.predictions_table(built_files((True, False, False, False)))
    assert table.count("| not met |") == 3 and table.count("| met |") == 1
    assert "every share passed" in front.predictions(built_files((True,) * 4))[0]["why"]


# ------------------------------------------------------------ 1b. the answer block, in plain words


def with_open(files, **changes):
    """`files` with the first (scored) open-crack verdict changed."""
    one = next(v for v in files["verdicts"]["verdicts"] if v["level"] == "scored")
    assert one["class"] == "open"
    one["first_repeat"].update(changes)
    return files


def test_1b_the_answer_block_gives_the_method_the_case_and_each_answer_in_plain_words():
    files = built_files()
    text = front.answer_block(files)
    assert text.startswith(choose.METHOD)
    assert "[the plan](docs/analysis-plan.md)" not in text  # it is in the figure caption
    assert "Is the cycled or the initial section's crack area per unit area over 1.2 times" in text
    assert "the other's? With 10 and 11 crops: " in text
    assert "With 10 and 11 crops: " in text
    assert "open cracks (large), real difference, cycled higher" in text
    assert "hairline cracks (narrow), no difference that matters" in text
    assert "the first of 2000 repeats" not in text  # that is said under the figure
    assert (ROOT / "docs/analysis-plan.md").is_file()  # the caption links it
    assert "0 of 4 predictions were met" in text
    assert text.endswith(
        "Every corrected number is corrected towards the dataset's published labels, not towards "
        "the truth."
    )
    assert "at or below zero" not in text
    assert front.answer_block(built_files((True, False, True, False))).count("2 of 4 predictions")


def test_1b_the_tolerance_and_the_crops_are_read_from_the_file(monkeypatch):
    files = built_files()
    files["verdicts"]["verdicts"][0]["crops"] = [12, 13]
    assert "With 12 and 13 crops" in front.answer_block(files)
    monkeypatch.setattr(front, "TOLERANCE", 1.3)
    monkeypatch.setattr(front, "KEY", "1.3")
    for v in files["verdicts"]["verdicts"]:
        v["first_repeat"]["answers"]["1.3"] = v["first_repeat"]["answers"]["1.2"]
        v["over_repeats"]["shares"]["1.3"] = v["over_repeats"]["shares"]["1.2"]
    assert "per unit area over 1.3 times the other's?" in front.answer_block(files)


def test_1b_a_case_with_no_range_says_why_in_words_and_never_in_the_files_shorthand():
    files = with_open(
        built_files(),
        lower=None,
        upper=None,
        ratio=None,
        no_range="total A is at or below zero: the logarithm of a total at or below zero is not",
    )
    files["verdicts"]["verdicts"][0]["first_repeat"]["answers"]["1.2"] = {
        "answer": "cannot tell",
        "higher": None,
    }
    for section in ("initial", "cycled"):
        files["verdicts"]["corrected_totals"][section] = corrected(0.0)
    text = front.answer_block(files)
    assert (
        "open cracks (large), cannot tell (the initial section's crops held no "
        "open crack, so no range)"
    ) in text
    assert "at or below zero" not in text
    # the same words are those of the readout (one wording on both pages)
    assert readout.no_range_words(files["verdicts"]["verdicts"][0], files["verdicts"]) in text
    # a total that is not nothing is not said to hold no crack
    files["verdicts"]["corrected_totals"]["initial"] = corrected(-5.0)
    assert "gave a total of zero or less" in front.answer_block(files)
    # the second section, and a reason the page has no words for, are said as the file says them
    files["verdicts"]["verdicts"][0]["first_repeat"]["no_range"] = "total B is at or below zero: x"
    files["verdicts"]["corrected_totals"]["cycled"] = corrected(0.0)
    assert "the cycled section's crops held no open crack" in front.answer_block(files)
    files["verdicts"]["verdicts"][0]["first_repeat"]["no_range"] = "no standard error: x"
    assert "(no standard error, so no range)" in front.answer_block(files)


def test_1b_how_many_crops_settle_each_case_is_the_readouts_own_call():
    files = built_files()  # open cracks: a real difference in 85% from 40 crops; hairline never
    text = front.answer_block(files)
    assert (
        "for open cracks, 40 crops of each section; for hairline cracks, no number tried, up to 80."
        in text
    )
    got, most = readout.settled(files["verdicts"], "open")
    assert got[0] == (40, 40) and most == 80
    assert "Enough (one clear answer in at least 80% of 2000 repeated picks)" in text
    # later, and never: the number follows the file
    assert "for open cracks, 80 crops of each section" in front.answer_block(
        {
            **files,
            "verdicts": {
                **files["verdicts"],
                "verdicts": [*files["verdicts"]["verdicts"][:2], *built_levels(settled_at=80)],
            },
        }
    )
    never = built_levels(settled_at=1000)
    assert "for open cracks, no number tried, up to 80" in front.answer_block(
        {
            **files,
            "verdicts": {
                **files["verdicts"],
                "verdicts": [*files["verdicts"]["verdicts"][:2], *never],
            },
        }
    )


def test_1b_the_mark_is_at_least_80_percent_exactly_and_the_two_sides_are_not_added():
    files = built_files()
    levels = []
    for crops in ((20, 20), (40, 40), (80, 80)):
        both = 0.8 if crops[0] == 20 else 0.5  # 80% of the repeats, but split in two sides
        v = entry(
            "open",
            1.5,
            3.0,
            "real difference",
            "B",
            crops=crops,
            shares={"real difference": both, "no difference that matters": 0.0},
        )
        v["over_repeats"]["shares"]["1.2"]["real_higher_B"] = both / 2
        v["over_repeats"]["shares"]["1.2"]["real_higher_A"] = both / 2
        levels.append(v)
    levels.append(entry("hairline", 0.5, 2.0, "cannot tell", crops=(80, 80)))
    files["verdicts"]["verdicts"] = [*files["verdicts"]["verdicts"][:2], *levels]
    assert "for open cracks, no number tried, up to 80" in front.answer_block(files)  # split sides
    levels[0]["over_repeats"]["shares"]["1.2"]["real_higher_B"] = 0.8
    assert "for open cracks, 20 crops of each section" in front.answer_block(files)
    levels[0]["over_repeats"]["shares"]["1.2"]["real_higher_B"] = 0.79
    assert "for open cracks, no number tried, up to 80" in front.answer_block(files)


def lowest_failing(size: str):
    """A pixel reading whose ratios leave the band at `size` nm and every coarser size."""
    sizes = list(built_limits.SIZES)

    def pixel(section, at, crack, measure):
        return 2.0 if sizes.index(at) >= sizes.index(size) else 1.0

    return pixel


@pytest.mark.parametrize(
    ("pixel", "said"),
    [
        (built_limits.one, "no reading left the 25% band that the [imaging request]"),
        (
            lowest_failing("32"),
            "at 32 nm, the finest coarser size tried, some readings had left the 25%",
        ),
        (lowest_failing("90"), "readings stayed in the 25% band that the [imaging request]"),
    ],
)
def test_1b_the_pixel_size_limit_is_the_imaging_requests_and_is_said_to_be_simulated(pixel, said):
    files = built_files(pixel=pixel)
    text = front.answer_block(files)
    assert said in text and "(docs/imaging-request.md) allows" in text
    assert "coarser pixels are simulated." in text and "22.3 nm" in text
    assert (ROOT / "docs" / "imaging-request.md").is_file()
    entry_ = front.pixel_limit(files)
    table = limits.request_text({"conditions": files["conditions"], "pixel": files["coarsen"]})
    cell = re.search(r"\| Pixel size \(nm\) \| ([^|]+) \|", table).group(1)
    assert cell == limits.words(limits.Limit(**entry_["asked"]), entry_["strengths"])
    number = re.search(r"(\d+)", cell)
    if number:  # the size the limit is found at (the first size that failed, or the strongest kept)
        assert f"{number.group(1)} nm" in text


def test_1b_a_pixel_size_limit_of_no_pixel_size_says_so_and_still_says_simulated():
    one = {"asked": {"status": limits.NONE, "index": None, "strength": None}, "strengths": [32.0]}
    assert front.pixel_limit_text(one, "22.3") == (
        "Pixels: the [imaging request](docs/imaging-request.md) sets no pixel-size limit "
        "(simulated)."
    )


def test_1b_the_answer_needs_the_conditions_reading_and_refuses_one_that_is_not_the_seed_0_one():
    files = built_files()
    files["conditions"] = None
    with pytest.raises(FileNotFoundError, match="conditions-read.json"):
        front.answer_block(files)
    files = built_files(conditions=built_limits.conditions_result(seed=1))
    with pytest.raises(ValueError, match="seed"):
        front.answer_block(files)


def test_1b_the_answer_block_is_what_the_blocks_function_prints_and_the_report_keeps_its_own():
    files = built_files()
    assert front.blocks(files)["answer"] == front.answer_block(files)
    assert front.answer_block(files) != front.answer_text(files)
    one = files["verdicts"]["verdicts"][0]
    one["first_repeat"].update(
        lower=None, upper=None, ratio=None, no_range="total A is at or below zero: x"
    )
    one["first_repeat"]["answers"]["1.2"]["answer"] = "cannot tell"
    # the report's block (`report.answer`) is made by `answer_text`, which is as it was
    assert "no range: total A is at or below zero" in front.answer_text(files)


def test_1b_the_page_says_the_pixel_size_limit_the_imaging_request_asks_for():
    files = real_files()
    page = blocks_of(README.read_text(encoding="utf-8"))["answer"]
    request = (ROOT / "docs" / "imaging-request.md").read_text(encoding="utf-8")
    cell = re.search(r"\| Pixel size \(nm\) \| ([^|]+) \|", request).group(1)
    entry_ = front.pixel_limit(files)
    found = {"conditions": files["conditions"], "pixel": files["coarsen"]}
    assert front.pixel_limit_text(entry_, limits.sharp_nm(found)) in page
    assert cell == limits.words(limits.Limit(**entry_["asked"]), entry_["strengths"])
    assert "coarser pixels are simulated" in page
    # the sharp images' pixel size and the band are the imaging request's own
    assert f"The sharp images have pixels of {limits.sharp_nm(found)} nm" in request
    assert f"({limits.sharp_nm(found)} nm)" in page
    assert "within 0.75 to 1.25 times" in request and "the 25% band" in page
    first = re.search(r"at (\d+) nm, the finest size tried", page)
    if first:  # a limit of "below 32": the finest size read already failed
        assert cell == f"below {first.group(1)}"


def test_1b_the_page_says_how_many_crops_the_readout_says_settle_each_case():
    files = real_files()
    page = blocks_of(README.read_text(encoding="utf-8"))["answer"]
    readout_page = (ROOT / "docs" / "readout.md").read_text(encoding="utf-8")
    for cls, name in front.CASES:
        got, most = readout.settled(files["verdicts"], cls)
        line = re.search(rf"^- {name.capitalize()}: (.*)$", readout_page, re.M).group(1)
        if got is None:
            assert f"not within {most} crops" in line
            assert f"for {name}, no number tried, up to {most}" in page
        else:
            assert f"{got[0][0]} crops of each lot" in line
            assert f"for {name}, {got[0][0]} crops of each section" in page


# ---------------------------------------------------------------- 1c. the terms of the page


def test_1c_each_term_of_the_prediction_table_is_said_in_plain_words_where_it_first_appears():
    table = front.predictions_table(built_files())
    for needle in (
        "cracks drawn into the images, so the true total is known",
        "the share of the image that the drawn cracks cover",
        "the pixel sizes tried, each 1.41 to 1.43 times coarser than the one before",
        "without a voltage hold at the end of charging, some single added resistance lands near "
        "both measured capacities, and with a hold none does",
        "and the corrected range in 95.0% (7600 of 8000)",
        "one extra resistance in series with the whole simulated cell",
        "simulated cells (they differ in coating loading, an assumption: the paper gives none)",
        "own-rate: each discharge follows a charge at its own current",
        "fixed-c3: both discharges follow a charge at C/3",
    ):
        assert needle in table, needle
    # a way of charging the page has no words for is not given words it was not given
    files = built_files()
    files["cell score"]["score"]["counts"] = {"own-rate": 0, "other-way": 1}
    assert "other-way: a way of charging" in front.predictions_table(files)


def test_1c_the_cell_table_holds_the_figures_and_the_terms_and_source_are_under_the_table():
    caption = front.cell_caption()
    for needle in (
        "C/15 and C/3 are a full discharge in 15 hours and in 3",
        "same condition as the initial section",
        "calendar-aged",
        front.PAPER,
        front.SUPPLEMENT,
    ):
        assert needle in caption, needle
    blocks = front.blocks(built_files())
    assert blocks["cell table"] == front.cell_table() + "\n\n" + caption
    assert caption not in blocks["figure caption"]
    assert "One cycled cell and one stored cell: a caution, not a law" in caption
    assert "One cell each" not in caption


def test_1c_the_figure_caption_says_plotted_and_what_a_real_difference_on_the_right_counts():
    text = front.figure_caption(built_files())
    assert "named and not plotted" in text and "not drawn" not in text
    assert "a real difference counts either section being higher, the two sides together" in text
    assert (
        "Left: from the first of the 2000 draws, as [the plan](docs/analysis-plan.md) fixed" in text
    )
    assert "Right: how many" in text
    # the tolerance of the answers is said as the ratio the answer asks about, either way
    answer = front.answer_block(built_files())
    assert f"over {front.KEY} times the other's" in answer
    assert f"give each answer at 20% (over {front.KEY} times either way; a real difference" in text


def test_1c_the_pages_sections_say_what_looked_fine_in_the_words_of_the_paper_page():
    text = " ".join(README.read_text(encoding="utf-8").split())
    assert (
        "The dataset's paper reports no robust difference in late grain-boundary cracking "
        "between the stored cathode and the initial one, yet at the faster discharge the stored "
        "cell delivered almost nothing. This project's own comparison of the two sections "
        "([`docs/verdict.md`](docs/verdict.md)), from the first of the repeated picks and at the "
        "tolerance of the answer above, finds more cracking inside grains (in-grain cracks) in "
        "the stored section at two of the four crop counts tried and cannot tell at the other "
        "two; for the other crack classes it cannot tell."
    ) in text
    assert "matches a fresh one" not in text and "cracks look fine" not in text
    assert "**A caution.** The stored cell's cracks were reported fine, yet it failed." in text
    verdicts = (ROOT / "docs" / "verdict.md").read_text(encoding="utf-8")
    assert "initial, stored" in verdicts
    # the verdicts quoted are those of the page's first table, the first draw
    assert verdicts.index("### The verdicts, from the first draw") < verdicts.index(
        "<!-- table: verdicts between sections, over the repeats -->"
    )
    data = (ROOT / "docs" / "data.md").read_text(encoding="utf-8")
    assert "open: a grain-boundary crack with a visible gap | intergranular_late" in data


def test_1c_the_opening_gives_the_three_points_a_decision_needs_and_names_the_three_sections():
    text = README.read_text(encoding="utf-8")
    opening = text[: text.index("## The answer")]
    for needle in ("**Enough labels.**", "**Fine pixels.**", "**A caution.**"):
        assert needle in opening, needle
    assert "three sections (initial, cycled, stored)" in opening
    assert opening.count("\n- **") == 3  # three points, each a list line of its own


def test_1c_the_limits_name_the_simulated_faults_and_the_length_faults_effect_on_prediction_2():
    text = " ".join(README.read_text(encoding="utf-8").split())
    section = text[text.index("## Limits") : text.index("## Pages")]
    assert "(blur, noise, low contrast, streaks and stripes) are simulated" in section
    assert "made in software from the sharp images, not taken with a coarser microscope" in section
    assert "Prediction 2 gives the same verdict with a corrected length" in section
    assert "(see [`docs/checks.md`](docs/checks.md))" in section
    checks = (ROOT / "docs" / "checks.md").read_text(encoding="utf-8")
    assert "the same limits and the same verdict" in checks  # what the page rests on
    degrade = (ROOT / "docs" / "image-quality.md").read_text(encoding="utf-8")
    assert "made coarser by software. That is **not** the same" in degrade


def test_1c_how_to_run_says_how_to_get_uv_the_python_version_and_what_is_skipped_and_printed():
    text = " ".join(README.read_text(encoding="utf-8").split())
    run = text[text.index("## How to run") : text.index("## Credits")]
    for needle in (
        "[uv](https://docs.astral.sh/uv/) (`pip install uv` gets it), which fetches Python `3.12`, "
        "the one version the project allows, if it is missing",
        "Clone the repository (`git clone <the address of this repository>`) and work in its top "
        "folder.",
        "in an older Windows PowerShell, type the two halves one after the other",
        "`demo` runs the whole method on an invented example with a known answer, with no image "
        "and no model",
        "the check, which takes minutes, passes on a fresh copy",
        "or the training packages or the cell-simulation package, which are not installed by "
        "default",
        "`docs/demo/data.json`, which holds recorded rows",
        "(each starts from a trained model's reading of the whole section)",
        "`fetch` prints each file's size and whether its checksum is the published one; `check` "
        "prints each data check's name and its figures; `demo --data` prints",
        "Without the images `demo --data` ends with exit code `1`",
        "The stored section is held back, so that nothing is tuned on it and its labels are read "
        "only for its error budget, for Prediction 3 and for the corrected totals; `demo --data` "
        "does not read it.",
        "(how much: [`docs/commands.md`](docs/commands.md))",
        "training the models (`uv sync --all-groups` brings the training packages)",
        "the maps of each model's reading of a section",
        "gives every command with its arguments",
        "Each records its commit, command, start, end, exit code and a hash of its result",
        "The cell table is made from figures cited from the paper, not from results files.",
    ):
        assert needle in run, needle
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.12,<3.13"' in pyproject
    assert "GB of free memory" in (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    assert "train =" in pyproject and "cell = " in pyproject  # the two optional groups
    assert "No `uv run errorbudget coarsen-read`" not in run
    assert "uv run errorbudget label-draws`" not in run  # no command is shown without its arguments
    assert "default-groups" in pyproject  # `uv sync` alone installs the default group only
    assert "Polaron (2026): two posts describing tools" in text
    assert "image quality, the error budget, correction and verdict, and the failed cell" in text
    assert "The drawn cracks failed the realism limit set beforehand" in text
    assert "(docs/drawn-cracks.md)" in text.replace("[`docs/drawn-cracks.md`](", "(").replace(
        "docs/drawn-cracks.md))", "docs/drawn-cracks.md)"
    )


def test_1c_the_conditions_reading_is_read_with_the_four_files_and_is_none_where_it_is_not_there(
    tmp_path,
):
    from errorbudget.record import output_hash

    names = {**front.FILE_NAMES, "conditions": front.CONDITIONS_FILE}
    for key, name in names.items():
        if key == "conditions":
            continue
        write = built_files()[key]
        record = {"exit_code": 0, "output_sha256": output_hash(write), "result": write}
        (tmp_path / name).write_text(json.dumps(record), encoding="utf-8")
    assert front.read_files(tmp_path)["conditions"] is None  # the prediction table needs no more
    assert "Prediction 1" in front.predictions_table(front.read_files(tmp_path))
    write = built_files()["conditions"]
    path = tmp_path / front.CONDITIONS_FILE
    record = {"exit_code": 0, "output_sha256": output_hash(write), "result": write}
    path.write_text(json.dumps(record), encoding="utf-8")
    assert front.read_files(tmp_path)["conditions"]["seed"] == 0
    path.write_text(json.dumps({**record, "exit_code": 1}), encoding="utf-8")
    with pytest.raises(ValueError, match="did not finish"):
        front.read_files(tmp_path)


# ---------------------------------------------------------------- 2. the words before the figure


def test_2_the_front_page_has_at_most_250_words_before_the_figure():
    assert words_before_the_figure(README.read_text(encoding="utf-8")) <= 250


def test_2_the_count_passes_at_250_and_fails_at_251_on_a_built_page():
    assert words_before_the_figure(built_page(250)) == 250
    assert words_before_the_figure(built_page(251)) == 251
    assert (
        words_before_the_figure(built_page(250)) <= 250 < words_before_the_figure(built_page(251))
    )


def test_2_a_comment_is_not_counted_and_a_page_without_a_figure_is_refused():
    page = built_page(250).replace("# t\n", "# t\n<!-- front: x -->\n<!-- end front -->\n")
    assert words_before_the_figure(page) == 250
    with pytest.raises(AssertionError):
        words_before_the_figure("no figure at all")


# ---------------------------------------------------------------- 3. no figure outside markers


def test_3_the_front_page_holds_no_figure_outside_its_markers():
    assert figures_outside_markers(README.read_text(encoding="utf-8")) == []


def test_3_a_figure_typed_in_a_sentence_is_found_and_names_and_code_are_not():
    allowed = (
        "See Prediction 2 and the CC BY 4.0 licence, written in 2026 on 21 December 2026, "
        "[a page](docs/p2.md) and `uv run x --seed 0` and\n```bash\nuv sync 1.2\n```\n"
        "<!-- front: a -->\n12 and 3.4\n<!-- end front -->\n"
    )
    assert figures_outside_markers(allowed) == []
    for typed in ("It held in 88% of repeats.", "About 3 sections.", "Version 2 of it."):
        assert figures_outside_markers(allowed + typed), typed


# ---------------------------------------------------------------- 4. the figure


def test_4_the_figure_file_is_the_commands_output_byte_for_byte():
    files = real_files()
    assert FIGURE.read_bytes() == front.front_page_figure(files["verdicts"])


def test_4_the_command_writes_the_same_bytes_and_refuses_a_file_inside_results(tmp_path):
    files = real_files()
    out = tmp_path / "f.svg"
    assert cli.main(["front-page-figure", "--out", str(out)]) == 0
    assert out.read_bytes() == front.front_page_figure(files["verdicts"])
    inside = paths.RESULTS / "front-test-must-not-exist.svg"
    assert cli.main(["front-page-figure", "--out", str(inside)]) == 1
    assert not inside.exists()


def test_4_the_figure_draws_the_hand_given_ranges_and_bands_and_answers():
    values = front.figure_values(built_files()["verdicts"])
    open_, hairline = values["cases"]
    assert (open_["class"], open_["lower"], open_["ratio"]) == ("open", 1.5, 2.0)
    assert open_["upper"] == float("inf") and open_["why_none"] is None
    assert (hairline["lower"], hairline["upper"], hairline["ratio"]) == (0.9, 1.1, 1.0)
    assert values["bands"] == [1.1, 1.2, 1.3, 1.5]
    assert open_["shares"] == pytest.approx([0.1, 0.2, 0.7])
    assert (open_["answer"], hairline["answer"]) == (
        "real difference",
        "no difference that matters",
    )
    assert (values["repeats"], values["crops"]) == (2000, [10, 11])


def test_4_a_case_with_no_range_is_named_and_not_given_a_range():
    files = built_files()
    files["verdicts"]["verdicts"][0] = entry(
        "open", None, None, "cannot tell", no_range="total A is at or below zero: x", ratio=None
    )
    values = front.figure_values(files["verdicts"])
    assert values["cases"][0]["lower"] is None
    assert values["cases"][0]["why_none"] == (
        "the initial section's crops gave a total of zero or less"
    )
    figure = front.front_page_figure(files["verdicts"])
    assert b"no range from this draw" in figure
    assert b"total A" not in figure and b"at or below zero" not in figure
    # the words are those of the answer and of the readout
    for section in ("initial", "cycled"):
        files["verdicts"]["corrected_totals"][section] = corrected(0.0)
    files["verdicts"]["verdicts"][0]["first_repeat"]["answers"]["1.2"]["answer"] = "cannot tell"
    said = readout.no_range_words(files["verdicts"]["verdicts"][0], files["verdicts"])
    assert said in front.answer_block(files)
    assert b"initial section" in front.front_page_figure(files["verdicts"])
    assert b"no open crack" in front.front_page_figure(files["verdicts"])


def test_4_the_same_file_gives_the_same_bytes_with_no_date_and_under_200_kb():
    files = built_files()
    first = front.front_page_figure(files["verdicts"])
    assert first == front.front_page_figure(files["verdicts"])
    assert len(first) < 200_000
    assert b"<dc:date>" not in first and b"Matplotlib v" not in first
    files["verdicts"]["verdicts"][1] = entry("hairline", 0.5, 2.5, "cannot tell", ratio=1.1)
    assert front.front_page_figure(files["verdicts"]) != first  # the picture follows the numbers


def test_4_the_front_page_names_the_figure_file_and_the_file_is_in_the_repository():
    assert f"(docs/figures/{front.FIGURE_NAME})" in README.read_text(encoding="utf-8")
    assert FIGURE.stat().st_size < 200_000


# ---------------------------------------------------------------- 5. the cell table


def test_5_the_cell_table_on_the_page_is_printed_from_the_cited_constant():
    on_page = blocks_of(README.read_text(encoding="utf-8"))["cell table"]
    assert on_page == front.blocks(built_files())["cell table"]
    assert on_page.startswith(front.cell_table())


def test_5_the_constant_names_the_paper_and_a_place_for_every_figure():
    assert front.PAPER and "arXiv" in front.PAPER and "version" in front.PAPER
    for key, one in front.PAPER_CELLS.items():
        for rate in ("C/15", "C/3"):
            figure = one[rate]
            assert figure["ah"] and all(re.fullmatch(r"\d\.\d\d", a) for a in figure["ah"]), key
            assert figure["place"].strip(), (key, rate)
    printed = front.cell_table()
    for one in front.PAPER_CELLS.values():
        for rate in ("C/15", "C/3"):
            for ah in one[rate]["ah"]:
                assert ah in printed
    assert front.PAPER in front.cell_caption() and front.SUPPLEMENT in front.cell_caption()


def test_5_a_share_the_paper_gives_agrees_with_its_amp_hours_within_half_a_point():
    cells = front.PAPER_CELLS
    for rate in ("C/15", "C/3"):
        fresh = [float(a) for a in cells["fresh"][rate]["ah"]]
        mean = sum(fresh) / len(fresh)
        for key in ("cycled", "stored"):
            one = cells[key][rate]
            assert abs(float(one["ah"][0]) / mean * 100 - float(one["share"])) < 0.5, (key, rate)


def test_5_a_changed_figure_changes_the_printed_table(monkeypatch):
    before = front.cell_table()
    changed = {
        **front.PAPER_CELLS["stored"],
        "C/3": {**front.PAPER_CELLS["stored"]["C/3"], "ah": ("0.16",)},
    }
    monkeypatch.setitem(front.PAPER_CELLS, "stored", changed)
    assert front.cell_table() != before and "0.16" in front.cell_table()


# ---------------------------------------------------------------- 6. the links


def test_6_every_link_on_the_front_page_reaches_a_page_that_exists():
    text = README.read_text(encoding="utf-8")
    assert len(LINK.findall(text)) >= 10
    assert broken_links(text) == []


def test_6_a_link_to_a_page_that_does_not_exist_is_found(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "here.md").write_text("x", encoding="utf-8")
    text = "[a](docs/here.md#top) [b](docs/gone.md) [c](https://example.org/x) [d](#up)"
    assert broken_links(text, tmp_path) == ["docs/gone.md"]


def test_6_the_pages_the_front_page_lists_are_in_the_order_a_reader_should_meet_them():
    text = README.read_text(encoding="utf-8")
    listed = re.findall(r"^- \[`docs/([\w-]+)\.md`\]", text, re.M)
    # issue 81: the readout first, then the imaging request; the command list last
    assert listed[:2] == ["readout", "imaging-request"] and listed[-1] == "commands"
    assert len(set(listed)) == len(listed)


# ---------------------------------------------------------------- 7. nothing heavy


def test_7_the_front_page_code_runs_no_model_simulation_or_scoring_command():
    text = Path(front.__file__).read_text(encoding="utf-8")
    for name in ("torch", "pybamm", "train", "recorded(", "--record", "tifffile", "load_reader"):
        assert name not in text, name
    cli_text = Path(cli.__file__).read_text(encoding="utf-8")
    start = cli_text.index('args.command in ("front-page-text", "front-page-figure")')
    end = cli_text.index('args.command == "cell-timing"', start)
    assert "recorded(" not in cli_text[start:end]


def test_1c_the_step_of_the_pixel_grid_is_the_range_the_image_quality_page_gives():
    files = real_files()
    table = front.predictions_table(files)
    assert "each 1.41 to 1.44 times coarser than the one before" in table
    assert "One step is 1.41 to 1.44 times" in " ".join(
        (ROOT / "docs" / "image-quality.md").read_text(encoding="utf-8").split()
    )


def test_1_a_share_that_ends_in_a_half_is_rounded_up_from_the_count_as_the_table_command_does():
    files = built_files()
    pooled = files["prediction 1"]["scored"]["shares"][0]["pooled"]
    pooled["corrected"] = {"share_holding": 7604 / 8000, "holds": 7604, "repeats": 8000}
    pooled["uncorrected"] = {"share_holding": 7101 / 8000, "holds": 7101, "repeats": 8000}
    why = front.predictions(files)[0]["why"]
    assert "the uncorrected range held the truth in 88.8% of repeats (7101 of 8000)" in why
    assert "and the corrected range in 95.1% (7604 of 8000)" in why  # not 95.0%
    # the same count, in the sentence of a prediction that passed
    passed = built_files((True, False, False, False))
    passed["prediction 1"]["scored"]["shares"][0]["pooled"]["corrected"] = pooled["corrected"]
    assert (
        "the lowest corrected share was 95.1% at the share 0.0005"
        in (front.predictions(passed)[0]["why"])
    )


def test_1c_the_pages_sentence_on_the_stored_section_is_what_the_verdict_page_rows_say():
    """The 20% column is the second of the four; in-grain is real (B, the stored, higher) at 20
    and 80 crops each and cannot tell at 10 and 40; the other classes cannot tell at all four."""
    rows = [
        line.split(" | ")
        for line in (ROOT / "docs" / "verdict.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("| initial, stored |")
    ]
    rows = rows[:16]  # the first table of the page: verdicts from the first draw, four tolerances
    assert {r[2] for r in rows} == {"10, 10", "20, 20", "40, 40", "80, 80"}
    assert len(rows) == 16 and all(r[5] in ("cannot tell", "real (B higher)") for r in rows)
    said = {}
    for row in rows:
        said.setdefault(row[1], {})[row[2]] = row[6]  # class, crops -> the answer at 20%
    assert said["in-grain"] == {
        "10, 10": "cannot tell",
        "20, 20": "real (B higher)",
        "40, 40": "cannot tell",
        "80, 80": "real (B higher)",
    }
    for cls in ("hairline", "open", "all classes"):
        assert set(said[cls].values()) == {"cannot tell"}, cls


def test_1c_the_opening_names_the_sections_as_the_answer_does_and_the_page_claims_no_more():
    text = " ".join(README.read_text(encoding="utf-8").split())
    assert "three sections (initial, cycled, stored)" in text and "(fresh, cycled" not in text
    assert "They can test the arithmetic of Prediction 1, not the reading of real" in text
    assert "They prove the arithmetic" not in text
    # what `front-page-text` and `front-page-figure` make from the results files
    run = text[text.index("### Third level") :]
    assert (
        "make the answer, the figure's caption, the prediction table, the times and the figure "
        "of this page. The cell table is made from figures cited from the paper, not from "
        "results files."
    ) in run
    assert set(front.BLOCK_NAMES) == {
        "answer",
        "figure caption",
        "cell table",
        "four predictions",
        *front.TIME_BLOCKS,
    }
