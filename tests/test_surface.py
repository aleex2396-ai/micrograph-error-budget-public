"""Known answers for the crack surface: stereology from crack length, and its command.

No image, no label, no trained weight and no graphics card: every picture here is built from lines,
and every results file is built by hand under pytest's temporary folder. Three kinds of test:

- the formula S_V = (4/pi) L_A checked on shapes whose surface is known (a stack of parallel planes
  cut at random orientations; spheres cut by a plane), and on a built picture put through
  `measure.measure`;
- the two faces and the two bounds of `exposed`;
- the command, on built files, against a hand-made table; and the page beside the real files, which
  is skipped, with the reason, where a results file is not there.
"""

import json
import math
import re
from pathlib import Path

import numpy as np
import pytest

from errorbudget import cli, paths, record, surface
from errorbudget.measure import measure

# ---------------------------------------------------------------- the formula on known shapes


def sphere_normals(count: int, rng: np.random.Generator) -> np.ndarray:
    """Unit vectors uniform on the sphere: normalised Gaussian triples."""
    found = rng.standard_normal((count, 3))
    return found / np.linalg.norm(found, axis=1, keepdims=True)


def angle_normals(count: int, rng: np.random.Generator) -> np.ndarray:
    """Unit vectors whose polar angle is uniform in angle (not on the sphere): the wrong draw, which
    crowds the vectors near the pole."""
    polar = rng.uniform(0, math.pi, count)
    around = rng.uniform(0, 2 * math.pi, count)
    return np.stack(
        [np.sin(polar) * np.cos(around), np.sin(polar) * np.sin(around), np.cos(polar)], axis=1
    )


def stack_trace_length_per_area(normals: np.ndarray, d: float, rng) -> float:
    """Mean trace length per unit area, in a disc of radius 20 d, of planes z = k d cut by
    one plane for each row of `normals` (its normal) at a random height.

    The geometry is done exactly: where the cutting plane has the unit normal n, the height z of a
    point on it changes by sin(theta) per unit step along the cutting plane (cos(theta) = n_z), so
    the traces are straight lines a distance d / sin(theta) apart, each cutting the disc in a chord.
    """
    radius = 20 * d
    sine = np.sqrt(np.maximum(1 - normals[:, 2] ** 2, 0))
    offset = rng.uniform(
        0, d, len(normals)
    )  # height of the disc's centre above a plane of the stack
    total = np.zeros(len(normals))
    for i, (s, z0) in enumerate(zip(sine, offset, strict=True)):
        if s < 1e-9:
            continue  # the cutting plane lies along the stack: no trace (and a zero-length sliver)
        spacing = d / s
        first = math.ceil((-radius - z0 / s) / spacing)
        last = math.floor((radius - z0 / s) / spacing)
        steps = np.arange(first, last + 1)
        perpendicular = steps * spacing + z0 / s  # in-plane distance of each line from the centre
        total[i] = 2 * np.sqrt(np.maximum(radius**2 - perpendicular**2, 0)).sum()
    return float(total.mean() / (math.pi * radius**2))


def test_parallel_planes_cut_at_random_orientations_give_back_one_over_their_spacing():
    d = 3.0
    rng = np.random.default_rng(20261220)
    trace = stack_trace_length_per_area(sphere_normals(10_000, rng), d, rng)
    assert surface.surface_per_volume(trace) == pytest.approx(1 / d, rel=0.01)


def test_the_wrong_draw_of_orientations_is_not_within_one_per_cent():
    # the check that test 1 can fail: orientations uniform in angle, not on the sphere
    d = 3.0
    rng = np.random.default_rng(20261220)
    trace = stack_trace_length_per_area(angle_normals(10_000, rng), d, rng)
    assert abs(surface.surface_per_volume(trace) * d - 1) > 0.05


def test_spheres_cut_at_random_give_four_pi_r_squared_times_their_number_per_volume():
    r, number_per_volume = 2.0, 0.003
    rng = np.random.default_rng(7)
    area = 1.0e7  # a sheet of the cutting plane, so that some 120,000 spheres are cut
    # centres within r of the plane are cut; their number in the slab is Poisson
    count = rng.poisson(number_per_volume * 2 * r * area)
    height = rng.uniform(-r, r, count)  # distance of each centre from the plane
    perimeter = 2 * math.pi * np.sqrt(r**2 - height**2)  # of the circle each sphere leaves
    trace = perimeter.sum() / area
    assert count > 100_000
    assert surface.surface_per_volume(trace) == pytest.approx(
        4 * math.pi * r**2 * number_per_volume, rel=0.02
    )


