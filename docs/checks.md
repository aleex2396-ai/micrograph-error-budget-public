# How the work is checked

What shows that a change is right, and the numbers the project has fixed in advance.

## The one command

```bash
uv run ruff check . && uv run pytest -q
```

Run from the top folder. Exit 0 means lint passed and no test failed; any other exit is not a pass.
The last line of the output counts the tests (`N passed in Xs`, or `N passed, M skipped in Xs`), and a short list above it gives the reason for each skipped test.
Tests that read the images are skipped until the data are downloaded, so a run that reports any skipped test has not checked the data.
The automatic run on GitHub does not download the images or install torch: its data tests and the classifier test are skipped, and that run does not check the data.
How long the command takes depends on the machine and on whether the graphics card is busy.

## What each check proves

| Check | Proves | Does not prove |
| --- | --- | --- |
| `ruff check .` | The code meets the lint rules in `pyproject.toml`. | That it is right. |
| Tests with known answers (`test_cracks`, `test_measure`, `test_implant`, `test_place`) | Measuring and drawing code gives the known answer on built cases. | That real images behave like the built cases. |
| Tests with known answers (`test_degrade`, `test_record`) | Coarsening gives the known answer on built blocks and strips, measurements are in nanometres, and the results file holds every field and a hash that follows the result. With the data present: ratios at full sharpness are exactly 1 and a real tile keeps its mean grey level. | That a coarsened image is what a coarser microscope would give. |
| Tests with known answers (`test_crops`) | The frame holds the squares that fit; a score on a cut goes to the upper group; a draw takes the asked number without repeats, and the average of the weighted estimates is the true total of a built population, also with a group of zeros; windows are shifted and chosen as stated; exported files hold only the picture, numbered out of frame order, and the key maps every name back; labels weighted by hand give the hand-counted area and length. With the data present: a real frame has the predicted number of crops and an exported crop equals the same cut of the section. | That the model's marks are good, that a picture cannot be told from its brightness and noise, or anything about the `map` command, which needs the graphics card. |
| Reading hand labels (`test_crops`, files in `tests/imagej_fixture`) | A label is the crop painted over in pure red, green or blue (one channel at 200 or more, the other two at 60 or less); every other pixel must be the crop's own grey within 2. An unpainted copy reads as no crack, not as missing. A smoothed edge, an off colour (a dark green over a black crop pixel included, which only the equal-channels rule catches) and a label painted on a different crop are each refused with the file, the count and the first place; a wrong size, a label of another picture type and a crop saved as an RGB picture are each refused with the file and the size or type. Labels written by ImageJ itself through `tools/label-crops.ijm` read back with hand-counted strokes. | That the macro behaves on screen: keys, painting with the mouse and the window have not been run by a person. The suite never starts ImageJ; rebuilding the fixture (`make_fixture.py`) needs ImageJ 1.46r. |
| The blind-label plan (`test_plan`) | On built populations: the variance formula equals the exact variance found by listing every possible sample; counts match hand calculations (Neyman, the minimum of 2, the group sizes) and add up to the number asked, for every section and coating; the total is divided equally between sections and by size between coatings; the rule picks the hand-worked answer by the worst section, with ties to fewer groups; the same inputs give the same plan; the simulation runs through the real `draw` and `estimate`, agrees with the formula within 10%, and the command fails when it does not; open-crack and plain-random errors and the published-label figures are reported and never change the choice; the stored section's published labels are never read; a plan written here is accepted by `pick`. Breaking the finite-population factor, the group-size cap, the worst-section rule, the tie rule or the published-label rule each fails a test. | That the rule suits the real maps: `plan` has not been run on them. That the stand-in (what the model marks) tracks the hand label. |
| Drawing to a set share (`test_rarity`) | With a reader that marks exactly the drawn mask, the difference in every crop equals the truth to within half a pixel for each pixel a crack only part covers; a 300 px crack across a crop edge gives 100 and 200 px of length and the area in the same proportion; crop areas and lengths add up to those of the drawn cracks; the share reached is within one crack of the share asked when there is room, and a shortfall is flagged and said when there is not; no drawn crack comes within the stated distance of a label or another crack, nor lies outside the crops; the same seed gives the same table and another seed another; the result is written through the results file under a name made of section, share and seed; a reader that marks nothing gives a difference of 0 everywhere while the truth is not 0; the stored section is refused. With the data present, the same is checked on a real tile of the initial and of the cycled section. Breaking the cut at the crop's edge fails three tests. | That a trained model reads drawn cracks as it reads real ones, that the drawn cracks look like real ones (see [`drawn-cracks.md`](drawn-cracks.md)), or how long a real section takes: the command has not been run with a model. |
| Correcting a crack total (`test_correct`) | On built populations and built label folders, never real labels: over 4,000 seeded draws the average of the estimates is the true total within 1% and the average of the estimated variances is the design's variance (`plan.strata_variance`) within 5%, for `k` = 0 and `k` = 1; dropping the finite-population factor fails it. A model equal to the labels gives the model total and the status "no spread among the labelled crops: the width is not known to be zero"; a model of zero gives the plain weighted estimate for any `k`; `k` = 0 equals `weighted_totals`; the estimate, variance, degrees of freedom and range match a hand calculation; a model that marks 70% of every label, `k` = 1, is within 1% of the truth in every one of 300 draws while the model alone is 30% low. A group with one labelled crop gives the total and "not enough labels", one with none gives no total, and the number of labels used is stated. A folder of painted labels runs from files to a recorded results file with every field, a section being its coatings added with variances added. | That the range holds the truth as often as it claims on a real section (`coverage` counts it on built populations only), that `t` is sensible for few or skewed labels (it can be below zero), that real labels or real maps behave like the built ones, or that a draw made over both coatings together is handled. |
| Ranges and how often they hold the truth (`test_ranges`, `test_coverage`, and the zero-spread and one-coating cases of `test_correct`) | On built populations, never real labels or maps: the estimate, the variance and the groups are identical under `t`, `log-t` and `rescaled-bootstrap`; `t` matches a hand calculation and `log-t` another, and `log-t` never reaches below zero where `t` does; the bootstrap's variance over many replicates is the group-by-group variance within 5%, it is seeded, and a group labelled whole adds nothing; the counter gives 0.95 for 19 ranges of 20 that hold the truth, with the binomial Monte Carlo error, counts a repeat with no range as not holding the truth and reports it apart, and scores a range of half the width of `t` below 80%; `t` holds the truth in 93% to 97% of 4,000 repeats of normal values, and for a model that marks 70% of every crop the uncorrected range holds it in under 5% of repeats and the corrected one (`k` = 1) in 93% to 97%; the groups and the crops in each come from the functions `errorbudget plan` uses; a spread of zero is reported as no range (not a width of zero) unless every crop is labelled; a key that holds some of the map's coatings gives no section total. Breaking the finite-population factor of the bootstrap, or counting no range as holding the truth, each fails a test. | That any method holds the truth as often as it claims on real sections (this scores nothing; Prediction 1 is scored later, with the method fixed beforehand in the analysis plan), that one method is better than another, or anything about a real map or label folder: the commands have not been run on any. |
| `test_real_data` | The downloaded data match what was published: grid, labels, repeats, coverage. | Anything about a model's results. |
| A recorded run (training, detection, the final run) | What it printed, at that commit, as written to its results file. | Any other commit, or a run cut short. |

