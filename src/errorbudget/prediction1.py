"""Pool the recorded counts of Prediction 1 and apply its pass test.

`errorbudget coverage` writes one results file for each population: how many of 2,000 repeats gave a
range that held the true crack total, for the corrected range and for the uncorrected one. This
module reads those files, pools them and applies the pass test of `docs/analysis-plan.md`,
section 3, point 6:

- at each of three shares (0.0005, 0.0025, 0.01 of the area) the repeats of the two sections
  (initial and cycled) and the two population seeds (1 and 2) are pooled: 4 files of 2,000
  repeats, 8,000 repeats. The pooled share holding the truth is the sum of the repeats that held
  it over the sum of the repeats, never a mean of shares;
- a repeat with no range counts as not holding the truth (the file already counts it so), and a
  range with no upper end counts as holding it (the file counts it so); both are carried apart;
- a share passes when the corrected share is from 0.92 to 0.98, both ends included, and the
  uncorrected share is below 0.80, compared unrounded (as exact fractions, so that no rounding of a
  decimal number can move a share across an edge);
- the prediction is met when all three shares pass.

`score` takes exactly the twelve scoring counts and refuses anything else with a sentence that names
the file and the field. `beside` pools the other counts that the plan shows beside the score (each
section alone, `k` = 1, the two other range methods, 20 and 40 crops) and never scores them; it
cannot pool the median width over the truth, which a file holds only for its own repeats, so it
shows each file's own. `run` is the command: it finds the files by the names `coverage` gives
them, scores, writes `prediction-1.json` through `record.recorded`, and refuses to write it a
second time.

Nothing here reads a file but the ones it is given or finds by those names in the results folder it
is given, and nothing is written but `prediction-1.json`. The folder is taken when `run` is called,
never when this module is read in. This module does not import PyTorch.
"""

import hashlib
import json
import math
import re
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

from errorbudget import coverage, paths, rarity
from errorbudget.record import output_hash, recorded

SECTIONS = ("initial", "cycled")
SHARES = (0.0005, 0.0025, 0.01)
SEEDS = (1, 2)
DEVELOPMENT_SEED = 0
KEPT_ASIDE = "stored"

SCORING = {
    "method": "log-t",
    "k": 0,
    "crops": 10,
    "cuts_at": [0.7, 0.9],
    "allocation": "neyman",
    "repeats": 2000,
    "seed": 1,
}
"""What every scoring count was made with, as `errorbudget coverage` writes it into the result."""

FIELD_WORDS = {
    "method": "method",
    "k": "k",
    "crops": "crops",
    "cuts_at": "cuts",
    "allocation": "allocation",
    "repeats": "repeats",
    "seed": "seed",
}

BESIDE = (
    {"k": 1},
    {"method": "t"},
    {"method": "rescaled-bootstrap"},
    {"crops": 20},
    {"crops": 40},
)
"""The settings, each changed one at a time from `SCORING`, whose counts are shown beside it."""

CORRECTED_AT_LEAST = Fraction(92, 100)
CORRECTED_AT_MOST = Fraction(98, 100)
UNCORRECTED_BELOW = Fraction(80, 100)
PASS_MARKS = {
    "corrected_at_least": 0.92,
    "corrected_at_most": 0.98,
    "uncorrected_below": 0.8,
}

FILES_A_SHARE = len(SECTIONS) * len(SEEDS)
FILES_IN_ALL = FILES_A_SHARE * len(SHARES)
RESULT_NAME = "prediction-1"

MEDIAN_NOTE = (
    "The median width over the true total of the pooled repeats cannot be made from the files: "
    "each "
    "holds only the median and the 90th percentile of its own repeats, not their widths. Each "
    "file's own is shown and none is pooled."
)

NUMBER_WORDS = {
    0: "none", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven",
    8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen",
    15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen", 20: "twenty",
}  # fmt: skip


def _words(n: int) -> str:
    return NUMBER_WORDS.get(n, str(n))


# ---- the pooling ---------------------------------------------------------------------------------

HALF_FIELDS = ("repeats", "holds", "no_range", "unbounded")


