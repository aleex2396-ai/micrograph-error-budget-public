"""The data file of the demo page (`docs/demo/index.html`), made from recorded results files.

`errorbudget demo-data --out docs/demo/data.json` reads four recorded files and writes one small
table; the page only looks a row up in it. Nothing is worked out in the browser, and nothing is
worked out here that a table of a page does not already work out: each part is made by the code
that makes the table of the page that shows it.

- `coarsen-read.json`: for each pixel size read, each crack type and each measure, the ratio to full
  sharpness and whether it holds within the band, the two sections added first and the ratio made
  on the sum, as the limits of docs/image-quality.md are made (`limits._pixel_over`); the ratio is
  written as the pages write it (two decimals, `coarse_reading.two`).
- the `k` 0 file of `section-verdicts`: for the pair initial and cycled, each class and each number
  of crops, at each tolerance, the share of the repeats that give each of the three answers, as the
  table "verdicts between sections, over the repeats" writes it (`tables._percent`). Only the
  verdicts of that pair are taken.
- `budget-initial.json` and `budget-cycled.json`: the line "area imaged" of each table, as the
  budget's own table (`result.table`) holds it, and the number of blocks (`budget._plural`). The
  line is shown as recorded and fixed; the page does not change it.

Nothing of the stored section is used: its entries in the two shared files are dropped and
`budget-stored.json` is never opened; the readings and the budgets are taken for the initial and the
cycled section only, the verdicts of the stored section are left out, and the output is refused if
the word "stored" is in it. The file is written as JSON (`render`) and, beside it, as the same
text assigned to one name (`render_script`), because a page opened from a file cannot fetch a JSON
file, only load a script. Nothing is written into the results folder and no model, image or
simulation is used.
"""

import json
from pathlib import Path

from errorbudget import budget, choose, coarse_reading, cracks, limits, paths, tables
from errorbudget.coarse_reading import BAND, TOGETHER, TYPE_NAMES, two
from errorbudget.front import _finished
from errorbudget.measure import DEFAULT_LENGTH

PIXEL_FILE = coarse_reading.SCORED_FILE
VERDICTS_FILE = "section-verdicts-k0-log-t-initial-cycled-stored.json"
BUDGET_FILES = {section: f"budget-{section}.json" for section in TOGETHER}
KEPT_ASIDE = "stored"
PAIR = list(TOGETHER)
CLASS_ORDER = (*cracks.CLASSES, "any")
ANSWERS = ("real difference", "no difference that matters", "cannot tell")
AREA_LINE = budget.NAME_AREA
MEASURE_WORDS = coarse_reading.MEASURE_WORDS
SCRIPT_NAME = "DEMO_DATA"
"""The name the script file assigns the table to; the page reads it."""


def _read(folder: Path, name: str) -> dict:
    path = folder / name
    if not path.is_file():
        raise FileNotFoundError(f"no results file {name} in {folder}")
    return json.loads(path.read_text(encoding="utf-8"))


def _source(record: dict) -> dict:
    return {"commit": record.get("commit"), "output_sha256": record.get("output_sha256")}


# ---------------------------------------------------------------- pixel size


def pixel_part(result: dict) -> dict:
    """Rows of the ratio to full sharpness and the answer "holds", for every pixel size read, crack
    type and measure, the initial and cycled sections added first. The stored section's entry is
    dropped before anything is made from it."""
    wanted = result.get("length", DEFAULT_LENGTH)
    if wanted != DEFAULT_LENGTH:
        raise ValueError(f"{PIXEL_FILE} was read with the length {wanted}, not {DEFAULT_LENGTH}")
    found = {**result, "sections": {s: result["sections"][s] for s in TOGETHER}}
    over = limits._pixel_over(found, TOGETHER)["sizes"]
    sizes = limits._pixel_sizes(found)
    rows = []
    for size in sizes:
        for crack in cracks.CLASSES:
            for measure in coarse_reading.MEASURES:
                cell = over[size][crack][measure]
                rows.append(
                    {
                        "pixel_nm": size,
                        "crack": TYPE_NAMES[crack],
                        "measure": MEASURE_WORDS[measure],
                        "ratio": "n/a" if cell["ratio"] is None else two(cell["ratio"]),
                        "holds": cell["holds"],
                    }
                )
    return {
        "sizes": sizes,
        "cracks": [TYPE_NAMES[c] for c in cracks.CLASSES],
        "measures": [MEASURE_WORDS[m] for m in coarse_reading.MEASURES],
        "band": f"{BAND[0]:g} to {BAND[1]:g}",
        "rows": rows,
    }


# ---------------------------------------------------------------- labels


def _is_pair(verdict: dict) -> bool:
    return verdict["sections"] == PAIR


