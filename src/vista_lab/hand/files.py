"""Open only the two permitted CSV members. Never extract an archive or run a script."""

from __future__ import annotations

import hashlib
import re
import stat
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from .fixture import DATA

ROOTS = ("evidence/reference", "results/simulation")
NAMES = ("summary.csv", "traces.csv")
LIMITS = (4 << 20, 64 << 20)


@dataclass(frozen=True)
class Pair:
    summary: bytes
    traces: bytes

    @property
    def hashes(self) -> tuple[str, str]:
        return hashlib.sha256(self.summary).hexdigest(), hashlib.sha256(self.traces).hexdigest()

    @property
    def identity(self) -> str:
        # Archive packaging and file names do not affect the batch key.
        return hashlib.sha256(("handsim-v1/" + "/".join(self.hashes)).encode("ascii")).hexdigest()


def _directory(folder: Path) -> Pair:
    files = [folder / name for name in NAMES]
    if not all(file.is_file() and not file.is_symlink() for file in files):
        raise ValueError("Expected two regular CSV files in the same permitted directory")
    data = []
    for file, limit in zip(files, LIMITS, strict=True):
        if file.stat().st_size > limit:
            raise ValueError(f"{file.name} exceeds the import limit")
        with file.open("rb") as source:
            data.append(source.read(limit + 1))
        if len(data[-1]) > limit:
            raise ValueError("CSV changed size during read")
    return Pair(*data)


def _archive(archive: ZipFile) -> Pair:
    for base in ROOTS:
        # One optional wrapper directory, as in HandSim-Codex-v1/evidence/reference.
        pattern = re.compile(r"(?:(?!\.{1,2}/)[^/\\:]+/)?" + base + r"/(summary|traces)\.csv")
        found = {}
        for info in archive.infolist():
            if not pattern.fullmatch(info.filename):
                continue
            folder, name = info.filename.rsplit("/", 1)
            if name in found.setdefault(folder, {}):
                raise ValueError("Duplicate CSV in HandSim archive")
            found[folder][name] = info
        pairs = [items for items in found.values() if set(items) == set(NAMES)]
        if len(pairs) > 1:
            raise ValueError("Multiple matching HandSim datasets, select one directory")
        if pairs:
            data = []
            for name, limit in zip(NAMES, LIMITS, strict=True):
                member = pairs[0][name]
                if member.flag_bits & 1 or stat.S_ISLNK(member.external_attr >> 16):
                    raise ValueError("Expected unencrypted regular CSV members")
                if member.file_size > limit:
                    raise ValueError(f"{name} exceeds the import limit")
                with archive.open(member) as source:
                    data.append(source.read(limit + 1))
                if len(data[-1]) != member.file_size:
                    raise ValueError("Unexpected expanded CSV size")
            return Pair(*data)
    raise ValueError("No permitted summary.csv and traces.csv pair in this ZIP")


def read_pair(path: Path | None = None) -> Pair:
    if path is None:
        return _directory(DATA)
    if path.is_dir():
        path = path.resolve()
        for base in ROOTS:
            folder = path / base
            if path.parts[-2:] == tuple(base.split("/")):
                folder = path
            if folder.resolve() != folder:
                raise ValueError("Symbolic links are not allowed in the selected dataset")
            if all((folder / name).is_file() for name in NAMES):
                return _directory(folder)
        raise ValueError(
            "Choose the HandSim root containing evidence/reference or results/simulation"
        )
    if path.suffix.lower() != ".zip":
        raise ValueError("Select a HandSim directory or ZIP archive")
    return read_zip(path)


def read_zip(path: Path | BytesIO) -> Pair:
    try:
        with ZipFile(path) as archive:
            return _archive(archive)
    except (BadZipFile, NotImplementedError) as exc:
        raise ValueError("Unreadable HandSim archive") from exc
