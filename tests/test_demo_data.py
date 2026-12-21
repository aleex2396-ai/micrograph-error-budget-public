"""The data file of the demo page: `errorbudget demo-data` and `docs/demo/data.json`.

1. The committed file equals the command's output on the real results files, byte for byte (the
   script beside it too); where a results file is not there the test is skipped, with the reason,
   and a run that reports a skip has not checked the file. The comparison is tried on built text so
   that it can fail.
2. On a built set of results files the command gives exactly the hand-made values (written out
   below, not made by the code under test), and nothing of the stored section is used: its
   readings, its budget and its verdicts leave no trace and a request that names it is refused.
3. Every figure of the file equals the figure of the page that already shows it (the pages are
   read; no results file is needed).

No test here runs a model, a simulation or a scoring command; nothing is written into the real
results folder.
"""

import json
import re
from pathlib import Path

import pytest

from errorbudget import cli, demo_data, paths
from errorbudget.measure import DEFAULT_LENGTH
from errorbudget.record import output_hash

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs" / "demo"
BLOCK = re.compile(r"<!-- table: (.+?) -->\n(.*?)\n<!-- end table -->", re.S)
REAL_FILES = (
    demo_data.PIXEL_FILE,
    demo_data.VERDICTS_FILE,
    *demo_data.BUDGET_FILES.values(),
)


# ---------------------------------------------------------------- built results files


def finished(result: dict, commit: str = "abc") -> dict:
    return {
        "commit": commit,
        "exit_code": 0,
        "output_sha256": output_hash(result),
        "result": result,
    }


def totals(count, length, area) -> dict:
    return {"count": count, "length_nm": length, "area_nm2": area}


def section(full: dict, at_32: dict, at_64: dict) -> dict:
    return {
        "full_sharpness": {c: totals(*v) for c, v in full.items()},
        "coarsened": {
            "average": {
                "32": {c: totals(*v) for c, v in at_32.items()},
                "64": {c: totals(*v) for c, v in at_64.items()},
            }
        },
    }


def built_pixel() -> dict:
    """Two sections that are read at 32 and 64 nm. The stored section is left out of the file
    entirely (the command must not need it)."""
    initial = section(
        {"in_grain": (10, 100, 1000), "hairline": (20, 200, 2000), "open": (4, 40, 0)},
        {"in_grain": (8, 80, 1000), "hairline": (20, 100, 1400), "open": (4, 20, 7)},
        {"in_grain": (5, 30, 500), "hairline": (25, 200, 1000), "open": (0, 40, 3)},
    )
    cycled = section(
        {"in_grain": (30, 300, 3000), "hairline": (20, 200, 2000), "open": (0, 0, 0)},
        {"in_grain": (22, 220, 3000), "hairline": (20, 100, 3600), "open": (2, 0, 0)},
        {"in_grain": (29, 150, 4000), "hairline": (27, 200, 1000), "open": (0, 0, 0)},
    )
    return {
        "seed": 0,
        "pixel_nm": [32.0, 64.0],
        "sections": {"initial": initial, "cycled": cycled},
    }


# By hand, the sections added first and then the ratio made on the sum (never the mean of the
# ratios). Full sharpness, summed: in_grain 40, 400, 4000; hairline 40, 400, 4000; open 4, 40, 0.
HAND_PIXEL = [
    # size, crack, measure, ratio as a page writes it, holds
    ("32", "in-grain", "count", "0.75", True),  # 30 / 40, on the edge of the band
    ("32", "in-grain", "length", "0.75", True),  # 300 / 400
    ("32", "in-grain", "area", "1.00", True),  # 4000 / 4000
    ("32", "hairline", "count", "1.00", True),  # 40 / 40
    ("32", "hairline", "length", "0.50", False),  # 200 / 400
    ("32", "hairline", "area", "1.25", True),  # 5000 / 4000, on the other edge
    ("32", "open", "count", "1.50", False),  # 6 / 4
    ("32", "open", "length", "0.50", False),  # 20 / 40
    ("32", "open", "area", "n/a", False),  # a zero total at full sharpness: no ratio
    ("64", "in-grain", "count", "0.85", True),  # 34 / 40 (the mean of the ratios would be 0.73)
    ("64", "in-grain", "length", "0.45", False),  # 180 / 400
    ("64", "in-grain", "area", "1.13", True),  # 4500 / 4000 = 1.125, half away from zero
    ("64", "hairline", "count", "1.30", False),  # 52 / 40
    ("64", "hairline", "length", "1.00", True),  # 400 / 400
    ("64", "hairline", "area", "0.50", False),  # 2000 / 4000
    ("64", "open", "count", "0.00", False),  # 0 / 4
    ("64", "open", "length", "1.00", True),  # 40 / 40
    ("64", "open", "area", "n/a", False),
]

