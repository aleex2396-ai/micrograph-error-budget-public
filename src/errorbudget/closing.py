"""The closing check: does every reported number still trace to a recorded run, and is every table
on every page what the recorded files give?

It scores nothing and runs no scoring step. Each prediction was scored once (the analysis plan,
section 10), and the code of a scoring step may have changed since its score, so running one again
could give another figure. This module reads files and Git, calls the functions that print a table
from a recorded file, and writes nothing into the results folder. What it checks:

1. Each `*.json` directly under the results folder against its own record: if it holds the
   recorder's fields (`RECORDER_FIELDS`) its exit code is 0 and the hash of its `result`
   (`record.output_hash`) is its `output_sha256`. A file without them is listed as having no
   record. A file the recorder set aside (a time stamp in its name) is listed, and the file that
   names it in `set_aside` or `set_aside_at_end` must be there.
2. Each `results/runs/*.run.json` against its outputs: it says finished, exit code 0, its tree was
   clean when it started, each output is there with the SHA-256 it records, and its commit is in
   the history of the checked-out commit.
3. Every marked block on every page, and the two pages that are one command's whole output,
   rebuilt by the command that makes it from the recorded files and compared byte for byte. A
   block that no maker makes is a failure.
4. Every file under `results/` that a page names is there and is recorded.

The makers are in one dictionary, `registry()`, keyed by the page, the kind of marker and the name
of the block, so that a table cannot be on a page without a maker (a test holds the two equal).
"""

import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from pathlib import Path, PurePosixPath

from errorbudget import paths
from errorbudget.record import output_hash

ROOT = Path(__file__).resolve().parents[2]
"""The checkout: the pages are read from here."""
REPOSITORY = ROOT
"""The folder whose Git history a run record's commit must be in."""

RECORDER_FIELDS = ("commit", "command", "start", "end", "exit_code", "output_sha256", "result")
"""What `record.recorded` writes into every results file it makes."""
RUN_RECORD_FIELDS = ("status", "exit_code", "outputs", "tree_clean_at_start", "commit")
"""The fields of a run record this command reads; `docs/checks.md` says what each means."""
HELD_BACK = ("blind", "practice")
"""Folders of the results folder that this command never opens, even to look for a file."""
BEFORE_RECORDS = "written before records existed"
CITABLE = (".json", ".npz", ".pt", ".log", ".md", ".svg", ".csv")
NO_RESULTS = (
    "nothing to check against; every table is checked only by the tests that skip without data"
)

STAMP = re.compile(r"\.\d{8}T\d{6}")
BLOCK = re.compile(
    r"<!-- (table|text|front|demo table): ([^\n]+?) -->\n(.*?)\n<!-- end \1 -->", re.S
)
OPEN = re.compile(r"<!-- (table|text|front|demo table): ([^\n]+?) -->")
CITED = re.compile(r"results/([A-Za-z0-9_.+\-/<>*{}]+)")

Key = tuple[str, str, str]  # the page, the kind of marker, the name of the block
Maker = Callable[["Context"], str]


@dataclass
class Part:
    """What one check found: its failures (each a sentence), how many it checked, and its lists."""

    count: int = 0
    failures: list[str] = field(default_factory=list)
    recorded: set[str] = field(default_factory=set)
    no_record: list[str] = field(default_factory=list)
    set_aside: list[str] = field(default_factory=list)
    outputs: dict[str, str] = field(default_factory=dict)
    pairs: list[str] = field(default_factory=list)
    first_version: list[str] = field(default_factory=list)
    not_opened: list[str] = field(default_factory=list)
    whole: int = 0
    superseded: list[str] = field(default_factory=list)


class Context:
    """The results folder, and what a maker has already read from it (each only once)."""

    def __init__(self, results: Path):
        self.results = Path(results)
        self._memo: dict = {}

    def get(self, key, build: Callable[[Path], object]):
        if key not in self._memo:
            try:
                self._memo[key] = (True, build(self.results))
            except Exception as error:  # the same refusal is given to each block that needs it
                self._memo[key] = (False, error)
        ok, value = self._memo[key]
        if not ok:
            raise value
        return value


