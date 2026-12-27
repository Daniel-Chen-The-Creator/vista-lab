"""The evaluation process cannot replace evidence or score training coordinates."""

import json
from pathlib import Path

import numpy as np
import pytest
from pypdf import PdfReader

from vista_lab.cli import main
from vista_lab.model import Reference
from vista_lab.research.agreement import agreement, paired_review
from vista_lab.research.review import demo_clip
from vista_lab.research.template import Template, follow, score_template


def test_visibility_and_distance_have_separate_denominators(tmp_path):
    first = {i: Reference(i, 20, 20, True) for i in (0, 1, 2)}
    first[3] = Reference(3, None, None, False)
    second = {
        0: Reference(0, 23, 24, True),
        1: Reference(1, None, None, False),
        3: Reference(3, None, None, False),
        4: Reference(4, 0, 0, True),
    }
    meta = dict(width=640, height=360, input_id="A", frame_count=5)
    study = paired_review(meta, first, second)
    result = study.summary
    assert result["common"] == 3 and result["paired_visible"] == 1
    assert result["within"] == 1 and result["median_px"] == 5
    assert result["visibility_agreement"] == pytest.approx(2 / 3)
    assert [r["reason"] for r in study.tables["agreement"]] == [
        "agree",
        "visibility",
        "only_first",
        "hidden",
        "only_second",
    ]
    assert len(PdfReader(study.save(tmp_path) / "report.pdf").pages) == 2
    with pytest.raises(ValueError, match="common"):
        agreement({0: first[0]}, {4: second[4]})
    hidden = paired_review(meta, {1: first[1]}, {1: second[1]})
    assert hidden.summary["median_px"] is None
    assert hidden.save(tmp_path).is_dir()


def test_appearance_tracker_must_have_an_informative_seed():
    blank = np.zeros((60, 90, 3), np.uint8)
    for bad in [(0, 0, 10, 10), (0, 0, 100, 10), (-1, 0, 10, 10), (0, 0, 4, 4)]:
        with pytest.raises(ValueError):
            Template(blank, bad)
    with pytest.raises(ValueError):
        list(follow([], (10, 10, 22, 22)))
    with pytest.raises(ValueError):
        score_template([], {0: Reference(0, 1, 2, True)}, 5)


def test_seed_frame_excluded_and_occlusion_recorded():
    frames = []
    refs = {}
    for i in range(12):
        a = np.zeros((100, 180, 3), np.uint8)
        if i != 5:
            a[25:45, 40 + i * 3 : 60 + i * 3] = [5, 110, 230]
        frames.append(a)
        refs[i] = Reference(i, 50 + i * 3, 35, i != 5)
    rows = list(follow(frames, (36, 21, 28, 28)))
    assert rows[0]["frame_index"] == 1
    assert rows[4]["x_px"] is None
    summary, scored = score_template(rows, refs, 3.0)
    assert scored[4]["error_px"] is None
    assert summary["visible"] == summary["hits"] == 10
    assert summary["hidden_detections"] == 0
    assert rows[:4] == list(follow(frames[:5], (36, 21, 28, 28)))


def test_review_cli_passes_labels_separately(tmp_path):
    clip = tmp_path / "session.avi"
    demo_clip(clip)
    csv = tmp_path / "local.csv"
    csv.write_text("frame_index,x_px,y_px,visible\n0,60,180,1\n1,64,185,1\n")
    args = ["--home", str(tmp_path), "review", "--video", str(clip), "--labels", str(csv)]
    assert main([*args, "--box", "38", "158", "44", "44"]) == 0
    assert main([*args, "--second-labels", str(csv)]) == 0
    studies = [json.loads(p.read_text()) for p in tmp_path.glob("research/*/study.json")]
    assert {tuple(s["tables"]) for s in studies} == {
        ("first", "second", "agreement"),
        ("template", "labels"),
    }
    for p in tmp_path.glob("research/*/report.pdf"):
        assert len(PdfReader(p).pages) == 2


def test_held_out_field_summary():
    base = Path(__file__).resolve().parents[1] / "examples/validation"
    clips = json.loads((base / "tracking.json").read_text())["clips"]
    assert [r["frames"] for r in clips] == [171, 201, 326]
    for r in clips:
        assert r["change_px"] == pytest.approx(r["selected_loss_px"] - r["default_loss_px"])
        assert r["hits_after_initialisation"]["initialised"]["visible"] == r["visible"] - 1
    assert [r["agreement"]["common"] for r in clips[:2]] == [12, 12]
