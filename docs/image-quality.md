# Image quality: pixels that are too coarse

Study 1 asks when an image is too coarse to measure cracks. This page says how coarser pixels are
made here, which choices were fixed before any result, and what the first piece can and cannot show.
**Two results are reported on this page: Prediction 2 is not met, see "Result of Prediction 2" below, and the reading of the three
sections under the other image conditions, see "Result under the other conditions".** Every number comes from a recorded run, with its commit,
command, times, exit code and output hash. Every table in the two results is the output of `errorbudget result-tables`, pasted whole
between a comment that names it and a comment that ends it, and a test compares each with the command's output on the results files.

## What is done, and what is not

The published images and labels are taken as they are and made coarser by software. That is **not** the same
as a picture taken with a coarser microscope: a real coarse image would also have its own noise, its own
blur and its own scan time. This is the cleanest test of pixel size alone, and nothing more.

## The two ways to make a pixel larger

Both work for any real factor of 1 or more, and give `floor(n / factor)` pixels along each side. The edge
that does not fill a whole larger pixel is dropped. At factor 1 both return the input unchanged.

- **Averaging** stands for a detector that collects everything falling on the larger pixel. Each new pixel
  covers a square of the old grid and takes the mean of the old pixels under it, a part-covered old pixel
  counting by the fraction covered. Example: the row `0, 6, 12` at factor 1.5 gives `2, 10`.
- **Sampling** stands for a scanning beam that visits one point per pixel. Each new pixel takes the value of
  the old pixel under its centre. Example: `0, 1, 2, 3` at factor 2 gives `1, 3`.

A **label** (cracks marked yes or no) is coarsened the same way and then marked where the result is at
least one half: with averaging, a new pixel is marked when at least half of it is covered by the crack; with
sampling, when its centre pixel is marked. A line one pixel wide therefore vanishes under averaging at factor
4, and under sampling survives only if it happens to pass through the centre row.

## Choices fixed in advance

These were written in the issue for this piece before any result and are not tuned afterwards.

- Pixel sizes: 32, 45, 64, 90, 128 and 180 nm. The sections are 22.3 to 22.4 nm per pixel.
- The two ways above, both reported for every size.
- A coarse label pixel is marked when at least half covered (averaging) or when its centre is marked (sampling).
- Only tiles that do not overlap are counted: those whose row and column numbers are both even, the rule the
  training score already uses.
- Crack classes: the three published ones, and the union of the three ("any"), which is coarsened as one label.
- Count, length and area are measured with `measure.py` (see [`checks.md`](checks.md)), converted to nanometres
  (length times the pixel size, area times its square), summed over tiles and reported against the same sums
  at full sharpness. The spread of the per-tile ratios (lower quartile, median, upper quartile) is reported
  too, over the tiles that have any of that quantity at full sharpness.
- Crack width is reported in pixels: the mean width at full sharpness (area over length, in nanometres)
  divided by the pixel size. It says how many coarse pixels lie across a typical crack.
- Enlarging, for the model reading: the coarsened image is enlarged back to exactly the tile's shape by
  bilinear interpolation. Output pixel `i` sits at coarse coordinate `(i + 0.5) / factor - 0.5`, clamped to the coarse image, so the
  edge that coarsening dropped is filled by the nearest coarse values. Every output value is a weighted mean of
  coarse values, so none lies outside the range of the coarse image. The enlarged image is not rounded to whole
  grey levels. At factor 1 (full sharpness) the model is handed the tile unchanged, so that row is the model's
  ordinary reading.

**Retrained at coarser pixels** means a model trained on images and labels that were first made coarser to the
pixel size it will read, instead of one trained at full sharpness and handed an image that was made coarser and
enlarged back. It is shown beside the scored reading and does not score it (rule 5 below). Four models are
fixed here, before any exists: 45 nm and 90 nm, for the initial section held out and for the cycled section
held out, seed 0; the stored section is not used, and no other size, section or seed is trained without a new
decision. The images are made coarser by averaging, as above, and each class's label by averaging and marking
where at least half is covered, so a crack narrower than half a coarse pixel is not in the labels the model
learns from (at the real pixel sizes, 22.28 to 22.38 nm, a line one pixel wide is already gone at 45 nm and one two pixels wide at 90 nm); the description written beside each model counts the
labelled pixels of each class that the coarse labels hold against the full-sharpness ones. Steps, batch and seed
are as at full sharpness. The crop is not: a tile is 1,024 pixels and has 506 to 509 at 45 nm and 253 or 254 at
90 nm, fewer than the 512 of a full-sharpness crop, so the crop is the largest multiple of 32 (the network's total
stride) that fits inside the smallest coarse training tile, drawn at random positions as at full sharpness: 480
coarse pixels at 45 nm and 224 at 90 nm. A crop of 480 pixels at 45 nm covers 1.9 times the width of sample of a
full-sharpness crop and one of 224 at 90 nm covers 1.8 times, and the network sees fewer pixels in each (480 by 480
and 224 by 224 against 512 by 512), so the retrained models differ from the full-sharpness ones in more than pixel
size; this is one reason they are shown beside and do not score.
The reading (`errorbudget coarsen-read ... --retrained`) hands such a model the section's tiles made coarser to
its size, with no enlarging back, measures count, length and area on that coarse grid, and converts them to
full-sharpness pixels (length times the factor, area times its square, count as it is) before taking the ratio
to the full-sharpness model's reading of the same tiles, in the band of rule 3. A size with no model is
reported as no model, not as zero. Length is measured with the measurement that is the default at the commit
the reading is run from, which the results file records, and no smallest-object rule is applied: a crack one
coarse pixel wide is at the limit of what the measurement can read. Their result is reported below, under "Result of
Prediction 2", beside the scored reading and not scoring it.

## How Prediction 2 is scored

Prediction 2 (see [`checks.md`](checks.md)): crack length holds within 25% at pixels at least 1.5 times
coarser than crack area does, for at least 2 of 3 crack types. That pass mark does not say what is measured
or how. The rule below was fixed on 19 December 2026, before any coarsening result on a real section was read.

1. **A model's reading is scored, not the labels.** Each section is read by the model trained with that
   section held out (seed 0), on the section's non-overlapping labelled tiles, at full sharpness and at 32,
   45, 64, 90, 128 and 180 nm. The coarsened image is enlarged back to the full-sharpness grid before the
   model reads it.
2. **Averaging scores it.** Sampling is shown beside it.
3. **What holds.** For each of the three crack types (in-grain, hairline, open; "any" is not a type) and for
   each of length and area: the total over the three sections, as a ratio to the same total at full
   sharpness. The quantity holds while that ratio stays between 0.75 and 1.25. Its limit is the coarsest
   pixel size before the first failure: full sharpness if it already fails at 32 nm, 180 nm if it never fails.
   Failure is looked for from 32 nm upward; a ratio that comes back inside the band at a coarser size
   does not move the limit. A ratio of exactly 0.75 or 1.25 holds. If a type's total for a quantity is
   zero at full sharpness, that type does not pass. Ratios are compared as computed, without rounding.
4. **When a type passes.** When the limit for length is at least two grid steps coarser than the limit for
   area. One step is 1.41 to 1.44 times, so two steps (about 2 times) is the first that
   meets "at least 1.5 times". If area never fails by 180 nm, the type does not pass.
5. **Shown beside it, not scoring:** the labels coarsened with no model (what pixel size alone does, the
   first piece below), models retrained at coarser pixels, and drawn cracks.

How the coarsened image is enlarged is not part of this rule; it is fixed below, under
"Choices fixed in advance", before that piece's first run.

## The model reading

Written with the code and before the reading was run on any real section; not tuned afterwards.

- **The model.** Each section is read by `results/models/<section>-seed0.pt`, the model trained with that
  section held out, and by no other file. The file's SHA-256 is written into the output.
- **Marking and measuring.** A class is marked where the model's probability is above 0.5, the same threshold the
  training score and `errorbudget map` use. Count, length and area of each of the three crack classes are
  measured with `measure.py` on the enlarged image's marks, so on the full-sharpness grid: lengths are in
  nanometres of the section's own pixel size, areas in its square. Totals are summed over the tiles that do not
  overlap, then over the three sections.
- **Scoring.** By the rule above, on those totals; the score function is a pure function of a table of totals
  (`errorbudget.coarse_reading.score`). Averaging scores; sampling is scored the same way and printed beside it.

## How to run the model reading

`uv run errorbudget coarsen-read initial cycled stored` reads all three sections (all three are needed: the
score is over their totals), with the trained models in `results/models/`. It writes `results/coarsen-read.json`
through the results-file writer (commit, command, times, exit code, hash of the output) and prints, per crack
type, the ratios of length and area to full sharpness at each pixel size, each quantity's limit, and whether
Prediction 2 is met. It is run once, from a clean commit, after the models are trained; a run cut short is not a
result. The tables in "Result of Prediction 2" are written by `uv run errorbudget result-tables` from the results
files (it reads them and writes nothing into the results folder; `--out` names a file outside it).

## Other ways an image falls short

These five ways of making an image worse are simulated by software on the published images; none is a measurement of a microscope.
They are blur, noise, low contrast, charging streaks and ion-milling stripes, each a function in `src/errorbudget/degrade.py`
from an 8-bit image to an 8-bit image of the same shape, with one number (the dial) for how strong it is. This section
says what each dial means, what each strength rests on, and which conditions are fixed. The strengths and the pairs below were
written down before any model read a degraded image and are not tuned afterwards. **No limit is reported in this section, and no
real image was degraded for it, so it holds no picture and no figure from a real image. The reading of the conditions by a model is
reported in "Result under the other conditions", below.**

### The five, and what the strengths rest on

| Function | The dial | What it does | What its strengths rest on |
| --- | --- | --- | --- |
| `blur` | extra blur: the standard deviation, in pixels, of a Gaussian | Smooths the image by that much more, on top of the blur it already has. Borders reflect. Blurring by `a`, then by `b`, is blurring by the square root of `a` squared plus `b` squared. | **The blur fitted on each section** (`appearance.fit_look`): its narrow Gaussian, whose standard deviation is in pixels of that section's own grid. `degrade.fitted_multiple(sigma, look)` gives a strength as a multiple of it once a section has been fitted. No fit was run for this piece, so this page states no fitted value. |
| `noise` | standard deviation, in grey levels | Adds independent Gaussian noise to every pixel, from a seed or a NumPy generator. | **Simulated.** Nothing measured. |
| `low_contrast` | a share from 0 to 1 | Pulls every grey level towards the image's mean by that share of its distance, so a difference between two levels shrinks to (1 minus the share) of itself and the mean stays. | **Simulated.** Nothing measured. |
| `streaks` | strength, in grey levels | Along each scan row, a step from one pixel to the next leaves a trail on the pixels after it (to its right, left to right along the row), in that row only: the dial times the step's height as a share of 255, dying away as `exp(-distance / 32)` with the length 32 pixels (the constant `STREAK_LENGTH`). A step to brighter leaves a bright trail, to darker a dark one; the trails of all earlier steps in the row add. | **Simulated.** No measured streak strength is used, and the length of 32 pixels was chosen, not measured. |
| `stripes` | strength, in grey levels | Adds one value to every pixel of each column. The values come from seeded white noise smoothed over 16 columns (`STRIPE_SMOOTHING`), set to mean 0 and to a standard deviation across the columns equal to the dial, before rounding. | **Simulated.** No measured stripe strength is used, and the 16 columns were chosen, not measured. |

Why the four are simulated: the published images were contrast-stretched and clipped at black (see [`data.md`](data.md)), so the dose
and the detector noise that made them cannot be recovered from them. A noise level, a loss of contrast, a charging streak and a
milling stripe cannot be read off them either, so no measured value of any of the four is used.

On a textured image every small step between neighbouring pixels leaves a small trail, and the trails add: at each pixel the change
is the strength times the pixel's grey level less a weighted mean of the grey levels before it in the row (weights dying away over
32 pixels), as a share of 255. On a steady slope of g grey levels per pixel this comes to 32.5 × (1 − exp(−k/32)) times the strength times g / 255 at the k-th pixel, about 32.5 × from 100 pixels on.

### Rounding, keeping within range, and what is cut off

All five work in floating point on the image and round half away from zero at the end (0.5 becomes 1, 2.5 becomes 3), then keep the
result within 0 to 255. Each returns the image alone, or with `count=True` the image and the share of pixels that keeping within
range changed (their rounded value was below 0 or above 255). A dial of zero returns the input unchanged, bit for bit, with a share of 0.
`blur` and `low_contrast` never leave the range of the image, so they cut nothing off.

**Added noise is cut off at black where the image is already black.** 28% to 30% of each panorama sits at exactly grey level 0 (see
[`data.md`](data.md)), and a black pixel can only gain from added noise: about half of its draws fall below 0 and are lost, so in
those regions the result is not Gaussian noise of the asked spread. Streaks and stripes are cut off in the same way wherever they
push a pixel below 0 or above 255. The share is reported with `count=True` (for a condition, one share per step) whenever a
condition is run; it is not assumed small. The result is also whole grey levels anywhere from 0 to 255, where the published images use only 63 to 72 of the 256.

The dial is the standard deviation of the Gaussian as `scipy.ndimage.gaussian_filter` takes it. On the pixel grid the
weights are the Gaussian sampled at whole pixels, and at a blur of 0.5 pixel their own spread is 0.46 pixel, a little under the
dial; at 0.75, 1 and 2 pixels the spread of the weights is within 0.1% of the dial (both computed from the weights, before rounding).

### The conditions, fixed in advance

`degrade.conditions()` returns this list, always the same, 15 single conditions and 3 pairs, each a name and its steps in the order
applied. `degrade.apply(image, condition, seed, nm_per_px)` applies one to an image; the same seed gives the same image, and every
step that draws random numbers has its own generator made from the seed and the step's place.

| Name | Steps, in order | The strength means |
| --- | --- | --- |
| `blur-0.5`, `blur-1`, `blur-2` | `blur` | 0.5, 1 or 2 pixels of extra blur |
| `noise-5`, `noise-10`, `noise-20` | `noise` | 5, 10 or 20 grey levels |
| `low-contrast-0.25`, `low-contrast-0.5`, `low-contrast-0.75` | `low_contrast` | a quarter, a half or three quarters of the way to the mean |
| `streaks-10`, `streaks-20`, `streaks-40` | `streaks` | 10, 20 or 40 grey levels |
| `stripes-5`, `stripes-10`, `stripes-20` | `stripes` | 5, 10 or 20 grey levels |
| `coarsen-45+noise-10` | coarsen to 45 nm, then `noise` 10 | coarser pixels with noise |
| `coarsen-45+blur-1` | coarsen to 45 nm, then `blur` 1 | coarser pixels with blur |
| `streaks-20+noise-10` | `streaks` 20, then `noise` 10 | charging with detector noise |

The three pairs are chosen by what trades against what at the microscope: coarser pixels with noise, coarser pixels with blur, and
noise with streaks. In the pair of streaks and noise, streaks come first and noise is added to the streaked image, because the
charge builds in the specimen before the detector reads it; this order is a choice, not a measurement. In a pair with coarsening, the coarsening comes first, by averaging as `coarsen` does it for Prediction 2 (the
result smaller and not rounded), and the second step works on the coarsened grid, in coarsened pixels. So `blur-1` after coarsening to 45 nm
is a blur of one 45 nm pixel, about two pixels of the original grid (22.3 nm each), not one. Coarsening to a size needs the image's own
pixel size, passed as `nm_per_px`.

A section is read under these conditions by `uv run errorbudget read-conditions <section> [<section> ...] --seed <n>` (run once, on 20 December 2026 at commit `63c82d8`, on the initial, cycled and stored sections with seed 0: `results/conditions-read.json`, run record `results/runs/read-conditions-all.run.json`; its result is reported in "Result under the other conditions", below). Each named section is read by its own held-out model, the same file and the same 0.5 cut-off as above, on the same tiles that do not overlap. Every tile is read once at full sharpness and once under each of the 18 conditions of the list, made by `degrade.apply`; a condition that makes the pixels larger (the first two pairs) is enlarged back to the tile's own grid, by the enlarging fixed above, before the model reads it, and count, length and area of each crack class are measured as for Prediction 2, in nanometres of the section's own pixel. The noise and the stripes of a tile are drawn from a seed made from the command's seed and the tile's section and number alone, so the same seed gives the same result whichever other tiles or sections are read with it; on one tile the three strengths of noise, and of stripes, are one draw scaled, so they are not independent samples; the seed has no default and is written into the result. For each condition, class and measure the result holds the total over the tiles, its ratio to full sharpness and whether that ratio lies within 0.75 to 1.25 (a ratio on the edge holds, nothing is rounded, and a zero total at full sharpness gives no ratio and does not hold), also for the named sections added together, and for each section the share of pixels each step cut off at black or white, taken from `degrade`'s own count. It derives no limit and ranks no condition. It writes `results/conditions-read.json` through the results-file writer.

### What this does and does not show

It shows that each function does what its row says, with the dial in the stated unit, on built images (below). It does not show that
a degraded image is what a worse microscope would give: the images are the published ones with a simulated fault added. The
conditions are listed here and read with a model below, in "Result under the other conditions"; the limits for imaging are derived in "Limits for imaging", below, and any picture comes later.

