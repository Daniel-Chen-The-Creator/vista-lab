"""Independent labels for saved, unmodified observations. One revision per clip identity."""

from __future__ import annotations

import csv
import io
import json
import math
from pathlib import Path

import cv2
import numpy as np

from ..annotations import read_stream
from ..db import Store, encode
from ..model import Experiment, Reference
from ..scoring import error_px
from .core import Study, number
from .paper import ResearchPaper, fmt, percent

METHODS = {"raw": "Raw", "ema": "EMA", "kalman": "Kalman"}


def demo_clip(dest: Path) -> dict[int, Reference]:
    """A decoded motion fixture, with nine hidden frames and four low-saturation frames."""
    writer = cv2.VideoWriter(str(dest), cv2.VideoWriter_fourcc(*"MJPG"), 30, (640, 360))
    if not writer.isOpened():
        raise ValueError("MJPEG encoding is unavailable. Choose a local video.")
    refs = {}
    try:
        for i in range(120):
            x = round(60 + 4.25 * i)
            y = round(180 + 78 * math.sin(i / 18))
            seen = not 40 <= i <= 48
            refs[i] = Reference(i, x if seen else None, y if seen else None, seen)
            frame = np.full((360, 640, 3), (37, 27, 18), np.uint8)
            for u in range(20, 640, 40):
                for v in range(20, 360, 40):
                    cv2.circle(frame, (u, v), 1, (77, 63, 48), -1)
            cv2.rectangle(frame, (210, 35), (286, 324), (80, 65, 50), -1)
            cv2.line(frame, (210, 35), (210, 324), (175, 142, 96), 2)
            if seen:
                colour = (155, 194, 228) if 76 <= i < 80 else (17, 126, 248)
                cv2.circle(frame, (x, y), 18, colour, -1, cv2.LINE_AA)
                cv2.circle(frame, (x - 5, y - 6), 3, (90, 195, 255), -1, cv2.LINE_AA)
            writer.write(frame)
    finally:
        writer.release()
    return refs


def csv_labels(text, width, height, n):
    if not isinstance(text, str) or len(text) > 2_000_000:
        raise ValueError("Choose a UTF-8 label CSV under 2 MB")
    try:
        refs = read_stream(io.StringIO(text.lstrip("\ufeff")), width, height)
    except csv.Error as exc:
        raise ValueError("Malformed CSV file") from exc
    if max(refs) >= n:
        raise ValueError("A label falls outside the recording")
    return refs


def as_rows(refs):
    return [
        dict(frame_index=i, x_px=r.x, y_px=r.y, visible=int(r.visible))
        for i, r in sorted(refs.items())
    ]


def read_rows(rows, meta):
    n = meta["frame_count"]
    if not isinstance(rows, list) or len(rows) > n:
        raise ValueError("Invalid label count")
    refs = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected a label object")
        i = number(row["frame_index"], 0, n - 1, "Frame", integer=True)
        if i in refs:
            raise ValueError("Duplicate annotation index")
        seen = bool(number(row["visible"], 0, 1, "Visible flag", integer=True))
        x, y = row.get("x_px"), row.get("y_px")
        if seen or x is not None or y is not None:
            for axis, v, dim in [("x", x, meta["width"]), ("y", y, meta["height"])]:
                number(v, 0, dim, axis)
                if v >= dim:
                    raise ValueError("Centre lies outside the frame")
        refs[i] = Reference(i, x, y, seen)
    return refs


