"""A scale-defined 4 x 4 ArUco target and a perspective-rendered verification fixture."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from .calibration import Calibration, fit_plane
from .model import Image
from .publication import BLACK, BOLD, REGULAR

MARKER_MM = 24
WIDTH_MM, HEIGHT_MM = 236, 168
CHECK_IDS = (5, 6, 9, 10)
CENTRES = {4 * j + i: (22 + 64 * i, 18 + 44 * j) for j in range(4) for i in range(4)}


def dictionary():
    return cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


def print_board(path: Path):
    """A separate calibration tool. Marker edges are vector rectangles of known size."""
    path.parent.mkdir(parents=True, exist_ok=True)
    paper = landscape(letter)
    c = Canvas(str(path), pagesize=paper, initialFontName=REGULAR)
    c.setTitle("VISTA Lab | Planar calibration target")
    c.setAuthor("VISTA Lab")
    c.setCreator("VISTA Lab")
    w, h = paper
    x0, y0 = (w - WIDTH_MM * mm) / 2, (h + HEIGHT_MM * mm) / 2
    c.setFont(BOLD, 13)
    c.drawString(x0, h - 34, "VISTA Lab    /    Planar calibration target")
    c.setFont(REGULAR, 10)
    c.drawRightString(w - x0, h - 34, "Letter landscape   /   Print at 100% scale")
    c.setFillColor(BLACK)
    for k, (x, y) in CENTRES.items():
        bitmap = cv2.aruco.generateImageMarker(dictionary(), k, 6)
        for row, col in np.argwhere(bitmap == 0):
            c.rect(
                x0 + (x - 12 + 4 * col) * mm,
                y0 - (y - 12 + 4 * (row + 1)) * mm,
                4 * mm,
                4 * mm,
                stroke=0,
                fill=1,
            )
    c.setFont(REGULAR, 9)
    c.drawString(
        x0,
        33,
        "Verify the reference length after printing. Mount the sheet on a rigid, flat surface.",
    )
    x = w - x0 - 50 * mm
    c.line(x, 36, x + 50 * mm, 36)
    for end in [x, x + 50 * mm]:
        c.line(end, 31, end, 41)
    c.drawCentredString(x + 25 * mm, 22, "50 mm")
    c.save()


def synthetic_board(width: int = 640, height: int = 480) -> Image:
    """Render pixels before point detection. The true warp is never given to the fit."""
    scale = 6
    base = np.full((HEIGHT_MM * scale, WIDTH_MM * scale), 255, np.uint8)
    for marker, (x, y) in CENTRES.items():
        a, b = scale * (x - 12), scale * (y - 12)
        r = MARKER_MM * scale
        base[b : b + r, a : a + r] = cv2.aruco.generateImageMarker(dictionary(), marker, r)
    src = np.float32(
        [
            [0, 0],
            [base.shape[1] - 1, 0],
            [base.shape[1] - 1, base.shape[0] - 1],
            [0, base.shape[0] - 1],
        ]
    )
    dst = np.float32([[0.102, 0.1], [0.91, 0.05], [0.94, 0.92], [0.055, 0.878]]) * np.float32(
        [width, height]
    )
    projected = cv2.warpPerspective(
        base, cv2.getPerspectiveTransform(src, dst), (width, height), borderValue=228
    )
    return cv2.GaussianBlur(projected, (3, 3), 0.58)


def marker_centres(image: Image) -> dict[int, tuple[float, float]]:
    if image is None or not image.size:
        raise ValueError("Cannot read calibration image")
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    corners, ids, _ = cv2.aruco.ArucoDetector(dictionary(), params).detectMarkers(image)
    found = {}
    if ids is None:
        return found
    for k, quad in zip(ids.flatten(), corners, strict=True):
        if k not in CENTRES:
            continue
        if k in found:
            raise ValueError("Duplicate board marker")
        # Diagonal intersections remain centres under a perspective transform.
        a, b, c, d = np.c_[quad.reshape(4, 2).astype(float), np.ones(4)]
        centre = np.cross(np.cross(a, c), np.cross(b, d))
        if abs(centre[2]) < 1e-9:
            raise ValueError("Degenerate marker")
        found[int(k)] = tuple(map(float, centre[:2] / centre[2]))
    return found


def calibrate_board(image: Image, setup_id: str, threshold_mm: float = 1.0) -> Calibration:
    found = marker_centres(image)
    if not all(i in found for i in CHECK_IDS) or len(found) < 8:
        raise ValueError(
            "Show at least four outer markers and all four central checks. Recalibrate."
        )
    fit, checks = [], []
    for k, (x, y) in sorted(found.items()):
        (checks if k in CHECK_IDS else fit).append([x, y, *CENTRES[k]])
    h, w = image.shape[:2]
    return fit_plane(fit, checks, w, h, setup_id, threshold_mm)