`tests/test_degrade.py` checks, on built images: a dial of zero returns the input bit for bit; a sharp step edge blurred by `s` has a
fitted width of `s` within 3%, and blurring by `a` then `b` equals blurring by the root of the sum of squares within one grey level away
from the borders; noise on flat mid-grey has the asked standard deviation within 2% and a mean shift under 0.5 grey level, the same seed
gives the same image and another seed another; low contrast turns two levels `a` and `b` into levels whose difference is
(1 minus the share) times `b` minus `a` within rounding, and keeps the mean; stripes change every column by one value down its whole
length, with the standard deviation of the change equal to the strength within 5%, and nothing else; streaks change only the pixels
after a step in the same row, the first one by the strength within rounding after a full-range step, and the trail is under 5% of that
after three times the length; no pixel is clipped on mid-grey, and the share clipped on an image with a black region equals a hand count;
the list of conditions is the same every time, every name is unique and every entry can be applied. See [`checks.md`](checks.md).

## Result of Prediction 2

Note (20 December 2026): the length measurement used for this result loses the length of some diagonal cracks
(see the row on crack length in [`checks.md`](checks.md)). Its size was measured on these sections on 20 December: a
corrected length gives a total crack length 1.001 times this one in each of the three sections' labels
(`results/length-check.json`), and the same reading made with the corrected length gives every ratio within 0.002
of those in the two tables of the model's reading below, the same limits and the same verdict (`results/coarsen-read-length-2026-12-20.json`, run record
`results/runs/coarsen-read-length-20261220.run.json`). The result of 19 December stands as scored.

**Prediction 2 is not met: no crack type passes, and two of the three were needed.** Scored on averaging, on
a model's reading of coarsened images, over the three sections, by the rule fixed above (0 of 3 types pass).

**Where it comes from.** One run: `errorbudget coarsen-read initial cycled stored`, at commit `fa45171`, exit
code 0, working tree clean at the start and at the end, started 19 December 2026 at 22:41 and ended at 22:48
(laptop time). Its output is `results/coarsen-read.json`; its run record is `results/runs/coarsen-read-all.run.json`.
The run was made once and has not been repeated. Each section was read by one model, the one trained with that
section held out (seed 0), so no spread between models or between runs is known. Both files are outside Git, like
all results. The tiles read were the ones that do not overlap: 48 for the initial section, 48 for the cycled
and 25 for the stored.

**What the tables show.** In the table of the scored run, length's limit is one grid step finer than area's for
in-grain cracks (length holds to 32 nm, area to 45 nm) and for hairline cracks (length already fails at the
first step, so its limit is full sharpness; area holds to 32 nm). Open cracks hold equally: both limits are
64 nm, a difference of 0 steps. No type has length holding longer than area, and the rule asks for two steps
the other way. Sampling, shown beside it and not scoring, gives one step for in-grain cracks (area longer) and
equal limits for hairline (32 nm both) and open (45 nm both); it passes no type either. This page gives no
cause for any of it: no run established one.

How to read the tables. A cell is the total of that quantity over the three sections at that pixel size,
divided by the same total at full sharpness, rounded to two decimals (half away from zero). The rule compares
the ratios as computed, not as rounded. "Limit" is the coarsest size before the first ratio outside 0.75 to
1.25, looked for from 32 nm upward; "full sharpness" means the ratio already fails at 32 nm. A ratio back inside
the band at a coarser size does not move the limit: open cracks under averaging show an area ratio of 1.02 at
128 nm, and their area limit stays at 64 nm. The limit and the steps are the file's own (`result.score`), and a
script run over the ratios in the file gave the same limits.

### Scored: a model reads images made coarser by averaging

Pixel size in nm across. Source: `result.score.average.types` in `results/coarsen-read.json`. **Scoring.**

<!-- table: prediction 2, scored, averaging -->
| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) | Length's limit beyond area's, in steps | Passes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | length | 0.80 | 0.66 | 0.44 | 0.17 | 0.04 | 0.01 | 32 |  |  |
| in-grain | area | 0.88 | 0.77 | 0.55 | 0.24 | 0.07 | 0.02 | 45 | -1 | no |
| hairline | length | 0.74 | 0.45 | 0.16 | 0.05 | 0.02 | 0.01 | full sharpness |  |  |
| hairline | area | 0.79 | 0.50 | 0.18 | 0.06 | 0.02 | 0.01 | 32 | -1 | no |
| open | length | 1.11 | 1.16 | 0.88 | 0.52 | 0.71 | 0.45 | 64 |  |  |
| open | area | 1.13 | 1.21 | 0.95 | 0.65 | 1.02 | 0.63 | 64 | 0 | no |
<!-- end table -->

### Beside it, not scoring: the same reading with images made coarser by sampling

Source: `result.score.sample.types` in the same file. **Not scoring.**

<!-- table: prediction 2, beside, sampling -->
| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) | Length's limit beyond area's, in steps | Passes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | length | 0.72 | 0.68 | 0.40 | 0.17 | 0.03 | 0.01 | full sharpness |  |  |
| in-grain | area | 0.77 | 0.74 | 0.45 | 0.22 | 0.05 | 0.01 | 32 | -1 | no |
| hairline | length | 0.85 | 0.64 | 0.31 | 0.11 | 0.02 | 0.01 | 32 |  |  |
| hairline | area | 0.89 | 0.69 | 0.34 | 0.13 | 0.03 | 0.02 | 32 | 0 | no |
| open | length | 0.78 | 0.84 | 0.60 | 0.42 | 0.59 | 0.99 | 45 |  |  |
| open | area | 0.79 | 0.86 | 0.63 | 0.50 | 0.85 | 1.51 | 45 | 0 | no |
<!-- end table -->

### Beside both, not scoring: the labels coarsened against themselves, with no model

This is what pixel size alone does to the published labels (the first piece above). It does not say what a
model finds, and it is not part of the score. The figures come from `results/coarsen-initial.json`,
`results/coarsen-cycled.json` and `results/coarsen-stored.json`, each written by one run at commit `92699d9` with exit
code 0 and a clean tree, on 19 December 2026, as recorded in the fields `commit`, `uncommitted_changes`, `exit_code`, `start` and `end` of each file; these runs have no separate run record.

**This sum is computed from the three files; it is not itself in a results file.** The rule sums totals over
the sections and then divides, so the same is done here. For crack type `c`, quantity `q` (length in nm, or area in nm²),
way `w` (averaging or sampling) and pixel size `p`:

    ratio(c, q, w, p) = sum over s in {initial, cycled, stored} of coarsened(s, c, q, w, p)
                        / sum over s in {initial, cycled, stored} of sharp(s, c, q)

where `coarsened(s, c, q, w, p)` is `classes.<c>.<w>.<p>.length_nm` (or `.area_nm2`) and `sharp(s, c, q)` is
`full_sharpness.<c>.length_nm` (or `.area_nm2`), both in `result` of the file for section `s`. It is a ratio of
sums, not an average of the three sections' ratios. The limit column applies the same band and the same rule to
these ratios; it is also computed here and is not in a file. Rounding is as above.
One ratio, hairline length under sampling at 64 nm, is 0.7483 as computed and shows as 0.75; it is outside the
band, which is why that limit is 45 nm.

Averaging:

<!-- table: labels against themselves, averaging -->
| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | length | 0.88 | 0.77 | 0.66 | 0.54 | 0.40 | 0.23 | 45 |
| in-grain | area | 0.99 | 0.99 | 0.97 | 0.93 | 0.86 | 0.74 | 128 |
| hairline | length | 0.91 | 0.81 | 0.73 | 0.62 | 0.47 | 0.25 | 45 |
| hairline | area | 0.99 | 0.99 | 0.97 | 0.94 | 0.88 | 0.74 | 128 |
| open | length | 0.91 | 0.86 | 0.83 | 0.78 | 0.71 | 0.55 | 90 |
| open | area | 1.00 | 1.00 | 1.00 | 0.99 | 0.98 | 0.95 | 180 |
<!-- end table -->

Sampling:

