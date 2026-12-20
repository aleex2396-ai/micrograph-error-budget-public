# micrograph-error-budget

**When is a number measured from electrode images good enough to decide on?**

Battery teams cut an electrode open, photograph it with an electron microscope, let a model mark the
cracks, and decide something from the total. This project measures how wrong that total can be, where the
error comes from, and whether the decision survives it. The answer is one of three: the difference is
real, any difference is smaller than you care about, or the images cannot tell you and this is what to
collect next.

**Status: foundations.** The data are fetched and checked, the labels traced to who made them, and
cracks of known geometry can be drawn into real images. Those drawn cracks can still be told from real
ones, which limits what they may be used for. The verdicts between the three sections, from the dataset's published
labels, are in [`docs/verdict.md`](docs/verdict.md#result-the-verdicts-between-the-sections). Prediction 2 (crack length stays usable at coarser pixels than crack area) has been scored and is not met:
no crack type passed, and two of three were needed.
Note (20 December 2026): the length measurement used for this result loses the length of some diagonal cracks
(see the row on crack length in [`docs/checks.md`](docs/checks.md)). Its size was measured on these sections on
20 December: a corrected length gives a total crack length 1.001 times this one in each of the three sections'
labels (`results/length-check.json`), and the same reading made with the corrected length gives every ratio
within 0.002 of the scored ones, the same limits and the same verdict
(`results/coarsen-read-length-2026-12-20.json`, run record `results/runs/coarsen-read-length-20261220.run.json`).
The result of 19 December stands as scored. The tables are in
[`docs/image-quality.md`](docs/image-quality.md#result-of-prediction-2).
Prediction 1 (the corrected range holds the true total in 92% to 98% of repeats and the uncorrected one in less than 80%) has been scored and is not met: at the share 0.0005 the uncorrected range held it in 88.8% of repeats (7101 of 8000), which is not below 80%
([`docs/blind-labels.md`](docs/blind-labels.md#result-of-prediction-1)).
Prediction 3 (choosing crops where the model sees cracks gives a narrower range) has been scored and is not met: the guided choice gave the narrower range for open cracks in 1 of 3 sections, and 2 were needed
([`docs/blind-labels.md`](docs/blind-labels.md#result-of-prediction-3-and-the-corrected-totals)).
Prediction 4 (whether one added resistance explains the stored cell depends on how it was charged) has been scored and is not met: it holds for 0 of 20 cells under each of the two ways of charging, and 15 were needed under each
([`docs/failed-cell.md`](docs/failed-cell.md#result-of-prediction-4)).
The reading of the three sections under the other image conditions (simulated blur, noise, low contrast, streaks and stripes, and three pairs) is reported in
[`docs/image-quality.md`](docs/image-quality.md#result-under-the-other-conditions); the tables of both results are written by `errorbudget result-tables`.
The limits for imaging that follow from the two readings (provisional: the faults are simulated) are in
[`docs/image-quality.md`](docs/image-quality.md#limits-for-imaging), and the one-page request written from them by `errorbudget imaging-request` is
[`docs/imaging-request.md`](docs/imaging-request.md).
Each of those limits as pixels across a typical crack is in [`docs/image-quality.md`](docs/image-quality.md#limits-as-pixels-across-a-crack); how crack types turn into each other and the look-alikes are described there too, each recorded once on 20 December from commit `cecb2e0`; each kind of look-alike is quoted as its total with four size bands beside it.

- [`docs/data.md`](docs/data.md): where the images come from and what the checks found.
- [`docs/label-record.md`](docs/label-record.md): who made each label, and what they had already seen.
- [`docs/drawn-cracks.md`](docs/drawn-cracks.md): how test cracks are drawn, and how far they can be trusted.
- [`docs/image-quality.md`](docs/image-quality.md): how pixels are made coarser, and the choices fixed in advance.
- [`docs/blind-labels.md`](docs/blind-labels.md): how crops are picked at random with known odds, hidden for labelling by hand, and weighted back.
- [`docs/labelling-protocol.md`](docs/labelling-protocol.md): the one page for whoever paints the cracks on the crops in ImageJ; the macro is `tools/label-crops.ijm`.
- [`docs/error-budget.md`](docs/error-budget.md): the lines of one error budget per measurement, what each is and is not, why a bias is not added in, and the budgets of the three sections.
- [`docs/verdict.md`](docs/verdict.md): how two sections are given one of the three answers, the tolerance, the cost of acting now, and the verdicts between the three sections.
- [`docs/readout.md`](docs/readout.md): a mock decision for an invented buyer on two sections, with how sure it is, what to label next and what waiting costs.
- [`docs/failed-cell.md`](docs/failed-cell.md): a cell model with a charge, a rest and one added resistance, its assumed values, and what is not known about the stored cell.
- [`docs/related-work.md`](docs/related-work.md): the nearest work, and what is and is not claimed here.
- [`docs/analysis-plan.md`](docs/analysis-plan.md): every rule by which the final run was scored and reported, fixed on 20 December 2026 before it.
- [`docs/checks.md`](docs/checks.md): how the work is checked, and the numbers fixed before the results.

## How to run

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run errorbudget fetch    # 1.2 GB from Figshare and Zenodo, into data/, never committed
uv run errorbudget check    # every number in docs/data.md
uv run errorbudget coarsen initial    # published labels at coarser pixels, against themselves; no card
uv run errorbudget length-check initial cycled stored    # how far the length of the published labels moves between the two ways of measuring it, 2026-12-18 and 2026-12-20, so it takes no `--length`; labels only, no card
uv run errorbudget coarsen-read initial cycled stored    # score Prediction 2: each section's held-out model reads coarsened images
uv run errorbudget coarsen-read initial cycled stored --length 2026-12-20    # the same reading with the alternative way of measuring length, written to its own file; with no `--length` the length is 2026-12-18, which every earlier result used (limits of 2026-12-20 in docs/checks.md)
uv run errorbudget coarsen-read initial cycled stored --retrained    # the same, and beside it (not scoring) each section's models retrained at 45 and 90 nm, those that exist, read the coarse image itself; written to `coarsen-read-retrained.json`, or with `--length 2026-12-20` to `coarsen-read-length-2026-12-20-retrained.json`
uv run errorbudget read-conditions initial cycled stored --seed 0    # each held-out model reads its section under the fixed list of image conditions (blur, noise, low contrast, streaks, stripes, pairs); ratios to full sharpness, no limit; seed has no default
uv run errorbudget detect-conditions initial cycled --layout-only    # how many real cracks stand alone, per width, and how long the reading of how often real and drawn cracks are still found under every condition would take, and the share of the cracks read if that passes two hours; loads no model, writes nothing; the stored section is refused; the reading itself is `detect-conditions initial cycled --seed 0` (see docs/image-quality.md, "Real and drawn cracks under the same conditions"; recorded once on 20 December from commit `7d37068`)
uv run errorbudget budget initial --width W --top T --bottom B --share S --seeds 0 1 2    # one error budget per measurement (area imaged, segmentation, label edges, image quality) in one table; every flag is required, there is no default layout; see docs/error-budget.md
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
uv run errorbudget readout-tables results/section-verdicts-k0-log-t-initial-cycled-stored.json --beside results/section-verdicts-k1-log-t-initial-cycled-stored.json --out tables.md    # the tables of docs/readout.md as Markdown between markers, from the results file of `section-verdicts` made with `--k 0` and the one made with `--k 1` beside it; refuses a `--k 1` file as the headline and a file that is not a finished run; writes nothing into results/ (`--out` must lie outside it)
uv run errorbudget shifted-verdicts initial cycled --k 0 --method log-t --repeats 2000 --seed 1    # the verdicts between the initial and the cycled section with every label edge moved by half a pixel and one pixel (area only; the stored section is refused), compared with the recorded `section-verdicts` file; no model, no card; every flag is required; `--layout-only` prints counts and an estimate of the length of the run and reads no label or map value; see docs/error-budget.md, "Does the verdict change when label edges move?"
uv run errorbudget shifted-tables results/shifted-verdicts-initial-cycled.json --out shifted.md    # the tables of a `shifted-verdicts` results file as Markdown; writes nothing into results/ (`--out` must lie outside it)
```

Tests that read the images are skipped until they are downloaded.

Training needs an NVIDIA card with 4 GB of free memory. One run took 86 minutes on a laptop RTX 4060
that was also doing other work.

```bash
uv sync --all-groups
uv run errorbudget realism stored    # can drawn cracks be told from real ones?
uv run errorbudget train stored      # train with the stored section held out
uv run errorbudget train initial --pixel-nm 45    # train on images and labels made coarser to 45 or 90 nm; only the initial and the cycled section held out, seed 0: four models in all
uv run errorbudget detect stored     # does that model find drawn and real cracks alike?
uv run errorbudget map initial       # how much of every crop of a section a trained model marks
uv run errorbudget draw-map initial --share 0.01 --seed 0    # draw cracks to a share of the area; truth and reading per crop
uv run errorbudget cell-timing       # time a cell model at two discharge rates
uv run errorbudget cell-score        # every simulation of Prediction 4's rule, and its score (--loadings, --resistances: a trial)
```

## Licence

- Code: MIT.
- Images and labels: CC BY 4.0, by their authors, not redistributed here. See [`docs/data.md`](docs/data.md).
