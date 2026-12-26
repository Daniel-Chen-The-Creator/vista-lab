"""Regression tests for the stereo checkpoint and the numeric exports."""

import json
from dataclasses import replace
from itertools import islice
from pathlib import Path

import cv2
import numpy as np
import pytest

from vista_lab.research.dense import DenseOptions, probe
from vista_lab.research.geometry import DEMO_RIG, Gates, Rig, triangulate
from vista_lab.research.stereo import example_stream, run_depth

ROOT = Path(__file__).resolve().parents[1]


def test_nonzero_principal_offset_and_anisotropic_pixels():
    rig = replace(DEMO_RIG, cx_right_px=344.5, fy_px=588)
    for xyz in [(0, 0, 1500), (91, -40, 750), (-23, 73, 3000)]:
        row = triangulate(rig, Gates(), *rig.project(xyz))
        assert row["status"] == "valid"
        assert row["corrected_px"] == pytest.approx(row["disparity_px"] + 25)
        assert [row[k] for k in ("x_mm", "y_mm", "z_mm")] == pytest.approx(xyz)
        assert row["sd_z_mm"] == pytest.approx(2**0.5 * 0.5 * xyz[2] ** 2 / 45000)


@pytest.mark.parametrize(
    ("right", "reason"),
    [
        (None, "missing_right"),
        ((110, 100), "small_disparity"),
        ((100, 100), "small_disparity"),
        ((70, 102), "vertical_error"),
    ],
)
def test_no_false_depth(right, reason):
    row = triangulate(DEMO_RIG, Gates(), (100, 100), right)
    assert row["status"] == reason
    assert row["z_mm"] is None and row["sd_z_mm"] is None


def test_reject_unusable_calibration():
    for kw in [dict(baseline_mm=0), dict(rectified=False), dict(fx_px=float("nan"))]:
        with pytest.raises(ValueError):
            replace(DEMO_RIG, **kw)
    with pytest.raises(ValueError):
        triangulate(DEMO_RIG, Gates(), (640, 0), (520, 0))
    with pytest.raises(ValueError):
        DenseOptions(disparities=33)
    with pytest.raises(ValueError):
        run_depth("images")


def test_published_motion_and_rejections(tmp_path):
    s = run_depth()
    stored = json.loads((ROOT / "examples/research/depth/results.json").read_text())["summary"]
    assert (
        s.summary["statuses"]
        == stored["statuses"]
        == dict(valid=113, missing_right=5, vertical_error=3)
    )
    assert s.summary["rmse_z_mm"] == pytest.approx(stored["rmse_z_mm"], abs=0.02)
    out = s.save(tmp_path)
    assert Rig.read(out / "rig.json") == DEMO_RIG
    assert "element vertex 113\n" in (out / "cloud.ply").read_text()


@pytest.mark.parametrize("scale", [1, 2])
def test_sample_three_planes_and_map_export(tmp_path, scale):
    s = run_depth("texture", options=DenseOptions(scale=scale, disparities=128 // scale))
    out = s.save(tmp_path)
    path = out / "depth.npz"
    with np.load(path, allow_pickle=False) as data:
        assert set(data) == {"disparity_px", "z_mm", "valid"}
        assert data["valid"].shape == (360, 640)
        assert np.array_equal(np.isfinite(data["z_mm"]), data["valid"])
        assert int(data["valid"].sum()) == s.summary["valid"]
    for v, d in [(60, 20), (180, 40), (300, 64)]:
        row = probe(path, DEMO_RIG, 320, v)
        assert row["disparity_px"] == pytest.approx(d, abs=0.25)
        assert row["z_mm"] == pytest.approx(45000 / d, rel=0.02)
    assert probe(path, DEMO_RIG, 0, 0)["status"] == "unmatched"
    with pytest.raises(ValueError):
        probe(path, DEMO_RIG, -1, 0)


def test_measured_points_are_independent_of_known_depth(tmp_path):
    path = tmp_path / "points.csv"
    header = "frame_index,left_x_px,left_y_px,right_x_px,right_y_px,reference_z_mm\n"
    row = "1,320,180,290,180,1600\n"
    path.write_text(header + row)
    s = run_depth("points", [path], rig=DEMO_RIG)
    assert s.summary["rmse_z_mm"] == 100
    assert s.tables["positions"][0]["z_mm"] == 1500
    path.write_text(header + row + row)
    with pytest.raises(ValueError, match="increasing"):
        run_depth("points", [path], rig=DEMO_RIG)


def test_local_stereo_inputs_and_time_gate(tmp_path):
    frames = list(islice(example_stream(), 6))
    imgs = [tmp_path / f"{k}.png" for k in (1, 2)]
    for k, path in enumerate(imgs, 1):
        assert cv2.imwrite(str(path), frames[0][k])
    assert run_depth("images", imgs, rig=DEMO_RIG).summary["valid"] == 1
    with pytest.raises(ValueError, match="identical"):
        run_depth("images", imgs[:1] * 2, rig=DEMO_RIG)

    def record(k, fps, count):
        path = tmp_path / f"{k}-{fps}-{count}.avi"
        out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (640, 360))
        assert out.isOpened()
        try:
            for frame in frames[:count]:
                out.write(frame[k])
        finally:
            out.release()
        return path

    a = record(1, 30, 6)
    assert run_depth("videos", [a, record(2, 30, 6)], rig=DEMO_RIG).summary["valid"] == 6
    assert (
        run_depth("videos", [a, record(2, 15, 6)], rig=DEMO_RIG).summary["statuses"]["clock_skew"]
        == 5
    )
    with pytest.raises(ValueError, match="different lengths"):
        run_depth("videos", [a, record(2, 30, 4)], rig=DEMO_RIG)