TOLERANCES = [1.1, 1.2, 1.3, 1.5]
CROPS = {"10": [10, 11], "20": [20, 20], "40": [40, 40], "80": [80, 80]}
CLASSES = ("in_grain", "hairline", "open", "any")
PAGE_CLASSES = {
    "in_grain": "in-grain",
    "hairline": "hairline",
    "open": "open",
    "any": "all classes",
}


def number(crops: str, klass: str, tolerance: int) -> int:
    """A tenth of a percent, different for every crops, class and tolerance of the pair."""
    return list(CROPS).index(crops) * 16 + CLASSES.index(klass) * 4 + tolerance


def built_shares(n: int, other: int = 0) -> dict:
    """Shares in thousandths that add to one: `n` real, 5 no matter, the rest cannot tell."""
    return {
        "real difference": (n + other) / 1000,
        "no difference that matters": 0.005,
        "cannot tell": (995 - n - other) / 1000,
    }


def built_verdicts() -> dict:
    verdicts = []
    for pair, offset in (
        (("initial", "cycled"), 0),
        (("initial", "stored"), 300),
        (("cycled", "stored"), 500),
    ):
        for crops, each in CROPS.items():
            for klass in CLASSES:
                shares = {}
                for i, t in enumerate(TOLERANCES):
                    shares[format(t, "g")] = built_shares(number(crops, klass, i), offset)
                verdicts.append(
                    {
                        "sections": list(pair),
                        "class": klass,
                        "crops": each,
                        "over_repeats": {"repeats": 7, "no_range": 0, "shares": shares},
                    }
                )
    return {
        "k": 0.0,
        "method": "log-t",
        "repeats": 7,
        "seed": 1,
        "tolerances": TOLERANCES,
        "verdicts": verdicts,
    }


def budget_table(count, length, area) -> str:
    def block(name, cells):
        return (
            f"### {name}\n\n8 blocks, 3 seeds (0, 1, 2). A sentence.\n\n"
            "| Line | in_grain | hairline | open |\n| --- | --- | --- | --- |\n"
            f"| area imaged (random) | {' | '.join(cells)} |\n"
            "| segmentation, between seeds (random) | 1.0% | 2.0% | 3.0% |\n"
            "| combined random lines | 9.9% | 9.9% | 9.9% |\n"
        )

    return "\n".join([block("Count", count), block("Length", length), block("Area", area)])


BUDGETS = {
    "initial": (
        5,
        [("10.5%", "18.2%", "25.4%"), ("11.4%", "9.0%", "31.9%"), ("11.7%", "8.6%", "34.4%")],
    ),
    "cycled": (
        3,
        [("6.8%", "11.8%", "16.6%"), ("8.7%", "14.4%", "17.7%"), ("9.8%", "14.9%", "18.3%")],
    ),
}


def built_budget(name: str) -> dict:
    blocks, rows = BUDGETS[name]
    return {
        "section": name,
        "length": DEFAULT_LENGTH,
        "blocks": blocks,
        "table": budget_table(*rows),
    }


