"""Point labels, draft isolation, evidence and evaluation on a decoded recording."""

import json
from pathlib import Path

import pytest
from pypdf import PdfReader

from vista_lab.cli import main
from vista_lab.db import Store
from vista_lab.research.core import history, manifest
from vista_lab.research.review import as_rows, csv_labels, demo_clip, draft, evaluate, read_rows
from vista_lab.run import video_run


def test_sparse_labels_and_drafts(tmp_path):
    path = tmp_path / "sample.avi"
    refs = demo_clip(path)
    with Store(tmp_path / "db") as store:
        exp = store.load(video_run(store, path))
        sample = {k: refs[k] for k in (0, 40, 77)}
        labels = as_rows(sample)
        assert draft(store, exp.meta) == dict(revision=0, rows=[])
        change = dict(revision=0, rows=labels)
        assert draft(store, exp.meta, change)["revision"] == 1
        with pytest.raises(ValueError, match="Another tab"):
            draft(store, exp.meta, change)
        assert draft(store, exp.meta)["rows"] == labels
        assert draft(store, exp.meta, dict(revision=1, rows=[])) == dict(revision=2, rows=[])
        for broken in [
            [*labels, labels[1]],
            [dict(labels[0], x_px=640)],
            [dict(labels[0], x_px=float("nan"))],
            [dict(labels[0], visible=True)],
            [dict(labels[0], frame_index=120)],
        ]:
            with pytest.raises(ValueError):
                read_rows(broken, exp.meta)
        study = evaluate(exp, sample)
        assert study.summary["unlabelled"] == 117
        assert study.summary["raw_misses"] == 1
        assert study.summary["methods"][0]["in_tolerance"] == 0.5
        assert study.summary["hidden_detections"] == 0
        hidden = evaluate(exp, {40: refs[40]})
        assert hidden.summary["methods"][0]["in_tolerance"] is None
        assert (
            "No comparable"
            in PdfReader(hidden.save(tmp_path) / "report.pdf").pages[0].extract_text()
        )
        assert all(s.reference is None for s in store.load(exp.meta["run_id"]).samples)
        with pytest.raises(ValueError):
            evaluate(exp, {})


def test_review_cli_and_input_bounds(tmp_path):
    folder = tmp_path / "test"
    path = tmp_path / "source.avi"
    demo_clip(path)
    labels = tmp_path / "labels.csv"
    text = "frame_index,x_px,y_px,visible\n0,60,180,1\n45,,,0\n"
    labels.write_text(text)
    cmd = ["--home", str(folder), "review", "--video", str(path)]
    assert main(cmd) == 2
    assert main([*cmd, "--labels", str(labels)]) == 0
    record = folder / "research" / history(folder)[0]["study_id"]
    assert manifest(record)["summary"]["visible"] == 1
    assert csv_labels((record / "labels.csv").read_text(), 640, 360, 120)[0].x == 60
    with pytest.raises(ValueError):
        csv_labels(text + "120,0,0,1\n", 640, 360, 120)
    with pytest.raises(ValueError):
        csv_labels(text + "0,0,0,1\n", 640, 360, 120)
    assert not any(folder.rglob("*.avi"))


def test_field_scores_and_report():
    root = Path(__file__).parents[1]
    evidence = json.loads((root / "examples/research/video-evaluation.json").read_text())
    first, second = [evidence["sequences"][name]["scores"] for name in ("ball1", "ball2")]
    raw = first["Blur"]["methods"][0]
    assert (
        raw["visible"] == 105
        and raw["compared"] == 102
        and raw["in_tolerance"] == pytest.approx(79 / 105)
    )
    assert first["Disc"]["methods"][0]["compared"] == 10
    assert second["Blur"]["raw_misses"] == 41
    pdf = PdfReader(root / "output/pdf/VISTA-Lab-Video-Evaluation.pdf")
    assert f"{raw['in_tolerance']:.1%}" in pdf.pages[0].extract_text()
    assert len(pdf.outline) == 2
