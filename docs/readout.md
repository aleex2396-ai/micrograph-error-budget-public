# Mock readout: a decision for an invented buyer, on two sections of one dataset

This is a mock of the short answer a customer would receive: the decision, how sure it is, what to label or image next, and what waiting costs. The buyer is invented. The two lots are two sections of one published dataset, renamed for this page: lot A is the initial section and lot B the cycled section. They are not two suppliers, two kinds of cell or two lots from a factory, and nothing here is a claim about any supplier.

Every figure sits between markers and is printed by `errorbudget readout-tables` from recorded results files. The sentences around the blocks hold no figure.

## The buyer's question

The buyer is choosing between two lots of cathode and holds one cross-section of each: "does lot B crack more than lot A, by more than I care about?"

The buyer cannot simply read the published totals: the buyer holds only the images, the model's reading of them and the dataset's labels for a few crops. The published totals, in the table of corrected totals, are the reference this mock is held against, and for open cracks they differ several-fold between the lots.

Two cases are answered, fixed before the verdicts between sections were read and not chosen for their result: open cracks (the large cracks) and hairline cracks (a narrow class, where "cannot tell" was expected to be common).

## The decision

<!-- table: readout, decision -->
The buyer's tolerance is 20%: a difference of less than that either way does not matter. Lot A is the initial section, lot B the cycled section; section A and section B in the sentences are lot A and lot B.

| Case | Crops (lot A, lot B) | Verdict at 20% | In words |
| --- | --- | --- | --- |
| open cracks | 10, 11 | cannot tell | Cannot tell: there is no range for the ratio, so whether there is a difference, and whether it is larger than the tolerance, are both unknown. |
| hairline cracks | 10, 11 | cannot tell | Cannot tell whether there is a difference at all: the range (0.586 to 1.64) holds 1 and reaches beyond the tolerance of 1.2. |

Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end table -->

For both cases the answer is "cannot tell". That is a result: the labelled crops behind this mock do not decide the buyer's question. For open cracks the initial section's crops held no open crack, so no range can be given. For hairline cracks the range holds the point of no difference and reaches beyond the tolerance on both sides.

## How sure

The first block gives the ratio of the two corrected totals, each per unit of area, with its range, and how often each answer came up when the draw of crops was repeated; a real difference there is one share, the two sides added. The second gives the corrected totals.

