# micrograph-error-budget

**When is a number measured from electrode images good enough to decide on?**

Battery makers image an electrode's cut face (a section) and decide from the crack area a model marks. On a public dataset of three sections (initial, cycled, stored), that decision needs:

- **Enough labels.** A few labelled crops cannot say whether cycled and initial differ; for open cracks, more can.
- **Fine pixels.** One step coarser, some readings move too far.
- **A caution.** The stored cell's cracks were reported fine, yet it failed.

## The answer

<!-- front: answer -->
A model reads a whole section. A few small crops are picked at random, more often where it sees cracks. The dataset's own labels for those crops alone give the section's crack total, with a 95% range.

Is the cycled or the initial section's crack area per unit area over 1.2 times the other's? With 10 and 11 crops: open cracks (large), cannot tell (the initial section's crops held no open crack, so no range); hairline cracks (narrow), cannot tell.

Enough (one clear answer in at least 80% of 2000 repeated picks): for open cracks, 80 crops of each section; for hairline cracks, no number tried, up to 80. Pixels: at 32 nm, the finest coarser size tried, some readings had left the 25% band that the [imaging request](docs/imaging-request.md) allows around the readings of the sharp images (22.3 nm); coarser pixels are simulated.

0 of 4 predictions were met. Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end front -->

![Left: ratio of crack totals with its range against the tolerance bands. Right: share of repeated draws giving each answer.](docs/figures/front-page.svg)

<!-- front: figure caption -->
Left: from the first of the 2000 draws, as [the plan](docs/analysis-plan.md) fixed in advance, the ratio of the cycled section's crack total to the initial section's, per unit of area, with its 95% range, against the bands of the tolerances (10%, 20%, 30%, 50%); a case with no range from the first draw is named and not plotted. Right: how many of the 2000 repeated draws give each answer at 20% (over 1.2 times either way; a real difference counts either section being higher, the two sides together): open cracks: 4.9% real difference, 0.0% no difference that matters, 95.1% cannot tell; hairline cracks: 2.3% real difference, 0.0% no difference that matters, 97.7% cannot tell. Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end front -->

## The cell that looked fine

A crack number can look fine while the cell has failed. The dataset's paper reports no robust difference in late grain-boundary cracking between the stored cathode and the initial one, yet at the faster discharge the stored cell delivered almost nothing. This project's own comparison of the two sections ([`docs/verdict.md`](docs/verdict.md)), from the first of the repeated picks and at the tolerance of the answer above, finds more cracking inside grains (in-grain cracks) in the stored section at two of the four crop counts tried and cannot tell at the other two; for the other crack classes it cannot tell. This project names no cause: [`docs/failed-cell.md`](docs/failed-cell.md) says what one added resistance can and cannot explain.

<!-- front: cell table -->
| Cell | C/15, Ah (% of fresh) | C/3, Ah (% of fresh) |
| --- | --- | --- |
| Fresh (two cells) | 3.59, 3.68 | 3.51, 3.53 |
| Cycled | 3.12 (86%) | 3.04 (86%) |
| Stored | 2.68 (74%) | 0.15 (4%) |

C/15 and C/3 are a full discharge in 15 hours and in 3. Fresh is the same condition as the initial section; stored is the paper's calendar-aged cell. One cycled cell and one stored cell: a caution, not a law. Capacity in amp-hours, from the dataset's paper: Tegetmeyer-Kleine and others, arXiv 2608.27162 version 2; supplement, section 'Cell, ageing, and post-mortem sample preparation'.
<!-- end front -->

## The four predictions

<!-- front: four predictions -->
|  | Predicted | Pass mark | Result | The figure that says why | File, recorded step |
| --- | --- | --- | --- | --- | --- |
| Prediction 1 | On drawn cracks (cracks drawn into the images, so the true total is known), the corrected 95% range is honest and the uncorrected one is not | corrected range holds the truth in 92% to 98% of repeats, uncorrected below 80%, at each of three rarities (the share of the image that the drawn cracks cover) | not met | at the share 0.0005 the uncorrected range held the truth in 88.8% of repeats (7101 of 8000) and the corrected range in 95.1% (7604 of 8000) | `results/prediction-1.json`, `p1-score` |
| Prediction 2 | As pixels get coarser, crack length stays usable after crack area has failed | length's limit at least 2 steps of the pixel grid (the pixel sizes tried, each 1.41 to 1.44 times coarser than the one before) beyond area's, for at least 2 of 3 crack types | not met | 0 of 3 crack types passed | `results/coarsen-read.json`, `coarsen-read-all` |
| Prediction 3 | Choosing crops where the model sees cracks beats choosing at random | a narrower range for open cracks in at least 2 of 3 sections | not met | 1 of 3 sections narrower | `results/section-verdicts-k0-log-t-initial-cycled-stored.json`, `p3-verdicts-k0` |
| Prediction 4 | Whether one added resistance (one extra resistance in series with the whole simulated cell) explains the stored cell depends on how it was charged | without a voltage hold at the end of charging, some single added resistance lands near both measured capacities, and with a hold none does; met only if that holds for at least 15 of 20 simulated cells (they differ in coating loading, an assumption: the paper gives none) under each way of charging (own-rate: each discharge follows a charge at its own current; fixed-c3: both discharges follow a charge at C/3) | not met | 0 of 20 cells under own-rate and 0 of 20 cells under fixed-c3 | `results/cell-score.json`, `p4-cell-score` |
<!-- end front -->

## Limits

- The faults other than pixel size (blur, noise, low contrast, streaks and stripes) are simulated. So is the coarser pixel size: it is made in software from the sharp images, not taken with a coarser microscope.
- The published labels are the reference, not the truth.
- Results hold for the labelled part of the top coating only.
- One section per condition, and one failed cell.
- The drawn cracks failed the realism limit set beforehand: a classifier can tell them from real cracks. They can test the arithmetic of Prediction 1, not the reading of real cracks ([`docs/drawn-cracks.md`](docs/drawn-cracks.md)).
- The length measurement loses some diagonal cracks; Prediction 2 gives the same verdict with a corrected length (see [`docs/checks.md`](docs/checks.md)).

## Pages, in the order to read them

- [`docs/readout.md`](docs/readout.md): a mock decision for an invented buyer on two sections, with how sure it is, what to label next and what waiting costs.
- [`docs/imaging-request.md`](docs/imaging-request.md): the one-page request for images, written from the limits found here.
- [`docs/pilot-plan.md`](docs/pilot-plan.md): the one-page pilot plan: who supplies what, how incoming images are accepted or returned, the milestones and decision points, and what the pilot cannot show.
- [`docs/report.md`](docs/report.md): the report: what was asked, done and found for the data, image quality, the error budget, correction and verdict, and the failed cell, every figure written from a recorded file.
- [`docs/reasons.md`](docs/reasons.md): each design choice, what else was considered, why it lost, and the page that states it.
- [`docs/data.md`](docs/data.md): where the images come from and what the checks found.
- [`docs/label-record.md`](docs/label-record.md): who made each label, and what they had already seen.
- [`docs/drawn-cracks.md`](docs/drawn-cracks.md): how test cracks are drawn, and how far they can be trusted.
- [`docs/image-quality.md`](docs/image-quality.md): how pixels are made coarser, and the choices fixed in advance.
- [`docs/blind-labels.md`](docs/blind-labels.md): how crops are picked at random with known odds, hidden for labelling by hand, and weighted back.
- [`docs/labelling-protocol.md`](docs/labelling-protocol.md): the one page for whoever paints the cracks on the crops in ImageJ; the macro is `tools/label-crops.ijm`.
- [`docs/error-budget.md`](docs/error-budget.md): the lines of one error budget per measurement, what each is and is not, why a bias is not added in, and the budgets of the three sections.
- [`docs/verdict.md`](docs/verdict.md): how two sections are given one of the three answers, the tolerance, the cost of acting now, and the verdicts between the three sections.
- [`docs/failed-cell.md`](docs/failed-cell.md): a cell model with a charge, a rest and one added resistance, its assumed values, and what is not known about the stored cell.
- [`docs/related-work.md`](docs/related-work.md): the nearest work, and what is and is not claimed here.
- [`docs/analysis-plan.md`](docs/analysis-plan.md): every rule by which the final run was scored and reported, fixed on 20 December 2026 before it.
- [`docs/checks.md`](docs/checks.md): how the work is checked, and the numbers fixed before the results.
- [`docs/commands.md`](docs/commands.md): every command, what it reads and what it writes.

## How to run

Three levels, each needing more than the one before.

<!-- front: times note -->
The times are of one fresh clone in an empty folder, made by `errorbudget fresh-clone-timing` on 21 December 2026 at commit `bb5548bdeeb5`, on Intel(R) Core(TM) Ultra 9 185H, 31 GB of memory, graphics card: NVIDIA GeForce RTX 4060 Laptop GPU, 8188 MiB; no step uses the graphics card. Another machine will differ, and a download time depends on the connection. `uv sync` used the packages already in uv's cache on this machine; a first install downloads them. They are in `results/fresh-clone.json`.
<!-- end front -->

A fresh clone holds the code, the tests and the pages, and none of the images, the trained models or the results files; the one exception is `docs/demo/data.json`, which holds recorded rows that the demo page looks up. It can run every test that needs no data and the first level of the demo, and, with the download, check the data and remake the published labels' table at coarser pixels. It cannot remake the models, any model's readings, any draw on the published labels (each starts from a trained model's reading of the whole section), any verdict or any prediction's score without a graphics card and many hours: every table on these pages was made from results files on one laptop, and is held to them by tests that skip without those files.

### First level: no data, no graphics card

**Needs:** [uv](https://docs.astral.sh/uv/) (`pip install uv` gets it), which fetches Python `3.12`, the one version the project allows, if it is missing; nothing else: no images, no results folder. Clone the repository (`git clone <the address of this repository>`) and work in its top folder. The commands are written for a shell where `&&` works; in an older Windows PowerShell, type the two halves one after the other.

**Runs:**

```bash
uv sync
uv run ruff check . && uv run pytest -q    # the one check; ends with exit code 0
uv run errorbudget demo
```

**Prints:** the check, which takes minutes, passes on a fresh copy, and says how many tests it skipped because they need the images or the results files, which a fresh copy does not have, or the training packages or the cell-simulation package, which are not installed by default; a run that reports a skip has not checked the page's numbers. `demo` runs the whole method on an invented example with a known answer, with no image and no model, and says so in its first line: a built population of crops for two sections, a few crops drawn with known odds, the corrected total of each section with its range and the known total inside it, the verdict between the two sections at the four tolerances with the tolerances where it flips, the cost table with example costs marked as assumptions, and how often the range held the known total over repeated draws. It writes nothing and ends with exit code `0`.

<!-- front: time first level -->
**Time:** `git clone` 4.5 s; `uv sync` 4.2 s; the one check 204 s (2081 tests passed, 180 skipped, exit code 0); `demo` 2.8 s (exit code 0; its output is what this page says it prints).
<!-- end front -->

To see the recorded results without running anything, open [`docs/demo/index.html`](docs/demo/index.html) in a browser, from the file: set a pixel size, a number of labelled crops, a crack class and a tolerance, and read the recorded row. It computes nothing and needs no network.

### Second level: the images downloaded, no graphics card

**Needs:** the first level, and the images, a large download that is never stored in this repository. No graphics card and no trained model.

**Runs:**

```bash
uv run errorbudget fetch    # 1.2 GB from Figshare and Zenodo, into data/
uv run errorbudget check    # every number in docs/data.md
uv run errorbudget demo --data
```

**Prints:** `fetch` prints each file's size and whether its checksum is the published one; `check` prints each data check's name and its figures; `demo --data` prints the published labels of the initial and the cycled section made coarser against themselves (labels only, no model), as the table "labels against themselves, averaging" of [`docs/image-quality.md`](docs/image-quality.md) for those two sections. Each line ends with `same` where it equals the line made from the recorded files, `DIFFERS` where it does not, and `none` where there is no recorded file, as on a fresh copy. The recorded table for the two sections is in [`docs/commands.md`](docs/commands.md). Without the images `demo --data` ends with exit code `1` and a sentence naming `errorbudget fetch`. The stored section is held back, so that nothing is tuned on it and its labels are read only for its error budget, for Prediction 3 and for the corrected totals; `demo --data` does not read it.

<!-- front: time second level -->
**Time:** not yet timed.
<!-- end front -->

### Third level: a graphics card

**Needs:** the second level, an NVIDIA graphics card with enough free memory (how much: [`docs/commands.md`](docs/commands.md)), and for the cell simulations PyBaMM, which has its own install group (`uv sync --all-groups`).

**Runs:** not run by the demo. Each step is one command, and [`docs/commands.md`](docs/commands.md) gives every command with its arguments and says what it reads and writes. The steps are: training the models (`uv sync --all-groups` brings the training packages), the readings at coarser pixels and under the image conditions, the maps of each model's reading of a section, the draws on the published labels, the verdicts between sections, the error budgets, the scores of the predictions and the cell simulations.

**Prints:** results files under `results/`, which are not in the repository. Each records its commit, command, start, end, exit code and a hash of its result; the details, and the files that do not, are in [`docs/checks.md`](docs/checks.md). From them `uv run errorbudget front-page-text` and `uv run errorbudget front-page-figure --out front-page.svg` make the answer, the figure's caption, the prediction table, the times and the figure of this page. The cell table is made from figures cited from the paper, not from results files.

<!-- front: time third level -->
**Time:** not timed: `errorbudget fresh-clone-timing` does not run any step of this level.
<!-- end front -->

## Credits

This project builds on existing work, cited in full in [`docs/related-work.md`](docs/related-work.md).

- The crack dataset's authors (Tegetmeyer-Kleine and others, 2026): the images, the labels and the stored cell.
- Furat and others (2022 and 2024): crack measurements from sharpened microscope images, with a surface estimate and a rate study.
- Satellite mapping (Olofsson and others, 2014) and prediction-powered inference (Angelopoulos and others, 2023): correcting a mapped area with a few checked samples.
- Dahari and others (2022): combining sharp two-dimensional images with coarser three-dimensional scans.
- Polaron (2026): two posts describing tools that score how unfamiliar an image is to a model.
- ImageRep (Dahari and others, 2025): the error from imaging too small an area.
- Norris and others (2024): segmentation error carried into transport.

## Licence

- Code: MIT.
- Images and labels: Creative Commons Attribution, by their authors, not redistributed here. See [`docs/data.md`](docs/data.md).
