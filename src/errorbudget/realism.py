"""Can drawn cracks be told from real ones?

A small image classifier is shown 48 px squares, half centred on a real crack and half on a
drawn one, and asked which is which in parts of the section it never saw. 0.5 means it is
guessing; 1.0 means it always knows. Limits fixed before the first run:

* below 0.7: hard to tell apart; use freely;
* 0.7 to 0.9: usable for detection rates only if a segmentation model finds drawn cracks about
  as often as real ones of the same width;
* above 0.9: unfair; do not use until improved.

Three comparisons separate the causes:

* "copied": a real crack's path and widths painted elsewhere. Tests the painting alone.
* "new": path and length generated too. This is what later experiments would use.
* "no_blur": the copied cracks painted without blur. A check on the test itself, which must
  spot these easily.

Real cracks are used only where the same rule of clear surroundings holds as for drawn ones,
so the classifier cannot simply look at the neighbourhood. That limits the result to single,
unbranched cracks away from pores.
"""

import json

import numpy as np
from scipy import ndimage

from errorbudget import cracks
from errorbudget.appearance import Blur, Trace, fit_blur, traces
from errorbudget.implant import Optics, implant
from errorbudget.paths import RESULTS
from errorbudget.place import CLEAR, copy_of, new_crack, place, real_widths, room_around

HALF = 24
FOLDS = 4
NO_BLUR = Blur(0.01, 0.01, 0.0)


def auc(score: np.ndarray, truth: np.ndarray) -> float:
    """Chance that a drawn crack scores above a real one; ties count half."""
    order = np.unique(score, return_inverse=True)[1]
    counts = np.bincount(order)
    rank = (np.cumsum(counts) - (counts - 1) / 2)[order]
    n1, n0 = truth.sum(), (~truth).sum()
    return float((rank[truth].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def square(image: np.ndarray, points: np.ndarray) -> np.ndarray | None:
    y, x = np.rint(points[len(points) // 2]).astype(int)
    cut = image[max(y - HALF, 0) : y + HALF, max(x - HALF, 0) : x + HALF]
    return cut if cut.shape == (2 * HALF, 2 * HALF) else None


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
    local = at - [y0, x0]
    return bool((room[local[:, 0], local[:, 1]] >= CLEAR).all())


def collect(section: str, seed: int = 0) -> tuple[dict[str, dict], dict]:
    """Squares of real and drawn cracks with their fold, kind and mean gap width."""
    rng = np.random.default_rng(seed)
    found = traces(section)
    blur, misfit = fit_blur(found)
    level = np.percentile(cracks.panorama(section)[::9, ::9], 75)
    usable = [t for t in found if np.isfinite(t.gap).mean() >= 0.6 and len(t.points) >= 20]
    places = {}
    sets = {k: {"x": [], "fold": [], "kind": [], "gap": []} for k in ("real", "copied", "new")}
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
        cut = square(places[t.tile].image, t.points)
        if cut is not None and stands_alone(t, places[t.tile].image, labels, level):
            alone.append(t)
            keep("real", cut, t.tile, t.kind, real_widths(t).mean())
    for t in alone:
        where = places[t.tile]
        drawn = copy_of(t, where, rng)
        if drawn is not None:
            for name, optics in (("copied", Optics(blur)), ("no_blur", Optics(NO_BLUR))):
                cut = square(implant(where.image, drawn, optics, rng), drawn.lines[0].points)
                keep(name, cut, t.tile, t.kind, real_widths(t).mean())
        run = float(np.hypot(*np.diff(t.points, axis=0).T).sum())
        drawn = new_crack(t.kind, run, real_widths(t), where, rng)
        if drawn is not None:
            cut = square(implant(where.image, drawn, Optics(blur), rng), drawn.lines[0].points)
            keep("new", cut, t.tile, t.kind, real_widths(t).mean())
    sets = {k: {n: np.array(v) for n, v in d.items()} for k, d in sets.items()}
    about = {
        "blur_px": {"narrow": blur.narrow, "wide": blur.wide, "tail": blur.tail},
        "blur_misfit": misfit,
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
    x, y = torch.from_numpy(x)[:, None], torch.from_numpy(truth)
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
            )
            steps = 40 * max(len(train) // 64, 1)
            weigh = torch.tensor((1 - truth[train]).sum() / truth[train].sum())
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
                logits = net(x[test])[:, 0].numpy()
            score[test] += (logits - logits.mean()) / (logits.std() + 1e-6) / seeds
    return score


def run(seed: int = 0) -> dict:
    """The whole test for every section; writes results/realism.json and the squares."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    report = {}
    for section in cracks.SECTIONS:
        sets, about = collect(section, seed)
        real = sets["real"]
        about["told_apart"] = {}
        for name in ("no_blur", "copied", "new"):
            drawn = sets[name]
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
        report[section] = about
        np.savez_compressed(
            RESULTS / f"realism-{section}.npz",
            **{f"{k}_{n}": v for k, d in sets.items() for n, v in d.items()},
        )
    (RESULTS / "realism.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
