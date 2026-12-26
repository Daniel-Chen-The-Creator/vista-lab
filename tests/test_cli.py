"""Exercise the documented command surface with isolated output directories."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from pypdf import PdfReader

from vista_lab.annotations import read_labels
from vista_lab.cli import main
from vista_lab.db import Store
from vista_lab.quick import quick

ROOT = Path(__file__).resolve().parents[1]


def test_short_loop(tmp_path):
    replay = quick(tmp_path / "quick", 42)
    assert replay.is_file()
    with Store(replay.parent / "vista.sqlite3") as store:
        assert store.audit()["consistent"]
        assert store.info()["frame_count"] == 210


def test_cli_synthetic_recompute_and_workbench(tmp_path, capsys, monkeypatch):
    args = ["--home", str(tmp_path)]
    assert main([*args, "report"]) == 2
    assert "No matching experiment" in capsys.readouterr().err
    assert (
        main([*args, "demo", "--scene", "clean", "--seed", "424", "--frames", "50", "--headless"])
        == 0
    )
    (config,) = (tmp_path / "runs").glob("*/config.json")
    metadata = json.loads(config.read_text())
    assert metadata["seed"] == 424 and metadata["scene"] == "clean"
    assert main([*args, "report", "--run-id", "latest"]) == 0
    capsys.readouterr()
    assert main([*args, "audit"]) == 0
    assert json.loads(capsys.readouterr().out)["consistent"]
    assert main([*args, "summary"]) == 0
    assert all(row["runs"] == 1 for row in json.loads(capsys.readouterr().out))
    metadata["config"]["renderer"] = "unsupported"
    bad = tmp_path / "config.json"
    bad.write_text(json.dumps(metadata))
    assert main([*args, "repeat", "--config", str(bad)]) == 2
    assert "Renderer version mismatch" in capsys.readouterr().err
    opened = []
    monkeypatch.setattr("vista_lab.server.serve", lambda *values: opened.extend(values))
    assert main([*args, "ui", "--no-browser"]) == 0
    assert opened == [tmp_path / "vista.sqlite3", 8765, False]


def test_cli_plane_and_repeated_private_input(tmp_path, capsys):
    args = ["--home", str(tmp_path)]
    board = tmp_path / "target.pdf"
    assert main([*args, "calibrate", "--print-board", str(board)]) == 0
    pdf = PdfReader(board)
    assert "50 mm" in pdf.pages[0].extract_text()
    plane = tmp_path / "plane.json"
    assert (
        main(
            [
                *args,
                "calibrate",
                "--points",
                str(ROOT / "examples/control-points.json"),
                "--out",
                str(plane),
            ]
        )
        == 0
    )
    assert main([*args, "calibrate", "--synthetic"]) == 0
    image = ["calibrate", "--image", str(ROOT / "examples/board.png")]
    assert main([*args, *image]) == 2
    assert main([*args, *image, "--setup-id", "board"]) == 0
    video = tmp_path / "private.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 25, (640, 480))
    for i in range(6):
        frame = np.zeros((480, 640, 3), np.uint8)
        cv2.circle(frame, (80 + i * 5, 240), 15, (0, 127, 255), -1)
        writer.write(frame)
    writer.release()
    labels = ROOT / "examples/annotations.csv"
    files = ["--video", str(video), "--labels", str(labels)]
    assert (
        main(
            [
                *args,
                "analyze",
                *files,
                "--calibration",
                str(plane),
                "--setup-id",
                "synthetic-four-corner-demo",
            ]
        )
        == 0
    )
    with Store(tmp_path / "vista.sqlite3") as db:
        run = db.load()
        assert run.metrics["raw"]["rmse_px"].n == 3 and run.meta["calibration_id"]
    (config,) = (tmp_path / "runs").glob("*/config.json")
    repeat = [*args, "repeat", "--config", str(config)]
    assert main(repeat) == 2
    assert main([*repeat, *files[:2]]) == 2
    assert main([*repeat, *files]) == 0
    with Store(tmp_path / "vista.sqlite3") as db:
        new = db.load()
        assert new.meta["run_id"] != run.meta["run_id"]
        assert new.meta["calibration_id"] == run.meta["calibration_id"]
        assert new.metrics["kalman"]["rmse_px"] == run.metrics["kalman"]["rmse_px"]
    assert "original --labels" in capsys.readouterr().err


def test_cli_frozen_splits(tmp_path):
    args = ["--home", str(tmp_path)]
    config = tmp_path / "settings.json"
    settings = json.loads((ROOT / "configs/benchmark.json").read_text())
    config.write_text(json.dumps(dict(settings, scenes=["constant"], test_seeds=[101], frames=39)))
    assert main([*args, "benchmark", "--config", str(config)]) == 0
    (first,) = (tmp_path / "benchmarks").iterdir()
    assert (first / "benchmark.pdf").is_file()
    assert main([*args, "benchmark", "--config", str(config), "--resume", first.name]) == 0
    extension = tmp_path / "test.json"
    extension.write_text(
        json.dumps(
            {
                "scene": "distractor",
                "development_seeds": [7],
                "test_seeds": [601],
                "trailing_frames": 5,
                "threshold_diameters": 1,
            }
        )
    )
    assert main([*args, "association", "--config", str(config), "--extension", str(extension)]) == 0
    assert len(list((tmp_path / "association").glob("*/association.pdf"))) == 1


@pytest.mark.parametrize(
    "content",
    [
        "frame_index,x_px,y_px,visible,visible\n0,40,50,1,0\n",
        "frame_index,x_px,y_px,visible\n0,40,50,1,x\n",
        "frame_index,x_px,y_px,visible\n0,40,50\n",
    ],
)
def test_ambiguous_label_columns(tmp_path, content):
    labels = tmp_path / "labels.csv"
    labels.write_text(content)
    with pytest.raises(ValueError):
        read_labels(labels, 640, 480)