def _half(counts: Sequence[dict], part: str) -> dict:
    sums = dict.fromkeys(HALF_FIELDS, 0)
    for one in counts:
        try:
            half = one[part]
            values = {name: half[name] for name in HALF_FIELDS}
        except (KeyError, TypeError) as missing:
            raise ValueError(f"a count has no {part} figure {missing}") from None
        if not all(
            isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in values.values()
        ):
            raise ValueError(f"a count's {part} figures are not whole numbers: {values}")
        if values["holds"] > values["repeats"] or values["no_range"] > values["repeats"]:
            raise ValueError(f"a count's {part} figures are inconsistent: {values}")
        for name, value in values.items():
            sums[name] += value
    repeats = sums["repeats"]
    share = sums["holds"] / repeats
    return {
        **sums,
        "share_holding": share,
        "monte_carlo_error": math.sqrt(share * (1 - share) / repeats),
        "share_no_range": sums["no_range"] / repeats,
        "share_unbounded": sums["unbounded"] / repeats,
    }


def pool(counts: Sequence[dict]) -> dict:
    """Pool the `result` of several coverage files of one share: for corrected and for uncorrected,
    the repeats, those whose range held the truth, those with no range and those with an unbounded
    range, summed; the share holding the truth is the sum of `holds` over the sum of `repeats`."""
    counts = list(counts)
    if not counts:
        raise ValueError("there is nothing to pool: no counts were given")
    return {
        "files": len(counts),
        "corrected": _half(counts, "corrected"),
        "uncorrected": _half(counts, "uncorrected"),
    }


def _says(share: float) -> str:
    return format(share, ".6g")


def judge(pooled: dict) -> dict:
    """The pass test of one share, half by half, with the reason for each: `failed` lists the halves
    that failed, `passes` is true when none did. Compared as exact fractions of whole repeats."""
    corrected, uncorrected = pooled["corrected"], pooled["uncorrected"]
    low = Fraction(corrected["holds"], corrected["repeats"])
    other = Fraction(uncorrected["holds"], uncorrected["repeats"])
    shown_c, shown_u = (
        _says(corrected["holds"] / corrected["repeats"]),
        _says(uncorrected["holds"] / uncorrected["repeats"]),
    )
    why = {}
    if low < CORRECTED_AT_LEAST:
        why["corrected"] = f"corrected: {shown_c} is below 0.92"
    elif low > CORRECTED_AT_MOST:
        why["corrected"] = f"corrected: {shown_c} is above 0.98"
    else:
        why["corrected"] = f"corrected: {shown_c} is within 0.92 to 0.98"
    if other >= UNCORRECTED_BELOW:
        why["uncorrected"] = f"uncorrected: {shown_u} is not below 0.8"
    else:
        why["uncorrected"] = f"uncorrected: {shown_u} is below 0.8"
    failed = []
    if not CORRECTED_AT_LEAST <= low <= CORRECTED_AT_MOST:
        failed.append("corrected")
    if not other < UNCORRECTED_BELOW:
        failed.append("uncorrected")
    return {"passes": not failed, "failed": failed, "why": why}


def passes(pooled: dict) -> bool:
    """A share passes when the corrected pooled share is at or above 0.92 and at or below 0.98 and
    the uncorrected one is below 0.80, compared unrounded."""
    return judge(pooled)["passes"]


# ---- reading a count file ------------------------------------------------------------------------

POPULATION = re.compile(r"^draw-map-([a-z]+)-([0-9.e+-]+?)-seed(\d+)\.json$")


def file_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def settings_of(result: dict) -> dict:
    """The settings a count was made with, as its result records them."""
    try:
        return {
            "method": result["method"],
            "k": result["k"],
            "crops": result["crops_per_repeat"],
            "cuts_at": list(result["rule"]["cuts_at"]),
            "allocation": result["rule"]["allocation"],
            "repeats": result["repeats"],
            "seed": result["seed"],
        }
    except (KeyError, TypeError) as missing:
        raise ValueError(f"the result has no field {missing}") from None


