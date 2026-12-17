"""Download the two public datasets, check them, and unpack them under data/.

Nothing is redistributed here: the files come from Figshare and Zenodo, and every one is
checked against the MD5 its repository publishes before it is opened.
"""

import hashlib
import http.client
import shutil
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from errorbudget.paths import DATA, RAW


@dataclass(frozen=True)
class Source:
    dataset: str
    name: str
    url: str
    size: int
    md5: str


USER_AGENT = "errorbudget-fetch/0.1"
_ZENODO = "https://zenodo.org/api/records/17176861/files"
SOURCES = (
    Source(
        "cracks",
        "data.zip",
        "https://ndownloader.figshare.com/files/66592898",
        1_128_699_595,
        "de4a6ee492cbdcd4d603a534d58004c4",
    ),
    Source(
        "nmc811",
        "kint_paper_crop.tif",
        f"{_ZENODO}/kint_paper_crop.tif/content",
        15_776_368,
        "4fa18fe80dce85e306406ae563e55c45",
    ),
    Source(
        "nmc811",
        "KintsugiPaper-Cathode-Crop-Decurtain.tif",
        f"{_ZENODO}/KintsugiPaper-Cathode-Crop-Decurtain.tif/content",
        22_929_850,
        "269f0c7343ef0e10dd00084c1f6b46af",
    ),
    Source(
        "nmc811",
        "kint_paper_crop segmented.png",
        f"{_ZENODO}/kint_paper_crop%20segmented.png/content",
        545_092,
        "45a4cef53f229fb8081787b733a21d92",
    ),
)


def md5sum(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as stream:
        while block := stream.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def is_intact(path: Path, size: int, md5: str) -> bool:
    return path.is_file() and path.stat().st_size == size and md5sum(path) == md5


def download(source: Source, folder: Path, attempts: int = 20) -> Path:
    """Fetch one file and keep it only if its size and MD5 both match.

    A dropped connection is resumed from where it stopped, up to `attempts` times.
    """
    target = folder / source.name
    if is_intact(target, source.size, source.md5):
        return target
    folder.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    for _ in range(attempts):
        have = part.stat().st_size if part.exists() else 0
        if have == source.size:
            break
        if have > source.size:
            part.unlink()
            have = 0
        try:
            _append(source.url, part, have)
        except (TimeoutError, ConnectionError, http.client.IncompleteRead, urllib.error.URLError):
            time.sleep(2)
    if not is_intact(part, source.size, source.md5):
        raise OSError(f"{source.name}: size or MD5 differs from the published file")
    part.replace(target)
    return target


def _append(url: str, part: Path, have: int) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if have:
        request.add_header("Range", f"bytes={have}-")
    with urllib.request.urlopen(request, timeout=60) as reply:
        mode = "ab" if have and reply.status == 206 else "wb"
        with part.open(mode) as out:
            shutil.copyfileobj(reply, out, 1 << 20)


def unpack(archive: Path, folder: Path) -> int:
    """Unpack a zip into an empty folder, refusing any entry that would land outside it."""
    if folder.exists():
        shutil.rmtree(folder)
    staging = folder.with_name(folder.name + ".part")
    if staging.exists():
        shutil.rmtree(staging)
    with zipfile.ZipFile(archive) as bundle:
        members = [m for m in bundle.infolist() if not _is_clutter(m.filename)]
        for member in members:
            path = PurePosixPath(member.filename)
            if path.is_absolute() or ".." in path.parts or ":" in member.filename:
                raise ValueError(f"unsafe path in archive: {member.filename}")
        for member in members:
            bundle.extract(member, staging)
    staging.replace(folder)
    return sum(not m.is_dir() for m in members)


def _is_clutter(name: str) -> bool:
    return "__MACOSX" in name or name.endswith(".DS_Store")


def fetch_all() -> None:
    for source in SOURCES:
        path = download(source, RAW / source.dataset)
        print(f"{source.name}: {path.stat().st_size:,} bytes, MD5 {source.md5} as published")
    cracks = DATA / "cracks"
    if not cracks.exists():
        count = unpack(RAW / "cracks" / "data.zip", cracks)
        print(f"data.zip: {count} files unpacked into {cracks}")


def verify() -> bool:
    intact = True
    for source in SOURCES:
        ok = is_intact(RAW / source.dataset / source.name, source.size, source.md5)
        print(f"{source.name}: {'as published' if ok else 'MISSING OR DIFFERENT'}")
        intact &= ok
    return intact
