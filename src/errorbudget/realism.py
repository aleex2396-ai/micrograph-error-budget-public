"""Can drawn cracks be told from real ones?

A small image classifier is shown 48 px squares, half centred on a real crack and half on a
drawn one, and asked which is which in parts of the section it never saw. 0.5 means it is
guessing; 1.0 means it always knows. Limits fixed before the first run:

* below 0.7: hard to tell apart; use freely;
* 0.7 to 0.9: usable for detection rates only if a segmentation model finds drawn cracks about
  as often as real ones of the same width;
* above 0.9: unfair; do not use until improved.

Three comparisons separate the causes:

* "copied": a real crack's path and widths painted elsewhere, seen through a 20 px window that
  shows its middle and not its ends. Tests the painting alone.
* "new": path generated too, running from one dark spot to another, seen in the full square.
  This is what later experiments would use.
* "no_blur": the copied cracks painted without blur, in the 20 px window. A check on the test
  itself, which must spot these easily.

Real and drawn cracks are used under one rule, so the classifier cannot simply look at the
neighbourhood: the middle of the crack has 8 px clear of other labels and dark spots, its ends
may touch anything.

What was tried first is in docs/drawn-cracks.md: that version scored 0.99 and failed. It was
improved by looking at the sections "initial" and "cycled" only; "stored" was run once, at the end.
"""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy import ndimage

from errorbudget import cracks, paths
from errorbudget.appearance import Blur, Look, Trace, traces
from errorbudget.implant import implant
from errorbudget.place import (
    CLEAR,
    PLAIN,
    copy_of,
    fits,
    is_plain,
    match_look,
    place,
    real_widths,
    room_around,
    rooted_crack,
)
from errorbudget.record import _stamp, place_without_replacing, recorded

HALF = 24
SMALL = 10
MIDDLE = 10
FOLDS = 4
NO_BLUR = Blur(0.01, 0.01, 0.0)