def read_count(path) -> dict:
    """Read one coverage file: the result with what is needed to judge it. Refuses a file that is
    not a results file, records a run that did not finish, or has been changed since it was written
    (its recorded hash of the output differs). Says nothing of whether it is a scoring count."""
    path = Path(path)
    name = path.name
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"{name}: cannot be read as a results file ({error})") from None
    if not isinstance(record, dict) or "exit_code" not in record or "result" not in record:
        raise ValueError(f"{name}: is not a results file (it has no exit_code and no result)")
    if record["exit_code"] != 0 or not isinstance(record["result"], dict):
        raise ValueError(
            f"{name}: field exit_code is {record['exit_code']!r}, not 0: the run did not finish "
            "and is not a count"
        )
    result = record["result"]
    if record.get("output_sha256") != output_hash(result):
        raise ValueError(
            f"{name}: field output_sha256 does not match the result: the file was changed after "
            "it was written"
        )
    try:
        source = result["source"]
        population_file, population_sha256 = source["file"], source["sha256"]
    except (KeyError, TypeError) as missing:
        raise ValueError(f"{name}: the result has no field {missing}") from None
    found = POPULATION.match(str(population_file))
    if found is None:
        raise ValueError(
            f"{name}: field source.file is {population_file!r}, not a draw-map results file "
            "(draw-map-<section>-<share>-seed<n>.json)"
        )
    try:
        share = float(found.group(2))
    except ValueError:
        raise ValueError(f"{name}: the share in {population_file!r} is not a number") from None
    try:
        settings = settings_of(result)
        for part in ("corrected", "uncorrected"):
            if result[part]["repeats"] != settings["repeats"]:
                raise ValueError(
                    f"{name}: field repeats is {result[part]['repeats']!r} in the {part} count but "
                    f"{settings['repeats']!r} in the result"
                )
    except ValueError as error:
        text = str(error)
        raise ValueError(text if text.startswith(name) else f"{name}: {text}") from None
    except (KeyError, TypeError) as missing:
        raise ValueError(f"{name}: the result has no field {missing}") from None
    return {
        "name": name,
        "stem": path.stem,
        "path": path,
        "result": result,
        "settings": settings,
        "population": {"section": found.group(1), "share": share, "seed": int(found.group(3))},
        "population_file": population_file,
        "population_sha256": population_sha256,
    }


def check_population(loaded: dict) -> None:
    """Refuse a population that is not one of the twelve scoring ones: a development population
    (seed 0), the stored section, another section, share or seed."""
    name, population = loaded["name"], loaded["population"]
    file = loaded["population_file"]
    if population["section"] == KEPT_ASIDE:
        raise ValueError(
            f"{name}: its population {file} is of the {KEPT_ASIDE} section, which is kept aside "
            "and is never scored"
        )
    if population["section"] not in SECTIONS:
        raise ValueError(
            f"{name}: its population {file} is of the section {population['section']!r}, not one "
            f"of {' and '.join(SECTIONS)}"
        )
    if population["seed"] == DEVELOPMENT_SEED:
        raise ValueError(
            f"{name}: its population {file} is a development population (seed 0), which is not "
            "scored"
        )
    if population["seed"] not in SEEDS:
        raise ValueError(
            f"{name}: its population {file} has population seed {population['seed']}, not one "
            f"of {' and '.join(str(s) for s in SEEDS)}"
        )
    if population["share"] not in SHARES:
        raise ValueError(
            f"{name}: its population {file} has the share {_says(population['share'])}, not one "
            f"of {', '.join(_says(s) for s in SHARES)}"
        )


def check_scoring(loaded: dict) -> None:
    """Refuse a count that was not made with the scoring settings: every field of `SCORING`."""
    found = loaded["settings"]
    for field, wanted in SCORING.items():
        if found[field] != wanted:
            raise ValueError(
                f"{loaded['name']}: field {FIELD_WORDS[field]} is {found[field]!r}, but the "
                f"scoring counts have {wanted!r}"
            )


def check_hashes(loaded: Sequence[dict]) -> None:
    """Refuse two files that name one population but give it two hashes, and two populations
    that have one hash (one population under two names)."""
    seen: dict[str, tuple[str, str]] = {}
    named: dict[str, tuple[str, str]] = {}
    for one in loaded:
        file, digest = one["population_file"], one["population_sha256"]
        if file in seen and seen[file][0] != digest:
            raise ValueError(
                f"the population {file} has two hashes (sha256): {seen[file][0]} in "
                f"{seen[file][1]} and {digest} in {one['name']}; the counts are not of one "
                "population"
            )
        if digest in named and named[digest][0] != file:
            raise ValueError(
                f"the populations {named[digest][0]} and {file} have one hash (sha256), {digest}, "
                f"in {named[digest][1]} and {one['name']}; one population is under two names"
            )
        seen.setdefault(file, (digest, one["name"]))
        named.setdefault(digest, (file, one["name"]))


