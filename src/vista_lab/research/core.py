"""Numeric, immutable research artifacts. Image caches are never passed to the writer."""

from __future__ import annotations

import csv
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from .. import __version__
from ..db import encode, environment

Rows = list[dict]
MODES = {
    "review": "Video annotation",
    "multi": "Multi-target tracking",
    "sync": "Synchronized replay",
    "tune": "Parameter search",
    "depth": "Stereo depth",
}
KEY = re.compile("[0-9a-f]{32}")


def number(value, lo: float, hi: float, field: str, *, integer=False):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not lo <= value <= hi
        or (integer and type(value) is not int)
    ):
        raise ValueError(
            f"{field} must be {'an integer ' if integer else ''}between {lo} and {hi}."
        )
    return value


def rows_csv(path: Path, rows: Rows):
    if not rows:
        raise ValueError(f"Cannot publish an empty table ({path.stem}).")
    with path.open("w", newline="", encoding="utf-8") as stream:
        w = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


@dataclass
class Study:
    mode: str
    configuration: dict
    summary: dict
    tables: dict[str, Rows]
    render: Callable[[Study, Path], None]
    detail: dict = field(default_factory=dict)
    artifacts: dict[str, dict] = field(default_factory=dict)

    binary: dict[str, bytes] = field(default_factory=dict)

    def save(self, home: Path) -> Path:
        """Expose a study only after its report, manifest and data agree."""
        key = uuid4().hex
        root = home / "research"
        root.mkdir(exist_ok=True, parents=True)
        meta = dict(
            study_id=key,
            mode=self.mode,
            created_utc=datetime.now(UTC).isoformat(),
            app_version=__version__,
            environment=environment(),
            configuration=self.configuration,
            summary=self.summary,
            tables=list(self.tables),
            artifacts=list(self.artifacts),
            binary=list(self.binary),
        )
        with TemporaryDirectory(dir=root) as temp:
            staging = Path(temp) / key
            staging.mkdir()
            (staging / "study.json").write_text(encode(meta) + "\n", encoding="utf-8")
            if self.detail:
                (staging / "data.json").write_text(encode(self.detail) + "\n", encoding="utf-8")
            for name, table in self.tables.items():
                if not re.fullmatch("[a-z_]+", name):
                    raise ValueError("Invalid table name")
                rows_csv(staging / f"{name}.csv", table)
            for name, obj in self.artifacts.items():
                if not re.fullmatch("[a-z_]+", name) or name in ("data", "study"):
                    raise ValueError("Invalid study artifact name")
                (staging / f"{name}.json").write_text(encode(obj) + "\n", encoding="utf-8")
            for name, content in self.binary.items():
                if name not in ("depth.npz", "cloud.ply"):
                    raise ValueError("Unknown numeric attachment")
                (staging / name).write_bytes(content)
            self.render(self, staging / "report.pdf")
            staging.rename(root / key)
        return root / key


def manifest(path: Path) -> dict:
    return json.loads((path / "study.json").read_text(encoding="utf-8"))


def history(home: Path) -> Rows:
    out = []
    for f in (home / "research").glob("*/study.json"):
        if not KEY.fullmatch(f.parent.name):
            continue
        row = manifest(f.parent)
        out.append({k: row[k] for k in ("study_id", "mode", "created_utc", "app_version")})
    return sorted(out, key=lambda r: r["created_utc"], reverse=True)
