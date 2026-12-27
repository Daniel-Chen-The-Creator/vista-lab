"""Validate external research archives locally. Download only on explicit request."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "examples/validation"
FILES = json.loads((ROOT / "configs/field-sources.json").read_text())


def verify(path, meta):
    if not path.is_file() or path.stat().st_size != meta["bytes"]:
        raise ValueError(f"Missing or incomplete data file: {path.name}")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != meta["sha256"]:
            raise ValueError(f"Unexpected file digest: {path.name}")


def checked(root, name):
    path = root / name
    verify(path, FILES[name])
    return path


def obtain(root, name, meta):
    path = root / name
    if path.exists():
        verify(path, meta)
        return
    if not meta["url"].startswith("https://") or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Invalid source path.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        partial = Path(temp.name)
    try:
        with partial.open("wb") as target, urlopen(meta["url"], timeout=90) as source:
            while chunk := source.read(1 << 20):
                target.write(chunk)
                if target.tell() > meta["bytes"]:
                    raise ValueError(f"Unexpected download size for {name}")
        verify(partial, meta)
        path.hardlink_to(partial)
    finally:
        partial.unlink(missing_ok=True)


def save(name, result):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(path.name)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", required=True, type=Path)
    cli.add_argument(
        "--download", action="store_true", help="Fetch absent public files, about 640 MB"
    )
    args = cli.parse_args()
    for name, meta in FILES.items():
        if args.download:
            obtain(args.source, name, meta)
        else:
            checked(args.source, name)
        print("Verified", name)
