"""Train a crack segmentation model with one whole section held out, and time it.

The network is a U-Net on an ImageNet-trained ResNet-50, both openly licensed. The held-out
section is never used to choose anything: the last weights are kept, and the scores noted along
the way only show how training went.
"""

import json
import time
from functools import cache
from pathlib import Path
from typing import NamedTuple

import numpy as np
import timm
import torch
from torch import nn
from torch.nn import functional as F

from errorbudget import cracks, paths
from errorbudget.crops import _file_hash
from errorbudget.degrade import coarsen, coarsen_mask
from errorbudget.paths import check_retrained, model_name
from errorbudget.place import particle_level
from errorbudget.record import _stamp, place_without_replacing, recorded

NO_CARD = "no graphics card found; training on the processor would take days"
ENCODER = "resnet50.a1_in1k"
CROP = 512
ALIGN = 32


class UNet(nn.Module):
    def __init__(self, pretrained: bool = True, encoder: str = ENCODER):
        super().__init__()
        self.encoder = timm.create_model(
            encoder, pretrained=pretrained, features_only=True, in_chans=1
        )
        deep = self.encoder.feature_info.channels()
        widths = [256, 128, 64, 48]
        self.steps = nn.ModuleList()
        below = deep[-1]
        for skip, width in zip(reversed(deep[:-1]), widths, strict=True):
            self.steps.append(_two(below + skip, width))
            below = width
        self.last = nn.Sequential(_two(below + 1, 32), nn.Conv2d(32, 3, 1))

    def forward(self, x):
        levels = self.encoder(x)
        y = levels[-1]
        for skip, step in zip(reversed(levels[:-1]), self.steps, strict=True):
            y = step(torch.cat([F.interpolate(y, size=skip.shape[-2:], mode="bilinear"), skip], 1))
        return self.last(torch.cat([F.interpolate(y, size=x.shape[-2:], mode="bilinear"), x], 1))


def _two(a: int, b: int) -> nn.Sequential:
    parts = []
    for i, o in ((a, b), (b, b)):
        parts += [nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(True)]
    return nn.Sequential(*parts)


@cache
def _level(section: str) -> np.float32:
    return np.float32(particle_level(section))


def standard(image: np.ndarray, section: str) -> np.ndarray:
    """Grey levels shifted so every section's particles sit at the same brightness."""
    return (image.astype(np.float32) / _level(section) - np.float32(0.6)) / np.float32(0.35)


def loss(out: torch.Tensor, truth: torch.Tensor) -> torch.Tensor:
    flat = F.binary_cross_entropy_with_logits(out, truth)
    p = torch.sigmoid(out.float())
    both = (p * truth).sum((0, 2, 3))
    return flat + 1 - ((2 * both + 1) / (p.sum((0, 2, 3)) + truth.sum((0, 2, 3)) + 1)).mean()


def _coarse_tile(tile: cracks.Tile, pixel_nm: float) -> tuple[np.ndarray, np.ndarray]:
    """The tile's image and labels at pixels of `pixel_nm`: the image averaged (not rounded), each
    class's label averaged and marked where at least half is (`degrade.coarsen_mask`)."""
    factor = pixel_nm / cracks.SECTIONS[tile.section].nm_per_px
    return coarsen(cracks.tile_image(tile), factor, "average"), coarsen_mask(
        cracks.tile_mask(tile), factor, "average"
    )