<!-- table: readout, how sure -->
| Case | Ratio B / A per unit of area, first draw | 95% range, first draw | Share of the repeats at 20%: real, no matter, cannot tell | Repeats with no range |
| --- | --- | --- | --- | --- |
| open cracks | n/a | no range (the initial section's crops held no open crack) | 4.9% / 0.0% / 95.1% | 464 of 2000 |
| hairline cracks | 0.98 | 0.59 to 1.64 | 2.3% / 0.0% / 97.7% | 0 of 2000 |

Shares of 2000 repeats, repeat i of one section with repeat i of the other.
Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end table -->

<!-- table: readout, corrected totals -->
| Section | Crack class | Crops | Published total (pixels) | Corrected total, first draw (pixels) | 95% range, first draw | Range holds the published total | Median width over the published total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| initial | open | 10 | 19,800 | 0 | no range | 75.3% | 32357.18 |
| initial | hairline | 10 | 109,564 | 78,477 | 63,368 to 97,188 | 97.5% | 1.77 |
| cycled | open | 11 | 88,889 | 57,859 | 19,822 to 168,886 | 93.7% | 4.12 |
| cycled | hairline | 11 | 94,534 | 76,874 | 46,245 to 127,788 | 96.3% | 2.13 |

Every corrected number is corrected towards the dataset's published labels, not towards the truth. k = 0, range log-t.

Median width over the published total: the middle value, over the repeated draws, of the width of the range divided by the published total. It is largest for open cracks in the initial section, where the median width itself (this value times the published total) is the largest in the table and the published total, the divisor, is the smallest.
<!-- end table -->

The same ratio at four tolerances, and where its verdict would change:

<!-- table: readout, verdicts at the four tolerances -->
| Sections (A, B) | Crack class | Crops (A, B) | Ratio B / A per unit of area | 95% range | At 10% | At 20% | At 30% | At 50% | Flips at (first, second) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| initial, cycled | open | 10, 11 | n/a | no range | cannot tell | cannot tell | cannot tell | cannot tell | no range |
| initial, cycled | hairline | 10, 11 | 0.98 | 0.59 to 1.64 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.71 |

Every corrected number is corrected towards the dataset's published labels, not towards the truth.

Under "Flips at (first, second)": the answer is a real difference below the first number, cannot tell between the two, and no difference that matters from the second on. A tolerance is a ratio that applies either way, above one and, inverted, below one. "n/a" for the first number means the range holds the point of no difference, so no tolerance gives a real difference; "no range" means there is none.
<!-- end table -->

## What to label next

"Settle" means that one decided answer (a real difference with lot A higher, a real difference with lot B higher, or no difference that matters) comes up in at least the share of repeats named under the block; "cannot tell" does not settle a case. Here the two sides of a real difference are counted apart, never added (the table of how sure adds them, as the front page does). A larger number of crops settles open cracks but no number tried settles hairline cracks: the answer stays "cannot tell" in nearly every repeat.

<!-- table: readout, what to label next -->
Shares of 2000 repeats at 20%, repeat i of one section with repeat i of the other.

| Case | Crops (lot A, lot B) | Real, lot A higher | Real, lot B higher | No matter | Cannot tell |
| --- | --- | --- | --- | --- | --- |
| open cracks | 10, 11 | 0.1% | 4.8% | 0.0% | 95.1% |
| open cracks | 20, 20 | 0.0% | 32.3% | 0.0% | 67.8% |
| open cracks | 40, 40 | 0.0% | 77.0% | 0.0% | 22.9% |
| open cracks | 80, 80 | 0.0% | 95.0% | 0.0% | 5.1% |
| hairline cracks | 10, 11 | 2.3% | 0.1% | 0.0% | 97.7% |
| hairline cracks | 20, 20 | 2.3% | 0.1% | 0.0% | 97.6% |
| hairline cracks | 40, 40 | 1.8% | 0.0% | 0.0% | 98.3% |
| hairline cracks | 80, 80 | 1.6% | 0.0% | 0.1% | 98.4% |

The smallest number of crops at which one answer (not "cannot tell") is given in at least 80% of the repeats:

- Open cracks: 80 crops of each lot (real difference, lot B higher, in 95.0% of the repeats).
- Hairline cracks: not within 80 crops.

Every corrected number is corrected towards the dataset's published labels, not towards the truth.
<!-- end table -->

## What to image next

A new image of either lot should meet the limits in [`docs/imaging-request.md`](imaging-request.md). The sections are not judged against those limits, because the limits were read from them. How much more area would be needed: not computed. The plan counts crops, not area, so this page does not claim that more area would settle either case.

## What waiting costs

The expected cost of accepting lot B as no different now, of rejecting it now, and whether more imaging is worth considering. The costs are examples, not measurements. For open cracks nothing is computed: there is no range.

<!-- table: readout, what waiting costs -->
| Case | Chance the ratio is beyond 20% | Expected cost of accepting now | Expected cost of rejecting now | More imaging worth considering | Example costs, in units of one more day of imaging |
| --- | --- | --- | --- | --- | --- |
| open cracks | not computed (no range from the first draw) | n/a | n/a | n/a | wrong accept 20, wrong reject 5, one more day of imaging 1: assumptions, not measurements |
| hairline cracks | 43.1% | 8.63 | 2.84 | yes | wrong accept 20, wrong reject 5, one more day of imaging 1: assumptions, not measurements |

From the first draw, at each section's own number of crops.
Every corrected number is corrected towards the dataset's published labels, not towards the truth.

"Yes" under more imaging worth considering means only that, by the cost rule (`verdict.cost_table`), the assumed cost of one more day of imaging is below the smaller of the two expected costs; it does not mean that more imaging would settle the case.

By the example costs, for hairline cracks the smaller expected cost is that of rejecting now. The costs are assumptions and the verdict is made from the range alone, so it stays what the first table says.
<!-- end table -->

## Beside: the other form of correction

The same two cases made with the project's other form of correction, shown beside the scored one, never scoring. The answers are the same.

<!-- table: readout, beside, k 1 -->
Made with k 1, shown beside the score and never scoring.

| Sections (A, B) | Crack class | Crops (A, B) | Ratio B / A per unit of area | 95% range | At 10% | At 20% | At 30% | At 50% | Flips at (first, second) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| initial, cycled | open | 10, 11 | n/a | no range | cannot tell | cannot tell | cannot tell | cannot tell | no range |
| initial, cycled | hairline | 10, 11 | 0.87 | 0.58 to 1.30 | cannot tell | cannot tell | cannot tell | cannot tell | n/a, 1.73 |

Every corrected number is corrected towards the dataset's published labels, not towards the truth.

The scored form uses the labelled crops alone, weighted back by their odds, and the model only decides where to look. The form shown here starts from the model's total and corrects it by the model's difference from the labels on the labelled crops.
<!-- end table -->

## What this mock cannot show

- One section per lot: the spread between sections or cells is not shown.
- Corrected numbers are corrected towards the dataset's published labels, not the truth.
- Only the labelled part of the top coating is covered; the bottom coating is not.
- The length measurement has a known fault with some diagonal cracks. It does not touch area, which these verdicts use.

See [`verdict.md`](verdict.md) for how the verdict is reached, [`error-budget.md`](error-budget.md) for the error budget of each section, and the [front page](../README.md) for the project.
