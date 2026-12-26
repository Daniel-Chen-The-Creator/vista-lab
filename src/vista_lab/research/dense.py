"""Rectified stereo correspondence, symmetric consistency and numeric metric export."""

from __future__ import annotations

import io
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from .core import Study, number
from .geometry import Gates, Rig
from .paper import ResearchPaper, fmt, percent


@dataclass(frozen=True)
class DenseOptions:
    disparities: int = 128
    min_px: int = 0
    block: int = 5
    scale: int = 1
    lr_error_px: float = 1.0

    def __post_init__(self):
        number(self.disparities, 16, 1024, "Disparity search span", integer=True)
        number(self.min_px, -1024, 1024, "Minimum disparity", integer=True)
        number(self.block, 3, 17, "Block width", integer=True)
        number(self.lr_error_px, 0, 16, "Round-trip tolerance")
        if not self.block % 2 or self.disparities % 16:
            raise ValueError("Use an odd block size and a disparity range divisible by 16.")
        if type(self.scale) is not int or self.scale not in (1, 2, 4):
            raise ValueError("Use a matching scale of 1, 2 or 4.")


@dataclass
class DenseMap:
    disparity_px: np.ndarray
    z_mm: np.ndarray
    valid: np.ndarray
    stats: dict

    def to_bytes(self):
        stream = io.BytesIO()
        np.savez_compressed(
            stream, disparity_px=self.disparity_px, z_mm=self.z_mm, valid=self.valid
        )
        return stream.getvalue()

    def preview(self):
        """Blue represents near surfaces and pale marks indicate greater depth."""
        low, high = np.percentile(self.z_mm[self.valid], [2, 98])
        level = np.zeros_like(self.z_mm)
        if high > low:
            level[self.valid] = np.clip((self.z_mm[self.valid] - low) / (high - low), 0, 1)
        bgr = np.zeros((*self.valid.shape, 3), np.uint8)
        near = np.array([204.0, 99.0, 2.0])
        far = np.array([255.0, 248.0, 231.0])
        bgr[self.valid] = (near + level[self.valid, None] * (far - near)).astype(np.uint8)
        return bgr


def compact_stereo(left, right, rig: Rig, gates: Gates, opt: DenseOptions) -> DenseMap:
    """Compute both directions at the selected scale. Store full-resolution pixel units."""
    rig.check(left)
    rig.check(right)
    width, height = rig.width // opt.scale, rig.height // opt.scale
    if rig.width % opt.scale or rig.height % opt.scale:
        raise ValueError("Choose a scale that divides both calibrated image dimensions.")
    if (
        width <= opt.disparities + max(abs(opt.min_px), opt.block) + opt.block
        or height < opt.block * 2
    ):
        raise ValueError("Reduce the disparity span or use larger images.")
    if width * height * opt.disparities > 2_700_000_000:
        raise ValueError("Choose half-resolution matching or a smaller disparity span.")

    def grey(im):
        gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) if im.ndim == 3 else im
        if opt.scale > 1:
            gray = cv2.resize(gray, (width, height), interpolation=cv2.INTER_AREA)
        return gray

    lgray, rgray = grey(left), grey(right)
    matcher = cv2.StereoSGBM_create(
        minDisparity=opt.min_px,
        numDisparities=opt.disparities,
        blockSize=opt.block,
        P1=8 * opt.block**2,
        P2=32 * opt.block**2,
        disp12MaxDiff=1,
        preFilterCap=31,
        uniquenessRatio=10,
        speckleWindowSize=60,
        speckleRange=2,
        mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY,
    )
    d = matcher.compute(lgray, rgray).astype(np.float32) / 16.0
    # Mirroring the views avoids sign ambiguities and uses the same disparity search.
    reverse = (
        np.fliplr(matcher.compute(np.fliplr(rgray), np.fliplr(lgray))).astype(np.float32) / 16.0
    )
    xr = np.rint(np.arange(width, dtype=np.float32) - d).astype(np.int32)
    dm = np.take_along_axis(reverse, np.clip(xr, 0, width - 1), axis=1)
    forward = (d >= opt.min_px) & (xr >= 0) & (xr < width)
    matched = forward & (dm >= opt.min_px) & (np.abs(dm - d) * opt.scale <= opt.lr_error_px)
    d *= opt.scale
    good = matched & ((d + rig.offset) >= gates.min_disparity_px)
    stats = dict(
        grid_width=width,
        grid_height=height,
        grid_total=int(d.size),
        grid_forward=int(forward.sum()),
        grid_consistent=int(matched.sum()),
        grid_valid=int(good.sum()),
    )
    if not good.any():
        raise ValueError(
            "No consistent positive disparities. Check left and right order, rectification, texture and search range."
        )
    if opt.scale > 1:
        d = d.repeat(opt.scale, axis=0).repeat(opt.scale, axis=1)
        good = good.repeat(opt.scale, axis=0).repeat(opt.scale, axis=1)
    d[~good] = np.nan
    z = np.full_like(d, np.nan)
    z[good] = rig.fx_px * rig.baseline_mm / (d[good] + rig.offset)
    return DenseMap(d, z, good, stats)


def cloud_bytes(rows):
    fields = ("x_mm", "y_mm", "z_mm")
    text = "ply\nformat ascii 1.0\ncomment VISTA Lab left camera frame in millimetres\n"
    text += f"element vertex {len(rows)}\nproperty double x\nproperty double y\nproperty double z\nend_header\n"
    return (
        text + "".join(" ".join(f"{r[field]:.9f}" for field in fields) + "\n" for r in rows)
    ).encode("ascii")


