# The cell model: a charge, a rest and a discharge, with one added resistance

The stored cell delivered 74% at C/15 and 4% at C/3 of the mean of two fresh cells at the same rate
([label-record.md](label-record.md)). In this model a healthy cell loses about 1% between those two rates when
both follow the same charge. The question this page
belongs to is whether an added resistance, together with a stated way of charging, could produce both
figures, and whether the answer depends on how the cell was charged. **This page does not answer it.**
It describes the model that will be asked, the values it assumes and what was checked. Nothing is scored,
no resistance has been searched for, and no cause of the stored cell's failure is stated or suggested.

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
cell with a nickel-rich cathode, **not** the pouch cell that was imaged), rescaled to a nominal 3.4 Ah by
scaling the electrode width, kept at 25 degrees C. The resistance is the package's own series resistance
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

## Every assumed value

| Value | Used | Where it comes from |
| --- | --- | --- |
| Model and parameter set | DFN, `Chen2020`, isothermal at 25 degrees C | Chosen here; the set is another cell's |
| Nominal capacity | 3.4 Ah (the set's own is 5 Ah; the electrode width is scaled by 0.68) | The paper that describes the dataset gives the stored cell as a 3,400 mAh pouch cell (Tegetmeyer-Kleine and others, arXiv 2608.27162, version 2, and its supplement; cited as in [label-record.md](label-record.md)). The rescaling is by electrode width only (factor 0.68); coating thickness and loading are not varied yet |
| Voltage limits | 2.5 V and 4.2 V, both arguments | The parameter set's own. The set is not valid up to 4.35 V, the real cell's rating, so it is not pushed there |
| Charge current | The discharge's own C-rate, an argument | Assumed. In a healthy cell (no added resistance), charged at the discharge's own rate with no hold it delivers 3.4337 Ah at C/15 and 3.1588 Ah at C/3; charged at C/3 for both it delivers 3.1897 Ah and 3.1588 Ah with no hold, and 3.4430 Ah and 3.4121 Ah with a hold. The charge protocol alone therefore moves the gap between the two rates from about 1% to about 8% in a healthy cell, and how the real cell was charged is not published |
| Hold cut-off | C/20 | Assumed |
| Rest | 1 hour | Assumed |
| Start | Empty: at rest at the lower limit's voltage | Assumed |
| Time limits | Charge and discharge: twice their nominal time; hold: 10 hours | Assumed (the package's own factor of two) |
| Solver | IDAKLU, relative tolerance 1e-4, absolute 1e-6 | The package's defaults |
| Cathode thickness and loading | The set's own; fields exist, other values raise `NotImplementedError` | Not built: a thicker coating changes the capacity, so what "nominal" then means has to be decided first (the loadings to be used are fixed in [`analysis-plan.md`](analysis-plan.md), section 6) |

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
builds afresh and gives the same numbers).

## What was checked and what was not

`tests/test_cell.py` checks, on the model: the loss between C/15 and C/3 of a healthy cell; that the terminal voltage
in the first second of a discharge is lower by current times resistance, within 1 mV (it agrees to better than a
microvolt); that capacity never rises with resistance; the charge with and without a hold; a charge that ends at
once; a run that does not converge; and that the same arguments give the same numbers. It does not check that the
model describes the stored cell, and does not estimate any resistance. The tests need the battery-simulation package
(optional group `cell`); they are skipped, with the reason stated, where it is not installed, as in the automatic run
on GitHub.

`errorbudget cell-timing` still times two discharges from full on the parameter set as it is, and now writes its
file through the results recorder.
