# Label record

Note (20 December 2026): lengths on this page use the earlier length measurement, which loses the length of some diagonal cracks; on these labels a corrected length is 1.001 times as large in total (`results/length-check.json`).

Who made each label, in what order, and what they had already seen. Every reference used in
this project is listed before any score is taken against it, because a score only measures
agreement with the labels it is taken against.

Source: the dataset paper, Tegetmeyer-Kleine and others, arXiv 2608.27162, version 2
(14 December 2026), its supplement, and the README published with the data. The public
data belong to version 1 (27 August 2026). Where the two versions differ, version 2 is
used and the difference is listed at the end.

## Order of events

1. **Hand labels.** 79 tiles of the top coating of the cycled section were labelled by hand.
   No model had been trained on these images yet. The tiles were chosen from the cycled section
   because it holds the most cracks.
2. **First model.** A model was trained on 63 of those tiles and checked on the other 16. The
   16 overlap the 63 by up to half a tile, so no clean score of this model exists.
3. **Corrected drafts.** The model drew cracks on the tiles that had no labels, in all three
   sections, and a person corrected each drawing.
4. **The hand labels were revised in the same loop.** All 403 final labels are therefore corrected
   labels, the 79 included. The authors report that the hand-drawn and the corrected version of
   those 79 tiles agree with a Dice score of only 0.373.
5. **Expert set.** Separately, 48 crops of 512 px, 16 from each section and half from the bottom
   coating, were labelled by one person following a written protocol.

## Each reference

| Reference | Who | Had they seen a model's output? | Knew the section? | Where | In the public data? |
|---|---|---|---|---|---|
| First hand labels, 79 tiles | Not named; "by hand" | No | Yes, all from one section | Cycled, top coating | Yes, `manual/` |
| Corrected drafts, 403 tiles | "An expert" | Yes, each starts from a model's drawing | Not stated | All three, top coating only | Yes, `assisted/` |
| Expert set, 48 crops | One annotator | Not from the same loop | Could tell: the labelling tool showed a number that differs by section | All three, both coatings | No |

## What follows from this

- **The corrected drafts are not truth.** A model scored against them is partly scored
  against an earlier model. The authors say the same of their own test scores.
- **The 79 pairs are not two readers.** They are one label and its later revision. The
  difference shows how far correction moved the labels. It does not show how far two
  independent experts would disagree, and nothing in the public data does.
- **No measure of disagreement between people exists for these images.** The expert set has one
  annotator.
- **A measure of how well the hand labels repeat does exist.** Neighbouring hand-labelled tiles share
  half their pixels and were labelled separately, so 123 areas were drawn twice. The two drawings
  agree with a Dice score of 0.51 ([data.md](data.md)). Whether one person drew both is not stated.
- **Classes were assigned differently in the two sets.** The corrected drafts follow a general
  impression of shape and width. The expert set follows a written rule: a hairline has touching
  faces, an open crack shows a gap between two matching faces.
- **Voids inside particles are a known confusion.** In the expert set about half of the void
  pixels are called hairline cracks by every model, and the corrected drafts do the same for
  47.9% of them.
- **Some faint cracks are missing from the corrected drafts,** which the authors state. A
  crack-free area of the labels is therefore not proof of a crack-free area of the image.
- **The class masks overlap.** One pixel can carry two classes in the public masks. The authors
  resolve this at prediction time, not in the labels.

## What the data show beyond the paper

Measured by `errorbudget check`; the numbers are in [data.md](data.md).

## Where the edge of a label is drawn

A crack label is about four pixels wide, so a label edge drawn half a pixel too far out on each
side adds a quarter to its area, and one pixel too far adds a half. `src/errorbudget/edges.py`
puts a number on this, the edge line: the area, the length and the count of each crack class when
every label edge is moved by half a pixel and by one pixel, outwards and inwards, each as a ratio
to the label as drawn.

- **Measured on the labels alone.** The edge line moves the edges of a label and measures what
  changes. It looks at no image, no model and no second reader, so it says how sensitive the
  numbers are to the edge, not where the edge truly lies. It has been tested on built pictures
  only; its run on the labels of real sections is a separate, recorded step.
- **Half a pixel is half a pixel.** The edge of the label is found to a fraction of a pixel and
  moved by the shift, and the result is the share of each pixel covered, found at 16 points in
  the pixel. Area is the sum of the shares. Length and count are
  measured on the pixels at least half covered, with the same functions as every other
  measurement here.
- **Each class on its own.** A shift never joins two classes. The masks of the public labels can
  overlap, and each class is shifted without looking at the others.
- **Cracks that come to touch are counted as the cut picture counts them.** Pixels that touch,
  side by side or at a corner, are one crack, so cracks whose moved edges meet become one, and the
  count falls. A pixel covered half from each side counts as covered: two cracks with two empty
  pixel rows between them become one under +0.5 and two cracks with three empty rows stay two under
  +1 (one empty row is left). Nothing keeps touching cracks apart.
- **A crack the shift removes is counted as removed.** A crack of the label as drawn that has no
  pixel at least half covered after the shift is reported in `removed`; a crack 2 pixels wide
  goes under -1. A shift inwards can also split a crack at a thin neck, so the count can rise.
- **The border of the picture is not an edge.** A label that runs off the picture is taken to
  continue, so it is not shortened there.