<!-- table: labels against themselves, sampling -->
| Crack type | Quantity | 32 | 45 | 64 | 90 | 128 | 180 | Limit (nm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | length | 0.91 | 0.80 | 0.70 | 0.61 | 0.47 | 0.31 | 45 |
| in-grain | area | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.99 | 180 |
| hairline | length | 0.93 | 0.84 | 0.75 | 0.67 | 0.53 | 0.34 | 45 |
| hairline | area | 1.00 | 1.00 | 1.00 | 1.00 | 0.99 | 0.99 | 180 |
| open | length | 0.94 | 0.87 | 0.84 | 0.80 | 0.73 | 0.60 | 90 |
| open | area | 1.00 | 1.00 | 1.00 | 1.00 | 0.99 | 1.00 | 180 |
<!-- end table -->

With the labels alone, area holds longer than length for all three crack types: by 3 grid steps for in-grain
and hairline and 2 for open under averaging, and by 4, 4 and 2 under sampling. This too is given without a cause.

### Shown beside, not scoring: models retrained at coarser pixels

This is the reading by the models retrained at coarser pixels (see "Choices fixed in advance"), set beside the scored reading. It does not
change the score: Prediction 2 stays not met, scored on averaging over the three sections by the rule above. One run:
`errorbudget coarsen-read initial cycled stored --retrained`, at commit `9d6d66e`, exit code 0, working tree clean, started 20 December
2026 at 08:58 and ended at 09:03 (laptop time), with the length of 2026-12-18, the default. Its output is
`results/coarsen-read-retrained.json`; its run record is `results/runs/coarsen-read-retrained-all.run.json`. It covers the initial and
cycled sections at 45 and at 90 nm, seed 0, one model for each, trained with its section held out; the stored section has no retrained
model, by design, and is shown as no model, which is not a zero. The scored part of that file is equal, entry by entry, to
`results/coarsen-read.json`.

Rows named Retrained are the models' reading of the coarse image itself, measured on the coarse grid and converted to full-sharpness
pixels; rows named Scored reading are the scored reading above (averaging, the image enlarged back) at the same pixel size, added over the same
sections. The ratios, the band 0.75 to 1.25 and the stars are as in "Result under the other conditions", below.

<!-- table: retrained, beside the scored reading -->
| Reading | Sections | Pixel size (nm) | in-grain count | in-grain length | in-grain area | hairline count | hairline length | hairline area | open count | open length | open area |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Retrained | initial | 45 | 1.35* | 1.31* | 1.52* | 0.97 | 0.79 | 0.83 | 1.60* | 0.66* | 0.74* |
| Scored reading, enlarged back | initial | 45 | 1.25 | 1.06 | 1.24 | 0.48* | 0.47* | 0.52* | 1.31* | 1.66* | 1.81* |
| Retrained | cycled | 45 | 0.86 | 0.74* | 0.81 | 1.05 | 0.93 | 1.01 | 0.81 | 0.69* | 0.67* |
| Scored reading, enlarged back | cycled | 45 | 0.42* | 0.41* | 0.46* | 0.55* | 0.49* | 0.52* | 1.14 | 1.00 | 1.02 |
| Retrained | stored | 45 | no model |  |  |  |  |  |  |  |  |
| Scored reading, enlarged back | stored | 45 | 0.73* | 0.67* | 0.78 | 0.34* | 0.35* | 0.40* | 1.95* | 2.09* | 2.34* |
| Retrained | initial and cycled | 45 | 1.05 | 0.95 | 1.10 | 0.99 | 0.84 | 0.88 | 0.94 | 0.68* | 0.68* |
| Scored reading, enlarged back | initial and cycled | 45 | 0.74* | 0.66* | 0.77 | 0.50* | 0.48* | 0.52* | 1.17 | 1.08 | 1.11 |
| Scored reading, enlarged back | all three sections | 45 | 0.74* | 0.66* | 0.77 | 0.48* | 0.45* | 0.50* | 1.28* | 1.16 | 1.21 |
| Retrained | initial | 90 | 1.39* | 1.04 | 1.56* | 1.09 | 0.56* | 0.81 | 0.84 | 0.67* | 0.73* |
| Scored reading, enlarged back | initial | 90 | 0.39* | 0.31* | 0.42* | 0.07* | 0.05* | 0.07* | 6.18* | 2.52* | 2.97* |
| Retrained | cycled | 90 | 0.60* | 0.49* | 0.71* | 0.98 | 0.76 | 1.07 | 0.80 | 0.53* | 0.60* |
| Scored reading, enlarged back | cycled | 90 | 0.07* | 0.06* | 0.08* | 0.21* | 0.06* | 0.08* | 0.04* | 0.02* | 0.02* |
| Retrained | stored | 90 | no model |  |  |  |  |  |  |  |  |
| Scored reading, enlarged back | stored | 90 | 0.32* | 0.23* | 0.32* | 0.04* | 0.03* | 0.04* | 2.80* | 2.91* | 3.85* |
| Retrained | initial and cycled | 90 | 0.90 | 0.70* | 1.04 | 1.06 | 0.63* | 0.88 | 0.81 | 0.55* | 0.62* |
| Scored reading, enlarged back | initial and cycled | 90 | 0.19* | 0.15* | 0.21* | 0.11* | 0.05* | 0.07* | 1.09 | 0.31* | 0.36* |
| Scored reading, enlarged back | all three sections | 90 | 0.22* | 0.17* | 0.24* | 0.10* | 0.05* | 0.06* | 1.34* | 0.52* | 0.65* |
<!-- end table -->

Over the initial and cycled sections, the retrained models' cells hold at 45 nm for every measure of in-grain and of hairline cracks and
for the count of open cracks, and do not for the length and area of open cracks; at 90 nm they hold for the count and area of in-grain and of
hairline cracks and for the count of open cracks, and do not for in-grain length, hairline length, or the length and area of open cracks.
The scored reading's cells for the same sections hold at 45 nm for in-grain area and for every measure of open cracks, and do not for in-grain
count and length or for any measure of hairline cracks; at 90 nm only the count of open cracks holds. This page gives no cause for any difference
between the two readings. The reading made with the corrected length, noted at the head of this section, is of the scored reading only; no
retrained reading was made with it.

### What the tests do not cover

The tests read a stand-in model, not trained weights. Two things in the scored run were therefore never
checked by a test: the 0.5 cut-off at which a class is marked, and the loading of the trained weights from
`results/models/` (`load_reader`). The scoring itself, the enlarging and the totals are tested as described below.

## Result under the other conditions

This reports what each section's model reads from the published images after the **simulated** faults of the list above were added to them;
nothing here is a picture taken with a worse microscope. One model for each section (the one trained with that section held out, seed 0), one
seed (0) of the noise and the stripes, one run.

**Where it comes from.** One run: `errorbudget read-conditions initial cycled stored --seed 0`, at commit `63c82d8`, exit code 0, working
tree clean, started 20 December 2026 at 02:17 and ended at 02:24 (laptop time). Its output is `results/conditions-read.json`; its run record
is `results/runs/read-conditions-all.run.json`. The run was made once. The tiles read are those that do not overlap: 48 for the initial
section, 48 for the cycled and 25 for the stored. The first table below is over the initial and cycled sections together; the command makes it from
the two sections' own totals in the file, and the total over all three sections that the file also holds is not used on this page. The stored
section's rows are reported beside the other two and set no limit (decided 20 December 2026).

**How to read the tables.** A cell is the total of one measure (count, length or area) of one crack type that the model reads under that
condition, divided by the total it reads on the same tiles at full sharpness, shown with two decimals (half away from zero). A measure holds
while that ratio lies within 0.75 to 1.25, the band fixed above, and a star marks a ratio that does not hold. Whether a cell holds is decided
on the ratio as computed, so a cell shown as 0.75 or 1.25 may carry a star. A cell would read n/a for a zero total at full sharpness; none does.
The rows are in the order of the list of conditions, not ordered by anything found. In each section's table the last column is the share of pixels
that each step cut off at black or white, the mean over the tiles; a pair has one share for each step, the first step first.

### Initial and cycled sections together

Source: the totals of `result.sections.initial` and `result.sections.cycled` in `results/conditions-read.json`, summed, then divided by the
sum at full sharpness (a ratio of sums, not a mean of the two sections' ratios).

<!-- table: conditions, initial and cycled -->
| Condition | in-grain count | in-grain length | in-grain area | hairline count | hairline length | hairline area | open count | open length | open area |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `blur-0.5` | 0.91 | 0.93 | 0.97 | 1.09 | 1.04 | 1.06 | 1.03 | 1.03 | 1.03 |
| `blur-1` | 0.81 | 0.73* | 0.84 | 0.52* | 0.52* | 0.57* | 1.31* | 1.16 | 1.19 |
| `blur-2` | 0.22* | 0.15* | 0.22* | 0.13* | 0.06* | 0.08* | 1.93* | 0.55* | 0.65* |
| `noise-5` | 0.98 | 0.98 | 0.98 | 0.97 | 0.99 | 0.99 | 1.11 | 1.11 | 1.12 |
| `noise-10` | 0.90 | 0.91 | 0.91 | 0.87 | 0.93 | 0.94 | 1.16 | 1.03 | 1.06 |
| `noise-20` | 0.89 | 0.69* | 0.66* | 0.70* | 0.81 | 0.84 | 0.97 | 0.65* | 0.68* |
| `low-contrast-0.25` | 0.96 | 1.00 | 1.04 | 0.96 | 0.98 | 1.00 | 0.94 | 0.92 | 0.92 |
| `low-contrast-0.5` | 0.91 | 0.95 | 1.00 | 0.46* | 0.32* | 0.31* | 0.30* | 0.19* | 0.18* |
| `low-contrast-0.75` | 0.77 | 0.59* | 0.67* | 0.02* | 0.02* | 0.02* | 0.25* | 0.04* | 0.03* |
| `streaks-10` | 1.00 | 1.00 | 0.99 | 0.99 | 0.99 | 0.98 | 0.97 | 0.99 | 0.99 |
| `streaks-20` | 1.01 | 0.99 | 0.98 | 0.96 | 0.97 | 0.96 | 0.95 | 0.97 | 0.97 |
| `streaks-40` | 1.01 | 0.98 | 0.96 | 0.94 | 0.93 | 0.92 | 0.95 | 0.95 | 0.95 |
| `stripes-5` | 1.01 | 0.99 | 1.00 | 0.98 | 0.99 | 0.99 | 0.99 | 0.99 | 0.99 |
| `stripes-10` | 1.00 | 1.00 | 1.00 | 0.94 | 0.97 | 0.96 | 0.95 | 0.97 | 0.97 |
| `stripes-20` | 1.03 | 1.03 | 1.04 | 0.85 | 0.88 | 0.88 | 0.94 | 0.91 | 0.92 |
| `coarsen-45+noise-10` | 0.46* | 0.44* | 0.52* | 0.62* | 0.64* | 0.73* | 0.85 | 0.81 | 0.85 |
| `coarsen-45+blur-1` | 0.14* | 0.08* | 0.12* | 0.09* | 0.04* | 0.05* | 2.29* | 0.60* | 0.73* |
| `streaks-20+noise-10` | 0.90 | 0.92 | 0.91 | 0.83 | 0.89 | 0.89 | 1.13 | 1.03 | 1.05 |
<!-- end table -->

**What the table shows.** For each kind of condition, the strongest strength at which every measure of a crack type (count, length and area)
holds in this table, and the first at which one does not:

- Blur: every measure of every type holds at 0.5 pixel. At 1 pixel each type has a measure that does not: in-grain length (0.73), hairline
  count, length and area (0.52, 0.52, 0.57) and open count (1.31). The three types go at the same strength.
- Noise: every measure of every type holds at 10 grey levels. At 20 each type has a measure that does not: in-grain length and area (0.69,
  0.66), hairline count (0.70) and open length and area (0.65, 0.68). The three types go at the same strength.
- Low contrast: hairline and open cracks hold at 0.25 and, at 0.5, every measure of both does not (from 0.46 down to 0.18); in-grain cracks
  hold at 0.5 and, at 0.75, their length (0.59) and area (0.67) do not. In-grain cracks go last of the three.
- Streaks and stripes: every measure of every type holds at the strongest strength read (40 and 20 grey levels); there is no first failure.

Where a measure rises instead of falling it is said as a rise. The count of open cracks rises to 1.31 at 1 pixel of blur and to 1.93 at 2
pixels, both outside the band; the length and area of open cracks also rise at 1 pixel (1.16 and 1.19, inside the band) and fall at 2 pixels
(0.55 and 0.65). Inside the band, the count of open cracks also rises under noise (1.11 at 5 and 1.16 at 10 grey levels), and the count of
hairline cracks at 0.5 pixel of blur (1.09). Under the pair `coarsen-45+blur-1` the count of open cracks is 2.29. No cause is given for any of these.

The pairs against their parts. `streaks-20+noise-10` has both parts in the list: every measure of every type holds in the pair, as in
`streaks-20` and in `noise-10`, and its cells lie close to those of `noise-10` (in-grain count 0.90 in both; hairline count 0.83 against 0.87; open count 1.13
against 1.16). `coarsen-45+noise-10` does not hold on any in-grain measure (0.46, 0.44, 0.52) or hairline measure (0.62, 0.64, 0.73), where
`noise-10` alone holds on all of them (0.90, 0.91, 0.91 and 0.87, 0.93, 0.94); open cracks hold in both (0.85, 0.81, 0.85 against 1.16, 1.03,
1.06). Its other part, coarsening alone to 45 nm, is not in the list; it is made as the coarsening of Prediction 2 is (averaged, then enlarged
back by the enlarging fixed above), and the cells of Prediction 2's reading at 45 nm over the same two sections are the rows "Scored reading,
enlarged back", initial and cycled, 45 nm, of the last table in "Shown beside, not scoring: models retrained at coarser pixels" above
(in-grain 0.74, 0.66, 0.77; hairline 0.50, 0.48, 0.52; open 1.17, 1.08, 1.11). `coarsen-45+blur-1` is lower than either of its parts on every
in-grain measure (0.14, 0.08, 0.12 against 0.81, 0.73, 0.84 for `blur-1` and 0.74, 0.66, 0.77 for coarsening alone) and every hairline measure
(0.09, 0.04, 0.05 against 0.52, 0.52, 0.57 and 0.50, 0.48, 0.52), and its open count (2.29) is above that of `blur-1` (1.31) and of coarsening
alone (1.17).

### Initial section

Source: `result.sections.initial.conditions` in `results/conditions-read.json`.

<!-- table: conditions, initial -->
| Condition | in-grain count | in-grain length | in-grain area | hairline count | hairline length | hairline area | open count | open length | open area | Cut off at black or white, per step |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `blur-0.5` | 1.08 | 1.10 | 1.17 | 1.15 | 1.11 | 1.13 | 0.87 | 0.80 | 0.81 | 0.0% |
| `blur-1` | 1.38* | 1.19 | 1.38* | 0.49* | 0.53* | 0.58* | 1.60* | 1.72* | 1.87* | 0.0% |
| `blur-2` | 0.47* | 0.33* | 0.46* | 0.10* | 0.06* | 0.08* | 10.89* | 4.56* | 5.37* | 0.0% |
| `noise-5` | 0.84 | 0.84 | 0.82 | 0.93 | 0.96 | 0.97 | 1.29* | 1.20 | 1.20 | 10.8% |
| `noise-10` | 0.81 | 0.76 | 0.74* | 0.73* | 0.77 | 0.79 | 2.02* | 1.48* | 1.51* | 11.8% |
| `noise-20` | 1.35* | 0.72* | 0.65* | 0.45* | 0.42* | 0.43* | 2.80* | 1.60* | 1.63* | 13.0% |
| `low-contrast-0.25` | 1.15 | 1.20 | 1.21 | 0.93 | 0.95 | 0.97 | 1.07 | 1.01 | 1.02 | 0.0% |
| `low-contrast-0.5` | 2.13* | 2.35* | 2.36* | 0.40* | 0.33* | 0.31* | 0.96 | 0.55* | 0.53* | 0.0% |
| `low-contrast-0.75` | 2.00* | 1.57* | 1.69* | 0.03* | 0.03* | 0.02* | 1.44* | 0.31* | 0.27* | 0.0% |
| `streaks-10` | 0.98 | 0.97 | 0.96 | 0.98 | 0.98 | 0.97 | 1.00 | 0.98 | 0.99 | 19.4% |
| `streaks-20` | 0.95 | 0.94 | 0.92 | 0.96 | 0.96 | 0.95 | 0.98 | 0.95 | 0.95 | 21.3% |
| `streaks-40` | 0.90 | 0.88 | 0.85 | 0.94 | 0.91 | 0.90 | 0.98 | 0.85 | 0.83 | 22.9% |
| `stripes-5` | 1.00 | 0.99 | 0.99 | 0.97 | 0.98 | 0.98 | 1.00 | 1.00 | 1.00 | 11.0% |
| `stripes-10` | 0.99 | 1.00 | 1.00 | 0.92 | 0.96 | 0.96 | 1.00 | 0.98 | 0.96 | 12.0% |
| `stripes-20` | 1.04 | 1.03 | 1.05 | 0.80 | 0.85 | 0.85 | 1.02 | 0.86 | 0.83 | 13.1% |
| `coarsen-45+noise-10` | 0.73* | 0.62* | 0.73* | 0.57* | 0.58* | 0.67* | 0.69* | 0.68* | 0.73* | 0.0% / 11.1% |
| `coarsen-45+blur-1` | 0.31* | 0.19* | 0.27* | 0.08* | 0.04* | 0.06* | 13.22* | 5.16* | 6.30* | 0.0% / 0.0% |
| `streaks-20+noise-10` | 0.78 | 0.75* | 0.73* | 0.70* | 0.75 | 0.76 | 1.98* | 1.49* | 1.52* | 21.3% / 12.3% |
<!-- end table -->

### Cycled section

Source: `result.sections.cycled.conditions` in `results/conditions-read.json`.

<!-- table: conditions, cycled -->
| Condition | in-grain count | in-grain length | in-grain area | hairline count | hairline length | hairline area | open count | open length | open area | Cut off at black or white, per step |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `blur-0.5` | 0.80 | 0.82 | 0.83 | 0.93 | 0.89 | 0.90 | 1.06 | 1.05 | 1.06 | 0.0% |
| `blur-1` | 0.45* | 0.44* | 0.49* | 0.57* | 0.50* | 0.53* | 1.25* | 1.08 | 1.10 | 0.0% |
| `blur-2` | 0.07* | 0.04* | 0.06* | 0.20* | 0.05* | 0.07* | 0.07* | 0.03* | 0.03* | 0.0% |
| `noise-5` | 1.07 | 1.07 | 1.09 | 1.07 | 1.05 | 1.05 | 1.08 | 1.10 | 1.10 | 13.0% |
| `noise-10` | 0.95 | 1.01 | 1.02 | 1.22 | 1.27* | 1.29* | 0.98 | 0.97 | 1.00 | 14.1% |
| `noise-20` | 0.60* | 0.68* | 0.67* | 1.36* | 1.65* | 1.80* | 0.59* | 0.52* | 0.55* | 15.2% |
| `low-contrast-0.25` | 0.84 | 0.88 | 0.92 | 1.05 | 1.04 | 1.07 | 0.92 | 0.90 | 0.90 | 0.0% |
| `low-contrast-0.5` | 0.14* | 0.11* | 0.11* | 0.62* | 0.30* | 0.31* | 0.17* | 0.14* | 0.13* | 0.0% |
| `low-contrast-0.75` | 0.00* | 0.00* | 0.00* | 0.00* | 0.00* | 0.00* | 0.00* | 0.00* | 0.00* | 0.0% |
| `streaks-10` | 1.02 | 1.02 | 1.01 | 1.00 | 1.00 | 0.99 | 0.97 | 0.99 | 0.99 | 17.7% |
| `streaks-20` | 1.04 | 1.03 | 1.02 | 0.99 | 0.99 | 0.99 | 0.95 | 0.97 | 0.97 | 19.9% |
| `streaks-40` | 1.08 | 1.05 | 1.03 | 0.96 | 0.97 | 0.96 | 0.94 | 0.96 | 0.96 | 21.9% |
| `stripes-5` | 1.01 | 1.00 | 1.00 | 1.00 | 1.00 | 0.99 | 0.99 | 0.98 | 0.98 | 12.8% |
| `stripes-10` | 1.01 | 1.00 | 1.01 | 1.02 | 0.99 | 0.98 | 0.94 | 0.96 | 0.97 | 13.9% |
| `stripes-20` | 1.03 | 1.02 | 1.03 | 0.98 | 0.95 | 0.95 | 0.92 | 0.92 | 0.93 | 15.0% |
| `coarsen-45+noise-10` | 0.29* | 0.34* | 0.38* | 0.73* | 0.77 | 0.86 | 0.88 | 0.82 | 0.86 | 0.0% / 13.4% |
| `coarsen-45+blur-1` | 0.03* | 0.02* | 0.03* | 0.12* | 0.02* | 0.03* | 0.02* | 0.00* | 0.00* | 0.0% / 0.0% |
| `streaks-20+noise-10` | 0.97 | 1.03 | 1.03 | 1.17 | 1.19 | 1.21 | 0.95 | 0.97 | 0.99 | 19.9% / 14.7% |
<!-- end table -->

### Stored section

Shown beside the other two; it sets no limit. Source: `result.sections.stored.conditions` in `results/conditions-read.json`.

<!-- table: conditions, stored -->
| Condition | in-grain count | in-grain length | in-grain area | hairline count | hairline length | hairline area | open count | open length | open area | Cut off at black or white, per step |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `blur-0.5` | 0.97 | 0.98 | 1.01 | 0.80 | 0.86 | 0.88 | 1.05 | 1.07 | 1.09 | 0.0% |
| `blur-1` | 0.75 | 0.73* | 0.83 | 0.35* | 0.34* | 0.38* | 1.95* | 2.36* | 2.55* | 0.0% |
| `blur-2` | 0.37* | 0.28* | 0.39* | 0.02* | 0.02* | 0.03* | 3.00* | 3.36* | 4.37* | 0.0% |
| `noise-5` | 0.87 | 0.86 | 0.87 | 1.24 | 1.13 | 1.14 | 1.05 | 1.24 | 1.26* | 17.7% |
| `noise-10` | 0.66* | 0.67* | 0.65* | 1.45* | 1.21 | 1.23 | 0.84 | 0.88 | 0.90 | 18.6% |
| `noise-20` | 0.38* | 0.41* | 0.40* | 1.54* | 1.28* | 1.33* | 0.39* | 0.39* | 0.40* | 19.3% |
| `low-contrast-0.25` | 0.84 | 0.91 | 0.96 | 0.87 | 0.96 | 1.01 | 0.57* | 0.79 | 0.83 | 0.0% |
| `low-contrast-0.5` | 0.68* | 0.73* | 0.84 | 0.71* | 0.88 | 1.01 | 0.45* | 0.60* | 0.64* | 0.0% |
| `low-contrast-0.75` | 0.58* | 0.56* | 0.80 | 0.37* | 0.56* | 0.78 | 0.57* | 0.53* | 0.56* | 0.0% |
| `streaks-10` | 1.01 | 1.01 | 1.00 | 1.00 | 1.01 | 1.01 | 0.93 | 1.05 | 1.05 | 18.4% |
| `streaks-20` | 1.03 | 1.00 | 1.00 | 1.01 | 1.02 | 1.02 | 0.95 | 1.09 | 1.07 | 19.8% |
| `streaks-40` | 1.03 | 1.01 | 1.00 | 1.06 | 1.03 | 1.03 | 0.95 | 1.13 | 1.12 | 21.0% |
| `stripes-5` | 0.99 | 0.99 | 0.99 | 0.99 | 1.00 | 1.00 | 0.86 | 0.99 | 0.99 | 17.9% |
| `stripes-10` | 0.98 | 0.97 | 0.97 | 0.95 | 0.99 | 0.99 | 0.93 | 0.99 | 0.99 | 18.8% |
| `stripes-20` | 0.94 | 0.92 | 0.95 | 0.87 | 0.94 | 0.97 | 0.98 | 1.04 | 1.04 | 19.5% |
| `coarsen-45+noise-10` | 0.33* | 0.41* | 0.47* | 0.41* | 0.53* | 0.61* | 0.77 | 0.94 | 0.98 | 0.0% / 17.9% |
| `coarsen-45+blur-1` | 0.25* | 0.19* | 0.28* | 0.01* | 0.01* | 0.01* | 2.73* | 3.29* | 4.47* | 0.0% / 0.0% |
| `streaks-20+noise-10` | 0.68* | 0.72* | 0.69* | 1.42* | 1.20 | 1.22 | 0.89 | 1.00 | 1.02 | 19.8% / 18.8% |
<!-- end table -->

**How far the sections differ.** The sections differ from one another and from the first table, and the stored section is named here like the
others. The largest disagreements are among open cracks under blur and under the pair with blur: the count of open cracks under `blur-2` is
10.89 in the initial section, 0.07 in the cycled and 3.00 in the stored (1.93 in the first table), and under `coarsen-45+blur-1` it is 13.22,
0.02 and 2.73 (2.29); their length and area under the same two conditions disagree in the same way. The next largest are the count of open cracks under
`noise-20` (2.80, 0.59, 0.39; 0.97 in the first table) and the area of in-grain cracks under a low contrast of 0.5 (2.36, 0.11, 0.84; 1.00 in the first
table). Of the 162 cells of a table (three crack types, three measures, 18 conditions), the initial section's cell holds where the first table's does not,
or does not hold where it holds, in 29, the cycled section's in 14 and the stored section's in 23. A limit read from the first table therefore does not hold for a single section. For
example, every measure of every type holds at 10 grey levels of noise in the first table, but at 10 grey levels in-grain area (0.74), hairline count (0.73)
and open count, length and area (2.02, 1.48, 1.51) do not hold in the initial section, hairline length (1.27) and area (1.29) do not in the cycled section, and in-grain count, length
and area (0.66, 0.67, 0.65) and hairline count (1.45) do not in the stored section. In every section every measure holds at 0.5 pixel of blur and at the
strongest streaks and stripes, and in every section at least one measure of each crack type does not hold at 1 pixel of blur.

### The same reading with the corrected length

The reading was made once more on 20 December 2026 at commit `9ac686d`, with the corrected length: `errorbudget read-conditions initial cycled stored --seed 0
--length 2026-12-20`, exit code 0, started at 09:36 and ended at 09:46 (laptop time). Its output is `results/conditions-read-length-2026-12-20.json`;
its run record is `results/runs/read-conditions-length-20261220.run.json`. The tables above are those of the first reading. The command compares the two
files entry by entry, over the ratios of each section and of the initial and cycled sections together:

<!-- table: conditions, corrected length compared -->
| What was compared | Result |
| --- | --- |
| Entries that differ | `length_nm`; `ratio of length_nm` |
| Entries in one file only | `length` |
| Ratios compared | 648 |
| Ratios that differ | 195 |
| Largest change of a ratio | 0.009, from 5.16 to 5.17: initial section, `coarsen-45+blur-1`, open, length |
| Ratios that move across the band | none |
<!-- end table -->

Only lengths differ: the totals of length and the ratios of length (the second file also records the length it used). The largest change of any ratio is
0.009, from 5.16 to 5.17, in the initial section under `coarsen-45+blur-1`, for the length of open cracks, and no ratio moves from inside the band to
outside it or back.

### What the result does not show

It shows nothing about the blur, noise, streaks, low contrast or stripes of a real microscope: the strengths of noise, low contrast, streaks and stripes were
chosen, not measured, and a blur of 1 is one pixel of extra blur, which this page does not tie to any real microscope. It shows nothing about other seeds or
other models: one model for each section and one seed of the noise and the stripes were read, once. On one tile the three strengths of noise, and of stripes, are
one draw scaled, so they are not independent samples. Under noise, streaks and stripes a share of pixels is cut off at black or white, as the last column of each
section's table shows, because the published images already hold many pixels at pure black, so what the model was handed there is not the noise asked for. The
limits for imaging are derived below, in "Limits for imaging", and the one-page request is [`imaging-request.md`](imaging-request.md); the stored section sets none.

## Real and drawn cracks under the same conditions

**Read once; what it shows is not yet written here.** The reading was made once on 20 December 2026 (`errorbudget detect-conditions initial cycled
--seed 0`, at commit `7d37068`): 400 of the 812 cracks that stand alone (160 of the initial section's 324 and 240 of the cycled section's 488), the
share the rule below fixed before the reading. The two tables below are the command's output from `results/detect-conditions.json`. What follows is
the code and the rules fixed before the reading; it scores no prediction and sets no limit that anything else depends on. The numbers of cracks, and the time the one reading is estimated to take, are printed by
`errorbudget detect-conditions initial cycled --layout-only`, which loads no model and writes nothing.

**The question.** Prediction 2 and the reading under the fixed conditions count what a model marks, as totals of count, length and area. They do
not say how often the model still finds a crack whose place is known exactly. The detection table of [`drawn-cracks.md`](drawn-cracks.md)
answers that on the sharp image, for real cracks and for drawn ones. This section asks it again when the picture the model is handed is
worse: under each of the 18 conditions of "The conditions, fixed in advance", and after the whole picture was made coarser by averaging to
each of the six pixel sizes of Prediction 2 and enlarged back. It is the half of Study 1's limits that is about being found: a limit "on real
cracks against themselves and on drawn cracks", shown beside the limits of Prediction 2 and scoring nothing.

**What is read.**

- *The cracks.* The same as in the detection table: the real labelled cracks of a section that stand alone (a run of 26 points or more, its width read at 60% of them or more, whose
  middle, 20 points, has 8 pixels of clear room from every other label and dark spot, `realism.stands_alone`), and for each of them one crack
  drawn on a new path of the same widths (`place.rooted_crack`) and one copy of the real crack's path and widths placed elsewhere
  (`place.copy_of`). They are drawn with the same seed, by one generator that runs through the tiles in the same order, so at full sharpness the
  shares found are those of `errorbudget detect`, and a test holds the two equal field for field. The cracks drawn in a tile therefore depend on
  the tiles met before it, and not on the conditions read, on how many cracks are read or on the tiles after it.
- *The order.* The crack is drawn into the tile at full sharpness first. Then the whole tile, crack included, is put under the condition
  (`degrade.apply`, with the noise of the tile's own seed, as `read-conditions` does it) or coarsened by averaging and enlarged back (as
  Prediction 2 does it), and then the model marks it. A drawn crack is therefore degraded together with the picture it is in, as a real one is.
- *Five lines.* Real; drawn on a new path; copied; and the two drawn lines on the picture before anything was drawn there ("undrawn"). The undrawn
  rate is what a hit by luck is: how often a model marks something within 3 pixels of a line where there is no crack, because it marks grain
  boundaries and pores. A drawn line's share found is to be read against that rate, which is read under the same condition, since noise can raise it.
- *Found.* **Proposed, the project's own choice, built as written:** a crack is found by the rule the detection table already uses. The share of
  the middle of its line (the 20 middle points) that lies within 3 pixels of a pixel the model marks as any crack class is taken; the share found
  is that number, averaged over the cracks of a kind. A crack is not found by its measured length or area, because a drawn crack's length and area
  in the model's marks cannot be told from its neighbours' without a second rule. The alternative, not used, is the model's marked area inside a band
  around the drawn line over the drawn area.
- *What is reported.* For each line, each gap-width class of the detection table (below 1.5, 1.5 to 2.5, 2.5 to 4, 4 and above, in pixels) and
  all widths together, at full sharpness, under each condition and at each pixel size: the number of cracks, the mean share found, its standard
  error (the standard deviation over the cracks divided by the root of their number), the mean as a ratio to the same line's mean at full
  sharpness, and whether the ratio lies within 0.75 to 1.25 (the band of Prediction 2: a ratio on either edge holds). Where the mean at full sharpness is
  zero there is no ratio and the cell does not hold. Over two sections the cracks of both are pooled, so a mean is a mean over all cracks and
  never a mean of the two sections' means.
- *The limits.* For each line and width class, over the pixel sizes only, the last size before the first ratio outside the band, by
  `coarse_reading.limit` unchanged (the rule of Prediction 2, point 3: a return into the band does not move it, and `full sharpness` is the limit if
  the first size already fails).
- *Which cracks.* Every crack that stands alone is read, unless the estimate passes two hours. The estimate is the number of cracks times three
  readings times 25 conditions and sizes (full sharpness, the 18 conditions and the six sizes) times 0.24 seconds, the time a tile took on this
  laptop. If it passes two hours, exactly, a share of the cracks is read: as many as two hours allow (400), shared among the sections in proportion to
  their numbers, and which ones is taken by the command's seed, the same cracks under every condition and size. The share is fixed from the count alone,
  before any result exists, and the result states it as the number read over the number that stand alone.
- *The stored section.* Refused, by the command and by the code. Choosing the real cracks reads a section's published labels, which the analysis
  plan (section 2) allows for the stored section only for its error budget, for Prediction 3 and for the corrected totals. One model for each section,
  the one trained with it held out, seed 0, named with its hash in the result file; one seed of the drawing and the noise; one run.

**What it will not show.** Real cracks are here only because somebody, helped by an earlier model, labelled them, so they lean towards the easy
ones: a lower rate for drawn cracks than for real ones of the same width would be no surprise, and a higher one shows nothing about real cracks.
The drawn-cracks page also found that an image classifier can tell a newly drawn crack from a real one: its score for the new path was above the limit of
0.9 in all three sections (stored 0.94, initial 0.92, cycled 1.00), and for the copied cracks it was at or below 0.9 in two of the three (stored 0.88,
initial 0.87) and 0.99 in the third. A drawn crack may so be found, or missed, for reasons that do not apply to a real one, so a drawn line stands for
a crack of that width and shape drawn so, and not for the cracks of the section. The faults of the conditions are simulated, as above, and nothing here
is a picture taken with a worse microscope. If only a share of the cracks is read, the standard errors say how far that share can be trusted and nothing
says how far the cracks left out differ from the cracks read.

**How to run it.** `uv run errorbudget detect-conditions initial cycled --layout-only` prints, for each section, the tiles and the cracks that stand
alone by width class, the estimate and what the rule then orders. `uv run errorbudget detect-conditions initial cycled --seed 0` is the one reading: it
writes `results/detect-conditions.json` through the recorder, with the commit, the command, the times, the exit code, the models' hashes, a row for every
crack read and the number read and the number that stand alone. `uv run errorbudget result-tables` makes the two tables below from it; the first
is over the initial and cycled sections together and shows the share found as two decimals, half away from zero, with a star after a share whose ratio to
full sharpness lies outside the band or does not exist; the second sets the limits of the three lines side by side. Until the file exists each says "not yet read".

### The share found, under every condition and size

<!-- table: detection, share found under each condition -->
| Condition | All widths: real | All widths: new path | All widths: copied | Below 1.5 px: real | Below 1.5 px: new path | Below 1.5 px: copied |
| --- | --- | --- | --- | --- | --- | --- |
| Cracks | 400 | 400 | 400 | 131 | 131 | 131 |
| Full sharpness | 0.83 | 0.73 | 0.88 | 0.80 | 0.53 | 0.71 |
| `blur-0.5` | 0.82 | 0.73 | 0.87 | 0.82 | 0.52 | 0.66 |
| `blur-1` | 0.69 | 0.58 | 0.77 | 0.55* | 0.32* | 0.47* |
| `blur-2` | 0.16* | 0.12* | 0.27* | 0.05* | 0.04* | 0.15* |
| `noise-5` | 0.84 | 0.71 | 0.87 | 0.79 | 0.49 | 0.67 |
| `noise-10` | 0.82 | 0.66 | 0.84 | 0.73 | 0.39* | 0.59 |
| `noise-20` | 0.75 | 0.55 | 0.76 | 0.64 | 0.29* | 0.47* |
| `low-contrast-0.25` | 0.82 | 0.71 | 0.87 | 0.76 | 0.51 | 0.65 |
| `low-contrast-0.5` | 0.39* | 0.31* | 0.35* | 0.32* | 0.23* | 0.25* |
| `low-contrast-0.75` | 0.04* | 0.04* | 0.03* | 0.00* | 0.01* | 0.00* |
| `streaks-10` | 0.82 | 0.73 | 0.88 | 0.80 | 0.54 | 0.70 |
| `streaks-20` | 0.81 | 0.72 | 0.88 | 0.80 | 0.53 | 0.71 |
| `streaks-40` | 0.80 | 0.71 | 0.87 | 0.79 | 0.53 | 0.70 |
| `stripes-5` | 0.82 | 0.72 | 0.88 | 0.80 | 0.54 | 0.70 |
| `stripes-10` | 0.82 | 0.72 | 0.87 | 0.79 | 0.54 | 0.68 |
| `stripes-20` | 0.79 | 0.71 | 0.86 | 0.75 | 0.53 | 0.64 |
| `coarsen-45+noise-10` | 0.68 | 0.48* | 0.73 | 0.54* | 0.18* | 0.37* |
| `coarsen-45+blur-1` | 0.11* | 0.10* | 0.20* | 0.02* | 0.02* | 0.10* |
| `streaks-20+noise-10` | 0.80 | 0.67 | 0.83 | 0.73 | 0.44 | 0.60 |
| 32 nm | 0.77 | 0.66 | 0.83 | 0.71 | 0.44 | 0.58 |
| 45 nm | 0.66 | 0.56 | 0.76 | 0.54* | 0.29* | 0.44* |
| 64 nm | 0.41* | 0.36* | 0.62* | 0.21* | 0.12* | 0.26* |
| 90 nm | 0.14* | 0.11* | 0.25* | 0.02* | 0.02* | 0.10* |
| 128 nm | 0.06* | 0.06* | 0.10* | 0.01* | 0.02* | 0.02* |
| 180 nm | 0.02* | 0.01* | 0.03* | 0.00* | 0.00* | 0.00* |
<!-- end table -->

### The limits for being found

<!-- table: detection, limits for being found -->
| Width | Cracks (real / new path / copied) | real | new path | copied |
| --- | --- | --- | --- | --- |
| All widths | 400 / 400 / 400 | 45 | 45 | 45 |
| Below 1.5 px | 131 / 131 / 131 | 32 | 32 | 32 |
| 1.5 to 2.5 px | 134 / 134 / 134 | 45 | 45 | 64 |
| 2.5 to 4 px | 93 / 93 / 93 | 45 | 45 | 64 |
| 4 px or wider | 42 / 42 / 42 | 64 | 45 | 64 |
<!-- end table -->

## A second, unfamiliar image

Study 1 also asks that the accept-or-return check be run on an image from another laboratory, where the question is not cracks. The image is the public
NMC811 cathode cross-section of the second dataset ([`data.md`](data.md#the-second-electrode-image)), and the question is **the area of the pores**: how much
of the image a threshold calls pore, and how far that share moves when the image is made worse in the ways of "Other ways an image falls short". **No crack
model reads this image**: the models need the brightness of the crack sections and were never trained on it, and the code (`src/errorbudget/nmc811.py`)
imports none. The pore area is read here only by a threshold. Everything below is set up by built images; no figure from the real image is given on this page.

**Pore share.** The share of the image that is not bright solid by the split of the data checks (`checks.bright_solid`, the first step of `checks.solid_and_thin`):
the image smoothed by a Gaussian of 1 pixel and set against Otsu's threshold of the image. Nothing else: the closing that `checks.solid_and_thin` goes on to apply is
not applied, and there is no smoothing beyond that one. An image of one grey level has no threshold and so no pore share.

**The conditions.** The image is made worse by each of the 18 conditions of "The conditions, fixed in advance" (`degrade.apply`, one seed), and the pore share of
the result is divided by the pore share of the untouched image. A ratio from 0.75 to 1.25, either edge included, holds. A table row gives the ratio (two decimals,
half away from zero, a star after one outside the band), whether it holds, and the share of pixels cut off at black or white at each step, as `degrade` counts it.

**Against the segmentation.** At full quality the share the threshold finds is set beside the share of pore in the dataset's own segmentation, with the Dice score
of the two (`checks.dice`). It is the only check that the threshold finds the pores at all, and it is reported whatever it shows.

**Accept or return.** The accept-or-return check of the next section (`accept.measure`, `accept.read_limits` and `accept.verdict`, not a copy of them) is run on
the image against the limits file made for cracks. The first line of its output says so: "checked against limits made for crack measurement on another
laboratory's images". With no pixel size the verdict is "returned: pixel size not given", and that is a result, not a failure of the check.

**Choices of the project** (proposed, the project's own choice; each is built as written).

- *Which colour is the pore.* The darkest in the image, because the record does not say ([`data.md`](data.md#the-second-electrode-image)). The alternative is to stop and ask.
- *The limits.* The image is checked against the crack limits as they are. The alternative, a set of limits for pore area read from this table, would be set on the
  same image it then judges.
- *Coarsening.* The pixel size of this image is not known, so "coarsening to 45 nm" in the two pairs that coarsen cannot be turned into a factor from its own pixel.
  It becomes a factor of 2, which is about 45 nm over 22.3 nm, the pixel of the crack sections; the result names the factor. The alternative is to leave those two pairs out.

**How to run it.** `uv run errorbudget nmc811 --layout-only` prints what the three files are (shape, type, whether the MD5 is the published one, the colours of the
segmentation, the pixel size or "not given") and nothing else; it writes nothing. `uv run errorbudget nmc811 --seed 0` is the one reading: it writes
`results/nmc811.json` through the recorder, and `uv run errorbudget result-tables` makes the table below from it. It was run once, recorded on 20 December from commit `c6024e4`; what the table shows is not yet written here.

<!-- table: second image, pore area under each condition -->
| Condition | Ratio of pore share to the untouched image | Within 0.75 to 1.25 | Cut off at black or white, per step |
| --- | --- | --- | --- |
| `blur-0.5` | 1.00 | yes | 0.0% |
| `blur-1` | 1.01 | yes | 0.0% |
| `blur-2` | 1.00 | yes | 0.0% |
| `noise-5` | 1.00 | yes | 0.3% |
| `noise-10` | 1.00 | yes | 0.6% |
| `noise-20` | 1.03 | yes | 1.5% |
| `low-contrast-0.25` | 1.01 | yes | 0.0% |
| `low-contrast-0.5` | 0.99 | yes | 0.0% |
| `low-contrast-0.75` | 0.97 | yes | 0.0% |
| `streaks-10` | 1.00 | yes | 0.3% |
| `streaks-20` | 1.00 | yes | 0.6% |
| `streaks-40` | 1.01 | yes | 1.2% |
| `stripes-5` | 1.00 | yes | 0.3% |
| `stripes-10` | 1.00 | yes | 0.7% |
| `stripes-20` | 1.06 | yes | 1.6% |
| `coarsen-45+noise-10` | 0.99 | yes | 0.0% / 0.6% |
| `coarsen-45+blur-1` | 0.99 | yes | 0.0% / 0.0% |
| `streaks-20+noise-10` | 1.01 | yes | 0.6% / 0.9% |
<!-- end table -->

**What this does not show.** That a threshold finds the pores of this image (only the Dice score does, once read), that the pixel size is anything in particular, or
that the limits made for cracks mean anything for pore area. The conditions are simulated on one image, with one seed.

## Limits for imaging

This derives limits for imaging from the two results above, by a rule fixed before any limit was computed. It needs no new reading by a
model, no image and no graphics card: it reads `results/conditions-read.json` (the reading under the fixed conditions) and
`results/coarsen-read.json` (Prediction 2's scored reading, by averaging) and nothing else. `uv run errorbudget limits` prints the limits and writes
nothing; `uv run errorbudget result-tables` writes the three tables below; `uv run errorbudget imaging-request` writes the one-page request,
[`imaging-request.md`](imaging-request.md), from the same two files. The limits file `limits.json`, which `errorbudget limits --record` writes through
the results-file writer, has not been written yet: it is made once, from a clean commit. Nothing here is a pass mark, and all of it is **provisional**:
the faults are simulated (see "Result under the other conditions").

**The rule.** It is the rule of Prediction 2 ("How Prediction 2 is scored", point 3), with two words that the coarsening grid did not need. For one
kind of fault, one crack type and one measure (count, length or area), the ratios to full sharpness at the strengths read, weakest first, give the limit:
the strongest strength before the first ratio outside 0.75 to 1.25, looked for from the weakest strength upward. A ratio back inside the band at a
stronger strength does not move it, and a ratio on either edge holds; ratios are compared as computed, without rounding. Two cases are written in words, never as
a number: if the weakest strength read already fails, the limit is **"below"** that strength (for blur, below 0.5 pixel), never full sharpness, because nothing
weaker was read; if no strength fails, it is **"at least"** the strongest strength read, never a number past it. A zero total at full sharpness gives no limit,
and the table says n/a. The band is the one of `coarse_reading`, not a copy of it.

**The kinds of fault.** Pixel size, from `coarsen-read.json` (averaging, the grid of Prediction 2, in nanometres), and blur, noise, low contrast, streaks and
stripes, from `conditions-read.json` (three strengths each, in the units of the dial: pixels of extra blur, grey levels, a share, grey levels, grey levels). The three
pairs of the list are **not** kinds of fault: they set no limit, and the first table shows each as "holds" or "does not hold" beside the limits.

**Where the totals come from.** The totals of the named sections are added first and the ratios are made on the sums, never as the mean of the sections' ratios
(`coarse_reading.conditions_over`, and the same sum for the pixel sizes). The limits are those of the **initial and cycled sections together**; the stored section
sets none (docs/analysis-plan.md, section 2). Each section's own limits are shown beside, the stored section's too, marked as setting none.

**Choices of the project** (proposed, the project's own choice; none is a ruling):

- *The limit a request asks for.* For each kind of fault, the strictest limit over the three crack types and the three measures (count, length and area: what the
  request names), taken from the **stricter of the initial and the cycled section read alone**, with the limit of the two together shown beside it. The reason is that
  the third table shows that a limit read from the total does not hold for a single section, and a partner images one section at a time. The alternative is to ask for
  the limit of the two together and print the disagreements under it.
- *Pixel size.* It is read from `coarsen-read.json` (averaging, the scored way) over the initial and cycled sections, as for the other faults, and for all three measures.
  Prediction 2 itself was scored over all three sections and stays as scored; the alternative is to quote Prediction 2's own limits over three sections.
- *Disagreements.* A cell is a kind of fault, a crack type and a measure. The third table counts, for each section alone, the cells where its own limit is stricter than
  the limit of the two together, and lists them with the section's ratio at the strength of the limit of the two together (a star marks one outside the band). The stored
  section is counted too, beside the others; the request counts the initial and cycled sections only.

**How to read the tables.** A cell of the first two tables is a limit in the unit of its row: a strength, "below" the weakest strength read, "at least" the strongest strength
read, or n/a. The first table is over the initial and cycled sections together (source: `result.sections.initial` and `result.sections.cycled` of both files, summed); the second
has a row for each section and kind of fault, from that section's totals alone.

<!-- table: limits, initial and cycled -->
| Kind of fault | in-grain count | in-grain length | in-grain area | hairline count | hairline length | hairline area | open count | open length | open area |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Pixel size (nm) | 32 | 32 | 45 | 32 | 32 | 32 | 90 | 45 | 64 |
| Blur (pixels of extra blur) | 1 | 0.5 | 1 | 0.5 | 0.5 | 0.5 | 0.5 | 1 | 1 |
| Noise (grey levels) | at least 20 | 10 | 10 | 10 | at least 20 | at least 20 | at least 20 | 10 | 10 |
| Low contrast (share) | at least 0.75 | 0.5 | 0.5 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 |
| Streaks (grey levels) | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 |
| Stripes (grey levels) | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 |
| `coarsen-45+noise-10` (a pair, sets no limit) | does not hold | does not hold | does not hold | does not hold | does not hold | does not hold | holds | holds | holds |
| `coarsen-45+blur-1` (a pair, sets no limit) | does not hold | does not hold | does not hold | does not hold | does not hold | does not hold | does not hold | does not hold | does not hold |
| `streaks-20+noise-10` (a pair, sets no limit) | holds | holds | holds | holds | holds | holds | holds | holds | holds |
<!-- end table -->

<!-- table: limits, each section's own -->
| Section | Kind of fault | in-grain count | in-grain length | in-grain area | hairline count | hairline length | hairline area | open count | open length | open area |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| initial | Pixel size (nm) | 64 | 45 | below 32 | 32 | 32 | 32 | 32 | 32 | below 32 |
| initial | Blur (pixels of extra blur) | 0.5 | 1 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 |
| initial | Noise (grey levels) | 10 | 10 | 5 | 5 | 10 | 10 | below 5 | 5 | 5 |
| initial | Low contrast (share) | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 | 0.5 | 0.25 | 0.25 |
| initial | Streaks (grey levels) | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 |
| initial | Stripes (grey levels) | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 |
| cycled | Pixel size (nm) | below 32 | below 32 | below 32 | below 32 | below 32 | below 32 | 64 | 45 | 45 |
| cycled | Blur (pixels of extra blur) | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 1 | 1 |
| cycled | Noise (grey levels) | 10 | 10 | 10 | 10 | 5 | 5 | 10 | 10 | 10 |
| cycled | Low contrast (share) | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 |
| cycled | Streaks (grey levels) | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 |
| cycled | Stripes (grey levels) | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 |
| stored (shown beside, sets no limit) | Pixel size (nm) | 32 | 32 | 45 | below 32 | below 32 | below 32 | below 32 | below 32 | below 32 |
| stored (shown beside, sets no limit) | Blur (pixels of extra blur) | 1 | 0.5 | 1 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 |
| stored (shown beside, sets no limit) | Noise (grey levels) | 5 | 5 | 5 | 5 | 10 | 10 | 10 | 10 | below 5 |
| stored (shown beside, sets no limit) | Low contrast (share) | 0.25 | 0.25 | at least 0.75 | 0.25 | 0.5 | at least 0.75 | below 0.25 | 0.25 | 0.25 |
| stored (shown beside, sets no limit) | Streaks (grey levels) | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 | at least 40 |
| stored (shown beside, sets no limit) | Stripes (grey levels) | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 | at least 20 |
<!-- end table -->

<!-- table: limits, disagreements -->
| Section | Cells where its own limit is stricter | Cells compared |
| --- | --- | --- |
| initial | 19 | 54 |
| cycled | 17 | 54 |
| stored (shown beside, sets no limit) | 19 | 54 |

| Section | Kind of fault | Crack type | Measure | Its own limit | Limit of the two together | Its ratio at the strength of the limit of the two together |
| --- | --- | --- | --- | --- | --- | --- |
| initial | Pixel size (nm) | in-grain | area | below 32 | 45 | 1.24 at 45 |
| initial | Pixel size (nm) | open | count | 32 | 90 | 6.18* at 90 |
| initial | Pixel size (nm) | open | length | 32 | 45 | 1.66* at 45 |
| initial | Pixel size (nm) | open | area | below 32 | 64 | 2.06* at 64 |
| initial | Blur (pixels of extra blur) | in-grain | count | 0.5 | 1 | 1.38* at 1 |
| initial | Blur (pixels of extra blur) | in-grain | area | 0.5 | 1 | 1.38* at 1 |
| initial | Blur (pixels of extra blur) | open | length | 0.5 | 1 | 1.72* at 1 |
| initial | Blur (pixels of extra blur) | open | area | 0.5 | 1 | 1.87* at 1 |
| initial | Noise (grey levels) | in-grain | count | 10 | at least 20 | 1.35* at 20 |
| initial | Noise (grey levels) | in-grain | area | 5 | 10 | 0.74* at 10 |
| initial | Noise (grey levels) | hairline | count | 5 | 10 | 0.73* at 10 |
| initial | Noise (grey levels) | hairline | length | 10 | at least 20 | 0.42* at 20 |
| initial | Noise (grey levels) | hairline | area | 10 | at least 20 | 0.43* at 20 |
| initial | Noise (grey levels) | open | count | below 5 | at least 20 | 2.80* at 20 |
| initial | Noise (grey levels) | open | length | 5 | 10 | 1.48* at 10 |
| initial | Noise (grey levels) | open | area | 5 | 10 | 1.51* at 10 |
| initial | Low contrast (share) | in-grain | count | 0.25 | at least 0.75 | 2.00* at 0.75 |
| initial | Low contrast (share) | in-grain | length | 0.25 | 0.5 | 2.35* at 0.5 |
| initial | Low contrast (share) | in-grain | area | 0.25 | 0.5 | 2.36* at 0.5 |
| cycled | Pixel size (nm) | in-grain | count | below 32 | 32 | 0.57* at 32 |
| cycled | Pixel size (nm) | in-grain | length | below 32 | 32 | 0.56* at 32 |
| cycled | Pixel size (nm) | in-grain | area | below 32 | 45 | 0.46* at 45 |
| cycled | Pixel size (nm) | hairline | count | below 32 | 32 | 0.70* at 32 |
| cycled | Pixel size (nm) | hairline | length | below 32 | 32 | 0.67* at 32 |
| cycled | Pixel size (nm) | hairline | area | below 32 | 32 | 0.69* at 32 |
| cycled | Pixel size (nm) | open | count | 64 | 90 | 0.04* at 90 |
| cycled | Pixel size (nm) | open | area | 45 | 64 | 0.61* at 64 |
| cycled | Blur (pixels of extra blur) | in-grain | count | 0.5 | 1 | 0.45* at 1 |
| cycled | Blur (pixels of extra blur) | in-grain | area | 0.5 | 1 | 0.49* at 1 |
| cycled | Noise (grey levels) | in-grain | count | 10 | at least 20 | 0.60* at 20 |
| cycled | Noise (grey levels) | hairline | length | 5 | at least 20 | 1.65* at 20 |
| cycled | Noise (grey levels) | hairline | area | 5 | at least 20 | 1.80* at 20 |
| cycled | Noise (grey levels) | open | count | 10 | at least 20 | 0.59* at 20 |
| cycled | Low contrast (share) | in-grain | count | 0.25 | at least 0.75 | 0.00* at 0.75 |
| cycled | Low contrast (share) | in-grain | length | 0.25 | 0.5 | 0.11* at 0.5 |
| cycled | Low contrast (share) | in-grain | area | 0.25 | 0.5 | 0.11* at 0.5 |
| stored | Pixel size (nm) | hairline | count | below 32 | 32 | 0.54* at 32 |
| stored | Pixel size (nm) | hairline | length | below 32 | 32 | 0.59* at 32 |
| stored | Pixel size (nm) | hairline | area | below 32 | 32 | 0.63* at 32 |
| stored | Pixel size (nm) | open | count | below 32 | 90 | 2.80* at 90 |
| stored | Pixel size (nm) | open | length | below 32 | 45 | 2.09* at 45 |
| stored | Pixel size (nm) | open | area | below 32 | 64 | 2.89* at 64 |
| stored | Blur (pixels of extra blur) | open | length | 0.5 | 1 | 2.36* at 1 |
| stored | Blur (pixels of extra blur) | open | area | 0.5 | 1 | 2.55* at 1 |
| stored | Noise (grey levels) | in-grain | count | 5 | at least 20 | 0.38* at 20 |
| stored | Noise (grey levels) | in-grain | length | 5 | 10 | 0.67* at 10 |
| stored | Noise (grey levels) | in-grain | area | 5 | 10 | 0.65* at 10 |
| stored | Noise (grey levels) | hairline | count | 5 | 10 | 1.45* at 10 |
| stored | Noise (grey levels) | hairline | length | 10 | at least 20 | 1.28* at 20 |
| stored | Noise (grey levels) | hairline | area | 10 | at least 20 | 1.33* at 20 |
| stored | Noise (grey levels) | open | count | 10 | at least 20 | 0.39* at 20 |
| stored | Noise (grey levels) | open | area | below 5 | 10 | 0.90 at 10 |
| stored | Low contrast (share) | in-grain | count | 0.25 | at least 0.75 | 0.58* at 0.75 |
| stored | Low contrast (share) | in-grain | length | 0.25 | 0.5 | 0.73* at 0.5 |
| stored | Low contrast (share) | open | count | below 0.25 | 0.25 | 0.57* at 0.25 |
<!-- end table -->

**What this does not show.** Nothing about a real microscope: every fault but pixel size is simulated, one model for each section and one seed of the noise and the stripes were
read, once, and the strengths between those read are not known to hold. Where a limit is "at least" the strongest strength read, no failure was seen; that is not evidence that the
fault never matters. A limit that is "below" the weakest strength read says only that the first strength already failed.

## Limits as pixels across a crack

A limit in nanometres of pixel size is a limit on one microscope's pixels. Over the width of a typical crack it becomes a number of pixels across the crack,
which another microscope can ask for. This needs no new reading by a model, no image and no graphics card. It is computed by `uv run errorbudget result-tables` from
recorded files: `results/coarsen-initial.json` and `results/coarsen-cycled.json` (the published labels of the initial and the cycled section, `result.full_sharpness`),
`results/coarsen-read.json` (the model's reading at full sharpness, `result.sections.<section>.full_sharpness`, and the pixel-size limits through "Limits for imaging")
and `results/conditions-read.json` (the blur limits through the same). **The stored section's published labels are not read here**
(docs/analysis-plan.md, section 2): its model's reading is shown beside, and nothing of its labels.

**A typical width** is the area over the length of a crack type at full sharpness, in nanometres. The areas and the lengths of the initial and the cycled section are added
first and the ratio is made on the sums, never as the mean of the two sections' widths (`across.typical_width_over`). A type with no length has no width, and its cells say n/a.

**Pixels across at the limit** is the typical width over the pixel size of the limit. A limit that is "below" the weakest size read (32 nm) gives "more than" the
value at 32 nm, because nothing finer was read; a limit that is "at least" the strongest size read (180 nm) gives "at most" the value at 180 nm, because nothing failed
and nothing coarser was read. For blur, the limit in pixels of extra blur is also given over the typical width in pixels, "blur at the limit, as a share of the
crack's width", with the same words ("below" and "at least"); a pixel is 22.285 nm, the mean of the two sections' (22.28 and 22.29 nm). Noise, low contrast, streaks and
stripes are in grey levels and are not converted. Widths and pixels across are given to one decimal and the share to two, half away from zero.

**Choice of the project** (proposed, the project's own choice; not a ruling): the headline width is the width of the published labels, area over length, with the model's
width beside it. Summed darkness gives a narrower gap for hairline cracks, 1.3 to 1.8 pixels ([`drawn-cracks.md`](drawn-cracks.md)); it is named here and not used, because it
rests on a fitted blur and is not in a results file. The alternative is to take that gap as the headline, which needs a recorded run of `appearance.traces` on the
initial and the cycled section. Both widths are of the labelled crack, which is wider than the gap, so "pixels across" here is the labelled crack's width, not the gap's.

<!-- table: limits in pixels across the crack -->
| Crack type | Measure | Pixel-size limit (nm) | Typical width by labels (nm) | Typical width by model (nm) | Pixels across at the limit, by labels | Pixels across at the limit, by model | Blur limit (pixels of extra blur) | Blur at the limit, share of the width by labels | Blur at the limit, share of the width by model |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | count | 32 | 112.6 | 133.8 | 3.5 | 4.2 | 1 | 0.20 | 0.17 |
| in-grain | length | 32 | 112.6 | 133.8 | 3.5 | 4.2 | 0.5 | 0.10 | 0.08 |
| in-grain | area | 45 | 112.6 | 133.8 | 2.5 | 3.0 | 1 | 0.20 | 0.17 |
| hairline | count | 32 | 104.5 | 121.3 | 3.3 | 3.8 | 0.5 | 0.11 | 0.09 |
| hairline | length | 32 | 104.5 | 121.3 | 3.3 | 3.8 | 0.5 | 0.11 | 0.09 |
| hairline | area | 32 | 104.5 | 121.3 | 3.3 | 3.8 | 0.5 | 0.11 | 0.09 |
| open | count | 90 | 156.5 | 168.5 | 1.7 | 1.9 | 0.5 | 0.07 | 0.07 |
| open | length | 45 | 156.5 | 168.5 | 3.5 | 3.7 | 1 | 0.14 | 0.13 |
| open | area | 64 | 156.5 | 168.5 | 2.4 | 2.6 | 1 | 0.14 | 0.13 |
<!-- end table -->

By the labels, at the pixel-size limit a typical crack is 1.7 to 3.5 pixels across in each of the nine cells, and by the model 1.9 to 4.2; no cell is "more than" or "at most",
because no pixel-size limit of the initial and cycled sections together is below 32 nm or at least 180 nm. Blur at its limit is 0.07 to 0.20 of the crack's width by the labels
and 0.07 to 0.17 by the model.

The widths of each section, by the labels and by the model, and the model's for the stored section beside them:

<!-- table: typical crack width, each section -->
| Crack type | Labels, initial (nm) | Labels, cycled (nm) | Labels, together (nm) | Model, initial (nm) | Model, cycled (nm) | Model, together (nm) | Model, stored (shown beside; its labels are not read) (nm) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| in-grain | 111.9 | 113.0 | 112.6 | 139.9 | 130.0 | 133.8 | 140.9 |
| hairline | 100.9 | 111.0 | 104.5 | 124.9 | 113.8 | 121.3 | 117.4 |
| open | 144.2 | 158.4 | 156.5 | 167.4 | 168.7 | 168.5 | 170.8 |
<!-- end table -->

**What this does not show.** The width of the labelled crack is not the width of the gap, and the model's width is of what the model marks, which is wider still. The limits
it is applied to are provisional (see "Limits for imaging"); it carries a limit over to another microscope only as far as that microscope's cracks have the width of these
sections' labels.

## How crack types turn into each other, and look-alikes

**Run on 20 December 2026.** The two readings were run from a clean commit, `cecb2e0`, each ending with exit code 0: `uv run errorbudget read-transitions initial cycled --seed 0`
(step `read-transitions-20261220`; the two held-out models, seed 0, and the graphics card; the time was put beforehand at an estimate of 9 minutes, not a measurement: two of the
three sections that `read-conditions` read in 7 minutes, with 25 readings of each tile instead of 19,
and the look-alikes sorted once on each section) wrote `transitions.json`; `uv run errorbudget look-alikes initial cycled` (step `look-alikes-20261220`; images and labels only: no model, no graphics card; the time was put beforehand at an estimate of a minute or two) wrote `look-alikes.json`.
The two tables below are made from those files by `uv run errorbudget result-tables`; what the tables show is not yet written.
`uv run errorbudget look-alikes initial --layout-only` prints only the number of tiles it would read, how many of their images and labels load and the size of the section's whole
picture, and makes the one dark/bright split of that picture once to time it (the seconds go to the error output). Both commands refuse the stored section: it sets no limit
(docs/analysis-plan.md, section 2), and nothing in this part reads its labels.

**How types turn into each other** (`coarse_reading.transitions`). On the same tiles that do not overlap, with the same reader, the same enlarging and the same seed for each
tile as `read_conditions`, each tile is read at full sharpness and again under each of the 18 conditions of the fixed list and at each of the six pixel sizes of Prediction 2
(32 to 180 nm, by averaging, enlarged back as there). The result is a table of pixel counts for each reading: its rows are the type the model marks at full sharpness
(in-grain, hairline, open, none), its columns the type it marks under the reading (the same four). A pixel the model marks as two classes counts in each row and each column it
belongs to (0.26% of crack pixels carry two classes in the labels, [`data.md`](data.md)), so a row's total is the sum of its cells. The cell none to none is not counted: it
is almost the whole image. The shares are of each row's total, and a row with nothing in it has no share. A sentence for each crack type names the largest move into another type
(for example hairline to open) from the file, over every reading; none is not a type. The counts of the initial and cycled sections are added first and the shares made on the
sums.

**Look-alikes** (`look_alikes.look_alikes`). The dark features of `checks.solid_and_thin` are the dark places narrower than about nine pixels inside the solid, that is, those a
disk nine pixels across does not fit in. Each connected piece is a candidate. It is **not** a look-alike if any pixel of it lies within 3 pixels of a labelled crack pixel of any
class (a disk of radius 3, as `checks.double_labels` uses). Each piece left is sorted by where it touches the edge of the solid, which is where its pixels have a neighbour
above, below, left or right in the dark that is wider than nine pixels: in two or more separate places, a **gap between particles**; in none, **enclosed: pore or pulled-out
grain, not told apart**; once, a **dead end**. Dark regions wider than that, inside the solid (those that do not reach the edge of the picture), are counted as **wide
enclosed dark region**, by the same 3-pixel rule. The run counts the features and their area of each kind for each section, and the features the 3-pixel rule left out.
In `read-transitions` the share of the model's marks of each crack type that fall on each kind of look-alike is counted too, at full sharpness and under each reading, on the
initial and cycled sections, whose labels may be read.

**Size bands, and what the pages quote.** Nothing is left out of the count: for every kind the count and the area are recorded in four bands of a feature's size in pixels,
fixed here before any real section is counted (under 5; 5 to 19; 20 to 99; 100 and more), and in total, and the bands add to the total. A feature's size is its pixels
(the pieces of the dark that touch by eight neighbours, as above). The share of the model's marks on look-alikes in `read-transitions` is recorded by the same four bands, from
the same sorting. **The figure quoted is the total of each kind, with its four bands beside it.** Every page, the readout and the front page quote it so, and no sentence or table
quotes a total with a band taken out or names one band as the count. A reader may set specks aside by reading the bands as given; the project does not do it for them. The
reason for bands is a trial on built pictures (blurred discs on a dark ground, noise of 5 grey levels, no crack drawn, 1,024 pixels across): of 245 to 328 dead ends the rule
found on a picture, 100 to 135 were under 5 pixels and 193 to 261 under 20. Those figures are from built pictures, from a trial made when the bands were settled, and are given as that trial gave them (the rule on what is quoted is for the counts of
the recorded run); the tests do not repeat it, and they say nothing about a real section. The counts of the recorded run are in the table below; what they show is not yet written.

The look-alikes of the recorded run, each kind as its total with its four size bands beneath it, for each section and over the two together:

<!-- table: look-alikes, each kind and size band -->
Look-alikes: dark features that are not labelled cracks, sorted by a rule, not checked by a person.
A feature within 3 pixels of a labelled crack is not one. Images and labels only.
Each kind is the total, with the four size bands of a feature (in pixels) beneath it; the bands add to the total, and none is left out.

all named
  gap between particles                                   12356 features    1135561 pixels        563902699 nm2
    under 5 pixels                                            9 features         34 pixels            16881 nm2
    5 to 19 pixels                                          424 features       5648 pixels          2804420 nm2
    20 to 99 pixels                                        8010 features     468986 pixels        232883503 nm2
    100 pixels and more                                    3913 features     660893 pixels        328197895 nm2
  enclosed: pore or pulled-out grain, not told apart       4376 features     101809 pixels         50560452 nm2
    under 5 pixels                                         1518 features       3349 pixels          1663134 nm2
    5 to 19 pixels                                         1486 features      15158 pixels          7527488 nm2
    20 to 99 pixels                                        1189 features      51739 pixels         25693470 nm2
    100 pixels and more                                     183 features      31563 pixels         15676360 nm2
  dead end                                                49889 features     568275 pixels        282198870 nm2
    under 5 pixels                                        30690 features      62525 pixels         31048796 nm2
    5 to 19 pixels                                        11820 features     118294 pixels         58741459 nm2
    20 to 99 pixels                                        6576 features     258644 pixels        128438060 nm2
    100 pixels and more                                     803 features     128812 pixels         63970556 nm2
  wide enclosed dark region                                4032 features    4951736 pixels       2458631728 nm2
    under 5 pixels                                            0 features          0 pixels                0 nm2
    5 to 19 pixels                                            0 features          0 pixels                0 nm2
    20 to 99 pixels                                         521 features      41197 pixels         20456984 nm2
    100 pixels and more                                    3511 features    4910539 pixels       2438174744 nm2
  left out: within 3 pixels of a labelled crack            7502 features   10397550 pixels

initial
  gap between particles                                    7509 features     659826 pixels        327536571 nm2
    under 5 pixels                                            7 features         27 pixels            13403 nm2
    5 to 19 pixels                                          297 features       3939 pixels          1955313 nm2
    20 to 99 pixels                                        5008 features     290383 pixels        144145657 nm2
    100 pixels and more                                    2197 features     365477 pixels        181422198 nm2
  enclosed: pore or pulled-out grain, not told apart       2392 features      51042 pixels         25337167 nm2
    under 5 pixels                                          810 features       1789 pixels           888057 nm2
    5 to 19 pixels                                          817 features       8245 pixels          4092805 nm2
    20 to 99 pixels                                         679 features      28599 pixels         14196498 nm2
    100 pixels and more                                      86 features      12409 pixels          6159808 nm2
  dead end                                                29619 features     325804 pixels        161728584 nm2
    under 5 pixels                                        18108 features      36755 pixels         18245123 nm2
    5 to 19 pixels                                         7187 features      72285 pixels         35882158 nm2
    20 to 99 pixels                                        3893 features     151863 pixels         75384550 nm2
    100 pixels and more                                     431 features      64901 pixels         32216753 nm2
  wide enclosed dark region                                2669 features    3610249 pixels       1792121827 nm2
    under 5 pixels                                            0 features          0 pixels                0 nm2
    5 to 19 pixels                                            0 features          0 pixels                0 nm2
    20 to 99 pixels                                         325 features      25807 pixels         12810554 nm2
    100 pixels and more                                    2344 features    3584442 pixels       1779311274 nm2
  left out: within 3 pixels of a labelled crack            3726 features    6613236 pixels

cycled
  gap between particles                                    4847 features     475735 pixels        236366128 nm2
    under 5 pixels                                            2 features          7 pixels             3478 nm2
    5 to 19 pixels                                          127 features       1709 pixels           849107 nm2
    20 to 99 pixels                                        3002 features     178603 pixels         88737847 nm2
    100 pixels and more                                    1716 features     295416 pixels        146775697 nm2
  enclosed: pore or pulled-out grain, not told apart       1984 features      50767 pixels         25223284 nm2
    under 5 pixels                                          708 features       1560 pixels           775077 nm2
    5 to 19 pixels                                          669 features       6913 pixels          3434683 nm2
    20 to 99 pixels                                         510 features      23140 pixels         11496972 nm2
    100 pixels and more                                      97 features      19154 pixels          9516552 nm2
  dead end                                                20270 features     242471 pixels        120470286 nm2
    under 5 pixels                                        12582 features      25770 pixels         12803672 nm2
    5 to 19 pixels                                         4633 features      46009 pixels         22859300 nm2
    20 to 99 pixels                                        2683 features     106781 pixels         53053510 nm2
    100 pixels and more                                     372 features      63911 pixels         31753803 nm2
  wide enclosed dark region                                1363 features    1341487 pixels        666509901 nm2
    under 5 pixels                                            0 features          0 pixels                0 nm2
    5 to 19 pixels                                            0 features          0 pixels                0 nm2
    20 to 99 pixels                                         196 features      15390 pixels          7646431 nm2
    100 pixels and more                                    1167 features    1326097 pixels        658863470 nm2
  left out: within 3 pixels of a labelled crack            3776 features    3784314 pixels
<!-- end table -->

The share of each crack type's pixels marked as each type, or as none, under each reading of the recorded run, with a sentence for each type:

<!-- table: crack types under each reading -->
How the types a model marks turn into each other: for each type marked at full sharpness (row), the share of its pixels marked as each type, or as none, under the reading (column), seed 0.
A pixel marked as two classes counts in each row and each column it belongs to; none to none is not counted; a row's total is the sum of its cells.

all named
  blur-0.5
    in_grain  in_grain  84.3% | hairline   0.8% | open   0.2% | none  14.8%
    hairline  in_grain   0.6% | hairline  87.5% | open   0.9% | none  11.0%
    open      in_grain   0.0% | hairline   2.0% | open  91.7% | none   6.3%
    none      in_grain  17.6% | hairline  61.0% | open  21.3% | none   0.0%
  blur-1
    in_grain  in_grain  54.5% | hairline   0.9% | open   0.5% | none  44.1%
    hairline  in_grain   3.9% | hairline  46.3% | open   3.6% | none  46.2%
    open      in_grain   0.1% | hairline   1.0% | open  85.3% | none  13.5%
    none      in_grain  26.1% | hairline  26.6% | open  47.3% | none   0.0%
  blur-2
    in_grain  in_grain  11.7% | hairline   0.7% | open   0.6% | none  87.0%
    hairline  in_grain   1.9% | hairline   3.0% | open   4.4% | none  90.7%
    open      in_grain   0.1% | hairline   1.1% | open  11.5% | none  87.3%
    none      in_grain   7.5% | hairline  11.5% | open  81.0% | none   0.0%
  noise-5
    in_grain  in_grain  87.3% | hairline   1.2% | open   0.4% | none  11.2%
    hairline  in_grain   0.1% | hairline  89.5% | open   1.5% | none   9.0%
    open      in_grain   0.1% | hairline   0.9% | open  96.0% | none   3.0%
    none      in_grain  23.0% | hairline  39.2% | open  37.8% | none   0.0%
  noise-10
    in_grain  in_grain  76.3% | hairline   1.9% | open   0.5% | none  21.4%
    hairline  in_grain   0.3% | hairline  75.9% | open   1.4% | none  22.5%
    open      in_grain   0.1% | hairline   6.5% | open  86.2% | none   7.2%
    none      in_grain  21.5% | hairline  44.1% | open  34.5% | none   0.0%
  noise-20
    in_grain  in_grain  51.6% | hairline   4.1% | open   0.0% | none  44.2%
    hairline  in_grain   1.6% | hairline  51.1% | open   1.4% | none  45.9%
    open      in_grain   0.0% | hairline  22.8% | open  54.1% | none  23.1%
    none      in_grain  17.3% | hairline  59.5% | open  23.1% | none   0.0%
  low-contrast-0.25
    in_grain  in_grain  88.8% | hairline   0.2% | open   0.0% | none  11.0%
    hairline  in_grain   1.1% | hairline  88.6% | open   0.1% | none  10.2%
    open      in_grain   0.1% | hairline   3.9% | open  86.7% | none   9.3%
    none      in_grain  32.6% | hairline  51.3% | open  16.2% | none   0.0%
  low-contrast-0.5
    in_grain  in_grain  35.4% | hairline   1.2% | open   0.1% | none  63.3%
    hairline  in_grain  12.1% | hairline  20.6% | open   0.1% | none  67.2%
    open      in_grain   3.7% | hairline   5.4% | open  15.3% | none  75.5%
    none      in_grain  64.6% | hairline  28.9% | open   6.5% | none   0.0%
  low-contrast-0.75
    in_grain  in_grain   9.1% | hairline   0.0% | open   0.0% | none  90.9%
    hairline  in_grain   2.2% | hairline   0.7% | open   0.0% | none  97.1%
    open      in_grain   1.8% | hairline   0.0% | open   0.1% | none  98.1%
    none      in_grain  89.0% | hairline   4.0% | open   7.0% | none   0.0%
  streaks-10
    in_grain  in_grain  96.7% | hairline   0.1% | open   0.0% | none   3.1%
    hairline  in_grain   0.0% | hairline  96.3% | open   0.7% | none   2.9%
    open      in_grain   0.0% | hairline   0.4% | open  96.5% | none   3.1%
    none      in_grain  33.3% | hairline  42.2% | open  24.5% | none   0.0%
  streaks-20
    in_grain  in_grain  93.6% | hairline   0.4% | open   0.0% | none   5.9%
    hairline  in_grain   0.0% | hairline  93.2% | open   1.0% | none   5.7%
    open      in_grain   0.0% | hairline   0.4% | open  93.8% | none   5.8%
    none      in_grain  35.2% | hairline  41.2% | open  23.6% | none   0.0%
  streaks-40
    in_grain  in_grain  88.1% | hairline   0.7% | open   0.0% | none  11.2%
    hairline  in_grain   0.1% | hairline  87.2% | open   1.6% | none  11.0%
    open      in_grain   0.1% | hairline   0.3% | open  89.2% | none  10.4%
    none      in_grain  37.1% | hairline  39.4% | open  23.5% | none   0.0%
  stripes-5
    in_grain  in_grain  96.3% | hairline   0.2% | open   0.0% | none   3.5%
    hairline  in_grain   0.1% | hairline  95.7% | open   0.6% | none   3.7%
    open      in_grain   0.0% | hairline   0.7% | open  95.9% | none   3.4%
    none      in_grain  28.3% | hairline  49.3% | open  22.4% | none   0.0%
  stripes-10
    in_grain  in_grain  93.5% | hairline   0.2% | open   0.0% | none   6.2%
    hairline  in_grain   0.2% | hairline  91.4% | open   0.7% | none   7.7%
    open      in_grain   0.1% | hairline   0.9% | open  92.3% | none   6.7%
    none      in_grain  30.3% | hairline  48.2% | open  21.5% | none   0.0%
  stripes-20
    in_grain  in_grain  87.7% | hairline   0.5% | open   0.0% | none  11.8%
    hairline  in_grain   1.5% | hairline  80.0% | open   1.0% | none  17.6%
    open      in_grain   0.2% | hairline   1.4% | open  85.2% | none  13.2%
    none      in_grain  36.1% | hairline  44.1% | open  19.8% | none   0.0%
  coarsen-45+noise-10
    in_grain  in_grain  39.9% | hairline   2.4% | open   0.4% | none  57.3%
    hairline  in_grain   1.5% | hairline  48.3% | open   0.6% | none  49.5%
    open      in_grain   0.3% | hairline   5.7% | open  71.9% | none  22.1%
    none      in_grain  12.2% | hairline  64.9% | open  22.9% | none   0.0%
  coarsen-45+blur-1
    in_grain  in_grain   6.5% | hairline   0.3% | open   0.5% | none  92.6%
    hairline  in_grain   1.1% | hairline   1.4% | open   3.6% | none  93.9%
    open      in_grain   0.0% | hairline   0.4% | open   8.5% | none  91.0%
    none      in_grain   3.7% | hairline   7.7% | open  88.6% | none   0.0%
  streaks-20+noise-10
    in_grain  in_grain  76.7% | hairline   2.2% | open   0.4% | none  20.8%
    hairline  in_grain   0.3% | hairline  74.5% | open   1.7% | none  23.5%
    open      in_grain   0.1% | hairline   4.7% | open  87.3% | none   8.0%
    none      in_grain  23.4% | hairline  41.9% | open  34.7% | none   0.0%
  coarsen-32
    in_grain  in_grain  64.7% | hairline   0.9% | open   0.5% | none  34.0%
    hairline  in_grain   2.8% | hairline  66.6% | open   2.2% | none  28.4%
    open      in_grain   0.2% | hairline   1.8% | open  87.1% | none  10.8%
    none      in_grain  22.6% | hairline  43.8% | open  33.6% | none   0.0%
  coarsen-45
    in_grain  in_grain  51.0% | hairline   0.8% | open   0.4% | none  47.8%
    hairline  in_grain   3.8% | hairline  42.8% | open   3.1% | none  50.3%
    open      in_grain   0.3% | hairline   1.0% | open  82.1% | none  16.6%
    none      in_grain  25.0% | hairline  27.2% | open  47.8% | none   0.0%
  coarsen-64
    in_grain  in_grain  31.6% | hairline   0.5% | open   0.4% | none  67.5%
    hairline  in_grain   2.9% | hairline  14.2% | open   3.0% | none  79.9%
    open      in_grain   0.3% | hairline   1.2% | open  54.6% | none  43.9%
    none      in_grain  29.1% | hairline  16.5% | open  54.4% | none   0.0%
  coarsen-90
    in_grain  in_grain  11.6% | hairline   0.4% | open   0.4% | none  87.6%
    hairline  in_grain   1.4% | hairline   2.8% | open   1.9% | none  93.8%
    open      in_grain   0.3% | hairline   1.3% | open   8.4% | none  90.0%
    none      in_grain  13.4% | hairline  15.6% | open  71.0% | none   0.0%
  coarsen-128
    in_grain  in_grain   2.7% | hairline   0.2% | open   0.3% | none  96.9%
    hairline  in_grain   0.7% | hairline   1.1% | open   1.1% | none  97.2%
    open      in_grain   0.1% | hairline   0.5% | open   4.0% | none  95.5%
    none      in_grain   3.0% | hairline   3.8% | open  93.2% | none   0.0%
  coarsen-180
    in_grain  in_grain   0.6% | hairline   0.0% | open   0.3% | none  99.1%
    hairline  in_grain   0.2% | hairline   0.2% | open   0.7% | none  98.9%
    open      in_grain   0.2% | hairline   0.2% | open   1.5% | none  98.1%
    none      in_grain   3.2% | hairline   5.9% | open  91.0% | none   0.0%

initial
  blur-0.5
    in_grain  in_grain  90.9% | hairline   0.8% | open   0.0% | none   8.2%
    hairline  in_grain   0.8% | hairline  89.9% | open   0.0% | none   9.3%
    open      in_grain   0.1% | hairline   9.9% | open  76.8% | none  13.2%
    none      in_grain  20.4% | hairline  78.4% | open   1.2% | none   0.0%
  blur-1
    in_grain  in_grain  70.2% | hairline   0.2% | open   0.1% | none  29.4%
    hairline  in_grain   5.4% | hairline  45.5% | open   1.6% | none  47.5%
    open      in_grain   0.6% | hairline   5.5% | open  85.1% | none   8.8%
    none      in_grain  35.7% | hairline  37.7% | open  26.6% | none   0.0%
  blur-2
    in_grain  in_grain  21.8% | hairline   0.3% | open   1.4% | none  76.6%
    hairline  in_grain   2.6% | hairline   3.3% | open   6.2% | none  87.8%
    open      in_grain   0.4% | hairline   0.3% | open  78.9% | none  20.4%
    none      in_grain   7.3% | hairline  10.6% | open  82.1% | none   0.0%
  noise-5
    in_grain  in_grain  77.9% | hairline   1.7% | open   0.0% | none  20.4%
    hairline  in_grain   0.1% | hairline  88.5% | open   0.7% | none  10.8%
    open      in_grain   0.0% | hairline   1.3% | open  94.6% | none   4.1%
    none      in_grain   9.6% | hairline  71.1% | open  19.3% | none   0.0%
  noise-10
    in_grain  in_grain  64.9% | hairline   2.1% | open   0.0% | none  32.9%
    hairline  in_grain   0.4% | hairline  69.3% | open   1.7% | none  28.6%
    open      in_grain   0.0% | hairline   1.5% | open  89.4% | none   9.1%
    none      in_grain  12.8% | hairline  55.7% | open  31.6% | none   0.0%
  noise-20
    in_grain  in_grain  42.2% | hairline   2.2% | open   0.0% | none  55.7%
    hairline  in_grain   2.3% | hairline  36.3% | open   2.0% | none  59.5%
    open      in_grain   0.0% | hairline   4.5% | open  71.8% | none  23.6%
    none      in_grain  21.1% | hairline  35.6% | open  43.4% | none   0.0%
  low-contrast-0.25
    in_grain  in_grain  95.5% | hairline   0.1% | open   0.0% | none   4.5%
    hairline  in_grain   1.4% | hairline  87.0% | open   0.1% | none  11.4%
    open      in_grain   0.4% | hairline   7.2% | open  85.7% | none   6.8%
    none      in_grain  32.8% | hairline  57.5% | open   9.7% | none   0.0%
  low-contrast-0.5
    in_grain  in_grain  79.4% | hairline   0.1% | open   0.0% | none  20.5%
    hairline  in_grain  17.0% | hairline  23.3% | open   0.1% | none  59.5%
    open      in_grain  27.1% | hairline   8.5% | open  30.8% | none  33.6%
    none      in_grain  69.5% | hairline  23.4% | open   7.1% | none   0.0%
  low-contrast-0.75
    in_grain  in_grain  23.0% | hairline   0.0% | open   0.0% | none  77.0%
    hairline  in_grain   3.1% | hairline   1.0% | open   0.0% | none  95.9%
    open      in_grain  15.4% | hairline   0.0% | open   1.2% | none  83.3%
    none      in_grain  89.0% | hairline   4.0% | open   7.0% | none   0.0%
  streaks-10
    in_grain  in_grain  94.8% | hairline   0.2% | open   0.0% | none   5.1%
    hairline  in_grain   0.0% | hairline  96.1% | open   0.4% | none   3.5%
    open      in_grain   0.0% | hairline   0.9% | open  95.0% | none   4.1%
    none      in_grain  20.5% | hairline  71.9% | open   7.6% | none   0.0%
  streaks-20
    in_grain  in_grain  90.0% | hairline   0.4% | open   0.0% | none   9.6%
    hairline  in_grain   0.1% | hairline  92.8% | open   0.5% | none   6.7%
    open      in_grain   0.0% | hairline   0.5% | open  89.6% | none   9.9%
    none      in_grain  21.5% | hairline  70.9% | open   7.5% | none   0.0%
  streaks-40
    in_grain  in_grain  81.0% | hairline   0.9% | open   0.0% | none  18.2%
    hairline  in_grain   0.1% | hairline  86.5% | open   0.7% | none  12.7%
    open      in_grain   0.1% | hairline   0.3% | open  75.1% | none  24.5%
    none      in_grain  23.1% | hairline  70.6% | open   6.3% | none   0.0%
  stripes-5
    in_grain  in_grain  95.5% | hairline   0.3% | open   0.0% | none   4.2%
    hairline  in_grain   0.1% | hairline  95.6% | open   0.4% | none   4.0%
    open      in_grain   0.0% | hairline   1.7% | open  94.8% | none   3.5%
    none      in_grain  22.7% | hairline  70.7% | open   6.6% | none   0.0%
  stripes-10
    in_grain  in_grain  92.4% | hairline   0.3% | open   0.0% | none   7.4%
    hairline  in_grain   0.3% | hairline  90.9% | open   0.5% | none   8.3%
    open      in_grain   0.0% | hairline   1.9% | open  87.5% | none  10.6%
    none      in_grain  24.9% | hairline  68.2% | open   6.9% | none   0.0%
  stripes-20
    in_grain  in_grain  85.5% | hairline   0.4% | open   0.0% | none  14.1%
    hairline  in_grain   1.8% | hairline  78.0% | open   0.6% | none  19.6%
    open      in_grain   0.0% | hairline   3.3% | open  72.5% | none  24.2%
    none      in_grain  32.0% | hairline  63.4% | open   4.6% | none   0.0%
  coarsen-45+noise-10
    in_grain  in_grain  45.8% | hairline   1.6% | open   0.0% | none  52.6%
    hairline  in_grain   2.2% | hairline  42.0% | open   0.4% | none  55.4%
    open      in_grain   2.2% | hairline  12.5% | open  55.3% | none  29.9%
    none      in_grain  15.2% | hairline  79.8% | open   5.0% | none   0.0%
  coarsen-45+blur-1
    in_grain  in_grain  13.4% | hairline   0.1% | open   1.4% | none  85.1%
    hairline  in_grain   1.6% | hairline   1.8% | open   5.1% | none  91.5%
    open      in_grain   0.4% | hairline   0.0% | open  71.2% | none  28.4%
    none      in_grain   3.4% | hairline   7.0% | open  89.6% | none   0.0%
  streaks-20+noise-10
    in_grain  in_grain  63.3% | hairline   2.4% | open   0.0% | none  34.4%
    hairline  in_grain   0.4% | hairline  67.8% | open   1.8% | none  30.1%
    open      in_grain   0.0% | hairline   1.0% | open  87.9% | none  11.1%
    none      in_grain  14.3% | hairline  50.5% | open  35.3% | none   0.0%
  coarsen-32
    in_grain  in_grain  77.9% | hairline   0.5% | open   0.0% | none  21.5%
    hairline  in_grain   3.9% | hairline  68.4% | open   0.8% | none  27.0%
    open      in_grain   1.4% | hairline  10.0% | open  79.0% | none   9.6%
    none      in_grain  29.1% | hairline  59.0% | open  11.9% | none   0.0%
  coarsen-45
    in_grain  in_grain  65.1% | hairline   0.2% | open   0.0% | none  34.7%
    hairline  in_grain   5.3% | hairline  41.0% | open   1.4% | none  52.3%
    open      in_grain   2.1% | hairline   4.5% | open  82.1% | none  11.3%
    none      in_grain  32.8% | hairline  37.3% | open  29.8% | none   0.0%
  coarsen-64
    in_grain  in_grain  40.6% | hairline   0.2% | open   0.5% | none  58.8%
    hairline  in_grain   4.1% | hairline   9.3% | open   2.9% | none  83.7%
    open      in_grain   2.3% | hairline   0.9% | open  74.9% | none  21.8%
    none      in_grain  32.4% | hairline  19.0% | open  48.6% | none   0.0%
  coarsen-90
    in_grain  in_grain  19.8% | hairline   0.1% | open   1.0% | none  79.1%
    hairline  in_grain   2.0% | hairline   2.8% | open   2.7% | none  92.4%
    open      in_grain   2.5% | hairline   0.7% | open  57.4% | none  39.3%
    none      in_grain  12.0% | hairline  13.5% | open  74.5% | none   0.0%
  coarsen-128
    in_grain  in_grain   6.1% | hairline   0.1% | open   0.8% | none  93.0%
    hairline  in_grain   0.9% | hairline   1.4% | open   1.6% | none  96.0%
    open      in_grain   0.7% | hairline   2.3% | open  34.6% | none  62.4%
    none      in_grain   2.8% | hairline   3.1% | open  94.1% | none   0.0%
  coarsen-180
    in_grain  in_grain   1.4% | hairline   0.0% | open   0.9% | none  97.7%
    hairline  in_grain   0.2% | hairline   0.3% | open   1.0% | none  98.5%
    open      in_grain   1.4% | hairline   1.5% | open  13.4% | none  83.8%
    none      in_grain   2.9% | hairline   5.4% | open  91.6% | none   0.0%

cycled
  blur-0.5
    in_grain  in_grain  79.9% | hairline   0.7% | open   0.3% | none  19.1%
    hairline  in_grain   0.2% | hairline  81.9% | open   2.8% | none  15.1%
    open      in_grain   0.0% | hairline   1.0% | open  93.6% | none   5.4%
    none      in_grain  10.9% | hairline  19.8% | open  69.3% | none   0.0%
  blur-1
    in_grain  in_grain  44.3% | hairline   1.3% | open   0.8% | none  53.6%
    hairline  in_grain   0.2% | hairline  48.1% | open   8.4% | none  43.2%
    open      in_grain   0.0% | hairline   0.4% | open  85.3% | none  14.2%
    none      in_grain   8.9% | hairline   6.6% | open  84.5% | none   0.0%
  blur-2
    in_grain  in_grain   5.2% | hairline   1.0% | open   0.1% | none  93.8%
    hairline  in_grain   0.0% | hairline   2.4% | open   0.0% | none  97.6%
    open      in_grain   0.0% | hairline   1.3% | open   2.8% | none  96.0%
    none      in_grain  16.5% | hairline  47.8% | open  35.7% | none   0.0%
  noise-5
    in_grain  in_grain  93.4% | hairline   0.8% | open   0.6% | none   5.2%
    hairline  in_grain   0.1% | hairline  91.7% | open   3.3% | none   4.9%
    open      in_grain   0.1% | hairline   0.8% | open  96.2% | none   2.8%
    none      in_grain  30.0% | hairline  22.7% | open  47.3% | none   0.0%
  noise-10
    in_grain  in_grain  83.7% | hairline   1.7% | open   0.8% | none  13.9%
    hairline  in_grain   0.1% | hairline  91.2% | open   0.6% | none   8.0%
    open      in_grain   0.1% | hairline   7.1% | open  85.8% | none   7.0%
    none      in_grain  26.2% | hairline  37.8% | open  36.1% | none   0.0%
  noise-20
    in_grain  in_grain  57.8% | hairline   5.4% | open   0.1% | none  36.8%
    hairline  in_grain   0.1% | hairline  85.9% | open   0.0% | none  14.0%
    open      in_grain   0.0% | hairline  25.2% | open  51.8% | none  23.0%
    none      in_grain  14.8% | hairline  75.8% | open   9.4% | none   0.0%
  low-contrast-0.25
    in_grain  in_grain  84.4% | hairline   0.3% | open   0.0% | none  15.3%
    hairline  in_grain   0.2% | hairline  92.2% | open   0.2% | none   7.4%
    open      in_grain   0.1% | hairline   3.4% | open  86.8% | none   9.7%
    none      in_grain  32.1% | hairline  41.0% | open  26.9% | none   0.0%
  low-contrast-0.5
    in_grain  in_grain   6.7% | hairline   2.0% | open   0.2% | none  91.2%
    hairline  in_grain   0.7% | hairline  14.1% | open   0.0% | none  85.2%
    open      in_grain   0.7% | hairline   5.0% | open  13.3% | none  81.0%
    none      in_grain  22.2% | hairline  77.1% | open   0.7% | none   0.0%
  low-contrast-0.75
    in_grain  in_grain   0.0% | hairline   0.0% | open   0.0% | none 100.0%
    hairline  in_grain   0.0% | hairline   0.0% | open   0.0% | none 100.0%
    open      in_grain   0.0% | hairline   0.0% | open   0.0% | none 100.0%
    none      in_grain    n/a | hairline    n/a | open    n/a | none    n/a
  streaks-10
    in_grain  in_grain  98.0% | hairline   0.1% | open   0.0% | none   1.9%
    hairline  in_grain   0.0% | hairline  96.7% | open   1.6% | none   1.8%
    open      in_grain   0.0% | hairline   0.4% | open  96.7% | none   2.9%
    none      in_grain  40.0% | hairline  26.8% | open  33.2% | none   0.0%
  streaks-20
    in_grain  in_grain  96.0% | hairline   0.4% | open   0.0% | none   3.5%
    hairline  in_grain   0.0% | hairline  94.2% | open   2.2% | none   3.6%
    open      in_grain   0.0% | hairline   0.3% | open  94.4% | none   5.2%
    none      in_grain  42.0% | hairline  26.5% | open  31.6% | none   0.0%
  streaks-40
    in_grain  in_grain  92.8% | hairline   0.5% | open   0.1% | none   6.6%
    hairline  in_grain   0.1% | hairline  89.0% | open   3.7% | none   7.2%
    open      in_grain   0.1% | hairline   0.3% | open  91.1% | none   8.5%
    none      in_grain  43.4% | hairline  25.2% | open  31.4% | none   0.0%
  stripes-5
    in_grain  in_grain  96.8% | hairline   0.1% | open   0.0% | none   3.1%
    hairline  in_grain   0.0% | hairline  95.8% | open   1.1% | none   3.0%
    open      in_grain   0.0% | hairline   0.6% | open  96.1% | none   3.3%
    none      in_grain  33.7% | hairline  28.8% | open  37.5% | none   0.0%
  stripes-10
    in_grain  in_grain  94.2% | hairline   0.2% | open   0.0% | none   5.5%
    hairline  in_grain   0.1% | hairline  92.3% | open   1.2% | none   6.3%
    open      in_grain   0.1% | hairline   0.8% | open  93.0% | none   6.2%
    none      in_grain  35.4% | hairline  29.4% | open  35.2% | none   0.0%
  stripes-20
    in_grain  in_grain  89.1% | hairline   0.5% | open   0.1% | none  10.4%
    hairline  in_grain   0.8% | hairline  84.6% | open   1.7% | none  12.9%
    open      in_grain   0.2% | hairline   1.2% | open  86.8% | none  11.8%
    none      in_grain  39.4% | hairline  28.7% | open  31.9% | none   0.0%
  coarsen-45+noise-10
    in_grain  in_grain  36.1% | hairline   3.0% | open   0.6% | none  60.3%
    hairline  in_grain   0.0% | hairline  63.1% | open   1.0% | none  35.8%
    open      in_grain   0.0% | hairline   4.8% | open  74.1% | none  21.1%
    none      in_grain   6.0% | hairline  34.2% | open  59.8% | none   0.0%
  coarsen-45+blur-1
    in_grain  in_grain   2.0% | hairline   0.5% | open   0.0% | none  97.5%
    hairline  in_grain   0.0% | hairline   0.5% | open   0.0% | none  99.5%
    open      in_grain   0.0% | hairline   0.5% | open   0.3% | none  99.2%
    none      in_grain  27.3% | hairline  70.8% | open   1.9% | none   0.0%
  streaks-20+noise-10
    in_grain  in_grain  85.4% | hairline   2.0% | open   0.6% | none  12.0%
    hairline  in_grain   0.2% | hairline  90.3% | open   1.5% | none   8.0%
    open      in_grain   0.1% | hairline   5.2% | open  87.2% | none   7.6%
    none      in_grain  28.9% | hairline  36.8% | open  34.4% | none   0.0%
  coarsen-32
    in_grain  in_grain  56.0% | hairline   1.1% | open   0.8% | none  42.1%
    hairline  in_grain   0.2% | hairline  62.6% | open   5.6% | none  31.5%
    open      in_grain   0.1% | hairline   0.7% | open  88.2% | none  11.0%
    none      in_grain   8.6% | hairline  11.4% | open  80.1% | none   0.0%
  coarsen-45
    in_grain  in_grain  41.8% | hairline   1.1% | open   0.7% | none  56.4%
    hairline  in_grain   0.2% | hairline  46.9% | open   7.2% | none  45.8%
    open      in_grain   0.1% | hairline   0.6% | open  82.0% | none  17.3%
    none      in_grain  10.2% | hairline   8.2% | open  81.6% | none   0.0%
  coarsen-64
    in_grain  in_grain  25.7% | hairline   0.7% | open   0.3% | none  73.3%
    hairline  in_grain   0.0% | hairline  25.7% | open   3.1% | none  71.2%
    open      in_grain   0.0% | hairline   1.2% | open  52.0% | none  46.8%
    none      in_grain  20.8% | hairline  10.5% | open  68.7% | none   0.0%
  coarsen-90
    in_grain  in_grain   6.3% | hairline   0.6% | open   0.0% | none  93.1%
    hairline  in_grain   0.1% | hairline   2.8% | open   0.0% | none  97.2%
    open      in_grain   0.0% | hairline   1.4% | open   2.1% | none  96.6%
    none      in_grain  42.0% | hairline  56.2% | open   1.7% | none   0.0%
  coarsen-128
    in_grain  in_grain   0.4% | hairline   0.2% | open   0.0% | none  99.4%
    hairline  in_grain   0.0% | hairline   0.2% | open   0.0% | none  99.8%
    open      in_grain   0.0% | hairline   0.2% | open   0.0% | none  99.8%
    none      in_grain  23.8% | hairline  76.2% | open   0.0% | none   0.0%
  coarsen-180
    in_grain  in_grain   0.0% | hairline   0.0% | open   0.0% | none 100.0%
    hairline  in_grain   0.0% | hairline   0.0% | open   0.0% | none 100.0%
    open      in_grain   0.0% | hairline   0.0% | open   0.0% | none 100.0%
    none      in_grain  37.1% | hairline  62.9% | open   0.0% | none   0.0%

In-grain: the largest move into another type is to hairline, 4.1% of the pixels marked in-grain at full sharpness, under `noise-20`.
Hairline: the largest move into another type is to in-grain, 12.1% of the pixels marked hairline at full sharpness, under `low-contrast-0.5`.
Open: the largest move into another type is to hairline, 22.8% of the pixels marked open at full sharpness, under `noise-20`.
<!-- end table -->

**One dark/bright split for each section.** The split (`checks.solid_and_thin`, the bright solid and the narrow dark places in it) is made once, on the section's whole
picture, as `checks.depth` and `checks.evenness` make it elsewhere in the project, and each tile's own box is cut out of it. The features are found and sorted on that picture,
over the tiles that do not overlap: a feature that crosses the edge between two such tiles is sorted by its whole shape, counted once, and put in the band of its whole size;
a tile that is solid from edge to edge gets the section's threshold, not one of its own. A feature that reaches a part of the section no such tile covers, or the edge of the
picture, is sorted by the part inside it. The split counts the 4 pixels along the picture's own edge as wide dark, so a feature within 4 pixels of that edge touches the solid's edge there once more than the rule's words say; only the left edge of the part read lies in the coating. A tile's masks of each kind and band (`look_alikes.tile_kinds`) are cut from the same sorting, which `read-transitions` uses, so the
marks of the model are counted on the same features and in the same bands. If the whole picture of a section could not be held in memory at once, the piece would have stopped
there and not chosen another split.

**Choices of the project** (proposed, the project's own choice; none is a ruling):

- *Rows from the model's own marks.* The rows of the table of moves are the model's marks at full sharpness, so the table says what the condition changes and says nothing
  about the labels. The alternative is rows from the published labels (initial and cycled only), which mixes the model's error at full sharpness into every cell. **Only the
  first is built;** the second, with the labels beside, is not.
- *The rule for look-alikes.* The one above (edge touched in two or more places, none, or one; 3 pixels from a labelled crack). The alternative is to count the unlabelled thin
  dark features as one group.
- *Size bands, not a smallest size.* Four bands of a feature's size (under 5; 5 to 19; 20 to 99; 100 and more) beside the total, so that a reader can set specks aside without a
  second recorded run and without a size chosen after the result. One smallest size would be the other way, and nothing in the code or the labels suggests one.
- *A feature that runs past the part read.* It is sorted by the part inside the tiles that do not overlap. The alternative is to sort it by its whole shape on the whole picture and count it if any of it lies inside.
- *Widths from the labels.* The headline width of a crack in the limits as pixels across a crack is the labels' (see above). The alternative is the gap from summed darkness, which needs a recorded run of `appearance.traces`.

**What the rule does not do.** The look-alikes are **sorted by a rule, not checked by a person**: nobody has looked at a feature and said what it is. The rule has no smallest
size, so a sliver a pixel wide at the corner of a wide dark region, or in a notch of a particle's edge, is counted as a dead end; the bands show how many are small, and the
total is still the figure. The threshold between dark and bright is found once on the whole picture of each section, and a feature cut by the edge of a tile that was read is
sorted by its whole shape (see above); one that runs into a part nobody read is sorted by the part inside it. A pore and a grain pulled out in polishing are not told
apart. The tests draw pictures (bright solid on a dark ground, with a dark line between two touching discs, a dot inside a disc, a cut from the edge) and read no real image,
label or model.

## Accepting or returning an image

`uv run errorbudget accept <image> [--nm-per-px X] [--limits <file>]` accepts or returns one incoming image, with every reason, from properties measured on the image
alone: no label and no model is read. It prints each measurement beside its limit and the verdict; its exit code is 0 for accepted, 2 for returned and 1 for an error, and it
writes nothing unless `--record` is given (then `accept-<name>.json`, through the results-file writer). `uv run errorbudget accept-baseline initial cycled` measures the
non-overlapping tiles of the named sections (images only) and writes `accept-baseline.json` through the writer; it refuses the stored section, which sets no limit
([`analysis-plan.md`](analysis-plan.md), section 2). **The limits are simulated** (see "Limits for imaging"), and so is everything below that rests on them: the properties were shown
to recover the dials of `degrade.py` on built images, and **no figure from a real image is given on this page**. `accept-baseline` was run once on the initial and the cycled section on 20 December 2026; `accept --record` has not been run on a real section.

**What is measured** (`src/errorbudget/accept.py`; each estimator has a version, recorded with every measurement).

| Property | What it is | How it is measured |
| --- | --- | --- |
| Pixel size (nm) | the size of one pixel | the `--nm-per-px` given, else the file's TIFF `XResolution` and `YResolution` with the `ResolutionUnit` (inch or centimetre), or, for a file written by ImageJ, the same resolution with the `unit` its description holds; none if the file says nothing; unequal sizes along the two axes are refused and both are named |
| Sharpness (pixels) | the standard deviation of the Gaussian blur at the edges between bright solid and dark pore | solid and pore are split as `checks.solid_and_thin` splits them (Otsu on the image smoothed by 1 pixel); at the strongest edges (the step in grey 6 pixels either side, one point kept for each block of 8 pixels, the 200 strongest used) a profile is read across the boundary along the gradient and an error function is fitted to it; the median width is the sharpness, with the number of edges used |
| Noise (grey levels) | the standard deviation of independent noise | the residual after a Gaussian smoothing of 1 pixel, divided by what that smoothing leaves of white noise, read as 1.4826 times the median absolute deviation (Hampel, 1974), only in the flattest 40% of the pixels and only where no pixel within 4 pixels is at 0 or 255 |
| Contrast (grey levels), and contrast to noise | the median grey of solid less the median grey of pore; that over the noise | the same split as sharpness |
| Grey levels used, share at 0, share at 255 | how much of the range the image uses and how much of it is cut off | the rule of `checks.grey_levels` (a level counts when it holds more than 1 in 100,000 of the pixels), shared with it and not copied |
| Stripes (grey levels) | the standard deviation across columns of a column pattern that is the same down each whole column | each column is read only inside solid and inside pore (kept clear of the edges, and only where no pixel within 4 pixels is at 0 or 255), each class set against its own mean over all columns, a class being read only if 90% of the columns have rows of it; the profile is smoothed over 4 columns, and the variance of what the smoothing took off is subtracted, so that noise does not read as stripes |
| Streaks (grey levels) | the strength of a trail along each row after a step | **not measured by the check** (`STREAKS_MEASURED` is False; see "Streaks are left out" below). The estimator is still in `accept.py`, unused by `measure`, the verdict and the baseline |

**Each property recovers its dial** (tolerances fixed before any real image was measured: blur 10%, noise 10%, contrast 0.03 of its share, stripes 15%; the streak tolerance of 25% was not held, see "Streaks are left out"). On built
images of 512 by 512 pixels (bright discs of grey 180 on a ground of 60, blur 1 pixel, noise 4 grey levels, rounded to 8 bits; four seeds; `tests/test_accept.py` holds one of them), the largest
error found on the way to each dial was:

| Dial | Strengths | What is read | Largest error found | Tolerance |
| --- | --- | --- | --- | --- |
| blur by s | 0.5, 1, 2 pixels | sharpness against the root of (blur squared plus s squared) | 1.3% | 10% |
| noise by sigma | 5, 10, 20 | noise against the root of (own noise squared plus sigma squared), on an image with no pixel at 0 or 255 | 0.5% | 10% |
| low contrast by c | 0.25, 0.5, 0.75 | contrast after over contrast before, against 1 - c | 0.007 | 0.03 |
| stripes by a | 5, 10, 20 | stripes against a | 3.1% | 15% |
| none | | blur, noise, contrast against their known values; stripes | 2.0%, 0.7%, 0.008 (share) (on blurrier, denser discs up to 0.05 low: an Otsu class holds edge pixels); 0.03 grey levels | 10%, 10%, 0.03; under 1 |

**A harder set, added after the first check** (`tests/test_accept.py`; the same built discs, no tolerance changed). With about 29% of the pixels at exactly 0, as the published images
have (the pore set below 0 before the noise; 512 pixels, four seeds, and 1,024 pixels, two seeds), stripes are read only where no pixel within 4 pixels is at 0 or 255 and only in a class that
has rows in 90% of the columns (before, the cut-off pore was read, and stripes read up to 23% low); the largest error is now 0.9% at 512 pixels and 0.3% at 1,024 pixels, and with no dial stripes
read under 1.

**Streaks are left out.** The check does not measure streaks: `measure` reports "streaks: not measured", `errorbudget accept` prints that with the reason, the verdict lists streaks apart as
not checked, never gives a streak reason and never counts them as within their limit, and the streak entry of the limits file is never among the limits checked (the entry stays in the
file: it is what a microscopist is asked for). The reason is that the estimator did not hold its tolerance on built images other than those it was made on. On the built discs of this page
(grey 180 on 60, blur 1, radius 14 to 40) it read a streak of 10, 20 and 40 within 4.4%, and on the images with many pixels at 0 within 3.0%, and it was revised once (a fit that leaves out the
pixels it cannot explain) for denser, blurrier discs. A second set of built images then showed what the revision did not hold: discs of radius 6 to 20 at blur 2 read up to 5.9 grey levels with
no streak added (under 2 was required) and a streak of 10 read up to 58% high (384 pixels; at 512 pixels, 5 of 10 seeds read 2 or more, up to 3.1); at blur 2 on 384 pixels, seeds 10 and
15 of the revision's own test read 2.6 and 2.4 with no streak added; with the contrast lowered to 40 and to 30 grey levels a streak of 10 read 28% and 50% high; ellipses of grey 190 on 55
at blur 1.8 read up to 3.3 with no streak added. Every figure is from built images. **An image with strong streaks can therefore pass the check on streaks**; it can be returned for another
reason instead (a streak of 60 raised the noise reading past its limit on a built tile). The estimator's tests are kept, under names that say on which built images they hold.

Each property moves only with its own dial where the tests can afford to show it (`CROSS` in `tests/test_accept.py`): noise 20 moves sharpness by 3% and stripes by 0.1 grey level; blur 2
leaves the noise of a noise-free image where it was; stripes 20 leaves noise where it was. **Not met, and not tested as met:**
stripes 20 moves sharpness by 13% and contrast by 4%, and streaks 40 moves noise by 16% and stripes by 1.2 grey levels; a limit on one of these properties is read with that in mind.
Blur 2 on an image that has its own noise lowers the noise read by nearly all of it, because the dial blurs the noise too.

**The verdict** (`accept.verdict`). An image is accepted when every property that has a limit is within it; otherwise it is returned, with one reason (a sentence naming the property,
the measured value, the limit and the kind of fault it comes from) for each broken limit. No pixel size given is a reason to return. A property that has a limit and that the image
cannot give (no edge found, no flat area, no run long enough) is a reason to return, named as such, never a pass. A property with no limit (the limits file has no entry, or the
estimator is left out, as streaks are) is listed apart as "not checked" and is never counted as within its limit. A limits file that is there and gives a dial limit, with no
`accept-baseline.json` beside it to turn that limit into one on what is measured, stops `accept` before any verdict, with exit code 1 and the sentence "limits.json is here but accept-baseline.json
is not: the limits cannot be turned into limits on what is measured; run accept-baseline first"; a baseline that holds no published value for a property whose limit needs it (for blur, "accept-baseline.json gives no published sharpness (blur of the edges): the limit on blur cannot be applied") ends the same way, with exit code 1; no limits file at all returns the image ("No limit could be checked"). When the stripes read 10 grey
levels or more and the sharpness or the contrast limit is broken, the reason adds that the stripes also move that reading (by up to 13% at 20 grey levels of stripes).

**Choices of the project** (proposed, the project's own choice; none is a ruling).

- *Limits on what is measured.* A limit in a dial's units becomes a limit on the measured property by measuring the published images themselves (`accept-baseline`, the median of a section's
  tiles): for blur, the root of (the published sharpness squared plus the blur limit squared); for noise, likewise; for contrast, the published contrast times (1 - the contrast limit);
  for stripes, the limit itself; for pixel size, the limit itself in nanometres. The alternative is to state limits only as "no worse than the published images plus the dial",
  which needs the same baseline. Where the limits file says "below" (even the weakest strength read failed), the dial limit is taken as 0 (nothing weaker was read), so the limit is the
  published value itself. An image exactly as good as the published ones is then on the edge of that limit: about half of the least noisy published section's own tiles, and more of the other's, would be returned on it. For pixel
  size it is the finest published one; where it says "at least" the limit is the strongest strength read, never a number past it; where it has no entry
  there is no limit.
- *Which published section.* The least faulty of the initial and cycled sections (lowest blur and noise, highest contrast, finest pixel): the limit asked for is already the stricter of the
  two sections, and a limit that a better published image could not meet would accept what no published image supports. The alternative is the mean of the two. The stored section sets
  nothing here, as nowhere else.
- *Grey levels and the share at 0.* They are tied to no reading of cracks, so they return an image only when it is worse than every published section on that property: fewer levels used
  than the fewest, more at 0 than the most, taken from `data-checks.json` for the initial and cycled sections and never typed. The share at 255 is not in `data-checks.json`; its limit
  is the largest mean share of the two sections in the baseline. The alternative is to report them and never return on them.
- *Nothing to check against.* An image for which no property had a limit at all is returned ("No limit could be checked"), so that an absent limits file never accepts.
- *Where the pixel size is read.* The `spacing` an ImageJ description holds is the distance between the slices of a stack, not the size of a pixel, and is not read; the size is the
  resolution tag with the `unit`.

**What this does not show.** That any limit is right for a real microscope. That an estimator that recovers a dial on built discs does the same on a real micrograph: correlated noise
(as a microscope's often is) is read low by the noise estimator, an edge that is not a step between two flat levels is read by the same fit, and a change of brightness across the image (a ramp of 60 grey levels from one side to the other reads as about 17 grey levels of stripes, and the same ramp down the rows makes real stripes read low: stripes of 20 read as 14 to 16, because the split into solid and pore then moves with the stripes) is what the stripes estimator cannot tell from the fault. No real image was measured beyond one run of `accept` without `--record` and with the limits file absent,
from which only the list of properties and whether each could be measured was kept.

## What the first piece can show

`uv run errorbudget coarsen initial` (or `cycled`, `stored`) measures the published labels against
themselves. It shows how much of what is counted, how long and how large the labelled cracks survive as
pixels grow, per crack class. No model, no graphics card and no held-out section tuning is involved.

It cannot show whether a model still finds cracks in a coarser image, and it does not score Prediction 2.
That is the model reading above, which reads coarsened images with a segmentation model.

## How it is checked

`tests/test_degrade.py` has the known answers: block means, the two worked examples above, the shape rule,
strips of known size, and the units of the measurements on a built tile. With the data present it also
checks that every ratio at full sharpness is exactly 1 and that averaging a real tile keeps its mean grey
level. `tests/test_coarse_reading.py` checks the scoring on small built tables (a type that passes by exactly two
grid steps and one that misses by one, area never failing, length failing at 32 nm, a ratio exactly on 0.75
and on 1.25, a ratio that leaves the band and returns, a zero total, two of three and one of three), and the
reading with a stand-in model: the enlarged image has the tile's shape and no value outside the coarse range,
factor 1 hands over the original array, totals in nanometres match a hand calculation, and each section is read
only by its own model file. No trained weights are used in the tests. `tests/test_record.py` checks the results
file. `tests/test_tables.py` checks the table command on built files with hand-made tables, that the total over the initial and cycled sections
is a ratio of sums, and, where the results files are present, that each table on this page is the command's output byte for byte and that the sentences about
the tables that give a figure are true of the files. `tests/test_limits.py` checks the limits and the request on built readings (see "Limits for imaging"), and, where the results files are present, that [`imaging-request.md`](imaging-request.md) is the command's output byte for byte. `tests/test_across.py` checks the limits as pixels across a crack (a width is area over length of the sums, "more than" and "at most" for the two limits that are bounds, the stored section's labels never asked for, and, where the results files are present, the table on this page and the figures its sentence gives); `tests/test_transitions.py` the table of moves on built tiles and a threshold reader; `tests/test_look_alikes.py` the sorting rule on pictures drawn there. `tests/test_found_under.py` checks "Real and drawn cracks under the same conditions" on built tiles with a stand-in reader: strips of known width read at full sharpness and coarsened, the picture handed to the reader against that of `read_conditions`, the shares at full sharpness against the arithmetic of `detect.run`, the pooling, the limits, the stored section refused, the rule of the share, and the two tables against hand-made ones. See [`checks.md`](checks.md).
