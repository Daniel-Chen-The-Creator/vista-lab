"""Validated image-to-plane homographies. No monocular depth inference."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from .db import encode

VERSION = "plane-v1"


def _pairs(values, minimum: int, kind: str):
    array = np.asarray(values, dtype=float)
    if (
        array.ndim != 2
        or array.shape[1] != 4
        or len(array) < minimum
        or not np.isfinite(array).all()
    ):
        raise ValueError(f"Expected at least {minimum} finite {kind} rows [u, v, X, Y]")
    return array


def _spread(points: np.ndarray):
    centred = points - points.mean(axis=0)
    major, minor = np.linalg.svd(centred, compute_uv=False)
    if major < 1e-8 or minor / major < 0.025:
        raise ValueError("Degenerate or nearly collinear control points")
    # Check rank in normalized coordinates so units and translation do not set the threshold.
    return centred / np.sqrt(np.mean(np.sum(centred**2, axis=1)))


def _rank(src: np.ndarray, dst: np.ndarray):
    rows = []
    for (x, y), (u, v) in zip(_spread(src), _spread(dst), strict=True):
        rows.extend(
            ((x, y, 1, 0, 0, 0, -u * x, -u * y, -u), (0, 0, 0, x, y, 1, -v * x, -v * y, -v))
        )
    sing = np.linalg.svd(rows, compute_uv=False)
    if sing[7] < sing[0] * 1e-5:
        raise ValueError("Degenerate correspondences do not identify a planar mapping")


def _project(matrix, points):
    q = np.c_[points, np.ones(len(points))] @ np.asarray(matrix).T
    if np.min(abs(q[:, 2])) < 1e-9 or np.ptp(np.sign(q[:, 2])):
        raise ValueError("Homography crosses the projective horizon")
    return q[:, :2] / q[:, 2, None]


@dataclass(frozen=True)
class Calibration:
    calibration_id: str
    version: str
    setup_id: str
    width: int
    height: int
    fit: list
    checks: list
    matrix: list
    fit_rmse_mm: float
    errors_mm: list[float]
    check_rmse_mm: float
    max_error_mm: float
    threshold_mm: float

    def check_setup(self, width: int, height: int, setup_id: str):
        if (width, height) != (self.width, self.height) or setup_id != self.setup_id:
            raise ValueError(
                "Resolution or camera setup changed. Recalibrate before using millimetres."
            )

    def position_velocity(self, x: float | None, y: float | None, vx=None, vy=None):
        """Return mm and mm/s only inside the fitted polygon. Use the local Jacobian."""
        unknown = (None, None, None, None)
        if x is None or y is None or not (math.isfinite(x) and math.isfinite(y)):
            return unknown
        outline = cv2.convexHull(np.ascontiguousarray(np.array(self.fit, dtype=np.float32)[:, :2]))
        if cv2.pointPolygonTest(outline, (float(x), float(y)), False) < 0:
            return unknown
        m = np.asarray(self.matrix)
        v = m @ np.array([x, y, 1])
        if abs(v[2]) < 1e-9:
            return unknown
        xy = v[:2] / v[2]
        if vx is None or vy is None:
            return (*map(float, xy), None, None)
        jacobian = (m[:2, :2] - np.outer(xy, m[2, :2])) / v[2]
        return (*map(float, xy), *map(float, jacobian @ [vx, vy]))

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(asdict(self), indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )

    @classmethod
    def restore(cls, data: dict) -> Calibration:
        """Revalidate evidence on read so changing a matrix cannot silently change units."""
        if data.get("version") != VERSION:
            raise ValueError("Unknown calibration version. Recalibrate.")
        result = fit_plane(
            data["fit"],
            data["checks"],
            data["width"],
            data["height"],
            data["setup_id"],
            data["threshold_mm"],
        )
        if result.calibration_id != data["calibration_id"] or not np.allclose(
            data["matrix"], result.matrix, rtol=1e-7, atol=1e-8
        ):
            raise ValueError("Calibration file does not match its evidence. Recalibrate.")
        return result

    @classmethod
    def load(cls, path: Path) -> Calibration:
        return cls.restore(json.loads(path.read_text(encoding="utf-8")))


def fit_plane(
    fit, checks, width: int, height: int, setup_id: str, threshold_mm: float = 1.0
) -> Calibration:
    if (
        not isinstance(setup_id, str)
        or not setup_id.strip()
        or type(width) is not int
        or type(height) is not int
        or min(width, height) < 2
    ):
        raise ValueError("Provide a camera setup identifier and valid image size")
    if not math.isfinite(threshold_mm) or threshold_mm <= 0:
        raise ValueError("Set a positive maximum check error in mm")
    fit = _pairs(fit, 4, "fit")
    checks = _pairs(checks, 1, "independent check")
    combined = np.vstack([fit, checks])
    for points in (combined[:, :2], combined[:, 2:]):
        if len(np.unique(np.round(points, 6), axis=0)) != len(points):
            raise ValueError("Repeated points or overlap between fit and independent checks")
    if np.any(combined[:, :2] < 0) or np.any(combined[:, :2] >= [width, height]):
        raise ValueError("Reference pixels fall outside the image")
    src, dst = fit[:, :2], fit[:, 2:]
    _rank(src, dst)
    hull = cv2.convexHull(np.ascontiguousarray(src, dtype=np.float32))
    if cv2.contourArea(hull) < 0.02 * width * height:
        raise ValueError("Fit points cover too little of the image")
    if any(cv2.pointPolygonTest(hull, tuple(row[:2]), False) < 0 for row in checks):
        raise ValueError("Use independent checks within the calibrated region")
    matrix, _ = cv2.findHomography(src, dst, method=0)
    if matrix is None or not np.isfinite(matrix).all() or np.linalg.matrix_rank(matrix) < 3:
        raise ValueError("Degenerate homography")
    residuals = np.linalg.norm(_project(matrix, combined[:, :2]) - combined[:, 2:], axis=1)
    errors = residuals[len(fit) :]
    fit_rmse = float(np.sqrt(np.mean(residuals[: len(fit)] ** 2)))
    if max(float(errors.max()), fit_rmse) > threshold_mm:
        raise ValueError(
            "Fit or held-out check error exceeds tolerance. Recalibrate or use pixels."
        )
    evidence = dict(
        version=VERSION,
        setup_id=setup_id,
        width=width,
        height=height,
        fit=fit.tolist(),
        checks=checks.tolist(),
        threshold_mm=float(threshold_mm),
    )
    identity = hashlib.sha256(encode(evidence).encode()).hexdigest()[:16]
    return Calibration(
        identity,
        **evidence,
        matrix=matrix.tolist(),
        fit_rmse_mm=fit_rmse,
        errors_mm=errors.tolist(),
        check_rmse_mm=float(np.sqrt(np.mean(errors**2))),
        max_error_mm=float(errors.max()),
    )