# ---------------------------------------------------------------- 1. each results file


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_results_files(results: Path) -> Part:
    """Each `*.json` directly under the results folder against its own record."""
    part = Part()
    loaded: dict[str, object] = {}
    files = sorted(Path(results).glob("*.json"))
    names = {p.name for p in files}
    for path in files:
        part.count += 1
        try:
            loaded[path.name] = _json(path)
        except (OSError, ValueError) as error:
            part.failures.append(f"results/{path.name} cannot be read as JSON: {error}")

    def aside_by(d) -> list[str]:
        """The names a record says it set aside, at its start and at its end."""
        if not isinstance(d, dict):
            return []
        found = [d["set_aside"]] if isinstance(d.get("set_aside"), str) else []
        at_end = d.get("set_aside_at_end")
        if isinstance(at_end, list):
            found += [n for n in at_end if isinstance(n, str)]
        return found

    named = {n for d in loaded.values() for n in aside_by(d)}
    for name, data in loaded.items():
        stamped = bool(STAMP.search(name))
        for target in aside_by(data):
            if target not in names:
                part.failures.append(
                    f"results/{name} says it set aside results/{target}, which is not there"
                )
        has = isinstance(data, dict) and all(f in data for f in RECORDER_FIELDS)
        if stamped:
            part.set_aside.append(name)
            if name not in named:
                part.failures.append(
                    f"results/{name} was set aside by the recorder (its name carries a time "
                    "stamp) but no file names it in `set_aside` or `set_aside_at_end`"
                )
            if not has:
                continue
            # a file set aside by the recorder holds the same fields: it is checked as any other
        elif not has:
            part.no_record.append(name)
            continue
        good = True
        if data["exit_code"] != 0:
            good = False
            part.failures.append(
                f"results/{name} records a run that ended with exit code {data['exit_code']}: "
                "a failed or cut-short run is not a result"
            )
        if output_hash(data["result"]) != data["output_sha256"]:
            good = False
            part.failures.append(
                f"results/{name}: the hash of its `result` is not its recorded `output_sha256`, "
                "so the result was changed after it was written"
            )
        if good:
            part.recorded.add(name)
    return part


# ---------------------------------------------------------------- 2. each run record


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _names(text: str, name: str) -> bool:
    return re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w-])(?!\.\w)", text) is not None


class History:
    """Whether a commit is in the history of the checked-out commit, asked of Git once for each."""

    def __init__(self, repository: Path):
        self.repository = Path(repository)
        self._known: dict[str, bool] = {}
        self.unreadable = self._git("rev-parse", "--verify", "HEAD").returncode != 0

    def _git(self, *words: str) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                ["git", "-C", str(self.repository), *words],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            return subprocess.CompletedProcess(words, 128, "", str(error))

    def holds(self, commit: str) -> bool:
        if commit not in self._known:
            done = self._git("merge-base", "--is-ancestor", commit, "HEAD")
            self._known[commit] = done.returncode == 0
        return self._known[commit]


def _when(record: dict):
    try:
        return datetime.fromisoformat(record["end"])
    except (KeyError, TypeError, ValueError):
        return None


def _kept_as(path: Path, wanted: str) -> str | None:
    """The name of a file the recorder set aside from `path` (`<stem>.<end time><ext>`, with `-<n>`
    if that name was taken: `record._set_aside`) whose SHA-256 is `wanted`."""
    pattern = re.compile(
        rf"{re.escape(path.stem)}\.\d{{8}}T\d{{6}}[+-]\d{{4}}(-\d+)?{re.escape(path.suffix)}"
    )
    for other in sorted(path.parent.glob(f"{path.stem}.*{path.suffix}")):
        if pattern.fullmatch(other.name) and _sha256(other) == wanted:
            return other.name
    return None


def _holds_up(record: dict, history: History) -> bool:
    """Whether a record would itself pass the checks of its start: a clean tree and a full commit
    that is in the history (a later record that fails does not excuse an earlier output)."""
    clean = record.get("tree_clean_at_start", record.get("tree_clean"))
    commit = record.get("commit")
    return (
        clean is True
        and isinstance(commit, str)
        and re.fullmatch(r"[0-9a-f]{40}", commit) is not None
        and not history.unreadable
        and history.holds(commit)
    )