def lay_files(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    files = {
        demo_data.PIXEL_FILE: finished(built_pixel(), "c1"),
        demo_data.VERDICTS_FILE: finished(built_verdicts(), "c2"),
        "budget-initial.json": finished(built_budget("initial"), "c3"),
        "budget-cycled.json": finished(built_budget("cycled"), "c4"),
    }
    for name, record in files.items():
        (folder / name).write_text(json.dumps(record), encoding="utf-8")
    return folder


@pytest.fixture
def folder(tmp_path) -> Path:
    return lay_files(tmp_path / "results")


def hand_labels_rows() -> list[dict]:
    rows = []
    for crops, each in CROPS.items():
        for klass in CLASSES:
            for i, name in enumerate(("10%", "20%", "30%", "50%")):
                n = number(crops, klass, i)
                rows.append(
                    {
                        "crops": crops,
                        "crops_each": f"{each[0]}, {each[1]}",
                        "class": PAGE_CLASSES[klass],
                        "tolerance": name,
                        "shares": [f"{n / 10:.1f}%", "0.5%", f"{(995 - n) / 10:.1f}%"],
                    }
                )
    return rows


def hand_area_rows() -> list[dict]:
    rows = []
    for name in ("initial", "cycled"):
        for measure, cells in zip(("count", "length", "area"), BUDGETS[name][1], strict=True):
            for crack, share in zip(("in-grain", "hairline", "open"), cells, strict=True):
                rows.append(
                    {
                        "section": name,
                        "measure": measure,
                        "crack": crack,
                        "line": "area imaged (random)",
                        "share": share,
                    }
                )
    return rows


# ---------------------------------------------------------------- 1. the file equals the output


def real_made() -> dict:
    missing = [n for n in REAL_FILES if not (paths.RESULTS / n).is_file()]
    if missing:
        pytest.skip(f"a results file is not here: {', '.join(missing)}")
    return demo_data.build()


def differs(made: dict, json_text: str, script_text: str) -> list[str]:
    """What of the committed pair is not the command's output."""
    out = []
    if json_text != demo_data.render(made):
        out.append("data.json")
    if script_text != demo_data.render_script(made):
        out.append("data.js")
    return out


def test_1_the_committed_file_is_the_commands_output_byte_for_byte():
    made = real_made()
    json_text = (DEMO / "data.json").read_bytes().decode("utf-8")
    script_text = (DEMO / "data.js").read_bytes().decode("utf-8")
    assert differs(made, json_text, script_text) == []


def test_1_one_changed_figure_in_either_file_fails_the_comparison(folder):
    made = demo_data.build(folder)
    json_text, script_text = demo_data.render(made), demo_data.render_script(made)
    assert differs(made, json_text, script_text) == []
    i = json_text.index('"0.75"')
    changed = json_text[:i] + '"0.76"' + json_text[i + 6 :]
    assert differs(made, changed, script_text) == ["data.json"]
    j = script_text.index('"0.75"')
    assert differs(made, json_text, script_text[:j] + '"0.76"' + script_text[j + 6 :]) == [
        "data.js"
    ]
    assert differs(made, json_text[:-1], script_text) == ["data.json"]  # the final newline


def test_1_the_script_is_the_same_table_assigned_to_one_name(folder):
    made = demo_data.build(folder)
    script = demo_data.render_script(made)
    assert script.startswith("window.DEMO_DATA = {")
    assert script.endswith("};\n")
    assert json.loads(script[len("window.DEMO_DATA = ") : -2]) == made


def test_1_the_committed_file_is_under_200_kb_and_is_json():
    for name in ("data.json", "data.js"):
        assert 0 < (DEMO / name).stat().st_size < 200 * 1024
    assert json.loads((DEMO / "data.json").read_text(encoding="utf-8"))["pixel"]["rows"]


def test_1_the_command_writes_the_file_and_the_script_and_refuses_the_results_folder(
    folder, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(paths, "RESULTS", folder)
    out = tmp_path / "page" / "data.json"
    assert cli.main(["demo-data", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == demo_data.render(demo_data.build(folder))
    assert out.with_suffix(".js").read_text(encoding="utf-8") == demo_data.render_script(
        demo_data.build(folder)
    )
    assert "wrote" in capsys.readouterr().out
    before = sorted(p.name for p in folder.iterdir())
    for inside in (folder / "data.json", folder / "x" / "data.json"):
        assert cli.main(["demo-data", "--out", str(inside)]) == 1
    assert sorted(p.name for p in folder.iterdir()) == before
    assert "inside the results folder" in capsys.readouterr().err


# ---------------------------------------------------------------- 2. built files, hand values


def test_2_on_built_files_the_pixel_rows_are_the_hand_made_values(folder):
    pixel = demo_data.build(folder)["pixel"]
    assert pixel["sizes"] == ["32", "64"]
    assert pixel["band"] == "0.75 to 1.25"
    assert pixel["cracks"] == ["in-grain", "hairline", "open"]
    assert pixel["measures"] == ["count", "length", "area"]
    assert [
        (r["pixel_nm"], r["crack"], r["measure"], r["ratio"], r["holds"]) for r in pixel["rows"]
    ] == HAND_PIXEL


def test_2_on_built_files_the_label_rows_are_the_hand_made_values(folder):
    labels = demo_data.build(folder)["labels"]
    assert labels["rows"] == hand_labels_rows()
    assert labels["crops"] == ["10", "20", "40", "80"]
    assert labels["classes"] == ["in-grain", "hairline", "open", "all classes"]
    assert labels["tolerances"] == ["10%", "20%", "30%", "50%"]
    assert labels["answers"] == ["real difference", "no difference that matters", "cannot tell"]
    assert labels["repeats"] == "7"


def test_2_on_built_files_the_area_rows_and_blocks_are_the_hand_made_values(folder):
    area = demo_data.build(folder)["area"]
    assert area["rows"] == hand_area_rows()
    assert area["blocks"] == {"initial": "5 blocks", "cycled": "3 blocks"}
    assert area["sections"] == ["initial", "cycled"]
    assert area["measures"] == ["count", "length", "area"]
    assert area["cracks"] == ["in-grain", "hairline", "open"]
    assert area["line"] == "area imaged (random)"


def test_2_a_budget_of_one_block_is_written_in_the_singular(folder):
    path = folder / "budget-initial.json"
    record = finished({**built_budget("initial"), "blocks": 1})
    path.write_text(json.dumps(record), encoding="utf-8")
    assert demo_data.build(folder)["area"]["blocks"]["initial"] == "1 block"


def test_2_the_stored_section_is_never_read_and_leaves_no_trace(folder, monkeypatch):
    plain = demo_data.build(folder)
    opened = []
    real = demo_data._read
    monkeypatch.setattr(demo_data, "_read", lambda f, name: opened.append(name) or real(f, name))
    # a poisoned stored budget and a stored reading with nothing in it would be seen if opened
    (folder / "budget-stored.json").write_text("not json at all", encoding="utf-8")
    again = demo_data.build(folder)
    assert again == plain
    assert opened == [
        demo_data.PIXEL_FILE,
        demo_data.VERDICTS_FILE,
        "budget-initial.json",
        "budget-cycled.json",
    ]
    assert "stored" not in json.dumps({k: again[k] for k in ("pixel", "labels", "area")})
    # the stored section's verdicts are in the built file with other numbers, and none is taken
    stored = [v for v in built_verdicts()["verdicts"] if "stored" in v["sections"]]
    assert stored and len(again["labels"]["rows"]) == 64


def test_2_a_stored_reading_in_the_pixel_file_changes_nothing(folder):
    plain = demo_data.build(folder)
    pixel = built_pixel()
    pixel["sections"]["stored"] = {"full_sharpness": None, "coarsened": None}
    (folder / demo_data.PIXEL_FILE).write_text(json.dumps(finished(pixel, "c1")), encoding="utf-8")
    again = demo_data.build(folder)
    # the record of the file is another, so its hash is; what the page shows is not
    assert {k: v for k, v in again.items() if k != "sources"} == {
        k: v for k, v in plain.items() if k != "sources"
    }


def test_2_a_page_that_would_carry_the_stored_section_is_refused(folder, monkeypatch):
    real = demo_data.pixel_part
    monkeypatch.setattr(demo_data, "pixel_part", lambda r: {**real(r), "note": "stored"})
    with pytest.raises(ValueError, match="stored section is kept aside"):
        demo_data.build(folder)


def test_2_a_file_that_is_missing_unfinished_or_changed_is_refused(folder):
    (folder / "budget-cycled.json").unlink()
    with pytest.raises(FileNotFoundError, match="budget-cycled.json"):
        demo_data.build(folder)
    lay_files(folder)
    path = folder / demo_data.PIXEL_FILE
    record = json.loads(path.read_text(encoding="utf-8"))
    for bad, words in (
        ({**record, "exit_code": 1}, "did not finish"),
        ({**record, "result": {**record["result"], "seed": 5}}, "hash"),
    ):
        path.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError, match=words):
            demo_data.build(folder)
    lay_files(folder)
    verdicts = built_verdicts()
    verdicts["k"] = 1.0
    (folder / demo_data.VERDICTS_FILE).write_text(json.dumps(finished(verdicts)), encoding="utf-8")
    with pytest.raises(ValueError, match="k 0"):
        demo_data.build(folder)
    lay_files(folder)
    record = finished(built_budget("initial"))
    record["output_sha256"] = "0" * 64
    (folder / "budget-initial.json").write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        demo_data.build(folder)


def test_2_a_budget_of_another_section_or_length_or_with_no_area_line_is_refused(folder):
    for change in ({"section": "cycled"}, {"length": "2026-12-20"}):
        record = finished({**built_budget("initial"), **change})
        (folder / "budget-initial.json").write_text(json.dumps(record), encoding="utf-8")
        with pytest.raises(ValueError):
            demo_data.build(folder)
    text = built_budget("initial")["table"].replace("area imaged", "something else")
    record = finished({**built_budget("initial"), "table": text})
    (folder / "budget-initial.json").write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="no line"):
        demo_data.build(folder)


def test_2_the_pixel_rows_are_made_from_sums_and_not_from_the_mean_of_the_ratios(folder):
    # initial alone at 64 nm: in-grain count 5 / 10 = 0.50; cycled alone 29 / 30 = 0.97; their
    # mean 0.73 would not hold, the ratio of the sums 0.85 does
    row = next(
        r
        for r in demo_data.build(folder)["pixel"]["rows"]
        if (r["pixel_nm"], r["crack"], r["measure"]) == ("64", "in-grain", "count")
    )
    assert (row["ratio"], row["holds"]) == ("0.85", True)


# ---------------------------------------------------------------- 3. the figures are the pages'


def block(page: str, name: str) -> str:
    text = (ROOT / "docs" / page).read_text(encoding="utf-8")
    found = [t for n, t in BLOCK.findall(text) if n == name]
    assert len(found) == 1, f"{name!r} is on {page} {len(found)} times"
    return found[0]


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads((DEMO / "data.json").read_text(encoding="utf-8"))


def test_3_every_share_of_the_labels_is_the_share_of_the_verdict_page(committed):
    page = block("verdict.md", "verdicts between sections, over the repeats")
    lines = [row for row in page.splitlines() if row.startswith("| initial, cycled |")]
    assert len(lines) == 16
    on_page = {}
    for line in lines:
        cells = [c.strip() for c in line.strip("|").split("|")]
        crops = cells[2].split(", ")[0]
        for name, cell in zip(("10%", "20%", "30%", "50%"), cells[3:], strict=True):
            on_page[(crops, cells[1], name)] = cell.split(" / ")
    in_file = {
        (r["crops"], r["class"], r["tolerance"]): r["shares"] for r in committed["labels"]["rows"]
    }
    assert in_file == on_page
    assert len(in_file) == 64


def test_3_every_area_line_is_the_line_of_the_budget_page(committed):
    for section in ("initial", "cycled"):
        page = block("error-budget.md", f"budget, {section}")
        on_page = [{"section": section, **cell} for cell in demo_data.area_cells(page)]
        in_file = [r for r in committed["area"]["rows"] if r["section"] == section]
        assert in_file == on_page
        assert committed["area"]["blocks"][section] in page


def hand_limit(holds: list[bool], sizes: list[str]) -> str:
    """The rule of the limits, written out here: the last size before the first one that does not
    hold, looked for from the finest; "below" if the first does not hold, "at least" if all hold."""
    if not holds[0]:
        return f"below {sizes[0]}"
    for i, ok in enumerate(holds):
        if not ok:
            return sizes[i - 1]
    return f"at least {sizes[-1]}"


def test_3_the_limits_the_rows_give_are_the_limits_of_the_imaging_page(committed):
    head, _, *rows = block("image-quality.md", "limits, initial and cycled").splitlines()
    names = [c.strip() for c in head.strip("|").split("|")][1:]
    pixel_row = next(r for r in rows if r.startswith("| Pixel size (nm) |"))
    on_page = dict(
        zip(names, [c.strip() for c in pixel_row.strip("|").split("|")][1:], strict=True)
    )
    pixel = committed["pixel"]
    assert len(on_page) == 9
    for name, limit in on_page.items():
        crack, measure = name.rsplit(" ", 1)
        holds = [
            next(
                r["holds"]
                for r in pixel["rows"]
                if (r["pixel_nm"], r["crack"], r["measure"]) == (size, crack, measure)
            )
            for size in pixel["sizes"]
        ]
        assert hand_limit(holds, pixel["sizes"]) == limit, name