def check_coating(loaded: Sequence[dict]) -> None:
    """Refuse a set of counts whose populations record different coatings (`source.coating`; null
    for a population of one coating): all of a score must be of the same coating."""
    coatings: dict = {}
    for one in loaded:
        coatings.setdefault(one["result"]["source"].get("coating"), []).append(one["name"])
    if len(coatings) > 1:
        found = "; ".join(
            f"{coating!r} in {', '.join(names)}" for coating, names in coatings.items()
        )
        raise ValueError(
            f"field source.coating differs between the counts ({found}): all must record the "
            "same coating"
        )


def _combination(loaded: dict) -> tuple[str, float, int]:
    p = loaded["population"]
    return p["section"], p["share"], p["seed"]


def _says_combination(combination: tuple[str, float, int]) -> str:
    section, share, seed = combination
    return f"{section}, share {_says(share)}, population seed {seed}"


def _half_figures(half: dict) -> dict:
    widths = half.get("width_ratio") or {}
    return {
        "repeats": half["repeats"],
        "holds": half["holds"],
        "share_holding": half["holds"] / half["repeats"],
        "no_range": half["no_range"],
        "unbounded": half["unbounded"],
        "width_median": widths.get("median"),
        "width_p90": widths.get("p90"),
    }


def own_figures(loaded: dict) -> dict:
    """One file's own figures, as it records them."""
    population, result = loaded["population"], loaded["result"]
    return {
        "file": loaded["stem"],
        "section": population["section"],
        "population_seed": population["seed"],
        "population_file": loaded["population_file"],
        "population_sha256": loaded["population_sha256"],
        "coverage_seed": loaded["settings"]["seed"],
        "true_total": result.get("true_total"),
        "corrected": _half_figures(result["corrected"]),
        "uncorrected": _half_figures(result["uncorrected"]),
    }


def _order(loaded: Sequence[dict]) -> list[dict]:
    return sorted(
        loaded,
        key=lambda one: (SECTIONS.index(one["population"]["section"]), one["population"]["seed"]),
    )


# ---- the score -----------------------------------------------------------------------------------


def score(files: Sequence) -> dict:
    """Pool the twelve scoring counts share by share, apply the pass test, and give the verdict.

    The files are exactly: the sections initial and cycled, the shares 0.0005, 0.0025 and 0.01 and
    the population seeds 1 and 2, each made with `SCORING`, from a finished run, with one hash for
    each population. Anything else is refused with a sentence naming the file and the field."""
    files = [Path(f) for f in files]
    loaded = []
    for path in files:
        one = read_count(path)
        check_population(one)
        check_scoring(one)
        loaded.append(one)
    if len(loaded) != FILES_IN_ALL:
        raise ValueError(
            f"exactly {_words(FILES_IN_ALL)} counts are scored (2 sections, 3 shares and 2 "
            f"population seeds); {_words(len(loaded))} were given"
        )
    check_hashes(loaded)
    check_coating(loaded)
    given: dict[tuple, list[str]] = {}
    for one in loaded:
        given.setdefault(_combination(one), []).append(one["name"])
    wanted = [(sec, sh, sd) for sec in SECTIONS for sh in SHARES for sd in SEEDS]
    doubled = [c for c, names in given.items() if len(names) > 1]
    if doubled or set(given) != set(wanted):
        missing = [_says_combination(c) for c in wanted if c not in given]
        said = [
            f"the count of {_says_combination(c)} is given twice ({', '.join(given[c])})"
            for c in doubled
        ] + [
            f"the count of {_says_combination(c)} is not one of the twelve"
            for c in given
            if c not in wanted
        ]
        raise ValueError("; ".join(said + [f"missing: {'; '.join(missing)}"]))
    shares = []
    for share in SHARES:
        mine = _order([one for one in loaded if one["population"]["share"] == share])
        pooled = pool([one["result"] for one in mine])
        judged = judge(pooled)
        shares.append(
            {
                "share": share,
                "files": [own_figures(one) for one in mine],
                "pooled": pooled,
                **judged,
            }
        )
    passing = sum(1 for s in shares if s["passes"])
    met = passing == len(SHARES)
    if met:
        verdict = f"Prediction 1 is met: {passing} of {len(SHARES)} shares pass"
    else:
        reasons = "; ".join(
            f"share {_says(s['share'])} fails on the {' and '.join(s['failed'])} half"
            for s in shares
            if not s["passes"]
        )
        verdict = f"Prediction 1 is not met: {passing} of {len(SHARES)} shares pass ({reasons})"
    return {
        "pass_marks": PASS_MARKS,
        "settings": SCORING,
        "shares": shares,
        "shares_passing": passing,
        "met": met,
        "verdict": verdict,
    }