def _written_later(
    stem: str, relative: PurePosixPath, loaded: dict[str, dict], history: History
) -> bool:
    """Whether a later finished record (by its end time), which itself holds up, names the same
    output."""
    mine = _when(loaded[stem])
    for other, record in loaded.items():
        later = _when(record)
        if other == stem or mine is None or later is None or later <= mine:
            continue
        if record.get("status") != "finished" or record.get("exit_code") != 0:
            continue
        if not _holds_up(record, history):
            continue
        for entry in record.get("outputs", []):
            named = entry.get("path") if isinstance(entry, dict) else None
            if isinstance(named, str) and PurePosixPath(named.replace("\\", "/")) == relative:
                return not entry.get("missing")
    return False


def _output_failures(
    results: Path, stem: str, record: dict, part: Part, loaded: dict[str, dict], history: History
) -> list[str]:
    """What is wrong with the outputs of one record, and the outputs not opened or checked."""
    found: list[str] = []
    listed = record.get("outputs", [])
    if not isinstance(listed, list):
        return [f"results/runs/{stem}.run.json: its `outputs` is not a list"]
    for entry in listed:
        where = entry.get("path") if isinstance(entry, dict) else None
        if isinstance(entry, dict) and entry.get("missing"):
            found.append(
                f"results/runs/{stem}.run.json has the output {where} recorded as missing: "
                "the step did not write it"
            )
            continue
        if not isinstance(where, str) or not isinstance(entry.get("sha256"), str):
            found.append(f"results/runs/{stem}.run.json has an output with no path or no hash")
            continue
        relative = PurePosixPath(where.replace("\\", "/"))
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            found.append(
                f"results/runs/{stem}.run.json names the output {where}, which is outside the "
                "results folder: it is not opened"
            )
            continue
        if relative.parts[0] in HELD_BACK:
            part.not_opened.append(f"{stem}: {where}")
            continue
        path = Path(results).joinpath(*relative.parts)
        if not path.is_file():
            found.append(f"results/runs/{stem}.run.json: its output {where} is not there")
        elif _sha256(path) != entry["sha256"]:
            kept = _kept_as(path, entry["sha256"])
            if kept is not None and _written_later(stem, relative, loaded, history):
                part.superseded.append(f"superseded: {stem} wrote {where}, kept as {kept}")
                continue
            found.append(
                f"results/runs/{stem}.run.json: its output {where} has another SHA-256 than "
                "the one recorded, so the file was replaced or changed after the run"
            )
    return found


def check_run_records(results: Path, repository: Path, page_texts=()) -> Part:
    """Each `results/runs/*.run.json` against its outputs, its tree and its commit."""
    part = Part()
    history = History(repository)
    loaded: dict[str, dict] = {}
    for path in sorted((Path(results) / "runs").glob("*.run.json")):
        part.count += 1
        stem = path.name[: -len(".run.json")]
        try:
            found = _json(path)
        except (OSError, ValueError) as error:
            part.failures.append(f"results/runs/{path.name} cannot be read as JSON: {error}")
            continue
        if not isinstance(found, dict):
            part.failures.append(f"results/runs/{path.name} is not a record")
            continue
        loaded[stem] = found
    for stem, record in loaded.items():
        status, code = record.get("status"), record.get("exit_code")
        where = f"results/runs/{stem}.run.json"
        if status != "finished" or code != 0:
            again = loaded.get(f"{stem}-again", {})
            if (
                again.get("status") == "finished"
                and again.get("exit_code") == 0
                and any(_names(t, stem) and _names(t, f"{stem}-again") for t in page_texts)
            ):
                part.pairs.append(f"{stem}: run again as {stem}-again")
            elif status != "finished":
                part.failures.append(
                    f"{where}: its status is {status!r}, not 'finished'"
                    + ("" if code is None else f" (exit code {code})")
                )
            else:
                part.failures.append(f"{where}: its exit code is {code}, not 0")
            continue
        found = []
        clean = record.get("tree_clean_at_start")
        if clean is None and "tree_clean" in record:  # the first version of the script's name
            clean = record["tree_clean"]
            part.first_version.append(stem)
        if clean is None:
            found.append(f"{where} does not say whether the tree was clean when the step started")
        elif clean is not True:
            found.append(f"{where}: the step was started from a tree that was not a clean commit")
        commit = record.get("commit")
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
            found.append(f"{where} has no full commit")
        elif history.unreadable:
            found.append(
                f"{where}: its commit {commit[:7]} could not be looked for in the history, "
                f"because Git could not read it in {history.repository}"
            )
        elif not history.holds(commit):
            found.append(
                f"{where}: its commit {commit[:7]} is not in the history of the checked-out commit"
            )
        if "outputs" not in record:
            found.append(f"{where} has no outputs field")
        found += _output_failures(Path(results), stem, record, part, loaded, history)
        part.failures += found
        if not found:
            for entry in record.get("outputs", []):
                if isinstance(entry, dict) and "path" in entry:
                    named = entry["path"].replace("\\", "/")
                    if not any(
                        s.startswith(f"superseded: {stem} wrote {entry['path']},")
                        for s in part.superseded
                    ):
                        part.outputs[named] = stem
    return part


