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
- [`docs/failed-cell.md`](docs/failed-cell.md): a cell model with a charge, a rest and one added resistance, its assumed values, and what is not known about the stored cell.
- [`docs/related-work.md`](docs/related-work.md): the nearest work, and what is and is not claimed here.
- [`docs/analysis-plan.md`](docs/analysis-plan.md): every rule by which the final run was scored and reported, fixed on 20 December 2026 before it.
- [`docs/checks.md`](docs/checks.md): how the work is checked, and the numbers fixed before the results.

## How to run

The commands are in [`docs/commands.md`](docs/commands.md).

## Licence

- Code: MIT.
- Images and labels: CC BY 4.0, by their authors, not redistributed here. See [`docs/data.md`](docs/data.md).
