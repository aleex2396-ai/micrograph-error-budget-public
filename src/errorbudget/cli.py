"""Commands: errorbudget <command>."""

import argparse
import sys

METHODS = ("t", "log-t", "rescaled-bootstrap")  # `ranges.METHODS`, spelt out to start fast
BOOTSTRAP_DRAWS = 2000  # `ranges.DRAWS`
CELL_LOADINGS, CELL_RESISTANCES = 20, 49  # `cell.LOADING_COUNT`, `cell.RESISTANCE_COUNT`
ALLOCATIONS = ("proportional", "equal", "neyman")  # `plan.ALLOCATIONS`
LENGTHS = ("2026-12-18", "2026-12-20")  # `measure.LENGTHS`; the first is the default
TABLES = (  # `coarse_reading.TABLE_NAMES`, spelt out to start fast; a test holds the two equal
    "prediction 2, scored, averaging",
    "prediction 2, beside, sampling",
    "labels against themselves, averaging",
    "labels against themselves, sampling",
    "retrained, beside the scored reading",
    "conditions, initial and cycled",
    "conditions, initial",
    "conditions, cycled",
    "conditions, stored",
    "conditions, corrected length compared",
    "detection, share found under each condition",
    "detection, limits for being found",
    "second image, pore area under each condition",
    "limits, initial and cycled",
    "limits, each section's own",
    "limits, disagreements",
    "limits in pixels across the crack",
    "typical crack width, each section",
    "look-alikes, each kind and size band",
    "crack types under each reading",
)


def _add_method(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--method",
        choices=METHODS,
        required=True,
        help="how the range is made (no default); each is described in docs/blind-labels.md",
    )
    command.add_argument(
        "--seed",
        type=int,
        default=0,
        help="seeds the rescaled bootstrap and the draws of `coverage`",
    )
    command.add_argument("--draws", type=int, default=BOOTSTRAP_DRAWS, help="bootstrap replicates")


def _add_length(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--length",
        choices=LENGTHS,
        default=LENGTHS[0],
        help="how the length is measured, named by the day it was made (see `measure.LENGTHS`); "
        "the result file records it, and carries it in its name unless it is 2026-12-18, the "
        "default, which every length measured before 20 Dec 2026 used, in the file names those "
        "runs have (2026-12-20 writes coarsen-read-length-2026-12-20.json, "
        "data-checks-length-2026-12-20.json); the limits of 2026-12-20 are in the text of "
        "`measure`",
    )


def _length_kwargs(args: argparse.Namespace) -> dict:
    """The length to hand to a function that measures it, empty for the default so that the call
    is the one made before the length had a name."""
    return {} if args.length == LENGTHS[0] else {"length": args.length}


def _length_words(args: argparse.Namespace) -> list[str]:
    """The same as words of the command line, for the record of the command."""
    return [] if args.length == LENGTHS[0] else ["--length", args.length]


def file_name(base: str, length: str, retrained: bool = False) -> str:
    """The results file of a command that measures length: its own name for the length of
    2026-12-18, which the earlier results files carry, and the name with the length for any
    other, so that a file never comes to mean a different measurement. A run that also reads with
    the retrained models adds `-retrained`, so it never takes the name of one that did not."""
    name = base if length == LENGTHS[0] else f"{base}-length-{length}"
    return f"{name}-retrained" if retrained else name


def _count_to(text: str, most: int) -> int:
    """A whole number from 1 to `most`, for a command-line count."""
    try:
        number = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if not 1 <= number <= most:
        raise argparse.ArgumentTypeError(f"must be from 1 to {most}, not {number}")
    return number


