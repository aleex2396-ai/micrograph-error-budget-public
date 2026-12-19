"""Rebuild the label fixture by running ImageJ on built crops through tools/label-crops.ijm.

Not part of the test suite: the tests read the committed files and never start ImageJ. Run it by
hand when the macro's painting changes:

    python tests/imagej_fixture/make_fixture.py D:/ImageJ

The argument is the folder that holds ij.jar and jre/ (ImageJ 1.46r was used). The macro is run in
batch mode with a plan that does what a person does with the keys and the pencil. It writes the
three labels and labelling-log.csv next to the crops, and the files are copied here.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
MACRO = HERE.parents[1] / "tools" / "label-crops.ijm"
SIZE = 64

# Crop 1: a red stroke (width 2, the start), a green one (width 3), a blue one (width 1), then a
# stroke that is undone. Crop 2 is left unpainted. Crop 3: a red stroke, start again, a blue
# stroke; then back to crop 2 and on to crop 3 again, which shows its saved label.
PLAN = """folder {folder}
show
colour 1
down 5 5
move 50 5
colour 2
width
down 10 20
move 10 40
colour 3
width
down 30 30
move 55 55
colour 1
down 60 10
move 60 12
undo
pixel 61 11
pixel 31 31
show
next
show
next
colour 1
down 20 20
move 30 30
again
colour 3
down 40 40
move 50 40
prev
show
next
show
pixel 45 40
finish
"""


def crops() -> list[np.ndarray]:
    row, col = np.mgrid[0:SIZE, 0:SIZE]
    ramp = (4 * (row + col)).clip(0, 255)  # runs from 0 to 252: dark and bright greys
    texture = ((row // 8 + col // 8) % 2) * 3  # faint blocks
    return [
        (ramp + texture).clip(0, 255).astype(np.uint8),
        (255 - ramp // 2 - texture).astype(np.uint8),
        np.full((SIZE, SIZE), 230, np.uint8),
    ]


def main(imagej: Path) -> None:
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch) / "crops"
        work.mkdir()
        for number, pixels in enumerate(crops(), start=1):
            Image.fromarray(pixels).save(work / f"crop-{number:04d}.png")
        plan = Path(scratch) / "plan.txt"
        plan.write_text(PLAN.format(folder=work.as_posix()), encoding="utf-8")
        java = imagej / "jre" / "bin" / "java"
        command = [str(java), "-jar", str(imagej / "ij.jar"), "-batch", str(MACRO), str(plan)]
        # The old Java that ships with this ImageJ crashes on the way out after it has written a
        # PNG, on this laptop: the process may end with a crash code or hang until it is stopped.
        # The work is done by then, so what counts is that the macro reached the end of the plan.
        try:
            done = subprocess.run(command, capture_output=True, text=True, timeout=60, cwd=scratch)
            printed, code = done.stdout, done.returncode
        except subprocess.TimeoutExpired as stopped:
            printed, code = stopped.stdout or "", "stopped after 60 s"
            if isinstance(printed, bytes):
                printed = printed.decode()
        print(printed)
        if "plan finished" not in printed:
            raise SystemExit(f"the plan did not finish (ImageJ ended with {code})")
        for kept in sorted(work.iterdir()):
            shutil.copy(kept, HERE / kept.name)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
