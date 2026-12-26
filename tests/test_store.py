import csv
import json
import sqlite3
from dataclasses import replace

import cv2
import numpy as np
import pytest
from pypdf import PdfReader

from vista_lab.annotations import read_labels
from vista_lab.db import Store
from vista_lab.engine import Processor
from vista_lab.exports import export
from vista_lab.model import DetectionConfig, Reference
from vista_lab.run import record, settings, synthetic_run, video_run
from vista_lab.scoring import score
from vista_lab.sources import SourceError
from vista_lab.synthetic import Sequence, Synthetic


@pytest.fixture
def store(tmp_path):
    with Store(tmp_path / "test.sqlite") as db:
        yield db


def metadata():
    return dict(
        source="synthetic",
        input_id="interruption-test",
        scene="test",
        width=640,
        height=480,
        fps=30,
        config=settings(DetectionConfig()),
    )


def test_empty_and_duplicate_protection(store, tmp_path):
    with pytest.raises(ValueError, match="No matching"):
        store.load("latest")
    assert store.runs() == [] and score([]) == {}
    rid = store.begin(**metadata())
    p = Processor("video", 30)
    frame = p.step(None, 10)
    with pytest.raises(sqlite3.IntegrityError):
        store.append(rid, [frame, frame])
    assert store.info(rid)["frame_count"] == 0
    store.append(rid, [frame])
    with pytest.raises(ValueError, match="chunk"):
        store.append(rid, [frame])
    store.finish(rid, {}, error="test")
    assert store.info(rid)["status"] == "interrupted"
    assert store.group_metrics() == []
    assert store.audit(rid)["missing_centres"] == 1
    with pytest.raises(ValueError, match="No matching"):
        store.load("x' OR 1=1 --")


def test_interrupted_run_prefix(store):
    def broken():
        stream = Synthetic(Sequence(frames=39))
        yield from stream.frames()
        raise SourceError("Test interruption")

    with pytest.raises(SourceError):
        record(store, Processor("synthetic", 30), broken(), metadata())
    exp = store.load()
    assert exp.meta["status"] == "interrupted"
    assert len(exp.samples) == 39
    assert store.audit()["consistent"]
    assert store.rescore("latest")["raw"]["rmse_px"].value is None


def test_determinism_and_recompute(store):
    ids = [synthetic_run(store, Sequence(scene="short_occlusion", frames=75)) for _ in range(2)]
    assert ids[0] != ids[1]
    first, second = map(store.load, ids)
    assert first.meta["input_id"] == second.meta["input_id"]
    for x, y in zip(first.samples, second.samples, strict=True):
        assert replace(x.observation, elapsed_ms=0) == replace(y.observation, elapsed_ms=0)
        assert x.events == y.events
        assert x.reference == y.reference
        for name, e in x.estimates.items():
            assert replace(e, elapsed_ms=0) == replace(y.estimates[name], elapsed_ms=0)
    assert first.metrics == store.rescore(ids[0])
    assert all(r["runs"] == 2 for r in store.group_metrics())
    assert store.audit(ids[0])["missing_centres"] >= 6
    assert store.audit(ids[1])["consistent"]


def test_report_database_agreement(store, tmp_path):
    rid = synthetic_run(store, Sequence(scene="clean", frames=105))
    exp = store.load(rid)
    directory = export(exp, tmp_path / "run")
    assert json.loads((directory / "config.json").read_text()) == exp.meta
    with (directory / "metrics.csv").open() as file:
        for r in csv.DictReader(file):
            metric = exp.metrics[r["algorithm"]][r["metric"]]
            assert int(r["n"]) == metric.n
            assert metric.value == (float(r["value"]) if r["value"] else None)
    with (directory / "tracks.csv").open() as file:
        raw = [r for r in csv.DictReader(file) if r["algorithm"] == "raw"]
    assert len(raw) == len(exp.samples)
    assert all(
        float(row["x_px"]) == s.observation.detection.x
        for row, s in zip(raw, exp.samples, strict=True)
    )
    pdf = PdfReader(directory / "report.pdf")
    assert len(pdf.pages) >= 3
    assert f"{exp.metrics['raw']['rmse_px'].value:.3f}" in pdf.pages[0].extract_text()
    assert rid in "".join(p.extract_text() for p in pdf.pages)
    assert cv2.imread(str(directory / "comparison.png")).shape[0] > 400
    assert "data:image/jpeg;base64," in (directory / "replay.html").read_text()


@pytest.mark.parametrize(
    "content",
    [
        "",
        "frame_index,x_px,y_px,visible\n",
        "0,1,3,1\n0,1,3,1",
        "1,,,1",
        "2,3,,0",
        "1,nan,1,1",
        "-1,20,20,1",
        "1,1,1000,1",
    ],
)
def test_bad_labels(tmp_path, content):
    file = tmp_path / "bad.csv"
    file.write_text("frame_index,x_px,y_px,visible\n" + content)
    with pytest.raises(ValueError):
        read_labels(file, 640, 480)


def test_video_numeric_only(store, tmp_path):
    file = tmp_path / "private-family-clip.avi"
    w = cv2.VideoWriter(str(file), cv2.VideoWriter_fourcc(*"MJPG"), 25, (160, 120))
    for i in range(10):
        a = np.zeros((120, 160, 3), np.uint8)
        cv2.circle(a, (30 + i, 32), 12, (10, 120, 250), -1)
        w.write(a)
    w.release()
    exp = store.load(video_run(store, file))
    assert exp.metrics["raw"]["rmse_px"].value is None
    assert exp.metrics["raw"]["visible_miss_rate"].value is None
    directory = export(exp, tmp_path / "run")
    assert file.name not in (directory / "config.json").read_text()
    assert "data:image/jpeg;base64," not in (directory / "replay.html").read_text()
    assert "N/A" in PdfReader(directory / "report.pdf").pages[0].extract_text()
    labels = tmp_path / "labels.csv"
    labels.write_text("frame_index,x_px,y_px,visible\n0,30,32,1\n1,,,0\n2,32,32,1\n")
    scored = store.load(video_run(store, file, labels=labels))
    assert scored.metrics["raw"]["rmse_px"].n == 2
    assert scored.metrics["raw"]["visible_miss_rate"].value == 0


def test_incomplete_recovery_is_not_zero():
    p = Processor("video", 25)
    samples = [p.step(None, t) for t in [0, 40, 80, 120]]
    for i, s in enumerate(samples):
        s.reference = Reference(i, 20, 20, i > 1)
    scores = score(samples)
    assert scores["raw"]["recovery_ms"].value is None
    assert scores["raw"]["unrecovered"].value == 1
    assert scores["raw"]["coverage"].value == 0
