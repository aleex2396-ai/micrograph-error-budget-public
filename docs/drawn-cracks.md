# Drawn cracks

Real images come without the true crack length. A crack drawn into a real image comes with it. This page
says how they are drawn and whether they are a fair stand-in. **They are not indistinguishable from
real cracks, and by the limit set beforehand they fail.** What they may still be used for is at the end.

## How a crack is drawn

1. **Place.** At least 8 pixels from every label and every dark spot, because the labels miss cracks.
2. **Path.** In-grain cracks run nearly straight. Hairline and open cracks follow visible grain
   boundaries. Both run from one dark spot to another, as most real ones do; half of the in-grain ones stop inside the grain.
   Cracks can also be given a set length, mean width and number of branches.
3. **Width.** Taken along a real crack of the same kind, and scaled if a set width is wanted.
4. **Paint.** At eight times the pixel grid, then blurred and darkened to match the section.

The geometry is exact and tested: area within 1.5%, branches, lengths, and no contact with anything dark
where none is meant.

**Matching the look uncovered three things about the images.**

- Blur: most of the darkness of a very thin crack falls within about 0.8 pixel of its centre (one standard deviation), the rest
  in a wider halo.
- Contrast was stretched before publication. Only about a quarter of the 256 grey levels are in use,
  and the darkest parts are cut off at pure black ([data.md](data.md)). True black lies below 0 by a quarter to a half of the particle
  brightness. That figure is loosely known, because blur and black level can trade places in the fit.
- **Labels of hairline cracks are wider than the gap.** Summed darkness gives a typical gap of 1.3 to 1.8
  pixels (30 to 40 nm). The labels are about 4 pixels wide. This rests on the fitted blur and black level.
  On drawn cracks of known width the fitted look reads widths back to within a fifth of the true width, the bound the test
  `test_widths_read_with_a_fitted_look_are_within_a_fifth` in `tests/test_place.py` enforces, so it is an estimate. It is the reason crack area is a weaker number than crack length here.

## Can they be told from real ones?

An image classifier sees windows with a real or a drawn crack and says which, in parts of the section it
never saw. 0.5 is guessing and 1.0 is always right. The limits were fixed and committed before the first
run: below 0.7 use freely; 0.7 to 0.9 only with a matching detection rate; **above 0.9 unfair**.

| Section | Run | Unblurred crack (must be spotted) | Real path, painted elsewhere, ends hidden | New path, full view |
|---|---|---|---|---|
| Stored (see the note below) | 19 Dec 2026, recorded at f2a8c13 | 1.00 | 0.88 (0.84 to 0.92) | **0.94 (0.91 to 0.96)** |
| | 18 Dec 2026, unrecorded | 1.00 | 0.90 (0.86 to 0.93) | 0.93 (0.91 to 0.96) |
| Initial, used for tuning | 19 Dec 2026, recorded at f2a8c13 | 1.00 | 0.87 (0.85 to 0.90) | **0.92 (0.90 to 0.94)** |
| | 18 Dec 2026, unrecorded | 1.00 | 0.88 (0.85 to 0.90) | 0.92 (0.90 to 0.94) |
| Cycled, used for tuning | 19 Dec 2026, recorded at f2a8c13 | 1.00 | 0.99 (0.98 to 0.99) | **1.00 (0.99 to 1.00)** |
| | 18 Dec 2026, unrecorded | 1.00 | 0.99 (0.98 to 0.99) | 0.99 (0.99 to 1.00) |

Each section is shown twice. The row of 19 Dec 2026 is the recorded one and the one cited below; the row of 18 Dec
2026 is kept beside it, unchanged, and no longer cited. All figures are rounded to two decimals, with the range the
file gives in brackets. The unblurred crack scores 0.998 or more in every row. The 1.00 for the new path in the cycled
section on 19 Dec is 0.995 before rounding.

