import csv
import json
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np
import pytest

from vista_lab.board import calibrate_board, marker_centres, synthetic_board
from vista_lab.calibration import Calibration, fit_plane
from vista_lab.db import Store
from vista_lab.exports import tables
from vista_lab.replay import view
from vista_lab.run import video_run

ROOT = Path(__file__).resolve().parents[1]
PAIRS = json.loads((ROOT / "examples/control-points.json").read_text())


def test_marker_detection_and_validation(tmp_path):
    image = synthetic_board()
    assert len(marker_centres(image)) == 16
    plane = calibrate_board(image, "bench")
    assert len(plane.fit) == 12 and len(plane.checks) == 4
    assert plane.check_rmse_mm < 0.25 and plane.max_error_mm < 0.4
    path = tmp_path / "calibration.json"
    plane.save(path)
    assert Calibration.load(path).calibration_id == plane.calibration_id
    evidence = asdict(plane)
    evidence["matrix"][0][2] += 2
    with pytest.raises(ValueError, match="Recalibrate"):
        Calibration.restore(evidence)
    with pytest.raises(ValueError):
        calibrate_board(np.full_like(image, 255), "bench")
    with pytest.raises(ValueError, match="tolerance"):
        calibrate_board(image, "bench", 0.001)


def test_four_points_units_and_guards():
    cal = fit_plane(**PAIRS)
    assert cal.position_velocity(240, 240, 20, -10) == pytest.approx([100, 100, 10, -5])
    assert cal.position_velocity(10, 40) == (None, None, None, None)
    with pytest.raises(ValueError, match="Recalibrate"):
        cal.check_setup(320, 240, cal.setup_id)
    with pytest.raises(ValueError, match="Recalibrate"):
        cal.check_setup(640, 480, "moved")
    with pytest.raises(ValueError, match="overlap"):
        fit_plane(**{**PAIRS, "checks": [PAIRS["fit"][0]]})


@pytest.mark.parametrize(
    "points",
    [
        [[30, 30, 2, 4], [60, 60, 4, 8], [70, 70, 6, 12], [210, 210, 8, 16]],
        [[20, 20, 0, 0], [30, 20, 10, 0], [25, 30, 5, 10], [20, 30, 0, 10]],
        [[20, 20, 0, 0], [50, 20, 10, 0], [110, 20, 25, 0], [20, 330, 0, 12]],
        [[0, 0, 0, 0], [3, 4, 1, 7]],
    ],
)
def test_degeneracy(points):
    with pytest.raises(ValueError):
        fit_plane(**{**PAIRS, "fit": points})


def test_calibration_reaches_exports(tmp_path):
    cal = fit_plane(**PAIRS)
    movie = tmp_path / "test.avi"
    writer = cv2.VideoWriter(str(movie), cv2.VideoWriter_fourcc(*"MJPG"), 25, (640, 480))
    for _ in range(4):
        image = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.circle(image, (240, 240), 16, (0, 128, 255), -1)
        writer.write(image)
    writer.release()
    with Store(tmp_path / "lab.sqlite") as db:
        with pytest.raises(ValueError, match="Recalibrate"):
            video_run(db, movie, calibration=cal, setup_id="different")
        rid = video_run(db, movie, calibration=cal, setup_id=cal.setup_id)
        exp = db.load(rid)
        assert exp.meta["calibration_id"] == cal.calibration_id
        assert view(exp)["frames"][0]["alg"]["raw"]["plane"] == pytest.approx([100, 100], abs=0.5)
        tables(exp, tmp_path / "export")
        with (tmp_path / "export/tracks.csv").open() as f:
            assert float(next(csv.DictReader(f))["x_mm"]) == pytest.approx(100, abs=0.5)