def cloud(mapping: DenseMap, rig: Rig, limit=14000):
    """Deterministic sample of the valid map for inspection, without source colours."""
    indices = np.flatnonzero(mapping.valid)
    keep = indices[np.linspace(0, len(indices) - 1, min(len(indices), limit), dtype=int)]
    y, x = np.divmod(keep, rig.width)
    xyz = mapping.z_mm[y, x]
    return [
        dict(
            u_px=int(u),
            v_px=int(v),
            x_mm=(float(u) - rig.cx_left_px) * float(z) / rig.fx_px,
            y_mm=(float(v) - rig.cy_px) * float(z) / rig.fy_px,
            z_mm=float(z),
        )
        for u, v, z in zip(x, y, xyz, strict=True)
    ]


def probe(path: Path, rig: Rig, u: int, v: int):
    number(u, 0, rig.width - 1, "Column", integer=True)
    number(v, 0, rig.height - 1, "Row", integer=True)
    with np.load(path, allow_pickle=False) as f:
        if not f["valid"][v, u]:
            return dict(u_px=u, v_px=v, status="unmatched")
        z = float(f["z_mm"][v, u])
        return dict(
            u_px=u,
            v_px=v,
            status="valid",
            x_mm=(u - rig.cx_left_px) * z / rig.fx_px,
            y_mm=(v - rig.cy_px) * z / rig.fy_px,
            z_mm=z,
            disparity_px=float(f["disparity_px"][v, u]),
        )


def dense_study(left, right, rig, gates, opt, source, ids, preview=None):
    scan = compact_stereo(left, right, rig, gates, opt)
    if preview is not None:
        preview.append(scan.preview())
    points = cloud(scan, rig)
    ds = scan.z_mm[scan.valid]
    qvals = np.percentile(ds, [2, 10, 25, 50, 75, 90, 98])
    quantiles = [
        dict(percentile=q, z_mm=float(v))
        for q, v in zip([2, 10, 25, 50, 75, 90, 98], qvals, strict=True)
    ]
    info = dict(
        **scan.stats,
        total=rig.width * rig.height,
        valid=int(ds.size),
        coverage=float(scan.valid.mean()),
        median_z_mm=float(qvals[3]),
        low_mm=float(qvals[0]),
        high_mm=float(qvals[-1]),
        cloud_points=len(points),
    )
    config = dict(
        method="dense",
        source=source,
        input_ids=ids,
        rig=asdict(rig),
        gates=asdict(gates),
        matching=asdict(opt),
    )
    return Study(
        "depth",
        config,
        info,
        dict(points=points, quantiles=quantiles),
        dense_pdf,
        dict(points=points, quantiles=quantiles),
        dict(rig=asdict(rig)),
        dict({"cloud.ply": cloud_bytes(points), "depth.npz": scan.to_bytes()}),
    )


def dense_pdf(study, path):
    m, c = study.summary, study.configuration
    rig, opt = c["rig"], c["matching"]
    p = ResearchPaper(path, "Dense stereo reconstruction")
    p.page(
        "01   Stereo depth",
        "Depth along the optical axis",
        f"{c['source']}. Symmetric stereo matching estimates a depth for each supported pixel. The coordinate frame is fixed to the left camera.",
    )
    p.measures(
        [
            ("Valid pixels", f"{m['valid']:,}"),
            ("Coverage", percent(m["coverage"])),
            ("Median (mm)", fmt(m["median_z_mm"], 1)),
        ]
    )
    table = study.tables["quantiles"]
    p.table(
        307,
        ["Depth percentile", "Axial distance (mm)"],
        [(f"{r['percentile']}%", fmt(r["z_mm"])) for r in table],
        [245, 275],
    )
    p.notes(
        [
            (
                "Distribution",
                f"Reported percentiles use only pixels that pass the match and geometry checks. Missing areas remain undefined. The export samples {m['cloud_points']:,} valid positions for the point cloud and provides the complete numeric map separately.",
            ),
            (
                "Interpretation",
                "Axial depth measures the distance to the image plane along the viewing axis. Coverage describes where correspondence succeeded. Accuracy requires an independent depth reference.",
            ),
        ],
        top=561,
        step=87,
        size=10.8,
    )
    p.page(
        "02   Reconstruction method",
        "From disparity to distance",
        "The rectified views share horizontal epipolar lines. Optical centre offsets are included in the effective disparity before triangulation.",
    )
    p.notes(
        [
            (
                "Camera model",
                f"The input size is {rig['width']} x {rig['height']} pixels. Horizontal focal length is {rig['fx_px']:g} px. The baseline is {rig['baseline_mm']:g} mm. Add {rig['cx_right_px'] - rig['cx_left_px']:g} px to the left minus right image coordinate. Depth equals focal length times baseline divided by corrected disparity.",
            ),
            (
                "Stereo correspondence",
                f"OpenCV semi-global block matching uses a {opt['block']} px block and {opt['disparities']} disparities starting at {opt['min_px']} on a {m['grid_width']} x {m['grid_height']} grid. Values are expressed in original pixel units after matching.",
            ),
            (
                "Reverse check",
                f"Of {m['grid_total']:,} grid cells, {m['grid_forward']:,} have a forward match. A reverse search must agree within {opt['lr_error_px']:g} input pixels. The corrected disparity must be at least {c['gates']['min_disparity_px']:g} px. The final grid has {m['grid_valid']:,} accepted samples.",
            ),
            (
                "Resolution and export",
                "A reduced grid uses nearest-cell expansion. Adjacent output pixels can share a disparity. The NPZ file includes disparity in pixels, depth in millimetres and a validity mask. The PLY and CSV files use the same sampled 3D coordinates.",
            ),
            (
                "Limitations",
                "Repeated texture, specular surfaces, occlusion, calibration error and a changing scene can invalidate correspondence. A reverse check cannot establish that a match represents the same physical surface.",
            ),
        ],
        step=107,
    )
    p.save()