# ---- beside the score ----------------------------------------------------------------------------


def _label(settings: dict) -> str:
    changes = []
    for field, wanted in SCORING.items():
        if settings[field] == wanted:
            continue
        value = settings[field]
        if field == "crops":
            changes.append(f"{value} crops")
        elif field == "repeats":
            changes.append(f"{value} repeats")
        elif field == "cuts_at":
            changes.append("cuts " + " ".join(format(q, "g") for q in value))
        else:
            changes.append(f"{FIELD_WORDS[field]} {value if field != 'k' else format(value, 'g')}")
    return ", ".join(changes) if changes else "the scoring settings"


def _variant_key(settings: dict) -> tuple:
    return (
        settings["method"],
        format(settings["k"], "g"),
        settings["crops"],
        tuple(settings["cuts_at"]),
        settings["allocation"],
        settings["repeats"],
        settings["seed"],
    )


def beside(files: Sequence) -> dict:
    """Pool the counts shown beside the score, never scoring them: for every set of settings among
    the files, at each share, all its files pooled and each section alone, with each file's own
    figures (including its median width over the true total, which cannot be pooled). The same
    refusals as `score` for the population and the files; a file of the scoring settings is shown as
    "the scoring settings". Counts of any settings are pooled apart from the others, so this never
    changes the score."""
    loaded = []
    for path in files:
        one = read_count(path)
        check_population(one)
        loaded.append(one)
    check_hashes(loaded)
    groups: dict[tuple, list[dict]] = {}
    for one in loaded:
        groups.setdefault(_variant_key(one["settings"]), []).append(one)
    scoring_key = _variant_key(SCORING)
    order = [_label(SCORING)] + [_label({**SCORING, **change}) for change in BESIDE]

    def rank(item):
        label = _label(item[1][0]["settings"])
        return (order.index(label) if label in order else len(order), label)

    variants = []
    for key, members in sorted(groups.items(), key=rank):
        seen: dict[tuple, str] = {}
        for one in members:
            if _combination(one) in seen:
                raise ValueError(
                    f"{one['name']}: the count of {_says_combination(_combination(one))} is given "
                    f"twice for {_label(one['settings'])} (also {seen[_combination(one)]})"
                )
            seen[_combination(one)] = one["name"]
        shares = []
        for share in SHARES:
            mine = _order([one for one in members if one["population"]["share"] == share])
            if not mine:
                continue
            sections = {}
            for section in SECTIONS:
                alone = [one for one in mine if one["population"]["section"] == section]
                if alone:
                    sections[section] = {
                        "files": len(alone),
                        "pooled": pool([one["result"] for one in alone]),
                        "file_figures": [own_figures(one) for one in alone],
                    }
            shares.append(
                {
                    "share": share,
                    "files_found": len(mine),
                    "files_expected": FILES_A_SHARE,
                    "pooled": pool([one["result"] for one in mine]),
                    "sections": sections,
                    "files": [own_figures(one) for one in mine],
                }
            )
        variants.append(
            {
                "label": _label(members[0]["settings"]),
                "scoring_settings": key == scoring_key,
                "settings": members[0]["settings"],
                "shares": shares,
            }
        )
    return {
        "note": "shown beside the score; nothing here is scored",
        "median_width_note": MEDIAN_NOTE,
        "variants": variants,
    }


# ---- finding the files ---------------------------------------------------------------------------


def population_file_name(section: str, share: float, seed: int) -> str:
    return rarity.name_of(section, share, seed) + ".json"


def count_name(section: str, share: float, seed: int, settings: dict) -> str:
    """The name, without its ending, that `coverage` gives the count of one population."""
    return coverage.name_of(
        population_file_name(section, share, seed),
        settings["method"],
        settings["k"],
        settings["crops"],
        settings["seed"],
        settings["cuts_at"],
        settings["allocation"],
    )


def scoring_names() -> list[str]:
    """The twelve names of the scoring counts, in the order sections, shares, seeds."""
    return [
        count_name(section, share, seed, SCORING)
        for section in SECTIONS
        for share in SHARES
        for seed in SEEDS
    ]