Every reported number comes from a results file that records the commit, the command, the start, the end, the exit code and a hash of the output.
A run cut short is recorded as cut, never as a result.

## The numbers this project must meet

These were written before the results they judge. A failed prediction is a result and is reported as one.

| Quality | Number | Measured by |
| --- | --- | --- |
| Prediction 1: the corrected range is honest | contains the truth in 92% to 98% of repeats at each of 3 crack rarities; uncorrected below 80% | not measured: a first correction is written (`errorbudget correct`); how often its range holds the truth is not measured yet |
| Prediction 2: crack length outlasts crack area as pixels coarsen | length within 25% at pixels at least 1.5 times coarser than area, for at least 2 of 3 crack types | not met: no crack type passes; two were needed. Scored on a model's reading of images made coarser by averaging, by the rule in [`image-quality.md`](image-quality.md), over the three sections, in one run (`errorbudget coarsen-read initial cycled stored`, commit `fa45171`, exit code 0, clean tree): `results/coarsen-read.json`, run record `results/runs/coarsen-read-all.run.json`; tables in [`image-quality.md`](image-quality.md#result-of-prediction-2) |
| Prediction 3: choosing crops where the model sees cracks helps | a narrower range with the same number of labels in at least 2 of 3 sections, for large cracks | not measured: scored in the final run |
| Prediction 4: the stored cell's result depends on how it was charged | without a voltage hold, some single added resistance lands within 5 points of both 74% and 4%; with a hold, none does | not measured: the cell simulation is not written yet |
| Drawn cracks pass for real | an image classifier tells them apart at 0.9 or below (0.93 measured: failed, so real labelled cracks carry the image-quality limits) | `uv run errorbudget realism stored`, see [`drawn-cracks.md`](drawn-cracks.md) |
| The front page is short | at most 250 words before the first figure | not measured: the final front page is not written yet |

## The deciding check for a change

Check out the change's exact commit, with the data present, and run the one command.
A pass is exit 0 and a summary line that reads `N passed in Xs`, with zero skipped: no test skipped for missing data.
For a change that produces numbers, each number must trace to a results file from that commit.

## What no command can prove

That a figure or the front page says what it claims. The author reads both before anything is published.

## Keeping the checks honest

- A mistake becomes a test, not a paragraph.
- A new check is broken once on purpose and seen to fail before it is trusted.
- One runner: a check is added to the one command, never to a second script.
