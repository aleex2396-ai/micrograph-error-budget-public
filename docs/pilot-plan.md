Provisional: the image limits it rests on are simulated.

# Pilot plan

**What the pilot answers.** Whether a partner's cathode images can carry a crack measurement good enough for the partner's decision, and if not, what to collect next. The decision gets one of three answers: a real difference, no difference that matters, or cannot tell. "Cannot tell" is a result, and it comes with what to collect next.

## Who supplies what

| Role | Supplies |
| --- | --- |
| Partner | The sections and their imaging; the pixel size of every image; the decision and the tolerance (the difference below which it does not matter); the cost of a wrong accept, of a wrong reject and of one more day of imaging. |
| Analyst | The accept-or-return check of every image; the model's reading of every accepted image; the corrected totals; the verdict; the readout. |
| Labeller | Paints the cracks on the chosen crops blind, from the [labelling protocol](labelling-protocol.md). |
| Second labeller | If one can be found, with microscopy experience: labels the same crops. Without one, how far two readers differ stays "not measured". |

## Acceptance of incoming images

Every image goes through `errorbudget accept <image> --nm-per-px <size>` against the limits file. The limits are those of the [imaging request](imaging-request.md) and are not copied here. They are provisional, because the faults behind them are simulated. An image with no pixel size is returned. The check does not measure streaks, so a streak limit is not checked on arrival.

## Milestones and decision points

| Step | Must exist before | Decided at it |
| --- | --- | --- |
| Images received and accepted | The partner's images and their pixel sizes | Which images go on and which are returned |
| The model's reading of every accepted image | The accepted images | Whether enough accepted area was read to draw crops from |
| Crops chosen with known odds, and labelled | The reading | That every chosen crop has its label |
| Corrected totals and the verdict at the partner's tolerance | The labels | Decide, or follow "what to label next" (the smallest number of crops that settles it, as in the readout's [what to label next](readout.md#what-to-label-next)) and "what waiting costs" (the cost table) |
| The readout | The verdict | What the partner does next; see the [mock readout](readout.md) |

Proposed, the project's own choice: no durations in days are given, because the project measured none for a partner's work. The alternative is the durations measured on this project's own laptop, which say nothing about a partner's microscope.

## When images are sent back

The partner is told the reason sentences of the check, one for each broken limit, with the property, the measured value, the limit and the kind of fault. The partner re-images what those name. The decision clock stops until accepted images arrive. The request is repeated once; if the images still fail, the two sides talk about whether the microscope can meet the limits.

## What the pilot cannot show

- One section per condition: no spread between cells is shown.
- A correction pulls the model towards the labeller, not towards the truth.
- Anything not imaged, such as the bottom coating here, is not covered. The [front page](../README.md#limits) lists the limits of the project.
