# The cell model: a charge, a rest and a discharge, with one added resistance

The stored cell delivered 74% at C/15 and 4% at C/3 of the mean of two fresh cells at the same rate
([label-record.md](label-record.md)). In this model a healthy cell loses about 1% between those two rates when
both follow the same charge. The question this page
belongs to is whether an added resistance, together with a stated way of charging, could produce both
figures, and whether the answer depends on how the cell was charged. **Prediction 4 was scored once, on 20 December
2026, and is not met (see "Result of Prediction 4" below).** This page describes the model that was asked, the
values it assumes and what was checked. No resistance is fitted to the stored cell, and no cause of the stored
cell's failure is stated or suggested.
The page also holds, after the model, the six explanations the project names and how they could be told
apart, how much surface the cracks in the images expose, and what to say to a customer; none of that
names a cause either.

**The paper's figures on this page** (the stored cell's 74% and 4%, its 3,400 mAh rating, its voltage rating,
the 60 milliohm impedance and the storage conditions) rest on a second reader's report of the paper's text
(version 2 and its supplement, section "Cell, ageing, and post-mortem sample preparation"), and have not been
checked against the paper itself.

## What the model is

`errorbudget.cell.delivered(rate, resistance, hold)` simulates one cell through five steps and returns the
capacity delivered in the discharge, in Ah and as a percentage of the same cell and protocol with no added
resistance:

1. **Start**: empty, at rest, at the voltage of the lower limit.
2. **Charge** at constant current to the upper limit.
3. **Hold** (only if `hold` is true): held at the upper limit until the current has fallen to the cut-off.
4. **Rest**.
5. **Discharge** at `rate` (a C-rate) to the lower limit.

The cell is the Doyle-Fuller-Newman model of PyBaMM 26.12 with its published `Chen2020` parameter set (an LG M50
cell with a nickel-rich cathode, **not** the pouch cell that was imaged), made a nominal 3.4 Ah by setting the
electrode width (see "The twenty cells" below), kept at 25 degrees C. The resistance is the package's own series resistance
option (`"contact resistance": "true"`, parameter `Contact resistance [Ohm]`, given as an input so one built
model serves every resistance). It sits in series with the whole cell and is the same in charge and in
discharge: the terminal voltage is current times resistance lower in discharge and higher in charge, and the
voltage limits act on that terminal voltage. It is not an edit of the results.

Every value used is written into each result (`used`), with where it comes from (`sources`). A result also says
how each step ended (voltage limit, current cut-off, time limit), and:

- a charge or discharge that ends on the voltage limit at once is reported as that, with the capacity
  charged (0.0 Ah when nothing went in), and is not a failure;
- a run that does not converge, or stops early on an event the protocol did not name, has no capacity
  (`None`), never 0.0.

## The twenty cells

A cell's **loading** here is its nominal capacity divided by its electrode area, in mAh per square centimetre,
where the electrode area is the parameter set's electrode width times its electrode height. The set's own cell
(5 Ah, 1.58 m by 0.065 m) has a loading of about 4.87; the code computes it from the set
(`cell.own_loading()`). A cell of loading L has **both** coating thicknesses (positive and negative) multiplied
by L over the set's own loading, and its electrode width set so that its nominal capacity is 3.4 Ah:
width = capacity / (L x height). Nothing else of the set changes. Every cell is therefore 3.4 Ah by this
definition, and a C-rate is a multiple of 3.4 A for every cell (C/15 and C/3 are 3.4 A divided by 15 and by 3).
This definition is the project's own choice ([`analysis-plan.md`](analysis-plan.md), section 6, point 5). A
cell of the set's own loading is the cell of the table below; with no loading given, the cell is that one.

`cell.loadings()` gives the twenty loadings of the rule: 2.5 to 5.0 mAh per square centimetre in equal steps,
both ends included. **They are this project's assumption; the paper gives none.** Every result says, in `used`
and `sources`, the loading, the factor on the thicknesses, both thicknesses and the electrode width actually
used, and that the loading is an assumption.

## The command

`errorbudget cell-score` runs the whole grid of the rule in [`analysis-plan.md`](analysis-plan.md), section 6:
two ways of charging (`own-rate`: each discharge follows a charge at its own current; `fixed-c3`: both follow a
charge at C/3) x twenty cells x with and without a hold x the two rates C/15 and C/3 x 49 added resistances
(0.01 to 3 ohm in equal ratio steps), and for each of those groups the run with no added resistance that the
percentages are of: 7,840 simulations with an added resistance and 160 without. In every run the hold ends at
C/20, the rest is one hour, the limits are 2.5 and 4.2 V and the temperature is 25 degrees C; the command
compares each run's `used` with these and stops if one differs. It writes one results file, `cell-score.json`,
through the recorder: every percentage, every status, every value used, and the output of `cell.score`. A run
that fails or does not finish is kept as a row with its status and no percentage and the command goes on; if
more than 5% of the rows failed it still writes the file and exits with a code other than 0. It prints its
progress (cells done, simulations done, failures) at least once a minute and writes nothing into the results
folder until it has finished.

