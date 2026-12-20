# Analysis plan: every rule of the final run, fixed before it

This page holds the rules by which the final run is scored and reported. The scoring rules of sections 2 to
6 were decided by the repository's owner on 20 December 2026, except the points marked "the project's own
choice", which were fixed the same day without his ruling. The reporting choices of sections 7, 8 and 10 were
fixed by the project on the same day. All of it is written here before any of the final run exists. Nothing of
the final run is scored before this page is merged and the merge commit is tagged `analysis-plan`. The
sections and points are numbered so that each can be checked off against the decision.

Where this page names a command that does not exist yet, it says so in the words "to be added before the
final run; it must do exactly this". Commands that do exist are named as they are spelled in the package
(`errorbudget <command> --help` lists their options).

## 1. What this page is

Every rule by which the final run is scored and reported, fixed on 20 December 2026, before any of it was
run. A rule here is changed only by a dated note on this page that says what changed and why, never
silently. What had already been seen when each rule was fixed is listed in section 9.

## 2. Fixed for everything

- **Sections.** Initial, cycled and stored. The stored section is the one held back; its published labels
  are read for its error budget, for Prediction 3 and for the corrected totals of section 7, and for nothing
  else new. Nothing is tuned on it; limits for imaging come from the initial and cycled sections only.
- **What is claimed.** Results from the published labels are claimed only for the labelled part of the top
  coating, in the rows labelled in all three sections. Nothing is claimed about the bottom coating.
- **No new hand labels.** The blind labelling of about 60 crops that was planned was not done. The labelling
  tool, protocol and sampling plan are in the repository, tested by program and used for no result. The
  real-image results rest on the dataset's published labels (hand-drawn for some tiles, model drafts
  corrected by a person for the rest) and every corrected number says so.
- **Length.** The length measurement named `2026-12-18` (the default) is used for every reported number; the
  total under `2026-12-20` is shown beside each headline length.
- **The form of a corrected total.** The labelled crops alone, weighted back by their odds, the model
  deciding only where to look (`--k 0`). The form that starts from the model's total and corrects it
  (`--k 1`, prediction-powered inference, the form the project first named) is computed and shown beside
  every scored number.
- **Models.** Each section is read by models trained without it: seed 0 for every scored number, seeds 1 and
  2 for the spread between seeds.

## 3. Prediction 1: on drawn cracks the corrected 95% range is honest and the uncorrected one is not

Pass mark (unchanged): the corrected range contains the truth in 92% to 98% of repeats at each of three crack
rarities; the uncorrected one in less than 80%. Range width is always shown beside it.

1. Populations: `errorbudget draw-map` on the initial and on the cycled section (never the stored one), each
   read by its seed-0 model.
2. Three rarities: `--share 0.0005`, `0.0025`, `0.01` of the area.
3. Each repeat draws 10 crops: `--cuts 0.7 0.9 --allocation neyman --crops 10`.
4. Corrected: `--k 0`. Uncorrected: the same estimate and range with the model's values standing in for the
   labels, as `errorbudget coverage` computes it.
5. Range method: chosen on six development populations only (`draw-map --seed 0`, two sections by three
   shares; `coverage --repeats 2000 --seed 0`), by this rule: among `t`, `log-t` and `rescaled-bootstrap`,
   those whose corrected range holds the truth in at least 93% of repeats on every one of the six; of those
   the smallest median width averaged over the six; if none, the one whose lowest share is highest; a tie
   goes to `t`. With `--k 0` only `log-t` reaches 93% on all six (lowest 96.0%), so **`log-t` scores**. The
   development files are `results/coverage-draw-map-*-seed0-*.json` (commit `ca50380`).
