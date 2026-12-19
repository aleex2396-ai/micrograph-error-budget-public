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

| Colour | Class | What it is |
| --- | --- | --- |
| Red | in-grain | A crack inside a grain (the dataset calls it intragranular) |
| Green | hairline | A crack along a grain boundary whose faces touch (intergranular, early) |
| Blue | open | A crack along a grain boundary with a visible gap (intergranular, late) |

The words come from the dataset's own files and the project's data page: the class names are in the
dataset's `README.md` (data folder `cracks/data`) and the two grain-boundary descriptions in
[`data.md`](data.md), table "Names used here". **Gap in what is written down:** nothing there says
what an in-grain crack looks like in a picture, how wide a gap must be to count as open rather than
hairline, or where a crack that changes along its length turns from one class to the other. This
page does not invent those; the rules in the next section are a stand-in until they are decided.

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
6. Stop at any time with `q`. Start labelling later continues at the first crop with no label.

## Practice

Do the two practice crops first, with the same steps. Try every key, undo a stroke, start a crop
again, go back and forward. Their labels are thrown away and never used.

## At the end

Write down and hand in with the folder: the date, the time you took (the log
`labelling-log.csv` in the folder records it; do not edit it), and anything you saw before that
could tell you which section a crop is from, or that you recognised.
