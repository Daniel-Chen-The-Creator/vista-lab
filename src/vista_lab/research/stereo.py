"""Sparse 3D tracking from rectified image pairs, synchronous videos or measured centres."""

from __future__ import annotations

import csv
import math
from collections import Counter
from dataclasses import asdict
from itertools import zip_longest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from ..clock import Timeline
from ..detect import candidates
from ..model import DetectionConfig
from ..sources import capture, file_id
from .core import Study, number
from .dense import DenseOptions, cloud_bytes, dense_study
from .geometry import DEMO_RIG, Gates, Rig, triangulate
from .stereo_report import sparse_pdf


def example_stream():
    """Known metric motion projected to two pixel arrays before any detection."""
    rig = DEMO_RIG
    for i in range(121):
        t = i / 120
        xyz = (
            75 + 210 * math.sin(t * 2 * math.pi - 0.45),
            90 * math.cos(t * 3 * math.pi),
            1100.0 - 390 * math.sin(t * 2 * math.pi),
        )
        views = []
        for side, (x, y) in enumerate(rig.project(xyz)):
            frame = np.full((rig.height, rig.width, 3), (40, 27, 17), np.uint8)
            for u in range(20, 640, 40):
                for v in range(20, 360, 40):
                    cv2.circle(frame, (u, v), 1, (101, 78, 59), -1)
            if not (side and 48 <= i <= 52):
                if side and 88 <= i <= 90:
                    y += 7
                radius = round(28 * rig.fx_px / xyz[-1])
                centre = round(x), round(y)
                cv2.circle(frame, centre, radius, (12, 125, 243), -1, cv2.LINE_AA)
                cv2.circle(
                    frame,
                    (centre[0] - radius // 3, centre[1] - radius // 3),
                    max(2, radius // 6),
                    (68, 199, 255),
                    -1,
                    cv2.LINE_AA,
                )
            views.append(frame)
        yield i * 1000 / 30, *views, xyz


def textured_example():
    """Three frontoparallel textured boards with 20, 40 and 64 pixel shifts."""
    rng = np.random.default_rng(4401)
    texture = rng.integers(15, 241, size=(360, 740), dtype=np.uint8)
    texture = cv2.GaussianBlur(texture, (3, 3), 0.7)
    left = texture[:, :640].copy()
    right = left.copy()
    for j, d in enumerate((20, 40, 64)):
        band = slice(120 * j, 120 * j + 120)
        right[band] = texture[band, d : d + 640]
    return tuple(cv2.cvtColor(im, cv2.COLOR_GRAY2BGR) for im in (left, right))


def image_file(path: Path, rig: Rig):
    with Image.open(path) as im:
        if im.size != (rig.width, rig.height) or im.format not in ("PNG", "JPEG", "BMP", "TIFF"):
            raise ValueError(
                f"Expected a rectified {rig.width} x {rig.height} PNG, JPEG, BMP or TIFF."
            )
    data = cv2.imread(str(path), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    rig.check(data)
    return data


def unique_pair(left, right, cfg):
    """Refuse identity claims when several targets or unequal apparent sizes are present."""
    a, b = candidates(left, cfg), candidates(right, cfg)
    if len(a) > 1 or len(b) > 1:
        return None, None, "ambiguous"
    invalid = None
    if a and b and not 0.7 <= a[0].radius / b[0].radius <= 1.43:
        invalid = "size_mismatch"
    return (a[0].x, a[0].y) if a else None, (b[0].x, b[0].y) if b else None, invalid


def measurement(i, t, rig, gates, left, right, *, invalid=None, ref=None, t1=None, t2=None):
    row = triangulate(rig, gates, left, right, invalid=invalid)
    xyz_ref = ref or (None, None, None)
    z = row["z_mm"]
    err = err3 = None
    if z is not None and xyz_ref[2] is not None:
        err = z - xyz_ref[2]
        if all(v is not None for v in xyz_ref):
            err3 = math.dist((row["x_mm"], row["y_mm"], z), xyz_ref)
    return dict(
        frame_index=i,
        time_ms=t,
        left_ms=t1,
        right_ms=t2,
        **row,
        reference_x_mm=xyz_ref[0],
        reference_y_mm=xyz_ref[1],
        reference_z_mm=xyz_ref[2],
        error_z_mm=err,
        error_xyz_mm=err3,
    )


def points_file(source, rig, gates):
    """One pair per selected frame. Optional known depth is used for evaluation only."""
    rows = []
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = {"frame_index", "left_x_px", "left_y_px", "right_x_px", "right_y_px"}
        if (
            not reader.fieldnames
            or len(reader.fieldnames) != len(set(reader.fieldnames))
            or not fields.issubset(reader.fieldnames)
            or set(reader.fieldnames) - fields - {"reference_z_mm", "time_ms"}
        ):
            raise ValueError(
                "Use frame_index,left_x_px,left_y_px,right_x_px,right_y_px and optional time_ms,reference_z_mm."
            )
        for r in reader:
            if None in r or None in r.values():
                raise ValueError(f"Wrong number of fields at line {reader.line_num}.")
            i = number(int(r["frame_index"]), 0, 2**31 - 1, "Frame", integer=True)
            if rows and i <= rows[-1]["frame_index"]:
                raise ValueError("Provide unique, increasing frame indices.")
            t = number(float(r["time_ms"]), 0, 1e12, "Time") if "time_ms" in r else None
            if rows and t is not None and t <= rows[-1]["time_ms"]:
                raise ValueError("Use increasing time in milliseconds.")
            z = (
                number(float(r["reference_z_mm"]), 0.001, 1e12, "Known depth")
                if r.get("reference_z_mm", "").strip()
                else None
            )
            left, right = [
                (float(r[s + "_x_px"]), float(r[s + "_y_px"])) for s in ("left", "right")
            ]
            rows.append(measurement(i, t, rig, gates, left, right, ref=(None, None, z)))
    if not rows:
        raise ValueError("No measured pairs.")
    return rows


def depth_references(rows, source):
    """Score external axial depth measurements only after completing reconstruction."""
    checked = {}
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if sorted(reader.fieldnames or []) != ["frame_index", "reference_z_mm"]:
            raise ValueError("Provide frame_index,reference_z_mm.")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("Unexpected number of depth reference fields.")
            i = number(int(row["frame_index"]), 0, len(rows) - 1, "Frame", integer=True)
            if i in checked:
                raise ValueError("Only one depth reference per frame is allowed.")
            checked[i] = number(float(row["reference_z_mm"]), 0.001, 1e12, "Known depth")
    if not checked:
        raise ValueError("At least one independent depth reading is required.")
    result = []
    for row in rows:
        ref = checked.get(row["frame_index"])
        measured = row["z_mm"]
        error = measured - ref if measured is not None and ref is not None else None
        result.append({**row, "reference_z_mm": ref, "error_z_mm": error})
    return result


def sparse_study(rows, rig, gates, source, ids, *, detector=None, metadata=None):
    valid = [r for r in rows if r["status"] == "valid"]
    errors = [r["error_z_mm"] for r in valid if r["error_z_mm"] is not None]
    spatial = [r["error_xyz_mm"] for r in valid if r["error_xyz_mm"] is not None]

    def rms(seq):
        return float(np.sqrt(np.mean(np.square(seq)))) if seq else None

    summary = dict(
        total=len(rows),
        valid=len(valid),
        coverage=len(valid) / len(rows),
        statuses=dict(Counter(r["status"] for r in rows)),
        compared=len(errors),
        rmse_z_mm=rms(errors),
        rmse_xyz_mm=rms(spatial),
        median_z_mm=float(np.median([r["z_mm"] for r in valid])) if valid else None,
        mean_sd_z_mm=float(np.mean([r["sd_z_mm"] for r in valid])) if valid else None,
        p95_abs_z_mm=float(np.percentile(np.abs(errors), 95)) if errors else None,
        bias_z_mm=float(np.mean(errors)) if errors else None,
    )
    config = dict(
        method="sparse",
        source=source,
        rig=asdict(rig),
        gates=asdict(gates),
        input_ids=ids,
        detector=asdict(detector) if detector else None,
        **(metadata or {}),
    )
    tables = dict(
        positions=rows,
        counts=[dict(status=k, count=v) for k, v in sorted(summary["statuses"].items())],
    )
    return Study(
        "depth",
        config,
        summary,
        tables,
        sparse_pdf,
        dict(positions=rows),
        dict(rig=asdict(rig)),
        {"cloud.ply": cloud_bytes(valid)} if valid else {},
    )


def stereo_video(files, rig, gates, cfg, previews=None, rectifier=None):
    rows = []
    with capture(files[0]) as a, capture(files[1]) as b:
        clocks = [Timeline("video_pts", stream.fps, stream.assumed_fps) for stream in (a, b)]
        for i, (one, two) in enumerate(zip_longest(a.frames(), b.frames())):
            if one is None or two is None:
                raise ValueError(
                    "Stereo videos have different lengths. Export aligned frame pairs."
                )
            (left, tl), (right, tr) = one, two
            rig.check(left)
            rig.check(right)
            if rectifier:
                left, right = rectifier.pair(left, right)
            s1, s2 = clocks[0].advance(tl), clocks[1].advance(tr)
            u, v, reason = unique_pair(left, right, cfg)
            if s1.issue or s2.issue:
                reason = "clock_issue"
            elif abs(tl - tr) > gates.max_skew_ms + 1e-7:
                reason = "clock_skew"
            rows.append(
                measurement(
                    i, s1.t_ms, rig, gates, u, v, invalid=reason, t1=s1.source_ms, t2=s2.source_ms
                )
            )
            if previews:
                previews[0].append(left)
                previews[1].append(right)
    return rows


def run_depth(
    kind="example",
    files=(),
    *,
    rig: Rig | None = None,
    gates: Gates | None = None,
    detector=None,
    options=None,
    previews=None,
    rectifier=None,
    references=None,
):
    if references is not None and kind not in ("videos", "images"):
        raise ValueError("Use external depth references with marker images or videos.")
    if rectifier:
        if rig or kind not in ("videos", "images", "dense"):
            raise ValueError("Select raw stereo views and one rectification file.")
        rig = rectifier.rig

    def complete(study):
        if rectifier:
            study.configuration["preprocessing"] = "rectified in memory"
            study.artifacts["rectification"] = rectifier.parameters
        return study

    gates = gates or Gates()
    cfg = detector or DetectionConfig()
    options = options or DenseOptions()
    if kind in ("example", "texture"):
        if rig is not None and rig != DEMO_RIG:
            raise ValueError(
                "Examples have fixed calibration. Use your own inputs to change the camera model."
            )
        rig = DEMO_RIG
    if not rig:
        raise ValueError("Provide the calibration for the rectified views.")
    if kind in ("images", "videos", "dense") and len(files) != 2:
        raise ValueError("Provide left and right views.")
    ids = [file_id(file) for file in files]
    if len(ids) == 2 and ids[0] == ids[1]:
        raise ValueError("The left and right inputs are identical.")
    if kind == "points":
        return sparse_study(
            points_file(files[0], rig, gates), rig, gates, "Measured image pairs", ids
        )
    if kind == "videos":
        rows = stereo_video(files, rig, gates, cfg, previews, rectifier)
        label = "Paired local videos"
    elif kind == "example":
        rows = []
        label = "Synthetic marker sequence"
        ids = ["stereo-path-v1"]
        for i, (t, left, right, ref) in enumerate(example_stream()):
            u, v, reason = unique_pair(left, right, cfg)
            rows.append(measurement(i, t, rig, gates, u, v, invalid=reason, ref=ref, t1=t, t2=t))
            if previews:
                previews[0].append(left)
                previews[1].append(right)
    elif kind in ("images", "dense", "texture"):
        if kind == "texture":
            left, right = textured_example()
            label = "Synthetic textured planes"
            ids = ["rectified-planes-v1"]
        else:
            left, right = [image_file(p, rig) for p in files]
            if rectifier:
                left, right = rectifier.pair(left, right)
            label = "Rectified local images"
        if previews:
            previews[0].append(left)
            previews[1].append(right)
        if kind in ("dense", "texture"):
            return complete(
                dense_study(
                    left, right, rig, gates, options, label, ids, previews[2] if previews else None
                )
            )
        u, v, reason = unique_pair(left, right, cfg)
        rows = [measurement(0, None, rig, gates, u, v, invalid=reason)]
    else:
        raise ValueError("Select a supported stereo source.")
    metadata = {}
    if references is not None:
        rows = depth_references(rows, references)
        metadata["reference_id"] = file_id(references)
        metadata["reference_count"] = sum(row["reference_z_mm"] is not None for row in rows)
    return complete(sparse_study(rows, rig, gates, label, ids, detector=cfg, metadata=metadata))