# ---------------------------------------------------------------- 3. every table rebuilt


def _pages(root: Path) -> list[str]:
    docs = sorted(p.name for p in (Path(root) / "docs").glob("*.md"))
    return [p for p in ["README.md", *(f"docs/{n}" for n in docs)] if (Path(root) / p).is_file()]


def page_blocks(root: Path) -> list[tuple[str, str, str, str]]:
    """Every marked block of the README and of `docs/*.md`: the page, the kind of marker (`table`,
    `text`, `front` or `demo table`), the name, and the text between the markers."""
    found = []
    for page in _pages(root):
        text = (Path(root) / page).read_text(encoding="utf-8")
        found += [(page, kind, name, body) for kind, name, body in BLOCK.findall(text)]
    return found


def _first_difference(made: str, on_page: str) -> int:
    for at, (a, b) in enumerate(zip(made.splitlines(), on_page.splitlines(), strict=False), 1):
        if a != b:
            return at
    return min(len(made.splitlines()), len(on_page.splitlines())) + 1


def check_tables(
    root: Path, results: Path, registry: dict[Key, Maker], whole: dict[str, Callable]
) -> Part:
    """Each marked block of each page, and each whole page in `whole`, against its maker."""
    part = Part()
    context = Context(results)
    cannot: dict[tuple[str, str], list[str]] = {}
    seen: set[Key] = set()
    for page in _pages(root):
        text = (Path(root) / page).read_text(encoding="utf-8")
        closed = sorted((k, n) for k, n, _ in BLOCK.findall(text))
        opened = sorted(OPEN.findall(text))
        for kind, name in opened:
            if (kind, name) in closed:
                closed.remove((kind, name))
            else:
                part.failures.append(f"{page}: the {kind} {name!r} is opened and not closed")
    for page, kind, name, text in page_blocks(root):
        key = (page, kind, name)
        if key in seen:
            part.failures.append(f"{page}: the {kind} {name!r} is marked twice")
            continue
        seen.add(key)
        maker = registry.get(key)
        if maker is None:
            part.failures.append(f"{page}: no maker for this {kind}: {name!r}")
            continue
        try:
            made = maker(context)
        except Exception as error:
            cannot.setdefault((page, f"{type(error).__name__}: {error}"), []).append(name)
            continue
        part.count += 1
        if made != text:
            part.failures.append(
                f"{page}: the {kind} {name!r} is not what its maker gives from the recorded "
                f"files (the first difference is at line {_first_difference(made, text)})"
            )
    for page, maker in whole.items():
        path = Path(root) / page
        if not path.is_file():
            continue
        try:
            made = maker(context)
        except Exception as error:
            cannot.setdefault((page, f"{type(error).__name__}: {error}"), []).append("the page")
            continue
        part.count += 1
        part.whole += 1
        on_page = path.read_bytes().replace(b"\r\n", b"\n")
        if made != on_page:
            at = next(
                (i for i, (a, b) in enumerate(zip(made, on_page, strict=False)) if a != b), -1
            )
            at = min(len(made), len(on_page)) if at < 0 else at
            part.failures.append(
                f"{page}: the whole page is not what its maker gives from the recorded files "
                f"(the first difference is at byte {at})"
            )
    for (page, why), names in cannot.items():
        listed = ", ".join(repr(n) for n in names)
        part.failures.append(
            f"{page}: {len(names)} block(s) could not be rebuilt ({listed}): {why}"
        )
    return part


