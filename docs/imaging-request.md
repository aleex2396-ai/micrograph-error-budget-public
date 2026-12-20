Provisional: limits are simulated.

# Imaging request

**What it is for.** Counting cracks, and measuring their length and area, in a cathode cross-section imaged with electrons.

**What is asked.** An image no worse than each limit. A number is the strongest strength read at which a trained model's count, length and area of every crack type stayed within 0.75 to 1.25 times its reading of the sharp image; "below" means even the weakest strength read failed, so the sharp images' own quality is asked; "at least" means none failed. Each limit is the stricter of the initial and the cycled section read alone; the two together are beside it.

| Fault | Limit asked for | The two sections together |
| --- | --- | --- |
| Pixel size (nm) | below 32 | 32 |
| Blur (pixels of extra blur) | 0.5 | 0.5 |
| Noise (grey levels) | below 5 | 10 |
| Low contrast (of the way to the mean) | 0.25 | 0.25 |
| Streaks (grey levels) | at least 40 | at least 40 |
| Stripes (grey levels) | at least 20 | at least 20 |

At 32 nm (the finest size read, which already failed), a typical crack (area over length at full sharpness) is this many pixels across: in-grain 4.2, hairline 3.8, open 5.3. The sharp images have pixels of 22.3 nm.

**Not seen to fail.** Streaks and stripes did not fail at any strength read. That is not evidence that they never matter.

**Two faults at once**, both sections together:
- Pixels of 45 nm with noise of 10: 6 of 9 measures outside the band, 1 where each part alone holds.
- Pixels of 45 nm with blur of 1: 9 of 9 measures outside the band, 3 where each part alone holds.
- Streaks of 20 with noise of 10: 0 of 9 measures outside the band, 0 where each part alone holds.

**The sections can disagree.** Cells where a section's own limit is stricter than the limit of the two together: initial 19 of 54, cycled 17 of 54.; in the initial section, pixel size (nm), open count: its own limit is 32 against 90 for the two together, and at 90 its ratio is 6.18.

**What this does not cover.** Beam energy, dose and polishing. The faults are simulated on published images, not a worse microscope. One model and one seed of the random faults were read per section.

**How an image is checked on arrival.** The command that does it is `errorbudget accept <image> --nm-per-px <size>`; it does not check streaks.