6. Scoring: fresh populations `draw-map --seed 1` and `--seed 2` (two sections by three shares by two
   seeds); `coverage --repeats 2000 --seed 1 --method log-t --k 0` on each. At each share the 8,000 repeats
   of both sections and both seeds are pooled. A repeat with no range counts as not holding the truth; an
   unbounded range counts as holding it and is reported apart. A share passes when the corrected share is
   within 92% to 98%, both ends included (the project's own choice), and the uncorrected one is below 80%. The prediction is met when all three shares pass.
   The pooling of the repeats over sections and seeds and the pass test of each share are done by
   `errorbudget prediction-1`, which reads the twelve recorded counts and writes `prediction-1.json`.
7. Shown beside, not scoring: each section alone; `--k 1`; the two other methods; 20 and 40 crops; the median
   width over the truth.
8. The count measures sampling error with exact labels (the truth of a drawn crop is its drawn area); the
   error of a person's labels is not in it.

## 4. Prediction 2: scored

Scored once on 19 December 2026 (`results/coarsen-read.json`): not met, 0 of 3 crack types. That score
stands. The same reading with the length `2026-12-20` and the reading with models retrained at coarser pixels
are shown beside it and do not score.

## 5. Prediction 3: choosing crops where the model sees cracks beats choosing at random

Pass mark (unchanged): narrower range with the same number of labels in at least 2 of 3 sections, for large
cracks.

1. For each of the three sections: the crops of `crops.frame(section, 256)` inside the top coating that lie
   wholly within rows 320 to 1,536 (the rows of section 8; in every section these are the crop rows that
   start at 320, 576, 832 and 1,088) and that the published labels cover completely (a labelled tile holds
   the crop whole). The limit to these rows is the project's own choice, made so that this section stays
   inside what section 2 claims. A crop's label is the published area of open cracks in it ("large
   cracks" is the open class); its model value is the area the section's seed-0 model marks as open.
2. Guided choice: groups and shares by the rule of `errorbudget plan`, applied to the crops of point 1: cut on
   each crop's share marked as any crack by that model, at the smallest such share above zero and at the 0.7
   and 0.9 quantiles of the shares above zero among the crops of point 1 (`plan.cuts_of` on those crops), the
   unmarked crops a group of their own; Neyman shares from the spread of that same marked share in each group
   of those crops (`plan.share_out`), at least 2 crops a group; 10 crops in the initial section, 11 in the
   cycled, 10 in the stored (the numbers the sampling plan gave these top coatings). That the cut points are
   taken over the crops of point 1, and not over all of a section's crops as the sampling plan of 19 December
   took them, is the project's own choice.
3. Random choice: the same number of crops from the same crops with equal odds, without replacement.
4. The same estimate (`--k 0`) and range method (`log-t`) for both; only the way of choosing differs.
5. 2,000 repeats, seed 1. In each section "narrower" means that the median width of the 95% range is smaller
   for the guided choice. A repeat that gives no range, or a range with no upper end, counts as the widest; equal medians are not narrower. (That a range with no upper end counts as the widest, and that equal medians are not narrower, is the project's own choice.)
6. Met when the guided choice is narrower in at least 2 of the 3 sections.
7. Shown beside, not scoring: how often each range holds the published total over the same crops (a narrower
   range that holds it less often is said so in the same sentence); the other crack classes; 20 and 40 crops;
   and, as the project's own additions, all classes together and `--k 1`.

The repeated draws of this section, on the crops of the published labels, and the comparison of the two ways
of choosing are made by `errorbudget label-draws <section> --crops N --k 0 --method log-t --repeats 2000
--seed 1`, one run for each section; Prediction 3 is scored from those three files by `errorbudget
section-verdicts`. Both are written and tested on built populations and have been run on no real label
except the counts-only listing of `label-draws --layout-only`.

## 6. Prediction 4: whether one added resistance explains the stored cell depends on how it was charged

Pass mark (unchanged): without a voltage hold, some single value lands within 5 points of both 74% and 4%;
with a hold, none does.

1. One ohmic resistance in series with the whole cell, the same in charge and discharge and at both rates: 49
   values from 0.01 to 3 ohm in equal ratio steps. "Some single value" is one of these 49.
2. Two ways of charging, both run and both scored with equal weight: (i) each discharge follows a charge at
   that discharge's own current; (ii) both discharges follow the same charge at C/3. In both: a hold, when
   there is one, ends at C/20; one hour of rest; limits 2.5 and 4.2 V; 25 degrees C.
3. Percentages are of the same cell under the same steps with no added resistance.
4. "Lands": 69% to 79% at C/15 and 0% to 9% at C/3, both ends included, compared unrounded (the project's own choice), for the same resistance. A run with no result does not
   land.
5. Twenty cells: the coating thickness of both electrodes scaled together so that the cathode's loading runs
   from 2.5 to 5.0 mAh per square centimetre in equal steps, the electrode area set so that each cell is
   3.4 Ah. These "ordinary" loadings are this project's assumption; the paper gives none.
   A cell's loading is taken as its nominal capacity divided by its electrode area (the parameter set's
   electrode width times its electrode height). Both coating thicknesses are multiplied by the wanted loading
   over the set's own, and the electrode width is then set so that the nominal capacity is 3.4 Ah. Every cell
   is therefore 3.4 Ah by that definition, and C/15 and C/3 are 3.4 A divided by 15 and by 3 for every cell.
   This definition is the project's own choice.
6. Under one way of charging the prediction holds when, for at least 15 of the 20 cells, some resistance lands
   without a hold and none lands with one.
   **The prediction is met only if it holds under both ways of charging.**
   If it holds under one and not the other it is not met, and the report says: "the answer depends on the
   charge current as well as on the hold, and the paper gives neither". The counts under each way are shown
   either way.
7. Said in the report whatever the score: the band around 4% reaches down to 0%, so a cell that delivers
   nothing at C/3 "lands"; and a resistance between 0.5 and 1 ohm is 8 to 17 times the 60 milliohm the maker
   gives as an upper limit of the impedance at 1 kHz, a different measure from a steady resistance.

The scoring of this section and the loadings of the cell model are built: `cell.loadings`, `cell.resistances`,
`cell.lands`, `cell.holds_for_cell` and `cell.score` do exactly this, and `errorbudget cell-score` runs every
combination and writes the table and its score (see [`failed-cell.md`](failed-cell.md)). Nothing is scored yet.

## 7. Corrected totals and verdicts on the real sections

1. For each section, crack class and for all classes together: the crops, groups, shares and numbers of crops
   of section 5, the estimate `--k 0`, the range `log-t`. Reported: from one draw (the first of the 2,000 repeats of seed 1), the corrected
   total with its 95% range, as a user with that many labelled crops would have got it; and over 2,000
   repeats (seed 1) how often the range holds the published total over the same crops and its median width
   over that total. The same with 20 and 40 crops, and with `--k 1`, shown beside.
2. Every corrected number is followed by: "corrected towards the dataset's published labels, not towards the
   truth".
3. Verdicts: for each pair of sections and each class, the ratio of the two corrected totals, each divided by the area of its section's crops of section 5, point 1 (the crops drawn from, not the crops labelled), with its range (`verdict.ratio_range`), read against tolerances of 10%, 20%, 30% and 50%
   (`verdict.across`), with the two tolerances at which the verdict flips (`verdict.flips`). "Cannot tell" is
   a result. A pair of sections is compared as two sections, never as two kinds of cell.
4. The cost table (`verdict.cost_table`) is shown with example costs, each marked as an assumption.
5. How many crops would settle it: the same repeated draws at 10, 20, 40 and 80 crops (10 meaning the numbers of section 5: 10, 11 and 10), with, at each, the share of the 2,000 repeats that gives each of the three answers at each tolerance.

The repeated draws of this section, on the published labels, are made by `errorbudget label-draws <section>
--k 0 --method log-t --repeats 2000 --seed 1` (and with `--k 1`, beside); the verdicts and the cost table by
`errorbudget section-verdicts`, with example costs given on its command line; the tables by `errorbudget
label-tables`. They are written and tested on built populations and have been run on no real label
except the counts-only listing of `label-draws --layout-only`.

## 8. The error budget

1. One budget per section, for count, length and area of each crack class:
   `errorbudget budget <section> --width 2048 --top 320 --bottom 1536 --share 0.9 --seeds 0 1 2`
   (blocks 2,048 pixels wide, about 46 micrometres; rows 320 to 1,536 are the rows of the top coating
   labelled in all three sections; a block is kept when at least 0.9 of its pixels are labelled). This layout
   was fixed on 20 December before any block figure of a real section had been computed.
2. Lines: area imaged; the model against the labels (seed 0); between seeds; label edges moved by −1, −0.5,
   +0.5 and +1 pixel; one step coarser pixels. The label-edge line is over each section's whole labelled
   picture, not only the kept blocks.
3. Random lines are combined by the root of the sum of squares; a bias is listed with its sign and never
   added in.
4. "Person against person" is filled from the dataset itself: the 123 places where the same pixels were
   hand-labelled twice in the dataset's first hand labels, before they were corrected
   ([`data.md`](data.md)), named as the dataset's own repeat; the dataset does not say whether a second
   person drew the second label. "A new reader against the published labels", settings, and section to
   section and cell to cell stay "not measured", each with its reason.
5. A first run of the budget was made on 20 December (`results/budget-initial.json`,
   `budget-cycled.json`, `budget-stored.json`). It showed that the label-edge line's length and count mix the
   shift with a re-drawing of the label. That line is corrected (compared with the same re-drawing at zero
   shift, the re-drawing's own effect shown as a line) and the budgets are run again under new file names;
   the first files are kept and named in the report. The correction of the label-edge line is to be added
   before the final run; it must do exactly this.

## 9. What had been seen when these rules were fixed

- **Prediction 1.** The rule of section 3 was written at 03:55 on 20 December, before any population of drawn
  cracks existed. The development figures (read at 04:29) forecast "not met" under either form of the
  estimate, because the uncorrected range is wide enough at the two rarer shares to hold the truth more often
  than 80%. The form `--k 0` was chosen afterwards, with those figures known: with `--k 1`, 10 crops and the method the rule of section 3, point 5, picks for that form (`t`), the corrected range held the truth in 86.0% of repeats at the rarest share of the cycled section.
- **Prediction 3.** The sampling plan's table of 19 December (`results/plan.json`) holds, with the model's own
  marks standing in for labels, the predicted spread under guided and under random choice (0.11 to 0.12
  against 0.30 to 0.38 for all cracks; 0.22 to 0.84 against 0.63 to 1.40 for open cracks), and the guided
  design's expected error on the published labels for all classes in the initial and cycled sections (0.24
  and 0.37). The design was chosen by that table, so on the model's own marks the guided choice wins by
  construction. What section 5 scores (open cracks, published labels, guided against random) had not been
  computed.
- **Prediction 4.** The charging (i) is the cell model's default as committed at 02:22 on 20 December. At
  02:40, before any rule existed, three figures under it were seen: with no hold, 0.5 ohm gives 83.9% and
  21.9% and 1 ohm gives 70.7% and 0%; with a hold, 1 ohm gives 77.0% and 30.9%. They point to "met" under
  (i). The rule therefore requires the same result under the second charging (ii), which had not been run. A
  finer table of 20 resistances under (i) also exists and was computed before the rule.
- **The error budget.** The first run of 20 December was read before the label-edge line was corrected; the
  correction changes what the line is compared with, not the shifts, the layout or any other line.

## 10. Order of the final run

Each step is run once, recorded with its commit, from a clean commit of `main` at or after the tag
`analysis-plan`. The populations and counts of section 3 need only code that is already on `main`; they are
run first, straight after the tag, and the pooling and pass test of section 3, point 6, are computed
afterwards from those recorded counts. Each later step (section 5, section 7, the simulations of section 6,
the budgets of section 8) runs once its code is merged and checked. Predictions are scored once.

## Notes after the tag

20 December 2026, before any draw on the published labels was made: where two labelled tiles hold the same crop, the first tile in the dataset's order is read, for the crop's label and for the published total a range is compared with alike. The example costs of the cost table are 20 for a wrong accept, 5 for a wrong reject and 1 for more imaging, in units of one more day of imaging. Neither enters a score. For Prediction 1, the counts were made on populations of one coating each, as the development counts were.

19 December 2026, Prediction 2: its one score is `results/coarsen-read.json`, recorded by the step `coarsen-read-all` (run record `results/runs/coarsen-read-all.run.json`).

20 December 2026, Prediction 1: its one score is `results/prediction-1.json`, recorded by the step `p1-score` (run record `results/runs/p1-score.run.json`).

20 December 2026, Prediction 3: its one score is `results/section-verdicts-k0-log-t-initial-cycled-stored.json`, recorded by the step `p3-verdicts-k0` (run record `results/runs/p3-verdicts-k0.run.json`); the file made with `k` 1 beside it, recorded by the step `p3-verdicts-k1`, does not score.

20 December 2026, Prediction 4: its one score is `results/cell-score.json`, recorded by the step `p4-cell-score` (run record `results/runs/p4-cell-score.run.json`).