# ---------------------------------------------------------------- 4. the files a page cites


def _paragraphs(text: str) -> list[str]:
    return re.split(r"\n\s*\n", text)


def check_citations(root: Path, results: Path, recorded: set[str], by_run: dict[str, str]) -> Part:
    """Every file under `results/` that a page names is there, and a file directly under the
    results folder is recorded: by its own fields, by a run record that passes, or on its page as
    written before records existed."""
    part = Part()
    cited: dict[str, list[str]] = {}
    texts: dict[str, str] = {}
    for page in _pages(root):
        texts[page] = (Path(root) / page).read_text(encoding="utf-8")
        for name in CITED.findall(texts[page]):
            name = name.rstrip(".,;:")
            if any(c in name for c in "<>*{}") or "..." in name or name.endswith("-"):
                continue
            if not name.lower().endswith(CITABLE) or name.split("/")[0] in HELD_BACK:
                continue
            if page not in cited.setdefault(name, []):
                cited[name].append(page)
    for name, pages in sorted(cited.items()):
        part.count += 1
        by = ", ".join(pages)
        if not (Path(results) / name).is_file():
            part.failures.append(f"results/{name} is cited by {by} and is not there")
            continue
        if "/" in name or not name.endswith(".json") or name in recorded or name in by_run:
            continue
        listed = any(
            _names(p, name) and BEFORE_RECORDS in p
            for page in pages
            for p in _paragraphs(texts[page])
        )
        if not listed:
            part.failures.append(
                f"results/{name} is cited by {by}; it has no record (it holds none of the "
                "recorder's fields, and no passing run record names it as an output), and no "
                f"page lists it as {BEFORE_RECORDS}"
            )
    return part


# ---------------------------------------------------------------- the makers


K0 = "section-verdicts-k0-log-t-initial-cycled-stored.json"
K1 = "section-verdicts-k1-log-t-initial-cycled-stored.json"
ON_BLIND_LABELS = ("prediction 3", "corrected totals")
"""The label tables that `docs/blind-labels.md` holds; `docs/verdict.md` holds the others."""


def _record(results: Path, name: str) -> dict:
    path = Path(results) / name
    if not path.is_file():
        raise FileNotFoundError(f"no results file {name} in {results}")
    return json.loads(path.read_text(encoding="utf-8"))


def _result(results: Path, name: str) -> dict:
    found = _record(results, name)
    if found.get("exit_code") != 0 or not isinstance(found.get("result"), dict):
        raise ValueError(f"{name} records a run that did not finish: it is not a result")
    return found["result"]


