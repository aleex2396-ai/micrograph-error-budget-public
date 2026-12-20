# Labelling protocol

For whoever paints the cracks on the crops. About 60 crops, about two and a half hours. The work is
painting each crack in one of three colours on the crop itself, in ImageJ, with the macro
`tools/label-crops.ijm`. Read this page once, do the two practice crops, then start.

## Before you start

Do not open, and do not look at: the key file, any picture of a whole section, any earlier label, or
any other file from the project. You get one folder holding `crop-0001.png`, `crop-0002.png`, and so
on, and a second folder with two practice crops. Label the crops in the order of their numbers.
Never go back to compare one crop with another; use previous (`p`) only to mend a slip on the crop
you have just left.

## The three classes

| Colour | Class | The dataset's name | How this project reads it |
| --- | --- | --- | --- |
| Red | in-grain | `intragranular` | a crack inside a grain |
| Green | hairline | `intergranular_early` | a crack along a grain boundary whose faces still touch |
| Blue | open | `intergranular_late` | a crack along a grain boundary with a visible gap |

The dataset gives these three names and no description. The last column is this project's own reading
(see [`data.md`](data.md), table "Names used here"), not the authors' definition: nothing written down
says how wide a gap must be to count as open, or where a crack that changes along its length turns
from one class to the other. The rules in the next section stand in for that.

## What counts as a crack

The dataset's authors give no description of what a crack looks like. The description below was given to the labeller on 20 December 2026 before the first crop; the labeller had no background in microscopy.

- The light-grey shapes are the solid material: grains. The black around and between separate grains is empty space. Neither is a crack.
- A crack is a thin dark line or a dark gap inside the solid, where the solid has split.
- Red (in-grain): a dark line that cuts into or through one grain, a piece that is otherwise one even grey.
- Green (hairline): a thin dark line along the seam where two grains sit against each other and still touch: a line, not a gap.
- Blue (open): the same kind of seam, pulled apart: a black gap between two faces that would fit back together like pieces of a broken plate.
- Not a crack: black space between grains whose outlines do not match each other; small round black dots; the fine speckle of the picture.

The rule of two matching faces is this project's own (see [`label-record.md`](label-record.md)); the rest is a plain description of the pictures, not a definition from the dataset.

## When unsure

- Not sure a mark is a crack: leave it unpainted.
- Sure it is a crack, not sure of the class: paint the class you think more likely, and write the crop
  number in your notes.
- One pixel carries one class only. Where two cracks cross, the pixel takes the colour painted last.
- A crop with no crack needs nothing painted: press `n`.

## In ImageJ

1. Once: Plugins > Macros > Install..., choose `label-crops.ijm`.
2. Plugins > Macros > Start labelling (or press `s`), then choose the folder. It opens the first crop
   with no label, enlarged. The window title says which crop (for example "crop 17 of 60"), the
   colour and width in use, and the keys.
3. Paint with the pencil: hold the left button down, drag, let go. If the pencil is not chosen, pick
   "Crack pencil" from the `>>` at the right end of the toolbar.
4. Keys: `1` red, `2` green, `3` blue; `w` pencil width 1, 2 or 3 pixels; `u` undo the last stroke;
   `r` start this crop again; `p` previous; `n` next; `q` save and finish.
5. `n` and `p` save the label next to the crop without asking. Do not close the window by hand.
6. Stop at any time with `q`. Start labelling later continues at the first crop with no label. If you
   stop with `q` before a crop is finished, press `p` after starting again to go back to it.
   If that was the last crop, starting again opens crop 1 instead: tell whoever runs the labelling.
7. Press only the keys listed here. Do not use Brightness/Contrast or anything in the Image menu: a
   changed grey makes the label unreadable to the reader.

## Practice

Do the two practice crops first, with the same steps. Try every key, undo a stroke, start a crop
again, go back and forward. Their labels are thrown away and never used.

## At the end

Write down and hand in with the folder: the date, the time you took (the log
`labelling-log.csv` in the folder records it; do not edit it), and anything you saw before that
could tell you which section a crop is from, or that you recognised.
