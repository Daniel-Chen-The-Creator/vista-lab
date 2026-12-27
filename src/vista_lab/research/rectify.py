"""Build rectification maps from a calibrated, ordered horizontal pair."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .geometry import Rig

FORMAT = "vista.rectification/1"


def camera_parameters(row):
    if not isinstance(row, dict) or set(row) != {"intrinsic", "distortion", "rotation"}:
        raise ValueError("Supply the camera intrinsics, distortion and rectification rotation.")
    arrays = []
    for key, shape in (("intrinsic", (3, 3)), ("distortion", (5,)), ("rotation", (3, 3))):
        a = np.asarray(row[key])
        if a.dtype.kind not in "iuf" or a.shape != shape or not np.isfinite(a).all():
            raise ValueError(f"Invalid camera {key}.")
        arrays.append(a.astype(np.float64))
    K, D, R = arrays
    if not (
        1 <= K[0, 0] <= 1e6
        and 1 <= K[1, 1] <= 1e6
        and np.allclose(K[2], [0, 0, 1])
        and np.max(np.abs(K)) <= 1e6
        and np.max(np.abs(D)) < 1e5
    ):
        raise ValueError("Invalid camera intrinsics or distortion coefficients.")
    if not np.allclose(R.T @ R, np.eye(3), atol=1e-6) or not np.isclose(np.linalg.det(R), 1.0):
        raise ValueError("Camera rotation must be a proper rotation matrix.")
    return K, D, R


def projection(rig, side):
    cx = rig.cx_left_px if side == "left" else rig.cx_right_px
    return np.array([[rig.fx_px, 0, cx], [0, rig.fy_px, rig.cy_px], [0, 0, 1]], np.float64)


@dataclass
class Rectification:
    rig: Rig
    parameters: dict
    maps: list

    @classmethod
    def parse(cls, data):
        if (
            not isinstance(data, dict)
            or data.get("format") != FORMAT
            or set(data) != {"format", "rig", "left", "right"}
        ):
            raise ValueError("Expected VISTA rectification JSON with both cameras.")
        try:
            rig = Rig(**data["rig"])
        except TypeError as e:
            raise ValueError("Invalid rectified projection geometry.") from e
        cameras = [camera_parameters(data[side]) for side in ("left", "right")]
        maps = []
        for side, (K, D, R) in zip(("left", "right"), cameras, strict=True):
            mx, my = cv2.initUndistortRectifyMap(
                K, D, R, projection(rig, side), (rig.width, rig.height), cv2.CV_32FC1
            )
            if not np.isfinite(mx).all() or not np.isfinite(my).all():
                raise ValueError("Rectification maps contain invalid coordinates.")
            maps.append((mx, my))
        return cls(rig, data, maps)

    @classmethod
    def read(cls, path: Path):
        if path.stat().st_size > 65536:
            raise ValueError("Expected a rectification file smaller than 64 KiB.")
        return cls.parse(json.loads(path.read_text(encoding="utf-8-sig")))

    def pair(self, left, right):
        views = []
        for im, (mx, my) in zip((left, right), self.maps, strict=True):
            self.rig.check(im)
            views.append(cv2.remap(im, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT))
        return tuple(views)