# ---------------------------------------------------------------- the formula on a built picture


def lines_picture() -> tuple[np.ndarray, float]:
    """Ten one-pixel lines in a 1,024 by 1,024 picture, none touching another: four along a pixel
    row, four along a pixel column and two at 45 degrees, each of 400 pixels (399 steps). Returns
    the picture and the length they were drawn with, in pixel widths: a step along a row or a column
    is 1 and a diagonal step is the square root of two."""
    picture = np.zeros((1024, 1024), dtype=bool)
    for k in range(4):
        picture[60 + 120 * k, 50:450] = True  # along a row
        picture[50:450, 550 + 100 * k] = True  # along a column
    for k in range(2):
        for step in range(400):
            picture[520 + step, 60 + 500 * k + step] = True  # at 45 degrees
    return picture, 8 * 399 + 2 * 399 * math.sqrt(2)


def test_a_built_picture_of_straight_lines_goes_through_the_measure_to_the_hand_worked_value():
    picture, drawn = lines_picture()
    pixel_nm = 20.0
    area_um2 = (1024 * pixel_nm / 1000) ** 2
    hand = surface.surface_per_volume(drawn * pixel_nm / 1000 / area_um2)
    read = surface.length_per_area(measure(picture).length * pixel_nm, 1, pixel_nm)
    got = surface.surface_per_volume(read)
    # the measure reads a line along a row, a column or a diagonal 5.2% short, none more
    assert got <= hand
    assert got == pytest.approx(hand, rel=0.055)


# ---------------------------------------------------------------- the two faces and the two bounds

LENGTHS = {"in_grain": 0.03, "hairline": 0.05, "open": 0.011}


def test_the_upper_bound_counts_every_class_and_the_lower_one_the_open_cracks_only_each_two_faces():
    got = surface.bounds(LENGTHS)
    four_over_pi = 4 / math.pi
    assert got["upper"] == pytest.approx(2 * four_over_pi * (0.03 + 0.05 + 0.011), rel=1e-12)
    assert got["lower"] == pytest.approx(2 * four_over_pi * 0.011, rel=1e-12)
    assert got["lower"] < got["upper"]


def test_a_crack_has_two_faces_and_the_faces_are_an_argument():
    assert surface.exposed(0.05, 2) == pytest.approx(2 * surface.surface_per_volume(0.05))
    assert surface.exposed(0.05, 1) == pytest.approx(surface.surface_per_volume(0.05))
    assert surface.FACES == 2
    with pytest.raises(ValueError, match="faces"):
        surface.exposed(0.05, 0)


def test_a_class_that_is_not_one_of_the_three_is_refused_and_so_is_a_missing_one():
    with pytest.raises(ValueError, match="in_grain"):
        surface.bounds({"hairline": 0.1, "open": 0.1})
    with pytest.raises(ValueError, match="any"):
        surface.bounds({**LENGTHS, "any": 0.2})


@pytest.mark.parametrize("bad", [-0.1, float("nan"), float("inf"), True, "0.1"])
def test_a_length_per_area_that_is_not_a_finite_number_of_zero_or_more_is_refused(bad):
    with pytest.raises(ValueError, match="length per area"):
        surface.surface_per_volume(bad)


def test_per_volume_of_solid_divides_by_the_share_and_a_share_outside_zero_to_one_is_refused():
    assert surface.per_solid(0.3, 0.6) == pytest.approx(0.5)
    for bad in (0.0, -0.1, 1.2, float("nan")):
        with pytest.raises(ValueError, match="share"):
            surface.per_solid(0.3, bad)


def test_the_length_per_area_is_in_micrometres_per_square_micrometre():
    # 2 tiles of 1,024 pixels at 20 nm: each 20.48 micrometres a side, 419.4304 square micrometres
    area = 2 * 20.48**2
    assert surface.length_per_area(83_886.08, 2, 20.0) == pytest.approx(83.88608 / area, rel=1e-12)
    assert surface.length_per_area(83_886.08, 2, 20.0) == pytest.approx(0.1, rel=1e-6)
    for bad in ((10.0, 0, 20.0), (10.0, 2, 0.0), (-1.0, 2, 20.0)):
        with pytest.raises(ValueError):
            surface.length_per_area(*bad)


# ---------------------------------------------------------------- the command, on built files
# Each section has 2 tiles of 1,024 pixels at 20 nm: 838.8608 square micrometres, so a length of
# L nanometres is L / 1000 / 838.8608 micrometres per square micrometre.