def beside_names() -> list[str]:
    """The names of the counts shown beside the score, a set of twelve for each of `BESIDE`."""
    return [
        count_name(section, share, seed, {**SCORING, **change})
        for change in BESIDE
        for section in SECTIONS
        for share in SHARES
        for seed in SEEDS
    ]


# ---- the command ---------------------------------------------------------------------------------


def run(results=None, argv: Sequence[str] | None = None) -> dict:
    """Find the counts in `results` (default: the project's results folder), score them, show the
    others beside, and write `prediction-1.json` through the recorder. Refuses when that file is
    there already (the prediction is scored once), and writes nothing when a count is missing or
    refused, so that a refusal does not use up the one scoring."""
    folder = Path(paths.RESULTS if results is None else results)
    target = folder / f"{RESULT_NAME}.json"
    if target.exists():
        raise FileExistsError(
            f"{target.name} is in {folder}: Prediction 1 is scored once, so it is not written again"
        )
    needed = scoring_names()
    absent = [n for n in needed if not (folder / f"{n}.json").is_file()]
    if absent:
        raise FileNotFoundError(
            f"no results file {', '.join(f'{n}.json' for n in absent)} in {folder}"
        )
    scoring = [folder / f"{n}.json" for n in needed]
    wanted = beside_names()
    found = [folder / f"{n}.json" for n in wanted if (folder / f"{n}.json").is_file()]
    not_found = [n for n in wanted if not (folder / f"{n}.json").is_file()]
    scored = score(scoring)
    shown = beside([*scoring, *found])
    inputs = [{"name": p.stem, "sha256": file_hash(p)} for p in [*scoring, *found]]
    command = list(argv) if argv is not None else ["errorbudget", RESULT_NAME]
    return recorded(
        RESULT_NAME,
        command,
        lambda: {
            "scored": scored,
            "beside": shown,
            "files": inputs,
            "beside_not_found": not_found,
        },
        folder,
    )


# ---- the printed table and the tables of the pages -----------------------------------------------


def _percent(holds: int, repeats: int) -> str:
    """The share as a percent with one decimal, half away from zero, from the exact fraction."""
    shown = (Decimal(holds) * 100 / Decimal(repeats)).quantize(Decimal("0.1"), ROUND_HALF_UP)
    return f"{shown}%"


def _two(value) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, str):
        return value
    return str(Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_UP))


