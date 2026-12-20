Provisional: limits are simulated.

# Imaging request

**What it is for.** Counting cracks, and measuring their length and area, in a cathode cross-section imaged with electrons.

**What is asked.** An image no worse than each limit: up to it, a trained model's count, length and area of every crack type stayed within 0.75 to 1.25 times its reading of the sharp image. The limit asked for is the stricter of the initial and the cycled section read alone; the limit of the two together is beside it.

| Fault | Ask for (no stronger than) | The two sections together |
| --- | --- | --- |
| Pixel size (nm) | below 32 | 32 |
| Blur (pixels of extra blur) | 0.5 | 0.5 |
| Noise (grey levels) | below 5 | 10 |
| Low contrast (share) | 0.25 | 0.25 |
| Streaks (grey levels) | at least 40 | at least 40 |
| Stripes (grey levels) | at least 20 | at least 20 |

At 32 nm (the finest size read, which already failed), a typical crack (area over length at full sharpness) is this many pixels across: in-grain 4.2, hairline 3.8, open 5.3.

**Not seen to fail.** Streaks and stripes did not fail at any strength read. That is not evidence that they never matter.

**Two faults at once**, both sections together:
- Pixels of 45 nm with noise of 10: 6 of 9 measures outside the band, 1 of them where each part alone holds.
- Pixels of 45 nm with blur of 1: 9 of 9 measures outside the band, 3 of them where each part alone holds.
- Streaks of 20 with noise of 10: 0 of 9 measures outside the band, 0 of them where each part alone holds.

**The sections do not always agree.** Cells where a section's own limit is stricter than the limit of the two together: initial 19 of 54, cycled 17 of 54. For example, in the initial section, pixel size (nm), open count: its own limit is 32 against 90 for the two together, and at 90 its ratio is 6.18.

**What this does not cover.** Beam energy, dose and polishing. The faults are simulated on published images; they are not a worse microscope. One model and one seed of the random faults were read for each section.

**How an image is checked on arrival.** The command that does it is to be added.