SQUARE = 838.8608  # 2 tiles, in square micrometres
SIZE_NM = 20.0


def nm(per_area: float) -> float:
    """The length, in nanometres, that makes `per_area` micrometres per square micrometre here."""
    return per_area * SQUARE * 1000


MODEL = {  # in_grain, hairline, open: micrometres per square micrometre
    "initial": (0.02, 0.03, 0.01),
    "cycled": (0.06, 0.04, 0.02),
    "stored": (0.01, 0.01, 0.005),
}
LABELS = {"initial": (0.025, 0.035, 0.005), "cycled": (0.05, 0.05, 0.03)}
SOLID = {"initial": 0.7, "cycled": 0.65, "stored": 0.6}


def sharp(values) -> dict:
    return {
        name: {"count": 1, "length_nm": nm(v), "area_nm2": 1.0}
        for name, v in zip(("in_grain", "hairline", "open"), values, strict=True)
    }


def stamp(result: dict, command: str) -> dict:
    """A results file as the recorder writes it."""
    return {
        "commit": "0" * 40,
        "uncommitted_changes": False,
        "command": command,
        "start": "2026-12-19T00:00:00+00:00",
        "set_aside": None,
        "end": "2026-12-19T00:01:00+00:00",
        "exit_code": 0,
        "output_sha256": record.output_hash(result),
        "result": result,
    }


def lay(folder: Path, length=None, command_extra="", labels_length=None) -> None:
    """The four results files the command reads, with the three sections' totals above."""
    reading = {
        "seed": 0,
        "sections": {
            s: {
                "model": {"file": f"{s}-seed0.pt", "sha256": "ab"},
                "nm_per_px": SIZE_NM,
                "tiles_used": 2,
                "full_sharpness": sharp(v),
                "coarsened": {},
            }
            for s, v in MODEL.items()
        },
    }
    if length is not None:
        reading["length"] = length
    (folder / "coarsen-read.json").write_text(
        json.dumps(
            stamp(reading, "errorbudget coarsen-read initial cycled stored" + command_extra)
        ),
        encoding="utf-8",
    )
    for s, v in LABELS.items():
        found = {
            "section": s,
            "nm_per_px": SIZE_NM,
            "tiles_used": 2,
            "full_sharpness": {**sharp(v), "any": {"count": 1, "length_nm": 1.0, "area_nm2": 1.0}},
            "classes": {},
        }
        if labels_length is not None:
            found["length"] = labels_length
        (folder / f"coarsen-{s}.json").write_text(
            json.dumps(stamp(found, f"errorbudget coarsen {s}")), encoding="utf-8"
        )
    checks = {
        "evenness": {
            s: {"top_labelled": {"share_of_coating": 0.9, "solid": share}}
            for s, share in SOLID.items()
        }
    }
    (folder / "data-checks.json").write_text(json.dumps(checks), encoding="utf-8")


HEAD = (
    "| Section | Lengths from | Tiles read | Area read (square micrometres) | Solid share | "
    "Crack length per area, all classes / open cracks only (micrometres per square micrometre) | "
    "Exposed surface per volume of coating, upper / lower bound "
    "(square micrometres per cubic micrometre) | "
    "Exposed surface per volume of solid, upper / lower bound "
    "(square micrometres per cubic micrometre) |"
)
RULE = "| --- | --- | --- | --- | --- | --- | --- | --- |"


def cell(value: float) -> str:
    return f"{value:.4f}"


def expected_row(section: str, source: str, values, share: float) -> str:
    """One row of the table, worked by hand: S_V = 4/pi L; exposed = 2 S_V; per solid = / share."""
    upper_length, lower_length = sum(values), values[2]
    k = 8 / math.pi
    upper, lower = k * upper_length, k * lower_length
    return (
        f"| {section} | {source} | 2 | 838.86 | {share * 100:.1f}% | "
        f"{cell(upper_length)} / {cell(lower_length)} | "
        f"{cell(upper)} / {cell(lower)} | {cell(upper / share)} / {cell(lower / share)} |"
    )


def expected_table() -> str:
    rows = []
    for s in ("initial", "cycled", "stored"):
        rows.append(expected_row(s, "the model's reading", MODEL[s], SOLID[s]))
        if s in LABELS:
            rows.append(expected_row(s, "the published labels", LABELS[s], SOLID[s]))
        else:
            rows.append(f"| {s} | the published labels | not read | not read | not read | "
                        "not read | not read | not read |")  # fmt: skip
    return "\n".join([HEAD, RULE, *rows])


