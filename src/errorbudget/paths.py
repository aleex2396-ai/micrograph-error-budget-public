"""Where data and results live, and what a trained model's file is called.

Set ERRORBUDGET_HOME to keep the data and results outside the checkout.
"""

import os
from pathlib import Path

HOME = Path(os.environ.get("ERRORBUDGET_HOME", Path(__file__).resolve().parents[2]))
DATA = HOME / "data"
RAW = DATA / "raw"
RESULTS = HOME / "results"

RETRAINED_NM = (45, 90)
"""The two pixel sizes at which models are trained on coarser images, fixed before any exists."""
RETRAINED_SECTIONS = ("initial", "cycled")
"""The sections held out of those models, one each: the stored section is not one of them."""
RETRAINED_SEED = 0
"""The one seed they are trained with: four models in all."""


def model_name(section: str, seed: int, pixel_nm: float | None = None) -> str:
    """The name, without its ending, of the model trained with `section` held out.

    A model trained at full sharpness is `<section>-seed<seed>`; one trained at a coarser pixel
    size carries the size, `<section>-seed<seed>-<size>nm`. This is the only place a model's name
    is made.
    """
    stem = f"{section}-seed{seed}"
    return stem if pixel_nm is None else f"{stem}-{pixel_nm:g}nm"


def model_file(
    section: str, seed: int = 0, pixel_nm: float | None = None, results: Path | None = None
) -> Path:
    """The file holding that model's weights; its description lies beside it, ending in `.json`."""
    folder = RESULTS if results is None else Path(results)
    return folder / "models" / f"{model_name(section, seed, pixel_nm)}.pt"


def check_retrained(section: str, seed: int, pixel_nm: float | None) -> None:
    """Refuse to train at a coarser pixel size anything but the four models fixed in advance."""
    if pixel_nm is None:
        return
    if pixel_nm not in RETRAINED_NM:
        sizes = " and ".join(str(n) for n in RETRAINED_NM)
        raise ValueError(f"the pixel sizes trained at are fixed: {sizes} nm, not {pixel_nm:g}")
    if section not in RETRAINED_SECTIONS:
        raise ValueError(
            f"at a coarser pixel size only {' and '.join(RETRAINED_SECTIONS)} are held out, "
            f"not {section}: the stored section is not one of the four models"
        )
    if seed != RETRAINED_SEED:
        raise ValueError(
            f"at a coarser pixel size only seed {RETRAINED_SEED} is trained, not {seed}"
        )
