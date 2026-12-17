"""Train a crack segmentation model with one whole section held out, and time it.

The network is a U-Net on an ImageNet-trained ResNet-50, both openly licensed. The held-out
section is never used to choose anything: the last weights are kept, and the scores noted along
the way only show how training went.
"""

import json
import time
from functools import cache
from pathlib import Path

import numpy as np
import timm
import torch
from torch import nn
from torch.nn import functional as F

from errorbudget import cracks
from errorbudget.paths import RESULTS
from errorbudget.place import particle_level

ENCODER = "resnet50.a1_in1k"
CROP = 512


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


def batches(sections: list[str], size: int, seed: int):
    """Endless random crops, turned, mirrored and with brightness and contrast varied."""
    rng = np.random.default_rng(seed)
    every = [t for s in sections for t in cracks.tiles(s)]
    images = [standard(cracks.tile_image(t), t.section) for t in every]
    masks = [cracks.tile_mask(t) for t in every]
    while True:
        x, y = [], []
        for i in rng.integers(len(every), size=size):
            r, c = rng.integers(cracks.TILE - CROP + 1, size=2)
            box = (slice(r, r + CROP), slice(c, c + CROP))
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


def score(net: nn.Module, section: str) -> dict:
    """Dice and area ratio on the section's tiles that do not overlap."""
    both, ours, theirs = np.zeros(4), np.zeros(4), np.zeros(4)
    for tile in cracks.tiles(section):
        if tile.row % 2 or tile.col % 2:
            continue
        guess = predict(net, cracks.tile_image(tile), section) > 0.5
        truth = cracks.tile_mask(tile)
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
    held_out: str, steps: int = 6000, batch: int = 6, seed: int = 0, looks: int = 6
) -> tuple[nn.Module, dict]:
    if not torch.cuda.is_available():
        raise RuntimeError("no graphics card found; training on the processor would take days")
    torch.manual_seed(seed)
    device = torch.device("cuda")
    net = UNet().to(device)
    tune = torch.optim.AdamW(net.parameters(), 4e-4, weight_decay=1e-2)
    plan = torch.optim.lr_scheduler.OneCycleLR(tune, 4e-4, total_steps=steps, pct_start=0.1)
    scaler = torch.amp.GradScaler()
    source = batches([s for s in cracks.SECTIONS if s != held_out], batch, seed)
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
            line.update(score(net, held_out))
            log.append(line)
            print(json.dumps(line), flush=True)
            start = time.perf_counter()
    about = {
        "held_out": held_out,
        "encoder": ENCODER,
        "steps": steps,
        "batch": batch,
        "crop": CROP,
        "seed": seed,
        "card": torch.cuda.get_device_name(),
        "seconds_per_step": round(training / steps, 3),
        "training_minutes": round(training / 60, 1),
        "peak_memory_GB": round(torch.cuda.max_memory_reserved() / 2**30, 2),
        "log": log,
    }
    return net, about


def run(held_out: str, steps: int, batch: int, seed: int) -> dict:
    net, about = train(held_out, steps, batch, seed)
    out = Path(RESULTS) / "models"
    out.mkdir(parents=True, exist_ok=True)
    name = f"{held_out}-seed{seed}"
    torch.save(net.state_dict(), out / f"{name}.pt")
    (out / f"{name}.json").write_text(json.dumps(about, indent=2), encoding="utf-8")
    return about