def _cell_score_report(result: dict) -> int:
    """Say what a `cell-score` run did (counts and statuses only) and give its exit code."""
    counts = result["counts"]
    print(result["this_file"])
    print(
        f"{counts['rows']} simulations: {counts['simulations_with_resistance']} with an added "
        f"resistance and {counts['simulations_without_resistance']} without; "
        f"{counts['failed_rows']} failed"
    )
    if "score" in result:
        score = result["score"]
        held = ", ".join(f"{name} {n} of {score['cells']}" for name, n in score["counts"].items())
        print(f"cells where it holds (at least {score['needed']} needed): {held}")
        print(
            f"verdict: {score['verdict']}" + (f"; {score['sentence']}" if score["sentence"] else "")
        )
    if result["too_many_failed"]:
        print(
            f"more than 5% of the simulations failed ({counts['failed_rows']} of "
            f"{counts['rows']}); the file was written; exit code 1",
            file=sys.stderr,
        )
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="errorbudget", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download and unpack the two public datasets")
    commands.add_parser("verify", help="check the downloaded files against the published MD5s")
    show = commands.add_parser(
        "demo",
        help="run the whole chain on an invented example, or with --data on the published labels; "
        "writes nothing",
    )
    show.add_argument(
        "--data",
        action="store_true",
        help="needs the images (`errorbudget fetch`): the published labels of the initial and the "
        "cycled section made coarser against themselves, as the table of docs/image-quality.md",
    )
    show.add_argument(
        "sections",
        nargs="*",
        help="with --data, the sections to read: initial and cycled (the stored section is "
        "refused); both by default",
    )
    every = commands.add_parser("check", help="run every check of the crack data")
    _add_length(every)
    looks = commands.add_parser("realism", help="can drawn cracks be told from real ones?")
    looks.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    learn = commands.add_parser("train", help="train with one section held out, and time it")
    learn.add_argument("held_out", choices=["initial", "cycled", "stored"])
    learn.add_argument("--steps", type=int, default=6000)
    learn.add_argument("--batch", type=int, default=6)
    learn.add_argument("--seed", type=int, default=0)
    learn.add_argument(
        "--pixel-nm",
        type=float,
        default=None,
        help="train on images and labels made coarser to this pixel size by averaging; only 45 and "
        "90 nm, for the initial and the cycled section held out, seed 0, are fixed (four models); "
        "the model's name and description carry the size. Without it, as before",
    )
    detect = commands.add_parser("detect", help="detection rate of drawn and of real cracks")
    detect.add_argument("held_out", choices=["initial", "cycled", "stored"])
    coarse = commands.add_parser(
        "coarsen", help="measure the published labels at coarser pixels against full sharpness"
    )
    coarse.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    _add_length(coarse)
    read = commands.add_parser(
        "coarsen-read",
        help="score Prediction 2: each section's held-out model reads the coarsened images",
    )
    read.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    _add_length(read)
    read.add_argument(
        "--retrained",
        action="store_true",
        help="also read each section with its models retrained at 45 and 90 nm (those that exist) "
        "on the coarse grid itself, and show the ratios beside the scored table, not scoring it; "
        "the result file's name gains -retrained",
    )
    conditions = commands.add_parser(
        "read-conditions",
        help="each section's held-out model reads it under every fixed image condition",
    )
    conditions.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    conditions.add_argument(
        "--seed",
        type=int,
        required=True,
        help="seeds the noise and the stripes; the same seed gives the same result (no default)",
    )
    _add_length(conditions)
    found = commands.add_parser(
        "detect-conditions",
        help="how often each section's held-out model still finds real and drawn cracks under "
        "every fixed image condition and pixel size; the stored section is refused",
    )
    found.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    found.add_argument(
        "--seed",
        type=int,
        default=0,
        help="seeds the drawing of the cracks, the noise and the stripes and the choice of the "
        "cracks read if only a share is; the models are those of seed 0 (default 0)",
    )
    found.add_argument(
        "--layout-only",
        action="store_true",
        help="print, for each section, the tiles and the cracks that stand alone by width, the "
        "estimated time and the share the rule then orders; loads no model and writes nothing",
    )
    transition = commands.add_parser(
        "read-transitions",
        help="how the crack types a model marks turn into each other as image quality falls, and "
        "the share of its marks that lie on look-alikes: each section's held-out model reads it "
        "under every fixed condition and pixel size; the stored section is refused",
    )
    transition.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    transition.add_argument(
        "--seed",
        type=int,
        required=True,
        help="seeds the noise and the stripes, as for `read-conditions` (no default)",
    )
    alike = commands.add_parser(
        "look-alikes",
        help="count the dark features that are not labelled cracks (gaps between particles, "
        "pores, pulled-out grains), sorted by a rule, from images and labels only: no model; the "
        "stored section is refused; each kind is recorded as a total with four size bands "
        "beside it, on one dark/bright split for each section; --layout-only prints counts of "
        "tiles only",
    )
    alike.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    alike.add_argument(
        "--layout-only",
        action="store_true",
        help="print only the number of tiles that would be read, how many images and labels load "
        "and the size of the whole picture, and make the one dark/bright split once to time it "
        "(the seconds go to the error output); nothing is counted and nothing is recorded",
    )
    tables = commands.add_parser(
        "result-tables",
        help="write the tables of the results pages as Markdown, from the results files; "
        "reads them and writes nothing into the results folder",
    )
    tables.add_argument(
        "--only", nargs="+", choices=TABLES, help="only these tables (default: all, in page order)"
    )
    tables.add_argument(
        "--out",
        help="write to this file, which must lie outside the results folder, instead of printing "
        "(a file keeps the line endings the page has; a pipe on Windows does not)",
    )
    rule = commands.add_parser(
        "limits",
        help="the limits for imaging, from results/conditions-read.json and "
        "results/coarsen-read.json by the rule of docs/image-quality.md; runs no model and reads "
        "no image",
    )
    rule.add_argument(
        "--record",
        action="store_true",
        help="also write limits.json into the results folder, through the recorder; without it "
        "nothing is written",
    )
    request = commands.add_parser(
        "imaging-request",
        help="write the one-page imaging request in Markdown from the same two results files "
        "(docs/imaging-request.md is its output)",
    )
    request.add_argument(
        "--out",
        help="write to this file, which must lie outside the results folder, instead of printing",
    )
    arrival = commands.add_parser(
        "accept",
        help="accept or return one incoming image, with every reason, from properties measured on "
        "the image alone (no label, no model) set against the limits file; exit code 0 accepted, "
        "2 returned, 1 error; writes nothing unless --record",
    )
    arrival.add_argument("image", help="a TIFF or PNG file holding one 8-bit plane")
    arrival.add_argument(
        "--nm-per-px",
        type=float,
        help="the pixel size in nanometres; it wins over the file's own tags; with neither the "
        "image is returned (pixel size not given)",
    )
    arrival.add_argument(
        "--limits",
        help="the limits file (default: limits.json in the results folder); accept-baseline.json "
        "and data-checks.json are read from its folder; a file that is not there leaves the "
        "properties it would limit not checked",
    )
    arrival.add_argument(
        "--record",
        action="store_true",
        help="also write accept-<name>.json into the results folder, through the recorder",
    )
    second = commands.add_parser(
        "nmc811",
        help="the second, unfamiliar electrode image (public NMC811 cathode of another laboratory) "
        "in data/raw/nmc811: accept or return it against the crack limits and read its pore area "
        "under the 18 image conditions, against the dataset's own segmentation; no crack model is "
        "used; writes nmc811.json through the recorder; with --layout-only it only prints what the "
        "three files are and writes nothing",
    )
    second.add_argument(
        "--seed",
        type=int,
        default=0,
        help="seeds the random image conditions (noise and stripes)",
    )
    second.add_argument(
        "--layout-only",
        action="store_true",
        help="print the shape, type and MD5 check of each of the three files, the colours of the "
        "segmentation and the pixel size found (or not given), and nothing else; writes nothing",
    )
    base = commands.add_parser(
        "accept-baseline",
        help="measure the non-overlapping tiles of the named sections (images only, no label) and "
        "write accept-baseline.json through the recorder; the stored section is refused",
    )
    base.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    exposure = commands.add_parser(
        "surface",
        help="turn the recorded crack lengths into exposed crack surface, as a table; reads four "
        "results files and writes nothing into the results folder unless --record is given",
    )
    exposure.add_argument(
        "--out",
        help="write to this file, which must lie outside the results folder, instead of printing "
        "(a file keeps the line endings the page has; a pipe on Windows does not)",
    )
    exposure.add_argument(
        "--record",
        action="store_true",
        help="also write surface.json through the results recorder (the recorded run is made once, "
        "from a clean commit)",
    )
    budget = commands.add_parser(
        "budget",
        help="one error budget per measurement for a section: area imaged, segmentation, label "
        "edges and image quality in one table (see docs/error-budget.md)",
    )
    budget.add_argument("section", choices=["initial", "cycled", "stored"])
    budget.add_argument(
        "--width", type=int, required=True, help="width of a block in pixels (no default)"
    )
    budget.add_argument(
        "--top", type=int, required=True, help="first row of the blocks (no default)"
    )
    budget.add_argument(
        "--bottom",
        type=int,
        required=True,
        help="end of the blocks' rows, not in them (no default)",
    )
    budget.add_argument(
        "--share",
        type=float,
        required=True,
        help="smallest share of a block's pixels that must be labelled for it to be kept; "
        "between 0 and 1 (no default)",
    )
    budget.add_argument(
        "--seeds",
        type=int,
        nargs="+",
        required=True,
        help="the seeds whose models read the section; the first is the one the model-against-"
        "labels line is for (no default)",
    )
    _add_length(budget)
    compare = commands.add_parser(
        "length-check",
        help="how far the length of the published labels moves when the skeleton is made "
        "the other way",
    )
    compare.add_argument("sections", nargs="+", choices=["initial", "cycled", "stored"])
    where = commands.add_parser(
        "map", help="read a whole section with a trained model: the marked share of every crop"
    )
    where.add_argument("section", choices=["initial", "cycled", "stored"])
    where.add_argument("--seed", type=int, default=0)
    where.add_argument("--size", type=int, default=256)
    rare = commands.add_parser(
        "draw-map",
        help="draw cracks into a section to a set share of its area; keep the truth per crop",
    )
    rare.add_argument("section", choices=["initial", "cycled", "stored"])
    rare.add_argument(
        "--share", type=float, required=True, help="a fraction of the frame's area: 0.01 is 1%%"
    )
    rare.add_argument("--seed", type=int, required=True)
    choose = commands.add_parser(
        "pick", help="pick crops for blind labelling at random, from a plan and the map files"
    )
    choose.add_argument("--plan", required=True, help="a JSON file: see docs/blind-labels.md")
    choose.add_argument("--out", required=True, help="a new folder for crops/ and key.json")
    arrange = commands.add_parser(
        "plan",
        help="choose the cut points and crops per group for blind labelling, by a fixed rule",
    )
    arrange.add_argument("--crops", type=int, required=True)
    arrange.add_argument("--coatings", nargs="+", choices=["top", "bottom"], required=True)
    arrange.add_argument(
        "--sections", nargs="+", choices=["initial", "cycled", "stored"], required=True
    )
    arrange.add_argument("--seed", type=int, default=0)
    fix = commands.add_parser(
        "correct",
        help="correct a section's crack area with the labelled crops, with a range",
    )
    fix.add_argument("section", choices=["initial", "cycled", "stored"])
    fix.add_argument(
        "--k", type=float, required=True, help="0 = the labels alone; 1 = model + difference"
    )
    fix.add_argument(
        "--labels", required=True, help="the folder holding the crops and their labels"
    )
    fix.add_argument("--key", required=True, help="the key.json that `errorbudget pick` wrote")
    _add_method(fix)
    count = commands.add_parser(
        "coverage",
        help="count how often a range holds the true total, by repeated draws from a population",
    )
    count.add_argument("population", help="a draw-map results file, or a plain table (JSON)")
    count.add_argument("--crops", type=int, required=True, help="crops labelled in each repeat")
    count.add_argument(
        "--k", type=float, required=True, help="0 = the labels alone; 1 = model + difference"
    )
    count.add_argument("--repeats", type=int, required=True)
    count.add_argument(
        "--cuts",
        type=float,
        nargs="+",
        required=True,
        help="quantiles of the scores above zero where the groups are cut (no default)",
    )
    count.add_argument(
        "--allocation",
        choices=ALLOCATIONS,
        required=True,
        help="how the crops are shared over the groups, as in `plan` (no default)",
    )
    count.add_argument(
        "--coating", choices=["top", "bottom"], help="for a file that holds both coatings"
    )
    _add_method(count)
    draws_of_labels = commands.add_parser(
        "label-draws",
        help="repeated draws of crops from a section's published labels, guided and at random, "
        "for each crack class (see docs/blind-labels.md); --layout-only prints counts only",
    )
    draws_of_labels.add_argument("section", choices=["initial", "cycled", "stored"])
    draws_of_labels.add_argument(
        "--crops",
        type=int,
        help="crops labelled in each repeat (default: the section's own number, then 20, 40, 80)",
    )
    draws_of_labels.add_argument(
        "--k", type=float, help="0 = the labels alone; 1 = model + difference (no default)"
    )
    draws_of_labels.add_argument(
        "--method", choices=METHODS, help="how the range is made (no default)"
    )
    draws_of_labels.add_argument("--repeats", type=int, help="repeats of the draw (no default)")
    draws_of_labels.add_argument(
        "--seed", type=int, help="seeds every repeat; the two ways use streams of their own"
    )
    draws_of_labels.add_argument("--draws", type=int, default=BOOTSTRAP_DRAWS)
    draws_of_labels.add_argument(
        "--layout-only",
        action="store_true",
        help="print only the number of crops in the set, in each group and taken from each, and "
        "whether every value is a finite number at or above zero; no area, total, share or range",
    )
    between = commands.add_parser(
        "section-verdicts",
        help="verdicts between sections, and Prediction 3 when its three results are given, from "
        "the results files of `label-draws` (see docs/blind-labels.md)",
    )
    between.add_argument("files", nargs="+", help="results files of `label-draws`, one per section")
    for name in ("wrong-accept", "wrong-reject", "more-imaging"):
        between.add_argument(
            f"--cost-{name}",
            type=float,
            required=True,
            help="an example cost for the cost table, in any one unit; an assumption (no default)",
        )
    made = commands.add_parser(
        "label-tables",
        help="write the tables of a `section-verdicts` results file as Markdown; writes nothing "
        "into the results folder; a file made with `--k` other than 0 marks each table with "
        "', k 1' after its name, so that both files can stand on one page",
    )
    made.add_argument("file", help="a results file of `section-verdicts`")
    made.add_argument("--out", help="write to this file, which must lie outside the results folder")
    readout = commands.add_parser(
        "readout-tables",
        help="write the tables of the mock readout (docs/readout.md) between markers, from the "
        "results file of `section-verdicts` made with `--k 0`, and the one made with `--k 1` "
        "beside it; refuses a `--k 1` file as the headline and a file that is not a finished "
        "run; writes nothing into the results folder",
    )
    readout.add_argument("file", help="a results file of `section-verdicts` made with --k 0")
    readout.add_argument("--beside", help="the results file made with --k 1, shown beside")
    readout.add_argument(
        "--out", help="write to this file, which must lie outside the results folder"
    )
    moved = commands.add_parser(
        "shifted-verdicts",
        help="the verdicts between the initial and the cycled section with every label edge moved "
        "by half a pixel and one pixel (area only; the stored section is refused); writes "
        "shifted-verdicts-initial-cycled.json through the recorder and compares its rows as "
        "published with the recorded section-verdicts file; --layout-only prints counts and an "
        "estimate of the length of the run and reads no label or map value",
    )
    moved.add_argument("sections", nargs="+", help="the initial and the cycled section")
    moved.add_argument("--k", type=float, help="0 = the labels alone (no default)")
    moved.add_argument("--method", choices=METHODS, help="how the range is made (no default)")
    moved.add_argument("--repeats", type=int, help="repeats of the draw (no default)")
    moved.add_argument("--seed", type=int, help="seeds every repeat (no default)")
    moved.add_argument(
        "--recorded",
        help="the section-verdicts file to compare with (default: the one of the same k and "
        "method in the results folder)",
    )
    moved.add_argument(
        "--layout-only",
        action="store_true",
        help="print tiles to move, crops in the set, crops drawn and an estimate of the length of "
        "the run; reads no label and no map value and writes nothing",
    )
    moved_tables = commands.add_parser(
        "shifted-tables",
        help="write the tables of a `shifted-verdicts` results file as Markdown; writes nothing "
        "into the results folder",
    )
    moved_tables.add_argument("file", help="a results file of `shifted-verdicts`")
    moved_tables.add_argument(
        "--out", help="write to this file, which must lie outside the results folder"
    )
    pool = commands.add_parser(
        "prediction-1",
        help="pool the recorded counts of Prediction 1, apply its pass test and write "
        "prediction-1.json (once: it refuses a second run); reads the coverage files only",
    )
    pool.add_argument(
        "--results", help="the folder holding the coverage files (default: the results folder)"
    )
    pool_tables = commands.add_parser(
        "prediction-1-tables",
        help="write the tables of Prediction 1 as Markdown, from prediction-1.json; reads that "
        "file and writes nothing into the results folder",
    )
    pool_tables.add_argument(
        "--results", help="the folder holding prediction-1.json (default: the results folder)"
    )
    pool_tables.add_argument(
        "--out", help="write to this file, which must lie outside the results folder, not print"
    )
    commands.add_parser("cell-timing", help="time a cell model at two discharge rates")
    fresh = commands.add_parser(
        "fresh-clone-timing",
        help="clone the repository at an address into an empty folder and time, in that folder, "
        "git clone, uv sync, the one check and level 1 of the demo (and with --level-2 the "
        "download, the data checks and the demo on the data; never level 3); writes "
        "fresh-clone.json through the recorder and nothing else outside the folder; exit code 0 "
        "only if every step ended well",
    )
    fresh.add_argument("address", help="the repository's address (a URL or a path)")
    fresh.add_argument("folder", help="an empty folder outside this project's folder")
    fresh.add_argument(
        "--level-2",
        action="store_true",
        help="also run level 2: errorbudget fetch (1.2 GB), check and demo --data",
    )
    cell_tables = commands.add_parser(
        "cell-tables",
        help="write the tables of Prediction 4 as Markdown, from cell-score.json; counts the rows "
        "of that file and runs no simulation; refuses a trial; writes nothing into the results "
        "folder",
    )
    cell_tables.add_argument(
        "file", nargs="?", help="a results file of `cell-score` (default: cell-score.json)"
    )
    cell_tables.add_argument(
        "--out", help="write to this file, which must lie outside the results folder, not print"
    )
    for name, what in (
        ("front-page-text", "the blocks of the front page as Markdown"),
        ("front-page-figure", "the figure of the front page as SVG"),
    ):
        front = commands.add_parser(
            name,
            help=f"write {what}, from four recorded results files (coarsen-read.json, "
            "prediction-1.json, cell-score.json and the k 0 file of section-verdicts); runs no "
            "model and no simulation; writes nothing into the results folder",
        )
        front.add_argument(
            "--out",
            required=name == "front-page-figure",
            help="write to this file, which must lie outside the results folder"
            + ("" if name == "front-page-figure" else ", not print"),
        )
    demo_data = commands.add_parser(
        "demo-data",
        help="write the table the demo page (docs/demo/index.html) looks its rows up in, as JSON "
        "and beside it as a script, from coarsen-read.json, the k 0 file of section-verdicts, "
        "budget-initial.json and budget-cycled.json; nothing of the stored section is used "
        "(its entries in the two shared files are dropped; budget-stored.json is never opened); "
        "runs no model and no simulation; writes nothing into the results folder",
    )
    demo_data.add_argument(
        "--out",
        required=True,
        help="the JSON file to write, outside the results folder (the script is written beside it "
        "with the ending .js)",
    )
    report_text = commands.add_parser(
        "report-text",
        help="write the sentences of the report (docs/report.md) between markers, each from "
        "recorded results files and naming its file; a file that is not there gives 'not yet "
        "read', one of a run that did not finish is refused (exit 1); runs no model, no "
        "simulation and no scoring step; writes nothing into the results folder",
    )
    report_text.add_argument(
        "--only", nargs="+", help="only these blocks (default: all, in the order of the page)"
    )
    report_text.add_argument(
        "--results", help="the folder holding the results files (default: the results folder)"
    )
    report_text.add_argument(
        "--out", help="write to this file, which must lie outside the results folder, not print"
    )
    budget_tables = commands.add_parser(
        "budget-tables",
        help="write the table of a recorded error budget between markers; the file is named, and "
        "it is refused when it is of another section or made with another length than asked for; "
        "writes nothing into the results folder",
    )
    budget_tables.add_argument("file", help="a results file of `budget`")
    budget_tables.add_argument(
        "--section", choices=["initial", "cycled", "stored"], required=True, help="its section"
    )
    budget_tables.add_argument(
        "--length",
        choices=LENGTHS,
        default=LENGTHS[0],
        help="the length it was made with (default: the default length, 2026-12-18)",
    )
    budget_tables.add_argument(
        "--out", help="write to this file, which must lie outside the results folder, not print"
    )
    closing = commands.add_parser(
        "closing-check",
        help="the closing check: every results file against its record, every run record against "
        "its outputs, every marked table on every page rebuilt from the recorded files, every "
        "results file a page names; scores nothing, runs no scoring step and writes nothing into "
        "the results folder; exit code 0 when nothing fails, 2 when anything does, 1 on an error",
    )
    closing.add_argument(
        "--out",
        help="also write the same as Markdown to this file, which must lie outside the results "
        "folder",
    )
    score = commands.add_parser(
        "cell-score",
        help="run every simulation of Prediction 4's rule (twenty cells, two ways of charging) and "
        "score it (docs/analysis-plan.md, section 6); fewer cells or resistances than the "
        "rule's make a trial, which is not the score",
    )
    for flag, most, what in (
        ("--loadings", CELL_LOADINGS, "cells"),
        ("--resistances", CELL_RESISTANCES, "added resistances"),
    ):
        score.add_argument(
            flag,
            type=lambda text, most=most: _count_to(text, most),
            default=most,
            help=f"how many {what}, from 1 to {most}; the default is the rule's, and a smaller "
            "number makes a trial that is not the score and is written to cell-score-trial.json",
        )
    args = parser.parse_args(argv)

    if args.command == "fetch":
        from errorbudget.fetch import fetch_all

        fetch_all()
    elif args.command == "demo":
        from errorbudget import demo

        try:
            if args.sections and not args.data:
                raise ValueError("sections are named only with --data")
            shown = (
                demo.run_data(args.sections or demo.DATA_SECTIONS)
                if args.data
                else demo.render_example(demo.built_example())
            )
        except (FileNotFoundError, ValueError) as refused:
            print("\n".join(demo.wrap(str(refused))), file=sys.stderr)
            return 1
        sys.stdout.write(shown)
    elif args.command == "verify":
        from errorbudget.fetch import verify

        return 0 if verify() else 1
    elif args.command == "check":
        from errorbudget.checks import run

        run(**_length_kwargs(args))
    elif args.command == "realism":
        from errorbudget.realism import run

        run(args.sections)
    elif args.command == "train":
        from errorbudget.paths import check_retrained

        try:
            check_retrained(args.held_out, args.seed, args.pixel_nm)
        except ValueError as refusal:
            print(refusal, file=sys.stderr)
            return 1
        from errorbudget.train import run

        run(args.held_out, args.steps, args.batch, args.seed, args.pixel_nm)
    elif args.command == "detect":
        from errorbudget.detect import run

        run(args.held_out)
    elif args.command == "coarsen":
        from errorbudget.degrade import labels_against_themselves, table
        from errorbudget.record import recorded

        for section in args.sections:
            done = recorded(
                file_name(f"coarsen-{section}", args.length),
                ["errorbudget", "coarsen", section, *_length_words(args)],
                lambda section=section: {
                    **labels_against_themselves(section, **_length_kwargs(args)),
                    "length": args.length,
                },
            )
            print(table(done["result"]))
    elif args.command == "coarsen-read":
        from errorbudget import coarse_reading
        from errorbudget.record import recorded

        def read_and_set_beside() -> dict:
            if args.retrained:  # a model that cannot be taken stops the run before the long reading
                coarse_reading.retrained_models(args.sections)
            found = coarse_reading.run(args.sections, **_length_kwargs(args))
            result = {**found, "length": args.length}
            if args.retrained:
                result["retrained"] = coarse_reading.run_retrained(
                    args.sections, found, **_length_kwargs(args)
                )
            return result

        done = recorded(
            file_name("coarsen-read", args.length, args.retrained),
            [
                "errorbudget",
                "coarsen-read",
                *args.sections,
                *_length_words(args),
                *(["--retrained"] if args.retrained else []),
            ],
            read_and_set_beside,
        )
        print(coarse_reading.table(done["result"]))
        if args.retrained:
            print(coarse_reading.retrained_table(done["result"]["retrained"]))
    elif args.command == "read-conditions":
        if args.seed < 0:  # refused here, before anything is recorded
            print(f"the seed must be 0 or more, not {args.seed}", file=sys.stderr)
            return 1
        from errorbudget.coarse_reading import conditions_table, run_conditions
        from errorbudget.record import recorded

        done = recorded(
            file_name("conditions-read", args.length),
            [
                "errorbudget",
                "read-conditions",
                *args.sections,
                "--seed",
                str(args.seed),
                *_length_words(args),
            ],
            lambda: {
                **run_conditions(args.sections, args.seed, **_length_kwargs(args)),
                "length": args.length,
            },
        )
        print(conditions_table(done["result"]))
    elif args.command == "detect-conditions":
        from errorbudget import detection

        try:
            detection.check_request(args.sections, args.seed)  # before anything is read or recorded
            if args.layout_only:
                found = detection.run_detection(args.sections, args.seed, layout_only=True)
                print(detection.layout_text(found["layout"], found["plan"], args.seed))
                return 0
        except ValueError as refused:
            print(refused, file=sys.stderr)
            return 1
        from errorbudget.record import recorded

        done = recorded(
            detection.FILE,
            ["errorbudget", "detect-conditions", *args.sections, "--seed", str(args.seed)],
            lambda: detection.run_detection(args.sections, args.seed),
        )
        print(detection.table_text(done["result"]))
    elif args.command == "read-transitions":
        from errorbudget import coarse_reading, look_alikes
        from errorbudget.record import recorded

        if coarse_reading.REFUSED in args.sections:  # refused here, before anything is recorded
            print(
                f"the {coarse_reading.REFUSED} section is not read for how types turn into each "
                "other: it sets no limit (docs/analysis-plan.md, section 2)",
                file=sys.stderr,
            )
            return 1
        if args.seed < 0:
            print(f"the seed must be 0 or more, not {args.seed}", file=sys.stderr)
            return 1
        done = recorded(
            "transitions",
            ["errorbudget", "read-transitions", *args.sections, "--seed", str(args.seed)],
            lambda: coarse_reading.run_transitions(
                args.sections, args.seed, kinds=look_alikes.tile_kinds
            ),
        )
        print(coarse_reading.transitions_table(done["result"]))
    elif args.command == "look-alikes":
        from errorbudget import look_alikes
        from errorbudget.coarse_reading import REFUSED

        if REFUSED in args.sections:  # refused here, before any tile is opened or recorded
            print(
                f"the {REFUSED} section is not read for look-alikes: it sets no limit "
                "(docs/analysis-plan.md, section 2)",
                file=sys.stderr,
            )
            return 1
        if args.layout_only:
            try:
                lines = []
                for section in args.sections:
                    lines += look_alikes.layout_lines(look_alikes.layout(section))
                    whole = look_alikes.whole_picture(section)
                    lines += look_alikes.whole_picture_lines(whole)
                    print(look_alikes.split_words(whole), file=sys.stderr)
            except (ValueError, FileNotFoundError) as refusal:
                print(refusal, file=sys.stderr)
                return 1
            print("\n".join(lines))
            return 0
        from errorbudget.record import recorded

        done = recorded(
            "look-alikes",
            ["errorbudget", "look-alikes", *args.sections],
            lambda: look_alikes.run(args.sections),
        )
        print(look_alikes.table(done["result"]))
    elif args.command == "result-tables":
        from pathlib import Path

        from errorbudget import paths
        from errorbudget.coarse_reading import TABLE_NAMES, marked, result_tables

        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and out.is_relative_to(Path(paths.RESULTS).resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        try:
            made = result_tables()
        except FileNotFoundError as missing:
            print(missing, file=sys.stderr)
            return 1
        shown = marked({n: made[n] for n in TABLE_NAMES if args.only is None or n in args.only})
        if out is None:
            sys.stdout.write(shown)
        else:
            out.write_text(shown, encoding="utf-8", newline="\n")
    elif args.command == "limits":
        from errorbudget import limits as rule_

        try:
            found, sources = rule_.load()
            shown = rule_.printed(found)
            made = rule_.limits_file(found, sources) if args.record else None
        except (FileNotFoundError, ValueError) as refused:
            print(refused, file=sys.stderr)
            return 1
        print(shown)
        if made is not None:
            from errorbudget.record import recorded

            recorded("limits", ["errorbudget", "limits", "--record"], lambda: made)
    elif args.command == "imaging-request":
        from pathlib import Path

        from errorbudget import limits as rule_
        from errorbudget import paths

        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and out.is_relative_to(Path(paths.RESULTS).resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        try:
            shown = rule_.request_text(rule_.load()[0])
        except (FileNotFoundError, ValueError) as refused:
            print(refused, file=sys.stderr)
            return 1
        if out is None:
            sys.stdout.write(shown)
        else:
            out.write_text(shown, encoding="utf-8", newline="\n")
    elif args.command == "accept":
        from pathlib import Path

        from errorbudget import accept as arrival_

        try:
            made = arrival_.check_image(args.image, args.nm_per_px, args.limits)
        except (OSError, ValueError, KeyError) as refused:
            print(f"{args.image}: {refused}", file=sys.stderr)
            return 1
        print(arrival_.report(made))
        if args.record:
            from errorbudget.record import recorded

            recorded(
                f"accept-{Path(args.image).stem}",
                [
                    "errorbudget",
                    "accept",
                    Path(args.image).name,
                    *(["--nm-per-px", f"{args.nm_per_px:g}"] if args.nm_per_px else []),
                    "--record",
                ],
                lambda: made,
            )
        return 0 if made["verdict"] == "accepted" else 2
    elif args.command == "nmc811":
        from errorbudget import nmc811

        try:
            if args.layout_only:
                print("\n".join(nmc811.layout_lines(nmc811.layout())))
                return 0
            if args.seed < 0:
                raise ValueError(f"the seed must be 0 or more, not {args.seed}")
            loaded = nmc811.load()  # refused here, before anything is recorded
        except (OSError, ValueError, KeyError) as refused:
            print(refused, file=sys.stderr)
            return 1
        from errorbudget.record import recorded

        done = recorded(
            nmc811.FILE,
            ["errorbudget", "nmc811", "--seed", str(args.seed)],
            lambda: nmc811.run(loaded, args.seed),
        )
        print(nmc811.accept_text(done["result"]["accept"]))
        print(nmc811.printed(done["result"]))
    elif args.command == "accept-baseline":
        from errorbudget import accept as arrival_
        from errorbudget.record import recorded

        refused = [s for s in args.sections if s not in arrival_.LIMIT_SECTIONS]
        if refused:  # refused here, before anything is read or recorded
            print(
                f"{', '.join(refused)}: only {' and '.join(arrival_.LIMIT_SECTIONS)} set a limit "
                "for imaging (docs/analysis-plan.md, section 2); the stored section sets none",
                file=sys.stderr,
            )
            return 1
        recorded(
            arrival_.BASELINE_FILE,
            ["errorbudget", "accept-baseline", *args.sections],
            lambda: arrival_.baseline(args.sections),
        )
        print(f"wrote {arrival_.BASELINE_FILE}.json for {' and '.join(args.sections)}")
    elif args.command == "surface":
        from pathlib import Path

        from errorbudget import paths, surface
        from errorbudget.record import recorded

        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and out.is_relative_to(Path(paths.RESULTS).resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        try:  # refused here, before anything is recorded
            found = surface.run()
        except (FileNotFoundError, ValueError) as refused:
            print(refused, file=sys.stderr)
            return 1
        if args.record:
            recorded("surface", ["errorbudget", "surface", "--record"], lambda: found)
        shown = surface.markdown(found)
        if out is None:
            sys.stdout.write(shown)
        else:
            out.write_text(shown, encoding="utf-8", newline="\n")
    elif args.command == "budget":
        from errorbudget import budget
        from errorbudget.record import recorded

        done = recorded(
            file_name(f"budget-{args.section}", args.length),
            [
                "errorbudget",
                "budget",
                args.section,
                "--width",
                str(args.width),
                "--top",
                str(args.top),
                "--bottom",
                str(args.bottom),
                "--share",
                str(args.share),
                "--seeds",
                *(str(seed) for seed in args.seeds),
                *_length_words(args),
            ],
            lambda: budget.run(
                args.section,
                args.width,
                args.top,
                args.bottom,
                args.share,
                args.seeds,
                **_length_kwargs(args),
            ),
        )
        print(done["result"]["table"])
    elif args.command == "length-check":
        from errorbudget.length_check import compare, table
        from errorbudget.record import recorded

        done = recorded(
            "length-check",
            ["errorbudget", "length-check", *args.sections],
            lambda: {section: compare(section) for section in args.sections},
        )
        for section in args.sections:
            print(table(done["result"][section]))
    elif args.command == "map":
        from errorbudget.crops import map_section
        from errorbudget.record import recorded

        recorded(
            f"map-{args.section}",
            [
                "errorbudget",
                "map",
                args.section,
                "--seed",
                str(args.seed),
                "--size",
                str(args.size),
            ],
            lambda: map_section(args.section, args.seed, args.size),
        )
    elif args.command == "draw-map":
        from errorbudget.rarity import refuse_kept_aside, run, summary

        try:
            refuse_kept_aside(args.section)
        except ValueError as refusal:
            print(refusal, file=sys.stderr)
            return 1
        print(summary(run(args.section, args.share, args.seed)["result"]))
    elif args.command == "pick":
        from errorbudget.crops import pick
        from errorbudget.record import recorded

        done = recorded(
            "pick",
            ["errorbudget", "pick", "--plan", args.plan, "--out", args.out],
            lambda: pick(args.plan, args.out),
        )
        print(f"{done['result']['exported']} crops written under {args.out}")
    elif args.command == "plan":
        from errorbudget.plan import plan
        from errorbudget.record import recorded

        done = recorded(
            "plan",
            [
                "errorbudget",
                "plan",
                "--crops",
                str(args.crops),
                "--coatings",
                *args.coatings,
                "--sections",
                *args.sections,
                "--seed",
                str(args.seed),
            ],
            lambda: plan(args.crops, args.coatings, args.sections, args.seed),
        )["result"]
        print(
            f"chosen: cut at {done['chosen']['cuts_at']}, {done['chosen']['allocation']}; "
            f"worst relative standard error {done['worst_rse_any']:.3f}"
        )
    elif args.command == "correct":
        from errorbudget.correct import correct_section, table
        from errorbudget.record import recorded

        command = [
            "errorbudget",
            "correct",
            args.section,
            "--k",
            str(args.k),
            "--labels",
            args.labels,
            "--key",
            args.key,
            "--method",
            args.method,
        ]
        if args.method == "rescaled-bootstrap":
            command += ["--seed", str(args.seed), "--draws", str(args.draws)]
        done = recorded(
            f"correct-{args.section}",
            command,
            lambda: correct_section(
                args.section,
                args.k,
                args.labels,
                args.key,
                method=args.method,
                seed=args.seed,
                draws=args.draws,
            ),
        )
        print(table(done["result"]))
    elif args.command == "coverage":
        from errorbudget.coverage import run, summary

        print(
            summary(
                run(
                    args.population,
                    args.crops,
                    args.k,
                    args.method,
                    args.repeats,
                    args.seed,
                    cuts_at=args.cuts,
                    allocation=args.allocation,
                    draws=args.draws,
                    coating=args.coating,
                )["result"]
            )
        )
    elif args.command == "label-draws":
        from errorbudget import choose as drawing

        if args.layout_only:
            try:
                counts = None if args.crops is None else (args.crops,)
                lines = drawing.layout_lines(drawing.layout(args.section, counts))
            except (ValueError, FileNotFoundError) as refusal:
                print(refusal, file=sys.stderr)
                return 1
            print("\n".join(lines))
            return 0
        lacking = [n for n in ("k", "method", "repeats", "seed") if getattr(args, n) is None]
        if lacking:
            parser.error("label-draws needs " + ", ".join(f"--{n}" for n in lacking))
        try:
            done = drawing.run(
                args.section,
                args.k,
                args.method,
                args.repeats,
                args.seed,
                args.crops,
                args.draws,
            )
        except (ValueError, FileNotFoundError) as refusal:
            print(refusal, file=sys.stderr)
            return 1
        print(drawing.summary(done["result"]))
    elif args.command == "section-verdicts":
        from errorbudget import choose as drawing

        costs = {
            "wrong_accept": args.cost_wrong_accept,
            "wrong_reject": args.cost_wrong_reject,
            "more_imaging": args.cost_more_imaging,
        }
        try:
            done = drawing.verdicts_run(args.files, costs)
        except ValueError as refusal:
            print(refusal, file=sys.stderr)
            return 1
        print(drawing.verdicts_summary(done["result"]))
    elif args.command == "label-tables":
        import json
        from pathlib import Path

        from errorbudget import paths, tables

        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and out.is_relative_to(Path(paths.RESULTS).resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        record = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if record.get("exit_code") != 0 or record.get("result") is None:
            print(f"{args.file} is not the record of a finished run", file=sys.stderr)
            return 1
        shown = tables.markdown(record["result"])
        if out is None:
            sys.stdout.write(shown)
        else:
            out.write_text(shown, encoding="utf-8", newline="\n")
    elif args.command == "readout-tables":
        import json
        from pathlib import Path

        from errorbudget import paths, readout

        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and out.is_relative_to(Path(paths.RESULTS).resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        record = json.loads(Path(args.file).read_text(encoding="utf-8"))
        beside = (
            None
            if args.beside is None
            else json.loads(Path(args.beside).read_text(encoding="utf-8"))
        )
        try:
            shown = readout.markdown(record, beside)
        except ValueError as refusal:
            print(refusal, file=sys.stderr)
            return 1
        if out is None:
            sys.stdout.write(shown)
        else:
            out.write_text(shown, encoding="utf-8", newline="\n")
    elif args.command == "shifted-verdicts":
        from errorbudget import shifted

        if args.layout_only:
            try:
                lines = shifted.layout_lines(shifted.layout(args.sections))
            except (ValueError, FileNotFoundError) as refusal:
                print(refusal, file=sys.stderr)
                return 1
            print("\n".join(lines))
            return 0
        lacking = [n for n in ("k", "method", "repeats", "seed") if getattr(args, n) is None]
        if lacking:
            parser.error("shifted-verdicts needs " + ", ".join(f"--{n}" for n in lacking))
        try:
            done = shifted.run(
                args.sections, args.k, args.method, args.repeats, args.seed, args.recorded
            )
        except (ValueError, FileNotFoundError) as refusal:
            print(refusal, file=sys.stderr)
            return 1
        print(shifted.summary(done["result"]))
        if not done["result"]["reproduces"]["same"]:
            for line in done["result"]["reproduces"]["differences"]:
                print(line, file=sys.stderr)
            return 2
    elif args.command == "shifted-tables":
        import json
        from pathlib import Path

        from errorbudget import paths, shifted

        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and out.is_relative_to(Path(paths.RESULTS).resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        try:
            shown = shifted.markdown(json.loads(Path(args.file).read_text(encoding="utf-8")))
        except (ValueError, OSError) as refusal:
            print(f"{args.file}: {refusal}", file=sys.stderr)
            return 1
        if out is None:
            sys.stdout.write(shown)
        else:
            out.write_text(shown, encoding="utf-8", newline="\n")
    elif args.command == "prediction-1":
        from errorbudget import prediction1

        words = ["errorbudget", "prediction-1"]
        if args.results is not None:
            words += ["--results", args.results]
        try:
            done = prediction1.run(args.results, words)
        except (FileExistsError, FileNotFoundError, ValueError) as refused:
            print(refused, file=sys.stderr)
            return 1
        print(prediction1.table(done["result"]))
    elif args.command == "prediction-1-tables":
        from pathlib import Path

        from errorbudget import paths, prediction1
        from errorbudget.coarse_reading import marked

        folder = Path(paths.RESULTS if args.results is None else args.results)
        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and out.is_relative_to(folder.resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        try:
            made = prediction1.tables(prediction1.read_result(folder))
        except (FileNotFoundError, ValueError) as refused:
            print(refused, file=sys.stderr)
            return 1
        shown = marked(made)
        if out is None:
            sys.stdout.write(shown)
        else:
            out.write_text(shown, encoding="utf-8", newline="\n")
    elif args.command == "cell-tables" or args.command == "budget-tables":
        import json
        from pathlib import Path

        from errorbudget import paths
        from errorbudget.coarse_reading import marked

        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and out.is_relative_to(Path(paths.RESULTS).resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        if args.command == "cell-tables":
            from errorbudget import cell, tables

            path = Path(paths.RESULTS / "cell-score.json" if args.file is None else args.file)
        else:
            from errorbudget import budget

            path = Path(args.file)
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if args.command == "cell-tables":
                made = tables.cell_tables(cell.read_score_file(record, path.name))
            else:
                made = {
                    budget.table_marker(args.section, args.length): budget.recorded_table(
                        record, args.section, args.length, path.name
                    )
                }
        except (OSError, ValueError, KeyError) as refused:
            print(
                f"{path.name}: {refused}" if isinstance(refused, KeyError) else refused,
                file=sys.stderr,
            )
            return 1
        shown = marked(made)
        if out is None:
            sys.stdout.write(shown)
        else:
            out.write_text(shown, encoding="utf-8", newline="\n")
    elif args.command in ("front-page-text", "front-page-figure"):
        from pathlib import Path

        from errorbudget import front, paths

        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and out.is_relative_to(Path(paths.RESULTS).resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        try:
            files = front.read_files()
            if args.command == "front-page-text":
                shown = front.front_page_text(files)
            else:
                shown = front.front_page_figure(files["verdicts"])
        except (OSError, ValueError, KeyError) as refused:
            print(
                f"{refused}"
                if not isinstance(refused, KeyError)
                else f"a field is missing: {refused}",
                file=sys.stderr,
            )
            return 1
        if args.command == "front-page-text":
            if out is None:
                sys.stdout.write(shown)
            else:
                out.write_text(shown, encoding="utf-8", newline="\n")
        else:
            out.write_bytes(shown)
    elif args.command == "demo-data":
        from pathlib import Path

        from errorbudget import demo_data, paths

        out = Path(args.out).resolve()
        if out.is_relative_to(Path(paths.RESULTS).resolve()) or demo_data.script_path(
            out
        ).is_relative_to(Path(paths.RESULTS).resolve()):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        try:
            written = demo_data.write(out)
        except (OSError, ValueError, KeyError) as refused:
            print(
                f"{refused}"
                if not isinstance(refused, KeyError)
                else f"a field is missing: {refused}",
                file=sys.stderr,
            )
            return 1
        for path in written:
            print(f"wrote {path}")
    elif args.command == "report-text":
        from pathlib import Path

        from errorbudget import paths, report

        folder = Path(paths.RESULTS if args.results is None else args.results)
        out = None if args.out is None else Path(args.out).resolve()
        if out is not None and any(
            out.is_relative_to(Path(where).resolve()) for where in (paths.RESULTS, folder)
        ):
            print(
                f"{args.out} is inside the results folder; name a file outside it", file=sys.stderr
            )
            return 1
        unknown = [n for n in args.only or () if n not in report.BLOCK_NAMES]
        if unknown:
            print(f"no such block: {', '.join(unknown)}", file=sys.stderr)
            return 1
        made, bad = report.blocks(folder, args.only)
        shown = report.marked(made)
        if out is None:
            sys.stdout.write(shown)
        else:
            out.write_text(shown, encoding="utf-8", newline="\n")
        for name in bad:
            print(f"{name}: {made[name]}", file=sys.stderr)
        return 1 if bad else 0
    elif args.command == "closing-check":
        from errorbudget import closing

        return closing.command(args.out)
    elif args.command == "cell-timing":
        from errorbudget.cell import timing
        from errorbudget.record import recorded

        done = recorded("cell-timing", ["errorbudget", "cell-timing"], timing)
        for line in done["result"]["runs"]:
            print(line)
    elif args.command == "fresh-clone-timing":
        from pathlib import Path

        from errorbudget import fresh_clone

        try:
            done = fresh_clone.run(args.address, Path(args.folder), level_2=args.level_2)
        except (OSError, ValueError) as refused:
            print(refused, file=sys.stderr)
            return 1
        print(fresh_clone.summary(done["result"]))
        return done["exit_code"]
    elif args.command == "cell-score":
        from errorbudget import cell
        from errorbudget.record import recorded

        trial = (args.loadings, args.resistances) != (CELL_LOADINGS, CELL_RESISTANCES)
        words = ["errorbudget", "cell-score"]
        if args.loadings != CELL_LOADINGS:
            words += ["--loadings", str(args.loadings)]
        if args.resistances != CELL_RESISTANCES:
            words += ["--resistances", str(args.resistances)]
        done = recorded(
            "cell-score-trial" if trial else "cell-score",
            words,
            lambda: cell.grid(args.loadings, args.resistances),
            exit_code_of=lambda result: int(result["too_many_failed"]),
        )
        return _cell_score_report(done["result"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
