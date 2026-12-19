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

| Section | Unblurred crack (must be spotted) | Real path, painted elsewhere, ends hidden | New path, full view |
|---|---|---|---|
| Stored (see the note below) | 1.00 | 0.90 (0.86 to 0.93) | **0.93 (0.91 to 0.96)** |
| Initial, used for tuning | 1.00 | 0.88 (0.85 to 0.90) | **0.92 (0.90 to 0.94)** |
| Cycled, used for tuning | 1.00 | 0.99 (0.98 to 0.99) | **0.99 (0.99 to 1.00)** |

The blur and black level of the drawn cracks are fitted to the labelled cracks of the section being tested, the stored
one included. What was not done on the stored section is improving the drawing method by looking at it: that was done on the
initial and cycled sections only. No record ties the stored row to a commit: its file was written on
18 Dec 2026, before the drawing code was committed in its present form, so that statement rests on the working notes.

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

A model trained on the other two sections was run on the stored section, on real cracks and on drawn ones
with the same widths. The table gives the share of each crack's middle that it marked.

| Gap width | Cracks | Real | Real path, painted elsewhere | New path | Same places, nothing drawn |
|---|---|---|---|---|---|
| Below 1.5 px | 73 | 86% ± 4 | 82% ± 4 | 73% ± 5 | 0 to 1% |
| 1.5 to 2.5 px | 69 | 89% ± 4 | 100% | 93% ± 3 | 0 to 1% |
| 2.5 to 4 px | 16 | 79% ± 10 | 100% | 93% ± 6 | 0 to 5% |
| All, with 4 wider ones | 162 | 86% ± 3 | 92% ± 2 | 84% ± 3 | 0 to 1% |

Overall the rates agree within about 6 points. By width, the largest difference between real and drawn cracks in a
row is 13 points among the 73 cracks below 1.5 px (86% real, 73% for a new path), 11 points among the 69 of 1.5 to
2.5 px (89% real, 100% for the real path painted elsewhere), and 21 points among the 16 of 2.5 to 4 px (79% real,
100% for the real path painted elsewhere), a group whose own error is ± 10. Drawn cracks are somewhat harder than real ones when very thin and somewhat
easier when wider. The real cracks are all labelled ones, so they lean towards the easy side. One model and one section.

## What they may be used for

- **Yes:** proving that a correction method or an error range does its arithmetic right, where what matters is
  that the truth is known and the model makes mistakes.
- **Yes, for relative statements,** such as how a detection rate falls as pixels get coarser, shown beside the same
  curve for real labelled cracks.
- **No:** as the only evidence for how many real cracks of a given width a model finds. The gaps above, up
  to 13, 11 and 21 points in the three width groups, have to be quoted with any such number.