def test_the_table_equals_a_hand_made_one(tmp_path):
    lay(tmp_path)
    found = surface.run(tmp_path)
    assert surface.table(found) == expected_table()


def test_the_table_is_marked_and_the_command_prints_it_and_writes_nothing(
    monkeypatch, tmp_path, capsys
):
    lay(tmp_path)
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert cli.main(["surface"]) == 0
    shown = capsys.readouterr().out
    assert shown.startswith("<!-- table: crack surface -->\n")
    assert shown.rstrip("\n").endswith("<!-- end table -->")
    assert expected_table() in shown
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_the_command_writes_to_a_file_outside_the_results_folder_and_refuses_one_inside(
    monkeypatch, tmp_path, capsys
):
    results = tmp_path / "results"
    results.mkdir()
    lay(results)
    monkeypatch.setattr(paths, "RESULTS", results)
    out = tmp_path / "surface.md"
    assert cli.main(["surface", "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == surface.markdown(surface.run(results))
    before = sorted(p.name for p in results.rglob("*"))
    for inside in (results / "surface.md", results / "runs" / ".." / "surface.md"):
        assert cli.main(["surface", "--out", str(inside)]) == 1
    assert "results folder" in capsys.readouterr().err
    assert sorted(p.name for p in results.rglob("*")) == before


def test_with_record_the_command_writes_surface_json_through_the_recorder(monkeypatch, tmp_path):
    lay(tmp_path)
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    assert cli.main(["surface", "--record"]) == 0
    written = json.loads((tmp_path / "surface.json").read_text(encoding="utf-8"))
    assert written["command"] == "errorbudget surface --record"
    assert written["exit_code"] == 0
    assert written["output_sha256"] == record.output_hash(written["result"])
    assert set(written) >= {"commit", "uncommitted_changes", "start", "end", "set_aside"}
    assert written["result"]["length"] == "2026-12-18"
    assert surface.table(written["result"]) == expected_table()


def test_a_second_record_sets_the_first_aside_and_never_replaces_it(monkeypatch, tmp_path):
    lay(tmp_path)
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    assert cli.main(["surface", "--record"]) == 0
    first = (tmp_path / "surface.json").read_bytes()
    assert cli.main(["surface", "--record"]) == 0
    kept = [p for p in tmp_path.glob("surface.*.json")]
    assert len(kept) == 1 and kept[0].read_bytes() == first


def test_the_result_names_the_length_it_was_made_with_and_the_files_it_read(tmp_path):
    lay(tmp_path)
    found = surface.run(tmp_path)
    assert found["length"] == "2026-12-18"
    assert found["read"] == [
        "coarsen-read.json",
        "coarsen-initial.json",
        "coarsen-cycled.json",
        "data-checks.json",
    ]
    assert found["faces"] == 2
    assert "random" in found["assumption"]


@pytest.mark.parametrize("which", ["read", "initial", "cycled"])
def test_a_file_made_with_another_length_is_refused_and_nothing_is_made(tmp_path, capsys, which):
    other = "2026-12-20"
    kwargs = {"length": other} if which == "read" else {"labels_length": other}
    lay(tmp_path, **kwargs)
    with pytest.raises(ValueError, match="2026-12-20"):
        surface.run(tmp_path)


def test_a_file_whose_command_names_another_length_is_refused_though_it_does_not_say_so(tmp_path):
    lay(tmp_path, command_extra=" --length 2026-12-20")
    with pytest.raises(ValueError, match="length"):
        surface.run(tmp_path)


def test_the_command_refuses_a_file_of_another_length_and_writes_nothing(
    monkeypatch, tmp_path, capsys
):
    lay(tmp_path, length="2026-12-20")
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    before = sorted(p.name for p in tmp_path.iterdir())
    assert cli.main(["surface", "--record"]) == 1
    assert "2026-12-20" in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def test_a_missing_file_is_named_and_nothing_is_made(tmp_path):
    lay(tmp_path)
    (tmp_path / "coarsen-cycled.json").unlink()
    with pytest.raises(FileNotFoundError, match="coarsen-cycled.json"):
        surface.run(tmp_path)


def test_a_record_of_a_run_that_did_not_finish_is_refused(tmp_path):
    lay(tmp_path)
    path = tmp_path / "coarsen-read.json"
    broken = json.loads(path.read_text(encoding="utf-8"))
    broken["exit_code"] = 1
    path.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(ValueError, match="did not finish"):
        surface.run(tmp_path)


def test_a_record_whose_hash_does_not_match_its_result_is_refused(tmp_path):
    lay(tmp_path)
    path = tmp_path / "coarsen-initial.json"
    changed = json.loads(path.read_text(encoding="utf-8"))
    changed["result"]["full_sharpness"]["open"]["length_nm"] += 1.0
    path.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        surface.run(tmp_path)


def test_the_data_checks_may_come_wrapped_in_a_record_or_bare(tmp_path):
    lay(tmp_path)
    bare = json.loads((tmp_path / "data-checks.json").read_text(encoding="utf-8"))
    (tmp_path / "data-checks.json").write_text(json.dumps(stamp(bare, "x")), encoding="utf-8")
    assert surface.table(surface.run(tmp_path)) == expected_table()


def test_a_solid_share_the_file_does_not_hold_is_named(tmp_path):
    lay(tmp_path)
    path = tmp_path / "data-checks.json"
    found = json.loads(path.read_text(encoding="utf-8"))
    del found["evenness"]["cycled"]["top_labelled"]["solid"]
    path.write_text(json.dumps(found), encoding="utf-8")
    with pytest.raises(ValueError, match="cycled"):
        surface.run(tmp_path)


# ---------------------------------------------------------------- the stored section's labels


def test_the_stored_sections_labels_are_never_opened(monkeypatch, tmp_path):
    lay(tmp_path)
    # a stand-in that would break anything that parsed it, and that is in the folder to be found
    (tmp_path / "coarsen-stored.json").write_text("not json", encoding="utf-8")
    opened: list[str] = []
    real = Path.read_text

    def spy(self, *args, **kwargs):
        opened.append(self.name)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", spy)
    found = surface.run(tmp_path)
    assert sorted(opened) == sorted(
        ["coarsen-read.json", "coarsen-initial.json", "coarsen-cycled.json", "data-checks.json"]
    )
    assert "coarsen-stored.json" not in found["read"]
    assert found["sections"]["stored"]["labels"] is None


def test_the_command_runs_with_no_file_of_the_stored_section_at_all(monkeypatch, tmp_path, capsys):
    lay(tmp_path)
    assert not (tmp_path / "coarsen-stored.json").exists()
    monkeypatch.setattr(paths, "RESULTS", tmp_path)
    assert cli.main(["surface"]) == 0
    assert "not read" in capsys.readouterr().out


def test_the_module_never_reads_an_image_a_label_or_a_model():
    text = Path(surface.__file__).read_text(encoding="utf-8")
    for name in ("tile_image", "tile_mask", "tifffile", "torch", "load_reader", "coarsen-stored"):
        assert name not in text, name
    assert not re.search(r"coarsen-\{", text)  # a file name is never made from a section name


# ---------------------------------------------------------------- the page beside the real files

PAGE = Path(__file__).resolve().parents[1] / "docs" / "failed-cell.md"
BLOCK = re.compile(r"<!-- table: (.+?) -->\n(.*?)\n<!-- end table -->", re.S)


def real_tables() -> dict[str, str]:
    try:
        return surface.tables(surface.run())
    except FileNotFoundError as missing:
        pytest.skip(f"a results file is not here: {missing}")


def page_tables() -> dict[str, str]:
    return {name: text for name, text in BLOCK.findall(PAGE.read_text(encoding="utf-8"))}


def test_the_table_on_the_page_is_the_commands_output_on_the_real_files_byte_for_byte():
    made = real_tables()
    on_page = page_tables()
    assert set(surface.TABLE_NAMES) <= set(on_page)
    for name in surface.TABLE_NAMES:
        assert on_page[name] == made[name], f"the table {name!r} is not the command's output"


def test_no_surface_table_is_marked_twice_on_the_page():
    names = [n for n, _ in BLOCK.findall(PAGE.read_text(encoding="utf-8"))]
    assert len(set(names)) == len(names)


# ------------------------------------------------------------ the two tables of text on the page
# Text only: they check that the page keeps its own rules (every expectation sourced or marked,
# the six explanations in order, the two named tests following from the table). They do not check
# that a source says what a cell says; that was read by a person.

TEXT_BLOCK = re.compile(r"<!-- text table: (.+?) -->\n(.*?)\n<!-- end text table -->", re.S)
WORDS = "the project's reading, not checked against a source"
SIX = (
    "A fault in the tab, the weld or the test connection",
    "Gas from hot storage at full charge pushing the layers of the pouch apart",
    "A resistive film or rock-salt layer on the cathode grains",
    "Lithium lost to the graphite's surface film",
    "Electrolyte used up or dried out",
    "Lost electrical contact between grains, or between coating and foil",
)
TESTS = (
    "Remake the connections and repeat",
    "Measure the pouch's thickness",
    "Recharge slowly with a voltage hold",
    "Impedance",
    "Differential voltage analysis",
    "Open the cell",
)


def text_tables() -> dict[str, list[list[str]]]:
    found = {}
    for name, text in TEXT_BLOCK.findall(PAGE.read_text(encoding="utf-8")):
        lines = [line for line in text.splitlines() if line.startswith("|")]
        found[name] = [[c.strip() for c in line.strip("|").split(" | ")] for line in lines[2:]]
        assert all(len(r) == len(lines[0].strip("|").split(" | ")) for r in found[name]), name
    return found


def defined_sources() -> set[int]:
    text = PAGE.read_text(encoding="utf-8")
    tail = text[text.index("### Sources of this section") :]
    return {int(n) for n in re.findall(r"^(\d+)\. ", tail, re.M)}


def carries_a_source(part: str) -> bool:
    numbers = {int(n) for n in re.findall(r"\[(\d+)\]", part)}
    if numbers:
        assert numbers <= defined_sources(), f"a source number that is not listed: {part!r}"
        return True
    return WORDS in part


def test_the_six_explanations_are_in_the_order_the_project_names_them_in_both_tables():
    tables = text_tables()
    first, second = tables["the six explanations"], tables["tests and the six explanations"]
    assert [r[0].split(". ", 1)[1] for r in first] == list(SIX)
    assert len(second) == len(TESTS)
    assert all(r[0].split(". ", 1)[1].startswith(t) for r, t in zip(second, TESTS, strict=True))
    assert all(len(r) == 7 for r in second)  # a test and one cell for each of the six


def test_every_expected_result_of_the_first_table_carries_a_source_or_the_words():
    for row in text_tables()["the six explanations"]:
        parts = re.split(r"(?:^|\. )(Rates|Image|Test): ", row[4])
        labels = parts[1::2]
        assert labels == ["Rates", "Image", "Test"], row[0]
        for label, part in zip(labels, parts[2::2], strict=True):
            assert carries_a_source(part), f"{row[0]}: {label} has no source and not the words"


def test_every_expected_result_of_the_second_table_carries_a_source_or_the_words():
    for row in text_tables()["tests and the six explanations"]:
        for cell_text in row[1:]:
            assert " - " in cell_text and ". Source: " in cell_text, cell_text
            assert carries_a_source(cell_text.split(". Source: ", 1)[1]), cell_text


def test_every_source_listed_is_used_and_none_is_used_unlisted():
    text = PAGE.read_text(encoding="utf-8")
    start = text.index("## The six explanations")
    body = text[start : text.index("### Sources of this section")]
    used = {int(n) for n in re.findall(r"\[(\d+)\]", body)}
    assert used == defined_sources()


def groups(row: list[str]) -> int:
    """How many different results the six cells of a row give: the words before the first ' - '."""
    return len({c.split(" - ", 1)[0] for c in row[1:]})


def test_the_two_tests_named_for_a_customer_are_those_the_counts_of_the_table_give():
    text = PAGE.read_text(encoding="utf-8")
    second = text_tables()["tests and the six explanations"]
    counts = [groups(r) for r in second]
    assert counts == [2, 2, 3, 3, 3, 5]
    # the first five tests leave the cell whole: most groups first, the cheaper first on a tie
    order = sorted(range(5), key=lambda i: (-counts[i], i))
    named = sorted(i + 1 for i in order[:2])
    message = text[text.index("## What to say to a customer") :].split("\n\n")[1]
    assert sorted(int(n) for n in re.findall(r"\(test (\d)\)", message)) == named
    how = " ".join(text[text.index("## What to say to a customer") :].split()).lower()
    for i, count in enumerate(counts, 1):
        assert re.search(rf"test {i}(, which opens the cell,)? gives {count}\b", how), i


def test_the_page_says_it_states_no_cause_ranks_none_and_that_the_stored_cell_is_one_cell():
    text = PAGE.read_text(encoding="utf-8")
    assert "state no cause" in text
    assert "no order of\nlikelihood" in text
    assert "the stored cell is one cell" in text
    assert "not computed" in text  # the particles' outer surface
