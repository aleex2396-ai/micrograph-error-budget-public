# The cell model: a charge, a rest and a discharge, with one added resistance

The stored cell delivered 74% at C/15 and 4% at C/3 of the mean of two fresh cells at the same rate
([label-record.md](label-record.md)). In this model a healthy cell loses about 1% between those two rates when
both follow the same charge. The question this page
belongs to is whether an added resistance, together with a stated way of charging, could produce both
figures, and whether the answer depends on how the cell was charged. **This page does not answer it.**
It describes the model that will be asked, the values it assumes and what was checked. Nothing is scored,
no resistance has been searched for, and no cause of the stored cell's failure is stated or suggested.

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

**Nothing is scored yet.** The scoring is `cell.lands`, `cell.holds_for_cell` and `cell.score`, which work on
tables of percentages and run no simulation: a resistance lands when the percentage at C/15 is within 69 to 79
and the one at C/3 within 0 to 9, both ends included, compared unrounded, for the same resistance (a missing
percentage does not land); a cell holds when some resistance lands without a hold and none with one; under one
way of charging the prediction holds when at least 15 of the 20 cells hold, and it is met only if it holds under
both ways. The recorded run is made afterwards, from a clean commit.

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
the discharge rate is therefore settled in [`analysis-plan.md`](analysis-plan.md), section 6, where both ways of charging are to be run
and scored.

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
checks the scoring on built tables and the command on a stand-in for the simulation. It does not check that the
model describes the stored cell, and does not estimate any resistance. The tests need the battery-simulation package
(optional group `cell`); they are skipped, with the reason stated, where it is not installed, as in the automatic run
on GitHub.

`errorbudget cell-timing` still times two discharges from full on the parameter set as it is, and now writes its
file through the results recorder.