def training_tile(
    tile: cracks.Tile, pixel_nm: float | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """The image and the labels the trainer sees for one labelled tile.

    At full sharpness (`pixel_nm` None) the image with the section's grey levels shifted to the
    standard (`standard`) and the labels as published. At a coarser pixel size both are made coarser
    first, so the trainer is fed images and labels of the same smaller side.
    """
    if pixel_nm is None:
        return standard(cracks.tile_image(tile), tile.section), cracks.tile_mask(tile)
    image, mask = _coarse_tile(tile, pixel_nm)
    return standard(image, tile.section), mask


class Prepared(NamedTuple):
    """Every training tile as the trainer sees it, and what was done to it."""

    images: list[np.ndarray]
    masks: list[np.ndarray]
    crop: int
    """The side, in pixels, of the crops drawn: `CROP`, unless a tile is smaller."""
    about: dict
    """For a coarser pixel size: what the labels lost (see `_loss`); empty at full sharpness."""


def _loss(sections: list[str], pixel_nm: float, tiles: list[cracks.Tile], masks: list) -> dict:
    """How many labelled pixels of each class the coarse labels hold against the sharp ones.

    Counted over every training tile, which the trainer draws from. A coarse pixel stands for
    `factor` squared sharp ones, so the share kept is the coarse count times that over the sharp
    count; a crack narrower than half a coarse pixel is not in the coarse labels and lowers it.
    """
    sharp = dict.fromkeys(cracks.CLASSES, 0)
    coarse = dict.fromkeys(cracks.CLASSES, 0)
    as_sharp = dict.fromkeys(cracks.CLASSES, 0.0)
    for tile, mask in zip(tiles, masks, strict=True):
        factor = pixel_nm / cracks.SECTIONS[tile.section].nm_per_px
        for name, whole, here in zip(
            cracks.CLASSES, cracks.tile_mask(tile).sum((1, 2)), mask.sum((1, 2)), strict=True
        ):
            sharp[name] += int(whole)
            coarse[name] += int(here)
            as_sharp[name] += int(here) * factor**2
    return {
        "pixel_nm": float(pixel_nm),
        "factor": {s: pixel_nm / cracks.SECTIONS[s].nm_per_px for s in sections},
        "labelled_pixels": {
            "full_sharpness": sharp,
            "coarse": coarse,
            "coarse_as_full_sharpness_pixels": as_sharp,
            "share_kept": {
                n: round(as_sharp[n] / sharp[n], 4) if sharp[n] else None for n in cracks.CLASSES
            },
        },
    }


def crop_side(sides: list[int]) -> int:
    """The side of the crops drawn from tiles of these sides: `CROP`, or where the smallest tile is
    smaller the largest multiple of `ALIGN` that fits inside it.

    `ALIGN` is the network's total stride, 32 (five halvings of the encoder, from
    `UNet.encoder.feature_info.reduction()`). The decoder resizes each level to the size of the one
    above it, so any side runs, but with a multiple of 32 every level is exactly half the one above
    and the resizing only doubles.
    """
    side = min(CROP, *sides) // ALIGN * ALIGN
    if side < ALIGN:
        raise ValueError(f"a tile of {min(sides)} pixels is too small to cut a crop from")
    return side


def prepare(sections: list[str], pixel_nm: float | None = None) -> Prepared:
    """Load every labelled tile of the sections as the trainer sees it (`training_tile`).

    The crop is `crop_side` of the tiles' sides: 512 at full sharpness, and where a coarse tile is
    smaller (506 to 509 pixels a side at 45 nm, 253 or 254 at 90 nm) the largest multiple of 32
    that fits, 480 and 224 on the real tiles. Crops are drawn at random positions inside the tile.
    """
    every = [t for s in sections for t in cracks.tiles(s)]
    seen = [training_tile(t, pixel_nm) for t in every]
    images = [image for image, _ in seen]
    masks = [mask for _, mask in seen]
    crop = crop_side([image.shape[0] for image in images])
    about = {} if pixel_nm is None else _loss(sections, pixel_nm, every, masks)
    return Prepared(images, masks, crop, about)


def batches(
    sections: list[str],
    size: int,
    seed: int,
    pixel_nm: float | None = None,
    prepared: Prepared | None = None,
):
    """Endless random crops, turned, mirrored and with brightness and contrast varied.

    At a coarser pixel size (`pixel_nm`) the tiles and their labels are first made coarser.
    `prepared` is the result of `prepare` for these sections, if the caller already has it.
    """
    rng = np.random.default_rng(seed)
    if prepared is None:
        prepared = prepare(sections, pixel_nm)
    images, masks, crop, _ = prepared
    while True:
        x, y = [], []
        for i in rng.integers(len(images), size=size):
            r, c = rng.integers(images[i].shape[0] - crop + 1, size=2)
            box = (slice(r, r + crop), slice(c, c + crop))
            turn, flip = int(rng.integers(4)), bool(rng.integers(2))
            a = np.rot90(images[i][box], turn)
            b = np.rot90(masks[i][(slice(None), *box)], turn, (1, 2))
            if flip:
                a, b = a[:, ::-1], b[:, :, ::-1]
            x.append(a * rng.uniform(0.8, 1.2) + rng.uniform(-0.3, 0.3))
            y.append(b)
        yield (
            torch.from_numpy(np.stack(x)[:, None].astype(np.float32)),
            torch.from_numpy(np.stack(y).astype(np.float32)),
        )


@torch.no_grad()
def predict(net: nn.Module, image: np.ndarray, section: str) -> np.ndarray:
    """Probability of each class for one tile."""
    net.eval()
    where = next(net.parameters()).device
    x = torch.from_numpy(standard(image, section))[None, None].to(where)
    with torch.autocast(where.type, enabled=where.type == "cuda"):
        out = net(x)
    return torch.sigmoid(out.float())[0].cpu().numpy()


def score(net: nn.Module, section: str, pixel_nm: float | None = None) -> dict:
    """Dice and area ratio on the section's tiles that do not overlap.

    A model trained at a coarser pixel size (`pixel_nm`) is scored on the section's tiles made
    coarser to that size, against the labels made coarser as in training.
    """
    both, ours, theirs = np.zeros(4), np.zeros(4), np.zeros(4)
    for tile in cracks.tiles(section):
        if tile.row % 2 or tile.col % 2:
            continue
        if pixel_nm is None:
            image, truth = cracks.tile_image(tile), cracks.tile_mask(tile)
        else:
            image, truth = _coarse_tile(tile, pixel_nm)
        guess = predict(net, image, section) > 0.5
        guess = np.concatenate([guess, guess.any(0)[None]])
        truth = np.concatenate([truth, truth.any(0)[None]])
        both += (guess & truth).sum((1, 2))
        ours += guess.sum((1, 2))
        theirs += truth.sum((1, 2))
    names = [*cracks.CLASSES, "any"]
    return {
        "dice": dict(zip(names, (2 * both / (ours + theirs)).round(3).tolist(), strict=True)),
        "area_ratio": dict(zip(names, (ours / theirs).round(3).tolist(), strict=True)),
    }


def train(
    held_out: str,
    steps: int = 6000,
    batch: int = 6,
    seed: int = 0,
    looks: int = 6,
    pixel_nm: float | None = None,
) -> tuple[nn.Module, dict]:
    """Train with `held_out` held out. With `pixel_nm`, on images and labels made coarser to it.

    Only the four models fixed in advance may be trained at a coarser pixel size (see
    `paths.check_retrained`). Everything else is as at full sharpness, the crop aside: a crop is
    `CROP` pixels, or where a coarse tile is smaller the largest multiple of 32 that fits
    (`crop_side`).
    """
    check_retrained(held_out, seed, pixel_nm)
    if not torch.cuda.is_available():
        raise RuntimeError(NO_CARD)
    torch.manual_seed(seed)
    device = torch.device("cuda")
    net = UNet().to(device)
    tune = torch.optim.AdamW(net.parameters(), 4e-4, weight_decay=1e-2)
    plan = torch.optim.lr_scheduler.OneCycleLR(tune, 4e-4, total_steps=steps, pct_start=0.1)
    scaler = torch.amp.GradScaler()
    sections = [s for s in cracks.SECTIONS if s != held_out]
    prepared = prepare(sections, pixel_nm)
    source = batches(sections, batch, seed, prepared=prepared)
    log, training = [], 0.0
    start = time.perf_counter()
    for step in range(1, steps + 1):
        net.train()
        x, y = next(source)
        if step == 1:
            start = time.perf_counter()
        with torch.autocast("cuda"):
            wrong = loss(net(x.to(device)), y.to(device))
        tune.zero_grad()
        scaler.scale(wrong).backward()
        scaler.step(tune)
        scaler.update()
        plan.step()
        if step % max(steps // looks, 1) == 0 or step == steps:
            training += time.perf_counter() - start
            line = {
                "step": step,
                "minutes": round(training / 60, 1),
                "loss": round(wrong.item(), 3),
            }
            line.update(score(net, held_out, pixel_nm))
            log.append(line)
            print(json.dumps(line), flush=True)
            start = time.perf_counter()
    about = {
        "held_out": held_out,
        "encoder": ENCODER,
        "steps": steps,
        "batch": batch,
        "crop": prepared.crop,
        "seed": seed,
        "card": torch.cuda.get_device_name(),
        "seconds_per_step": round(training / steps, 3),
        "training_minutes": round(training / 60, 1),
        "peak_memory_GB": round(torch.cuda.max_memory_reserved() / 2**30, 2),
        **prepared.about,
        "log": log,
    }
    return net, about


def _set_weights_aside(weights: Path) -> None:
    """Move an earlier weights file to a name of its own, with the time stamp its description is
    set aside under (`record.recorded`), so that the two stay together. Nothing is deleted."""
    if not weights.exists():
        return
    described = weights.with_suffix(".json")
    stamp = _stamp(described if described.exists() else weights)
    kept, count = weights.with_name(f"{weights.stem}.{stamp}.pt"), 1
    while kept.exists():
        count += 1
        kept = weights.with_name(f"{weights.stem}.{stamp}-{count}.pt")
    weights.rename(kept)


def run(held_out: str, steps: int, batch: int, seed: int, pixel_nm: float | None = None) -> dict:
    """Train, keep the weights as `models/<name>.pt` and write the description through the
    recorder (`record.recorded`) as `models/<name>.json`; return the description, which is the
    record's result. It holds the SHA-256 of the weights (`weights`).

    An earlier weights file of the name and its record are set aside together, never replaced, and
    a run that fails leaves its record, with exit code 1 and no result, and no weights. Without a
    graphics card it refuses before anything is set aside.
    """
    check_retrained(held_out, seed, pixel_nm)
    if not torch.cuda.is_available():
        raise RuntimeError(NO_CARD)
    out = Path(paths.RESULTS) / "models"
    out.mkdir(parents=True, exist_ok=True)
    name = model_name(held_out, seed, pixel_nm)
    weights = out / f"{name}.pt"
    command = ["errorbudget", "train", held_out, "--steps", str(steps), "--batch", str(batch)]
    command += ["--seed", str(seed)] + ([] if pixel_nm is None else ["--pixel-nm", f"{pixel_nm:g}"])

    def work() -> dict:
        net, about = train(held_out, steps, batch, seed, pixel_nm=pixel_nm)
        partial = weights.with_name(weights.name + ".partial")
        torch.save(net.state_dict(), partial)
        # weights that appeared while this run trained are set aside too, never replaced
        place_without_replacing(partial, weights, lambda: _set_weights_aside(weights))
        return {**about, "weights": {"file": weights.name, "sha256": _file_hash(weights)}}

    _set_weights_aside(weights)
    return recorded(name, command, work, out)["result"]
