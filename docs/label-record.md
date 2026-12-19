# Label record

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
- **Half a pixel is half a pixel.** The picture is worked on a grid four times finer and the
  result is the share of each pixel covered. Area is the sum of the shares. Length and count are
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
- **How exact the shift is.** On built cracks and discs the area after a shift is within 1% of the
  ideal for a straight crack along a pixel row, within 2.7% at any angle, and within 1% for a disc of
  radius 10 pixels; a disc of radius 5 pixels is within 4.5%. Anything thinner than about a pixel
  is moved by a plainer rule.

## Version 1 against version 2

| | Version 1, matches the public data | Version 2, used here |
|---|---|---|
| Capacity of the stored cell | 74%, given as a C/3 value | 74% at C/15 and 4% at C/3 |
| Capacity of the cycled cell | 86%, given as a C/3 value | 86% at C/15 and 86% at C/3 |
| Model | DINOv3 encoder with a DeepLabV3+ decoder | Adds adapters, a full-resolution path and a UPerNet decoder |
| Evaluation | On all 482 label records | On 120 tiles from columns no model was trained on |
| Grain-boundary classes | Early and late | Same names, defined by a visual rule: hairline or open gap |
| Cycling of the cycled cell | 100 cycles | Number of cycles not given |
