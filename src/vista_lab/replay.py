"""Portable view model for the local workbench and network-free replay."""

from __future__ import annotations

import base64
from dataclasses import asdict
from pathlib import Path

import cv2

from .calibration import Calibration
from .db import encode
from .model import Experiment, Image, Sample
from .scoring import error_px, recovery_windows, worst_frames
from .synthetic import RENDERER, Sequence, Synthetic

WEB = Path(__file__).with_name("web")
NAMES = {"raw": "Raw", "hold": "Hold", "ema": "EMA", "kalman": "Kalman"}


def picture(image: Image, width: int = 640) -> str:
    if image.shape[1] > width:
        image = cv2.resize(
            image,
            (width, round(image.shape[0] * width / image.shape[1])),
            interpolation=cv2.INTER_AREA,
        )
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 83])
    if not ok:
        raise ValueError("Could not encode replay frame")
    return "data:image/jpeg;base64," + base64.b64encode(buf).decode("ascii")


def frame_record(sample: Sample) -> dict:
    o, r = sample.observation, sample.reference
    t, d = o.stamp, o.detection
    estimators = {}
    for name, e in sample.estimates.items():
        estimators[name] = {
            "state": e.status,
            "x": e.x,
            "y": e.y,
            "vx": e.vx,
            "vy": e.vy,
            "ms": o.elapsed_ms + e.elapsed_ms,
            "error": error_px(e, r),
            "future": {str(f.horizon_ms): [f.x, f.y] for f in e.forecasts if f.method == "cv"},
            "hold": {str(f.horizon_ms): [f.x, f.y] for f in e.forecasts if f.method == "hold"},
        }
    return {
        "idx": t.index,
        "t": t.t_ms,
        "dt": t.dt_ms,
        "clock": t.clock,
        "issue": t.issue,
        "quality": d.quality if d else None,
        "radius": d.radius if d else None,
        "ref": [r.x, r.y] if r and r.x is not None else None,
        "visible": r.visible if r else None,
        "alg": estimators,
        "events": sample.events,
    }


def view(exp: Experiment, *, images: bool = False) -> dict:
    m = exp.meta
    algorithms = [n for n in NAMES if n in m["config"]["algorithms"]]
    frames = [frame_record(s) for s in exp.samples]
    if evidence := m["config"].get("calibration"):
        mapping = Calibration.restore(evidence)
        for frame in frames:
            for estimate in frame["alg"].values():
                x, y, _, _ = mapping.position_velocity(estimate["x"], estimate["y"])
                if x is not None:
                    estimate["plane"] = [x, y]
    if images and m["source"] == "synthetic" and m["config"]["renderer"] == RENDERER:
        source = Synthetic(Sequence(**m["config"]["sequence"]))
        for f in frames:
            f["image"] = picture(source.image(f["idx"]))
    return {
        "meta": m,
        "zone": m["config"].get("zone"),
        "names": {n: NAMES[n] for n in algorithms},
        "metrics": {
            a: {k: asdict(v) for k, v in entries.items()} for a, entries in exp.metrics.items()
        },
        "frames": frames,
        "recoveries": recovery_windows(exp.samples),
        "failures": {n: worst_frames(exp.samples, n) for n in algorithms},
    }


def page(payload: dict | None = None) -> str:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    style = (WEB / "style.css").read_text(encoding="utf-8")
    js = "\n".join((WEB / f).read_text(encoding="utf-8") for f in ("charts.js", "app.js"))
    data = encode(payload).replace("<", "\\u003c") if payload is not None else "null"
    mark = (WEB / "mark.svg").read_text(encoding="utf-8")
    return (
        html.replace("<!--MARK-->", mark)
        .replace("/*STYLE*/", style)
        .replace("/*SCRIPT*/", js)
        .replace("/*EXPERIMENT*/null", data)
    )


def offline(exp: Experiment, path: Path) -> None:
    """Private inputs are never embedded. Their replay draws coordinates only."""
    from .hand.fixture import FIXTURE, fixture

    payload = view(exp, images=True)
    payload.update(handBatches=[FIXTURE], hand=fixture())
    path.write_text(page(payload), encoding="utf-8")