@cache
def registry() -> dict[Key, Maker]:
    """The maker of every marked block of the pages: the function the page's own command prints it
    with, applied to the recorded files, by the page, the kind of marker and the name."""
    from errorbudget import (
        budget,
        cell,
        coarse_reading,
        demo,
        front,
        nmc811,
        prediction1,
        readout,
        report,
        shifted,
        surface,
    )
    from errorbudget import tables as label_tables

    made: dict[Key, Maker] = {}

    def group(page: str, kind: str, key: str, names, build: Callable[[Path], dict]) -> None:
        for name in names:
            made[(page, kind, name)] = lambda ctx, n=name: ctx.get(key, build)[n]

    def second_image(results: Path) -> dict:
        found = nmc811.result_of(results)
        if isinstance(found, str):
            raise FileNotFoundError(found)
        return {nmc811.SHARES_TABLE_NAME: nmc811.shares_markdown(found["class_shares"])}

    def demo_table(results: Path) -> dict:
        found = demo.recorded_table(results)
        if found is None:
            raise FileNotFoundError("coarsen-initial.json or coarsen-cycled.json is not there")
        return {demo.TABLE_NAME: found}

    def labels(name: str) -> Callable[[Path], dict]:
        return lambda results: label_tables.named_tables(_result(results, name))

    def blocks_of_the_report(results: Path) -> dict:
        found, refused = report.blocks(results)
        if refused:
            raise ValueError("; ".join(found[n] for n in refused))
        return found

    def a_budget(section: str, length: str) -> Callable[[Path], dict]:
        name = f"budget-{section}.json"
        if length != budget.DEFAULT_LENGTH:
            name = f"budget-{section}-length-{length}.json"
        return lambda results: {
            budget.table_marker(section, length): budget.recorded_table(
                _record(results, name), section, length, name
            )
        }

    group(
        "README.md",
        "front",
        "front",
        front.BLOCK_NAMES,
        lambda r: front.blocks(front.read_files(r)),
    )
    group("docs/commands.md", "demo table", "demo", [demo.TABLE_NAME], demo_table)
    group("docs/data.md", "table", "second", [nmc811.SHARES_TABLE_NAME], second_image)
    group(
        "docs/image-quality.md",
        "table",
        "image",
        coarse_reading.TABLE_NAMES,
        coarse_reading.result_tables,
    )
    group(
        "docs/blind-labels.md",
        "table",
        "p1",
        prediction1.TABLE_NAMES,
        lambda r: prediction1.tables(prediction1.read_result(r)),
    )
    for file, suffix in ((K0, ""), (K1, ", k 1")):
        for base in label_tables.TABLE_NAMES:
            page = "docs/blind-labels.md" if base.startswith(ON_BLIND_LABELS) else "docs/verdict.md"
            group(page, "table", file, [base + suffix], labels(file))
    group(
        "docs/failed-cell.md",
        "table",
        "cell",
        label_tables.CELL_TABLE_NAMES,
        lambda r: label_tables.cell_tables(cell.read_score_file(_record(r, "cell-score.json"))),
    )
    group(
        "docs/failed-cell.md",
        "table",
        "surface",
        surface.TABLE_NAMES,
        lambda r: surface.tables(surface.run(r)),
    )
    for section in report.SECTIONS:
        for length in ("2026-12-18", "2026-12-20"):
            group(
                "docs/error-budget.md",
                "table",
                f"budget {section} {length}",
                [budget.table_marker(section, length)],
                a_budget(section, length),
            )
    group(
        "docs/error-budget.md",
        "table",
        "shifted",
        [f"shifted verdicts, {v}" for v in shifted.NAMES.values()],
        lambda r: shifted.tables(shifted.check_file(_record(r, report.SHIFTED_FILE))),
    )
    group(
        "docs/readout.md",
        "table",
        "readout",
        readout.NAMES,
        lambda r: readout.tables_of(_record(r, K0), _record(r, K1)),
    )
    group("docs/report.md", "text", "report", report.BLOCK_NAMES, blocks_of_the_report)
    for name, make in report.TABLES.items():
        made[("docs/report.md", "table", name)] = lambda ctx, make=make: make(ctx.results)
    return made


def _imaging_request(ctx: Context) -> bytes:
    from errorbudget import limits

    return limits.request_text(limits.load(ctx.results)[0]).encode("utf-8")


def _front_figure(ctx: Context) -> bytes:
    from errorbudget import front

    return front.front_page_figure(ctx.get("front files", front.read_files)["verdicts"])


def whole_pages() -> dict[str, Callable]:
    """The pages that are one command's whole output, and its maker of the bytes."""
    return {
        "docs/imaging-request.md": _imaging_request,
        "docs/figures/front-page.svg": _front_figure,
    }


# ---------------------------------------------------------------- the whole check


@dataclass
class Report:
    results: Path
    results_files: Part
    run_records: Part
    tables_rebuilt: Part
    cited: Part

    @property
    def parts(self) -> list[Part]:
        return [self.results_files, self.run_records, self.tables_rebuilt, self.cited]

    @property
    def failures(self) -> list[str]:
        return [sentence for part in self.parts for sentence in part.failures]

    @property
    def files(self) -> int:
        return self.results_files.count

    @property
    def records(self) -> int:
        return self.run_records.count

    @property
    def tables(self) -> int:
        return self.tables_rebuilt.count