`--loadings N` and `--resistances N`, smaller than 20 and 49, exist only for a trial. A trial file says in its
first field that it is a trial and not the score, is named `cell-score-trial.json`, and `score` is not called
on it.

**Scored on 20 December 2026.** The scoring is `cell.lands`, `cell.holds_for_cell` and `cell.score`, which work on
tables of percentages and run no simulation: a resistance lands when the percentage at C/15 is within 69 to 79
and the one at C/3 within 0 to 9, both ends included, compared unrounded, for the same resistance (a missing
percentage does not land); a cell holds when some resistance lands without a hold and none with one; under one
way of charging the prediction holds when at least 15 of the 20 cells hold, and it is met only if it holds under
both ways. The recorded run was made from a clean commit; its result is under "Result of Prediction 4" below.

## Result of Prediction 4

**Prediction 4 is not met: the prediction holds for 0 of the 20 cells under each of the two ways of charging, and 15
of the 20 were needed under each.** It holds under neither way, so the sentence the rule gives for a prediction that
holds under one way only is not used.

**Where it comes from.** One run, `errorbudget cell-score`, at commit `238434e`, exit code 0, working tree clean at
the start and at the end, started on 20 December 2026 at 13:29:25 and ended at 13:40:11 (laptop time). Its
output is `results/cell-score.json`; its run record is `results/runs/p4-cell-score.run.json`. It holds 8,000 rows,
7,840 with an added resistance and 160 without, and none failed. Both files are outside Git, like all results. The
tables are printed by `errorbudget cell-tables`, which counts the rows of the file (it does not read the score the
file holds, and the first table ends with the file's verdict), runs no simulation and writes nothing into the
results folder.

### Cells, by way of charging

A cell is one of the twenty loadings. "Prediction holds" is the number of cells in which some resistance lands
without a hold and none lands with one; the other two columns count the cells in which some resistance lands
without a hold, and with one. A resistance lands when the percentage at C/15 is within 69 to 79 and the one at C/3
within 0 to 9, both ends included, for the same resistance.

<!-- table: prediction 4, cells by way of charging -->
| Way of charging | Cells | Prediction holds | Some resistance lands without a hold | Some resistance lands with a hold |
| --- | --- | --- | --- | --- |
| own-rate | 20 | 0 | 20 | 20 |
| fixed-c3 | 20 | 0 | 0 | 20 |
| Prediction 4 |  |  |  | not met |
<!-- end table -->

Under the way `own-rate` (each discharge follows a charge at its own current) some resistance lands without a hold
in 20 of the 20 cells, and some also lands with a hold in 20 of the 20, so the prediction, which needs none to
land with a hold, holds in no cell. Under the way `fixed-c3` (both discharges follow a charge at C/3) no
resistance lands without a hold in any cell, so the prediction, which needs some to land without one, holds in no
cell; some resistance lands with a hold in 20 of the 20.

### The resistances that land

A landing is one cell's resistance that lands. The lowest and highest are over the 20 cells.

<!-- table: prediction 4, resistances that land -->
| Way of charging | Hold | Landings | Lowest resistance (ohm) | Highest resistance (ohm) |
| --- | --- | --- | --- | --- |
| own-rate | without | 80 | 0.721 | 1.030 |
| own-rate | with | 28 | 1.159 | 1.306 |
| fixed-c3 | without | 0 | none | none |
| fixed-c3 | with | 28 | 1.159 | 1.306 |
<!-- end table -->

Under `own-rate`, 80 landings without a hold lie between 0.721 and 1.030 ohm and 28 with a hold between 1.159 and
1.306 ohm; under `fixed-c3` none lands without a hold and 28 with a hold lie between 1.159 and 1.306 ohm.

### The rows, by status

<!-- table: prediction 4, rows by status -->
| Status | Rows | Without a hold | With a hold |
| --- | --- | --- | --- |
| complete | 6840 | 3300 | 3540 |
| charge ended on the voltage limit at once; discharge ended on the voltage limit at once | 700 | 420 | 280 |
| discharge ended on the voltage limit at once | 320 | 280 | 40 |
| charge ended on the voltage limit at once | 140 | 0 | 140 |
| Runs with no result (no percentage) | 0 | 0 | 0 |
<!-- end table -->

Of the 8,000 rows 6840 are complete; the others are runs that ended on a voltage limit at once, in the charge, in the
discharge or in both. No run is without a result.

### Landings with nothing delivered at C/3

A landing's discharge at C/3 delivered nothing when the capacity in that row is exactly 0.0 Ah
(`cell.delivered_nothing`, applied to the row at C/3 of each landing).

<!-- table: prediction 4, landings with nothing delivered at C/3 -->
| Way of charging | Hold | Landings | Landings whose discharge at C/3 delivered nothing |
| --- | --- | --- | --- |
| own-rate | without | 80 | 80 |
| own-rate | with | 28 | 20 |
| fixed-c3 | without | 0 | 0 |
| fixed-c3 | with | 28 | 20 |
<!-- end table -->

**What the rule says in the report, whatever the score.** The band around 4% reaches down to 0%, so a cell that
delivers nothing at C/3 "lands"; in the table above, 80 of the 80 landings without a hold under `own-rate`, 20 of the
28 with a hold under `own-rate` and 20 of the 28 with a hold under `fixed-c3` delivered nothing at C/3. A resistance
between 0.5 and 1 ohm is 8 to 17 times the 60 milliohm that the maker gives as an upper limit of the impedance at 1 kHz,
which is a different measure from a steady resistance.

**What had been seen when the rule was fixed.** The first way of charging, `own-rate`, is the cell model's default as
committed at 02:22 on 20 December 2026. At 02:40, before any rule existed, three figures under it were seen, and they
pointed to "met" under it; the rule therefore requires the same result under the second way, which had not been run,
and a finer table of 20 resistances under the first way had also been computed before the rule
([`analysis-plan.md`](analysis-plan.md#9-what-had-been-seen-when-these-rules-were-fixed), section 9, which gives the
figures).

**Two trials before the score (20 December 2026).** Before the score two trials were made that are outside that
list: a timing of one cell, and a trial of the first and the last of the twenty cells with three resistances. Both
were made in scratch folders, and the percentages of the trial were not reported.

**What this does not say.** This page states no cause for the stored cell's failure and ranks none of the six
explanations. The stored cell is one cell. The simulation is of the parameter set's cell, at twenty assumed
loadings, and narrows nothing more than the tables above show.

## Every assumed value

| Value | Used | Where it comes from |
| --- | --- | --- |
| Model and parameter set | DFN, `Chen2020`, isothermal at 25 degrees C | Chosen here; the set is another cell's |
| Nominal capacity | 3.4 Ah (the set's own is 5 Ah; the electrode width is scaled by 0.68) | The paper that describes the dataset gives the stored cell as a 3,400 mAh pouch cell (Tegetmeyer-Kleine and others, arXiv 2608.27162, version 2, and its supplement; cited as in [label-record.md](label-record.md)). The electrode width is set so that the cell is this by the definition of its loading (for the set's own loading, a factor of 0.68 on the width) |
| Voltage limits | 2.5 V and 4.2 V, both arguments | The parameter set's own. The set is not valid up to 4.35 V, the real cell's rating, so it is not pushed there |
| Charge current | The discharge's own C-rate, an argument | Assumed. In a healthy cell (no added resistance), charged at the discharge's own rate with no hold it delivers 3.4337 Ah at C/15 and 3.1588 Ah at C/3; charged at C/3 for both it delivers 3.1897 Ah and 3.1588 Ah with no hold, and 3.4430 Ah and 3.4121 Ah with a hold. The charge protocol alone therefore moves the gap between the two rates from about 1% to about 8% in a healthy cell, and how the real cell was charged is not published |
| Hold cut-off | C/20 | Assumed |
| Rest | 1 hour | Assumed |
| Start | Empty: at rest at the lower limit's voltage | Assumed |
| Time limits | Charge and discharge: twice their nominal time; hold: 10 hours | Assumed (the package's own factor of two) |
| Solver | IDAKLU, relative tolerance 1e-4, absolute 1e-6 | The package's defaults |
| Loading, and with it both coating thicknesses and the electrode width | The set's own unless a loading is given; twenty loadings from 2.5 to 5.0 mAh per square centimetre for the scoring | This project's assumption (the paper gives none); how a loading is turned into thicknesses and width is above and in [`analysis-plan.md`](analysis-plan.md), section 6 |

## What is not known about the real cell

- **How it was charged before the tests** (current, whether it was held at the upper limit, to what voltage) is
  not published. The model's charge is therefore an assumption, and the figures below show it matters.
- **The voltage limits during the tests.** The paper gives the cell as rated 3.0 to 4.35 V (the maker's datasheet gives an internal impedance of
  at most 60 milliohm at 1 kHz and 50% state of charge, as the paper quotes it); the limits used in the tests are not
  published. The model's upper limit (4.2 V) is lower than the rating.
- **How long it was stored** is not published; the paper gives the storage as at 45 degrees C, 4.35 V and 100% state of
  charge.

## What was run on a healthy cell (no added resistance, 3.4 Ah)

Capacity delivered, in Ah, ran on 20 December 2026 (`tests/test_cell.py` runs the same):

| Charge | C/15 | C/3 | Lost between them |
| --- | --- | --- | --- |
| Charged at C/3 to 4.2 V, no hold | 3.1897 | 3.1588 | 1.0% |
| Charged at C/3 to 4.2 V, then held to C/20 | 3.4430 | 3.4121 | 0.9% |
| Charged at the discharge's own rate, held to C/20 | 3.4457 | 3.4121 | 1.0% |
| Charged at the discharge's own rate, no hold | 3.4337 | 3.1588 | 8.0% |

The model loses about 1% between the rates when both discharges follow the same charge. The last
row loses 8% because a charge at C/3 stops at the voltage limit sooner than one at C/15, so the C/3 discharge
starts from a less full cell: that is the effect of the charge, not of the discharge. Whether the charge follows
the discharge rate is therefore settled in [`analysis-plan.md`](analysis-plan.md), section 6, where both ways of charging were run
and scored (see "Result of Prediction 4" below).

With a hold, the charge put in hardly depends on the resistance (0.9% over 0 to 0.1 ohm at C/3, where the hold
always ends on its current cut-off); without one it falls as the resistance rises, because the charge reaches the
limit sooner. Capacity delivered never rises as the resistance rises (checked at eight resistances from 0 to
0.2 ohm, at C/15 and C/3, with and without a hold).

## How long a simulation takes

On this laptop (ran 20 December 2026, graphics card not used): importing the package takes 1.6 s; the first
`delivered` call in a process, which builds the model, 1.7 s; building one model fresh, about 1.0 s; one solve
of an already built model about 0.05 s, and a `delivered` call on it about 0.12 s (it solves a second time with
no added resistance for the percentage). Models are kept between calls and only the resistance changes (`reuse=False`
builds afresh and gives the same numbers). A call made with the earlier run with no added resistance (`bare=`)
does not make that run again, which halves the time of a table.

One cell under one way of charging (one loading; 49 resistances x 2 rates x hold and no hold = 196
simulations, and 4 without added resistance) took 14.9 s at a loading of 2.5 and 12.7 s at 5.0, with no run
failing, in a trial made on 20 December 2026 in a scratch folder (not kept) while other jobs used the laptop.
The full grid is 40 such cells (twenty loadings, two ways of charging), so about 9 to 10 minutes on this laptop.

## What was checked and what was not

`tests/test_cell.py` checks, on the model: the loss between C/15 and C/3 of a healthy cell; that the terminal voltage
in the first second of a discharge is lower by current times resistance, within 1 mV (it agrees to better than a
microvolt); that capacity never rises with resistance; the charge with and without a hold; a charge that ends at
once; a run that does not converge; and that the same arguments give the same numbers. `tests/test_cell.py`
also checks the loadings (a cell of the set's own loading is the earlier cell; half the loading gives both
coatings halved and twice the width; a cell of another loading runs and gives 100% with no added resistance; an
upper voltage limit above the set's own, and a boolean as a rate, are refused) and `tests/test_cell_score.py`
checks the scoring on built tables and the command on a stand-in for the simulation; `tests/test_scored_tables.py` checks
every count of `errorbudget cell-tables` against a hand-worked value on a built file. It does not check that the
model describes the stored cell, and does not estimate any resistance. The tests need the battery-simulation package
(optional group `cell`); they are skipped, with the reason stated, where it is not installed, as in the automatic run
on GitHub.

`errorbudget cell-timing` still times two discharges from full on the parameter set as it is, and now writes its
file through the results recorder.

## The six explanations, and what each would show

Everything above describes a model. This and the next sections hold three things that need no simulation:
the project's list of six explanations that would fit a cell whose images look fine and which delivers
little at C/3, the order in which they could be told apart, and how much surface the cracks in the images
expose. **They describe. They state no cause of the stored cell's failure, they put the six in no order of
likelihood, and the stored cell is one cell**, so nothing here is a diagnosis of it. The six are listed in
the order the project names them, and the list may be incomplete.

How to read the two tables below. Each cell says what would be seen **if that explanation held and nothing
else were wrong**. Each ends with where it comes from: a number in square brackets, which names a source
in "Sources of this section" below and means that the source says what the cell says (where the source
says something narrower, the cell says so, for example that its cells were cycled and not stored); or
the words "the project's reading, not checked against a source". Most of the cells are the second kind.
The sources were read in the passages named in the list below, and none of them is about the stored cell.

<!-- text table: the six explanations -->
| Explanation | At C/15 and at C/3 | Could a cross-section at this resolution (22.3 nm per pixel) show it, and what in it | The test that separates it from the others | Where each expectation comes from |
| --- | --- | --- | --- | --- |
| 1. A fault in the tab, the weld or the test connection | Lower capacity at both rates, the shortfall growing with the current, so larger at C/3 than at C/15 | No: the fault is outside the coating | Remake the connections and repeat (test 1 below) | Rates: the project's reading, not checked against a source. Image: the project's reading, not checked against a source. Test: the project's reading, not checked against a source |
| 2. Gas from hot storage at full charge pushing the layers of the pouch apart | Part of the electrode area loses contact across the gap: lower at both rates, and probably more at C/3 because the rest of the area carries more current | No: a piece of coating cut for imaging does not hold the gap between layers | Measure the pouch's thickness against a fresh cell of the same make (test 2) | Rates: the loss of contact from gassing is named as a possibility in [1]; that it is larger at C/3 is the project's reading, not checked against a source. Image: the project's reading, not checked against a source. Test: [1] (gassing was indicated by slightly bloated pouches); the comparison with a fresh cell is the project's reading, not checked against a source |
| 3. A resistive film or rock-salt layer on the cathode grains | Capacity lower mainly at the higher rate, with much of it coming back at a slow rate | Probably not: the layer is on the surface of a grain, its thickness was not found in the passages read, and one pixel is 22.3 nm wide | Slow recharge with a voltage hold, and impedance (tests 3 and 4) | Rates: [2] (in Ni-rich cells cycled to 4.6 V, a capacity loss limited by slow transport in the cathode almost fully returned under slow conditions; the cells were cycled, not stored, and the paper does not put the slowness simply on the surface layer). Image: the project's reading, not checked against a source. Test: the project's reading, not checked against a source |
| 4. Lithium lost to the graphite's surface film | Capacity lower already at C/15, because the lithium is no longer there to cycle; at C/3 lower by the same loss plus the usual loss at the higher rate, so this alone does not give a large gap between the two rates | No: the film is on the graphite, and the images are of the cathode | Differential voltage analysis (test 5) | Rates: [1] (lithium used by film formation is no longer available for cycling); that the two rates then differ little is the project's reading, not checked against a source. Image: the project's reading, not checked against a source. Test: [1] (the shift in the alignment of the two electrodes, caused by side reactions, is read from differential voltage) |
| 5. Electrolyte used up or dried out | Part of the stack with no electrolyte takes no part: lower at both rates, probably lower still at C/3 | Not as such: a section prepared for imaging does not show what the pores held while the cell was whole | Open the cell and look, then test each electrode alone with fresh electrolyte (test 6) | Rates: the project's reading, not checked against a source. Image: the project's reading, not checked against a source. Test: [3] (the teardown of an overcharged pouch cell found the outer layers of the stack visibly dry); that each electrode then tests normally with fresh electrolyte is the project's reading, not checked against a source |
| 6. Lost electrical contact between grains, or between coating and foil | Material cut off no longer takes part: capacity and power both fall, so lower at both rates and more at C/3; lithium in cut-off lithiated material stays trapped | In part: a crack, or a gap between coating and foil, wider than a pixel can show in a section; whether a grain is still connected in three dimensions cannot be told from one section | Differential voltage analysis, and opening the cell (tests 5 and 6) | Rates: [1] (loss of electrical contact leads to capacity and power fade; isolated lithiated material keeps its lithium); that it is larger at C/3 is the project's reading, not checked against a source. Image: [5] (the paths through cracked particles and their surface in three dimensions cannot be adequately determined from two-dimensional cross-sections); that a wide enough crack shows is the project's reading, not checked against a source. Test: [1] (lost contact shrinks the electrode's voltage curve); that opening the cell shows it is the project's reading, not checked against a source |
<!-- end text table -->

## The order of tests, cheapest first

The order is the project's: remake the connections and repeat; measure the pouch's thickness; recharge slowly
with a voltage hold and discharge again; measure impedance; differential voltage analysis (it reads lost
lithium and lost material from the shape of a slow discharge curve); then open the cell and test each
electrode alone. The last one ends the cell's life as a whole cell. The table gives, for each test, the
result expected under each of the six explanations. "Does not separate" means the test gives the result
of the rest of the six. Each cell starts with a short name of the result, so that the cells that
give the same result can be counted.

<!-- text table: tests and the six explanations -->
| Test | 1. Tab, weld or test connection | 2. Gas pushing the layers apart | 3. Resistive film or rock-salt layer | 4. Lithium lost to the graphite's film | 5. Electrolyte used up or dried out | 6. Lost electrical contact |
| --- | --- | --- | --- | --- | --- | --- |
| Test 1. Remake the connections and repeat the discharge | shortfall shrinks if the fault is in the test connection - unchanged if it is in the tab or weld inside the pouch. Source: the project's reading, not checked against a source | does not separate - the same shortfall. Source: the project's reading, not checked against a source | does not separate - the same shortfall. Source: the project's reading, not checked against a source | does not separate - the same shortfall. Source: the project's reading, not checked against a source | does not separate - the same shortfall. Source: the project's reading, not checked against a source | does not separate - the same shortfall. Source: the project's reading, not checked against a source |
| Test 2. Measure the pouch's thickness against a fresh cell of the same make | does not separate - the thickness of a fresh cell. Source: the project's reading, not checked against a source | thicker - thicker than a fresh cell. Source: [1] (gassing is said to be indicated by slightly bloated pouches, in that study's cells) | does not separate - the thickness of a fresh cell. Source: the project's reading, not checked against a source | does not separate - the thickness of a fresh cell, unless the film's growth also made gas, when it is thicker, as under explanation 2. Source: the project's reading, not checked against a source | does not separate - the thickness of a fresh cell. Source: the project's reading, not checked against a source | does not separate - the thickness of a fresh cell. Source: the project's reading, not checked against a source |
| Test 3. Recharge slowly with a voltage hold, then discharge again at C/15 and C/3 | partial return - after a full charge with a hold, the capacity at C/15 may come back if the earlier charge stopped early on the voltage limit; the shortfall at C/3 from the fault's resistance stays. Source: the project's reading, not checked against a source | no return - the same shortfall. Source: the project's reading, not checked against a source | capacity returns - more of the capacity comes back at the slow rate and the shortfall at C/3 shrinks. Source: [2] (a loss limited by slow transport returned under slow conditions, in cells cycled to 4.6 V and not stored); that the shortfall at C/3 shrinks is the project's reading, not checked against a source | no return - the lithium is gone. Source: [1] (lithium used by film formation is no longer available for cycling) | no return - the same shortfall. Source: the project's reading, not checked against a source | no return - cut-off lithiated material keeps its lithium. Source: [1] (isolated lithiated material keeps its lithium) |
| Test 4. Impedance, measured over a range of frequencies at the cell's terminals | ohmic part rises - the high-frequency part rises by the resistance of the fault. Source: the project's reading, not checked against a source | ohmic and interfacial parts rise - less of the electrode area carries the current. Source: the project's reading, not checked against a source | interfacial part rises - the cell's impedance goes up. Source: [2] (a reconstructed surface is said there to increase the cell impedance; which part of the spectrum rises is the project's reading, not checked against a source) | interfacial part rises - the film adds resistance, and its arc overlaps the others. Source: [4] (the circuit of a fitted spectrum has parts for ohmic resistance, transfer through the film and charge transfer, and their semicircles overlap); that a thicker film raises it is the project's reading, not checked against a source | ohmic and interfacial parts rise - less electrolyte in the pores, and less of the electrode area carries the current. Source: the project's reading, not checked against a source | ohmic and interfacial parts rise - cut-off material adds resistance, and less of the electrode area carries the current. Source: the project's reading, not checked against a source |
| Test 5. Differential voltage analysis of a slow discharge | no change in shape - the curve is the same, moved by the voltage lost in the fault. Source: the project's reading, not checked against a source | one curve shrinks - as if material were lost. Source: the project's reading, not checked against a source | no change in shape - the curve is the same. Source: the project's reading, not checked against a source | electrodes shifted - the two electrodes move against each other. Source: [1] (the shift in alignment of the electrodes caused by side reactions is read from differential voltage) | one curve shrinks - as if material were lost. Source: the project's reading, not checked against a source | one curve shrinks - as if material were lost. Source: [1] (a loss of active material through lost contact shrinks the electrode's voltage curve) |
| Test 6. Open the cell, then test each electrode alone with fresh electrolyte | both electrodes normal - nothing wrong in either. Source: the project's reading, not checked against a source | both electrodes normal - nothing wrong in either. Source: the project's reading, not checked against a source | cathode slow - the cathode is slow even with fresh electrolyte. Source: the project's reading, not checked against a source | film on the anode, cathode recovers with lithium - thicker film on the graphite, and the cathode's capacity comes back when lithium is put back. Source: [3] (in two pouch cells thicker film formation used lithium, and cathode capacity above 90% of the measured one was recovered by replenishing it) | dry layers - parts of the stack visibly dry. Source: [3] (the outer layers of an overcharged pouch cell were visibly dry on teardown) | poor bonding - the electrodes are weak even with fresh electrolyte and lithium. Source: the project's reading, not checked against a source |
<!-- end text table -->

Expected results are not measurements. Each is what would be seen if that one explanation held alone; two
of them together would show something else, and the stored cell may be affected by more than one.

## How much surface the cracks expose

`errorbudget surface` turns the crack lengths already recorded into the surface that the faces of the cracks
expose. It reads four results files and no image, no model and no other label (see "What was checked"
below). Nothing new is measured, nothing is scored, and no cause is stated: the table is a conversion of a
length into a surface, under an assumption.

**From length to surface.** A crack in a section is a line; a crack in the coating is a surface. For
surfaces oriented at random in three dimensions, cut by a plane section at random, the surface per unit
volume is (4/pi) times the length of the traces per unit area of the section, S_V = (4/pi) L_A
(`surface.surface_per_volume`). Where it comes from, as far as it was read for this page: a stereology page
gives S_V = 2 P_L, with P_L the number of crossings of a surface by a test line per unit length, and
requires the orientation of the tissue or of the probe to be isotropic ([9], which names the textbooks
Baddeley and Jensen, 2005, and Howard and Reed, 2010, for it; the textbooks themselves were not opened).
A lecture report on integral geometry gives the Steinhaus estimator: for parallel lines a distance h apart
in a random direction, pi times h times the number of line segments inside a convex shape is an unbiased estimate
of its perimeter ([8]), which is L_A = (pi/2) P_L; the two together give 4/pi, a step made here and not
copied from either. The cracked-cathode work this project follows puts the same prefactor 4/pi on the
perimeter per area of the solid in a section to estimate specific surface area, "under certain
assumptions", citing two textbooks that were not opened here ([6], Furat and others, 2024). The factor is
also checked in `tests/test_surface.py`: a stack of parallel planes cut by 10,000 planes at random
orientations, and spheres cut by a plane, each give back their known surface within the stated tolerance,
and drawing the orientations uniformly in angle instead of on the sphere does not.

**The assumption, and where it may fail.** The cracks are taken as oriented at random (isotropic and
uniform), and the section as a plane cut at random through them. Grain-boundary cracks in a coating that
was rolled flat may not be random in orientation, and a section is cut across the coating in one
direction, not at random; then the factor is wrong by an amount that is not known and is not estimated
here.

**A crack has two faces, so the exposed surface is two times S_V, and two bounds are shown together.** The
upper bound counts both faces of every crack class (in-grain, hairline and open). The lower bound counts
both faces of the open cracks only: the faces of a hairline touch, so the electrolyte may not reach them,
and an in-grain crack may be closed. Neither bound is a measurement of what the electrolyte wets; one figure
with all classes counted would hide that question. The classes are added as the files give them: the few
pixels that carry two classes (0.26% of the labelled crack pixels, [data.md](data.md)) are counted in both.

**Units.** Lengths per area are in micrometres per square micrometre; surfaces per volume are in square
micrometres per cubic micrometre, which is per micrometre. "Per volume of coating" is the surface
divided by the volume of the coating as the section shows it, pores and cracks included. "Per volume of
solid" divides it by the share of the section that is solid; the plane share of solid is the volume share
when the section is at random (the same assumption). The solid share is read from the data checks
(`data-checks.json`, the bright pixels of the labelled part of the top coating after dark gaps narrower than
about nine pixels are closed, so narrow cracks count as solid) and is not typed anywhere.

**Where the lengths come from.** The model's reading at full sharpness of each section, in `coarsen-read.json`,
over the area of the tiles read (the number of tiles of 1,024 by 1,024 pixels, at the section's pixel size);
beside it, the published labels of the initial and cycled sections, in `coarsen-initial.json` and
`coarsen-cycled.json`. The published labels of the stored section are not read: the analysis plan
([`analysis-plan.md`](analysis-plan.md), section 2) allows them for its error budget, Prediction 3 and the
corrected totals, and this is none of them. The length measured is the one named `2026-12-18`, the default,
and the command refuses a file made with another. The tiles lie in the part of the top coating that is
labelled ([data.md](data.md)); nothing here says anything about the bottom coating, and the stored section's
tiles are its outer part only.

<!-- table: crack surface -->
| Section | Lengths from | Tiles read | Area read (square micrometres) | Solid share | Crack length per area, all classes / open cracks only (micrometres per square micrometre) | Exposed surface per volume of coating, upper / lower bound (square micrometres per cubic micrometre) | Exposed surface per volume of solid, upper / lower bound (square micrometres per cubic micrometre) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| initial | the model's reading | 48 | 24984.55 | 66.9% | 0.0527 / 0.0030 | 0.1343 / 0.0078 | 0.2007 / 0.0116 |
| initial | the published labels | 48 | 24984.55 | 66.9% | 0.0720 / 0.0053 | 0.1833 / 0.0136 | 0.2740 / 0.0203 |
| cycled | the model's reading | 48 | 25006.98 | 65.8% | 0.0575 / 0.0233 | 0.1465 / 0.0594 | 0.2226 / 0.0903 |
| cycled | the published labels | 48 | 25006.98 | 65.8% | 0.0890 / 0.0363 | 0.2266 / 0.0923 | 0.3444 / 0.1403 |
| stored | the model's reading | 25 | 13129.86 | 68.6% | 0.0504 / 0.0044 | 0.1283 / 0.0112 | 0.1870 / 0.0164 |
| stored | the published labels | not read | not read | not read | not read | not read | not read |
<!-- end table -->

The table is the output of `errorbudget surface`, put on this page by a test that compares them. It is
computed from the model's reading and from the labels, which differ: the model's reading is not the labels.
It is not a share of the particles' outer surface: that share is **not computed**, because it needs the
perimeter of the solid in a section, which needs a pass over the images, and nothing here has read an image.
`errorbudget surface --record`, which writes `surface.json` through the recorder, has not been run; that
is done once, later, from a clean commit.

## Where cracks fit

More cracked surface does not move a cell's capacity in one direction. Four effects pull in different
ways, and the images can judge only some of them.

- **More surface for the reaction to happen on.** Cracks can increase the surface on which lithium goes in
  and out ([5], abstract). Direction: it should lower the resistance of the reaction itself (that step is the
  project's reading, not checked against a source). Rough size: in a fitted model of cracked particles,
  a particle's specific surface grew on average by a factor of 1.5 where the cracks were short and 2 where
  they were long ([5]); that surface is geometric, counting every crack face, and the paper notes the
  increase helps only where a liquid electrolyte fills the cracks. The images cannot judge whether a crack
  is wetted.
- **More side reactions.** Cracking can expose active material to the liquid electrolyte, which gives more
  side reactions and surface reconstruction ([5], introduction, citing others). Direction: lithium and
  electrolyte are used up and a film grows, which is the lithium loss of explanation 4 and a possible
  resistive layer of explanation 3 ([1] for the lithium used). No size was found in the passages read. The
  images cannot judge how fast a surface reacts: the same passage says it depends on whether an electron is
  available at it, which that work did not model ([5]).
- **Longer paths between grains.** Cracks reduce the internal connectivity of a particle, so that electron
  transport in it is hindered ([5], abstract). Direction: more resistance inside the coating. For the shortest
  paths inside a particle to the electrolyte, the model of [5] found them shorter with a liquid electrolyte
  (the cracks can be flooded) and only slightly longer with a solid one. No size for the electron paths was found. The images show
  cracks in one plane; they cannot show the paths in three dimensions.
- **Grains cut off.** A particle or part of one that loses electrical contact no longer takes part, and
  capacity and power both fall ([1]). Direction: less capacity. No size was found. Whether a grain is still
  connected in three dimensions cannot be told from one section.

What the images can judge, then: how much crack length there is, of which class, and where. What they cannot:
whether a crack is wetted, how fast its surface reacts, and whether a grain is still connected in three
dimensions. The same group's rate study found that cracking follows capacity fade over the first 25 cycles
and not over the hundreds that follow ([7]), a reminder that crack length does not stand in for capacity.

## What to say to a customer

Do not accept or reject a cell on crack area alone. Ask for a slow recharge with a voltage hold followed
by discharges again at C/15 and at C/3 (test 3) and for the impedance measured over a range of frequencies
(test 4) to be sent with the images.

How the two were named, from the second table above and not from outside it: for each of the first five
tests (those that leave the cell whole), count the groups into which the six explanations fall when cells
that give the same result are put together. Test 1 gives 2 groups, test 2 gives 2, test 3 gives
3, test 4 gives 3 and test 5 gives 3 (test 6, which opens the cell, gives 5). The two with the most
groups are named, the cheaper first where several give the same count: test 3 and test 4 give 3 groups
each, and so does test 5, which comes later in the order. Taken together, tests 3 and 4 tell explanations
1, 3 and 4 apart from each other and from the rest, and give the same results under explanations 2, 5
and 6. Of the tests that leave the cell whole, only the pouch's thickness (test 2) tells explanation 2
from 5 and 6, and differential voltage analysis (test 5) tells none of these three apart; only opening
the cell (test 6) tells 5 from 6. The rule is fragile: three tests tie at three groups, the tie is broken
only by the order of the tests, cheapest first, and the groups are counted from the opening words of each
cell, so rewording one cell can change which two tests are named. A test that gives the same count as
another is not better than it; the counts say how much a test separates the six, not how likely any of
them is.

## What was checked, and what was not

`tests/test_surface.py` checks, on built shapes and built files and with no image, label or model: that
(4/pi) times the mean trace length per area of a stack of parallel planes cut at 10,000 random orientations
is the reciprocal of their spacing within 1%, and that it is not when the orientations are drawn uniformly
in angle; that spheres of known radius and number per volume, cut at random, give 4 pi r squared times that
number within 2%; that a built picture of straight lines goes through `measure.measure` and the formula to
the hand-worked value within the error that measure states (a line along a row, a column or a diagonal
reads 5.2% short); that the upper bound counts every class and the lower only the open cracks, each with
two faces; that the command's table equals a hand-made one on built files, writes through the recorder
only with `--record`, refuses a file made with another length, and never opens the stored section's
labels (a stand-in folder without them, and a spy on every file read); that the table on this page is the
command's output on the real results files, byte for byte, where they are present; and that each
expectation in the two tables above carries a source number that the list below defines, or the words "the
project's reading, not checked against a source", and that the named tests follow from the counts. It does
not check that a source says what a cell says: that was read by a person, and each source below is marked
with what of it was read. It does not check that the stereology assumption holds for these cracks.

### Sources of this section

Each was read for the passages named; none is about the stored cell.

1. Birkl, "Diagnosis and Prognosis of Degradation in Lithium-Ion Batteries", doctoral thesis, University
   of Oxford, 2017 (<https://ora.ox.ac.uk/objects/uuid:7d8ccb9c-1469-4209-9995-5871fc908b54>). Read: the
   introduction's three degradation signatures (loss of lithium inventory, loss of active material of each
   electrode), the passages on differential voltage and on the shape of an electrode's voltage curve when
   material is lost, and one passage on gassing and bloated pouches; not the whole thesis.
2. Cai and others, "Kinetically dormant Ni-rich layered cathode during high-voltage operation",
   Advanced Materials 37(14), 2419253, 2025, doi 10.1002/adma.202419253. Read: abstract, introduction and the
   first results section (full text on PubMed Central).
3. Giles and others, "Probing the cause of capacity fade in large-format Li-ion pouch cells through
   multimodal characterization", Advanced Energy and Sustainability Research, 2025, doi
   10.1002/aesr.202500243. Read: the teardown, the discussion and the conclusions on two retired electric-vehicle
   pouch cells.
4. Morali and Erol, "Analysis of electrochemical impedance spectroscopy response for commercial
   lithium-ion batteries: modeling of equivalent circuit elements", Turkish Journal of Chemistry 44(3),
   602-613, 2020, doi 10.3906/kim-1910-72. Read: abstract and the discussion of the fitted circuit.
5. Rieder and others, "Stochastic 3D reconstruction of cracked polycrystalline NMC particles using 2D SEM
   data", arXiv 2410.12020v1, 2024. Read: abstract, introduction and the sections on transport descriptors
   and the simulated particles.
6. Furat and others, "Quantifying the impact of operating temperature on cracking in battery electrodes,
   using super-resolution of microscopy images and stereology", Energy Storage Materials 64, 103036, 2024.
   Read: the section defining the specific surface area of individual particles (the factor 4/pi) and its
   references.
7. Furat and others, "Quantifying the impact of charge rate and number of cycles on structural
   degeneration of Li-ion battery electrodes", Journal of The Electrochemical Society 169, 100541, 2022.
   Read: abstract and discussion.
8. Kiderlen, "Introduction into integral geometry and stereology", Thiele Centre research report 03, Aarhus
   University, 2010. Read: the passage on the Steinhaus estimator of a perimeter.
9. "Surface - region", stereology.info (<https://stereology.info/surface/>). Read: the page, which gives
   S_V = 2 P_L and the isotropy requirement and cites the two textbooks named above.