The verdict is read in the last column, and the recorded figure is above 0.9 in all three sections (stored 0.94,
initial 0.92, cycled 1.00), so by the limit they fail. Two recorded figures in the middle column are at or below 0.9:
stored 0.88 and initial 0.87. Neither is a pass. The middle column does not carry the verdict; its figures of 0.88 and
0.87 sit at the limit, their ranges reaching 0.92 and 0.90, and the stored one moved between the two runs: 0.90 on
18 Dec (0.8996 before rounding, so not above 0.9) and 0.88 on 19 Dec.

The figures moved between the two runs in every section. To three decimals, in the initial section the middle column
went from 0.876 on 18 Dec to 0.874 on 19 Dec, and the last column from 0.925 to 0.923. In the stored section the
middle column went from 0.900 to 0.882 and the last from 0.933 to 0.939. In the cycled section the middle column went
from 0.986 to 0.987, and the last was 0.995 on both days. The cause of these moves is not established.

The blur and black level of the drawn cracks are fitted to the labelled cracks of the section being tested, the stored
one included. What was not done on the stored section is improving the drawing method by looking at it: that was done
on the initial and cycled sections only. Since 19 Dec 2026 the three recorded rows are tied to a commit: the stored
one by `results/runs/realism-stored.run.json` and the initial and cycled ones by
`results/runs/realism-initial-cycled.run.json`. Each record says status finished, exit code 0, commit f2a8c13, a clean
tree, and gives the command, the start, the end and a hash of the output file. The 18 Dec figures themselves still
trace to no commit: their files were written on 18 Dec 2026, before the drawing code was committed in its present
form, so that statement rests on the working notes.

To the eye the painting is close. The classifier still finds it, most easily in the cycled section, which
has the least noise. Some of this is paint. Some is place: a real grain-boundary crack usually separates
two grains of different brightness, and a drawn one often does not.

**The path to this version.** The first version scored 0.99 in the initial section, with cracks floating free of pores and painted
in grey levels the image does not have. The test itself was also corrected twice: the first selection rule left 28 cracks,
and the first windows gave the answer away because drawn cracks sat exactly in their middle. Every change was made on the initial and cycled
sections. The limits were never moved. After the stored section had been scored, a fault was fixed that had
skipped the matching step for the initial section, and that section alone was scored again.

**Limits of the test.** It covers single, unbranched cracks of at least 26 pixels, with clear surroundings
at their middle. Branched drawn cracks are tested for geometry only.

## Does a segmentation model treat them alike?

Three models were used, one for each section. Each is the seed-0 model trained on the other two sections, so every
section is read by a model that never saw it (`results/models/<section>-seed0.pt`, each trained at commit f2a8c13).
Each was run on its section, on real cracks and on drawn ones with the same widths. The tables give the share of each
crack's middle that it marked, in whole points, with the error as the file gives it. A gap is the difference between
two figures shown in the same row.

**Stored section, 19 Dec 2026, recorded at f2a8c13** (`results/detect-stored.json`)

| Gap width | Cracks | Real | Real path, painted elsewhere | New path | Same places, nothing drawn |
|---|---|---|---|---|---|
| Below 1.5 px | 73 | 83% ± 4 | 83% ± 4 | 72% ± 5 | 0 to 1% |
| 1.5 to 2.5 px | 69 | 83% ± 5 | 97% ± 2 | 94% ± 3 | 1% |
| 2.5 to 4 px | 16 | 81% ± 10 | 100% | 88% ± 8 | 0 to 4% |
| All, with 4 wider ones | 162 | 83% ± 3 | 90% ± 2 | 83% ± 3 | 0 to 1% |

**Stored section, 18 Dec 2026, unrecorded**

| Gap width | Cracks | Real | Real path, painted elsewhere | New path | Same places, nothing drawn |
|---|---|---|---|---|---|
| Below 1.5 px | 73 | 86% ± 4 | 82% ± 4 | 73% ± 5 | 0 to 1% |
| 1.5 to 2.5 px | 69 | 89% ± 4 | 100% | 93% ± 3 | 0 to 1% |
| 2.5 to 4 px | 16 | 79% ± 10 | 100% | 93% ± 6 | 0 to 5% |
| All, with 4 wider ones | 162 | 86% ± 3 | 92% ± 2 | 84% ± 3 | 0 to 1% |