def labels_part(result: dict) -> dict:
    """Rows of the share of repeats giving each answer, for the pair initial and cycled: each class
    at each number of crops and each tolerance. Verdicts of any pair with the stored section are
    left out. The shares are written as the table writes them, by `tables._percent`."""
    if result.get("k") != 0:
        raise ValueError(f"{VERDICTS_FILE} was not made with k 0")
    keys = [format(t, "g") for t in result["tolerances"]]
    names = [tables._tolerance_name(k) for k in keys]
    rows = []
    for verdict in result["verdicts"]:
        if KEPT_ASIDE in verdict["sections"] or not _is_pair(verdict):
            continue
        for key, name in zip(keys, names, strict=True):
            shares = verdict["over_repeats"]["shares"][key]
            rows.append(
                {
                    "crops": str(verdict["crops"][0]),
                    "crops_each": f"{verdict['crops'][0]}, {verdict['crops'][1]}",
                    "class": tables.NAMES[verdict["class"]],
                    "tolerance": name,
                    "shares": [tables._percent(shares[a]) for a in ANSWERS],
                }
            )
    crops = list(dict.fromkeys(r["crops"] for r in rows))
    wanted = [str(choose.SCORED_CROPS["initial"]), *(str(n) for n in choose.MORE_CROPS)]
    if crops != wanted:
        raise ValueError(f"{VERDICTS_FILE} holds crops {crops} for the pair, not {wanted}")
    return {
        "repeats": str(result["repeats"]),
        "answers": list(ANSWERS),
        "crops": crops,
        "classes": [tables.NAMES[c] for c in CLASS_ORDER],
        "tolerances": names,
        "rows": rows,
    }


# ---------------------------------------------------------------- image area


def area_cells(table: str) -> list[dict]:
    """The line "area imaged" of each measurement of a budget's table, as the table writes it: for
    each measurement the label of the line, and its cell under each crack class (named as the pixel
    rows name it)."""
    found = []
    measure = None
    head: list[str] = []
    for line in table.splitlines():
        if line.startswith("### "):
            measure = line[4:].strip().lower()
        elif line.startswith("| Line |"):
            head = [c.strip() for c in line.strip("|").split("|")][1:]
        elif line.startswith(f"| {AREA_LINE} ("):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            found += [
                {"measure": measure, "line": cells[0], "crack": TYPE_NAMES[crack], "share": cell}
                for crack, cell in zip(head, cells[1:], strict=True)
            ]
    if not found:
        raise ValueError(f"no line {AREA_LINE!r} in the table")
    return found


def area_part(records: dict[str, dict]) -> dict:
    """The area-imaged line and the number of blocks of the budget of each of the two sections."""
    rows = []
    blocks = {}
    for section in TOGETHER:
        record = records[section]
        text = budget.recorded_table(record, section, DEFAULT_LENGTH, BUDGET_FILES[section])
        blocks[section] = budget._plural(record["result"]["blocks"], "block")
        rows += [{"section": section, **cell} for cell in area_cells(text)]
    return {
        "sections": list(TOGETHER),
        "blocks": blocks,
        "line": rows[0]["line"],
        "measures": list(dict.fromkeys(r["measure"] for r in rows)),
        "cracks": list(dict.fromkeys(r["crack"] for r in rows)),
        "rows": rows,
    }


# ---------------------------------------------------------------- the file


def build(folder: Path | None = None) -> dict:
    """The table of the demo page, from the four recorded files in the folder (default: the
    project's results folder). A file that is missing, or the record of a run that did not finish
    or was changed after it was written, is refused. Reads only; writes nothing."""
    where = Path(paths.RESULTS if folder is None else folder)
    pixel = _read(where, PIXEL_FILE)
    verdicts = _read(where, VERDICTS_FILE)
    budgets = {s: _read(where, name) for s, name in BUDGET_FILES.items()}
    made = {
        "sources": {
            name: _source(record)
            for name, record in (
                (PIXEL_FILE, pixel),
                (VERDICTS_FILE, verdicts),
                *((BUDGET_FILES[s], budgets[s]) for s in TOGETHER),
            )
        },
        "pixel": pixel_part(_finished(pixel, PIXEL_FILE)),
        "labels": labels_part(_finished(verdicts, VERDICTS_FILE)),
        "area": area_part(budgets),
    }
    if KEPT_ASIDE in json.dumps(made["pixel"]) + json.dumps(made["labels"]) + json.dumps(
        made["area"]
    ):
        raise ValueError("the stored section is kept aside: nothing of it goes on the page")
    return made


def render(made: dict) -> str:
    """The table as the JSON file holds it: sorted keys, one space of indent, a final newline."""
    return json.dumps(made, indent=1, sort_keys=True, ensure_ascii=True) + "\n"


def render_script(made: dict) -> str:
    """The same table assigned to one name, for the page to load as a script."""
    return f"window.{SCRIPT_NAME} = {render(made).rstrip()};\n"


def script_path(out: Path) -> Path:
    """The script file beside a JSON file: the same name with the ending `.js`."""
    return out.with_suffix(".js")


def write(out: Path, folder: Path | None = None) -> list[Path]:
    """Write the JSON file and the script beside it; return the two paths. The folder of the
    recorded files is never written to (the command refuses a path inside it)."""
    made = build(folder)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(made), encoding="utf-8", newline="\n")
    script = script_path(out)
    script.write_text(render_script(made), encoding="utf-8", newline="\n")
    return [out, script]
