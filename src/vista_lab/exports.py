"""Versioned units, raw observations, separate forecasts and auditable numerical exports."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .calibration import Calibration
from .db import encode
from .model import Experiment
from .replay import offline
from .scoring import error_px, recovery_windows


def csv_file(path: Path, header: str, rows: Iterable) -> None:
    with path.open("w", encoding="utf-8", newline="") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow(header.split(","))
        w.writerows(rows)


def _tracks(exp: Experiment):
    rid = exp.meta["run_id"]
    evidence = exp.meta["config"].get("calibration")
    mapping = Calibration.restore(evidence) if evidence else None
    for s in exp.samples:
        o = s.observation
        d, r, t = o.detection, s.reference, o.stamp
        for name, e in s.estimates.items():
            yield [
                rid,
                t.index,
                t.t_ms,
                t.dt_ms,
                t.source_ms,
                t.clock,
                t.issue,
                o.status,
                d.x if d else None,
                d.y if d else None,
                d.radius if d else None,
                d.quality if d else None,
                d.vx if d else None,
                d.vy if d else None,
                name,
                e.status,
                e.x,
                e.y,
                e.vx,
                e.vy,
                *(mapping.position_velocity(e.x, e.y, e.vx, e.vy) if mapping else (None,) * 4),
                r.x if r else None,
                r.y if r else None,
                int(r.visible) if r else None,
                error_px(e, r),
                o.elapsed_ms,
                e.elapsed_ms,
                o.elapsed_ms + e.elapsed_ms,
            ]


def tables(exp: Experiment, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    rid = exp.meta["run_id"]
    (out / "config.json").write_text(
        json.dumps(exp.meta, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    csv_file(
        out / "tracks.csv",
        "run_id,frame_index,t_ms,dt_ms,source_ms,clock,time_issue,observation,"
        "raw_x_px,raw_y_px,radius_px,quality,raw_vx_px_s,raw_vy_px_s,algorithm,state,x_px,y_px,"
        "vx_px_s,vy_px_s,x_mm,y_mm,vx_mm_s,vy_mm_s,ref_x_px,ref_y_px,visible,error_px,detection_ms,filter_ms,processing_ms",
        _tracks(exp),
    )
    csv_file(
        out / "predictions.csv",
        "run_id,frame_index,origin_ms,algorithm,horizon_ms,method,x_px,y_px",
        (
            (
                rid,
                s.observation.stamp.index,
                s.observation.stamp.t_ms,
                a,
                p.horizon_ms,
                p.method,
                p.x,
                p.y,
            )
            for s in exp.samples
            for a, e in s.estimates.items()
            for p in e.forecasts
        ),
    )
    csv_file(
        out / "metrics.csv",
        "run_id,algorithm,metric,value,unit,n",
        (
            (rid, a, key, m.value, m.unit, m.n)
            for a, vals in exp.metrics.items()
            for key, m in vals.items()
        ),
    )
    csv_file(
        out / "recovery.csv",
        "run_id,start_frame,start_ms,recovered_frame,delay_ms",
        (
            (rid, w["start"], w["start_ms"], w["end"], w["delay_ms"])
            for w in recovery_windows(exp.samples)
        ),
    )
    if exp.meta["config"].get("zone"):
        with (out / "hand-events.jsonl").open("w", encoding="utf-8") as hand:
            for sample in exp.samples:
                for event in sample.events:
                    if event["kind"] in ("zone_state", "mock_intent"):
                        hand.write(encode(event) + "\n")
    with (out / "events.jsonl").open("w", encoding="utf-8") as stream:
        for s in exp.samples:
            for event in s.events:
                stream.write(
                    encode(
                        {
                            "run_id": rid,
                            "frame_index": s.observation.stamp.index,
                            "t_ms": s.observation.stamp.t_ms,
                            **event,
                        }
                    )
                    + "\n"
                )


def export(exp: Experiment, out: Path, *, include_replay: bool = True) -> Path:
    from .report import plot_comparison, run_pdf

    if not exp.samples:
        raise ValueError("No recorded frames to export.")
    tables(exp, out)
    plot_comparison(exp, out / "comparison.png")
    run_pdf(exp, out / "report.pdf")
    if include_replay:
        offline(exp, out / "replay.html")
    return out


def zip_export(directory: Path, path: Path) -> Path:
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=5) as archive:
        for f in sorted(directory.iterdir()):
            if f.is_file() and f != path:
                archive.write(f, arcname=f.name)
    return path
