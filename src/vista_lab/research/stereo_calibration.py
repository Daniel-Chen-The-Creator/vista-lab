"""Stereo calibration with reserved poses, explicit board dimensions and scale checks."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from ..sources import file_id
from .core import Study, number
from .geometry import Rig
from .paper import ResearchPaper, fmt
from .rectify import FORMAT, Rectification

CRITERIA = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 80, 1e-7)
EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


@dataclass(frozen=True)
class Board:
    columns: int
    rows: int
    square_mm: float
    holdout: int = 2

    def __post_init__(self):
        number(self.columns, 3, 32, "Inner columns", integer=True)
        number(self.rows, 3, 32, "Inner rows", integer=True)
        if self.columns == self.rows:
            raise ValueError("Use a rectangular pattern with distinct row and column counts.")
        number(self.square_mm, 0.01, 10000, "Measured square edge in mm")
        number(self.holdout, 1, 80, "Reserved pairs", integer=True)

    def array(self):
        pts = np.zeros((self.columns * self.rows, 3), np.float32)
        pts[:, :2] = np.mgrid[: self.columns, : self.rows].T.reshape(-1, 2)
        return pts * self.square_mm


def paired_files(directory: Path):
    if not directory.is_dir():
        raise ValueError("Select a folder of named left and right chessboard views.")
    groups = {"left": {}, "right": {}}
    for path in directory.iterdir():
        if path.suffix.lower() not in EXTENSIONS or not path.is_file() or path.is_symlink():
            continue
        for side, collection in groups.items():
            if path.stem.lower().startswith(side):
                key = path.stem[len(side) :]
                if not key or key in collection:
                    raise ValueError("Each image needs a unique pose suffix, such as left01.png.")
                collection[key] = path
    if not groups["left"] or groups["left"].keys() != groups["right"].keys():
        raise ValueError("Pair each left image with a right image using the same suffix.")
    if len(groups["left"]) > 120:
        raise ValueError("Use up to 120 calibration pairs.")
    return [(groups["left"][key], groups["right"][key]) for key in sorted(groups["left"])]


def read_observations(files, board):
    """Fail closed on invalid poses. Never silently move the hold-out boundary."""
    if len(files) < 8 + board.holdout:
        raise ValueError("Supply at least eight training pairs plus separate check pairs.")
    size = None
    observations = []
    ids = []
    seen = set()
    for i, pair in enumerate(files, 1):
        views = []
        for path in pair:
            with Image.open(path) as header:
                if header.width * header.height > 12_000_000 or max(header.size) > 16384:
                    raise ValueError("Use calibration images up to twelve megapixels per view.")
                if size is not None and size != header.size:
                    raise ValueError("Use the same image dimensions for every pose and view.")
                size = header.size
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE | cv2.IMREAD_IGNORE_ORIENTATION)
            if image is None or image.shape != size[::-1]:
                raise ValueError(f"Check the images in pair {i}.")
            ok, corners = cv2.findChessboardCorners(image, (board.columns, board.rows))
            if not ok:
                raise ValueError(
                    f"Board not found in pair {i}. Check inner corner counts and the border."
                )
            refined = cv2.cornerSubPix(image, corners, (5, 5), (-1, -1), CRITERIA)
            points = refined.reshape(-1, 2)
            key = points.round(2).tobytes()
            if key in seen:
                raise ValueError(
                    "Repeated camera view. Use independent poses for calibration and checks."
                )
            seen.add(key)
            views.append(points)
            ids.append(file_id(path))
        a, b = views
        if (a[-1] - a[0]) @ (b[-1] - b[0]) < 0:
            b = b[::-1].copy()
        observations.append((a, b))
    return size, observations, ids


def evaluate_pose(left, right, cameras, projections, board):
    corrected = [
        cv2.undistortPoints(p.reshape(-1, 1, 2), K, D, R=R, P=P).reshape(-1, 2)
        for p, (K, D, R), P in zip((left, right), cameras, projections, strict=True)
    ]
    u, v = corrected
    vertical = np.abs(u[:, 1] - v[:, 1])
    hom = cv2.triangulatePoints(*projections, u.T.astype(float), v.T.astype(float))
    if not np.isfinite(hom).all() or np.any(np.abs(hom[3]) < 1e-12):
        raise ValueError("Unstable triangulation of the board corners.")
    xyz = (hom[:3] / hom[3]).T.reshape(board.rows, board.columns, 3)
    if np.any(xyz[:, :, 2] <= 0):
        raise ValueError("Board lies behind the cameras. Check pair order and orientation.")
    lengths = np.concatenate(
        [np.linalg.norm(np.diff(xyz, axis=axis), axis=2).ravel() for axis in (0, 1)]
    )
    return np.abs(left[:, 1] - right[:, 1]), vertical, 100 * np.abs(lengths / board.square_mm - 1)


def solve(size, observations, board):
    """The last N poses enter the independent evaluation only."""
    train = observations[: -board.holdout]
    if len(train) < 8:
        raise ValueError("At least eight fit poses are required.")
    for j in (0, 1):
        corners = [row[j] for row in observations]
        if any(
            p.shape != (board.rows * board.columns, 2) or not np.isfinite(p).all() for p in corners
        ):
            raise ValueError("Invalid board corners.")
        if len({p.round(2).tobytes() for p in corners}) != len(corners):
            raise ValueError("Duplicate pose in training or evaluation.")
    target = [board.array() for _ in train]
    left, right = map(list, zip(*train, strict=True))
    # Check the conditioning of the planar calibration before fitting distortion.
    for views in (left, right):
        centres = np.stack([p.mean(axis=0) for p in views])
        if np.linalg.norm(np.ptp(centres, axis=0) / np.array(size)) < 0.08:
            raise ValueError("Move and tilt the board across more of the field of view.")

        # Reject translations or in-plane rotations of an otherwise frontoparallel
        # board. The homography denominator encodes out-of-plane tilt. Express
        # object coordinates in board widths to make this test scale independent.
        board_xy = target[0][:, :2] / (board.square_mm * (board.columns - 1))
        slopes = []
        for points in views:
            H, _ = cv2.findHomography(board_xy, points)
            if H is None or not np.isfinite(H).all() or abs(H[2, 2]) < 1e-10:
                raise ValueError("Degenerate board view. Check the corners and pose.")
            slopes.append(H[2, :2] / H[2, 2])
        spread = np.linalg.svd(slopes - np.mean(slopes, axis=0), compute_uv=False)
        if spread[-1] / math.sqrt(len(views)) < 0.005:
            raise ValueError("Vary the board tilt around both axes between fit poses.")

    def fit(views):
        _, K, D, _, _ = cv2.calibrateCamera(
            target, views, size, None, None, flags=cv2.CALIB_FIX_K3, criteria=CRITERIA
        )
        return K, D

    K1, D1 = fit(left)
    K2, D2 = fit(right)
    rms, K1, D1, K2, D2, R, T, _, _ = cv2.stereoCalibrate(
        target,
        left,
        right,
        K1,
        D1,
        K2,
        D2,
        size,
        flags=cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_K3,
        criteria=CRITERIA,
    )
    if (
        not math.isfinite(rms)
        or not np.isfinite(T).all()
        or T[0, 0] >= 0
        or abs(T[0, 0]) <= max(abs(T[1, 0]), abs(T[2, 0]))
    ):
        raise ValueError("Use a horizontal stereo pair with the left view first.")
    R1, R2, P1, P2, _, _, _ = cv2.stereoRectify(
        K1, D1, K2, D2, size, R, T, flags=cv2.CALIB_ZERO_DISPARITY, alpha=0
    )
    if P2[0, 3] >= 0 or abs(P2[1, 3]) > 1e-7:
        raise ValueError("Only horizontal rectified pairs are supported.")
    rig = Rig(
        True,
        *size,
        float(P1[0, 0]),
        float(P1[1, 1]),
        float(P1[0, 2]),
        float(P2[0, 2]),
        float(P1[1, 2]),
        float(-P2[0, 3] / P2[0, 0]),
    )
    cameras = ((K1, D1, R1), (K2, D2, R2))
    params = {"format": FORMAT, "rig": asdict(rig)}
    for side, (K, D, Q) in zip(("left", "right"), cameras, strict=True):
        params[side] = dict(
            intrinsic=K.tolist(), distortion=D.ravel().tolist(), rotation=Q.tolist()
        )
    Rectification.parse(params)
    rows = []
    checks = []
    for i, (a, b) in enumerate(observations):
        before, after, edges = evaluate_pose(a, b, cameras, (P1, P2), board)
        reserved = i >= len(train)
        if reserved:
            checks.append((before, after, edges))
        rows.append(
            dict(
                pair=i + 1,
                split="check" if reserved else "fit",
                median_before_px=float(np.median(before)),
                median_after_px=float(np.median(after)),
                p95_after_px=float(np.percentile(after, 95)),
                median_edge_error_pct=float(np.median(edges)),
            )
        )
    orig, rect, err = (np.concatenate(group) for group in zip(*checks, strict=True))
    s = dict(
        fit_pairs=len(train),
        check_pairs=len(checks),
        corners=len(rect),
        edges=len(err),
        rms_px=float(rms),
        median_before_px=float(np.median(orig)),
        median_after_px=float(np.median(rect)),
        p95_after_px=float(np.percentile(rect, 95)),
        median_edge_error_pct=float(np.median(err)),
        p95_edge_error_pct=float(np.percentile(err, 95)),
    )
    s["accepted"] = bool(
        s["rms_px"] <= 2 and s["p95_after_px"] <= 2 and s["median_edge_error_pct"] <= 5
    )
    return params, s, rows


def calibration_study(directory, board):
    size, observations, ids = read_observations(paired_files(directory), board)
    params, s, rows = solve(size, observations, board)
    config = dict(
        method="calibration",
        source="Local chessboard pairs",
        board=asdict(board),
        input_ids=ids,
        width=size[0],
        height=size[1],
    )
    s["estimated_baseline_mm"] = params["rig"]["baseline_mm"]
    files = dict(rig=params["rig"], rectification=params) if s["accepted"] else {}
    return Study("depth", config, s, {"poses": rows}, calibration_pdf, artifacts=files)


def calibration_pdf(study, path):
    s = study.summary
    c = study.configuration
    b = c["board"]
    p = ResearchPaper(path, "Stereo calibration")
    p.page(
        "01   Camera alignment",
        "Stereo calibration",
        f"The first {s['fit_pairs']} image pairs determine the camera model. The last {s['check_pairs']} pairs provide separate geometric checks. Both cameras record {c['width']} x {c['height']} pixels.",
    )
    p.measures(
        [
            ("Fit RMS (px)", fmt(s["rms_px"], 3)),
            ("Check P95 (px)", fmt(s["p95_after_px"], 3)),
            ("Baseline (mm)", fmt(s["estimated_baseline_mm"], 2)),
        ]
    )
    p.plot(
        309,
        "Median absolute vertical difference (px)",
        "Image pair",
        [
            ("Original", [(r["pair"], r["median_before_px"]) for r in study.tables["poses"]]),
            ("Rectified", [(r["pair"], r["median_after_px"]) for r in study.tables["poses"]]),
        ],
        height=116,
    )
    p.table(
        521,
        ["Reserved poses", "Values", "Median", "95th percentile"],
        [
            (
                "Vertical error (px)",
                s["corners"],
                fmt(s["median_after_px"], 3),
                fmt(s["p95_after_px"], 3),
            ),
            (
                "Absolute edge error (%)",
                s["edges"],
                fmt(s["median_edge_error_pct"], 3),
                fmt(s["p95_edge_error_pct"], 3),
            ),
        ],
        [185, 95, 110, 130],
    )
    action = (
        "The numerical checks passed. The export includes rectification.json for raw views and rig.json for already rectified views. Verify the baseline and test at known distances before taking physical measurements."
        if s["accepted"]
        else "One or more checks failed. Camera files were withheld. Confirm the board dimensions and left to right order. Use a rigid board and repeat with a wider range of undistorted, sharply focused poses."
    )
    p.block(646, "Calibration decision", action, 728)
    p.page(
        "02   Method and limits",
        "How to verify the rig",
        "The result applies to this camera order, resolution, lens setting and fixed relative pose. Refocus or movement of either camera requires a new calibration.",
    )
    p.notes(
        [
            (
                "Physical scale",
                f"The pattern has {b['columns']} by {b['rows']} inner corners. The supplied edge length is {b['square_mm']:g} mm. An incorrect edge length scales both baseline and depth, even when the image residuals are small.",
            ),
            (
                "Estimation",
                "Each camera is calibrated separately before both projections and the rigid transform are jointly refined. The third radial distortion coefficient is fixed. Horizontal rectification uses the shared principal point.",
            ),
            (
                "Reserved poses",
                "The final pairs enter no fit. Vertical error is the absolute difference between corresponding image rows. The edge check triangulates adjacent board corners and compares their separation with the stated square size.",
            ),
            (
                "Export criteria",
                "Fit RMS and reserved vertical P95 must each be at most 2 pixels. Median absolute relative edge error must be at most 5%. These are software checks. The edge test cannot detect a wrong physical unit.",
            ),
            (
                "Independent verification",
                "Measure several distances from the left optical centre along its rectified viewing axis. Record all failures and repeat with a moving marker and synchronised cameras. Inspect the residuals before using the estimated scale.",
            ),
        ],
        step=107,
    )
    p.finish()