**Initial section, 19 Dec 2026, recorded at f2a8c13** (`results/detect-initial.json`)

| Gap width | Cracks | Real | Real path, painted elsewhere | New path | Same places, nothing drawn |
|---|---|---|---|---|---|
| Below 1.5 px | 152 | 74% ± 3 | 65% ± 4 | 53% ± 4 | 0% |
| 1.5 to 2.5 px | 101 | 92% ± 3 | 98% ± 1 | 85% ± 3 | 0 to 1% |
| 2.5 to 4 px | 47 | 72% ± 6 | 96% ± 3 | 72% ± 6 | 0 to 2% |
| 4 px or wider | 24 | 71% ± 9 | 86% ± 7 | 64% ± 9 | 1% |
| All | 324 | 79% ± 2 | 81% ± 2 | 67% ± 2 | 0 to 1% |

**Cycled section, 19 Dec 2026, recorded at f2a8c13** (`results/detect-cycled.json`)

| Gap width | Cracks | Real | Real path, painted elsewhere | New path | Same places, nothing drawn |
|---|---|---|---|---|---|
| Below 1.5 px | 116 | 81% ± 3 | 83% ± 3 | 57% ± 4 | 0 to 1% |
| 1.5 to 2.5 px | 179 | 81% ± 3 | 100% ± 0 | 85% ± 3 | 0% |
| 2.5 to 4 px | 140 | 78% ± 3 | 99% ± 1 | 84% ± 3 | 0 to 1% |
| 4 px or wider | 53 | 81% ± 5 | 91% ± 4 | 79% ± 5 | 0% |
| All | 488 | 80% ± 2 | 95% ± 1 | 77% ± 2 | 0 to 1% |

The 18 Dec table exists for the stored section only. Its figures were read by an earlier stored-section model, trained
with the same encoder, number of steps, batch, crop size and seed and written on 18 Dec 2026. The 19 Dec figures were
read by the model trained on 19 Dec. The records of the three detection runs and of the three models are in
`results/runs/` (`detect-<section>-seed0.run.json`, `train-<section>-seed0.run.json`); each says status finished, exit
code 0, commit f2a8c13 and a clean tree. Between the two stored tables the figures moved by up to 6 points (real
cracks of 1.5 to 2.5 px, 89% to 83%). The cause is not established. A 0% in the last column means under half a point.

The recorded tables do not show one pattern across the sections.

- **The control.** Where nothing was drawn the model marks at most 4% of the places in any recorded table, so it is
  not marking the background.
- **Overall, real against new path.** The gap is 0 points in the stored section (83% and 83%), 3 in the cycled
  section (80% and 77%) and 12 in the initial section (79% and 67%). The initial section's gap is the largest, and
  the rates by width below show that even where the overall rates are close, the rates by width differ.
- **Thin cracks.** Below 1.5 px, new-path cracks are found less often than real ones in all three sections: by 11
  points in the stored section (83% and 72%), 21 in the initial (74% and 53%) and 24 in the cycled (81% and 57%).
- **1.5 px and wider, new path.** The direction depends on the section. In the stored section new-path cracks are
  found more often than real ones (by 11 and 7 points in the 1.5 to 2.5 and 2.5 to 4 px groups). In the cycled section
  they are found more often by 4 and 6 points in those groups and less often by 2 points at 4 px or wider. In the
  initial section they are found less often by 7 points at 1.5 to 2.5 px, as often at 2.5 to 4 px (72% and 72%) and
  less often by 7 points at 4 px or wider. So new-path cracks are harder than real ones when very thin in all
  three sections, but easier at 1.5 to 4 px in the stored and cycled sections only.
- **1.5 px and wider, real path painted elsewhere.** In every group of 1.5 px and wider that is shown, in all three
  sections, it is found more often than the real crack it was copied from, by 6 to 24 points (stored 14 and 19, initial 6, 24 and 15,
  cycled 19, 21 and 10). Below 1.5 px it is found about as often (stored 83% and 83%, cycled 83% and 81%) or less
  often (initial, 65% and 74%).