def run_all(
    results: Path,
    root: Path = ROOT,
    repository: Path | None = None,
    registry_: dict[Key, Maker] | None = None,
    whole: dict[str, Callable] | None = None,
) -> Report:
    """Every check, in the order of the issue. Reads files and Git; writes nothing."""
    results = Path(results)
    texts = [(Path(root) / p).read_text(encoding="utf-8") for p in _pages(root)]
    first = check_results_files(results)
    second = check_run_records(results, REPOSITORY if repository is None else repository, texts)
    third = check_tables(
        root,
        results,
        registry() if registry_ is None else registry_,
        whole_pages() if whole is None else whole,
    )
    fourth = check_citations(root, results, first.recorded, second.outputs)
    return Report(results, first, second, third, fourth)


def _sections(report: Report) -> tuple[list[str], list[str], list[str], str]:
    """The one line of each check, what is listed and is not a failure, each failure with its
    sentence, and the summary line."""
    a, b, c, d = report.parts
    checks = [
        f"results files: {a.count} read; {len(a.recorded)} recorded, each hash of its result "
        f"equal to its output_sha256; {len(a.no_record)} without a record; "
        f"{len(a.set_aside)} set aside; {len(a.failures)} failed",
        f"run records: {b.count} read; {len(b.outputs)} outputs with the hash recorded; "
        f"{len(b.pairs)} run again under a new name; {len(b.superseded)} outputs superseded by a "
        f"later run; {len(b.failures)} failed",
        f"tables: {c.count - c.whole} marked blocks and {c.whole} whole pages rebuilt from the "
        f"recorded files; {len(c.failures)} failed",
        f"cited files: {d.count} names under results/ cited by the pages; {len(d.failures)} failed",
    ]
    listed = [
        ("no record in the file", a.no_record),
        ("set aside by the recorder", a.set_aside),
        ("run again under a new name", b.pairs),
        ("written by the first version of the script (field `tree_clean`)", b.first_version),
        ("outputs under a held-back folder, not opened", b.not_opened),
    ]
    notes = [f"{what} ({len(names)}): {', '.join(names)}" for what, names in listed if names]
    notes += b.superseded
    summary = (
        f"files checked {report.files}, records checked {report.records}, "
        f"tables rebuilt {report.tables}, failures {len(report.failures)}"
    )
    return checks, notes, report.failures, summary


def render(report: Report) -> str:
    checks, notes, failures, summary = _sections(report)
    lines = [f"closing-check of {report.results}", *checks]
    if notes:
        lines += ["", "Listed, not failures:", *(f"  {n}" for n in notes)]
    lines += ["", f"Failures ({len(failures)}):" if failures else "Failures: none"]
    lines += [f"  - {sentence}" for sentence in failures]
    return "\n".join([*lines, "", summary]) + "\n"


def markdown(report: Report) -> str:
    checks, notes, failures, summary = _sections(report)
    lines = ["# Closing check", "", f"Results folder: `{report.results}`", ""]
    lines += [f"- {c}" for c in checks]
    if notes:
        lines += ["", "## Listed, not failures", "", *(f"- {n}" for n in notes)]
    lines += ["", "## Failures", ""]
    lines += [f"- {s}" for s in failures] if failures else ["None."]
    return "\n".join([*lines, "", summary]) + "\n"


def command(out: str | None) -> int:
    """`errorbudget closing-check`: print the check (and write it as Markdown to `out`).

    Exit code 0 when nothing fails, 2 when anything does, 1 on an error or an `out` file inside the
    results folder.
    """
    results = Path(paths.RESULTS)
    target = None if out is None else Path(out).resolve()
    if target is not None and target.is_relative_to(results.resolve()):
        print(f"{out} is inside the results folder; name a file outside it", file=sys.stderr)
        return 1
    try:
        empty = not results.is_dir() or not (
            any(results.glob("*.json")) or any((results / "runs").glob("*.run.json"))
        )
        if empty:
            what = "no results folder" if not results.is_dir() else "empty results folder"
            text = f"{what}: {NO_RESULTS}\n"
            written = f"# Closing check\n\n{text}"
            code = 0
        else:
            report = run_all(results, ROOT, REPOSITORY)
            text, written = render(report), markdown(report)
            code = 2 if report.failures else 0
    except Exception as error:
        print(f"closing-check could not run: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(text)
    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(written, encoding="utf-8", newline="\n")
    return code
