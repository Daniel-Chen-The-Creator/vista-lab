"""Strict zero-based CSV labels, only for evaluation."""

import csv
import math
from pathlib import Path

from .model import Reference


def read_labels(path: Path, width: int, height: int) -> dict[int, Reference]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = {"frame_index", "x_px", "y_px", "visible"}
        if (
            reader.fieldnames is None
            or not fields.issubset(reader.fieldnames)
            or len(reader.fieldnames) != len(set(reader.fieldnames))
            or "" in reader.fieldnames
        ):
            raise ValueError("Labels require frame_index,x_px,y_px,visible")
        result = {}
        for row in reader:
            try:
                if None in row or None in row.values():
                    raise ValueError("Unexpected number of fields")
                i = int(row["frame_index"])
                visible = {"1": True, "0": False, "true": True, "false": False}[
                    row["visible"].strip().lower()
                ]
                x, y = (float(row[k]) if row[k].strip() else None for k in ("x_px", "y_px"))
                if i < 0 or i in result or (x is None) != (y is None) or (visible and x is None):
                    raise ValueError("Duplicate or incomplete annotation")
                if x is not None and not (
                    math.isfinite(x) and math.isfinite(y) and 0 <= x < width and 0 <= y < height
                ):
                    raise ValueError("Annotation outside image")
            except (ValueError, KeyError, AttributeError, TypeError) as exc:
                raise ValueError(
                    f"Invalid annotation at CSV line {reader.line_num}: {exc}"
                ) from exc
            result[i] = Reference(i, x, y, visible)
    if not result:
        raise ValueError("No annotation rows")
    return result