The real cracks are all labelled ones, so they lean towards the easy side. One model for each section, one seed (0).

## Drawing to a set share of the area

`errorbudget draw-map <section> --share <fraction> --seed <n>` draws cracks into a section until their area is a set
share of the area of its frame, and keeps for every crop of the frame the truth and what a model marks. It scores
nothing and chooses no share: `--share` has no default and is a fraction (0.01 is 1%). The three shares Prediction 1
uses are fixed elsewhere, before any run on a real section.

- **Frame.** The 256 px crops that `crops.frame` lays on the section and that lie wholly inside one of its separate
  labelled tiles (the tiles that do not overlap). The parts of a tile that no such crop covers stay empty.
- **What is drawn.** Each crack is one of the real labelled cracks of the section, sampled at random, as the detection
  test takes them (except that the detection test also requires the real crack to stand clear of others, which is not
  required here): its kind, the length along its centre line and the widths along it. It is painted with the look
  fitted to the section as in the sections above. It is placed by the same rules as the cracks of the tests above,
  with one difference: it keeps its centre line 8 pixels clear of every label and dark spot, which the cracks of the
  "new path" columns do not, since those end at dark spots. A crack is also kept only if it is clear of every crack
  drawn before it, if its edges are at least 2 pixels from labels, dark spots and other cracks, and if all of it lies
  inside crops of the frame. The classifier and detection figures above were not measured on cracks placed this way.
  Each drawn crack is unbranched.
- **How far it goes.** The asked area is the share times the area of all crops. Each tile, taken in an order set by
  the seed, is asked for its part of what is still missing, in proportion to its area among the tiles not yet drawn
  (itself included), so a tile that falls short is made good by the later ones. A tile stops when its part is reached, so the area reached can
  exceed the area asked by up to one crack; it also stops after 40 sampled cracks in a row that could not be placed.
  The result states the share asked, the share reached and, when the reached is below the asked, a shortfall with
  both numbers. The mix of kinds drawn, the number tried and placed of each kind, and the least distances to labels
  or dark spots and between cracks are written into the result; "measured up to 10 pixels" holds for the distance
  between drawn cracks only, which is given as 10 when every pair is farther apart, while the distance to labels and
  dark spots is measured in full.
- **Truth, crop by crop.** The drawn area inside each crop is the sum of the drawn share of its pixels, so it is cut
  exactly at the crop's edges; the drawn length is the length of the centre lines inside it, cut exactly at the same
  edges. Both are given in all and for each kind, in pixels. Over the crops they add up to the area and the length of
  the drawn cracks, which the result states both ways.
- **The model's reading, crop by crop.** The section's held-out model (`coarse_reading.load_reader`) reads each tile
  before the drawing and after it, as three classes marked where the probability exceeds 0.5. For every crop the
  result keeps the number of pixels marked in any class before, after, and the difference, which can be negative. A
  tile that got no crack is read once. The reading is not corrected for how the truth is counted: a pixel is marked
  whole or not at all, while the truth counts the drawn part of it.

The stored section is kept aside: the command refuses it with a message and writes nothing, and there is no option to override this, until the project's owner has said so. The result is written through `record.recorded` to `results/draw-map-<section>-<share>-seed<n>.json`. The same
section, share and seed give the same result. On 19 Dec 2026 the command had been tested on built images and on one
real tile each of the initial and cycled sections, with stand-in readers (`tests/test_rarity.py`), and had not been
run on any section with a trained model.

## What they may be used for

- **Yes:** proving that a correction method or an error range does its arithmetic right, where what matters is
  that the truth is known and the model makes mistakes.
- **Yes, for relative statements,** such as how a detection rate falls as pixels get coarser, shown beside the same
  curve for real labelled cracks.
- **No:** as the only evidence for how many real cracks of a given width a model finds. The gaps above, up
  to 24 points below 1.5 px, 19 at 1.5 to 2.5 px, 24 at 2.5 to 4 px and 15 at 4 px or wider (the initial and cycled
  sections; the stored one has 4 cracks that wide, too few to read a gap), have to be quoted with any such number.