- **What a shift does to a part thinner than the shift.** One rule is applied in every place of
  a crack, whatever its width there. A part moved inwards by 1 pixel loses 1 pixel on each side,
  so a part 2 pixels wide or less is removed by -1, and a part 1 pixel wide or less by -0.5; the
  rest of the crack stays. Where the part is a whole crack, it is reported in `removed`. A part
  moved outwards is never lost: a tail one pixel wide on a wide crack stays a tail, 2 pixels
  wide after +0.5 and 3 after +1, and a crack 1.2 pixels wide at a slope keeps its length (within
  5%) and its count of 1. These are measurements of the label, not errors of the method.
- **How exact the shift is.** The shapes were drawn from exact geometry (a strip or a disc,
  cut into pixels at half coverage, `tests/test_edges.py`) and moved by -1, -0.5, +0.5 and +1.
  The table gives the largest error of the area after the shift, over those four shifts, strips at
  0, 10, 20, 30 and 45 degrees, at 3 sub-pixel positions (strips) and 4 (discs). "Shift alone" is
  against the width the label itself has (its area, plus or minus the shift on both sides).
  "Against the drawn width" adds what cutting the drawing into pixels lost: the pixels of a strip are up to
  6% too wide or 12% too narrow (a 4 pixel strip at 45 degrees), and no shift can recover that;
  at other sub-pixel positions a 2 px strip's own raster differs from its drawn width by up to
  29%, which is the picture's doing, not the shift's.

  | Width | Shift alone | Against the drawn width |
  | --- | --- | --- |
  | strip 2 px | 7% | 56% |
  | strip 3 px | 4% | 17% |
  | strip 4 px | 2% | 23% |
  | strip 6 px | 1% | 10% |
  | disc, radius 3 px | 9.5%, low | 25% |
  | disc, radius 5 px | 2.6%, low | 10% |
  | disc, radius 10 px | 1%, low | 2.5% |
  | disc, radius 20 px | 0.3%, low | 1% |

  A strip errs either way; under -1 a 3 px strip is about 1% low on average. A small round label
  always comes out slightly too small, whichever way it is moved (its outline is smoothed, which rounds it). A corner is cut a little too: a rectangle 6 by 12 pixels moved
  outwards is about 2% under the area with rounded corners that an exact shift gives.

## Blocks of a section, not tiles

How much a count, a length or an area depends on which part of a section was imaged is asked of
separate blocks of the section's labels, not of tiles. `src/errorbudget/blocks.py` builds the
picture and measures it; this page says what it means. It holds no figure of any real section:
the layout for each real section is not fixed in that piece of code (the layout of the final run is fixed in
[`analysis-plan.md`](analysis-plan.md), section 8), and the tests of it
(`tests/test_blocks.py`) use built pictures.

- **What a block is.** A rectangle of the section's own pixels, of one stated width (about 46
  micrometres is 2,048 pixels), laid side by side between two stated rows, starting at the left
  edge of the labelled area. A block is kept only if at least a stated share of its pixels is
  labelled, and the number of blocks kept is stated every time a spread over blocks is given.
  The columns left over at the right, too few for another block, are reported and not used.
- **Why tiles are not used as samples.** The labelled tiles are 1,024 pixels square and 512
  apart, so each pixel lies under up to four of them and neighbouring tiles share half their
  pixels. Tile by tile, one crack is counted in several tiles and the tiles are alike
  because they share pixels, which is not variation between areas of the section. Blocks share
  no pixel. That does not make them independent of one another: neighbouring parts of one section
  are alike, so a spread over blocks says how much a number moves between parts of the labelled
  area, and does not say how the number would move between sections.
- **One picture of the labels.** The labelled tiles are put together in the section's own pixel
  grid. Where two or more tiles cover a pixel, the label of the tile that comes first in the
  section's order is used, and the picture says how many pixels were covered more than once and on
  how many of those the labels differ. A pixel that no tile covers is "not labelled", kept in its
  own picture: it is not "no crack", and a block's share of labelled pixels is reported so that it
  is not taken for one. The same picture can be made from what a model marks on each tile, with the
  same rule.
- **A crack on a block edge.** A crack is a group of crack pixels that touch (side by side or at a
  corner), as `measure.py` counts. It is counted once, in the block that holds the larger part of
  its pixels; if two blocks hold equal parts, in the left one (the smaller column), then the
  upper. Its area is split exactly by pixels. Its length is the sum of the direction-weighted
  steps of its centre line, which is found on the whole picture so that it does not depend on
  where the blocks are cut; each step between two centre-line pixels belongs to the block that
  holds its upper end (its left end if it runs along a row). So the counts of blocks that tile the
  picture add up to the count of the whole, their areas add up exactly, and their lengths to
  that of the whole up to the rounding of the sum. A crack with no pixel in any block belongs to
  no block, so blocks that do not tile the picture add up to less than the whole. A crack partly
  outside every block is counted in the block holding the larger part of its pixels that lie in blocks;
  only its area and centre-line steps inside blocks are added.
- **What this does not settle.** Which width, rows and share suit each section, and how many
  blocks are enough for a spread to mean anything. The layout takes all three as
  arguments with no default.

## Version 1 against version 2

| | Version 1, matches the public data | Version 2, used here |
|---|---|---|
| Capacity of the stored cell | 74%, given as a C/3 value | 74% at C/15 and 4% at C/3 |
| Capacity of the cycled cell | 86%, given as a C/3 value | 86% at C/15 and 86% at C/3 |
| Model | DINOv3 encoder with a DeepLabV3+ decoder | Adds adapters, a full-resolution path and a UPerNet decoder |
| Evaluation | On all 482 label records | On 120 tiles from columns no model was trained on |
| Grain-boundary classes | Early and late | Same names, defined by a visual rule: hairline or open gap |
| Cycling of the cycled cell | 100 cycles | Number of cycles not given |
