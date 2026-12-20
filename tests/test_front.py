"""The front page (`README.md`): its blocks, its figure, its word count and its links.

Every block between markers is compared, byte for byte, with `errorbudget front-page-text` on the
real results files, and the figure file with `front-page-figure`'s output; where a results file is
not there those tests are skipped, with the reason, and a run that reports a skip has not checked
the page. The rules about the page (words before the figure, no figure outside markers, every link
reaches a page) are tried on built text as well as on the real page, so that each can fail. No test
here runs a model, a simulation or a scoring command; the real results are only read.
"""

import re
from pathlib import Path

import pytest

from errorbudget import cli, front, paths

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


def entry(cls, lower, upper, answer, higher=None, no_range=None, ratio=1.0, shares=None):
    shares = shares or {"real difference": 0.1, "no difference that matters": 0.2}
    shares = {**shares, "cannot tell": 1 - sum(shares.values())}
    return {
        "sections": ["initial", "cycled"],
        "class": cls,
        "level": "scored",
        "crops": [10, 11],
        "first_repeat": {
            "ratio": ratio,
            "lower": lower,
            "upper": upper,
            "no_range": no_range,
            "answers": {"1.2": {"answer": answer, "higher": higher}},
        },
        "over_repeats": {"repeats": 2000, "shares": {"1.2": shares}},
    }


def built_files(met=(False, False, False, False)):
    p2_types = {k: {} for k in ("in_grain", "hairline", "open")}
    return {
        "coarsen": {
            "score": {
                "scored_by": "average",
                "types_passing": 1 if met[1] else 0,
                "prediction_met": met[1],
                "average": {"types": p2_types},
            }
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
            "verdicts": [
                entry("open", 1.5, "unbounded", "real difference", "B", ratio=2.0),
                entry("hairline", 0.9, 1.1, "no difference that matters", ratio=1.0),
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
        return front.read_files()
    except FileNotFoundError as missing:
        pytest.skip(f"a results file is not here: {missing}")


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
    assert values["cases"][0]["why_none"] == "total A is at or below zero"
    assert b"no range from this draw" in front.front_page_figure(files["verdicts"])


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
