"""Does a segmentation model find drawn cracks as often as real ones of the same width?

The model never saw the section. A crack counts as found where the model marks any crack class
within 3 px of its centre line, and the share of the line found is averaged over cracks. Three
readings per gap width: real cracks, drawn ones, and the same drawn lines before anything was
drawn there, which shows how often a hit is luck.

Real cracks are here only because somebody, helped by an earlier model, labelled them, so they
lean towards the easy ones. A somewhat lower rate on drawn cracks would be no surprise.
"""

import json
from dataclasses import replace

import numpy as np
import torch
from scipy import ndimage

from errorbudget import cracks
from errorbudget.appearance import traces
from errorbudget.implant import implant
from errorbudget.paths import RESULTS, model_file
from errorbudget.place import copy_of, match_look, particle_level, place, real_widths, rooted_crack
from errorbudget.realism import MIDDLE, stands_alone
from errorbudget.train import UNet, predict

WIDTHS = (0.0, 1.5, 2.5, 4.0, 99.0)


def found_share(marked: np.ndarray, points: np.ndarray) -> float:
    """Share of the middle of a line lying within 3 px of a marked pixel."""
    at = np.rint(points).astype(int)
    at = at[max(len(at) // 2 - MIDDLE, 0) : len(at) // 2 + MIDDLE]
    near = ndimage.binary_dilation(marked, iterations=3)
    return float(near[at[:, 0], at[:, 1]].mean())


def run(section: str, seed: int = 0) -> dict:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    net = UNet(pretrained=False).to(device)
    net.load_state_dict(torch.load(model_file(section, seed, results=RESULTS), device))
    rng = np.random.default_rng(seed)
    found, look = traces(section)
    look = match_look(found, look)
    found = [replace(t, gap=look.width(t.dark)) for t in found]
    level = particle_level(section)
    rows = []
    by_tile: dict = {}
    for t in found:
        if np.isfinite(t.gap).mean() >= 0.6 and len(t.points) >= 26:
            by_tile.setdefault(t.tile, []).append(t)

    def marked(image):
        return (predict(net, image, section) > 0.5).any(0)

    for tile, here in by_tile.items():
        where = place(tile)
        labels = cracks.tile_mask(tile).any(0)
        plain = marked(where.image)
        for t in here:
            if not stands_alone(t, where.image, labels, level):
                continue
            widths = real_widths(t)
            gap = float(widths.mean())
            rows.append(("real", t.kind, gap, found_share(plain, t.points)))
            for name, drawn in (
                ("copied", copy_of(t, where, rng, MIDDLE)),
                ("new", rooted_crack(t.kind, widths, where, rng)),
            ):
                if drawn is None:
                    continue
                line = drawn.lines[0].points
                rows.append((f"{name}, undrawn", t.kind, gap, found_share(plain, line)))
                seen = marked(implant(where.image, drawn, look, rng))
                rows.append((name, t.kind, gap, found_share(seen, line)))
    report = {"section": section, "seed": seed, "rates": {}}
    gaps = np.array([r[2] for r in rows])
    which = np.array([r[0] for r in rows])
    share = np.array([r[3] for r in rows])
    for name in dict.fromkeys(which):
        for low, high in [*zip(WIDTHS[:-1], WIDTHS[1:], strict=True), (0.0, 99.0)]:
            pick = (which == name) & (gaps >= low) & (gaps < high)
            if pick.sum():
                about = {"cracks": int(pick.sum()), "found": round(float(share[pick].mean()), 3)}
                about["error"] = round(float(share[pick].std() / np.sqrt(pick.sum())), 3)
                report["rates"].setdefault(name, {})[f"{low:g} to {high:g} px"] = about
    (RESULTS / f"detect-{section}.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(json.dumps(report, indent=1))
    return report
