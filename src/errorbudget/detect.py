"""Does a segmentation model find drawn cracks as often as real ones of the same width?

The model never saw the section. A crack counts as found where the model marks any crack class
within 3 px of its centre line, and the share of the line found is averaged over cracks. Three
readings per gap width: real cracks, drawn ones, and the same drawn lines before anything was
drawn there, which shows how often a hit is luck.

Real cracks are here only because somebody, helped by an earlier model, labelled them, so they
lean towards the easy ones. A somewhat lower rate on drawn cracks would be no surprise.
"""

import json

import numpy as np
import torch

from errorbudget import cracks, paths
from errorbudget.appearance import traces
from errorbudget.detection import (  # noqa: F401  (WIDTHS and found_share were defined here)
    WIDTHS,
    draw_cracks,
    found_share,
    near_to,
    prepare,
    rates,
    shares,
)
from errorbudget.paths import model_file
from errorbudget.place import match_look, particle_level, place
from errorbudget.realism import stands_alone
from errorbudget.record import recorded
from errorbudget.train import UNet, predict


def _read(section: str, seed: int) -> dict:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    net = UNet(pretrained=False).to(device)
    net.load_state_dict(torch.load(model_file(section, seed), device))
    rng = np.random.default_rng(seed)
    ready = prepare(section, traces, match_look, particle_level)
    rows = []

    def marked(image):
        return (predict(net, image, section) > 0.5).any(0)

    for tile, here in ready.by_tile.items():
        where = place(tile)
        labels = cracks.tile_mask(tile).any(0)
        plain = near_to(marked(where.image))
        alone = [t for t in here if stands_alone(t, where.image, labels, ready.level)]
        for crack in draw_cracks(alone, where, ready.look, rng):
            near = {name: near_to(marked(image)) for name, (_, image) in crack.drawn.items()}
            for name, share in shares(crack, plain, near).items():
                rows.append((name, crack.kind, crack.gap, share))
    return {"section": section, "seed": seed, "rates": rates(rows)}


def run(section: str, seed: int = 0) -> dict:
    """Read the section with the model that never saw it; write `detect-<section>.json` through
    the recorder (`record.recorded`) and return the report, which is the record's result. A run
    that fails still leaves its record, with exit code 1 and no result."""
    folder = paths.RESULTS  # looked up now, when the file is written
    done = recorded(
        f"detect-{section}",
        ["errorbudget", "detect", section],
        lambda: _read(section, seed),
        folder,
    )
    print(json.dumps(done["result"], indent=1))
    return done["result"]
