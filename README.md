# micrograph-error-budget

**When is a number measured from electrode images good enough to decide on?**

Battery teams cut an electrode open, photograph it with an electron microscope, let a model mark the
cracks, and decide something from the total. This project measures how wrong that total can be, where the
error comes from, and whether the decision survives it. The answer is one of three: the difference is
real, any difference is smaller than you care about, or the images cannot tell you and this is what to
collect next.

**Status: foundations.** The data are fetched and checked, the labels traced to who made them, and
cracks of known geometry can be drawn into real images. No result about the three questions above has
been produced yet.

- [`docs/data.md`](docs/data.md): where the images come from and what the checks found.
- [`docs/label-record.md`](docs/label-record.md): who made each label, and what they had already seen.
- [`docs/related-work.md`](docs/related-work.md): the nearest work, and what is and is not claimed here.

## How to run

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run errorbudget fetch    # 1.2 GB from Figshare and Zenodo, into data/, never committed
uv run errorbudget check    # every number in docs/data.md
```

Tests that read the images are skipped until they are downloaded.

## Licence

- Code: MIT.
- Images and labels: CC BY 4.0, by their authors, not redistributed here. See [`docs/data.md`](docs/data.md).
