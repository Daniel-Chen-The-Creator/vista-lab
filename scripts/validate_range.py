"""Depth against independent laser returns in KITTI raw 2011-09-26 drive 0001."""

import argparse
import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
from field_sources import checked, save
from validate_clock import DRIVE, PREFIX, timestamps

from vista_lab.research.dense import DenseOptions, compact_stereo
from vista_lab.research.geometry import Gates, Rig


def matrices(archive, name):
    values = {}
    for line in archive.read(f"2011_09_26/{name}.txt").decode().splitlines():
        key, body = line.split(":", 1)
        if key != "calib_time":
            values[key] = np.array(body.split(), float)
    return values


def calibration(root):
    with ZipFile(checked(root, "2011_09_26_calib.zip")) as z:
        c = matrices(z, "calib_cam_to_cam")
        v = matrices(z, "calib_velo_to_cam")
    left = c["P_rect_00"].reshape(3, 4)
    right = c["P_rect_01"].reshape(3, 4)
    if not np.allclose(left[:, :3], right[:, :3]) or np.any(left[:, 3]) or np.any(right[1:, 3]):
        raise ValueError("Expected the rectified monochrome KITTI pair.")
    f = left[0, 0]
    rig = Rig(
        True,
        *map(int, c["S_rect_00"]),
        float(f),
        float(left[1, 1]),
        float(left[0, 2]),
        float(right[0, 2]),
        float(left[1, 2]),
        float(-1000 * right[0, 3] / f),
    )
    rect = c["R_rect_00"].reshape(3, 3)
    return rig, rect @ v["R"].reshape(3, 3), rect @ v["T"]


def boxes(root):
    with ZipFile(checked(root, "2011_09_26_drive_0001_tracklets.zip")) as z:
        # Exact archive digest is checked before parsing a fixed member.
        xml = ET.fromstring(z.read(f"{PREFIX}/tracklet_labels.xml"))
    result = defaultdict(list)
    for k, item in enumerate(xml.findall("tracklets/item")):
        kind = item.findtext("objectType")
        size = [float(item.findtext(a)) for a in ("l", "w", "h")]
        first = int(item.findtext("first_frame"))
        for i, pose in enumerate(item.findall("poses/item"), first):
            x, y, z, yaw = [float(pose.findtext(a)) for a in ("tx", "ty", "tz", "rz")]
            if any(abs(float(pose.findtext(a))) > 1e-6 for a in ("rx", "ry")):
                raise ValueError("Expected tracklet rotation around the vertical axis only")
            result[i].append((k, kind, np.array([x, y, z]), yaw, np.array(size)))
    return result


def inside(xyz, centre, yaw, size):
    """KITTI boxes use the bottom centre and a positive vertical axis."""
    c, s = math.cos(yaw), math.sin(yaw)
    dx, dy, dz = (xyz - centre).T
    return (
        (np.abs(c * dx + s * dy) <= size[0] / 2)
        & (np.abs(c * dy - s * dx) <= size[1] / 2)
        & (dz >= 0)
        & (dz <= size[2])
    )


def project_laser(xyz, rig, R, t):
    """Keep the nearest projected laser return at each left-camera pixel."""
    cam = xyz @ R.T + t
    front = np.flatnonzero(np.isfinite(cam).all(axis=1) & (cam[:, 2] > 0))
    x, y, z = cam[front].T
    u = np.rint(rig.fx_px * x / z + rig.cx_left_px).astype(np.int64)
    v = np.rint(rig.fy_px * y / z + rig.cy_px).astype(np.int64)
    ids = np.flatnonzero((u >= 0) & (u < rig.width) & (v >= 0) & (v < rig.height))
    keys = v[ids] * rig.width + u[ids]
    order = np.lexsort((z[ids], keys))
    chosen = ids[order[np.unique(keys[order], return_index=True)[1]]]
    return u[chosen], v[chosen], z[chosen], xyz[front[chosen]]


def metrics(reference, estimate):
    valid = np.isfinite(estimate)
    diff = estimate[valid] - reference[valid]
    scores = dict(
        reference=len(reference),
        median_reference_m=float(np.median(reference)) if len(reference) else None,
        accepted=len(diff),
        coverage=float(valid.mean()) if len(reference) else None,
    )
    values = {
        "median_abs_m": None,
        "p95_abs_m": None,
        "bias_m": None,
        "mae_m": None,
        "rmse_m": None,
        "over_1m": None,
    }
    if len(diff):
        d = np.abs(diff)
        values.update(
            median_abs_m=float(np.median(d)),
            p95_abs_m=float(np.percentile(d, 95)),
            bias_m=float(diff.mean()),
            mae_m=float(d.mean()),
            rmse_m=float(np.sqrt((d * d).mean())),
            over_1m=int((d > 1).sum()),
        )
    return {**scores, **values}


