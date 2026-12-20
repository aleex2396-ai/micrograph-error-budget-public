# Data

## Sources

| | Cathode cracks | Second electrode image |
|---|---|---|
| What | Three cathode cross-sections (fresh, cycled, stored at 45 °C), labelled tiles, score tables, a trained model | One NMC811 electrode cross-section before platinum filling, with a segmented version |
| Where | Figshare, [doi 10.6084/m9.figshare.32975921](https://doi.org/10.6084/m9.figshare.32975921) | Zenodo, [doi 10.5281/zenodo.17176861](https://doi.org/10.5281/zenodo.17176861) |
| Authors | Tegetmeyer-Kleine, Schmitt, Aquino, Rahe, Sauer and Li | Battery Imaging Library |
| Licence | CC BY 4.0, stated in the data's LICENSE and README; the Figshare licence field is empty | CC BY 4.0 |
| Size | 1.13 GB | 39 MB in three files |

`errorbudget fetch` downloads both, checks each file against the MD5 its repository publishes, and
unpacks them under `data/`, which is never committed. `errorbudget verify` repeats the check.

## Names used here

| Here | In the dataset | In the paper's current version |
|---|---|---|
| initial, cycled, stored | initial, cycled_aged, calendar_aged (`init`, `100`, `187`) | initial, cycled, calendar-aged |
| in-grain crack | intragranular, mask page 1 | TG, transgranular |
| hairline: a grain-boundary crack whose faces touch | intergranular_early, mask page 2 | GB early |
| open: a grain-boundary crack with a visible gap | intergranular_late, mask page 3 | GB late |

## What the checks found

All numbers come from `errorbudget check`, which takes a few minutes and needs no model. The facts the
project depends on are also tests (`tests/test_real_data.py`).

**The files are as described, with one exception.** 403 labelled tiles (162 initial, 160 cycled, 81
stored) and 79 hand-labelled ones. Each tile is a pixel-for-pixel cut of its panorama. The README says tile
names hold a row and a column. They hold a running number: 32 tiles to a row, one every 512
pixels. The mask pages are in the stated order: page totals match the published class totals on all 403 tiles.

**The labelled tiles were filled in order, not picked.** In every section the numbers run from 0
without a gap, from the top left corner along each row. Inside the labelled part there is no choice of
tile that could favour cracks. The labelled part is not the whole section:

| Section | Top coating labelled | Bottom coating labelled | Separate tiles, no shared pixel |
|---|---|---|---|
| Initial | 99% | 0.2% | 48 |
| Cycled | 99% | none | 48 |
| Stored | 53%, the outer part only | none | 25 |

This has three consequences.

- A random sample drawn inside the labelled part is a fair sample *of that part*. Sampling methods can be
  tested there against the full labels.
- Nothing can be said about the bottom coating from the published labels. New labels must be drawn at
  random from both coatings.
- **Sections may only be compared over the same depth.** Cracking changes with depth: in the cycled
  section labelled hairlines cover 0.82% of the solid in the outer part (down to row 1,536) and 0.37%
  below it. The stored section is fully labelled only in the outer part.

**The unlabelled part looks similar on the one test that needs no labels.** The share of bright solid
is 65% to 70% in every part of every section. Thin dark features, which include cracks and gaps
between touching particles, cover 2.8% to 3.5% of the solid. In the initial section they are more
common in the top coating (3.5%) than in the bottom one (2.8%). This is a crude check. It does not show
that cracking is equal.

**One area, labelled twice by hand.** Neighbouring tiles share half their pixels, and the 79 hand-labelled
tiles were labelled one by one. That gives 123 overlaps in which the same pixels were drawn twice.

| Agreement between two labels of the same pixels | First hand labels | Corrected labels, cycled | Corrected, initial | Corrected, stored |
|---|---|---|---|---|
| Identical overlaps | 0 of 123 | 10 of 283 | 32 of 286 | 17 of 127 |
| Dice, any crack | 0.51 | 0.81 | 0.86 | 0.87 |
| Dice, in-grain / hairline / open | 0.44 / 0.46 / 0.47 | 0.85 / 0.83 / 0.75 | 0.91 / 0.86 / 0.74 | 0.94 / 0.83 / 0.79 |
| Labelled crack with a match within 3 pixels | 75% | 87% | 92% | 92% |
| Spread of one label's crack area in an overlap of 11 by 23 µm | 27% | 24% | 15% | 15% |

- A hand label repeats itself only about half by area. A quarter of the labelled crack
  pixels in one label have no match within 3 pixels in the other.
- The total differs far less: 4.5% for all cracks, but 18% for open cracks. Most of the disagreement is
  scatter that averages out. The part that does not is which cracks count as open.
- The corrected labels agree better partly because each pair starts from the same model's drawing. Their
  agreement is not evidence of accuracy.
- It is not stated whether one person drew all 79 tiles. This measures how well the hand labels repeat,
  whoever drew them. It does not measure how far two experts differ.

**The 79 tiles changed a lot under correction.** Hand-drawn and corrected labels agree with a mean Dice of
0.373, the value the paper gives. Since two hand labels of the same pixels reach only about 0.46, most
of that gap is what any relabelling would produce. Open-crack area grew by 19%, the others by 2% to 6%.

**The published score table counts 79 tiles twice.** `validation_metrics.csv` has 482 rows for 403
images. The earlier copy of each repeated tile is scored against its hand label and the later one against
its corrected label. Totals taken from the table must drop one copy.

**The images are contrast-stretched.** Only 63 to 72 of the 256 grey levels are in real use, and 28% to 30%
of each panorama, pores and surroundings included, sits at exactly 0. Differences among the darkest parts
are lost, and anything added to the images must use the same grey levels.

**Few pixels carry two classes:** 0.26% of crack pixels.

## The second electrode image

One NMC811 cathode cross-section from another laboratory, imaged before platinum filling (Battery Imaging Library,
[doi 10.5281/zenodo.17176861](https://doi.org/10.5281/zenodo.17176861)), with a segmentation of it. The question asked of it here is the area of
the pores, not cracks (see [`image-quality.md`](image-quality.md#a-second-unfamiliar-image)). `errorbudget fetch` downloads the three files into
`data/raw/nmc811`, and `errorbudget nmc811 --layout-only` prints what they are and nothing about the pores.

| File | What it is | Shape (rows by columns), type |
|---|---|---|
| `kint_paper_crop.tif` | the image | 2664 by 5922, 8-bit |
| `kint_paper_crop segmented.png` | its segmentation, in three colours: `#009f4f`, `#cecece` and `#395ee3` | 2664 by 5922, RGB |
| `KintsugiPaper-Cathode-Crop-Decurtain.tif` | another crop of the same electrode, not the same pixels, so it is read for its shape only | 3868 by 5928, 8-bit |

**How the files are read** (`src/errorbudget/nmc811.py`). Each file is refused, with a sentence, unless its MD5 (the one the repository publishes), its
shape and its type are the published ones; the segmentation is also refused unless it has the shape of the image and exactly three colours. The
tests in `tests/test_nmc811_real.py` read the real files once and skip, with the reason, where they are not downloaded.

**Which colour is which class.** The record page of the dataset (read on 20 December 2026) says nothing about the colours of the segmentation. **Proposed,
the project's own choice, because the record is silent:** the colour whose pixels are darkest in the image is the pore. That is `#009f4f`. The two other
colours are named only by their order of grey in the image, `dim` (`#cecece`) below `bright` (`#395ee3`); which of them is the active material and which the
carbon binder is not said by the record and is not used. A different rule would change the pore area and everything read from it.

**The pixel size is not given.** The record page gives a title, a one-sentence description, a licence and the three files, and no pixel size and no field of
view, and the image has no resolution tag in its TIFF (a test shows it). So no size in nanometres is known for this image, and the accept-or-return check
says so ("returned: pixel size not given").

**The share of the image in each class** was made once by `errorbudget nmc811 --seed 0`, recorded on 20 December from commit `c6024e4`; the table is the one that run prints, rebuilt from `results/nmc811.json`:

<!-- table: second image, class shares -->
| Class | Share of the image |
| --- | --- |
| pore | 5.95% |
| dim | 27.60% |
| bright | 66.45% |
<!-- end table -->

## Which pixel size

The panoramas are marked 22.3 nm per pixel. The paper's supplement gives 22.28 (initial), 22.29
(cycled) and 22.38 nm (stored). The difference, at most 0.4%, is far below every other error here.