def _table(head: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    def line(cells: Sequence[str]) -> str:
        return "| " + " | ".join(cells) + " |"

    return "\n".join([line(head), line(["---"] * len(head)), *(line(list(r)) for r in rows)])


def _no(failed: Sequence[str]) -> str:
    return "yes" if not failed else f"no ({', '.join(failed)})"


def _widths(files: Sequence[dict], part: str) -> str:
    return ", ".join(_two(f[part]["width_median"]) for f in files)


TABLE_NAMES = (
    "prediction 1, scored, pooled at each share",
    "prediction 1, scored, each file",
    "prediction 1, beside, each section alone",
    "prediction 1, beside, other settings",
)
"""The tables the command `prediction-1-tables` makes, in the order of the page."""


def tables(result: dict) -> dict[str, str]:
    """The tables of Prediction 1 by name (`TABLE_NAMES`), made from the `result` of
    `prediction-1.json` and from nothing else, so that no figure is typed onto a page."""
    scored, shown = result["scored"], result["beside"]
    rows = []
    for one in scored["shares"]:
        c, u = one["pooled"]["corrected"], one["pooled"]["uncorrected"]
        rows.append(
            [
                _says(one["share"]),
                str(c["repeats"]),
                str(c["holds"]),
                _percent(c["holds"], c["repeats"]),
                str(c["no_range"]),
                str(c["unbounded"]),
                str(u["holds"]),
                _percent(u["holds"], u["repeats"]),
                str(u["no_range"]),
                str(u["unbounded"]),
                _no(one["failed"]),
            ]
        )
    rows.append(
        ["Prediction 1", "", "", "", "", "", "", "", "", "", "met" if scored["met"] else "not met"]
    )
    pooled = _table(
        [
            "Share",
            "Repeats",
            "Corrected holds",
            "Corrected share",
            "Corrected no range",
            "Corrected unbounded",
            "Uncorrected holds",
            "Uncorrected share",
            "Uncorrected no range",
            "Uncorrected unbounded",
            "Passes",
        ],
        rows,
    )
    each = _table(
        [
            "Share",
            "Section",
            "Population seed",
            "Corrected holds",
            "Corrected share",
            "Corrected median width over the truth",
            "Uncorrected holds",
            "Uncorrected share",
            "Uncorrected median width over the truth",
        ],
        [
            [
                _says(one["share"]),
                f["section"],
                str(f["population_seed"]),
                f"{f['corrected']['holds']} of {f['corrected']['repeats']}",
                _percent(f["corrected"]["holds"], f["corrected"]["repeats"]),
                _two(f["corrected"]["width_median"]),
                f"{f['uncorrected']['holds']} of {f['uncorrected']['repeats']}",
                _percent(f["uncorrected"]["holds"], f["uncorrected"]["repeats"]),
                _two(f["uncorrected"]["width_median"]),
            ]
            for one in scored["shares"]
            for f in one["files"]
        ],
    )
    base = next((v for v in shown["variants"] if v["scoring_settings"]), None)
    section_rows = []
    for one in [] if base is None else base["shares"]:
        for section, alone in one["sections"].items():
            c, u = alone["pooled"]["corrected"], alone["pooled"]["uncorrected"]
            section_rows.append(
                [
                    _says(one["share"]),
                    section,
                    str(alone["files"]),
                    str(c["repeats"]),
                    f"{c['holds']}",
                    _percent(c["holds"], c["repeats"]),
                    f"{u['holds']}",
                    _percent(u["holds"], u["repeats"]),
                    _widths(alone["file_figures"], "corrected"),
                ]
            )
    sections = _table(
        [
            "Share",
            "Section",
            "Files",
            "Repeats",
            "Corrected holds",
            "Corrected share",
            "Uncorrected holds",
            "Uncorrected share",
            "Corrected median width of each file",
        ],
        section_rows,
    )
    other_rows = []
    for variant in shown["variants"]:
        if variant["scoring_settings"]:
            continue
        for one in variant["shares"]:
            c, u = one["pooled"]["corrected"], one["pooled"]["uncorrected"]
            other_rows.append(
                [
                    variant["label"],
                    _says(one["share"]),
                    f"{one['files_found']} of {one['files_expected']}",
                    str(c["repeats"]),
                    str(c["holds"]),
                    _percent(c["holds"], c["repeats"]),
                    str(c["no_range"]),
                    str(c["unbounded"]),
                    str(u["holds"]),
                    _percent(u["holds"], u["repeats"]),
                    _widths(one["files"], "corrected"),
                ]
            )
    others = _table(
        [
            "Settings",
            "Share",
            "Files",
            "Repeats",
            "Corrected holds",
            "Corrected share",
            "Corrected no range",
            "Corrected unbounded",
            "Uncorrected holds",
            "Uncorrected share",
            "Corrected median width of each file",
        ],
        other_rows,
    )
    return dict(zip(TABLE_NAMES, (pooled, each, sections, others), strict=True))


def table(result: dict) -> str:
    """The verdict as lines of text, for the command to print."""
    scored = result["scored"]
    lines = ["share | corrected holds | uncorrected holds | passes"]
    for one in scored["shares"]:
        c, u = one["pooled"]["corrected"], one["pooled"]["uncorrected"]
        held_c = f"{c['holds']} of {c['repeats']} ({_percent(c['holds'], c['repeats'])})"
        lines.append(
            f"{_says(one['share'])} | {held_c}"
            f" | {u['holds']} of {u['repeats']} ({_percent(u['holds'], u['repeats'])})"
            f" | {_no(one['failed'])}"
        )
    lines.append(scored["verdict"])
    return "\n".join(lines)


def read_result(results=None) -> dict:
    """The `result` of `prediction-1.json` in `results` (default: the project's folder). Reads that
    one file; refuses one that records a run that did not finish or that was changed."""
    folder = Path(paths.RESULTS if results is None else results)
    path = folder / f"{RESULT_NAME}.json"
    if not path.is_file():
        raise FileNotFoundError(f"no results file {path.name} in {folder}")
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("exit_code") != 0 or not isinstance(record.get("result"), dict):
        raise ValueError(f"{path.name} records a run that did not finish: it is not a result")
    if record.get("output_sha256") != output_hash(record["result"]):
        raise ValueError(f"{path.name}: its recorded hash does not match its result")
    return record["result"]
