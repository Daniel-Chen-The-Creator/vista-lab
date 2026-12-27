"""Synthetic optical geometry, application paths and independent field evidence."""

import json
from dataclasses import asdict, replace
from pathlib import Path

import cv2
import numpy as np
import pytest
from pypdf import PdfReader

from vista_lab.cli import main
from vista_lab.research.geometry import DEMO_RIG
from vista_lab.research.rectify import FORMAT, Rectification, projection
from vista_lab.research.stereo import depth_references, example_stream, run_depth
from vista_lab.research.stereo_calibration import Board, paired_files, read_observations, solve

ROOT = Path(__file__).resolve().parents[1]
BOARD = Board(9, 6, 20.0, 2)
SIZE = (800, 600)
CAMERA = np.array([[750.0, 0.0, 399.5], [0.0, 750.0, 299.5], [0.0, 0.0, 1.0]])
BASELINE = 65.0


def poses(directory=None):
    """Known 20 mm pitch and 65 mm baseline. Synthetic cameras have zero lens distortion."""
    rng = np.random.default_rng(3085)
    pairs = []
    pattern = np.zeros((7 * 80, 10 * 80), np.uint8)
    yy, xx = np.indices(pattern.shape)
    pattern[:] = ((xx // 80 + yy // 80) % 2) * 255
    for i in range(12):
        r = rng.uniform([-0.43, -0.45, -0.25], [0.43, 0.45, 0.25])
        t = rng.uniform([-140.0, -100.0, 525.0], [50.0, 22.0, 880.0])

        def image_points(xyz, side, r=r, t=t):
            shift = t - [side * BASELINE, 0, 0]
            pts, _ = cv2.projectPoints(xyz, r, shift, CAMERA, None)
            return pts.reshape(-1, 2).astype(np.float32)

        pair = tuple(image_points(BOARD.array(), side) for side in range(2))
        pairs.append(pair)
        if not directory:
            continue
        outline = np.array(
            [[-20.0, -20.0, 0], [180.0, -20.0, 0], [180.0, 120.0, 0], [-20.0, 120.0, 0]]
        )
        source = np.float32([[0, 0], [800, 0], [800, 560], [0, 560]]) - 0.5
        for side, name in enumerate(("left", "right")):
            dest = image_points(outline, side)
            H = cv2.getPerspectiveTransform(source, dest)
            frame = cv2.warpPerspective(pattern, H, SIZE, borderValue=192)
            frame = cv2.GaussianBlur(frame, (3, 3), 0.6)
            assert cv2.imwrite(str(directory / f"{name}{i:02}.png"), frame)
    return pairs


def test_reserved_poses_cannot_change_fit():
    pairs = poses()
    params, summary, _ = solve(SIZE, pairs, BOARD)
    assert summary["accepted"] and summary["check_pairs"] == 2
    assert params["rig"]["baseline_mm"] == pytest.approx(BASELINE, abs=0.05)
    changed = [(left, right + [0.0, 12.0]) for left, right in pairs[-2:]]
    second, check, _ = solve(SIZE, pairs[:-2] + changed, BOARD)
    assert params == second
    assert not check["accepted"]
    assert check["median_after_px"] > 10
    with pytest.raises(ValueError, match="left view first"):
        solve(SIZE, [(right, left) for left, right in pairs], BOARD)
    with pytest.raises(ValueError, match="Duplicate"):
        solve(SIZE, pairs[:-1] + [pairs[0]], BOARD)
    with pytest.raises(ValueError):
        solve(SIZE, pairs[:8], BOARD)
    with pytest.raises(ValueError):
        replace(BOARD, square_mm=0)


def test_images_and_cli_calibration(tmp_path):
    folder = tmp_path / "pairs"
    folder.mkdir()
    poses(folder)
    args = ["--home", str(tmp_path), "depth", "--calibrate", str(folder)]
    assert main(args) == 2
    assert main([*args, "--square-mm", "20"]) == 0
    (out,) = list((tmp_path / "research").iterdir())
    assert len(PdfReader(out / "report.pdf").pages) == 2
    params = Rectification.read(out / "rectification.json")
    assert params.rig.baseline_mm == pytest.approx(BASELINE, abs=2.0)
    left, right = paired_files(folder)[-1]
    assert (
        main(
            [
                "--home",
                str(tmp_path),
                "depth",
                "--images",
                str(left),
                str(right),
                "--rectification",
                str(out / "rectification.json"),
            ]
        )
        == 0
    )
    (folder / "left99.png").write_bytes(left.read_bytes())
    with pytest.raises(ValueError, match="same suffix"):
        paired_files(folder)
    (folder / "right99.png").write_bytes(right.read_bytes())
    with pytest.raises(ValueError, match="Repeated"):
        read_observations(paired_files(folder), BOARD)


def identity_rig():
    return dict(
        format=FORMAT,
        rig=asdict(DEMO_RIG),
        **{
            side: dict(
                intrinsic=projection(DEMO_RIG, side).tolist(),
                rotation=np.eye(3).tolist(),
                distortion=[0.0] * 5,
            )
            for side in ("left", "right")
        },
    )


def test_bad_rectification_rejected():
    for key, value in [
        ("distortion", [np.nan] * 5),
        ("intrinsic", [[1, 0, 0]]),
        ("rotation", np.zeros((3, 3)).tolist()),
    ]:
        data = identity_rig()
        data["right"][key] = value
        with pytest.raises(ValueError):
            Rectification.parse(data)
    with pytest.raises(ValueError):
        Rectification.parse({"format": "wrong"})


def test_marker_external_reference_after_measurement(tmp_path):
    params = Rectification.parse(identity_rig())
    _, left, right, _ = next(example_stream())
    pair = [tmp_path / "left.png", tmp_path / "right.png"]
    for path, im in zip(pair, (left, right), strict=True):
        assert cv2.imwrite(str(path), im)
    ref = tmp_path / "ref.csv"
    header = "frame_index,reference_z_mm\n"
    ref.write_text(header + "0,940\n")
    first = run_depth("images", pair, rectifier=params, references=ref)
    ref.write_text(header + "0,1040\n")
    other = run_depth("images", pair, rig=DEMO_RIG, references=ref)
    assert first.summary["median_z_mm"] == other.summary["median_z_mm"]
    assert first.summary["bias_z_mm"] - other.summary["bias_z_mm"] == pytest.approx(100)
    out = first.save(tmp_path)
    assert (out / "rectification.json").is_file()
    assert first.configuration["reference_count"] == 1
    rows = first.tables["positions"]
    for txt in ["0,90\n0,90\n", "1,820\n", "0,nan\n", "0,-1\n", ""]:
        ref.write_text(header + txt)
        with pytest.raises(ValueError):
            depth_references(rows, ref)
    with pytest.raises(ValueError):
        run_depth("dense", pair, rig=DEMO_RIG, references=ref)


def test_field_depth_evidence():
    folder = ROOT / "examples/validation"
    rig = json.loads((folder / "rig.json").read_text())
    assert [row["suffix"] for row in rig["poses"] if row["split"] == "check"] == [
        "11",
        "12",
        "13",
        "14",
    ]
    assert rig["summary"]["corners"] == 216 and rig["units"] == "board squares"
    evidence = json.loads((folder / "range.json").read_text())
    assert len(evidence["frames"]) == 108
    summary = evidence["summary"]
    for k in ("all", "boxes", "tram", "cyclist"):
        for metric in ("accepted", "reference"):
            assert sum(row[k][metric] for row in evidence["frames"]) == summary[k][metric]
        assert summary[k]["coverage"] == pytest.approx(
            summary[k]["accepted"] / summary[k]["reference"]
        )
        assert 0 <= summary[k]["median_abs_m"] <= summary[k]["p95_abs_m"]
    assert (
        sum(
            summary[k]["reference"] for k in ("under_10m", "10_to_20m", "20_to_40m", "40m_and_over")
        )
        == summary["all"]["reference"]
    )


def test_nearest_laser_surface_and_rotated_box(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from validate_range import inside, project_laser

    xyz = np.array([[0.0, 0.0, 8.0], [0.0, 0.0, 2.0], [0.0, 0.0, -5.0], [20.0, 0.0, 3.0]])
    u, v, z, _ = project_laser(xyz, DEMO_RIG, np.eye(3), np.zeros(3))
    assert list(u) == [320] and list(v) == [180] and list(z) == [2.0]
    points = np.array([[0.0, 1.9, 1.0], [1.9, 0.0, 0.2], [0.0, 0.0, -0.1]])
    mask = inside(points, np.zeros(3), np.pi / 2, [4.0, 2.0, 2.0])
    assert mask.tolist() == [True, False, False]


def test_translation_alone_is_insufficient():
    base = BOARD.array()[:, :2] * 1.1 + np.float32([80, 110])
    shifted = [(base + [15 * i, 0], base + [15 * i - 55, 0]) for i in range(10)]
    with pytest.raises(ValueError, match="tilt"):
        solve(SIZE, shifted, BOARD)


def test_relative_speed_and_unassigned_returns(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from validate_range import speed_bands

    points = np.array([[k * 3.0, 0.0, 0.5] for k in range(6)])
    current = [(k, "Car", np.array([3 * k, 0, 0]), 0, np.ones(3)) for k in range(5)]
    previous = {
        k: item[2] + [0, 0, v]
        for k, (item, v) in enumerate(zip(current[:4], [0, 5, -10, 2], strict=True))
    }
    axis = np.array([0.0, 0.0, 1.0])
    groups = speed_bands(points, current + [current[3]], previous, axis, 1.0)
    assert [np.flatnonzero(m).tolist() for m in groups.values()] == [[0], [1], [2], [3, 4]]
    with pytest.raises(ValueError):
        speed_bands(points, current, previous, axis, 0)
    summary = json.loads((ROOT / "examples/validation/range.json").read_text())["summary"]
    for metric in ["accepted", "reference"]:
        assert sum(summary[k][metric] for k in groups) == summary["boxes"][metric]


def test_printable_chessboard_geometry():
    from pypdf.generic import ContentStream

    pdf = PdfReader(ROOT / "output/pdf/VISTA-Lab-Stereo-Target.pdf")
    rects = [
        np.array([float(v) for v in values]) * 25.4 / 72
        for values, op in ContentStream(pdf.pages[0].get_contents(), pdf).operations
        if op == b"re" and float(values[2]) < 100
    ]
    assert len(rects) == 35
    board = np.array(rects)
    assert np.allclose(board[:, 2:], 20, atol=1e-4)
    coords = np.rint((board[:, :2] - board[:, :2].min(axis=0)) / 20).astype(int)
    assert {tuple(p) for p in coords} == {
        (x, y) for x in range(10) for y in range(7) if (x + y) % 2 == 0
    }
