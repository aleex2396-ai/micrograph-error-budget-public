# Commands

Every command of the project, with its arguments, what it reads and what it writes: the long list that was moved off the front page, with the commands added since. The front page is [`README.md`](../README.md).

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run errorbudget demo    # no data, no graphics card: the whole chain on an invented example with a known answer, printed in under 80 columns; writes nothing (see "The demo" below)
uv run errorbudget fetch    # 1.2 GB from Figshare and Zenodo, into data/, never committed
uv run errorbudget check    # every number in docs/data.md
uv run errorbudget demo --data    # needs `fetch`, no graphics card, no model: the published labels of the initial and the cycled section at coarser pixels against themselves, printed as the table below, each line marked `same` if it equals the line below made from the recorded files (`DIFFERS` if not, `none` where the recorded files are not there); writes nothing; the stored section is refused (see "The demo" below)
uv run errorbudget coarsen initial    # published labels at coarser pixels, against themselves; no card
uv run errorbudget length-check initial cycled stored    # how far the length of the published labels moves between the two ways of measuring it, 2026-12-18 and 2026-12-20, so it takes no `--length`; labels only, no card
uv run errorbudget coarsen-read initial cycled stored    # score Prediction 2: each section's held-out model reads coarsened images
uv run errorbudget coarsen-read initial cycled stored --length 2026-12-20    # the same reading with the alternative way of measuring length, written to its own file; with no `--length` the length is 2026-12-18, which every earlier result used (limits of 2026-12-20 in docs/checks.md)
uv run errorbudget coarsen-read initial cycled stored --retrained    # the same, and beside it (not scoring) each section's models retrained at 45 and 90 nm, those that exist, read the coarse image itself; written to `coarsen-read-retrained.json`, or with `--length 2026-12-20` to `coarsen-read-length-2026-12-20-retrained.json`
uv run errorbudget read-conditions initial cycled stored --seed 0    # each held-out model reads its section under the fixed list of image conditions (blur, noise, low contrast, streaks, stripes, pairs); ratios to full sharpness, no limit; seed has no default
uv run errorbudget detect-conditions initial cycled --layout-only    # how many real cracks stand alone, per width, and how long the reading of how often real and drawn cracks are still found under every condition would take, and the share of the cracks read if that passes two hours; loads no model, writes nothing; the stored section is refused; the reading itself is `detect-conditions initial cycled --seed 0` (see docs/image-quality.md, "Real and drawn cracks under the same conditions"; recorded once on 20 December from commit `7d37068`)
uv run errorbudget budget initial --width W --top T --bottom B --share S --seeds 0 1 2    # one error budget per measurement (area imaged, segmentation, label edges, image quality) in one table; every flag is required, there is no default layout; see docs/error-budget.md
uv run errorbudget demo-data --out docs/demo/data.json    # the table the page docs/demo/index.html looks its rows up in, from four recorded files (coarsen-read.json, the k 0 file of section-verdicts, budget-initial.json and budget-cycled.json): the ratio to full sharpness at each pixel size read, the share of repeats giving each answer at each number of crops, class and tolerance, and the area-imaged line of the two budgets, each as the page that shows it writes it; nothing of the stored section is used (its entries in the two shared files are dropped; `budget-stored.json` is never opened); runs no model; writes the JSON file and, beside it, `data.js` (a page opened from a file cannot fetch a JSON file, only load a script); `--out` must lie outside results/, which is never written; a test holds the two committed files equal to this output
uv run errorbudget result-tables --out tables.md    # the tables of docs/image-quality.md as Markdown, from the results files; reads them and writes nothing into results/ (`--out` must lie outside it; `--only <name>` for one table)
uv run errorbudget surface --out surface.md    # the recorded crack lengths turned into exposed crack surface (stereology, assumption stated), as a table; reads four results files and writes nothing into results/ (`--out` must lie outside it; `--record` would write `surface.json`, and is run once, later); see docs/failed-cell.md
uv run errorbudget limits    # the limits for imaging from results/conditions-read.json and results/coarsen-read.json by the rule in docs/image-quality.md ("Limits for imaging"); no model, no image; writes nothing (`--record` writes limits.json through the recorder, once, from a clean commit)
uv run errorbudget imaging-request --out request.md    # the one-page imaging request in Markdown from the same two files (`--out` must lie outside results/); docs/imaging-request.md is its output, see docs/imaging-request.md
uv run errorbudget look-alikes initial cycled    # the dark features that are not labelled cracks (gaps between particles, pores), sorted by a rule, not checked by a person, from images and labels only: no model, no card, on one dark/bright split for each section; each kind is recorded as a total with four size bands beside it; the stored section is refused (`--layout-only` prints tile counts, the size of the whole picture and, on the error output, the seconds the one split takes; the run is made once, from a clean commit, and writes look-alikes.json)
uv run errorbudget read-transitions initial cycled --seed 0    # how the crack types a model marks turn into each other under each condition and pixel size, and the share of its marks on look-alikes; needs the graphics card; the stored section is refused; writes transitions.json (recorded once on 20 December from commit `cecb2e0`)
uv run errorbudget accept tile.tif --nm-per-px 22.28    # accept or return one incoming image, with every reason, from properties measured on the image alone (no label, no model) against the limits file; exit code 0 accepted, 2 returned, 1 error (also when limits.json is there without accept-baseline.json); writes nothing unless `--record`; see docs/image-quality.md ("Accepting or returning an image")
uv run errorbudget accept-baseline initial cycled    # measure the non-overlapping tiles of the named sections (images only) and write accept-baseline.json through the recorder, once, from a clean commit; refuses the stored section
uv run errorbudget nmc811 --layout-only    # the second, unfamiliar electrode image (public NMC811 cathode of another laboratory, in data/raw/nmc811): what its three files are (shape, type, MD5, the segmentation's colours, the pixel size or "not given") and nothing else, writing nothing; `errorbudget nmc811 --seed 0` is the one recorded reading (accept or return against the crack limits, pore area under the 18 image conditions; no crack model, no card; writes nmc811.json; recorded once on 20 December from commit `c6024e4`); see docs/image-quality.md ("A second, unfamiliar image")
uv run errorbudget plan --crops 60 --coatings top bottom --sections initial cycled stored    # cut points and crops per group, by a fixed rule
uv run errorbudget pick --plan plan.json --out results/blind    # crops for blind labelling; see docs/blind-labels.md
uv run errorbudget correct initial --k 1 --method t --labels results/blind/crops --key results/blind/key.json    # corrected crack area and a range (--method t, log-t or rescaled-bootstrap; no default); see docs/blind-labels.md
uv run errorbudget coverage <population file> --crops 60 --k 1 --method t --repeats 2000 --seed 0 --cuts 0.7 0.9 --allocation neyman    # how often that range holds the true total, on a population where it is known; see docs/blind-labels.md
uv run errorbudget prediction-1    # pool the twelve recorded counts of Prediction 1 (`coverage`'s files) and apply its pass test; written once, refuses a second run; `prediction-1-tables` makes its tables; see docs/blind-labels.md
uv run errorbudget label-draws initial --crops 10 --k 0 --method log-t --repeats 2000 --seed 1    # guided against random choice of crops on the published labels, per crack class; `--layout-only` prints counts only; see docs/blind-labels.md
```

Tests that read the images are skipped until they are downloaded.

## The demo

`errorbudget demo` runs on a fresh copy with no data and no results folder. Its first line says the example is invented; it writes nothing anywhere, and it ends with exit code 0.

`errorbudget demo --data` needs the images (`errorbudget fetch`); without them it ends with exit code 1 and a sentence that names `errorbudget fetch`. It reads the published labels of the initial and the cycled section only and refuses the stored section, because the stored section's labels are used for three named things and a demo is not one of them. It makes no model read anything. Its table is the table "labels against themselves, averaging" of [`image-quality.md`](image-quality.md), added over the two sections instead of the three. The same table, made from the recorded files `results/coarsen-initial.json` and `results/coarsen-cycled.json`, is here, so that a line of the demo's table can be compared with it; a test holds this table equal to the one made from those files, and is skipped where they are not there.

<!-- demo table: labels against themselves, averaging, initial and cycled -->
| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | length | 0.88 | 0.76 | 0.66 | 0.55 | 0.40 | 0.24 | 45 |
| in-grain | area | 0.99 | 0.99 | 0.97 | 0.93 | 0.86 | 0.75 | 180 |
| hairline | length | 0.91 | 0.81 | 0.73 | 0.62 | 0.47 | 0.25 | 45 |
| hairline | area | 0.99 | 0.99 | 0.97 | 0.94 | 0.88 | 0.73 | 128 |
| open | length | 0.91 | 0.86 | 0.83 | 0.79 | 0.71 | 0.57 | 90 |
| open | area | 1.00 | 1.00 | 1.00 | 0.99 | 0.98 | 0.95 | 180 |
<!-- end demo table -->

Training needs an NVIDIA card with 4 GB of free memory. One run took 86 minutes on a laptop RTX 4060
that was also doing other work.

```bash
uv sync --all-groups
uv run errorbudget realism stored    # can drawn cracks be told from real ones? writes `realism-<section>.json` through the recorder and the squares it was shown as `realism-<section>.npz`; an earlier file of either name is set aside, not replaced
uv run errorbudget train stored      # train with the stored section held out; keeps `models/<name>.pt` and writes `models/<name>.json` through the recorder, with the SHA-256 of the weights; an earlier weights file and its record are set aside together, not replaced; needs the graphics card
uv run errorbudget train initial --pixel-nm 45    # train on images and labels made coarser to 45 or 90 nm; only the initial and the cycled section held out, seed 0: four models in all
uv run errorbudget detect stored     # does that model find drawn and real cracks alike? writes `detect-<section>.json` through the recorder; an earlier file is set aside, not replaced
uv run errorbudget map initial       # how much of every crop of a section a trained model marks
uv run errorbudget draw-map initial --share 0.01 --seed 0    # draw cracks to a share of the area; truth and reading per crop
uv run errorbudget cell-timing       # time a cell model at two discharge rates
uv run errorbudget cell-score        # every simulation of Prediction 4's rule, and its score (--loadings, --resistances: a trial)
```

### Added since the move

```bash
uv run errorbudget verify            # check the downloaded files against the published MD5s
uv run errorbudget section-verdicts <label-draws files> --cost-wrong-accept A --cost-wrong-reject R --cost-more-imaging M    # verdicts between sections, and Prediction 3 when its three files are given; the costs have no default; writes `section-verdicts-k<k>-<method>-<sections>.json` (see docs/blind-labels.md)
uv run errorbudget label-tables <section-verdicts file> --out tables.md    # the tables of a section-verdicts file as Markdown; writes nothing into results/
uv run errorbudget budget-tables <budget file> --section initial --out budget.md    # the table of one recorded error budget between markers; refused when the file is of another section or another length (`--length`); writes nothing into results/
uv run errorbudget cell-tables --out cells.md    # the tables of Prediction 4 from cell-score.json; runs no simulation and refuses a trial; writes nothing into results/
uv run errorbudget prediction-1-tables --out prediction-1.md    # the tables of Prediction 1 from its recorded file; writes nothing into results/
uv run errorbudget readout-tables <section-verdicts file, --k 0> --beside <the --k 1 file> --out readout.md    # the tables of docs/readout.md between markers; refuses a --k 1 file as the headline and a run that did not finish; writes nothing into results/
uv run errorbudget shifted-verdicts initial cycled --layout-only    # how much the reading with every label edge moved would read, and how long; reads no label; the reading itself needs --k, --method, --repeats and --seed (no defaults), writes `shifted-verdicts-initial-cycled.json` (an earlier file is set aside), was recorded once, on 21 December, and compares its rows as published with the recorded section-verdicts file (see docs/error-budget.md)
uv run errorbudget shifted-tables <shifted-verdicts file> --out shifted.md    # the tables of a shifted-verdicts file as Markdown; writes nothing into results/
uv run errorbudget front-page-figure --out front-page.svg    # the figure of the front page as SVG, from the recorded results files (the same ones `front-page-text` reads); a fixed hash salt and no date, so the same files give the same bytes; `--out` must lie outside results/, which it never writes into
uv run errorbudget front-page-text --out front.md    # the blocks of the front page, from five recorded results files (the four of the answer and the prediction table, and `conditions-read.json` for the pixel-size limit), with the times of "How to run" printed from `fresh-clone.json` where that file is there and "not yet timed" where it is not; use `--out` for a byte-for-byte copy (on Windows the screen copy has other line ends)
uv run errorbudget report-text --out report.md    # the sentences of docs/report.md between markers, each from recorded results files and naming its file and field; a file that is not there gives "not yet read", one of a run that did not finish is refused (exit 1); `--only <block> ...` for some; runs no model, no simulation and no scoring step; writes nothing into results/ (`--out` must lie outside it and outside a folder given with `--results`)
uv run errorbudget closing-check --out closing.md    # the closing check: every results file against its own record, every run record against its outputs (SHA-256 of each file, exit code 0, a clean tree at the start, the commit in the history of the checked-out commit), every marked block of every page rebuilt from the recorded files by the command that makes it and compared byte for byte, and every results file a page names; it scores nothing, runs no scoring step and no model, and writes nothing into results/ (`--out` is optional and must lie outside it); exit code 0 when nothing fails, 2 when anything does, 1 on an error; with no results folder it says so and exits 0; the fields of a run record are in docs/checks.md
uv run errorbudget fresh-clone-timing <address> <empty folder> [--level-2]    # clones the repository at the address into the empty folder (outside this project's folder) and times, in that folder, `git clone`, `uv sync` (run as `uv` on the path, else as the program a running `uv run` names, else as `python -m uv`; which is recorded), the one check (`uv run ruff check .`, then `uv run pytest -q`: exit codes, counts of tests passed, skipped, failed and in error, and the reason of each skip) and level 1 of the demo (`uv run errorbudget demo`: exit code, and whether its output says what the front page says it prints and it left the clone's files, as `git status` shows them, as they were); with `--level-2` also `errorbudget fetch` (1.2 GB; its time depends on the connection), `errorbudget check` and `errorbudget demo --data`; level 3 is never run. The steps run without `ERRORBUDGET_HOME` and the running virtual environment, so that nothing reads or writes this project's data or results. A step that does not end well stops the later ones and is recorded as failed. Writes `fresh-clone.json` through the recorder (commit, command, start, end, exit code, output hash, and in the result the commit cloned, the processor, memory and graphics cards, and each step's start, end, seconds and exit code), never committed, and nothing else outside the folder; exit code 0 only if every step ended well, 1 otherwise or if the folder is not empty
```
