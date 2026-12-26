"""Calibrated horizontal stereo with different principal points on the two images."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .core import number


@dataclass(frozen=True)
class Rig:
    """Left camera frame. Right optical centre is at (+baseline_mm, 0, 0)."""

    rectified: bool
    width: int
    height: int
    fx_px: float
    fy_px: float
    cx_left_px: float
    cx_right_px: float
    cy_px: float
    baseline_mm: float

    def __post_init__(self):
        if self.rectified is not True:
            raise ValueError("Use a calibrated, rectified horizontal stereo pair.")
        for v in self.width, self.height:
            number(v, 2, 16384, "Image size", integer=True)
        if self.width * self.height > 12_000_000:
            raise ValueError("Use stereo images up to twelve megapixels per view.")
        for v in self.fx_px, self.fy_px:
            number(v, 1, 1e6, "Focal length")
        for v in self.cx_left_px, self.cx_right_px, self.cy_px:
            number(v, -1e5, 1e5, "Principal point")
        number(self.baseline_mm, 0.001, 1e6, "Baseline in mm")

    @classmethod
    def read(cls, path: Path):
        try:
            return cls(**json.loads(path.read_text(encoding="utf-8")))
        except TypeError as exc:
            raise ValueError("Check stereo calibration fields.") from exc

    @property
    def offset(self):
        return self.cx_right_px - self.cx_left_px

    def check(self, frame):
        if frame is None or frame.shape[:2] != (self.height, self.width):
            raise ValueError(
                f"Both rectified images must be {self.width} by {self.height} px, as calibrated."
            )

    def project(self, xyz):
        x, y, z = xyz
        if z <= 0:
            raise ValueError("A projected point must lie in front of the cameras.")
        v = self.fy_px * y / z + self.cy_px
        return (self.fx_px * x / z + self.cx_left_px, v), (
            self.fx_px * (x - self.baseline_mm) / z + self.cx_right_px,
            v,
        )


DEMO_RIG = Rig(True, 640, 360, 600.0, 600.0, 319.5, 319.5, 179.5, 75.0)


@dataclass(frozen=True)
class Gates:
    epipolar_px: float = 1.5
    min_disparity_px: float = 1.0
    centre_sd_px: float = 0.5
    max_skew_ms: float = 5.0

    def __post_init__(self):
        number(self.epipolar_px, 0, 250, "Epipolar tolerance")
        number(self.min_disparity_px, 0.01, 5000, "Minimum corrected disparity")
        number(self.centre_sd_px, 0, 50, "Centre uncertainty")
        number(self.max_skew_ms, 0, 1000, "Clock tolerance")


def validate_point(rig: Rig, point):
    if not isinstance(point, (tuple, list)) or len(point) != 2:
        raise ValueError("Expected one horizontal and one vertical pixel position.")
    x, y = point
    number(x, 0, rig.width, "Horizontal position")
    number(y, 0, rig.height, "Vertical position")
    if x >= rig.width or y >= rig.height:
        raise ValueError("Position outside the calibrated image.")
    return float(x), float(y)


def triangulate(rig: Rig, gates: Gates, left, right, *, invalid=None):
    """First-order sigma assumes independent horizontal centre noise in each view."""
    u, v = validate_point(rig, left) if left is not None else (None, None)
    q, w = validate_point(rig, right) if right is not None else (None, None)
    row = dict(
        left_x_px=u,
        left_y_px=v,
        right_x_px=q,
        right_y_px=w,
        disparity_px=None,
        corrected_px=None,
        vertical_px=None,
        reprojection_px=None,
        x_mm=None,
        y_mm=None,
        z_mm=None,
        sd_z_mm=None,
        status=None,
    )
    if invalid:
        row["status"] = invalid
    elif u is None or q is None:
        row["status"] = (
            "missing_both"
            if u is None and q is None
            else "missing_left"
            if u is None
            else "missing_right"
        )
    else:
        d = u - q + rig.offset
        row.update(disparity_px=u - q, corrected_px=d, vertical_px=abs(v - w))
        if abs(v - w) > gates.epipolar_px:
            row["status"] = "vertical_error"
        elif d < gates.min_disparity_px:
            row["status"] = "small_disparity"
        else:
            z = rig.baseline_mm * rig.fx_px / d
            row.update(
                x_mm=(u - rig.cx_left_px) * z / rig.fx_px,
                y_mm=((v + w) / 2 - rig.cy_px) * z / rig.fy_px,
                z_mm=z,
                sd_z_mm=math.sqrt(2) * gates.centre_sd_px * z / d,
                reprojection_px=abs(v - w) / 2,
                status="valid",
            )
    return row
