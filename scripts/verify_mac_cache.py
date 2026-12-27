"""Check a macOS wheel cache with stock CPython before offline installation."""

import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "configs/macos-wheels.json"


def verify(folder, arch, inventory):
    """Check sizes, archive contents and pinned hashes without importing a wheel."""
    names = {p.name for p in folder.iterdir() if p.is_file()}
    required = inventory["wheels"][arch]
    if names - set(required) - {".DS_Store"}:
        raise ValueError("Unexpected files in wheel directory. Use a dedicated, clean cache.")
    for name, record in required.items():
        path = folder / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != record["bytes"]:
            raise ValueError(f"Missing or incorrect size for {name}")
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != record["sha256"]:
                raise ValueError(f"Checksum mismatch for {name}")
        with ZipFile(path) as archive:
            if archive.testzip():
                raise ValueError(f"Archive error in {name}")
    return len(required)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", nargs="?", type=Path, default=ROOT.parent / "vista-wheels")
    cli.add_argument("--arch", choices=["arm64", "x86_64"], help="Check files for a different Mac")
    args = cli.parse_args()
    inventory = json.loads(MANIFEST.read_text(encoding="utf-8"))
    arch = args.arch or platform.machine()
    if not args.arch and (
        platform.system() != "Darwin"
        or arch not in inventory["wheels"]
        or int(platform.mac_ver()[0].split(".")[0]) < 13
        or sys.version_info[:2] != (3, 11)
        or sys.implementation.name != "cpython"
    ):
        cli.error("Use CPython 3.11 on macOS 13 or later, or specify --arch to check files only.")
    try:
        count = verify(args.folder, arch, inventory)
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
    print(f"Verified {count} wheels for macOS {arch}, CPython 3.11. No packages were executed.")


if __name__ == "__main__":
    main()
