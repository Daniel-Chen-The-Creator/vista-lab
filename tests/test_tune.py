"""Selection independence, loss accounting, preset round trips and transfer limits."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from vista_lab.cli import main
from vista_lab.db import Store
from vista_lab.research.preset import Preset
from vista_lab.research.tune import (
    Recording,
    Search,
    cost,
    detection_counts,
    development_grid,
    error_summary,
    filtered,
    observe,
    run_search,
)
from vista_lab.synthetic import Sequence


def record(folder, name, y, *, fps=25):
    path = folder / (name + ".avi")
    csv = path.with_suffix(".csv")
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (160, 120))
    lines = ["frame_index,x_px,y_px,visible"]
    try:
        for i in range(18):
            im = np.zeros((120, 160, 3), np.uint8)
            cv2.circle(im, (30 + 4 * i, y), 10, (240, 85, 30), -1)
            lines.append(f"{i},{30 + 4 * i},{y},1")
            writer.write(im)
    finally:
        writer.release()
    csv.write_text("\n".join(lines) + "\n")
    return Recording(name, video=path, labels=csv)


def test_separate_labels_and_roundtrip(tmp_path):
    dev = record(tmp_path, "dev", 35)
    held = record(tmp_path, "test", 60)
    first = run_search(development=[dev], held=[held])
    assert first.summary["selected_loss_px"] < first.summary["default_loss_px"]
    assert first.summary["selected_coverage"] == 1.0
    held.labels.write_text(held.labels.read_text().replace(",60,1", ",12,1"))
    second = run_search(development=[dev], held=[held])
    assert first.tables["ranking"] == second.tables["ranking"]
    assert first.artifacts == second.artifacts
    assert first.summary["selected_loss_px"] < second.summary["selected_loss_px"]
    export = first.save(tmp_path)
    config = Preset.read(export / "preset.json")
    assert config.to_dict() == first.configuration["preset"]
    assert (
        main(
            [
                "--home",
                str(tmp_path),
                "review",
                "--video",
                str(dev.video),
                "--labels",
                str(dev.labels),
                "--preset",
                str(export / "preset.json"),
            ]
        )
        == 0
    )
    with Store(tmp_path / "vista.sqlite3") as store:
        saved = store.info()["config"]
        assert saved["filter"] == config.to_dict()["filter"]
        assert saved["detector"]["hue_low"] == config.detector.hue_low
    assert (
        main(["--home", str(tmp_path), "tune", "--development", str(dev.video), str(dev.labels)])
        == 2
    )


def test_duplicate_recording_and_labels(tmp_path):
    a = record(tmp_path, "dev", 32)
    same = record(tmp_path, "other-fps", 32, fps=30)
    with pytest.raises(ValueError, match="Duplicate source"):
        run_search(development=[a], held=[a])
    with pytest.raises(ValueError, match="decoded sequence"):
        run_search(development=[a], held=[same])
    a.labels.write_text("frame_index,x_px,y_px,visible\n0,30,32,1\n")
    with pytest.raises(ValueError, match="five visible"):
        run_search(development=[a], held=[same])
    a.labels.write_text("frame_index,x_px,y_px,visible\n90,30,32,1\n")
    with pytest.raises(ValueError, match="exceeds"):
        run_search(development=[a], held=[same])


def test_grid_factorization_is_exact():
    movie = Recording(
        "probe", spec=Sequence(scene="short_occlusion", frames=32, width=320, height=240, radius=12)
    )
    preset = Preset.read(Path(__file__).parents[1] / "examples/research/tune/preset.json")
    cfg = preset.filters
    profiles = {"test": preset.detector}
    data = observe(movie, profiles)
    search = Search()
    cached = development_grid(data, profiles, search)
    ema, kal = filtered(data.series["test"], data.refs, preset.detector, cfg)
    count = detection_counts(data.series["test"], data, 25)
    direct = cost(count, error_summary(ema, 25), error_summary(kal, 25), search)
    assert (
        cached["test", cfg.ema_tau_ms, cfg.measurement_sd_px, cfg.acceleration_sd_px_s2]["loss_px"]
        == direct
    )


def test_far_detections_and_missing_have_equal_cap():
    assert error_summary([None, 1000, 20], 25)["capped"] == pytest.approx(70 / 3)
    x = dict(capped=25)
    both = dict(raw_capped_px=25, missed=0, visible=4, hidden=2, extra=0)
    assert cost(both, x, x, Search()) == cost(dict(both, missed=4), x, x, Search()) == 25
    assert cost(dict(both, extra=2), x, x, Search()) == 31.25
    for invalid in (dict(seed=-1), dict(miss_px=0), dict(kalman_weight=1.1)):
        with pytest.raises(ValueError):
            Search(**invalid)


def test_presets_validate_complete_versioned_fields():
    for key in ["format", "algorithms", "detector", "filter"]:
        obj = Preset().to_dict()
        obj.pop(key)
        with pytest.raises(ValueError):
            Preset.parse(obj)
    obj = Preset().to_dict()
    obj["detector"]["max_speed_px_s"] = True
    with pytest.raises(ValueError):
        Preset.parse(obj)
    obj = Preset().to_dict()
    obj["filter"]["ema_tau_ms"] = float("nan")
    with pytest.raises(ValueError):
        Preset.parse(obj)


def test_parameter_studies_are_consistent():
    base = Path(__file__).parents[1] / "examples/research/tune"
    synthetic = json.loads((base / "results.json").read_text())
    other = json.loads((base / "transfer.json").read_text())
    assert synthetic["summary"]["candidates"] == 162
    assert synthetic["summary"]["improved"] == 15
    assert 0.74 < synthetic["summary"]["relative_gain"] < 0.75
    assert other["summary"]["relative_gain"] == 0
    assert other["transfer"]["selected_raw_capped_px"] == 25
    assert other["summary"]["selected_coverage"] < 0.1