def speed_bands(laser, current, previous, axis, dt):
    """Assign a speed only for returns in one box with an adjacent earlier pose."""
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError("Scan times must increase.")
    counts = np.zeros(len(laser), dtype=int)
    speeds = np.full(len(laser), np.nan)
    for track, _, centre, yaw, size in current:
        mask = inside(laser, centre, yaw, size)
        counts[mask] += 1
        if track in previous:
            speeds[mask] = abs(float(axis @ (centre - previous[track]))) / dt
    speeds[counts != 1] = np.nan
    return {
        "speed_under_5": speeds < 5,
        "speed_5_to_10": (speeds >= 5) & (speeds < 10),
        "speed_over_or_equal_10": speeds >= 10,
        "speed_unknown": (counts > 0) & ~np.isfinite(speeds),
    }


def run(root):
    cv2.setNumThreads(1)
    rig, R, t = calibration(root)
    gates = Gates()
    options = DenseOptions()
    by_frame = boxes(root)
    timeline = []
    archive = checked(root, DRIVE + ".zip")
    groups = defaultdict(list)
    with ZipFile(archive) as z:
        left_times = timestamps(z, "image_00")
        right_times = timestamps(z, "image_01")
        scan_times = timestamps(z, "velodyne_points")
        for i, stamp in enumerate(left_times):
            stem = f"{i:010}"
            images = []
            for side in ("00", "01"):
                view = z.read(f"{PREFIX}/image_{side}/data/{stem}.png")
                images.append(cv2.imdecode(np.frombuffer(view, np.uint8), cv2.IMREAD_GRAYSCALE))
            # Laser data and box positions are inaccessible to the correspondence routine.
            scan = compact_stereo(*images, rig, gates, options)
            points = z.read(f"{PREFIX}/velodyne_points/data/{stem}.bin")
            xyz = np.frombuffer(points, dtype="<f4").reshape(-1, 4)[:, :3].astype(np.float64)
            u, v, ref, laser = project_laser(xyz, rig, R, t)
            est = scan.z_mm[v, u].astype(np.float64) / 1000
            skew = float(abs(right_times[i] - stamp) / 1e6)
            if skew > gates.max_skew_ms:
                est[:] = np.nan
            tagged = np.zeros(len(ref), bool)
            tram = np.zeros_like(tagged)
            cyclist = np.zeros_like(tagged)
            for _, kind, centre, yaw, size in by_frame[i]:
                mask = inside(laser, centre, yaw, size)
                tagged |= mask
                if kind == "Tram":
                    tram |= mask
                if kind == "Cyclist":
                    cyclist |= mask
            # Post hoc stratification. Absolute velocity in the moving camera frame.
            previous = {item[0]: item[2] for item in by_frame[i - 1]}
            dt = (scan_times[i] - scan_times[i - 1]) / 1e9 if i else 1.0
            for key, mask in speed_bands(laser, by_frame[i], previous, R[2], dt).items():
                groups[key].append((ref[mask], est[mask]))
            groups["all"].append((ref, est))
            for label, mask in (("boxes", tagged), ("tram", tram), ("cyclist", cyclist)):
                groups[label].append((ref[mask], est[mask]))
            timeline.append(
                dict(
                    frame=i,
                    time_s=float((stamp - left_times[0]) / 1e9),
                    skew_ms=skew,
                    all=metrics(ref, est),
                    boxes=metrics(ref[tagged], est[tagged]),
                    tram=metrics(ref[tram], est[tram]),
                    cyclist=metrics(ref[cyclist], est[cyclist]),
                )
            )
    summary = {}
    for label, arrays in groups.items():
        ref, est = (np.concatenate(v) for v in zip(*arrays, strict=True))
        summary[label] = metrics(ref, est)
        if label == "all":
            for key, mask in (
                ("under_10m", ref < 10),
                ("10_to_20m", (ref >= 10) & (ref < 20)),
                ("20_to_40m", (ref >= 20) & (ref < 40)),
                ("40m_and_over", ref >= 40),
            ):
                summary[key] = metrics(ref[mask], est[mask])
    return dict(
        drive=DRIVE,
        rig=asdict(rig),
        matching=asdict(options),
        gates=asdict(gates),
        summary=summary,
        frames=timeline,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", required=True, type=Path)
    result = run(cli.parse_args().source)
    for name, r in result["summary"].items():
        print(name, r["reference"], r["accepted"], r["median_abs_m"], r["p95_abs_m"])
    save("range.json", result)