def auc(score: np.ndarray, truth: np.ndarray) -> float:
    """Chance that a drawn crack scores above a real one; ties count half."""
    order = np.unique(score, return_inverse=True)[1]
    counts = np.bincount(order)
    rank = (np.cumsum(counts) - (counts - 1) / 2)[order]
    n1, n0 = truth.sum(), (~truth).sum()
    return float((rank[truth].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def square(
    image: np.ndarray, points: np.ndarray, rng: np.random.Generator, half: int = HALF
) -> np.ndarray | None:
    """A window on the middle of a crack, placed by one rule for real and drawn cracks.

    The window is centred on the darkest spot near the middle of the line, then shifted at
    random by up to 2 px, so that its position says nothing about where the line came from.
    """
    y, x = np.rint(points[len(points) // 2]).astype(int)
    near = image[y - 10 : y + 11, x - 10 : x + 11].astype(np.float32)
    if near.shape != (21, 21):
        return None
    dark = ndimage.gaussian_filter(near, 1.0)[6:15, 6:15]
    move = np.array(np.unravel_index(dark.argmin(), dark.shape)) - 4 + rng.integers(-2, 3, 2)
    y, x = y + move[0], x + move[1]
    cut = image[max(y - half, 0) : y + half, max(x - half, 0) : x + half]
    return cut if cut.shape == (2 * half, 2 * half) else None


def stands_alone(trace: Trace, image: np.ndarray, labels: np.ndarray, level: float) -> bool:
    """The rule for drawn cracks, applied to a real one with the crack itself set aside."""
    own = np.zeros(labels.shape, bool)
    at = np.rint(trace.points).astype(int)
    y0, x0 = np.maximum(at.min(0) - 30, 0)
    y1, x1 = at.max(0) + 31
    box = (slice(y0, y1), slice(x0, x1))
    own[at[:, 0], at[:, 1]] = True
    near = ndimage.distance_transform_edt(~own[box]) <= 6
    rest = np.where(near, level, image[box])
    room = room_around(rest, labels[box] & ~near, level)
    local = (at - [y0, x0])[max(len(at) // 2 - MIDDLE, 0) : len(at) // 2 + MIDDLE]
    return bool((room[local[:, 0], local[:, 1]] >= CLEAR).all())


def collect(section: str, seed: int = 0) -> tuple[dict[str, dict], dict]:
    """Squares of real and drawn cracks with their fold, kind and mean gap width."""
    rng = np.random.default_rng(seed)
    found, look = traces(section)
    look = match_look(found, look)
    found = [replace(t, gap=look.width(t.dark)) for t in found]
    blur, sharp = look.blur, Look(NO_BLUR, look.black)
    level = np.percentile(cracks.panorama(section)[::9, ::9], 75)
    usable = [t for t in found if np.isfinite(t.gap).mean() >= PLAIN and len(t.points) >= 26]
    places = {}
    sets = {
        k: {"x": [], "fold": [], "kind": [], "gap": []}
        for k in ("real", "real_small", "copied", "new")
    }
    sets["no_blur"] = {"x": [], "fold": [], "kind": [], "gap": []}

    def keep(name, cut, tile, kind, gap):
        sets[name]["x"].append(cut)
        sets[name]["fold"].append(tile.col // 2 * FOLDS // (cracks.COLUMNS // 2))
        sets[name]["kind"].append(kind)
        sets[name]["gap"].append(gap)

    spots = {t.tile for t in usable}
    for tile in spots:
        places[tile] = place(tile)
    alone = []
    for t in usable:
        labels = cracks.tile_mask(t.tile).any(0)
        cut = square(places[t.tile].image, t.points, rng)
        if cut is not None and stands_alone(t, places[t.tile].image, labels, level):
            alone.append(t)
            gap = real_widths(t).mean()
            keep("real", cut, t.tile, t.kind, gap)
            small = square(places[t.tile].image, t.points, rng, SMALL)
            keep("real_small", small, t.tile, t.kind, gap)
    for t in alone:
        where = places[t.tile]
        for _ in range(20):
            drawn = copy_of(t, where, rng, MIDDLE)
            if drawn is not None and is_plain(where.image, drawn.lines[0].points):
                break
        if drawn is not None:
            for name, style in (("copied", look), ("no_blur", sharp)):
                made = implant(where.image, drawn, style, rng)
                cut = square(made, drawn.lines[0].points, rng, SMALL)
                keep(name, cut, t.tile, t.kind, real_widths(t).mean())
        for _ in range(20):
            drawn = rooted_crack(t.kind, real_widths(t), where, rng)
            if drawn is None or not fits(drawn.lines[0].points, where.room, MIDDLE):
                continue
            if not is_plain(where.image, drawn.lines[0].points):
                continue
            made = implant(where.image, drawn, look, rng)
            cut = square(made, drawn.lines[0].points, rng)
            if cut is None:
                continue
            keep("new", cut, t.tile, t.kind, real_widths(t).mean())
            break
    sets = {k: {n: np.array(v) for n, v in d.items()} for k, d in sets.items()}
    about = {
        "blur_px": {"narrow": blur.narrow, "wide": blur.wide, "tail": blur.tail},
        "black_level": look.black,
        "profile_misfit": look.misfit,
        "runs": len(found),
        "measurable": len(usable),
        "standing_alone": len(alone),
        "by_kind": {k: int(sum(t.kind == k for t in alone)) for k in cracks.CLASSES},
        "median_gap_px": {
            k: round(float(np.median([real_widths(t).mean() for t in usable if t.kind == k])), 2)
            for k in cracks.CLASSES
        },
    }
    return sets, about


def classify(real: dict, drawn: dict, seeds: int = 3) -> np.ndarray:
    """Held-out scores for real then drawn squares, averaged over a few trainings."""
    import torch
    from torch import nn

    x = np.concatenate([real["x"], drawn["x"]]).astype(np.float32)
    x = (x - np.median(x, (1, 2), keepdims=True)) / 50
    truth = np.r_[np.zeros(len(real["x"])), np.ones(len(drawn["x"]))].astype(np.float32)
    fold = np.r_[real["fold"], drawn["fold"]]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    x, y = torch.from_numpy(x)[:, None].to(device), torch.from_numpy(truth).to(device)
    score = np.zeros(len(x))
    for seed in range(seeds):
        for held in np.unique(fold):
            torch.manual_seed(seed)
            train = np.flatnonzero(fold != held)
            test = np.flatnonzero(fold == held)

            def block(a, b, step):
                conv = nn.Conv2d(a, b, 3, step, 1, bias=False)
                return nn.Sequential(conv, nn.BatchNorm2d(b), nn.ReLU())

            net = nn.Sequential(
                block(1, 24, 1),
                block(24, 24, 1),
                block(24, 48, 2),
                block(48, 48, 1),
                block(48, 96, 2),
                block(96, 96, 1),
                nn.AdaptiveAvgPool2d(1),
                nn.Flatten(),
                nn.Dropout(0.3),
                nn.Linear(96, 1),
            ).to(device)
            steps = 40 * max(len(train) // 64, 1)
            weigh = torch.tensor((1 - truth[train]).sum() / truth[train].sum(), device=device)
            lossy = nn.BCEWithLogitsLoss(pos_weight=weigh)
            tune = torch.optim.AdamW(net.parameters(), 3e-3, weight_decay=1e-2)
            plan = torch.optim.lr_scheduler.OneCycleLR(tune, 3e-3, total_steps=steps)
            pick = np.random.default_rng(seed)
            net.train()
            for _ in range(steps):
                i = pick.choice(train, 64)
                batch = torch.rot90(x[i], int(pick.integers(4)), (2, 3))
                if pick.integers(2):
                    batch = batch.flip(3)
                tune.zero_grad()
                lossy(net(batch)[:, 0], y[i]).backward()
                tune.step()
                plan.step()
            net.eval()
            with torch.no_grad():
                logits = net(x[test])[:, 0].cpu().numpy()
            score[test] += (logits - logits.mean()) / (logits.std() + 1e-6) / seeds
    return score


def _test(section: str, seed: int, folder: Path) -> dict:
    """One section's test: what is told apart, as the record's result; the squares it was shown
    are written beside it, as `realism-<section>.npz`."""
    sets, about = collect(section, seed)
    about["told_apart"] = {}
    for name in ("no_blur", "copied", "new"):
        drawn = sets[name]
        real = sets["real" if name == "new" else "real_small"]
        score = classify(real, drawn)
        truth = np.r_[np.zeros(len(real["x"]), bool), np.ones(len(drawn["x"]), bool)]
        kind = np.r_[real["kind"], drawn["kind"]]
        rng = np.random.default_rng(0)
        draws = [rng.integers(len(score), size=len(score)) for _ in range(500)]
        spread = np.percentile([auc(score[i], truth[i]) for i in draws], [2.5, 97.5])
        about["told_apart"][name] = {
            "drawn": len(drawn["x"]),
            "auc": auc(score, truth),
            "auc_95": spread.tolist(),
            "auc_by_kind": {
                k: auc(score[kind == k], truth[kind == k])
                for k in cracks.CLASSES
                if min((truth & (kind == k)).sum(), (~truth & (kind == k)).sum()) >= 20
            },
        }
        print(section, name, json.dumps(about["told_apart"][name]), flush=True)
    partial = folder / f"realism-{section}.npz.partial"
    with open(partial, "wb") as stream:
        np.savez_compressed(
            stream, **{f"{k}_{n}": v for k, d in sets.items() for n, v in d.items()}
        )
    # squares that appeared while this run worked are set aside too, never replaced
    place_without_replacing(
        partial, folder / f"realism-{section}.npz", lambda: _set_squares_aside(section, folder)
    )
    return about


def _set_squares_aside(section: str, folder: Path) -> None:
    """Move the squares of an earlier run of the section to a name of its own, with the time stamp
    its record is set aside under (`record.recorded`), so that the two stay together."""
    squares = folder / f"realism-{section}.npz"
    if not squares.exists():
        return
    first = folder / f"realism-{section}.json"
    stamp = _stamp(first if first.exists() else squares)
    kept, count = squares.with_name(f"realism-{section}.{stamp}.npz"), 1
    while kept.exists():
        count += 1
        kept = squares.with_name(f"realism-{section}.{stamp}-{count}.npz")
    squares.rename(kept)


def run(sections: list[str], seed: int = 0) -> dict:
    """The whole test. Each section's result is written through the recorder (`record.recorded`)
    as `results/realism-<section>.json`, and its squares as `realism-<section>.npz`; an earlier
    file of either name is set aside, not replaced. A section that fails leaves its record, with
    exit code 1 and no result, and the failure is raised."""
    folder = paths.RESULTS  # looked up now, when the files are written
    folder.mkdir(parents=True, exist_ok=True)
    command = ["errorbudget", "realism", *sections]
    report = {}
    for section in sections:
        _set_squares_aside(section, folder)
        done = recorded(
            f"realism-{section}", command, lambda s=section: _test(s, seed, folder), folder
        )
        report[section] = done["result"]
    return report