def draft(store: Store, meta: dict, update: dict | None = None):
    """Optimistic locking keeps another tab from silently overwriting a saved draft."""
    if meta["source"] != "video" or meta["status"] != "complete":
        raise ValueError("Select a complete video run")
    uid = meta["input_id"]
    conn = store.db
    with conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS label_drafts(
          input_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, rows_json TEXT NOT NULL)""")
        if update is not None:
            labels = as_rows(read_rows(update["rows"], meta))
            revision = number(update["revision"], 0, 2**31 - 1, "Revision", integer=True)
            if revision == 0:
                change = conn.execute(
                    "INSERT OR IGNORE INTO label_drafts VALUES(?,1,?)", (uid, encode(labels))
                )
            else:
                change = conn.execute(
                    "UPDATE label_drafts SET revision=revision+1,rows_json=? WHERE input_id=? AND revision=?",
                    (encode(labels), uid, revision),
                )
            if not change.rowcount:
                raise ValueError(
                    "Another tab saved newer labels. Export this CSV before reopening the clip."
                )
        row = conn.execute(
            "SELECT revision,rows_json FROM label_drafts WHERE input_id=?", (uid,)
        ).fetchone()
    return {"revision": row[0], "rows": json.loads(row[1])} if row else {"revision": 0, "rows": []}


def evaluate(
    exp: Experiment, refs: dict[int, Reference], threshold=5.0, *, source="Local video"
) -> Study:
    """Evaluate visible targets only. No label is fed back into the tracker."""
    number(threshold, 0.01, 1e5, "Tolerance")
    refs = read_rows(as_rows(refs), exp.meta)
    if not refs:
        raise ValueError("Mark a centre or a hidden frame before scoring.")
    visible = sum(r.visible for r in refs.values())
    n = len(exp.samples)
    hidden = len(refs) - visible
    table = []
    for i, r in sorted(refs.items()):
        s = exp.samples[i]
        entry = dict(frame_index=i, time_ms=s.observation.stamp.t_ms, visible=int(r.visible))
        for key in METHODS:
            e = s.estimates[key]
            entry[key + "_error_px"] = error_px(e, r) if r.visible else None
            entry[key + "_state"] = e.status
        table.append(entry)
    common = [r for r in table if all(r[k + "_error_px"] is not None for k in METHODS)]
    methods = []
    for key, name in METHODS.items():
        vals = [r[key + "_error_px"] for r in table if r[key + "_error_px"] is not None]
        paired = [r[key + "_error_px"] for r in common]
        methods.append(
            dict(
                method=name,
                compared=len(vals),
                visible=visible,
                coverage=len(vals) / visible if visible else None,
                in_tolerance=sum(v <= threshold for v in vals) / visible if visible else None,
                rmse_px=float(np.sqrt(np.mean(np.square(vals)))) if vals else None,
                p95_px=float(np.percentile(vals, 95)) if vals else None,
                paired_rmse_px=float(np.sqrt(np.mean(np.square(paired)))) if paired else None,
            )
        )
    summary = dict(
        frames=n,
        visible=visible,
        hidden=hidden,
        unlabelled=n - len(refs),
        common=len(common),
        raw_misses=visible - methods[0]["compared"],
        hidden_detections=sum(
            not r.visible and exp.samples[i].observation.detection is not None
            for i, r in refs.items()
        ),
        methods=methods,
    )
    config = {k: exp.meta[k] for k in ("run_id", "width", "height", "fps", "input_id", "config")}
    config.update(threshold_px=threshold, source=source)
    return Study(
        "review",
        config,
        summary,
        {"labels": as_rows(refs), "scores": methods, "errors": table},
        review_pdf,
    )


def review_pdf(study: Study, path: Path):
    m = study.summary
    c = study.configuration
    p = ResearchPaper(path, "Video annotation and evaluation")
    p.page(
        "01   Video evaluation",
        "Accuracy on labelled frames",
        f"{c['source']}. The sequence contains {m['frames']:,} frames at {c['width']} x {c['height']} pixels. A centre error requires both a visible label and an estimate.",
    )
    p.measures(
        [
            ("Visible labels", f"{m['visible']:,}"),
            ("Hidden labels", f"{m['hidden']:,}"),
            ("Shared frames", f"{m['common']:,}"),
        ]
    )
    p.table(
        301,
        ["Method", "Count", "Coverage", "RMSE (px)", "Paired (px)", "Within limit"],
        [
            (
                r["method"],
                r["compared"],
                percent(r["coverage"]),
                fmt(r["rmse_px"]),
                fmt(r["paired_rmse_px"]),
                percent(r["in_tolerance"]),
            )
            for r in m["methods"]
        ],
        [83, 58, 86, 92, 96, 105],
        size=10.4,
    )
    by_frame = {r["frame_index"]: r for r in study.tables["errors"]}
    p.plot(
        462,
        "Centre error over the recording (px)",
        "Frame index",
        [
            (label, [(i, by_frame.get(i, {}).get(key + "_error_px")) for i in range(m["frames"])])
            for key, label in METHODS.items()
        ],
        height=110,
        limits=(0, m["frames"] - 1),
    )
    p.paragraph(
        46,
        675,
        f"The {c['threshold_px']:g} px tolerance uses all visible labels as its denominator. Missed estimates count as failures. "
        f"The detector missed {m['raw_misses']} visible labels and produced {m['hidden_detections']} observations on hidden frames. A blank interval carries no score.",
        size=11.3,
        leading=16,
        bottom=727,
    )
    p.page(
        "02   Measurement protocol",
        "Interpreting the scores",
        "The labels remain separate from the stored trajectories. Editing a centre can change a score without changing any tracking decision.",
    )
    det = c["config"]["detector"]
    note = (
        "This practice recording was encoded as MJPEG and decoded through the file importer. The disc disappears for nine frames. Four additional frames reduce its saturation. These results measure software behaviour."
        if c["source"].startswith("Synthetic")
        else "This report evaluates one selected video. Label placement, selection bias, perspective and occlusion affect the results. Replicate across independent recordings before generalising."
    )
    p.notes(
        [
            (
                "Sampling",
                f"Of {m['frames']} frames, {m['unlabelled']} have no annotation. Omitted frames contribute neither successes nor failures. Hidden frames are excluded from the position score. A detector response on a hidden frame is counted separately.",
            ),
            (
                "Detector",
                f"The OpenCV hue interval is {det['hue_low']} to {det['hue_high']}. Minimum saturation is {det['saturation_min']}, minimum value is {det['value_min']} and minimum area is {det['min_area_px2']:g} square pixels. The detector uses the same input for all estimators.",
            ),
            (
                "Error and coverage",
                "Root mean square error uses Euclidean distances on each method's available frames. Paired error uses only shared frames. Coverage is the fraction of visible labels receiving an estimate. N/A marks an empty denominator.",
            ),
            ("Scope of inference", note),
            (
                "Replication",
                "Open Video labels in Research modes. Load the same source, detector settings and labels.csv. Score the labels again at the stated tolerance. The export records the input digest, configuration, error table and report without embedding the video.",
            ),
        ],
        step=107,
    )
    p.save()
